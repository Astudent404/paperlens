"""AnalysisOrchestrator: full flow, repair path, exhaustion, evidence cleaning."""

import json
from pathlib import Path

import pytest

from paperlens.core.config import Settings
from paperlens.core.exceptions import AnalysisError
from paperlens.domain.enums import SourceType
from paperlens.domain.models import DocumentChunk, PaperManifest
from paperlens.providers.llm.fake import FakeLLMProvider
from paperlens.services.analysis.orchestrator import AnalysisOrchestrator
from paperlens.services.analysis.taxonomy import load_taxonomy
from paperlens.services.ingestion.service import write_manifest
from paperlens.services.retrieval.retriever import HybridRetriever

ALL_TERMS = (
    "title authors abstract venue publication date keywords "
    "research problem motivation background questions "
    "method approach architecture model components algorithm "
    "experiments evaluation results metrics datasets ablation "
    "limitations discussion future work conclusion threats validity"
)

MAIN_CHUNK = DocumentChunk(
    chunk_id="chk_0000",
    section_id="sec_000",
    section_heading="Method / Retrieval Module",
    content=ALL_TERMS,
    order=0,
)
FILLER_1 = DocumentChunk(
    chunk_id="chk_0001", section_id="sec_001", section_heading="Appendix A",
    content="lorem ipsum dolor sit amet consectetur", order=1,
)
FILLER_2 = DocumentChunk(
    chunk_id="chk_0002", section_id="sec_002", section_heading="Appendix B",
    content="quick brown fox jumps over the lazy dog", order=2,
)

VALID_METADATA = json.dumps({"title": "Fake Paper", "authors": ["Ann"], "year": 2024})
VALID_PROBLEM = json.dumps(
    {
        "background": "b",
        "research_problem": "p",
        "motivation": "m",
        "one_sentence_problem": "o",
        "existing_method_limitations": [
            {"statement": "prior work is slow", "evidence": [{"chunk_id": "chk_0000"}]}
        ],
    }
)
VALID_METHOD = json.dumps({"core_idea": "c", "method_overview": "o"})
VALID_EXPERIMENTS = json.dumps({"experimental_setup": "s"})
VALID_LIMITATIONS = json.dumps(
    {
        "author_stated_limitations": [],
        "reproducibility": {"code_available": True, "code_url": "https://github.com/a/b"},
    }
)
VALID_CLASSIFICATION = json.dumps(
    {
        "primary_category": "Machine Learning",
        "paper_type": "empirical",
        "confidence": 0.9,
        "task_tags": ["llm", "RAG"],
    }
)
VALID_SYNTHESIS = json.dumps(
    {
        "one_sentence_takeaway": "t",
        "executive_summary": "s",
        "contributions": [{"statement": "c1", "evidence": [{"chunk_id": "chk_0000"}]}],
    }
)


def _routes(metadata: object = VALID_METADATA, problem: object = VALID_PROBLEM) -> dict:
    return {
        "Extract bibliographic": metadata,
        "Analyze the research problem": problem,
        "rigorous technical analysis": VALID_METHOD,
        "Analyze the experiments": VALID_EXPERIMENTS,
        "Analyze limitations": VALID_LIMITATIONS,
        "Classify this research paper": VALID_CLASSIFICATION,
        "Synthesize": VALID_SYNTHESIS,
    }  # type: ignore[return-value]


@pytest.fixture
def paper_dir(tmp_path: Path) -> Path:
    paper_dir = tmp_path / "paper"
    paper_dir.mkdir()
    write_manifest(
        paper_dir,
        PaperManifest(paper_id="paper_0123456789ab", source_type=SourceType.LOCAL_FILE),
    )
    return paper_dir


