"""Liveness probe."""

from fastapi import APIRouter

from paperlens.schemas.api import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> HealthResponse:
    return HealthResponse(status="ok")
