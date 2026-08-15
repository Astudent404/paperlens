"""Parsing pipeline over HTTP: artifacts on disk, manifest updates, MinerU failure modes."""

import json
from pathlib import Path

from fastapi.testclient import TestClient
from helpers import FIXTURES, MISSING_MINERU, PDF_BYTES, read_manifest, wait_for_job


def _import_file(client: TestClient) -> dict:
    response = client.post(
        "/api/papers/import/file",
        files={"file": ("paper.pdf", PDF_BYTES, "application/pdf")},
    )
    assert response.status_code == 202
    return wait_for_job(client, response.json()["job_id"])


def test_parse_artifacts_on_disk(client: TestClient, workspace_dir: Path) -> None:
    job = _import_file(client)
    assert job["status"] == "READY"  # Phase 7: fake mineru + FakeLLM 全流程
    assert job["progress"] == 100

    paper_dir = workspace_dir / "papers" / job["paper_id"]
    # MinerU 归置产物
    document_md = paper_dir / "parsed" / "document.md"
    assert document_md.is_file()
    assert "Fake Paper Title" in document_md.read_text(encoding="utf-8")
    assert (paper_dir / "parsed" / "assets" / "fake_fig1.jpg").is_file()
    # MinerU 原始输出保留
    assert (paper_dir / "parsed" / "raw" / "original" / "auto" / "original.md").is_file()
    # 标准化与分块产物
    normalized = paper_dir / "normalized" / "document.md"
    assert normalized.is_file()
    assert "../parsed/assets/fake_fig1.jpg" in normalized.read_text(encoding="utf-8")
    chunks_path = paper_dir / "normalized" / "chunks.json"
    chunks = json.loads(chunks_path.read_text(encoding="utf-8"))
    assert chunks
    assert chunks[0]["chunk_id"] == "chk_0000"

    manifest = read_manifest(workspace_dir, job["paper_id"])
    assert manifest["parser"] == "mineru"
    assert manifest["parser_version"] == "2.5.0-fake"
    assert manifest["status"] == "READY"


def test_missing_mineru_fails_parse(make_client, workspace_dir: Path) -> None:
    client = make_client(MINERU_COMMAND=str(MISSING_MINERU))
    job = _import_file(client)
    assert job["status"] == "FAILED_PARSE"
    assert job["retryable"] is False
    assert "MinerU" in job["error"]
    assert "安装" in job["error"]


def test_failing_mineru_fails_parse(make_client, workspace_dir: Path) -> None:
    client = make_client(MINERU_COMMAND=str(FIXTURES / "fake_mineru_fail"))
    job = _import_file(client)
    assert job["status"] == "FAILED_PARSE"
    assert "MinerU 解析失败" in job["error"]


def test_asset_endpoint(client: TestClient, workspace_dir: Path) -> None:
    job = _import_file(client)
    paper_id = job["paper_id"]

    ok = client.get(f"/api/papers/{paper_id}/assets/assets/fake_fig1.jpg")
    assert ok.status_code == 200
    assert ok.headers["content-type"].startswith("image/")

    # MinerU document.md 的 images/ 引用回落到 assets/<basename>
    fallback = client.get(f"/api/papers/{paper_id}/assets/images/fake_fig1.jpg")
    assert fallback.status_code == 200

    missing = client.get(f"/api/papers/{paper_id}/assets/assets/nope.jpg")
    assert missing.status_code == 404

    traversal = client.get(f"/api/papers/{paper_id}/assets/../../manifest.json")
    assert traversal.status_code in (400, 404)
