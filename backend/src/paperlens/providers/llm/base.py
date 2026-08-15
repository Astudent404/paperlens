"""Shared helpers for LLM providers (real and fake)."""

import json
import re
from typing import Any

from paperlens.core.exceptions import LLMJsonError

_FENCE_RE = re.compile(r"^```(?:json|JSON)?\s*\n(?P<body>.*?)\n?```\s*$", re.DOTALL)


def parse_json_text(text: str) -> dict[str, Any]:
    """Tolerant JSON extraction shared by DeepSeekProvider and FakeLLMProvider.

    Order: direct parse -> strip ```json fence -> slice outermost {..} / [..].
    Raises LLMJsonError carrying the (truncated) raw text for repair prompts.
    """
    cleaned = text.strip()

    fence = _FENCE_RE.match(cleaned)
    if fence:
        cleaned = fence.group("body").strip()

    try:
        return _expect_object(json.loads(cleaned), text)
    except (ValueError, LLMJsonError):
        pass

    start_candidates = [i for i in (cleaned.find("{"), cleaned.find("[")) if i != -1]
    end_candidates = [i for i in (cleaned.rfind("}"), cleaned.rfind("]")) if i != -1]
    if start_candidates and end_candidates:
        fragment = cleaned[min(start_candidates) : max(end_candidates) + 1]
        try:
            return _expect_object(json.loads(fragment), text)
        except (ValueError, LLMJsonError):
            pass

    raise LLMJsonError(raw_text=text)


def _expect_object(value: Any, raw_text: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise LLMJsonError("大模型返回的 JSON 不是对象", raw_text=raw_text)
    return value
