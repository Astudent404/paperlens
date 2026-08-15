"""arXiv URL resolver: abs/pdf pages, new-style and old-style identifiers."""

import re
from urllib.parse import urlparse

from paperlens.core.exceptions import SourceResolveError
from paperlens.domain.enums import SourceType
from paperlens.domain.models import ResolvedSource

ARXIV_HOSTS = {"arxiv.org", "www.arxiv.org"}

# New style: 2101.12345 / 2101.12345v2 (since 2007, 4 or 5 digits after the dot).
# Old style: cs/0501001, math.GT/0309136 (archive[/subject-class]/7 digits).
_NEW_ID = r"\d{4}\.\d{4,5}"
_OLD_ID = r"[a-z-]+(?:\.[A-Z]{2})?/\d{7}"
_ARXIV_ID_RE = re.compile(rf"^(?:{_NEW_ID}|{_OLD_ID})(?:v\d+)?$")

_ABS_RE = re.compile(r"^/abs/(.+)$")
_PDF_RE = re.compile(r"^/pdf/(.+?)(?:\.pdf)?$")


def _invalid(message: str, url: str) -> SourceResolveError:
    return SourceResolveError(
        message,
        code="SOURCE_INVALID",
        retryable=False,
        http_status=400,
        detail={"url": url},
    )


class ArxivResolver:
    """Resolves arxiv.org abs/pdf URLs to a canonical abs page + PDF download URL."""

    def can_handle(self, url: str) -> bool:
        try:
            host = urlparse(url).hostname
        except ValueError:
            return False
        return host in ARXIV_HOSTS if host else False

    async def resolve(self, url: str) -> ResolvedSource:
        parsed = urlparse(url)
        match = _ABS_RE.match(parsed.path) or _PDF_RE.match(parsed.path)
        if match is None:
            raise _invalid("无法识别的 arXiv 链接格式（仅支持 /abs/ 或 /pdf/ 页面）", url)
        arxiv_id = match.group(1)
        if not _ARXIV_ID_RE.fullmatch(arxiv_id):
            raise _invalid(f"非法的 arXiv ID：{arxiv_id}", url)
        return ResolvedSource(
            source_type=SourceType.ARXIV,
            original_url=url,
            canonical_url=f"https://arxiv.org/abs/{arxiv_id}",
            pdf_url=f"https://arxiv.org/pdf/{arxiv_id}",
            arxiv_id=arxiv_id,
        )
