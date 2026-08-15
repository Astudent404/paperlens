"""DeepSeekProvider: LLMProvider implementation over the DeepSeek chat completions API.

API facts verified 2026-08 against the official docs
(https://api-docs.deepseek.com/api/create-chat-completion,
 https://api-docs.deepseek.com/guides/thinking_mode,
 https://api-docs.deepseek.com/guides/json_mode,
 https://api-docs.deepseek.com/quick_start/pricing):
- POST {base_url}/chat/completions, Authorization: Bearer <key>, OpenAI-compatible body.
- Official model ids: "deepseek-v4-flash" / "deepseek-v4-pro" (legacy aliases
  deepseek-chat/deepseek-reasoner retired 2026-07-24).
- Thinking mode: body field {"thinking": {"type": "enabled"|"disabled"}} (default enabled);
  effort via "reasoning_effort" (low|high|max). Thinking mode ignores temperature/top_p
  (accepted but inert), so we omit temperature when thinking is enabled.
- JSON Output: response_format={"type": "json_object"}; the docs require the prompt itself
  to instruct JSON output (our stage prompts do) and warn finish_reason="length" truncates.
- usage: prompt_tokens / completion_tokens / total_tokens /
  completion_tokens_details.reasoning_tokens; prompt_cache_hit/miss_tokens also exist.
- max_tokens value range is not stated for V4 ("refer to the documentation" but no number
  given) -> UNVERIFIED. We only send max_tokens when the caller provides one.
"""

import asyncio
from collections.abc import Sequence

import httpx

from paperlens.core.config import Settings
from paperlens.core.exceptions import (
    ConfigError,
    LLMAuthError,
    LLMEmptyError,
    LLMError,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMUnavailableError,
)
from paperlens.core.logging import get_logger
from paperlens.domain.models import LLMMessage, LLMResult, LLMUsage
from paperlens.providers.llm.base import parse_json_text

logger = get_logger(__name__)

_CHAT_COMPLETIONS_PATH = "/chat/completions"
_ERROR_BODY_EXCERPT_CHARS = 500


class DeepSeekProvider:
    """DeepSeek chat completions client with classified retries."""

    def __init__(
        self,
        settings: Settings,
        *,
        backoff_base_seconds: float = 0.5,
    ) -> None:
        self._api_key = settings.DEEPSEEK_API_KEY.get_secret_value().strip()
        if not self._api_key:
            raise LLMAuthError()
        if settings.DEEPSEEK_THINKING not in ("enabled", "disabled"):
            raise ConfigError(
                "DEEPSEEK_THINKING 只能是 enabled 或 disabled",
                detail={"value": settings.DEEPSEEK_THINKING},
            )
        self._base_url = settings.DEEPSEEK_BASE_URL.rstrip("/")
        self._model = settings.DEEPSEEK_MODEL
        self._thinking = settings.DEEPSEEK_THINKING
        self._timeout = settings.LLM_TIMEOUT_SECONDS
        self._max_retries = settings.LLM_MAX_RETRIES
        self._backoff_base = backoff_base_seconds

    async def generate(
        self,
        messages: Sequence[LLMMessage],
        *,
        max_tokens: int | None = None,
        temperature: float | None = None,
        json_mode: bool = False,
    ) -> LLMResult:
        body = self._build_body(messages, max_tokens, temperature, json_mode)
        last_error: LLMError | None = None
        for attempt in range(self._max_retries):
            try:
                return await self._request(body)
            except LLMError as exc:
                if not exc.retryable:
                    raise  # 401/403/400 等立即失败
                last_error = exc
            if attempt < self._max_retries - 1:
                await asyncio.sleep(self._backoff_base * (2**attempt))
        assert last_error is not None
        raise last_error

    async def generate_json(
        self,
        messages: Sequence[LLMMessage],
        *,
        max_tokens: int | None = None,
    ) -> tuple[dict, LLMResult]:
        result = await self.generate(messages, max_tokens=max_tokens, json_mode=True)
        return parse_json_text(result.text), result

    def _build_body(
        self,
        messages: Sequence[LLMMessage],
        max_tokens: int | None,
        temperature: float | None,
        json_mode: bool,
    ) -> dict:
        body: dict = {
            "model": self._model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "thinking": {"type": self._thinking},
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        if max_tokens is not None:
            body["max_tokens"] = max_tokens
        if temperature is not None:
            if self._thinking == "enabled":
                # Thinking mode silently ignores temperature (official docs).
                logger.debug("temperature ignored: thinking mode enabled")
            else:
                body["temperature"] = temperature
        return body

    async def _request(self, body: dict) -> LLMResult:
        headers = {"Authorization": f"Bearer {self._api_key}"}
        timeout = httpx.Timeout(self._timeout)
        try:
            async with httpx.AsyncClient(timeout=timeout, headers=headers) as client:
                response = await client.post(
                    f"{self._base_url}{_CHAT_COMPLETIONS_PATH}", json=body
                )
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError() from exc
        except httpx.HTTPError as exc:
            raise LLMUnavailableError(detail={"error": type(exc).__name__}) from exc

        self._raise_for_status(response)
        return self._parse_response(response)

    def _raise_for_status(self, response: httpx.Response) -> None:
        status = response.status_code
        if status < 400:
            return
        excerpt = response.text[:_ERROR_BODY_EXCERPT_CHARS]
        if status in (401, 403):
            raise LLMAuthError(detail={"status": status})
        if status == 429:
            raise LLMRateLimitError(detail={"response": excerpt})
        if status == 400:
            raise LLMError(
                "大模型请求被拒绝（参数错误）",
                code="LLM_BAD_REQUEST",
                retryable=False,
                detail={"response": excerpt},
            )
        if status >= 500:
            raise LLMUnavailableError(detail={"status": status, "response": excerpt})
        raise LLMError(
            f"大模型请求失败（HTTP {status}）",
            code="LLM_HTTP_ERROR",
            retryable=False,
            detail={"status": status, "response": excerpt},
        )

    def _parse_response(self, response: httpx.Response) -> LLMResult:
        try:
            payload = response.json()
            choice = payload["choices"][0]
            message = choice["message"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMUnavailableError(
                "大模型返回了无法解析的响应", detail={"error": type(exc).__name__}
            ) from exc

        finish_reason = choice.get("finish_reason")
        content = message.get("content")
        if finish_reason == "length":
            logger.warning("deepseek output truncated (finish_reason=length)")
            raise LLMEmptyError(
                "模型输出被截断（finish_reason=length），可增大 max_tokens 重试",
                code="LLM_TRUNCATED",
            )
        if not content or not content.strip():
            raise LLMEmptyError()

        usage = self._parse_usage(payload.get("usage"))
        return LLMResult(
            text=content,
            usage=usage,
            model=payload.get("model", self._model),
            finish_reason=finish_reason,
        )

    @staticmethod
    def _parse_usage(raw: dict | None) -> LLMUsage | None:
        if not isinstance(raw, dict):
            return None
        details = raw.get("completion_tokens_details") or {}
        return LLMUsage(
            input_tokens=int(raw.get("prompt_tokens", 0)),
            output_tokens=int(raw.get("completion_tokens", 0)),
            reasoning_tokens=details.get("reasoning_tokens"),
        )
