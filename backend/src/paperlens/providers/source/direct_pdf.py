"""Fallback resolver: treats any other http(s) URL as a direct PDF link."""

from paperlens.domain.enums import SourceType
from paperlens.domain.models import ResolvedSource


class DirectPdfResolver:
    """Handles any http(s) URL not claimed by a more specific resolver."""

    def can_handle(self, url: str) -> bool:
        return url.startswith(("http://", "https://"))

    async def resolve(self, url: str) -> ResolvedSource:
        return ResolvedSource(
            source_type=SourceType.DIRECT_PDF,
            original_url=url,
            canonical_url=None,
            pdf_url=url,
            arxiv_id=None,
        )
