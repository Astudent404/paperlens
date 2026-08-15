"""LocalJobRunner: asyncio tasks + semaphore concurrency + JSON state (Q3)."""

import asyncio
from collections.abc import Awaitable, Callable

from paperlens.core.config import Settings
from paperlens.core.logging import get_logger
from paperlens.domain.enums import JobStatus
from paperlens.services.jobs.persistence import JobStore

logger = get_logger(__name__)


class LocalJobRunner:
    """Runs job work under a semaphore; holds task refs; guards exceptions."""

    def __init__(self, settings: Settings, store: JobStore) -> None:
        self._store = store
        self._semaphore = asyncio.Semaphore(settings.JOB_MAX_CONCURRENCY)
        self._tasks: set[asyncio.Task[None]] = set()

    def submit(self, job_id: str, work: Callable[[], Awaitable[None]]) -> None:
        task = asyncio.create_task(self._guarded(job_id, work))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    @property
    def active_count(self) -> int:
        return len(self._tasks)

    async def _guarded(
        self, job_id: str, work: Callable[[], Awaitable[None]]
    ) -> None:
        async with self._semaphore:
            try:
                await work()
            except Exception:
                # Pipeline functions already map known errors to FAILED_*;
                # this is the last-resort sink for anything that escaped.
                logger.exception("job %s escaped pipeline error handling", job_id)
                try:
                    job = self._store.load(job_id)
                except Exception:
                    return
                if job.status.is_active():
                    job.status = JobStatus.FAILED_ANALYSIS
                    job.error = "内部错误，请查看后端日志"
                    job.retryable = False
                    job.current_step = "失败"
                    self._store.save(job)
