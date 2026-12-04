"""Streamable HTTP transport protected by a static bearer token.

Any MCP client that can send an ``Authorization`` header (VS Code, Cursor, Claude
Code, MCP Inspector…) can connect; no OAuth flow is required.
"""

from __future__ import annotations

import hmac
import json

import uvicorn
from mcp.server.mcpserver import MCPServer
from starlette.types import ASGIApp, Receive, Scope, Send

TOKEN_ENV = "FDS_MCP_TOKEN"  # noqa: S105 - variable name, not a secret
MIN_TOKEN_LENGTH = 16


class BearerTokenMiddleware:
    """Reject every HTTP request that lacks ``Authorization: Bearer <token>``."""

    def __init__(self, app: ASGIApp, token: str) -> None:
        """Wrap ``app``; ``token`` is the only accepted credential."""
        self.app = app
        self.expected = f"Bearer {token}".encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Check the header, then hand over to the MCP application."""
        if scope["type"] == "websocket":
            # MCP does not use websockets: refuse them outright.
            await send({"type": "websocket.close", "code": 1008})
            return
        if scope["type"] == "http" and not self._authorized(scope):
            await _unauthorized(send)
            return
        await self.app(scope, receive, send)

    def _authorized(self, scope: Scope) -> bool:
        headers: list[tuple[bytes, bytes]] = scope.get("headers", [])
        provided = next(
            (value for name, value in headers if name.lower() == b"authorization"), b""
        )
        # Constant-time comparison: the response time must not reveal the token.
        return hmac.compare_digest(provided, self.expected)


async def _unauthorized(send: Send) -> None:
    body = json.dumps(
        {
            "error": "unauthorized",
            "message": "Send the header 'Authorization: Bearer <token>' with the token "
            f"configured on the server ({TOKEN_ENV}).",
        }
    ).encode()
    await send(
        {
            "type": "http.response.start",
            "status": 401,
            "headers": [
                (b"content-type", b"application/json"),
                (b"www-authenticate", b'Bearer realm="fds-mcp-server"'),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


def check_token(token: str | None) -> str:
    """Return the token, or raise ValueError with the fix when it is missing or weak."""
    if not token or len(token) < MIN_TOKEN_LENGTH:
        raise ValueError(
            f"the HTTP transport needs a token of at least {MIN_TOKEN_LENGTH} characters "
            f"in the {TOKEN_ENV} environment variable, e.g. "
            f'{TOKEN_ENV}=$(python -c "import secrets; print(secrets.token_urlsafe(32))")'
        )
    return token


def build_http_app(mcp: MCPServer, token: str, host: str = "127.0.0.1") -> ASGIApp:
    """The MCP streamable HTTP application behind the token check.

    The SDK enables DNS-rebinding protection when ``host`` is a loopback address.
    """
    app = mcp.streamable_http_app(host=host)
    return BearerTokenMiddleware(app, check_token(token))


def run_http(
    mcp: MCPServer, token: str, host: str, port: int
) -> None:  # pragma: no cover - blocking server loop
    """Serve the MCP endpoint (``/mcp``) on ``host``:``port``."""
    uvicorn.run(
        build_http_app(mcp, token, host), host=host, port=port, log_level="warning"
    )
