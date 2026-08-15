"""JobRecord: persisted state of one pipeline job (jobs/<job_id>.json is the truth)."""

from datetime import datetime

from pydantic import BaseModel, Field

from paperlens.domain.enums import JobStatus


class JobRecord(BaseModel):
    """One pipeline execution. Progress is a coarse 0-100 value for the UI."""

    job_id: str
    paper_id: str | None = None
    kind: str = "import_url"  # import_url | import_file | reanalyze
    source_url: str | None = None  # import_url 任务的来源（断点重跑下载用）
    status: JobStatus = JobStatus.PENDING
    progress: int = Field(default=0, ge=0, le=100)
    current_step: str = ""
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
    error: str | None = None
    retryable: bool = False
    duplicate: bool = False
