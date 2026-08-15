"""PaperManifest: the single source of truth for one paper's ingestion/analysis metadata."""

from datetime import datetime

from pydantic import BaseModel, Field

from paperlens.domain.enums import PaperStatus, SourceType


class TokenUsage(BaseModel):
    """Aggregated token consumption recorded for traceability (architecture doc R4)."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class PaperManifest(BaseModel):
    """Persistent per-paper record stored at papers/<paper_id>/manifest.json."""

    paper_id: str
    source_type: SourceType
    source_url: str | None = None
    canonical_url: str | None = None
    arxiv_id: str | None = None
    original_filename: str | None = None
    file_sha256: str | None = None
    status: PaperStatus = PaperStatus.INGESTING
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)

    # Provenance of the tools that produced the analysis.
    parser: str | None = None
    parser_version: str | None = None
    model: str | None = None
    prompt_version: str | None = None

    # Analysis bookkeeping (filled in Phase 6+).
    analysis_started_at: datetime | None = None
    analysis_finished_at: datetime | None = None
    token_usage: TokenUsage | None = None
