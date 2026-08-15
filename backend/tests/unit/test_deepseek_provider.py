"""DeepSeekProvider: request shape, usage parsing, classified retries (all mocked)."""

import httpx
import pytest
import respx

from paperlens.core.config import Settings
from paperlens.core.exceptions import (
    LLMAuthError,
    LLMEmptyError,
    LLMError,
    LLMJsonError,
    LLMTimeoutError,
    LLMUnavailableError,
)
from paperlens.domain.models import LLMMessage
from paperlens.providers.llm.deepseek import DeepSeekProvider

URL = "https://api.deepseek.com/chat/completions"
MESSAGES = [LLMMessage(role="user", content="Say hi. Output JSON.")]


def _settings(**overrides: object) -> Settings:
    kwargs: dict[str, object] = {
        "_env_file": None,
        "DEEPSEEK_API_KEY": "sk-test-secret",
        "LLM_MAX_RETRIES": 3,
    }
    kwargs.update(overrides)
    return Settings(**kwargs)  # type: ignore[arg-type]


def _provider(**overrides: object) -> DeepSeekProvider:
    return DeepSeekProvider(_settings(**overrides), backoff_base_seconds=0.001)


def _ok_payload(text: str = "hello", finish_reason: str = "stop") -> dict:
    return {
        "id": "cmpl-1",
        "object": "chat.completion",
        "created": 1,
        "model": "deepseek-v4-flash",
        "choices": [
            {
                "index": 0,
                "finish_reason": finish_reason,
                "message": {"role": "assistant", "content": text},
            }
        ],
        "usage": {
            "prompt_tokens": 10,
            "completion_tokens": 5,
            "total_tokens": 15,
            "prompt_cache_hit_tokens": 0,
            "prompt_cache_miss_tokens": 10,
            "completion_tokens_details": {"reasoning_tokens": 3},
        },
    }


class TestSuccess:
    async def test_generate_request_and_usage(self, respx_mock: respx.Router) -> None:
        route = respx_mock.post(URL).respond(200, json=_ok_payload("hello"))
        result = await _provider().generate(MESSAGES)

        assert result.text == "hello"
        assert result.finish_reason == "stop"
        assert result.usage is not None
        assert result.usage.input_tokens == 10
        assert result.usage.output_tokens == 5
        assert result.usage.reasoning_tokens == 3

        request = route.calls[0].request
        assert request.headers["authorization"] == "Bearer sk-test-secret"
        import json

        body = json.loads(request.content)
        assert body["model"] == "deepseek-v4-flash"
        assert body["thinking"] == {"type": "enabled"}
        assert body["messages"] == [{"role": "user", "content": "Say hi. Output JSON."}]
        assert "response_format" not in body
        assert "max_tokens" not in body

    async def test_generate_json_sets_response_format(self, respx_mock: respx.Router) -> None:
        route = respx_mock.post(URL).respond(200, json=_ok_payload('{"a": 1}'))
        data, result = await _provider().generate_json(MESSAGES, max_tokens=512)
        assert data == {"a": 1}
        assert result.usage is not None

        import json

        body = json.loads(route.calls[0].request.content)
        assert body["response_format"] == {"type": "json_object"}
        assert body["max_tokens"] == 512

    async def test_temperature_omitted_when_thinking_enabled(
        self, respx_mock: respx.Router
    ) -> None:
        route = respx_mock.post(URL).respond(200, json=_ok_payload())
        await _provider(DEEPSEEK_THINKING="enabled").generate(MESSAGES, temperature=0.2)
        import json

        assert "temperature" not in json.loads(route.calls[0].request.content)

    async def test_temperature_sent_when_thinking_disabled(
        self, respx_mock: respx.Router
    ) -> None:
        route = respx_mock.post(URL).respond(200, json=_ok_payload())
        await _provider(DEEPSEEK_THINKING="disabled").generate(MESSAGES, temperature=0.2)
        import json

        assert json.loads(route.calls[0].request.content)["temperature"] == 0.2


