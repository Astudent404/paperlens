"""Job API DTOs."""

from datetime import datetime

from pydantic import BaseModel

from paperlens.domain.enums import JobStatus
from paperlens.domain.models import JobRecord


class JobResponse(BaseModel):
    job_id: str
    paper_id: str | None
    status: JobStatus
    progress: int
    current_step: str
    created_at: datetime
    updated_at: datetime
    error: str | None
    retryable: bool
    duplicate: bool

    @classmethod
    def from_record(cls, record: JobRecord) -> "JobResponse":
        return cls.model_validate(record.model_dump())
