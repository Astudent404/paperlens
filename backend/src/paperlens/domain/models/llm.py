"""LLM interaction DTOs shared by providers, fakes and the analysis pipeline."""

from pydantic import BaseModel


class LLMMessage(BaseModel):
    role: str  # "system" | "user" | "assistant"
    content: str


class LLMUsage(BaseModel):
    """Token usage; field names normalized from the DeepSeek usage object."""

    input_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int | None = None


class LLMResult(BaseModel):
    text: str
    usage: LLMUsage | None = None
    model: str
    finish_reason: str | None = None
