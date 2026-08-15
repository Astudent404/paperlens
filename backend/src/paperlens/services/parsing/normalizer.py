"""DocumentNormalizer: conservative cleanup of parser markdown.

Rules: collapse 3+ blank lines to one, strip trailing whitespace, unify LF,
ensure ATX headings have a space after `#`, and rewrite asset references to a
stable relative path. Table blocks, $$ math blocks, fenced code blocks and
image syntax are never altered internally.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from paperlens.core.constants import MIN_MEANINGFUL_CHARS, NORMALIZED_MD_FILENAME

_HEADING_NO_SPACE_RE = re.compile(r"^(#{1,6})([^#\s].*)$")
_MD_IMAGE_RE = re.compile(r"(!\[[^\]]*\]\()([^)]+)(\))")
_HTML_IMG_RE = re.compile(r'(src=")([^"]+)(")')
_ASSET_PATH_RE = re.compile(r"^(?:\./)?(?:images|assets)/(.+)$")
_FENCE_PREFIXES = ("```", "~~~")


@dataclass(frozen=True)
class NormalizedDocument:
    path: Path
    char_count: int
    likely_scanned: bool


class DocumentNormalizer:
    """Normalizes parsed/document.md into normalized/document.md."""

    def __init__(self, min_meaningful_chars: int = MIN_MEANINGFUL_CHARS) -> None:
        self._min_meaningful_chars = min_meaningful_chars

    def normalize(
        self,
        markdown_path: Path,
        output_dir: Path,
        *,
        assets_prefix: str = "../parsed/assets",
    ) -> NormalizedDocument:
        raw = markdown_path.read_text(encoding="utf-8", errors="replace")
        text = raw.replace("\r\n", "\n").replace("\r", "\n")
        lines = self._normalize_lines(text.split("\n"), assets_prefix)
        normalized = "\n".join(lines).strip("\n") + "\n"

        output_dir.mkdir(parents=True, exist_ok=True)
        out_path = output_dir / NORMALIZED_MD_FILENAME
        out_path.write_text(normalized, encoding="utf-8")

        meaningful = len(re.sub(r"\s", "", normalized))
        return NormalizedDocument(
            path=out_path,
            char_count=len(normalized),
            likely_scanned=meaningful < self._min_meaningful_chars,
        )

    def _normalize_lines(self, lines: list[str], assets_prefix: str) -> list[str]:
        out: list[str] = []
        fence: str | None = None
        in_math = False
        blank_run = 0
        for line in lines:
            stripped = line.strip()

            if fence is not None:
                out.append(line)  # verbatim inside fenced code
                if stripped.startswith(fence):
                    fence = None
                continue
            if in_math:
                out.append(line)  # verbatim inside $$ math
                if stripped.count("$$") % 2 == 1:
                    in_math = False
                continue

            if stripped.startswith(_FENCE_PREFIXES):
                fence = stripped[:3]
                out.append(line.rstrip())
                blank_run = 0
                continue
            if stripped.count("$$") % 2 == 1:
                in_math = True
                out.append(line.rstrip())
                blank_run = 0
                continue
            if stripped == "":
                blank_run += 1
                if blank_run == 1:
                    out.append("")
                continue

            blank_run = 0
            normalized_line = self._normalize_content_line(line.rstrip(), assets_prefix)
            out.append(normalized_line)
        return out

    def _normalize_content_line(self, line: str, assets_prefix: str) -> str:
        heading = _HEADING_NO_SPACE_RE.match(line)
        if heading:
            line = f"{heading.group(1)} {heading.group(2)}"
        line = _MD_IMAGE_RE.sub(
            lambda m: m[1] + self._rewrite_asset(m[2], assets_prefix) + m[3], line
        )
        line = _HTML_IMG_RE.sub(
            lambda m: m[1] + self._rewrite_asset(m[2], assets_prefix) + m[3], line
        )
        return line

    @staticmethod
    def _rewrite_asset(path: str, assets_prefix: str) -> str:
        match = _ASSET_PATH_RE.match(path.strip())
        if match:
            return f"{assets_prefix}/{match.group(1)}"
        return path
