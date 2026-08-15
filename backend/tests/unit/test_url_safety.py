"""SSRF protection: blocked hosts/IPs, scheme allowlist, DNS resolution checks."""

import socket

import pytest

from paperlens.core.exceptions import DownloadError
from paperlens.services.ingestion import url_safety
from paperlens.services.ingestion.url_safety import ensure_url_safe

_PUBLIC_ADDRINFO = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]


def _fake_getaddrinfo(ip: str):
    def fake(host: str, port: int) -> list[tuple]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]

    return fake


class TestSchemeAndHostBlocking:
    @pytest.mark.parametrize(
        "url",
        [
            "file:///etc/passwd",
            "ftp://example.com/x.pdf",
            "gopher://example.com/",
        ],
    )
    async def test_non_http_schemes_rejected(self, url: str) -> None:
        with pytest.raises(DownloadError) as exc_info:
            await ensure_url_safe(url)
        assert exc_info.value.code == "SSRF_BLOCKED"

    @pytest.mark.parametrize(
        "url",
        [
            "http://localhost/x.pdf",
            "http://foo.localhost/x.pdf",
            "http://127.0.0.1/x.pdf",
            "http://127.5.6.7/x.pdf",
            "http://[::1]/x.pdf",
            "http://0.0.0.0/x.pdf",
            "http://169.254.169.254/latest/meta-data",
            "http://10.0.0.1/x.pdf",
            "http://172.16.0.1/x.pdf",
            "http://172.31.255.255/x.pdf",
            "http://192.168.1.1/x.pdf",
        ],
    )
    async def test_ip_literals_and_localhost_rejected(self, url: str) -> None:
        with pytest.raises(DownloadError) as exc_info:
            await ensure_url_safe(url)
        assert exc_info.value.code == "SSRF_BLOCKED"
        assert exc_info.value.retryable is False

    async def test_public_ip_literal_allowed(self) -> None:
        await ensure_url_safe("http://172.15.0.1/x.pdf")  # outside 172.16/12
        await ensure_url_safe("http://93.184.216.34/x.pdf")


class TestDnsResolution:
    async def test_public_domain_allowed(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(url_safety, "_getaddrinfo", _fake_getaddrinfo("93.184.216.34"))
        await ensure_url_safe("https://example.com/paper.pdf")

    async def test_domain_resolving_to_private_ip_rejected(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(url_safety, "_getaddrinfo", _fake_getaddrinfo("192.168.1.10"))
        with pytest.raises(DownloadError) as exc_info:
            await ensure_url_safe("https://evil.example.com/paper.pdf")
        assert exc_info.value.code == "SSRF_BLOCKED"

    async def test_domain_resolving_to_loopback_rejected(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(url_safety, "_getaddrinfo", _fake_getaddrinfo("127.0.0.1"))
        with pytest.raises(DownloadError):
            await ensure_url_safe("https://evil.example.com/paper.pdf")

    async def test_dns_failure_is_retryable(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def failing(host: str, port: int) -> list[tuple]:
            raise socket.gaierror("name resolution failed")

        monkeypatch.setattr(url_safety, "_getaddrinfo", failing)
        with pytest.raises(DownloadError) as exc_info:
            await ensure_url_safe("https://unresolvable.example.com/")
        assert exc_info.value.retryable is True
