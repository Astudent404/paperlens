"""Declarative stage definitions for the analysis pipeline (Q6).

Seven stages, fixed order. Chunk-backed stages retrieve with their section
hints; classification and synthesis consume the previous stages' JSON only
(no chunks, per the fixed prompt templates).
"""

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel

from paperlens.domain.enums import JobStatus
from paperlens.domain.models.analysis import (
    Classification,
    ExperimentAnalysis,
    LimitationStageOutput,
    MethodAnalysis,
    PaperMetadata,
    ResearchProblemAnalysis,
    SynthesisResult,
)
from paperlens.services.retrieval.hints import SECTION_HINTS


@dataclass(frozen=True)
class StageDef:
    name: str
    prompt_file: str
    job_status: JobStatus
    progress: int
    output_model: type[BaseModel]
    input_kind: Literal["chunks", "previous"]
    query: str = ""  # retrieval query for chunk-backed stages
    hints_key: str | None = None  # key into SECTION_HINTS

    @property
    def section_hints(self) -> list[str]:
        return SECTION_HINTS[self.hints_key] if self.hints_key else []


STAGES: tuple[StageDef, ...] = (
    StageDef(
        name="metadata",
        prompt_file="metadata",
        job_status=JobStatus.ANALYZING_METADATA,
        progress=48,
        output_model=PaperMetadata,
        input_kind="chunks",
        query="title authors abstract venue publication date keywords",
        hints_key="metadata",
    ),
    StageDef(
        name="problem",
        prompt_file="problem",
        job_status=JobStatus.ANALYZING_PROBLEM,
        progress=56,
        output_model=ResearchProblemAnalysis,
        input_kind="chunks",
        query="research problem motivation background research questions",
        hints_key="problem",
    ),
    StageDef(
        name="method",
        prompt_file="method",
        job_status=JobStatus.ANALYZING_METHOD,
        progress=68,
        output_model=MethodAnalysis,
        input_kind="chunks",
        query="method approach architecture model components algorithm",
        hints_key="method",
    ),
    StageDef(
        name="experiments",
        prompt_file="experiments",
        job_status=JobStatus.ANALYZING_EXPERIMENTS,
        progress=78,
        output_model=ExperimentAnalysis,
        input_kind="chunks",
        query="experiments evaluation results metrics datasets ablation",
        hints_key="experiments",
    ),
    StageDef(
        name="limitations",
        prompt_file="limitations",
        job_status=JobStatus.ANALYZING_LIMITATIONS,
        progress=86,
        output_model=LimitationStageOutput,
        input_kind="chunks",
        query="limitations discussion future work conclusion threats validity",
        hints_key="limitations",
    ),
    StageDef(
        name="classification",
        prompt_file="classification",
        job_status=JobStatus.ANALYZING_CLASSIFICATION,
        progress=90,
        output_model=Classification,
        input_kind="previous",
    ),
    StageDef(
        name="synthesis",
        prompt_file="synthesis",
        job_status=JobStatus.SYNTHESIZING,
        progress=92,
        output_model=SynthesisResult,
        input_kind="previous",
    ),
)

# top_k is generous; STAGE_CONTEXT_BUDGET_CHARS is the real limiter.
RETRIEVAL_TOP_K = 16
