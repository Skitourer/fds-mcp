"""MCP tool registration."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from .inputs import register_input_tools
from .results import register_result_tools
from .simulation import register_simulation_tools


def register_tools(mcp: FastMCP) -> None:
    """Register every tool on the server."""
    register_input_tools(mcp)
    register_result_tools(mcp)
    register_simulation_tools(mcp)
