"""Capability detection for the Settings page."""

import shutil
from pathlib import Path

from fastapi import APIRouter

from paperlens.api.dependencies import SettingsDep, WorkspaceDep
from paperlens.schemas.api import SystemStatusResponse

router = APIRouter(tags=["system"])


def _mineru_available(command: str) -> bool:
    """True when the MinerU CLI is on PATH or the configured path exists."""
    return shutil.which(command) is not None or Path(command).exists()


@router.get("/system/status")
async def system_status(settings: SettingsDep, workspace: WorkspaceDep) -> SystemStatusResponse:
    return SystemStatusResponse(
        backend=True,
        workspace=workspace.is_writable(),
        mineru=_mineru_available(settings.MINERU_COMMAND),
        deepseek_configured=settings.deepseek_configured,
    )
