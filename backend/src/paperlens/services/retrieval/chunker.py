"""Chunker: sections -> retrieval chunks with block-atomic splitting.

Splitting units are paragraphs, table blocks, $$ math blocks and fenced code
blocks; tables/math/code are never cut. A single block larger than 1.5x the
target is hard-split at line boundaries (character cut as the last resort).
Overlap reuses whole trailing blocks of the previous chunk. Short sections may
share a chunk, but a chunk never spans more than 3 sections.
"""

import json
import os
import uuid
from dataclasses import dataclass
from pathlib import Path

from paperlens.core.config import Settings
from paperlens.domain.models import DocumentChunk, DocumentSection

_MAX_SECTIONS_PER_CHUNK = 3
_FENCE_PREFIXES = ("```", "~~~")


@dataclass(frozen=True)
class _Block:
    text: str
    section: DocumentSection


class Chunker:
    """Packs section content blocks into size-bounded, overlapping chunks."""

    def __init__(self, settings: Settings) -> None:
        self._target = settings.CHUNK_TARGET_CHARS
        self._overlap = settings.CHUNK_OVERLAP_CHARS

    def chunk(self, sections: list[DocumentSection], full_text: str = "") -> list[DocumentChunk]:
        heading_paths = _heading_path_map(sections)
        chunks: list[DocumentChunk] = []
        current: list[_Block] = []
        carry: list[str] = []  # overlap blocks from the previous chunk
        search_from = 0  # running offset into full_text for char ranges

        def emit() -> None:
            nonlocal carry, search_from
            if not current:
                return
            first = current[0]
            own_text = "\n\n".join(block.text for block in current)
            content = "\n\n".join([*carry, own_text]) if carry else own_text
            char_start: int | None = None
            char_end: int | None = None
            if full_text:
                start = full_text.find(current[0].text, search_from)
                end_at = full_text.find(current[-1].text, search_from)
                if start != -1 and end_at != -1:
                    char_start = start
                    char_end = end_at + len(current[-1].text)
                    search_from = char_end
            chunks.append(
                DocumentChunk(
                    chunk_id=f"chk_{len(chunks):04d}",
                    section_id=first.section.section_id,
                    section_heading=heading_paths[first.section.section_id],
                    content=content,
                    order=len(chunks),
                    char_start=char_start,
                    char_end=char_end,
                )
            )
            carry = self._overlap_tail([block.text for block in current])

        for section in sections:
            for text in _split_blocks(section.content):
                block = _Block(text=text, section=section)
                if len(text) > self._target * 1.5:
                    emit()
                    current = []
                    for piece in self._hard_split(text):
                        current = [_Block(text=piece, section=section)]
                        emit()
                        carry = []
                    current = []
                    continue
                would_exceed = self._content_length(current) + len(text) > self._target
                new_section = section.section_id not in {b.section.section_id for b in current}
                section_limit = self._section_count(current) >= _MAX_SECTIONS_PER_CHUNK
                # Front matter (level 0) never merges with real sections: its
                # heading would misattribute the merged content.
                front_matter_boundary = section.level == 0 or (
                    current and current[0].section.level == 0
                )
                if current and (
                    would_exceed or (new_section and (section_limit or front_matter_boundary))
                ):
                    emit()
                    current = []
                current.append(block)
        emit()
        return chunks

    def _content_length(self, blocks: list[_Block]) -> int:
        return sum(len(block.text) for block in blocks) + 2 * max(0, len(blocks) - 1)

    @staticmethod
    def _section_count(blocks: list[_Block]) -> int:
        return len({block.section.section_id for block in blocks})

    def _overlap_tail(self, texts: list[str]) -> list[str]:
        tail: list[str] = []
        size = 0
        for text in reversed(texts):
            if tail and size + len(text) > self._overlap:
                break
            if len(text) > self._overlap:
                break
            tail.insert(0, text)
            size += len(text)
        return tail

    def _hard_split(self, text: str) -> list[str]:
        """Split an oversized block at line boundaries; char-cut giant lines."""
        pieces: list[str] = []
        current: list[str] = []
        current_len = 0
        for line in text.split("\n"):
            if len(line) > self._target:
                if current:
                    pieces.append("\n".join(current))
                    current, current_len = [], 0
                for i in range(0, len(line), self._target):
                    pieces.append(line[i : i + self._target])
                continue
            if current and current_len + len(line) + 1 > self._target:
                pieces.append("\n".join(current))
                current, current_len = [], 0
            current.append(line)
            current_len += len(line) + 1
        if current:
            pieces.append("\n".join(current))
        return pieces or [text]


def _split_blocks(content: str) -> list[str]:
    """Split section content into atomic blocks (paragraph/table/math/code)."""
    blocks: list[str] = []
    current: list[str] = []
    fence: str | None = None
    in_math = False

    def flush() -> None:
        if current:
            blocks.append("\n".join(current))
            current.clear()

    for line in content.split("\n"):
        stripped = line.strip()
        if fence is not None:
            current.append(line)
            if stripped.startswith(fence):
                fence = None
                flush()
            continue
        if in_math:
            current.append(line)
            if stripped.count("$$") % 2 == 1:
                in_math = False
                flush()
            continue
        if stripped.startswith(_FENCE_PREFIXES):
            flush()
            fence = stripped[:3]
            current.append(line)
            continue
        if stripped.count("$$") % 2 == 1:
            flush()
            in_math = True
            current.append(line)
            continue
        if stripped == "":
            flush()
            continue
        if stripped.startswith("|"):
            if current and not current[-1].strip().startswith("|"):
                flush()
            current.append(line)
            continue
        if current and current[-1].strip().startswith("|"):
            flush()
        current.append(line)
    flush()
    return [block for block in blocks if block.strip()]


def _heading_path_map(sections: list[DocumentSection]) -> dict[str, str]:
    """Map section_id -> 'Parent / Child' heading chain."""
    by_id = {section.section_id: section for section in sections}

    def path(section: DocumentSection) -> str:
        parts = [section.heading]
        seen = {section.section_id}
        parent = by_id.get(section.parent_id) if section.parent_id else None
        while parent is not None and parent.section_id not in seen:
            parts.insert(0, parent.heading)
            seen.add(parent.section_id)
            parent = by_id.get(parent.parent_id) if parent.parent_id else None
        return " / ".join(parts)

    return {section.section_id: path(section) for section in sections}


def write_chunks(path: Path, chunks: list[DocumentChunk]) -> Path:
    """Atomically write chunks.json."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(f".{uuid.uuid4().hex}.tmp")
    tmp_path.write_text(
        json.dumps([chunk.model_dump() for chunk in chunks], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    os.replace(tmp_path, path)
    return path
