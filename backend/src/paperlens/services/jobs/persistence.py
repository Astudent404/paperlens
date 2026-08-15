"""JobStore: JSON file persistence for JobRecord (jobs/<job_id>.json is the truth)."""

import os
import re
import uuid
from datetime import datetime
from pathlib import Path

from paperlens.core.constants import JOB_ID_PATTERN
from paperlens.core.exceptions import NotFoundError, PathSecurityError
from paperlens.core.logging import get_logger
from paperlens.domain.models import JobRecord

logger = get_logger(__name__)

_JOB_ID_RE = re.compile(JOB_ID_PATTERN)


class JobStore:
    """Minimal job persistence. The full runner arrives in Phase 8."""

    def __init__(self, jobs_dir: Path) -> None:
        self._dir = jobs_dir

    def new_job_id(self) -> str:
        """Generate a job id: 'job_' + first 12 hex chars of a uuid4."""
        return f"job_{uuid.uuid4().hex[:12]}"

    def _path_for(self, job_id: str) -> Path:
        if not _JOB_ID_RE.fullmatch(job_id):
            raise PathSecurityError(detail={"job_id": job_id})
        return self._dir / f"{job_id}.json"

    def save(self, record: JobRecord) -> None:
        """Atomically persist the record (tmp file + os.replace)."""
        self._dir.mkdir(parents=True, exist_ok=True)
        record.updated_at = datetime.now()
        path = self._path_for(record.job_id)
        tmp_path = self._dir / f".{record.job_id}.{uuid.uuid4().hex}.tmp"
        tmp_path.write_text(record.model_dump_json(indent=2), encoding="utf-8")
        os.replace(tmp_path, path)

    def load(self, job_id: str) -> JobRecord:
        path = self._path_for(job_id)
        if not path.is_file():
            raise NotFoundError("任务不存在", detail={"job_id": job_id})
        try:
            return JobRecord.model_validate_json(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise NotFoundError("任务记录损坏", detail={"job_id": job_id}) from exc

    def list(self) -> list[JobRecord]:
        """All jobs, newest first. Corrupt files are skipped with a warning."""
        records: list[JobRecord] = []
        if not self._dir.is_dir():
            return records
        for path in sorted(self._dir.glob("job_*.json")):
            try:
                records.append(JobRecord.model_validate_json(path.read_text(encoding="utf-8")))
            except (OSError, ValueError) as exc:
                logger.warning("skipping corrupt job file %s: %s", path, exc)
        records.sort(key=lambda record: record.created_at, reverse=True)
        return records

    def delete(self, job_id: str) -> None:
        self._path_for(job_id).unlink(missing_ok=True)

    def delete_for_paper(self, paper_id: str) -> int:
        """Delete all job files belonging to a paper. Returns the count."""
        deleted = 0
        for record in self.list():
            if record.paper_id == paper_id:
                self.delete(record.job_id)
                deleted += 1
        return deleted
