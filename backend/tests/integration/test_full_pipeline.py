"""Full pipeline integration: import -> READY -> analysis.md + library.csv + read APIs."""

import csv
from pathlib import Path

from fastapi.testclient import TestClient
from helpers import PDF_BYTES, wait_for_job

from paperlens.services.catalog.base import HEADERS

OTHER_PDF_BYTES = b"%PDF-1.4 another paper fixture\n%%EOF\n"


def _import_and_wait(client: TestClient, data: bytes = PDF_BYTES, name: str = "paper.pdf") -> dict:
    response = client.post(
        "/api/papers/import/file", files={"file": (name, data, "application/pdf")}
    )
    assert response.status_code == 202
    return wait_for_job(client, response.json()["job_id"])


def _read_csv(workspace_dir: Path) -> list[dict]:
    with (workspace_dir / "library.csv").open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def test_full_pipeline_to_ready(make_client, workspace_dir: Path) -> None:
    # 较小的 chunk 目标让 fake md 产出多个 chunk，BM25 idf 在 N>=3 时才有区分度
    client = make_client(CHUNK_TARGET_CHARS=300)
    job = _import_and_wait(client)
    assert job["status"] == "READY"
    assert job["progress"] == 100
    paper_id = job["paper_id"]
    paper_dir = workspace_dir / "papers" / paper_id

    # analysis.md 渲染产物
    analysis_md = paper_dir / "analysis" / "analysis.md"
    assert analysis_md.is_file()
    text = analysis_md.read_text(encoding="utf-8")
    assert text.startswith("# Fake Paper Title")
    assert "## 18. Evidence Index" in text
    assert "> Evidence: chk_" in text  # problem stage 的 evidence 引用

    # library.csv：BOM、中文表头、行内容
    csv_path = workspace_dir / "library.csv"
    assert csv_path.read_bytes().startswith(b"\xef\xbb\xbf")
    rows = _read_csv(workspace_dir)
    assert len(rows) == 1
    row = rows[0]
    assert row["Paper ID"] == paper_id
    assert row["标题"] == "Fake Paper Title"
    assert row["一句话结论"] == "一句话总结"
    assert row["任务标签"] == "pdf parsing; LLM"
    assert row["状态"] == "READY"
    assert row["知识文档"] == f"papers/{paper_id}/analysis/analysis.md"

    # 查询 API
    papers = client.get("/api/papers").json()
    assert len(papers) == 1
    assert papers[0]["paper_id"] == paper_id
    assert client.get("/api/papers", params={"search": "fake paper"}).json()
    assert client.get("/api/papers", params={"search": "找不到我" }).json() == []

    detail = client.get(f"/api/papers/{paper_id}").json()
    assert detail["entry"]["title"] == "Fake Paper Title"
    assert detail["manifest"]["status"] == "READY"

    analysis_json = client.get(f"/api/papers/{paper_id}/analysis")
    assert analysis_json.status_code == 200
    assert analysis_json.json()["metadata"]["title"] == "Fake Paper Title"

    markdown = client.get(f"/api/papers/{paper_id}/analysis/markdown")
    assert markdown.status_code == 200
    assert markdown.headers["content-type"].startswith("text/markdown")

    parsed = client.get(f"/api/papers/{paper_id}/parsed")
    assert parsed.status_code == 200
    assert "Fake Paper Title" in parsed.text

    pdf = client.get(f"/api/papers/{paper_id}/pdf")
    assert pdf.status_code == 200
    assert pdf.content == PDF_BYTES

    export = client.get("/api/export/csv")
    assert export.status_code == 200
    assert export.content.startswith(b"\xef\xbb\xbf")
    assert "attachment" in export.headers.get("content-disposition", "")


def test_notes_preserved_across_imports(client: TestClient, workspace_dir: Path) -> None:
    first = _import_and_wait(client)
    assert first["status"] == "READY"

    # 用户手工填写人工备注
    rows = _read_csv(workspace_dir)
    rows[0]["人工备注"] = "组会要讲这篇"
    with (workspace_dir / "library.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=HEADERS)
        writer.writeheader()
        writer.writerows(rows)

    # 第二篇不同 PDF 导入后，第一行的备注仍在
    second = _import_and_wait(client, OTHER_PDF_BYTES, "other.pdf")
    assert second["status"] == "READY"
    assert second["paper_id"] != first["paper_id"]

    rows = _read_csv(workspace_dir)
    assert len(rows) == 2
    by_id = {row["Paper ID"]: row for row in rows}
    assert by_id[first["paper_id"]]["人工备注"] == "组会要讲这篇"


def test_paper_id_path_security(client: TestClient) -> None:
    response = client.get("/api/papers/invalid-id")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "PATH_SECURITY_ERROR"

    missing = client.get("/api/papers/paper_000000000000")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"


def test_export_csv_empty_catalog(client: TestClient, workspace_dir: Path) -> None:
    """library.csv 不存在时导出应生成仅表头的空表（同路径导出不得 500）。"""
    response = client.get("/api/export/csv")
    assert response.status_code == 200
    assert response.content.startswith(b"\xef\xbb\xbf")
    assert "人工备注" in response.content.decode("utf-8-sig")


def test_analysis_404_when_not_analyzed(make_client, workspace_dir: Path) -> None:
    # 无 key：分析阶段失败，但论文已入库（PDF 与解析产物仍可访问）
    client = make_client(llm="none")
    job = _import_and_wait(client)
    assert job["status"] == "FAILED_ANALYSIS"
    paper_id = job["paper_id"]
    response = client.get(f"/api/papers/{paper_id}/analysis")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"
    # PDF 与解析结果仍可访问
    assert client.get(f"/api/papers/{paper_id}/pdf").status_code == 200
    assert client.get(f"/api/papers/{paper_id}/parsed").status_code == 200
