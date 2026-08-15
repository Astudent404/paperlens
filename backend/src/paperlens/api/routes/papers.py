"""Paper endpoints: import (URL/file), read APIs, assets, reanalyze, delete."""

import mimetypes
import shutil
from pathlib import Path

from fastapi import APIRouter, Response, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse

from paperlens.api.dependencies import (
    CatalogDep,
    JobRunnerDep,
    PipelineDepsDep,
    SettingsDep,
    WorkspaceDep,
)
from paperlens.core.constants import (
    ANALYSIS_DIRNAME,
    ANALYSIS_JSON_FILENAME,
    ANALYSIS_MD_FILENAME,
    ASSETS_DIRNAME,
    CHUNKS_FILENAME,
    NORMALIZED_DIRNAME,
    ORIGINAL_PDF_FILENAME,
    PARSED_DIRNAME,
    PARSED_MD_FILENAME,
    PDF_MAGIC_HEADER,
)
from paperlens.core.exceptions import (
    ConflictError,
    NotFoundError,
    PathSecurityError,
    ValidationError,
)
from paperlens.domain.models import CatalogEntry, PaperAnalysis
from paperlens.schemas.paper import (
    ImportAcceptedResponse,
    ImportUrlRequest,
    PaperDetailResponse,
    ReanalyzeResponse,
)
from paperlens.services.analysis.history import archive_analysis
from paperlens.services.ingestion.service import read_manifest
from paperlens.services.pipeline import (
    new_pending_job,
    run_import_file_job,
    run_import_url_job,
    run_reanalyze_job,
)

router = APIRouter(tags=["papers"])

_UPLOAD_CHUNK_SIZE = 1024 * 1024


@router.post("/papers/import/url", status_code=202)
async def import_url(
    body: ImportUrlRequest,
    deps: PipelineDepsDep,
    runner: JobRunnerDep,
) -> ImportAcceptedResponse:
    job = new_pending_job(deps.store, kind="import_url", source_url=body.url)
    runner.submit(job.job_id, lambda: run_import_url_job(job.job_id, body.url, deps))
    return ImportAcceptedResponse(job_id=job.job_id)


@router.post("/papers/import/file", status_code=202)
async def import_file(
    file: UploadFile,
    deps: PipelineDepsDep,
    runner: JobRunnerDep,
    settings: SettingsDep,
) -> ImportAcceptedResponse:
    data = await _read_upload(file, settings.MAX_PDF_MB * 1024 * 1024)
    job = new_pending_job(deps.store, kind="import_file")
    filename = file.filename or "upload.pdf"
    runner.submit(job.job_id, lambda: run_import_file_job(job.job_id, filename, data, deps))
    return ImportAcceptedResponse(job_id=job.job_id)


@router.get("/papers")
async def list_papers(
    catalog: CatalogDep,
    search: str | None = None,
    status: str | None = None,
    category: str | None = None,
    year: int | None = None,
    sort: str = "imported_at_desc",
) -> list[CatalogEntry]:
    return catalog.list_papers(
        search=search, status=status, category=category, year=year, sort=sort
    )


@router.get("/papers/{paper_id}")
async def get_paper(
    paper_id: str, catalog: CatalogDep, workspace: WorkspaceDep
) -> PaperDetailResponse:
    paper_dir = workspace.paper_dir(paper_id)
    if not paper_dir.is_dir():
        raise NotFoundError("论文不存在", detail={"paper_id": paper_id})
    return PaperDetailResponse(
        entry=catalog.get_paper(paper_id), manifest=read_manifest(paper_dir)
    )


@router.get("/papers/{paper_id}/analysis")
async def get_analysis(paper_id: str, workspace: WorkspaceDep) -> PaperAnalysis:
    path = workspace.paper_dir(paper_id) / ANALYSIS_DIRNAME / ANALYSIS_JSON_FILENAME
    if not path.is_file():
        raise NotFoundError("该论文还没有分析结果", detail={"paper_id": paper_id})
    return PaperAnalysis.model_validate_json(path.read_text(encoding="utf-8"))


@router.get("/papers/{paper_id}/analysis/markdown")
async def get_analysis_markdown(paper_id: str, workspace: WorkspaceDep) -> PlainTextResponse:
    return _markdown_response(
        workspace.paper_dir(paper_id) / ANALYSIS_DIRNAME / ANALYSIS_MD_FILENAME,
        paper_id,
        "该论文还没有渲染后的知识文档",
    )


@router.get("/papers/{paper_id}/parsed")
async def get_parsed_markdown(paper_id: str, workspace: WorkspaceDep) -> PlainTextResponse:
    return _markdown_response(
        workspace.paper_dir(paper_id) / PARSED_DIRNAME / PARSED_MD_FILENAME,
        paper_id,
        "该论文还没有解析产物",
    )


