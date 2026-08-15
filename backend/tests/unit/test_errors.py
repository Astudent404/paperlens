"""Error contract: PaperLensError mapping, generic 500, health endpoint."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from paperlens.core.exceptions import NotFoundError, PathSecurityError
from paperlens.main import create_app


@pytest.fixture
def client() -> Iterator[TestClient]:
    app = create_app()

    @app.get("/api/_test/not-found")
    async def raise_not_found() -> None:
        raise NotFoundError("论文不存在", detail={"paper_id": "paper_x"})

    @app.get("/api/_test/boom")
    async def raise_unknown() -> None:
        raise RuntimeError("sensitive internals /tmp/secret")

    @app.get("/api/_test/bad-path")
    async def raise_path_error() -> None:
        raise PathSecurityError()

    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


def test_health(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_paperlens_error_contract(client: TestClient) -> None:
    response = client.get("/api/_test/not-found")
    assert response.status_code == 404
    body = response.json()
    assert set(body) == {"error"}
    assert body["error"]["code"] == "NOT_FOUND"
    assert body["error"]["message"] == "论文不存在"
    assert body["error"]["detail"] == {"paper_id": "paper_x"}
    assert body["error"]["retryable"] is False


def test_http_status_comes_from_exception(client: TestClient) -> None:
    response = client.get("/api/_test/bad-path")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "PATH_SECURITY_ERROR"


def test_unknown_error_is_generic_500(client: TestClient) -> None:
    response = client.get("/api/_test/boom")
    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "INTERNAL_ERROR"
    # 不向客户端泄露内部细节
    assert "sensitive" not in str(body)
    assert "RuntimeError" not in str(body)


def test_system_status_shape(client: TestClient) -> None:
    response = client.get("/api/system/status")
    assert response.status_code == 200
    body = response.json()
    assert body["backend"] is True
    assert isinstance(body["workspace"], bool)
    assert isinstance(body["mineru"], bool)
    assert isinstance(body["deepseek_configured"], bool)


def test_cors_restricted_to_frontend_origin(client: TestClient) -> None:
    allowed = client.options(
        "/api/health",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:3000"

    disallowed = client.options(
        "/api/health",
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert disallowed.headers.get("access-control-allow-origin") != "*"
    assert "evil.example.com" not in disallowed.headers.get("access-control-allow-origin", "")
