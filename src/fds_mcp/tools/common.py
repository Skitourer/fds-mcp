"""Shared helpers for tool registration."""

from __future__ import annotations

import inspect
from collections.abc import Callable
from typing import Any, TypeVar

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

Function = TypeVar("Function", bound=Callable[..., Any])

READ_ONLY = ToolAnnotations(
    read_only_hint=True, idempotent_hint=True, open_world_hint=False
)


def tool(
    mcp: MCPServer, title: str, annotations: ToolAnnotations
) -> Callable[[Function], Function]:
    """Register a tool whose description is its dedented docstring.

    The SDK sends the raw docstring, indentation included (checked with mcp 2.3);
    every client would pay those spaces in tokens.
    """

    def decorator(function: Function) -> Function:
        description = inspect.cleandoc(function.__doc__ or "")
        mcp.tool(title=title, description=description, annotations=annotations)(
            function
        )
        return function

    return decorator
