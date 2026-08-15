"""FakeLLMProvider: deterministic LLM for tests (lives in src for reuse).

Routing modes:
- list/queue: responses are consumed in order.
- dict: the first key found (substring) in any message content wins.

A response spec is a plain string, an Exception instance (raised), or a
callable receiving the messages and returning a string. generate_json reuses
the shared parse_json_text path so parsing tolerance is covered by tests.
"""

import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from paperlens.core.exceptions import LLMError
from paperlens.domain.models import LLMMessage, LLMResult, LLMUsage
from paperlens.providers.llm.base import parse_json_text

ResponseSpec = str | Exception | Callable[[list[LLMMessage]], str]


@dataclass(frozen=True)
class LLMCall:
    messages: list[LLMMessage]
    json_mode: bool
    max_tokens: int | None
    called_at: float = field(default_factory=time.monotonic)


class FakeLLMProvider:
    """Deterministic LLMProvider double with call recording."""

    def __init__(self, responses: Sequence[ResponseSpec] | Mapping[str, ResponseSpec]) -> None:
        self._queue = list(responses) if not isinstance(responses, Mapping) else None
        self._routes = dict(responses) if isinstance(responses, Mapping) else None
        self.calls: list[LLMCall] = []

    def set_response(self, marker: str, spec: ResponseSpec) -> None:
        """Replace/add a marker route between runs (reanalysis tests)."""
        if self._routes is None:
            self._routes = {}
        self._routes[marker] = spec

    async def generate(
        self,
        messages: Sequence[LLMMessage],
        *,
        max_tokens: int | None = None,
        temperature: float | None = None,
        json_mode: bool = False,
    ) -> LLMResult:
        snapshot = list(messages)
        self.calls.append(
            LLMCall(messages=snapshot, json_mode=json_mode, max_tokens=max_tokens)
        )
        spec = self._next(snapshot)
        if isinstance(spec, Exception):
            raise spec
        text = spec(snapshot) if callable(spec) else spec
        return LLMResult(
            text=text,
            usage=LLMUsage(input_tokens=100, output_tokens=50, reasoning_tokens=10),
            model="fake-llm",
            finish_reason="stop",
        )

    async def generate_json(
        self,
        messages: Sequence[LLMMessage],
        *,
        max_tokens: int | None = None,
    ) -> tuple[dict[str, Any], LLMResult]:
        result = await self.generate(messages, max_tokens=max_tokens, json_mode=True)
        return parse_json_text(result.text), result

    def _next(self, messages: list[LLMMessage]) -> ResponseSpec:
        if self._routes is not None:
            for marker, spec in self._routes.items():
                if any(marker in message.content for message in messages):
                    return spec
            raise LLMError(
                "FakeLLM: 没有任何路由标记命中 messages",
                code="FAKE_LLM_NO_ROUTE",
                retryable=False,
            )
        assert self._queue is not None
        if not self._queue:
            raise LLMError(
                "FakeLLM: 响应队列已耗尽", code="FAKE_LLM_QUEUE_EMPTY", retryable=False
            )
        return self._queue.pop(0)
