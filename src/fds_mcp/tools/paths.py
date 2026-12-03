"""Validation of the file-system paths received by the tools."""

from __future__ import annotations

from pathlib import Path

from mcp.server.fastmcp.exceptions import ToolError


def existing_input_file(path: str) -> Path:
    """Resolve ``path`` and check that it is an existing ``.fds`` file."""
    resolved = Path(path).expanduser().resolve()
    if resolved.suffix.lower() != ".fds":
        raise ToolError(f"expected an FDS input file (*.fds), got: {path}")
    if not resolved.is_file():
        raise ToolError(f"file not found: {resolved}")
    return resolved


def existing_directory(path: str) -> Path:
    """Resolve ``path`` and check that it is an existing directory."""
    resolved = Path(path).expanduser().resolve()
    if not resolved.is_dir():
        raise ToolError(f"directory not found: {resolved}")
    return resolved
