"""Analysis domain models: the structured knowledge extracted from one paper.

analysis.json is the single source of truth for a paper's analysis (Q5).
Stage outputs map to the sub-models; PaperAnalysis itself is assembled in code
(orchestrator) so metadata/problem/etc. are byte-identical to their stages.
"""

from pydantic import BaseModel, Field


class EvidenceRef(BaseModel):
    """Pointer into the paper's chunks; chunk_id must exist in stage context."""

    chunk_id: str
    section_heading: str | None = None
    excerpt: str | None = None


class Claim(BaseModel):
    statement: str
    evidence: list[EvidenceRef] = Field(default_factory=list)


class PaperMetadata(BaseModel):
    title: str
    authors: list[str] = Field(default_factory=list)
    abstract: str | None = None
    publication_type: str | None = None
    venue: str | None = None
    publication_date: str | None = None
    year: int | None = None
    doi: str | None = None
    arxiv_id: str | None = None
    language: str | None = None
    keywords: list[str] = Field(default_factory=list)


class ResearchProblemAnalysis(BaseModel):
    background: str
    research_problem: str
    motivation: str
    existing_method_limitations: list[Claim] = Field(default_factory=list)
    research_questions: list[str] = Field(default_factory=list)
    one_sentence_problem: str


class MethodComponent(BaseModel):
    name: str
    purpose: str
    mechanism: str
    evidence: list[EvidenceRef] = Field(default_factory=list)


class MethodAnalysis(BaseModel):
    core_idea: str
    method_overview: str
    architecture_or_pipeline: list[str] = Field(default_factory=list)
    key_components: list[MethodComponent] = Field(default_factory=list)
    algorithm_steps: list[str] = Field(default_factory=list)
    training_or_optimization: str | None = None
    inference_or_usage: str | None = None
    assumptions: list[str] = Field(default_factory=list)
    important_formulas: list[str] = Field(default_factory=list)


class DatasetInfo(BaseModel):
    name: str
    purpose: str | None = None


class ResultClaim(BaseModel):
    claim: str
    metric: str | None = None
    value: str | None = None
    comparison: str | None = None
    evidence: list[EvidenceRef] = Field(default_factory=list)


class ExperimentAnalysis(BaseModel):
    datasets: list[DatasetInfo] = Field(default_factory=list)
    baselines: list[str] = Field(default_factory=list)
    metrics: list[str] = Field(default_factory=list)
    experimental_setup: str
    main_results: list[ResultClaim] = Field(default_factory=list)
    ablations: list[ResultClaim] = Field(default_factory=list)
    robustness_or_generalization: list[ResultClaim] = Field(default_factory=list)
    efficiency: list[ResultClaim] = Field(default_factory=list)


class LimitationAnalysis(BaseModel):
    author_stated_limitations: list[Claim] = Field(default_factory=list)
    analyst_inferred_limitations: list[Claim] = Field(default_factory=list)
    future_work: list[Claim] = Field(default_factory=list)
    threats_to_validity: list[str] = Field(default_factory=list)


class ReproducibilityInfo(BaseModel):
    code_available: bool | None = None
    code_url: str | None = None
    data_available: bool | None = None
    data_url: str | None = None
    model_or_checkpoint_url: str | None = None
    implementation_notes: list[str] = Field(default_factory=list)


class LimitationStageOutput(LimitationAnalysis):
    """Limitations stage output; may additionally surface reproducibility info
    (the fixed stage prompts inspect reproducibility as an aspect, but no stage
    is dedicated to it, so it piggybacks here)."""

    reproducibility: ReproducibilityInfo | None = None


class Classification(BaseModel):
    primary_category: str
    secondary_category: str | None = None
    paper_type: str
    task_tags: list[str] = Field(default_factory=list)
    method_tags: list[str] = Field(default_factory=list)
    application_tags: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    confidence: float


class SynthesisResult(BaseModel):
    """The synthesis stage's own fields; the rest of PaperAnalysis is assembled
    from earlier stage outputs in code."""

    one_sentence_takeaway: str
    executive_summary: str
    contributions: list[Claim] = Field(default_factory=list)
    reusable_ideas: list[str] = Field(default_factory=list)
    reading_notes: list[str] = Field(default_factory=list)
    important_figures_or_tables: list[str] = Field(default_factory=list)


class PaperAnalysis(BaseModel):
    """The complete per-paper analysis (analysis.json)."""

    metadata: PaperMetadata
    one_sentence_takeaway: str
    executive_summary: str
    research_problem: ResearchProblemAnalysis
    method: MethodAnalysis
    experiments: ExperimentAnalysis
    contributions: list[Claim] = Field(default_factory=list)
    limitations: LimitationAnalysis
    reproducibility: ReproducibilityInfo
    classification: Classification
    important_figures_or_tables: list[str] = Field(default_factory=list)
    reusable_ideas: list[str] = Field(default_factory=list)
    reading_notes: list[str] = Field(default_factory=list)
    prompt_version: str
    model: str
