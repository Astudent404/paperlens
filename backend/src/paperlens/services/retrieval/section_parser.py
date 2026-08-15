"""SectionParser: ATX headings -> DocumentSection tree.

Fence (` ``` `/`~~~`) and `$$` math state is tracked so `#` characters inside
code or math blocks are never mistaken for headings. Content before the first
heading goes into a synthetic level-0 section "(front matter)".
"""

import re

from paperlens.core.constants import FRONT_MATTER_HEADING
from paperlens.domain.models import DocumentSection

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_FENCE_PREFIXES = ("```", "~~~")


def parse_sections(text: str) -> list[DocumentSection]:
    """Parse normalized markdown into an ordered, parent-linked section list."""
    lines = text.split("\n")
    headings = _find_headings(lines)

    sections: list[DocumentSection] = []
    order = 0

    first_heading_line = headings[0][0] if headings else len(lines)
    front_matter = "\n".join(lines[:first_heading_line]).strip("\n")
    if front_matter.strip():
        sections.append(
            DocumentSection(
                section_id="sec_000",
                heading=FRONT_MATTER_HEADING,
                level=0,
                content=front_matter,
                parent_id=None,
                order=0,
            )
        )
        order = 1

    stack: list[tuple[int, str]] = []  # (level, section_id)
    for index, (line_index, level, title) in enumerate(headings):
        end = headings[index + 1][0] if index + 1 < len(headings) else len(lines)
        content = "\n".join(lines[line_index + 1 : end]).strip("\n")
        while stack and stack[-1][0] >= level:
            stack.pop()
        section_id = f"sec_{order:03d}"
        sections.append(
            DocumentSection(
                section_id=section_id,
                heading=title,
                level=level,
                content=content,
                parent_id=stack[-1][1] if stack else None,
                order=order,
            )
        )
        stack.append((level, section_id))
        order += 1
    return sections


def _find_headings(lines: list[str]) -> list[tuple[int, int, str]]:
    """Return (line_index, level, title) for each real heading line."""
    headings: list[tuple[int, int, str]] = []
    fence: str | None = None
    in_math = False
    for index, line in enumerate(lines):
        stripped = line.strip()
        if fence is not None:
            if stripped.startswith(fence):
                fence = None
            continue
        if in_math:
            if stripped.count("$$") % 2 == 1:
                in_math = False
            continue
        if stripped.startswith(_FENCE_PREFIXES):
            fence = stripped[:3]
            continue
        if stripped.count("$$") % 2 == 1:
            in_math = True
            continue
        match = _HEADING_RE.match(line)
        if match:
            headings.append((index, len(match.group(1)), match.group(2)))
    return headings
