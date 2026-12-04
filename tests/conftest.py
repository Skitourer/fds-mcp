"""Shared fixtures: test data paths, temporary input files, in-process tool calls."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path

import pytest
from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from fds_mcp.server import build_server

DATA_DIR = Path(__file__).parent / "data"
INPUT_FILES = sorted((DATA_DIR / "inputs").rglob("*.fds"))
SLICES_DIR = DATA_DIR / "slices"
RESULTS_DIR = DATA_DIR / "results"
OUT_DIR = DATA_DIR / "out"

MINIMAL_CASE = """\
&HEAD CHID='mini', TITLE='Minimal case' /
&MESH IJK=40,40,40, XB=0,1,0,1,0,1 /
&TIME T_END=10. /
&SURF ID='FIRE', HRRPUA=500. /
&VENT XB=0.4,0.6,0.4,0.6,0,0, SURF_ID='FIRE' /
&TAIL /
"""


# Windows refuses symbolic links without Developer Mode or administrator rights.
SYMLINK_PRIVILEGE_NOT_HELD = 1314


@pytest.fixture
def symlink() -> Callable[[Path, Path], None]:
    """Create a symbolic link ``link`` -> ``target``, or skip where the OS refuses."""

    def _link(link: Path, target: Path) -> None:
        try:
            link.symlink_to(target)
        except OSError as error:
            if getattr(error, "winerror", None) != SYMLINK_PRIVILEGE_NOT_HELD:
                raise
            pytest.skip("symbolic links not allowed: enable Windows Developer Mode")

    return _link


@pytest.fixture
def write_fds(tmp_path: Path) -> Callable[[str], Path]:
    """Write an input file in a temporary directory and return its path."""

    def _write(text: str, name: str = "case.fds") -> Path:
        path = tmp_path / name
        path.write_text(text, encoding="utf-8")
        return path

    return _write


@pytest.fixture
def server() -> MCPServer:
    return build_server()


@pytest.fixture
def call(server: MCPServer) -> Callable[..., dict[str, object]]:
    """Call a tool in process and return its structured result."""

    def _call(tool: str, **arguments: object) -> dict[str, object]:
        result = asyncio.run(server.call_tool(tool, arguments))
        assert isinstance(result, CallToolResult)
        structured = result.structured_content
        assert structured is not None
        return structured

    return _call