@router.get("/papers/{paper_id}/pdf")
async def get_pdf(paper_id: str, workspace: WorkspaceDep) -> FileResponse:
    path = workspace.paper_dir(paper_id) / ORIGINAL_PDF_FILENAME
    if not path.is_file():
        raise NotFoundError("找不到原始 PDF", detail={"paper_id": paper_id})
    return FileResponse(path, media_type="application/pdf")


@router.get("/papers/{paper_id}/assets/{asset_path:path}")
async def get_asset(
    paper_id: str, asset_path: str, workspace: WorkspaceDep
) -> FileResponse:
    """Serve image assets referenced by analysis/parsed markdown.

    Frontend rewrites relative src（如 ../parsed/assets/x.jpg）为
    assets/x.jpg；MinerU 原始引用 images/x.jpg 时回落到 assets/<basename>。
    """
    paper_dir = workspace.paper_dir(paper_id)
    if not paper_dir.is_dir():
        raise NotFoundError("论文不存在", detail={"paper_id": paper_id})
    parsed_dir = workspace.resolve_under_workspace(paper_dir / PARSED_DIRNAME)
    candidate = (parsed_dir / asset_path).resolve()
    if candidate != parsed_dir and parsed_dir not in candidate.parents:
        raise PathSecurityError(detail={"path": asset_path})
    if not candidate.is_file():
        candidate = parsed_dir / ASSETS_DIRNAME / Path(asset_path).name
    if not candidate.is_file():
        raise NotFoundError(
            "找不到资源文件",
            detail={"paper_id": paper_id, "path": asset_path},
        )
    media_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
    return FileResponse(candidate, media_type=media_type)


@router.post("/papers/{paper_id}/reanalyze", status_code=202)
async def reanalyze(
    paper_id: str,
    deps: PipelineDepsDep,
    runner: JobRunnerDep,
    workspace: WorkspaceDep,
) -> ReanalyzeResponse:
    paper_dir = workspace.paper_dir(paper_id)
    if not paper_dir.is_dir():
        raise NotFoundError("论文不存在", detail={"paper_id": paper_id})
    chunks_path = paper_dir / NORMALIZED_DIRNAME / CHUNKS_FILENAME
    if not chunks_path.is_file():
        raise ConflictError("该论文尚未完成解析，无法重新分析", detail={"paper_id": paper_id})
    for job in deps.store.list():
        if job.paper_id == paper_id and job.status.is_active():
            raise ConflictError("该论文有正在运行的任务", detail={"paper_id": paper_id})

    archive_analysis(paper_dir, keep=deps.settings.HISTORY_KEEP)
    job = new_pending_job(deps.store, kind="reanalyze", paper_id=paper_id)
    runner.submit(job.job_id, lambda: run_reanalyze_job(job.job_id, paper_id, deps))
    return ReanalyzeResponse(job_id=job.job_id, paper_id=paper_id)


@router.delete("/papers/{paper_id}", status_code=204)
async def delete_paper(
    paper_id: str,
    deps: PipelineDepsDep,
    catalog: CatalogDep,
    workspace: WorkspaceDep,
) -> Response:
    # 三重保护（M5）：白名单格式 + containment（paper_dir 内建）+ 存在性。
    paper_dir = workspace.paper_dir(paper_id)
    if not paper_dir.is_dir():
        raise NotFoundError("论文不存在", detail={"paper_id": paper_id})
    for job in deps.store.list():
        if job.paper_id == paper_id and job.status.is_active():
            raise ConflictError("该论文有正在运行的任务，无法删除", detail={"paper_id": paper_id})

    shutil.rmtree(paper_dir)
    deps.store.delete_for_paper(paper_id)
    catalog.remove_paper(paper_id)
    return Response(status_code=204)


def _markdown_response(path: Path, paper_id: str, missing_message: str) -> PlainTextResponse:
    if not path.is_file():
        raise NotFoundError(missing_message, detail={"paper_id": paper_id})
    return PlainTextResponse(
        path.read_text(encoding="utf-8"), media_type="text/markdown; charset=utf-8"
    )


async def _read_upload(file: UploadFile, max_bytes: int) -> bytes:
    """Stream-read an upload with early size cap and PDF magic validation."""
    chunks: list[bytes] = []
    size = 0
    while chunk := await file.read(_UPLOAD_CHUNK_SIZE):
        size += len(chunk)
        if size > max_bytes:
            raise ValidationError("文件超过大小上限", detail={"size_bytes": size})
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data.startswith(PDF_MAGIC_HEADER):
        raise ValidationError("文件不是有效的 PDF（缺少 %PDF- 文件头）")
    return data
