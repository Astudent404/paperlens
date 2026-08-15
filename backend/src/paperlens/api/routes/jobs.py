"""Job query and retry endpoints."""

from fastapi import APIRouter

from paperlens.api.dependencies import JobRunnerDep, JobStoreDep, PipelineDepsDep
from paperlens.core.exceptions import ConflictError
from paperlens.domain.enums import JobStatus
from paperlens.schemas.job import JobResponse
from paperlens.services.pipeline import resume_pipeline_job

router = APIRouter(tags=["jobs"])


@router.get("/jobs")
async def list_jobs(store: JobStoreDep) -> list[JobResponse]:
    return [JobResponse.from_record(record) for record in store.list()]


@router.get("/jobs/{job_id}")
async def get_job(job_id: str, store: JobStoreDep) -> JobResponse:
    return JobResponse.from_record(store.load(job_id))


@router.post("/jobs/{job_id}/retry", status_code=202)
async def retry_job(
    job_id: str, store: JobStoreDep, deps: PipelineDepsDep, runner: JobRunnerDep
) -> JobResponse:
    job = store.load(job_id)  # 404 contract when missing
    if not (job.status.value.startswith("FAILED") or job.status.value == "INTERRUPTED"):
        raise ConflictError(
            "仅失败或中断的任务可以重试", detail={"job_id": job_id, "status": job.status.value}
        )
    job.status = JobStatus.PENDING
    job.progress = 0
    job.error = None
    job.retryable = False
    job.current_step = "排队等待处理"
    store.save(job)
    runner.submit(job_id, lambda: resume_pipeline_job(job_id, deps))
    return JobResponse.from_record(job)
