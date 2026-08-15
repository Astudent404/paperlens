"""Phase 8 integration: delete, reanalyze (history + notes), retry, crash recovery."""

import csv
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from helpers import PDF_BYTES, make_full_fake_llm, wait_for_job

from paperlens.core.exceptions import LLMUnavailableError
from paperlens.services.catalog.base import HEADERS

VALID_SYNTHESIS_V2 = json.dumps(
    {
        "one_sentence_takeaway": "重新分析后的一句话总结",
        "executive_summary": "新版执行摘要",
        "reusable_ideas": ["新思路"],
    },
    ensure_ascii=False,
)


def _import(client: TestClient, data: bytes = PDF_BYTES, name: str = "paper.pdf") -> dict:
    response = client.post(
        "/api/papers/import/file", files={"file": (name, data, "application/pdf")}
    )
    assert response.status_code == 202
    return wait_for_job(client, response.json()["job_id"])


def _mineru_calls(log_path: Path) -> int:
    if not log_path.exists():
        return 0
    return len(log_path.read_text(encoding="utf-8").splitlines())


def _write_notes(workspace_dir: Path, paper_id: str, notes: str) -> None:
    csv_path = workspace_dir / "library.csv"
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        if row["Paper ID"] == paper_id:
            row["人工备注"] = notes
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=HEADERS)
        writer.writeheader()
        writer.writerows(rows)


def _read_catalog_row(workspace_dir: Path, paper_id: str) -> dict:
    with (workspace_dir / "library.csv").open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["Paper ID"] == paper_id:
                return row
    raise AssertionError(f"catalog row missing for {paper_id}")


class TestDelete:
    def test_delete_ready_paper(self, client: TestClient, workspace_dir: Path) -> None:
        job = _import(client)
        assert job["status"] == "READY"
        paper_id = job["paper_id"]

        response = client.delete(f"/api/papers/{paper_id}")
        assert response.status_code == 204
        assert not (workspace_dir / "papers" / paper_id).exists()
        assert client.get(f"/api/papers/{paper_id}").status_code == 404
        assert client.get("/api/jobs").json() == []
        assert client.get("/api/papers").json() == []

    def test_delete_invalid_id(self, client: TestClient) -> None:
        response = client.delete("/api/papers/invalid-id")
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "PATH_SECURITY_ERROR"

    def test_delete_missing(self, client: TestClient) -> None:
        response = client.delete("/api/papers/paper_000000000000")
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "NOT_FOUND"