def _orchestrator(fake: FakeLLMProvider, **settings_overrides: object) -> AnalysisOrchestrator:
    kwargs: dict[str, object] = {
        "_env_file": None,
        "ANALYSIS_MAX_ATTEMPTS": 3,
        "DEEPSEEK_MODEL": "fake-model",
    }
    kwargs.update(settings_overrides)
    settings = Settings(**kwargs)  # type: ignore[arg-type]
    retriever = HybridRetriever([MAIN_CHUNK, FILLER_1, FILLER_2])
    return AnalysisOrchestrator(fake, retriever, settings, load_taxonomy())


def _paper_dir_with_manifest(tmp_path: Path, **manifest_overrides: object) -> Path:
    paper_dir = tmp_path / "paper"
    paper_dir.mkdir()
    base: dict[str, object] = {
        "paper_id": "paper_0123456789ab",
        "source_type": SourceType.ARXIV,
    }
    base.update(manifest_overrides)
    write_manifest(paper_dir, PaperManifest(**base))  # type: ignore[arg-type]
    return paper_dir


async def test_arxiv_id_backfilled_from_manifest(tmp_path: Path) -> None:
    """LLM 从正文提取不到 arXiv ID 时，用 ingestion 的 manifest 值回填。"""
    paper_dir = _paper_dir_with_manifest(tmp_path, arxiv_id="2608.03692")
    fake = FakeLLMProvider(_routes())  # VALID_METADATA 不含 arxiv_id
    result = await _orchestrator(fake).run(paper_dir)
    assert result.analysis.metadata.arxiv_id == "2608.03692"
    persisted = json.loads((paper_dir / "analysis" / "analysis.json").read_text(encoding="utf-8"))
    assert persisted["metadata"]["arxiv_id"] == "2608.03692"


async def test_arxiv_id_not_overwritten_when_llm_found_one(tmp_path: Path) -> None:
    """LLM 自己提取到 arXiv ID 时保留 LLM 的值。"""
    paper_dir = _paper_dir_with_manifest(tmp_path, arxiv_id="2608.03692")
    metadata_with_id = json.dumps({"title": "Fake Paper", "arxiv_id": "2101.12345"})
    fake = FakeLLMProvider(_routes(metadata=metadata_with_id))
    result = await _orchestrator(fake).run(paper_dir)
    assert result.analysis.metadata.arxiv_id == "2101.12345"


