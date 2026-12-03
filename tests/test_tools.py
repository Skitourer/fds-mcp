"""Tools called in process through FastMCP, as an MCP client would."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from .conftest import DATA_DIR, MINIMAL_CASE, RESULTS_DIR

Call = Callable[..., dict[str, object]]


def test_tool_inventory(server: FastMCP) -> None:
    tools = asyncio.run(server.list_tools())
    assert {tool.name for tool in tools} == {
        "validate_input",
        "summarize_input",
        "read_results",
        "run_simulation",
        "get_status",
        "stop_simulation",
    }
    assert all(tool.description for tool in tools)


def test_validate_input(call: Call) -> None:
    report = call("validate_input", path=str(DATA_DIR / "inputs/Fires/simple_test.fds"))
    assert report["valid"] is True
    assert "simple_test.fds: OK" in str(report["summary"])


def test_summarize_input(call: Call) -> None:
    summary = call(
        "summarize_input", path=str(DATA_DIR / "inputs/Fires/simple_test.fds")
    )
    assert summary["chid"] == "simple_test"


def test_summarize_input_parse_error(
    call: Call, write_fds: Callable[[str], Path]
) -> None:
    path = write_fds("&SURF ID=FIRE /")
    with pytest.raises(ToolError, match="cannot parse"):
        call("summarize_input", path=str(path))


@pytest.mark.parametrize("tool", ["validate_input", "summarize_input"])
def test_input_path_errors(call: Call, tool: str, tmp_path: Path) -> None:
    with pytest.raises(ToolError, match="file not found"):
        call(tool, path=str(tmp_path / "absent.fds"))
    other = tmp_path / "notes.txt"
    other.write_text(MINIMAL_CASE)
    with pytest.raises(ToolError, match="expected an FDS input file"):
        call(tool, path=str(other))


def test_read_results(call: Call) -> None:
    report = call(
        "read_results",
        directory=str(RESULTS_DIR),
        chid="FM_15cm_Burner_C3H8_2cm",
        preview_rows=-3,
    )
    files: Any = report["files"]
    assert len(files) == 2
    series = call(
        "read_results",
        directory=str(RESULTS_DIR),
        chid="FM_15cm_Burner_C3H8_2cm",
        column="HRR",
        max_points=0,
    )
    assert isinstance(series["series"], dict)


def test_read_results_errors(call: Call, tmp_path: Path) -> None:
    with pytest.raises(ToolError, match="directory not found"):
        call("read_results", directory=str(tmp_path / "absent"), chid="x")
    with pytest.raises(ToolError, match=r"no x_hrr\.csv"):
        call("read_results", directory=str(tmp_path), chid="x")


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("run_simulation", {"path": "case.fds"}),
        ("get_status", {"job_id": "job-1"}),
        ("stop_simulation", {"job_id": "job-1"}),
    ],
)
def test_simulation_placeholders(
    call: Call, tool: str, arguments: dict[str, object]
) -> None:
    result = call(tool, **arguments)
    assert result["available"] is False
    assert "FDS is not installed" in str(result["message"])
