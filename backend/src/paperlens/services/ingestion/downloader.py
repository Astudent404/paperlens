"""PDF downloader: SSRF-checked per hop, streaming, size-capped, atomic, retried."""

import asyncio
import hashlib
import os
import uuid
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urljoin

import httpx

from paperlens.core.config import Settings
from paperlens.core.constants import MAX_REDIRECTS, PDF_MAGIC_HEADER, USER_AGENT
from paperlens.core.exceptions import DownloadError
from paperlens.core.logging import get_logger
from paperlens.services.ingestion.url_safety import ensure_url_safe
from paperlens.services.workspace import WorkspaceManager

logger = get_logger(__name__)

_CHUNK_SIZE = 65536


@dataclass(frozen=True)
class DownloadResult:
    path: Path
    sha256: str
    size_bytes: int
    final_url: str


class Downloader:
    """Downloads a PDF to a workspace temp file, validates it, then atomic-moves it."""

    def __init__(
        self,
        settings: Settings,
        workspace: WorkspaceManager,
        *,
        max_bytes: int | None = None,
        backoff_base_seconds: float = 0.5,
    ) -> None:
        self._settings = settings
        self._workspace = workspace
        self._max_bytes = max_bytes if max_bytes is not None else settings.MAX_PDF_MB * 1024 * 1024
        self._backoff_base = backoff_base_seconds

    async def download(self, url: str, destination: Path) -> DownloadResult:
        """Download with retries on network errors and 5xx (exponential backoff)."""
        last_error: DownloadError | None = None
        for attempt in range(self._settings.DOWNLOAD_RETRIES):
            try:
                return await self._attempt(url, destination)
            except DownloadError as exc:
                if not exc.retryable:
                    raise
                last_error = exc
            except (httpx.HTTPError, OSError) as exc:
                last_error = DownloadError(f"网络错误：{exc}", retryable=True)
            if attempt < self._settings.DOWNLOAD_RETRIES - 1:
                await asyncio.sleep(self._backoff_base * (2**attempt))
        assert last_error is not None
        raise last_error

    async def _attempt(self, url: str, destination: Path) -> DownloadResult:
        self._workspace.tmp_dir.mkdir(parents=True, exist_ok=True)
        tmp_path = self._workspace.tmp_dir / f"dl_{uuid.uuid4().hex}.part"
        try:
            final_url, sha256, size = await self._stream_following_redirects(url, tmp_path)
            self._verify_pdf_magic(tmp_path)
            os.replace(tmp_path, destination)
            return DownloadResult(
                path=destination, sha256=sha256, size_bytes=size, final_url=final_url
            )
        finally:
            tmp_path.unlink(missing_ok=True)

    async def _stream_following_redirects(self, url: str, tmp_path: Path) -> tuple[str, str, int]:
        """Stream the response body to tmp_path, following redirects manually so
        every hop is re-checked against the SSRF rules."""
        timeout = httpx.Timeout(self._settings.DOWNLOAD_TIMEOUT_SECONDS)
        headers = {"User-Agent": USER_AGENT}
        async with httpx.AsyncClient(timeout=timeout, headers=headers) as client:
            current = url
            for _ in range(MAX_REDIRECTS + 1):
                await ensure_url_safe(current)
                async with client.stream("GET", current) as response:
                    redirect = response.headers.get("location")
                    if response.is_redirect and redirect:
                        current = urljoin(current, redirect)
                        continue
                    self._check_status(response, current)
                    self._check_content_length(response, current)
                    self._log_content_type(response, current)
                    sha256, size = await self._write_stream(response, tmp_path, current)
                    return current, sha256, size
        raise DownloadError("重定向次数过多", retryable=False, detail={"url": url})

    def _check_status(self, response: httpx.Response, url: str) -> None:
        if response.is_success:
            return
        status = response.status_code
        raise DownloadError(
            f"下载失败：HTTP {status}",
            retryable=status >= 500,
            detail={"url": url, "status": status},
        )

    def _check_content_length(self, response: httpx.Response, url: str) -> None:
        content_length = response.headers.get("content-length")
        if content_length and content_length.isdigit() and int(content_length) > self._max_bytes:
            raise DownloadError(
                f"PDF 超过大小上限（{self._settings.MAX_PDF_MB} MB）",
                code="PDF_TOO_LARGE",
                retryable=False,
                http_status=413,
                detail={"url": url, "content_length": int(content_length)},
            )

    def _log_content_type(self, response: httpx.Response, url: str) -> None:
        content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
        if content_type and content_type not in ("application/pdf", "application/octet-stream"):
            logger.warning(
                "unexpected content-type %s for %s; trusting magic header", content_type, url
            )

    async def _write_stream(
        self, response: httpx.Response, tmp_path: Path, url: str
    ) -> tuple[str, int]:
        sha256 = hashlib.sha256()
        size = 0
        with tmp_path.open("wb") as handle:
            async for chunk in response.aiter_bytes(_CHUNK_SIZE):
                size += len(chunk)
                if size > self._max_bytes:
                    raise DownloadError(
                        f"PDF 超过大小上限（{self._settings.MAX_PDF_MB} MB）",
                        code="PDF_TOO_LARGE",
                        retryable=False,
                        http_status=413,
                        detail={"url": url, "size_bytes": size},
                    )
                sha256.update(chunk)
                handle.write(chunk)
        return sha256.hexdigest(), size

    def _verify_pdf_magic(self, path: Path) -> None:
        with path.open("rb") as handle:
            header = handle.read(len(PDF_MAGIC_HEADER))
        if header != PDF_MAGIC_HEADER:
            raise DownloadError(
                "下载的内容不是有效的 PDF 文件",
                code="NOT_A_PDF",
                retryable=False,
                http_status=400,
            )
