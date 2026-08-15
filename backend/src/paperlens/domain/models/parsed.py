"""ParsedDocument: normalized result of a DocumentParser run."""

from pathlib import Path

from pydantic import BaseModel


class ParsedDocument(BaseModel):
    """Locator + metadata for parser output persisted under papers/<paper_id>/parsed/."""

    markdown_path: Path
    assets_dir: Path | None = None
    parser: str
    parser_version: str | None = None
    page_count: int | None = None
    markdown_char_count: int | None = None
