"""Paper import request/response DTOs."""

from pydantic import BaseModel, Field

from paperlens.domain.models import CatalogEntry, PaperManifest


class ImportUrlRequest(BaseModel):
    url: str = Field(min_length=1, max_length=4096)


class ImportAcceptedResponse(BaseModel):
    """202 response for an accepted import. Final outcome lives on the job record."""

    job_id: str
    paper_id: str | None = None
    duplicate: bool = False


class PaperDetailResponse(BaseModel):
    """Catalog row + manifest for the paper detail page."""

    entry: CatalogEntry | None
    manifest: PaperManifest


class ReanalyzeResponse(BaseModel):
    job_id: str
    paper_id: str
