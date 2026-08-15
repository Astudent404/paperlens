"""MinerUParser: DocumentParser implementation driving the MinerU CLI via subprocess.

CLI facts verified against the official docs (2026-08):
- `mineru -p <input> -o <output>` are the required arguments; `-m/--method [auto|txt|ocr]`
  defaults to auto; `-v/--version` prints the version and exits.
  https://opendatalab.github.io/MinerU/usage/cli_tools/
- Output tree: `<output>/<pdf_stem>/<method>/<pdf_stem>.md` plus an `images/` directory
  next to the markdown; image references inside the md are relative (`images/<hash>.jpg`).
  The exact layout varies by version (R2), so discovery uses globbing instead of fixed paths.
  https://opendatalab.github.io/MinerU/reference/output_files/
- macOS uses MPS acceleration automatically; no device flag exists in the current CLI.
"""

import asyncio
import re
import shutil
from contextlib import suppress
from pathlib import Path

from paperlens.core.config import Settings
from paperlens.core.constants import (
    ASSETS_DIRNAME,
    PARSED_MD_FILENAME,
    PARSED_RAW_DIRNAME,
)
from paperlens.core.exceptions import ParseError
from paperlens.core.logging import get_logger
from paperlens.domain.models import ParsedDocument

logger = get_logger(__name__)

_VERSION_TIMEOUT_SECONDS = 30
_TERMINATE_GRACE_SECONDS = 5
_STDERR_TAIL_CHARS = 500
_ASSETS_DIR_NAMES = ("images", "assets")


class MinerUParser:
    """Runs `mineru -p <pdf> -o <dir>` and collects the markdown + assets."""

    def __init__(self, settings: Settings) -> None:
        self._command = settings.MINERU_COMMAND
        self._timeout = settings.PARSE_TIMEOUT_SECONDS

    async def parse(self, pdf_path: Path, output_dir: Path) -> ParsedDocument:
        raw_dir = output_dir / PARSED_RAW_DIRNAME
        raw_dir.mkdir(parents=True, exist_ok=True)
        version = await self._probe_version()
        await self._run_mineru(pdf_path, raw_dir)
        markdown = self._discover_markdown(raw_dir)
        assets = self._discover_assets(markdown, raw_dir)

        final_md = output_dir / PARSED_MD_FILENAME
        shutil.copy2(markdown, final_md)
        assets_dir: Path | None = None
        if assets is not None:
            assets_dir = output_dir / ASSETS_DIRNAME
            if assets_dir.exists():
                shutil.rmtree(assets_dir)
            shutil.copytree(assets, assets_dir)

        char_count = len(final_md.read_text(encoding="utf-8", errors="replace"))
        return ParsedDocument(
            markdown_path=final_md,
            assets_dir=assets_dir,
            parser="mineru",
            parser_version=version or "unknown",
            markdown_char_count=char_count,
        )

    async def _probe_version(self) -> str | None:
        """`mineru --version`; failure is non-fatal (recorded as unknown)."""
        try:
            proc = await asyncio.create_subprocess_exec(
                self._command,
                "--version",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=_VERSION_TIMEOUT_SECONDS)
        except (FileNotFoundError, OSError, TimeoutError):
            return None
        if proc.returncode != 0:
            return None
        text = stdout.decode(errors="replace").strip()
        match = re.search(r"\d+(?:\.\d+)+[\w.+-]*", text)
        return match.group(0) if match else (text or None)

    async def _run_mineru(self, pdf_path: Path, raw_dir: Path) -> None:
        args = [self._command, "-p", str(pdf_path), "-o", str(raw_dir)]
        try:
            proc = await asyncio.create_subprocess_exec(
                *args,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except FileNotFoundError as exc:
            raise ParseError(
                "未检测到 MinerU，请先按安装指南完成安装（见 docs/setup_macos.md），"
                "并将 MINERU_COMMAND 指向其可执行文件",
                code="MINERU_NOT_FOUND",
                retryable=False,
                detail={"command": self._command},
            ) from exc

        try:
            _, stderr = await asyncio.wait_for(proc.communicate(), timeout=self._timeout)
        except TimeoutError:
            await self._kill(proc)
            raise ParseError(
                f"MinerU 解析超时（超过 {self._timeout} 秒），可稍后重试",
                code="MINERU_TIMEOUT",
                retryable=True,
            ) from None

        if proc.returncode != 0:
            tail = stderr.decode(errors="replace")[-_STDERR_TAIL_CHARS:].strip()
            raise ParseError(
                f"MinerU 解析失败（退出码 {proc.returncode}）",
                code="MINERU_FAILED",
                retryable=True,
                detail={"exit_code": proc.returncode, "stderr_tail": tail},
            )

    async def _kill(self, proc: asyncio.subprocess.Process) -> None:
        with suppress(ProcessLookupError):
            proc.terminate()
        try:
            await asyncio.wait_for(proc.wait(), timeout=_TERMINATE_GRACE_SECONDS)
        except TimeoutError:
            with suppress(ProcessLookupError):
                proc.kill()
            await proc.wait()

    def _discover_markdown(self, raw_dir: Path) -> Path:
        candidates = sorted(raw_dir.glob("**/*.md"))
        if not candidates:
            raise ParseError(
                "MinerU 未产出 Markdown 文件",
                code="MINERU_NO_MARKDOWN",
                retryable=False,
                detail={"raw_dir": str(raw_dir)},
            )
        if len(candidates) > 1:
            chosen = max(candidates, key=lambda p: (p.stat().st_size, -len(str(p))))
            logger.warning(
                "multiple markdown files under %s; using %s", raw_dir, chosen
            )
            return chosen
        return candidates[0]

    def _discover_assets(self, markdown: Path, raw_dir: Path) -> Path | None:
        for name in _ASSETS_DIR_NAMES:
            candidate = markdown.parent / name
            if candidate.is_dir():
                return candidate
        for name in _ASSETS_DIR_NAMES:
            for candidate in sorted(raw_dir.glob(f"**/{name}")):
                if candidate.is_dir():
                    return candidate
        return None
