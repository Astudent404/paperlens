"""Crash recovery: mark leftover active jobs as INTERRUPTED at startup (Q3).

Any active status (PENDING..EXPORTING, including the DOWNLOADED/PARSED
checkpoints) means the process died mid-run; the job becomes INTERRUPTED and
can be retried, resuming from on-disk artifacts.
"""

from paperlens.core.logging import get_logger
from paperlens.domain.enums import JobStatus
from paperlens.services.jobs.persistence import JobStore

logger = get_logger(__name__)


def recover_interrupted_jobs(store: JobStore) -> int:
    """Mark all active jobs INTERRUPTED. Returns the number recovered."""
    recovered = 0
    for job in store.list():
        if not job.status.is_active():
            continue
        job.status = JobStatus.INTERRUPTED
        job.retryable = True
        job.error = "应用中断，可重试"
        job.current_step = "已中断"
        store.save(job)
        recovered += 1
    if recovered:
        logger.info("recovered %d interrupted job(s) at startup", recovered)
    return recovered