async def test_full_flow(paper_dir: Path) -> None:
    fake = FakeLLMProvider(_routes())
    result = await _orchestrator(fake).run(paper_dir)

    assert len(fake.calls) == 7
    assert all(n == 1 for n in result.attempts.values())
    assert result.total_usage.input_tokens == 700
    assert result.total_usage.output_tokens == 350

    analysis = result.analysis
    assert analysis.metadata.title == "Fake Paper"
    assert analysis.classification.primary_category == "Machine Learning"
    assert analysis.classification.task_tags == ["LLM", "RAG"]  # validator 归一
    assert analysis.one_sentence_takeaway == "t"
    assert analysis.prompt_version == "paper_analysis_v1"
    assert analysis.model == "fake-model"
    assert analysis.reproducibility.code_url == "https://github.com/a/b"
    # synthesis 的 evidence 引用前序 stage 用过的 chunk，未被剔除
    assert analysis.contributions[0].evidence[0].chunk_id == "chk_0000"

    analysis_json = paper_dir / "analysis" / "analysis.json"
    assert analysis_json.is_file()
    persisted = json.loads(analysis_json.read_text(encoding="utf-8"))
    assert persisted["metadata"]["title"] == "Fake Paper"

    stages_dir = paper_dir / "analysis" / "stages"
    stage_files = sorted(p.name for p in stages_dir.glob("*.json"))
    assert stage_files == [
        "classification.json", "experiments.json", "limitations.json",
        "metadata.json", "method.json", "problem.json", "synthesis.json",
    ]
    metadata_debug = json.loads((stages_dir / "metadata.json").read_text(encoding="utf-8"))
    assert metadata_debug["used_chunk_ids"] == ["chk_0000"]
    assert metadata_debug["attempts"] == 1

    manifest = json.loads((paper_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["model"] == "fake-model"
    assert manifest["prompt_version"] == "paper_analysis_v1"
    assert manifest["analysis_started_at"] is not None
    assert manifest["analysis_finished_at"] is not None
    assert manifest["token_usage"]["prompt_tokens"] == 700
    assert manifest["status"] == "ANALYZING"


async def test_json_repair_succeeds_on_second_attempt(paper_dir: Path) -> None:
    fake = FakeLLMProvider(
        _routes(metadata="this is not json")
        | {"validation failed": VALID_METADATA}
    )
    result = await _orchestrator(fake).run(paper_dir)
    assert result.analysis.metadata.title == "Fake Paper"
    assert result.attempts["metadata"] == 2
    assert len(fake.calls) == 8


async def test_exhaustion_raises_analysis_error(paper_dir: Path) -> None:
    fake = FakeLLMProvider(
        _routes(metadata="not json at all") | {"validation failed": "still not json"}
    )
    with pytest.raises(AnalysisError) as exc_info:
        await _orchestrator(fake).run(paper_dir)
    exc = exc_info.value
    assert exc.code == "ANALYSIS_STAGE_FAILED"
    assert exc.retryable is True
    assert exc.detail is not None
    assert exc.detail["stage"] == "metadata"
    assert exc.detail["attempts"] == 3
    assert len(fake.calls) == 3


async def test_foreign_evidence_dropped_in_flow(paper_dir: Path) -> None:
    bad_problem = json.dumps(
        {
            "background": "b",
            "research_problem": "p",
            "motivation": "m",
            "one_sentence_problem": "o",
            "existing_method_limitations": [
                {"statement": "x", "evidence": [{"chunk_id": "chk_9999"}]}
            ],
        }
    )
    fake = FakeLLMProvider(_routes(problem=bad_problem))
    result = await _orchestrator(fake).run(paper_dir)

    claim = result.analysis.research_problem.existing_method_limitations[0]
    assert claim.evidence == []  # 假证据被剔除，陈述保留
    problem_debug = json.loads(
        (paper_dir / "analysis" / "stages" / "problem.json").read_text(encoding="utf-8")
    )
    assert problem_debug["dropped_evidence"] == ["chk_9999"]
    assert problem_debug["validator_notes"]


async def test_empty_document_fails_fast(paper_dir: Path) -> None:
    fake = FakeLLMProvider(_routes())
    settings = Settings(_env_file=None)
    orchestrator = AnalysisOrchestrator(
        fake, HybridRetriever([]), settings, load_taxonomy()
    )
    with pytest.raises(AnalysisError) as exc_info:
        await orchestrator.run(paper_dir)
    assert exc_info.value.code == "EMPTY_DOCUMENT"
    assert exc_info.value.retryable is False
    assert len(fake.calls) == 0


async def test_progress_callback_receives_all_stages(paper_dir: Path) -> None:
    fake = FakeLLMProvider(_routes())
    seen: list[tuple[str, int]] = []
    settings = Settings(_env_file=None, DEEPSEEK_MODEL="fake-model")
    orchestrator = AnalysisOrchestrator(
        fake,
        HybridRetriever([MAIN_CHUNK, FILLER_1, FILLER_2]),
        settings,
        load_taxonomy(),
        on_progress=lambda status, progress, step: seen.append((status.value, progress)),
    )
    await orchestrator.run(paper_dir)
    assert [s for s, _ in seen] == [
        "ANALYZING_METADATA", "ANALYZING_PROBLEM", "ANALYZING_METHOD",
        "ANALYZING_EXPERIMENTS", "ANALYZING_LIMITATIONS", "ANALYZING_CLASSIFICATION",
        "SYNTHESIZING",
    ]
    assert [p for _, p in seen] == [48, 56, 68, 78, 86, 90, 92]
