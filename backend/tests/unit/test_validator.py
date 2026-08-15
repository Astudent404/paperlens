"""AnalysisValidator: evidence cleaning, tag normalization, category/confidence/year/URL fixes."""

import pytest

from paperlens.domain.models.analysis import (
    Claim,
    Classification,
    EvidenceRef,
    LimitationStageOutput,
    PaperMetadata,
    ResearchProblemAnalysis,
)
from paperlens.services.analysis.taxonomy import load_taxonomy
from paperlens.services.analysis.validator import AnalysisValidator


@pytest.fixture(scope="module")
def validator() -> AnalysisValidator:
    return AnalysisValidator(load_taxonomy())


class TestEvidenceCleaning:
    def test_foreign_chunk_id_dropped(self, validator: AnalysisValidator) -> None:
        model = ResearchProblemAnalysis(
            background="b",
            research_problem="p",
            motivation="m",
            one_sentence_problem="o",
            existing_method_limitations=[
                Claim(
                    statement="prior work is slow",
                    evidence=[
                        EvidenceRef(chunk_id="chk_0000"),
                        EvidenceRef(chunk_id="chk_9999"),
                    ],
                )
            ],
        )
        result = validator.validate_stage("problem", model, {"chk_0000"})
        cleaned = result.model
        assert isinstance(cleaned, ResearchProblemAnalysis)
        evidence = cleaned.existing_method_limitations[0].evidence
        assert [e.chunk_id for e in evidence] == ["chk_0000"]
        assert result.dropped_evidence == ["chk_9999"]
        assert any("chk_9999" in note for note in result.notes)

    def test_claim_kept_when_all_evidence_dropped(self, validator: AnalysisValidator) -> None:
        model = ResearchProblemAnalysis(
            background="b",
            research_problem="p",
            motivation="m",
            one_sentence_problem="o",
            existing_method_limitations=[
                Claim(statement="x", evidence=[EvidenceRef(chunk_id="chk_9999")])
            ],
        )
        result = validator.validate_stage("problem", model, {"chk_0000"})
        cleaned = result.model
        assert isinstance(cleaned, ResearchProblemAnalysis)
        assert len(cleaned.existing_method_limitations) == 1  # 陈述保留
        assert cleaned.existing_method_limitations[0].evidence == []
        assert any("陈述保留" in note for note in result.notes)


class TestClassificationFixes:
    def _classification(self, **overrides: object) -> Classification:
        base: dict[str, object] = {
            "primary_category": "Machine Learning",
            "paper_type": "empirical",
            "confidence": 0.9,
        }
        base.update(overrides)
        return Classification(**base)  # type: ignore[arg-type]

    def test_invalid_primary_category_becomes_other(self, validator: AnalysisValidator) -> None:
        model = self._classification(primary_category="Alchemy")
        result = validator.validate_stage("classification", model, set())
        assert isinstance(result.model, Classification)
        assert result.model.primary_category == "Other"
        assert any("Alchemy" in note for note in result.notes)

    def test_invalid_secondary_nulled(self, validator: AnalysisValidator) -> None:
        model = self._classification(secondary_category="Astrology")
        result = validator.validate_stage("classification", model, set())
        assert isinstance(result.model, Classification)
        assert result.model.secondary_category is None

    def test_confidence_clamped(self, validator: AnalysisValidator) -> None:
        model = self._classification(confidence=1.7)
        result = validator.validate_stage("classification", model, set())
        assert isinstance(result.model, Classification)
        assert result.model.confidence == 1.0

    def test_tags_normalized_deduped_truncated(self, validator: AnalysisValidator) -> None:
        model = self._classification(
            task_tags=[" llm ", "Large Language Model", "LLM", "大语言模型", "RAG"],
            method_tags=[f"tag{i}" for i in range(12)],
        )
        result = validator.validate_stage("classification", model, set())
        assert isinstance(result.model, Classification)
        # 四个别名全部归一到 LLM 并去重
        assert result.model.task_tags == ["LLM", "RAG"]
        # 截断到 8
        assert len(result.model.method_tags) == 8
        assert any("截断" in note for note in result.notes)


class TestMetadataFixes:
    def test_implausible_year_nulled(self, validator: AnalysisValidator) -> None:
        model = PaperMetadata(title="T", year=1200)
        result = validator.validate_stage("metadata", model, set())
        assert isinstance(result.model, PaperMetadata)
        assert result.model.year is None
        assert any("年份" in note for note in result.notes)

    def test_valid_year_kept(self, validator: AnalysisValidator) -> None:
        model = PaperMetadata(title="T", year=2017)
        result = validator.validate_stage("metadata", model, set())
        assert isinstance(result.model, PaperMetadata)
        assert result.model.year == 2017


class TestUrlFixes:
    def test_invalid_reproducibility_url_nulled(self, validator: AnalysisValidator) -> None:
        model = LimitationStageOutput(
            reproducibility={
                "code_available": True,
                "code_url": "github.com/no-scheme",
                "data_url": "https://huggingface.co/datasets/x",
            }
        )
        result = validator.validate_stage("limitations", model, set())
        assert isinstance(result.model, LimitationStageOutput)
        assert result.model.reproducibility is not None
        assert result.model.reproducibility.code_url is None
        assert result.model.reproducibility.data_url == "https://huggingface.co/datasets/x"
