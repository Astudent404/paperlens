"""Shared fixtures: isolated workspace and settings for unit tests."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from paperlens.core.config import Settings
from paperlens.services.workspace import WorkspaceManager


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    """Settings pointing at an isolated tmp workspace, ignoring any real .env."""
    return Settings(_env_file=None, WORKSPACE_DIR=tmp_path / "workspace")


@pytest.fixture
def workspace(test_settings: Settings) -> Iterator[WorkspaceManager]:
    """An initialized WorkspaceManager rooted in tmp_path."""
    manager = WorkspaceManager(test_settings)
    manager.initialize()
    yield manager


@pytest.fixture
def store_dirs(tmp_path: Path) -> Path:
    """An isolated jobs directory for JobStore tests."""
    jobs_dir = tmp_path / "workspace" / "jobs"
    jobs_dir.mkdir(parents=True)
    return jobs_dir
