"""Shared helpers for integration tests (constants + polling + manifest reading)."""

import json
import re
import time
from pathlib import Path

from fastapi.testclient import TestClient

from paperlens.domain.models import LLMMessage
from paperlens.providers.llm.fake import FakeLLMProvider

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
FAKE_MINERU = FIXTURES / "fake_mineru"
MISSING_MINERU = Path("/nonexistent/mineru")

PDF_BYTES = b"%PDF-1.7 minimal integration fixture\n1 0 obj\n<<>>\nendobj\n%%EOF"
PDF_SHA256 = __import__("hashlib").sha256(PDF_BYTES).hexdigest()

# Truly terminal job states (PARSED is transient once analysis is wired in).
TERMINAL_STATES = {"READY", "INTERRUPTED"}


def wait_for_job(client: TestClient, job_id: str, timeout: float = 15.0) -> dict:
    """Poll a job until it reaches a terminal state (READY/FAILED_*)."""
    deadline = time.monotonic() + timeout
    job: dict = {}
    while time.monotonic() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        status = job["status"]
        if status in TERMINAL_STATES or status.startswith("FAILED"):
            return job
        time.sleep(0.05)
    raise AssertionError(f"job {job_id} did not finish in time: {job}")


def read_manifest(workspace_dir: Path, paper_id: str) -> dict:
    path = workspace_dir / "papers" / paper_id / "manifest.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _cite_first_chunk(messages: list[LLMMessage], payload: dict) -> str:
    """Attach evidence referencing a chunk id actually present in the prompt."""
    ids = re.findall(r"\[chunk_id=(chk_\d+)\]", messages[-1].content)
    if ids:
        payload["existing_method_limitations"] = [
            {"statement": "既有方法在测试覆盖上有限", "evidence": [{"chunk_id": ids[0]}]}
        ]
    return json.dumps(payload, ensure_ascii=False)


def make_full_fake_llm() -> FakeLLMProvider:
    """FakeLLM with marker-routed responses satisfying all 7 analysis stages."""
    return FakeLLMProvider(
        {
            "Extract bibliographic": json.dumps(
                {"title": "Fake Paper Title", "authors": ["Fake Author"], "year": 2024}
            ),
            "Analyze the research problem": lambda messages: _cite_first_chunk(
                messages,
                {
                    "background": "背景",
                    "research_problem": "问题",
                    "motivation": "动机",
                    "one_sentence_problem": "一句话问题",
                },
            ),
            "rigorous technical analysis": json.dumps(
                {"core_idea": "核心思想", "method_overview": "方法概览"}, ensure_ascii=False
            ),
            "Analyze the experiments": json.dumps(
                {"experimental_setup": "实验设置"}, ensure_ascii=False
            ),
            "Analyze limitations": json.dumps(
                {
                    "author_stated_limitations": [],
                    "reproducibility": {
                        "code_available": True,
                        "code_url": "https://github.com/fake/repo",
                    },
                },
                ensure_ascii=False,
            ),
            "Classify this research paper": json.dumps(
                {
                    "primary_category": "Computer Science",
                    "paper_type": "empirical",
                    "confidence": 0.85,
                    "task_tags": ["pdf parsing", "llm"],
                },
                ensure_ascii=False,
            ),
            "Synthesize": json.dumps(
                {
                    "one_sentence_takeaway": "一句话总结",
                    "executive_summary": "执行摘要",
                    "reusable_ideas": ["可复用思路"],
                },
                ensure_ascii=False,
            ),
        }
    )
