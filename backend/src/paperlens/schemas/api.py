"""API response DTOs (kept separate from domain models)."""

from typing import Any

from pydantic import BaseModel


class ErrorDetail(BaseModel):
    """The single error contract returned by every failing endpoint."""

    code: str
    message: str
    detail: dict[str, Any] | None = None
    retryable: bool = False


class ErrorResponse(BaseModel):
    error: ErrorDetail


class HealthResponse(BaseModel):
    status: str


class SystemStatusResponse(BaseModel):
    """Capability detection for the Settings page (never leaks secrets)."""

    backend: bool
    workspace: bool
    mineru: bool
    deepseek_configured: bool
