"""Section tree and retrieval chunks produced from a parsed document."""

from pydantic import BaseModel, Field


class DocumentSection(BaseModel):
    """One heading in the section tree parsed from normalized Markdown."""

    section_id: str
    heading: str
    level: int = Field(ge=0)  # 0 = synthetic front matter section
    content: str
    parent_id: str | None = None
    order: int = Field(ge=0)


class DocumentChunk(BaseModel):
    """A retrieval unit. chunk_id is the evidence anchor for LLM citations."""

    chunk_id: str
    section_id: str
    section_heading: str
    content: str
    order: int = Field(ge=0)
    char_start: int | None = Field(default=None, ge=0)
    char_end: int | None = Field(default=None, ge=0)
