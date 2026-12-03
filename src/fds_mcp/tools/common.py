"""Shared helpers for tool registration."""

from __future__ import annotations

import inspect
from collections.abc import Callable
from typing import Any, TypeVar

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

Function = TypeVar("Function", bound=Callable[..., Any])

READ_ONLY = ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False)


def tool(
    mcp: FastMCP, title: str, annotations: ToolAnnotations
) -> Callable[[Function], Function]:
    """Register a tool whose description is its dedented docstring.

    FastMCP 1.x sends the raw docstring, indentation included; every client would pay
    those spaces in tokens.
    """

    def decorator(function: Function) -> Function:
        description = inspect.cleandoc(function.__doc__ or "")
        mcp.tool(title=title, description=description, annotations=annotations)(
            function
        )
        return function

    return decorator
