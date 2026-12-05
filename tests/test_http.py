"""Streamable HTTP transport: token check in front of the real MCP application."""

from __future__ import annotations

import asyncio
from pathlib import Path

import httpx2
import pytest

from fds_mcp.config import Settings, package_version
from fds_mcp.http import BearerTokenMiddleware, build_http_app, check_token
from fds_mcp.server import build_server

from .conftest import MINIMAL_CASE

TOKEN = "test-token-0123456789abcdef"  # noqa: S105 - test value
INITIALIZE: dict[str, object] = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "0"},
    },
}
HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
}


def _post(
    workspace: Path, headers: dict[str, str], payload: dict[str, object]
) -> httpx2.Response:
    server = build_server(Settings(workspace=workspace))
    app = build_http_app(server, TOKEN)

    async def scenario() -> httpx2.Response:
        # The session manager runs inside the application lifespan.
        async with server.session_manager.run():
            transport = httpx2.ASGITransport(app=app)
            async with httpx2.AsyncClient(
                transport=transport, base_url="http://127.0.0.1:8000"
            ) as client:
                return await client.post(
                    "/mcp", json=payload, headers={**HEADERS, **headers}
                )

    return asyncio.run(scenario())


@pytest.mark.parametrize(
    "authorization", [None, "Bearer wrong-token-0123456789", TOKEN, f"Basic {TOKEN}"]
)
def test_requests_without_the_token_are_rejected(
    tmp_path: Path, authorization: str | None
) -> None:
    headers = {} if authorization is None else {"Authorization": authorization}
    response = _post(tmp_path, headers, INITIALIZE)
    assert response.status_code == 401
    assert response.headers["www-authenticate"].startswith("Bearer")
    assert "FDS_MCP_TOKEN" in response.json()["message"]


def test_initialize_with_the_token(tmp_path: Path) -> None:
    (tmp_path / "case.fds").write_text(MINIMAL_CASE)
    response = _post(tmp_path, {"Authorization": f"Bearer {TOKEN}"}, INITIALIZE)
    assert response.status_code == 200
    assert '"serverInfo"' in response.text
    assert '"name":"fds"' in response.text
    assert f'"version":"{package_version()}"' in response.text


@pytest.mark.parametrize("token", [None, "", "short"])
def test_weak_tokens_are_refused(token: str | None) -> None:
    with pytest.raises(ValueError, match="at least 16 characters"):
        check_token(token)


def test_websockets_are_closed() -> None:
    sent: list[dict[str, object]] = []

    async def app(scope: object, receive: object, send: object) -> None:
        raise AssertionError("must not be reached")

    async def receive() -> dict[str, object]:
        return {}

    async def send(message: dict[str, object]) -> None:
        sent.append(message)

    middleware = BearerTokenMiddleware(app, TOKEN)  # type: ignore[arg-type]
    asyncio.run(middleware({"type": "websocket", "headers": []}, receive, send))  # type: ignore[arg-type]
    assert sent == [{"type": "websocket.close", "code": 1008}]


def test_foreign_host_header_is_refused(tmp_path: Path) -> None:
    # DNS-rebinding protection of the SDK, enabled because the app is built for a
    # loopback host.
    headers = {"Authorization": f"Bearer {TOKEN}", "Host": "evil.example"}
    assert _post(tmp_path, headers, INITIALIZE).status_code == 421
