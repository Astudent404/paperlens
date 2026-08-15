"""Analysis models: required fields, defaults, nesting."""

import pytest
from pydantic import ValidationError

from paperlens.domain.models.analysis import (
    Claim,
    Classification,
    EvidenceRef,
    PaperAnalysis,
    PaperMetadata,
    SynthesisResult,
)


def test_metadata_minimal() -> None:
    metadata = PaperMetadata(title="Attention Is All You Need")
    assert metadata.authors == []
    assert metadata.year is None
    assert metadata.keywords == []


def test_metadata_title_required() -> None:
    with pytest.raises(ValidationError):
        PaperMetadata()


def test_evidence_ref_and_claim() -> None:
    claim = Claim(statement="s", evidence=[EvidenceRef(chunk_id="chk_0000")])
    assert claim.evidence[0].chunk_id == "chk_0000"
    assert claim.evidence[0].excerpt is None
    empty = Claim(statement="s")
    assert empty.evidence == []


def test_classification_requires_core_fields() -> None:
    with pytest.raises(ValidationError):
        Classification(primary_category="Machine Learning")  # 缺 paper_type/confidence
    classification = Classification(
        primary_category="Machine Learning", paper_type="empirical", confidence=0.9
    )
    assert classification.secondary_category is None
    assert classification.task_tags == []


def test_paper_analysis_complete_structure() -> None:
    from paperlens.domain.models.analysis import (
        ExperimentAnalysis,
        LimitationAnalysis,
        MethodAnalysis,
        ReproducibilityInfo,
        ResearchProblemAnalysis,
    )

    analysis = PaperAnalysis(
        metadata=PaperMetadata(title="T"),
        one_sentence_takeaway="t",
        executive_summary="s",
        research_problem=ResearchProblemAnalysis(
            background="b", research_problem="p", motivation="m", one_sentence_problem="o"
        ),
        method=MethodAnalysis(core_idea="c", method_overview="o"),
        experiments=ExperimentAnalysis(experimental_setup="setup"),
        limitations=LimitationAnalysis(),
        reproducibility=ReproducibilityInfo(),
        classification=Classification(
            primary_category="Other", paper_type="survey", confidence=0.5
        ),
        prompt_version="paper_analysis_v1",
        model="deepseek-v4-flash",
    )
    dumped = analysis.model_dump()
    for key in (
        "metadata", "one_sentence_takeaway", "executive_summary", "research_problem",
        "method", "experiments", "contributions", "limitations", "reproducibility",
        "classification", "important_figures_or_tables", "reusable_ideas",
        "reading_notes", "prompt_version", "model",
    ):
        assert key in dumped


def test_synthesis_result_defaults() -> None:
    result = SynthesisResult(one_sentence_takeaway="t", executive_summary="s")
    assert result.contributions == []
    assert result.reusable_ideas == []
