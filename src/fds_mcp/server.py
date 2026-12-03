"""FastMCP server for Fire Dynamics Simulator."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from .tools import register_tools


def build_server() -> FastMCP:
    """Create the FastMCP server with every tool registered."""
    mcp = FastMCP("fds")
    register_tools(mcp)
    return mcp


mcp = build_server()


def main() -> None:
    """Console-script entry point (stdio transport)."""
    mcp.run()


if __name__ == "__main__":
    main()
