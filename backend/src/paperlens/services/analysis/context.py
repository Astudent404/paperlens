"""Evidence context formatting for stage prompts.

Chunk content is treated strictly as data (prompt-injection guard, R8): the
only framing we add is the chunk_id / section headers the model must cite.
"""

from paperlens.domain.models import DocumentChunk


def format_chunks(chunks: list[DocumentChunk]) -> str:
    """Format chunks as the {{document_chunks}} prompt variable."""
    return "\n\n".join(
        f"[chunk_id={chunk.chunk_id}]\n[section={chunk.section_heading}]\n{chunk.content}"
        for chunk in chunks
    )
