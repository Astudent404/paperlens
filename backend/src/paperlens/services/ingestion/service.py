"""IngestionService: resolve -> download/read -> dedupe -> persist paper + manifest."""

import hashlib
import os
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from paperlens.core.config import Settings
from paperlens.core.constants import (
    MANIFEST_FILENAME,
    ORIGINAL_PDF_FILENAME,
    PDF_MAGIC_HEADER,
)
from paperlens.core.exceptions import ValidationError
from paperlens.domain.enums import JobStatus, PaperStatus, SourceType
from paperlens.domain.models import PaperManifest
from paperlens.services.ingestion.downloader import Downloader
from paperlens.services.ingestion.duplicate_detector import DuplicateDetector
from paperlens.services.ingestion.source_resolver import SourceResolverChain
from paperlens.services.workspace import WorkspaceManager

# Optional stage reporter: (status, progress, current_step) -> None
ProgressCallback = Callable[[JobStatus, int, str], None]


@dataclass(frozen=True)
class IngestionResult:
    paper_id: str
    duplicate: bool
    manifest: PaperManifest


def write_manifest(paper_dir: Path, manifest: PaperManifest) -> Path:
    """Atomically write manifest.json (tmp file + os.replace)."""
    path = paper_dir / MANIFEST_FILENAME
    tmp_path = paper_dir / f".{MANIFEST_FILENAME}.{uuid.uuid4().hex}.tmp"
    tmp_path.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
    os.replace(tmp_path, path)
    return path


def read_manifest(paper_dir: Path) -> PaperManifest:
    return PaperManifest.model_validate_json(
        (paper_dir / MANIFEST_FILENAME).read_text(encoding="utf-8")
    )


class IngestionService:
    """Turns a URL or an uploaded file into a persisted, deduplicated paper."""

    def __init__(
        self,
        settings: Settings,
        workspace: WorkspaceManager,
        resolvers: SourceResolverChain,
        downloader: Downloader,
        detector: DuplicateDetector,
    ) -> None:
        self._settings = settings
        self._workspace = workspace
        self._resolvers = resolvers
        self._downloader = downloader
        self._detector = detector

    async def ingest_url(
        self, url: str, on_progress: ProgressCallback | None = None
    ) -> IngestionResult:
        self._report(on_progress, JobStatus.RESOLVING, 10, "解析论文来源")
        resolved = await self._resolvers.resolve(url)

        self._report(on_progress, JobStatus.DOWNLOADING, 10, "下载 PDF")
        tmp_target = self._workspace.tmp_dir / f"ingest_{uuid.uuid4().hex}.pdf"
        downloaded = await self._downloader.download(resolved.pdf_url, tmp_target)

        existing = self._detector.find(downloaded.sha256)
        if existing is not None:
            downloaded.path.unlink(missing_ok=True)
            return IngestionResult(
                paper_id=existing,
                duplicate=True,
                manifest=read_manifest(self._workspace.paper_dir(existing)),
            )

        paper_id = self._workspace.new_paper_id()
        paper_dir = self._workspace.paper_dir(paper_id)
        paper_dir.mkdir(parents=True)
        os.replace(downloaded.path, paper_dir / ORIGINAL_PDF_FILENAME)
        manifest = PaperManifest(
            paper_id=paper_id,
            source_type=resolved.source_type,
            source_url=resolved.original_url,
            canonical_url=resolved.canonical_url,
            arxiv_id=resolved.arxiv_id,
            file_sha256=downloaded.sha256,
            status=PaperStatus.DOWNLOADED,
        )
        write_manifest(paper_dir, manifest)
        return IngestionResult(paper_id=paper_id, duplicate=False, manifest=manifest)

    async def ingest_file(
        self,
        filename: str,
        data: bytes,
        on_progress: ProgressCallback | None = None,
    ) -> IngestionResult:
        self._report(on_progress, JobStatus.DOWNLOADING, 10, "读取上传文件")
        self._validate_upload(data)
        sha256 = hashlib.sha256(data).hexdigest()

        existing = self._detector.find(sha256)
        if existing is not None:
            return IngestionResult(
                paper_id=existing,
                duplicate=True,
                manifest=read_manifest(self._workspace.paper_dir(existing)),
            )

        paper_id = self._workspace.new_paper_id()
        paper_dir = self._workspace.paper_dir(paper_id)
        paper_dir.mkdir(parents=True)
        tmp_path = paper_dir / f".upload_{uuid.uuid4().hex}.part"
        try:
            tmp_path.write_bytes(data)
            os.replace(tmp_path, paper_dir / ORIGINAL_PDF_FILENAME)
        finally:
            tmp_path.unlink(missing_ok=True)
        manifest = PaperManifest(
            paper_id=paper_id,
            source_type=SourceType.LOCAL_FILE,
            source_url=None,
            original_filename=filename,
            file_sha256=sha256,
            status=PaperStatus.DOWNLOADED,
        )
        write_manifest(paper_dir, manifest)
        return IngestionResult(paper_id=paper_id, duplicate=False, manifest=manifest)

    def _validate_upload(self, data: bytes) -> None:
        max_bytes = self._settings.MAX_PDF_MB * 1024 * 1024
        if len(data) > max_bytes:
            raise ValidationError(
                f"文件超过大小上限（{self._settings.MAX_PDF_MB} MB）",
                detail={"size_bytes": len(data)},
            )
        if not data.startswith(PDF_MAGIC_HEADER):
            raise ValidationError("文件不是有效的 PDF（缺少 %PDF- 文件头）")

    @staticmethod
    def _report(
        on_progress: ProgressCallback | None, status: JobStatus, progress: int, step: str
    ) -> None:
        if on_progress is not None:
            on_progress(status, progress, step)
