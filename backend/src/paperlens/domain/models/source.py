"""ResolvedSource: normalized output of a SourceResolver before download."""

from pydantic import BaseModel

from paperlens.domain.enums import SourceType


class ResolvedSource(BaseModel):
    """A source URL resolved to a directly downloadable PDF URL."""

    source_type: SourceType
    original_url: str
    canonical_url: str | None = None
    pdf_url: str
    arxiv_id: str | None = None
