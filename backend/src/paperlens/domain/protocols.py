"""The six replaceable interfaces (architecture doc §2). Only these are abstracted."""

from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path
from typing import Any, Protocol

from paperlens.domain.models import (
    CatalogEntry,
    DocumentChunk,
    LLMMessage,
    LLMResult,
    ParsedDocument,
    ResolvedSource,
)


class DocumentParser(Protocol):
    """Parses a PDF into normalized Markdown + assets (V1: MinerU CLI)."""

    async def parse(self, pdf_path: Path, output_dir: Path) -> ParsedDocument:
        """Parse pdf_path, writing outputs under output_dir. Returns the parsed locator."""
        ...


class LLMProvider(Protocol):
    """LLM access (V1: DeepSeek). Never raises raw SDK errors; raises LLMError."""

    async def generate(
        self,
        messages: Sequence[LLMMessage],
        *,
        max_tokens: int | None = None,
        temperature: float | None = None,
        json_mode: bool = False,
    ) -> LLMResult:
        """Free-form generation; json_mode requests a guaranteed-JSON response."""
        ...

    async def generate_json(
        self,
        messages: Sequence[LLMMessage],
        *,
        max_tokens: int | None = None,
    ) -> tuple[dict[str, Any], LLMResult]:
        """Structured generation; returns (parsed JSON object, raw result for usage)."""
        ...


class CatalogRepository(Protocol):
    """The library index (V1: library.csv). Atomic writes; never an analysis input."""

    def list_papers(
        self,
        *,
        search: str | None = None,
        status: str | None = None,
        category: str | None = None,
        year: int | None = None,
        sort: str = "imported_at_desc",
    ) -> list[CatalogEntry]:
        """Return catalog entries, optionally filtered and sorted."""
        ...

    def get_paper(self, paper_id: str) -> CatalogEntry | None:
        """Return one entry or None."""
        ...

    def upsert_paper(self, entry: CatalogEntry) -> None:
        """Insert or replace an entry, preserving the human-notes column."""
        ...

    def remove_paper(self, paper_id: str) -> None:
        """Remove an entry from the catalog."""
        ...

    def export(self, destination: Path) -> Path:
        """Write the catalog to destination; returns the written path."""
        ...


class JobRunner(Protocol):
    """Pipeline execution (V1: asyncio, concurrency=1, JSON state persistence)."""

    def submit(self, job_id: str, work: Callable[[], Awaitable[None]]) -> None:
        """Run work for a job under the concurrency semaphore; exceptions are
        caught and written back to the job record, never swallowed."""
        ...


class DocumentRetriever(Protocol):
    """Chunk retrieval for one analysis stage (V1: heading-priority + BM25).

    Implementations hold the chunk list (constructed per paper); each call
    ranks those chunks for one stage query.
    """

    def retrieve(
        self,
        query: str,
        *,
        top_k: int = 8,
        section_hints: Sequence[str] | None = None,
    ) -> list[DocumentChunk]:
        """Rank chunks for the query; section_hints boost matching headings."""
        ...


class SourceResolver(Protocol):
    """Resolves a user-supplied URL to a downloadable PDF (V1: arXiv, direct PDF)."""

    def can_handle(self, url: str) -> bool:
        """True when this resolver recognizes the URL."""
        ...

    async def resolve(self, url: str) -> ResolvedSource:
        """Resolve to a canonical/pdf URL pair without downloading."""
        ...
