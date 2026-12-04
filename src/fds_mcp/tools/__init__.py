"""MCP tool registration: every tool is prefixed ``fds_`` and works with any MCP client."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from ..config import Settings
from .comparison import register_comparison_tools
from .guide import register_guide
from .inputs import register_input_tools
from .paths import PathPolicy
from .results import register_result_tools
from .simulation import register_simulation_tools
from .slices import register_slice_tools


def register_tools(mcp: MCPServer, settings: Settings) -> None:
    """Register every tool (and the guide resources) on the server."""
    paths = PathPolicy(settings)
    register_input_tools(mcp, paths)
    register_result_tools(mcp, paths)
    register_comparison_tools(mcp, paths)
    register_slice_tools(mcp, paths)
    register_simulation_tools(mcp, paths)
    register_guide(mcp)
