"""Shared integration fixtures: isolated workspace, fake DNS, client factory."""

import socket
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from helpers import FAKE_MINERU, make_full_fake_llm

from paperlens.api.dependencies import get_llm_factory
from paperlens.core.config import Settings, get_settings
from paperlens.main import create_app
from paperlens.providers.llm.fake import FakeLLMProvider
from paperlens.services.ingestion import url_safety
from paperlens.services.workspace import WorkspaceManager


@pytest.fixture(autouse=True)
def fake_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_getaddrinfo(host: str, port: int) -> list[tuple]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]

    monkeypatch.setattr(url_safety, "_getaddrinfo", fake_getaddrinfo)


@pytest.fixture
def workspace_dir(tmp_path: Path) -> Path:
    return tmp_path / "workspace"


@pytest.fixture
def make_client(workspace_dir: Path) -> Iterator[Callable[..., TestClient]]:
    """Client factory; kwargs override Settings. llm="fake" (default) injects a
    full-pipeline FakeLLM; llm="none" keeps the real provider factory (no key ->
    the analysis phase fails deterministically with FAILED_ANALYSIS)."""
    clients: list[TestClient] = []

    def _make(llm: object = "fake", **overrides: object) -> TestClient:
        kwargs: dict[str, object] = {
            "_env_file": None,
            "WORKSPACE_DIR": workspace_dir,
            "MINERU_COMMAND": str(FAKE_MINERU),
        }
        kwargs.update(overrides)
        settings = Settings(**kwargs)  # type: ignore[arg-type]
        WorkspaceManager(settings).initialize()
        app = create_app()
        app.dependency_overrides[get_settings] = lambda: settings
        if llm == "fake":
            fake = make_full_fake_llm()
            app.dependency_overrides[get_llm_factory] = lambda: (lambda: fake)
        elif isinstance(llm, FakeLLMProvider):
            app.dependency_overrides[get_llm_factory] = lambda: (lambda: llm)
        client = TestClient(app)
        client.__enter__()
        clients.append(client)
        return client

    yield _make
    for client in clients:
        client.__exit__(None, None, None)


@pytest.fixture
def client(make_client: Callable[..., TestClient]) -> TestClient:
    return make_client()
