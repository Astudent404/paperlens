"""SSRF protection: scheme allowlist + private/loopback/link-local address rejection."""

import asyncio
import ipaddress
import socket
from urllib.parse import urlparse

from paperlens.core.exceptions import DownloadError

_BLOCKED_HOSTNAMES = {"localhost"}
_BLOCKED_SUFFIXES = (".localhost", ".local", ".internal")


def _ssrf(detail: str, url: str) -> DownloadError:
    return DownloadError(
        f"目标地址不允许访问：{detail}",
        code="SSRF_BLOCKED",
        retryable=False,
        http_status=400,
        detail={"url": url},
    )


def _is_blocked_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip.is_loopback  # 127.0.0.0/8, ::1
        or ip.is_private  # 10/8, 172.16/12, 192.168/16, ULA
        or ip.is_link_local  # 169.254.0.0/16, fe80::/10
        or ip.is_unspecified  # 0.0.0.0, ::
        or ip.is_reserved
        or ip.is_multicast
    )


def validate_hostname(hostname: str, url: str) -> None:
    """Reject blocked hostnames and IP literals pointing at non-public addresses."""
    host = hostname.strip().lower().rstrip(".")
    if host in _BLOCKED_HOSTNAMES or host.endswith(_BLOCKED_SUFFIXES):
        raise _ssrf("本机主机名", url)
    try:
        ip = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return  # regular domain name; validated after DNS resolution
    if _is_blocked_ip(ip):
        raise _ssrf(f"内网/保留地址 {ip}", url)


def _getaddrinfo(host: str, port: int) -> list[tuple]:
    """DNS resolution isolated for testability (tests patch this function)."""
    return socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)


async def resolve_and_validate(hostname: str, port: int, url: str) -> None:
    """Resolve a domain and require every resulting address to be public."""
    try:
        infos = await asyncio.to_thread(_getaddrinfo, hostname, port)
    except OSError as exc:
        raise DownloadError(
            f"域名解析失败：{hostname}",
            retryable=True,
            detail={"url": url, "error": str(exc)},
        ) from exc
    if not infos:
        raise DownloadError(f"域名解析失败：{hostname}", retryable=True, detail={"url": url})
    for info in infos:
        sockaddr = info[4]
        ip = ipaddress.ip_address(str(sockaddr[0]))
        if _is_blocked_ip(ip):
            raise _ssrf(f"域名解析到内网/保留地址 {ip}", url)


async def ensure_url_safe(url: str) -> None:
    """Full SSRF check for one request URL (call again after every redirect)."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise _ssrf(f"不支持的协议 {parsed.scheme or '(缺失)'}", url)
    if not parsed.hostname:
        raise _ssrf("缺少主机名", url)
    validate_hostname(parsed.hostname, url)
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    await resolve_and_validate(parsed.hostname, port, url)
