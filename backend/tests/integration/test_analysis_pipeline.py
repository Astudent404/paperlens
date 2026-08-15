"""Analysis pipeline integration: PARSED paper -> 7-stage orchestrator -> analysis.json."""

import json
from pathlib import Path

import pytest
from helpers import PDF_BYTES, make_full_fake_llm, wait_for_job

from paperlens.core.config import Settings
from paperlens.core.constants import PROMPT_VERSION
from paperlens.services.analysis.orchestrator import AnalysisOrchestrator
from paperlens.services.analysis.taxonomy import load_taxonomy
from paperlens.services.retrieval.retriever import HybridRetriever, load_chunks


@pytest.mark.asyncio
async def test_full_analysis_pipeline(workspace_dir: Path, make_client) -> None:
    # llm="none"：后台管道的分析阶段因无 API key 确定性失败（FAILED_ANALYSIS），
    # 解析产物已落盘；随后直接构造 orchestrator（FakeLLM）验证分析阶段本身。
    client = make_client(llm="none")
    response = client.post(
        "/api/papers/import/file", files={"file": ("paper.pdf", PDF_BYTES, "application/pdf")}
    )
    job = wait_for_job(client, response.json()["job_id"])
    assert job["status"] == "FAILED_ANALYSIS"
    assert "可重新分析" in job["error"]
    paper_id = job["paper_id"]
    paper_dir = workspace_dir / "papers" / paper_id

    chunks = load_chunks(paper_dir)
    assert chunks

    settings = Settings(_env_file=None, DEEPSEEK_MODEL="fake-model")
    fake = make_full_fake_llm()
    orchestrator = AnalysisOrchestrator(
        fake, HybridRetriever(chunks), settings, load_taxonomy()
    )
    result = await orchestrator.run(paper_dir)

    # 恰好 7 次 LLM 调用（每 stage 一次成功）
    assert len(fake.calls) == 7
    assert set(result.attempts) == {
        "metadata", "problem", "method", "experiments",
        "limitations", "classification", "synthesis",
    }

    # analysis.json 结构完整
    analysis_path = paper_dir / "analysis" / "analysis.json"
    assert analysis_path.is_file()
    data = json.loads(analysis_path.read_text(encoding="utf-8"))
    for key in (
        "metadata", "one_sentence_takeaway", "executive_summary", "research_problem",
        "method", "experiments", "contributions", "limitations", "reproducibility",
        "classification", "important_figures_or_tables", "reusable_ideas",
        "reading_notes", "prompt_version", "model",
    ):
        assert key in data
    assert data["metadata"]["title"] == "Fake Paper Title"
    assert data["classification"]["secondary_category"] is None
    assert data["classification"]["task_tags"] == ["pdf parsing", "LLM"]
    assert data["prompt_version"] == PROMPT_VERSION
    assert data["model"] == "fake-model"

    # 七个 stage debug 文件
    stages_dir = paper_dir / "analysis" / "stages"
    assert len(list(stages_dir.glob("*.json"))) == 7
    problem_debug = json.loads((stages_dir / "problem.json").read_text(encoding="utf-8"))
    assert problem_debug["attempts"] == 1
    assert "usage" in problem_debug and "used_chunk_ids" in problem_debug

    # manifest 更新
    manifest = json.loads((paper_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["model"] == "fake-model"
    assert manifest["prompt_version"] == PROMPT_VERSION
    assert manifest["analysis_started_at"] is not None
    assert manifest["analysis_finished_at"] is not None
    assert manifest["token_usage"]["prompt_tokens"] > 0
    assert manifest["status"] == "ANALYZING"