class TestReanalyze:
    def test_reanalyze_keeps_history_and_notes(
        self, make_client, workspace_dir: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        monkeypatch.setenv("FAKE_MINERU_LOG", str(tmp_path / "mineru.log"))
        fake = make_full_fake_llm()
        client = make_client(llm=fake, CHUNK_TARGET_CHARS=300)

        job = _import(client)
        assert job["status"] == "READY"
        paper_id = job["paper_id"]
        paper_dir = workspace_dir / "papers" / paper_id
        mineru_after_import = _mineru_calls(tmp_path / "mineru.log")
        llm_after_import = len(fake.calls)
        _write_notes(workspace_dir, paper_id, "这篇要精读")

        # 换 synthesis 响应后 reanalyze
        fake.set_response("Synthesize", VALID_SYNTHESIS_V2)
        response = client.post(f"/api/papers/{paper_id}/reanalyze")
        assert response.status_code == 202
        rejob = wait_for_job(client, response.json()["job_id"])
        assert rejob["status"] == "READY"

        # analysis.json 已更新
        analysis = json.loads(
            (paper_dir / "analysis" / "analysis.json").read_text(encoding="utf-8")
        )
        assert analysis["one_sentence_takeaway"] == "重新分析后的一句话总结"
        # 历史归档：1 份旧档，含旧 analysis.json/md
        history = paper_dir / "analysis" / "history"
        archives = [p for p in history.iterdir() if p.is_dir()]
        assert len(archives) == 1
        old = json.loads((archives[0] / "analysis.json").read_text(encoding="utf-8"))
        assert old["one_sentence_takeaway"] == "一句话总结"
        assert (archives[0] / "analysis.md").is_file()
        # 人工备注保留；未重跑 MinerU；LLM 只多跑了 7 个 stage
        assert _read_catalog_row(workspace_dir, paper_id)["人工备注"] == "这篇要精读"
        assert _mineru_calls(tmp_path / "mineru.log") == mineru_after_import
        assert len(fake.calls) == llm_after_import + 7

    def test_reanalyze_unparsed_paper_conflict(
        self, make_client, workspace_dir: Path
    ) -> None:
        client = make_client(llm="none")  # 无 key：分析失败但解析产物在 → 可 reanalyze 前置满足
        job = _import(client)
        assert job["status"] == "FAILED_ANALYSIS"
        response = client.post(f"/api/papers/{job['paper_id']}/reanalyze")
        assert response.status_code == 202  # chunks 已存在，允许重新分析

    def test_reanalyze_missing_paper(self, client: TestClient) -> None:
        response = client.post("/api/papers/paper_000000000000/reanalyze")
        assert response.status_code == 404


class TestRetry:
    def test_retry_after_analysis_failure(
        self, make_client, workspace_dir: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        monkeypatch.setenv("FAKE_MINERU_LOG", str(tmp_path / "mineru.log"))
        fake = make_full_fake_llm()
        # synthesis 阶段先注入故障
        fake.set_response("Synthesize", LLMUnavailableError("boom"))
        client = make_client(llm=fake, CHUNK_TARGET_CHARS=300)

        job = _import(client)
        assert job["status"] == "FAILED_ANALYSIS"
        assert job["retryable"] is True
        mineru_calls = _mineru_calls(tmp_path / "mineru.log")
        llm_calls = len(fake.calls)

        # 修复 LLM 后 retry
        fake.set_response("Synthesize", json.dumps(
            {"one_sentence_takeaway": "t", "executive_summary": "s"}, ensure_ascii=False
        ))
        response = client.post(f"/api/jobs/{job['job_id']}/retry")
        assert response.status_code == 202
        rejob = wait_for_job(client, job["job_id"])
        assert rejob["status"] == "READY"
        # 断点续跑：未重跑 MinerU；LLM 仅重跑分析阶段
        assert _mineru_calls(tmp_path / "mineru.log") == mineru_calls
        assert len(fake.calls) == llm_calls + 7

    def test_retry_non_failed_conflict(self, client: TestClient) -> None:
        job = _import(client)
        assert job["status"] == "READY"
        response = client.post(f"/api/jobs/{job['job_id']}/retry")
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "CONFLICT"

    def test_retry_missing_job(self, client: TestClient) -> None:
        response = client.post("/api/jobs/job_000000000000/retry")
        assert response.status_code == 404


class TestCrashRecovery:
    def test_active_job_recovered_and_retried(
        self, make_client, workspace_dir: Path
    ) -> None:
        # 第一次运行：无 key → FAILED_ANALYSIS，解析产物齐全、无 analysis.json
        client = make_client(llm="none", CHUNK_TARGET_CHARS=300)
        job = _import(client)
        assert job["status"] == "FAILED_ANALYSIS"
        paper_id = job["paper_id"]

        # 模拟崩溃：把 job 状态改回运行中
        job_file = workspace_dir / "jobs" / f"{job['job_id']}.json"
        record = json.loads(job_file.read_text(encoding="utf-8"))
        record["status"] = "ANALYZING_METHOD"
        job_file.write_text(json.dumps(record), encoding="utf-8")

        # 重建 app（触发 lifespan 恢复）
        client2 = make_client(llm="fake", CHUNK_TARGET_CHARS=300)
        recovered = client2.get(f"/api/jobs/{job['job_id']}").json()
        assert recovered["status"] == "INTERRUPTED"
        assert recovered["retryable"] is True
        assert "中断" in recovered["error"]

        response = client2.post(f"/api/jobs/{job['job_id']}/retry")
        assert response.status_code == 202
        rejob = wait_for_job(client2, job["job_id"])
        assert rejob["status"] == "READY"
        assert (workspace_dir / "papers" / paper_id / "analysis" / "analysis.json").is_file()
