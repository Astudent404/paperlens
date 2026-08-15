"""Prompt loading and {{var}} templating for the prompts/ directory."""

import re
from functools import cache
from pathlib import Path

from paperlens.core.exceptions import ConfigError

PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"

_VAR_RE = re.compile(r"\{\{\s*(\w+)\s*\}\}")


@cache
def load_prompt(name: str) -> str:
    """Load prompts/<name>.md (cached). Raises ConfigError if missing."""
    path = PROMPTS_DIR / f"{name}.md"
    if not path.is_file():
        raise ConfigError(f"prompt 文件缺失: {path}", detail={"prompt": name})
    return path.read_text(encoding="utf-8")


def render(template: str, **variables: str) -> str:
    """Replace {{var}} placeholders. Unknown placeholders raise (never silently
    left blank); extra provided variables are ignored."""

    def substitute(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in variables:
            raise ConfigError(f"prompt 模板变量未提供: {name}")
        return variables[name]

    return _VAR_RE.sub(substitute, template)
