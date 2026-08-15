"""ParsingService: parse -> normalize -> section parse -> chunk, all persisted."""

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from paperlens.core.config import Settings
from paperlens.core.constants import (
    CHUNKS_FILENAME,
    NORMALIZED_DIRNAME,
    ORIGINAL_PDF_FILENAME,
    PARSED_DIRNAME,
    PARSED_MD_FILENAME,
)
from paperlens.core.exceptions import ParseError
from paperlens.domain.enums import JobStatus, PaperStatus
from paperlens.domain.models import ParsedDocument
from paperlens.domain.protocols import DocumentParser
from paperlens.services.ingestion.service import read_manifest, write_manifest
from paperlens.services.parsing.normalizer import DocumentNormalizer
from paperlens.services.retrieval.chunker import Chunker, write_chunks
from paperlens.services.retrieval.section_parser import parse_sections
from paperlens.services.workspace import WorkspaceManager

ProgressCallback = Callable[[JobStatus, int, str], None]


class ParsingService:
    """Runs the Phase-3 pipeline for one paper, persisting every artifact."""

    def __init__(
        self,
        settings: Settings,
        workspace: WorkspaceManager,
        parser: DocumentParser,
    ) -> None:
        self._settings = settings
        self._workspace = workspace
        self._parser = parser
        self._normalizer = DocumentNormalizer()
        self._chunker = Chunker(settings)

    async def parse_pdf(
        self, paper_id: str, on_progress: ProgressCallback | None = None
    ) -> ParsedDocument:
        """MinerU subprocess step (PARSING)."""
        paper_dir = self._workspace.paper_dir(paper_id)
        pdf_path = paper_dir / ORIGINAL_PDF_FILENAME
        if not pdf_path.is_file():
            raise ParseError(
                "找不到原始 PDF 文件",
                code="SOURCE_PDF_MISSING",
                retryable=False,
                detail={"paper_id": paper_id},
            )
        self._report(on_progress, JobStatus.PARSING, 35, "MinerU 解析 PDF")
        parsed = await self._parser.parse(pdf_path, paper_dir / PARSED_DIRNAME)
        self._update_manifest(paper_dir, parsed, PaperStatus.PARSING)
        return parsed

    def normalize_document(
        self, paper_id: str, on_progress: ProgressCallback | None = None
    ) -> tuple[int, int]:
        """Normalize + section parse + chunk (NORMALIZING); returns counts."""
        paper_dir = self._workspace.paper_dir(paper_id)
        parsed_md = paper_dir / PARSED_DIRNAME / PARSED_MD_FILENAME
        if not parsed_md.is_file():
            raise ParseError(
                "找不到解析产物 document.md",
                code="PARSED_MD_MISSING",
                retryable=False,
                detail={"paper_id": paper_id},
            )
        self._report(on_progress, JobStatus.NORMALIZING, 45, "标准化与分块")
        normalized = self._normalizer.normalize(parsed_md, paper_dir / NORMALIZED_DIRNAME)
        text = normalized.path.read_text(encoding="utf-8")
        sections = parse_sections(text)
        chunks = self._chunker.chunk(sections, text)
        write_chunks(paper_dir / NORMALIZED_DIRNAME / CHUNKS_FILENAME, chunks)

        manifest = read_manifest(paper_dir)
        manifest.status = PaperStatus.PARSED
        manifest.updated_at = datetime.now()
        write_manifest(paper_dir, manifest)
        return len(sections), len(chunks)

    def _update_manifest(
        self, paper_dir: Path, parsed: ParsedDocument, status: PaperStatus
    ) -> None:
        manifest = read_manifest(paper_dir)
        manifest.parser = parsed.parser
        manifest.parser_version = parsed.parser_version
        manifest.status = status
        manifest.updated_at = datetime.now()
        write_manifest(paper_dir, manifest)

    @staticmethod
    def _report(
        on_progress: ProgressCallback | None, status: JobStatus, progress: int, step: str
    ) -> None:
        if on_progress is not None:
            on_progress(status, progress, step)
