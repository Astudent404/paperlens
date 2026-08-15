"""End-to-end ingestion over HTTP: tmp workspace + mocked network (respx)."""

from pathlib import Path

import respx
from fastapi.testclient import TestClient
from helpers import PDF_BYTES, PDF_SHA256, read_manifest, wait_for_job


def test_import_arxiv_url_full_flow(
    respx_mock: respx.Router, client: TestClient, workspace_dir: Path
) -> None:
    respx_mock.get("https://arxiv.org/pdf/2101.12345").respond(200, content=PDF_BYTES)

    response = client.post("/api/papers/import/url", json={"url": "https://arxiv.org/abs/2101.12345"})
    assert response.status_code == 202
    job_id = response.json()["job_id"]

    job = wait_for_job(client, job_id)
    assert job["status"] == "READY"  # Phase 7: 全流程（含 FakeLLM 分析）到 READY
    assert job["progress"] == 100
    assert job["duplicate"] is False
    paper_id = job["paper_id"]
    assert paper_id.startswith("paper_")

    paper_dir = workspace_dir / "papers" / paper_id
    assert (paper_dir / "original.pdf").read_bytes() == PDF_BYTES

    manifest = read_manifest(workspace_dir, paper_id)
    assert manifest["paper_id"] == paper_id
    assert manifest["source_type"] == "ARXIV"
    assert manifest["source_url"] == "https://arxiv.org/abs/2101.12345"
    assert manifest["canonical_url"] == "https://arxiv.org/abs/2101.12345"
    assert manifest["arxiv_id"] == "2101.12345"
    assert manifest["file_sha256"] == PDF_SHA256
    assert manifest["status"] == "READY"


def test_duplicate_import_reuses_existing_paper(
    respx_mock: respx.Router, client: TestClient, workspace_dir: Path
) -> None:
    respx_mock.get("https://arxiv.org/pdf/2101.12345").respond(200, content=PDF_BYTES)

    first = client.post(
        "/api/papers/import/url", json={"url": "https://arxiv.org/abs/2101.12345"}
    ).json()
    first_job = wait_for_job(client, first["job_id"])
    first_paper_id = first_job["paper_id"]

    second = client.post(
        "/api/papers/import/url", json={"url": "https://arxiv.org/pdf/2101.12345.pdf"}
    ).json()
    second_job = wait_for_job(client, second["job_id"])

    assert second_job["duplicate"] is True
    assert second_job["status"] == "READY"
    assert second_job["paper_id"] == first_paper_id
    # 不新建 paper 目录
    papers = list((workspace_dir / "papers").iterdir())
    assert len(papers) == 1


def test_import_uploaded_file(client: TestClient, workspace_dir: Path) -> None:
    response = client.post(
        "/api/papers/import/file",
        files={"file": ("我的论文.pdf", PDF_BYTES, "application/pdf")},
    )
    assert response.status_code == 202
    job = wait_for_job(client, response.json()["job_id"])
    assert job["status"] == "READY"

    manifest = read_manifest(workspace_dir, job["paper_id"])
    assert manifest["source_type"] == "LOCAL_FILE"
    assert manifest["source_url"] is None
    assert manifest["original_filename"] == "我的论文.pdf"
    assert manifest["file_sha256"] == PDF_SHA256


def test_import_non_pdf_upload_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/papers/import/file",
        files={"file": ("notes.txt", b"plain text, not a pdf", "text/plain")},
    )
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"


def test_import_private_url_fails_download(respx_mock: respx.Router, client: TestClient) -> None:
    response = client.post(
        "/api/papers/import/url", json={"url": "http://192.168.1.1/secret.pdf"}
    )
    assert response.status_code == 202
    job = wait_for_job(client, response.json()["job_id"])
    assert job["status"] == "FAILED_DOWNLOAD"
    assert job["error"]
    assert "不允许" in job["error"] or "内网" in job["error"]
    assert job["retryable"] is False


def test_import_malformed_url_fails_resolve(client: TestClient) -> None:
    response = client.post("/api/papers/import/url", json={"url": "not-a-url"})
    assert response.status_code == 202
    job = wait_for_job(client, response.json()["job_id"])
    assert job["status"] == "FAILED_RESOLVE"
    assert job["error"]
    assert job["retryable"] is False


def test_jobs_listing(respx_mock: respx.Router, client: TestClient) -> None:
    respx_mock.get("https://arxiv.org/pdf/2101.12345").respond(200, content=PDF_BYTES)
    created = client.post(
        "/api/papers/import/url", json={"url": "https://arxiv.org/abs/2101.12345"}
    ).json()
    wait_for_job(client, created["job_id"])

    jobs = client.get("/api/jobs").json()
    assert len(jobs) == 1
    assert jobs[0]["job_id"] == created["job_id"]

    missing = client.get("/api/jobs/job_000000000000")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"
