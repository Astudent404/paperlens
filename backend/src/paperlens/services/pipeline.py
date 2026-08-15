"""Top-level resumable pipeline orchestration (architecture doc §47-51).

The pipeline is a fixed stage sequence with resume points derived from
on-disk artifacts, so retries never redo completed work (idempotent, §51):

  ingest -> PARSING -> NORMALIZING -> ANALYZING_* -> RENDERING -> EXPORTING -> READY
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from paperlens.core.config import Settings
from paperlens.core.constants import (
    ANALYSIS_DIRNAME,
    ANALYSIS_JSON_FILENAME,
    ANALYSIS_MD_FILENAME,
    CHUNKS_FILENAME,
    NORMALIZED_DIRNAME,
    ORIGINAL_PDF_FILENAME,
    PARSED_DIRNAME,
    PARSED_MD_FILENAME,
)
from paperlens.core.exceptions import (
    AnalysisError,
    CatalogError,
    DownloadError,
    ExportError,
    LLMAuthError,
    PaperLensError,
    ParseError,
    SourceResolveError,
)
from paperlens.core.logging import get_logger
from paperlens.domain.enums import JobStatus, PaperStatus
from paperlens.domain.models import JobRecord, PaperAnalysis
from paperlens.domain.protocols import LLMProvider
from paperlens.services.analysis.orchestrator import AnalysisOrchestrator, AnalysisRunResult
from paperlens.services.analysis.renderer import AnalysisRenderer
from paperlens.services.analysis.taxonomy import Taxonomy
from paperlens.services.catalog.csv_catalog import CsvCatalogRepository
from paperlens.services.catalog.row_builder import build_entry
from paperlens.services.ingestion.service import (
    IngestionResult,
    IngestionService,
    read_manifest,
    write_manifest,
)
from paperlens.services.jobs.persistence import JobStore
from paperlens.services.parsing.service import ParsingService
from paperlens.services.retrieval.retriever import HybridRetriever, load_chunks
from paperlens.services.workspace import WorkspaceManager

logger = get_logger(__name__)

LLMFactory = Callable[[], LLMProvider]
ProgressCallback = Callable[[JobStatus, int, str], None]

# Resume points in execution order.
_STAGE_ORDER = ("parsing", "normalizing", "analyzing", "rendering", "exporting")


@dataclass(frozen=True)
class PipelineDeps:
    """Everything the background pipeline needs, injected from the API layer."""

    settings: Settings
    workspace: WorkspaceManager
    ingestion: IngestionService
    parsing: ParsingService
    store: JobStore
    llm_factory: LLMFactory
    taxonomy: Taxonomy
    catalog: CsvCatalogRepository


def new_pending_job(
    store: JobStore,
    *,
    kind: str = "import_url",
    paper_id: str | None = None,
    source_url: str | None = None,
) -> JobRecord:
    """Create and persist a PENDING job."""
    job = JobRecord(
        job_id=store.new_job_id(),
        kind=kind,
        paper_id=paper_id,
        source_url=source_url,
        current_step="排队等待处理",
    )
    store.save(job)
    return job


def determine_resume_point(paper_dir: Path) -> str:
    """Derive the resume point from on-disk artifacts ("ingest" = from scratch)."""
    if not (paper_dir / ORIGINAL_PDF_FILENAME).is_file():
        return "ingest"
    if not (paper_dir / PARSED_DIRNAME / PARSED_MD_FILENAME).is_file():
        return "parsing"
    if not (paper_dir / NORMALIZED_DIRNAME / CHUNKS_FILENAME).is_file():
        return "normalizing"
    if not (paper_dir / ANALYSIS_DIRNAME / ANALYSIS_JSON_FILENAME).is_file():
        return "analyzing"
    if not (paper_dir / ANALYSIS_DIRNAME / ANALYSIS_MD_FILENAME).is_file():
        return "rendering"
    return "exporting"


async def run_import_url_job(job_id: str, url: str, deps: PipelineDeps) -> None:
    progress = _progress_cb(deps, job_id)
    try:
        result = await deps.ingestion.ingest_url(url, progress)
    except Exception as exc:
        _fail(deps.store, job_id, exc)
        return
    _finish_ingestion(deps.store, job_id, result)
    if result.duplicate:
        return  # paper already exists fully processed; job is READY
    await run_pipeline_from(deps, job_id, result.paper_id, "parsing")


async def run_import_file_job(
    job_id: str, filename: str, data: bytes, deps: PipelineDeps
) -> None:
    progress = _progress_cb(deps, job_id)
    try:
        result = await deps.ingestion.ingest_file(filename, data, progress)
    except Exception as exc:
        _fail(deps.store, job_id, exc)
        return
    _finish_ingestion(deps.store, job_id, result)
    if result.duplicate:
        return
    await run_pipeline_from(deps, job_id, result.paper_id, "parsing")


async def resume_pipeline_job(job_id: str, deps: PipelineDeps) -> None:
    """Retry entry: resume from whatever artifacts exist on disk."""
    job = deps.store.load(job_id)
    paper_dir = None
    if job.paper_id:
        candidate = deps.workspace.paper_dir(job.paper_id)
        if candidate.is_dir():
            paper_dir = candidate
    start = determine_resume_point(paper_dir) if paper_dir else "ingest"
    logger.info("job %s resuming from %s", job_id, start)

    if start == "ingest":
        if not job.source_url:
            _fail(
                deps.store,
                job_id,
                DownloadError(
                    "原始文件未保存（上传导入无法断点重试），请重新导入",
                    code="SOURCE_UNAVAILABLE",
                    retryable=False,
                ),
            )
            return
        progress = _progress_cb(deps, job_id)
        try:
            result = await deps.ingestion.ingest_url(job.source_url, progress)
        except Exception as exc:
            _fail(deps.store, job_id, exc)
            return
        _finish_ingestion(deps.store, job_id, result)
        if result.duplicate:
            return
        await run_pipeline_from(deps, job_id, result.paper_id, "parsing")
        return

    assert job.paper_id is not None
    await run_pipeline_from(deps, job_id, job.paper_id, start)


async def run_reanalyze_job(job_id: str, paper_id: str, deps: PipelineDeps) -> None:
    """Reanalysis: skip download/parse entirely, start at the analysis stages."""
    await run_pipeline_from(deps, job_id, paper_id, "analyzing")


async def run_pipeline_from(
    deps: PipelineDeps, job_id: str, paper_id: str, start: str
) -> None:
    """Run the post-ingestion stages from the given resume point."""
    assert start in _STAGE_ORDER
    progress = _progress_cb(deps, job_id)
    try:
        if _stage_index(start) <= _stage_index("parsing"):
            await deps.parsing.parse_pdf(paper_id, progress)
        if _stage_index(start) <= _stage_index("normalizing"):
            deps.parsing.normalize_document(paper_id, progress)
        analysis: PaperAnalysis | None = None
        if _stage_index(start) <= _stage_index("analyzing"):
            run_result = await _run_analysis(deps, paper_id, progress)
            analysis = run_result.analysis
        if _stage_index(start) <= _stage_index("rendering"):
            analysis = analysis or _load_analysis(deps.workspace.paper_dir(paper_id))
            _render(deps, job_id, paper_id, analysis)
        if _stage_index(start) <= _stage_index("exporting"):
            analysis = analysis or _load_analysis(deps.workspace.paper_dir(paper_id))
            _export(deps, job_id, paper_id, analysis)
    except Exception as exc:
        _fail(deps.store, job_id, exc)
        return
    _finish_ready(deps.store, job_id)


def _stage_index(name: str) -> int:
    return _STAGE_ORDER.index(name)


async def _run_analysis(
    deps: PipelineDeps, paper_id: str, on_progress: ProgressCallback
) -> AnalysisRunResult:
    try:
        llm = deps.llm_factory()
    except LLMAuthError as exc:
        raise AnalysisError(exc.message, code="LLM_AUTH_FAILED", retryable=False) from exc
    paper_dir = deps.workspace.paper_dir(paper_id)
    retriever = HybridRetriever(
        load_chunks(paper_dir),
        default_budget_chars=deps.settings.STAGE_CONTEXT_BUDGET_CHARS,
    )
    orchestrator = AnalysisOrchestrator(
        llm, retriever, deps.settings, deps.taxonomy, on_progress=on_progress
    )
    return await orchestrator.run(paper_dir)


def _load_analysis(paper_dir: Path) -> PaperAnalysis:
    path = paper_dir / ANALYSIS_DIRNAME / ANALYSIS_JSON_FILENAME
    return PaperAnalysis.model_validate_json(path.read_text(encoding="utf-8"))


def _render(deps: PipelineDeps, job_id: str, paper_id: str, analysis: PaperAnalysis) -> None:
    _update(deps.store, job_id, status=JobStatus.RENDERING, progress=95, step="渲染知识文档")
    try:
        AnalysisRenderer().render_to_file(analysis, deps.workspace.paper_dir(paper_id))
    except Exception as exc:
        raise ExportError(f"渲染 analysis.md 失败：{exc}", retryable=True) from exc


def _export(deps: PipelineDeps, job_id: str, paper_id: str, analysis: PaperAnalysis) -> None:
    _update(deps.store, job_id, status=JobStatus.EXPORTING, progress=98, step="更新目录")
    paper_dir = deps.workspace.paper_dir(paper_id)
    manifest = read_manifest(paper_dir)
    manifest.status = PaperStatus.READY
    manifest.updated_at = datetime.now()
    write_manifest(paper_dir, manifest)
    deps.catalog.upsert_paper(build_entry(manifest, analysis))


def _progress_cb(deps: PipelineDeps, job_id: str) -> ProgressCallback:
    def on_progress(status: JobStatus, progress: int, step: str) -> None:
        _update(deps.store, job_id, status=status, progress=progress, step=step)

    return on_progress


def _update(
    store: JobStore,
    job_id: str,
    *,
    status: JobStatus,
    progress: int,
    step: str,
) -> None:
    job = store.load(job_id)
    job.status = status
    job.progress = progress
    job.current_step = step
    store.save(job)


def _finish_ingestion(store: JobStore, job_id: str, result: IngestionResult) -> None:
    job = store.load(job_id)
    job.paper_id = result.paper_id
    job.duplicate = result.duplicate
    if result.duplicate:
        job.status = JobStatus.READY
        job.progress = 100
        job.current_step = "已导入过相同论文，直接关联已有条目"
    else:
        job.status = JobStatus.DOWNLOADED
        job.progress = 30
        job.current_step = "PDF 下载完成"
    store.save(job)


def _finish_ready(store: JobStore, job_id: str) -> None:
    job = store.load(job_id)
    job.status = JobStatus.READY
    job.progress = 100
    job.current_step = "分析完成"
    store.save(job)


def _fail(store: JobStore, job_id: str, exc: Exception) -> None:
    try:
        job = store.load(job_id)
    except PaperLensError:
        logger.error("job %s vanished while recording failure", job_id)
        return
    if isinstance(exc, PaperLensError):
        job.status = _failed_status_for(exc)
        job.error = _error_message_for(exc)
        job.retryable = exc.retryable
        logger.warning("job %s failed: %s (%s)", job_id, exc.code, exc.message)
    else:
        job.status = JobStatus.FAILED_ANALYSIS
        job.error = "内部错误，请查看后端日志"
        job.retryable = False
        logger.exception("job %s failed with unexpected error", job_id)
    job.current_step = "失败"
    store.save(job)


def _failed_status_for(exc: PaperLensError) -> JobStatus:
    if isinstance(exc, SourceResolveError):
        return JobStatus.FAILED_RESOLVE
    if isinstance(exc, DownloadError):
        return JobStatus.FAILED_DOWNLOAD
    if isinstance(exc, ParseError):
        return JobStatus.FAILED_PARSE
    if isinstance(exc, AnalysisError):
        return JobStatus.FAILED_ANALYSIS
    if isinstance(exc, (CatalogError, ExportError)):
        return JobStatus.FAILED_EXPORT
    return JobStatus.FAILED_ANALYSIS


def _error_message_for(exc: PaperLensError) -> str:
    if isinstance(exc, AnalysisError):
        return f"{exc.message}（PDF 与解析结果已保存，可重新分析）"
    return exc.message
