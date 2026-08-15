"""Downloader: streaming, SSRF per hop, retries, size caps, magic validation."""

import hashlib
import socket
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
import respx

from paperlens.core.config import Settings
from paperlens.core.exceptions import DownloadError
from paperlens.services.ingestion import url_safety
from paperlens.services.ingestion.downloader import Downloader
from paperlens.services.workspace import WorkspaceManager

PDF_BYTES = b"%PDF-1.7 fake body for tests\n%%EOF"
PDF_SHA256 = hashlib.sha256(PDF_BYTES).hexdigest()


@pytest.fixture(autouse=True)
def fake_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    """All test domains resolve to a public IP."""

    def fake_getaddrinfo(host: str, port: int) -> list[tuple]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]

    monkeypatch.setattr(url_safety, "_getaddrinfo", fake_getaddrinfo)


@pytest.fixture
def downloader(tmp_path: Path) -> Downloader:
    settings = Settings(_env_file=None, WORKSPACE_DIR=tmp_path / "workspace")
    workspace = WorkspaceManager(settings)
    workspace.initialize()
    return Downloader(settings, workspace, backoff_base_seconds=0.001)


def _dest(tmp_path: Path) -> Path:
    return tmp_path / "out" / "paper.pdf"


async def test_success(
    respx_mock: respx.Router, downloader: Downloader, tmp_path: Path
) -> None:
    respx_mock.get("https://arxiv.org/pdf/2101.12345").respond(200, content=PDF_BYTES)
    dest = _dest(tmp_path)
    dest.parent.mkdir()
    result = await downloader.download("https://arxiv.org/pdf/2101.12345", dest)
    assert result.path == dest
    assert result.sha256 == PDF_SHA256
    assert result.size_bytes == len(PDF_BYTES)
    assert result.final_url == "https://arxiv.org/pdf/2101.12345"
    assert dest.read_bytes() == PDF_BYTES


async def test_404_not_retryable(
    respx_mock: respx.Router, downloader: Downloader, tmp_path: Path
) -> None:
    route = respx_mock.get("https://example.com/missing.pdf").respond(404)
    with pytest.raises(DownloadError) as exc_info:
        await downloader.download("https://example.com/missing.pdf", _dest(tmp_path))
    assert exc_info.value.retryable is False
    assert route.call_count == 1


async def test_500_retried_then_success(
    respx_mock: respx.Router, downloader: Downloader, tmp_path: Path
) -> None:
    route = respx_mock.get("https://example.com/flaky.pdf").mock(
        side_effect=[httpx.Response(500), httpx.Response(200, content=PDF_BYTES)]
    )
    dest = _dest(tmp_path)
    dest.parent.mkdir()
    result = await downloader.download("https://example.com/flaky.pdf", dest)
    assert result.sha256 == PDF_SHA256
    assert route.call_count == 2


async def test_network_error_retried(
    respx_mock: respx.Router, downloader: Downloader, tmp_path: Path
) -> None:
    route = respx_mock.get("https://example.com/netfail.pdf").mock(
        side_effect=[httpx.ConnectError("boom"), httpx.Response(200, content=PDF_BYTES)]
    )
    dest = _dest(tmp_path)
    dest.parent.mkdir()
    result = await downloader.download("https://example.com/netfail.pdf", dest)
    assert result.sha256 == PDF_SHA256
    assert route.call_count == 2


async def test_500_exhausts_retries(respx_mock: respx.Router, tmp_path: Path) -> None:
    settings = Settings(_env_file=None, WORKSPACE_DIR=tmp_path / "workspace", DOWNLOAD_RETRIES=2)
    workspace = WorkspaceManager(settings)
    workspace.initialize()
    downloader = Downloader(settings, workspace, backoff_base_seconds=0.001)
    respx_mock.get("https://example.com/down.pdf").respond(500)
    with pytest.raises(DownloadError) as exc_info:
        await downloader.download("https://example.com/down.pdf", _dest(tmp_path))
    assert exc_info.value.retryable is True


async def test_content_length_too_large_rejected(respx_mock: respx.Router, tmp_path: Path) -> None:
    settings = Settings(_env_file=None, WORKSPACE_DIR=tmp_path / "workspace")
    workspace = WorkspaceManager(settings)
    workspace.initialize()
    downloader = Downloader(settings, workspace, max_bytes=8, backoff_base_seconds=0.001)
    respx_mock.get("https://example.com/big.pdf").respond(200, content=PDF_BYTES)
    with pytest.raises(DownloadError) as exc_info:
        await downloader.download("https://example.com/big.pdf", _dest(tmp_path))
    assert exc_info.value.code == "PDF_TOO_LARGE"


async def test_stream_overrun_rejected(respx_mock: respx.Router, tmp_path: Path) -> None:
    """Body exceeds the cap mid-stream (no usable Content-Length)."""
    settings = Settings(_env_file=None, WORKSPACE_DIR=tmp_path / "workspace")
    workspace = WorkspaceManager(settings)
    workspace.initialize()
    downloader = Downloader(settings, workspace, max_bytes=16, backoff_base_seconds=0.001)

    async def body() -> AsyncIterator[bytes]:
        yield b"%PDF-" + b"x" * 8
        yield b"y" * 64

    respx_mock.get("https://example.com/chunked.pdf").respond(200, content=body())
    with pytest.raises(DownloadError) as exc_info:
        await downloader.download("https://example.com/chunked.pdf", _dest(tmp_path))
    assert exc_info.value.code == "PDF_TOO_LARGE"


async def test_non_pdf_magic_rejected(
    respx_mock: respx.Router, downloader: Downloader, tmp_path: Path
) -> None:
    respx_mock.get("https://example.com/fake.pdf").respond(
        200, content=b"<html>not a pdf</html>", headers={"content-type": "text/html"}
    )
    with pytest.raises(DownloadError) as exc_info:
        await downloader.download("https://example.com/fake.pdf", _dest(tmp_path))
    assert exc_info.value.code == "NOT_A_PDF"
    assert exc_info.value.retryable is False


async def test_wrong_content_type_still_accepted_when_magic_ok(
    respx_mock: respx.Router, downloader: Downloader, tmp_path: Path
) -> None:
    respx_mock.get("https://example.com/weird.pdf").respond(
        200, content=PDF_BYTES, headers={"content-type": "text/html"}
    )
    dest = _dest(tmp_path)
    dest.parent.mkdir()
    result = await downloader.download("https://example.com/weird.pdf", dest)
    assert result.sha256 == PDF_SHA256


async def test_redirect_to_private_network_blocked(
    respx_mock: respx.Router, downloader: Downloader, tmp_path: Path
) -> None:
    respx_mock.get("https://example.com/redir.pdf").respond(
        302, headers={"location": "http://127.0.0.1/internal.pdf"}
    )
    with pytest.raises(DownloadError) as exc_info:
        await downloader.download("https://example.com/redir.pdf", _dest(tmp_path))
    assert exc_info.value.code == "SSRF_BLOCKED"


async def test_redirect_to_public_followed(
    respx_mock: respx.Router, downloader: Downloader, tmp_path: Path
) -> None:
    respx_mock.get("https://example.com/redir.pdf").respond(
        302, headers={"location": "https://cdn.example.com/paper.pdf"}
    )
    respx_mock.get("https://cdn.example.com/paper.pdf").respond(200, content=PDF_BYTES)
    dest = _dest(tmp_path)
    dest.parent.mkdir()
    result = await downloader.download("https://example.com/redir.pdf", dest)
    assert result.sha256 == PDF_SHA256
    assert result.final_url == "https://cdn.example.com/paper.pdf"
