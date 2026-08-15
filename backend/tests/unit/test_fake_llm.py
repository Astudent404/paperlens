"""FakeLLMProvider: queue routing, marker routing, exception injection, call records."""

import pytest

from paperlens.core.exceptions import LLMError, LLMJsonError, LLMRateLimitError
from paperlens.domain.models import LLMMessage
from paperlens.providers.llm.fake import FakeLLMProvider

MESSAGES = [LLMMessage(role="user", content="Task: Extract bibliographic metadata")]


class TestQueueRouting:
    async def test_responses_consumed_in_order(self) -> None:
        fake = FakeLLMProvider(["first", "second"])
        r1 = await fake.generate(MESSAGES)
        r2 = await fake.generate(MESSAGES)
        assert r1.text == "first"
        assert r2.text == "second"
        assert len(fake.calls) == 2

    async def test_empty_queue_raises(self) -> None:
        fake = FakeLLMProvider([])
        with pytest.raises(LLMError) as exc_info:
            await fake.generate(MESSAGES)
        assert exc_info.value.code == "FAKE_LLM_QUEUE_EMPTY"


class TestMarkerRouting:
    async def test_marker_selects_response(self) -> None:
        fake = FakeLLMProvider(
            {
                "Extract bibliographic": '{"title": "Attention Is All You Need"}',
                "Analyze the method": '{"method": "transformer"}',
            }
        )
        data, _ = await fake.generate_json(MESSAGES)
        assert data == {"title": "Attention Is All You Need"}

        other = [LLMMessage(role="user", content="Task: Analyze the method section")]
        data2, _ = await fake.generate_json(other)
        assert data2 == {"method": "transformer"}

    async def test_no_route_matched(self) -> None:
        fake = FakeLLMProvider({"some marker": "x"})
        with pytest.raises(LLMError) as exc_info:
            await fake.generate(MESSAGES)
        assert exc_info.value.code == "FAKE_LLM_NO_ROUTE"


class TestExceptionInjection:
    async def test_exception_spec_is_raised(self) -> None:
        fake = FakeLLMProvider([LLMRateLimitError(), "ok"])
        with pytest.raises(LLMRateLimitError):
            await fake.generate(MESSAGES)
        result = await fake.generate(MESSAGES)
        assert result.text == "ok"


class TestCallableSpec:
    async def test_callable_receives_messages(self) -> None:
        def echo(messages: list[LLMMessage]) -> str:
            return f"echo:{messages[-1].content}"

        fake = FakeLLMProvider([echo])
        result = await fake.generate(MESSAGES)
        assert result.text == "echo:Task: Extract bibliographic metadata"


class TestCallRecording:
    async def test_calls_recorded_with_snapshot(self) -> None:
        fake = FakeLLMProvider({"Extract": '{"n": 1}', "Analyze": '{"n": 2}'})
        await fake.generate(MESSAGES, max_tokens=100)
        await fake.generate_json(MESSAGES)

        assert len(fake.calls) == 2
        first, second = fake.calls
        assert first.json_mode is False
        assert first.max_tokens == 100
        assert second.json_mode is True
        assert first.messages[0].role == "user"
        assert "bibliographic" in first.messages[0].content

    async def test_usage_present_in_result(self) -> None:
        fake = FakeLLMProvider(["hi"])
        result = await fake.generate(MESSAGES)
        assert result.usage is not None
        assert result.model == "fake-llm"
        assert result.finish_reason == "stop"


class TestSharedJsonParsing:
    async def test_generate_json_uses_shared_tolerant_parser(self) -> None:
        fake = FakeLLMProvider(['```json\n{"ok": true}\n```'])
        data, _ = await fake.generate_json(MESSAGES)
        assert data == {"ok": True}

    async def test_generate_json_propagates_parse_error(self) -> None:
        fake = FakeLLMProvider(["not json at all"])
        with pytest.raises(LLMJsonError):
            await fake.generate_json(MESSAGES)
