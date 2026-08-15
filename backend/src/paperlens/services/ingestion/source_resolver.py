"""SourceResolverChain: first matching resolver wins; rejects non-http(s) URLs."""

from urllib.parse import urlparse

from paperlens.core.exceptions import SourceResolveError
from paperlens.domain.models import ResolvedSource
from paperlens.domain.protocols import SourceResolver


class SourceResolverChain:
    """Ordered chain of resolvers; the first `can_handle` match resolves the URL."""

    def __init__(self, resolvers: list[SourceResolver]) -> None:
        self._resolvers = resolvers

    async def resolve(self, url: str) -> ResolvedSource:
        url = url.strip()
        parsed = urlparse(url) if url else None
        if parsed is None or parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise SourceResolveError(
                "链接格式不正确：仅支持 http/https URL",
                code="SOURCE_INVALID",
                retryable=False,
                http_status=400,
                detail={"url": url},
            )
        for resolver in self._resolvers:
            if resolver.can_handle(url):
                return await resolver.resolve(url)
        raise SourceResolveError(
            "不支持的来源链接",
            code="SOURCE_UNSUPPORTED",
            retryable=False,
            http_status=400,
            detail={"url": url},
        )