class TestRetryClassification:
    async def test_401_not_retried(self, respx_mock: respx.Router) -> None:
        route = respx_mock.post(URL).respond(401, json={"error": "unauthorized"})
        with pytest.raises(LLMAuthError) as exc_info:
            await _provider().generate(MESSAGES)
        assert exc_info.value.retryable is False
        assert route.call_count == 1

    async def test_429_retried_then_success(self, respx_mock: respx.Router) -> None:
        route = respx_mock.post(URL).mock(
            side_effect=[
                httpx.Response(429, json={"error": "slow down"}),
                httpx.Response(429, json={"error": "slow down"}),
                httpx.Response(200, json=_ok_payload("ok")),
            ]
        )
        result = await _provider().generate(MESSAGES)
        assert result.text == "ok"
        assert route.call_count == 3

    async def test_5xx_exhausts_retries(self, respx_mock: respx.Router) -> None:
        route = respx_mock.post(URL).respond(503, text="upstream down")
        with pytest.raises(LLMUnavailableError):
            await _provider().generate(MESSAGES)
        assert route.call_count == 3

    async def test_timeout_retried_then_raises(self, respx_mock: respx.Router) -> None:
        route = respx_mock.post(URL).mock(
            side_effect=httpx.ReadTimeout("slow", request=httpx.Request("POST", URL))
        )
        with pytest.raises(LLMTimeoutError) as exc_info:
            await _provider().generate(MESSAGES)
        assert exc_info.value.retryable is True
        assert route.call_count == 3

    async def test_empty_content_retried(self, respx_mock: respx.Router) -> None:
        route = respx_mock.post(URL).respond(200, json=_ok_payload(""))
        with pytest.raises(LLMEmptyError):
            await _provider().generate(MESSAGES)
        assert route.call_count == 3

    async def test_finish_reason_length_treated_as_truncated(
        self, respx_mock: respx.Router
    ) -> None:
        route = respx_mock.post(URL).respond(
            200, json=_ok_payload("partial...", finish_reason="length")
        )
        with pytest.raises(LLMEmptyError) as exc_info:
            await _provider().generate(MESSAGES)
        assert exc_info.value.code == "LLM_TRUNCATED"
        assert route.call_count == 3

    async def test_400_not_retried_and_no_key_leak(self, respx_mock: respx.Router) -> None:
        route = respx_mock.post(URL).respond(400, json={"error": "bad params"})
        with pytest.raises(LLMError) as exc_info:
            await _provider().generate(MESSAGES)
        exc = exc_info.value
        assert exc.code == "LLM_BAD_REQUEST"
        assert exc.retryable is False
        assert route.call_count == 1
        assert "bad params" in str(exc.detail)
        assert "sk-test-secret" not in str(exc.detail)
        assert "sk-test-secret" not in exc.message
        assert "sk-test-secret" not in repr(exc)


class TestJsonParsing:
    async def test_malformed_json_raises_with_raw_text(self, respx_mock: respx.Router) -> None:
        respx_mock.post(URL).respond(200, json=_ok_payload("definitely not json"))
        with pytest.raises(LLMJsonError) as exc_info:
            await _provider().generate_json(MESSAGES)
        assert exc_info.value.raw_text == "definitely not json"
        assert exc_info.value.retryable is True

    async def test_fenced_json_tolerated(self, respx_mock: respx.Router) -> None:
        respx_mock.post(URL).respond(200, json=_ok_payload('```json\n{"x": 2}\n```'))
        data, _ = await _provider().generate_json(MESSAGES)
        assert data == {"x": 2}

    async def test_json_extracted_from_surrounding_text(self, respx_mock: respx.Router) -> None:
        respx_mock.post(URL).respond(
            200, json=_ok_payload('Here is the result:\n{"y": [1, 2]}\nHope this helps!')
        )
        data, _ = await _provider().generate_json(MESSAGES)
        assert data == {"y": [1, 2]}

    async def test_non_object_json_rejected(self, respx_mock: respx.Router) -> None:
        respx_mock.post(URL).respond(200, json=_ok_payload("[1, 2, 3]"))
        with pytest.raises(LLMJsonError):
            await _provider().generate_json(MESSAGES)


class TestConfiguration:
    def test_missing_key_fails_at_construction(self) -> None:
        with pytest.raises(LLMAuthError) as exc_info:
            DeepSeekProvider(_settings(DEEPSEEK_API_KEY=""))
        assert exc_info.value.code == "LLM_AUTH_FAILED"
        assert exc_info.value.retryable is False

    def test_invalid_thinking_value_rejected(self) -> None:
        from paperlens.core.exceptions import ConfigError

        with pytest.raises(ConfigError):
            DeepSeekProvider(_settings(DEEPSEEK_THINKING="maybe"))
