"""Tools called in process through FastMCP, as any MCP client would."""

from __future__ import annotations

import asyncio
import inspect
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from fds_mcp.config import Settings
from fds_mcp.server import build_server

from .conftest import DATA_DIR, MINIMAL_CASE, RESULTS_DIR, SLICES_DIR

Call = Callable[..., dict[str, Any]]
EXPECTED_TOOLS = {
    "fds_validate_input",
    "fds_summarize_input",
    "fds_read_results",
    "fds_read_slice",
    "fds_get_guide",
    "fds_run_simulation",
    "fds_get_status",
    "fds_stop_simulation",
}


def _tools(server: FastMCP) -> dict[str, Any]:
    return {tool.name: tool for tool in asyncio.run(server.list_tools())}


def test_tool_inventory_is_prefixed_and_described(server: FastMCP) -> None:
    tools = _tools(server)
    assert set(tools) == EXPECTED_TOOLS
    for tool in tools.values():
        assert tool.title
        assert tool.description
        assert "claude" not in tool.description.lower()
        assert tool.description == inspect.cleandoc(tool.description), "no indentation"
        assert tool.annotations is not None


def test_read_only_annotations(server: FastMCP) -> None:
    tools = _tools(server)
    for name in (
        "fds_validate_input",
        "fds_summarize_input",
        "fds_read_results",
        "fds_read_slice",
        "fds_get_guide",
    ):
        assert tools[name].annotations.readOnlyHint is True
    assert tools["fds_stop_simulation"].annotations.destructiveHint is True


def test_enum_parameters_in_schemas(server: FastMCP) -> None:
    tools = _tools(server)
    schema = json.dumps(tools["fds_validate_input"].inputSchema)
    assert '"enum": ["error", "warning", "info"]' in schema
    assert '"all", "hrr", "devc"' in json.dumps(tools["fds_read_results"].inputSchema)
    assert '"mesh_resolution"' in json.dumps(tools["fds_get_guide"].inputSchema)


def test_server_instructions_are_client_neutral(server: FastMCP) -> None:
    instructions = server.instructions or ""
    assert "fds_validate_input" in instructions
    assert "claude" not in instructions.lower()


def test_validate_input(call: Call) -> None:
    report = call(
        "fds_validate_input", path=str(DATA_DIR / "inputs/Fires/simple_test.fds")
    )
    assert report["valid"] is True
    assert "simple_test.fds: OK" in report["summary"]


def test_validate_input_min_level(call: Call) -> None:
    report = call(
        "fds_validate_input",
        path=str(DATA_DIR / "inputs/Fires/simple_test.fds"),
        min_level="error",
    )
    assert report["issues"] == []
    assert report["counts"]["info"] == 1


def test_invalid_enum_value_is_rejected(call: Call) -> None:
    with pytest.raises(ToolError):
        call(
            "fds_validate_input",
            path=str(DATA_DIR / "inputs/Fires/simple_test.fds"),
            min_level="debug",
        )


def test_summarize_input(call: Call) -> None:
    summary = call(
        "fds_summarize_input", path=str(DATA_DIR / "inputs/Fires/simple_test.fds")
    )
    assert summary["chid"] == "simple_test"


def test_summarize_input_parse_error(
    call: Call, write_fds: Callable[[str], Path]
) -> None:
    path = write_fds("&SURF ID=FIRE /")
    with pytest.raises(
        ToolError,
        match=r"strings must be quoted\)\. Fix that record \(fds_validate_input",
    ):
        call("fds_summarize_input", path=str(path))


@pytest.mark.parametrize("tool", ["fds_validate_input", "fds_summarize_input"])
def test_input_path_errors(call: Call, tool: str, tmp_path: Path) -> None:
    with pytest.raises(ToolError, match="file not found"):
        call(tool, path=str(tmp_path / "absent.fds"))
    other = tmp_path / "notes.txt"
    other.write_text(MINIMAL_CASE)
    with pytest.raises(ToolError, match=r"give a path ending in \.fds"):
        call(tool, path=str(other))
    with pytest.raises(ToolError, match="empty path"):
        call(tool, path=" ")


def test_read_results(call: Call) -> None:
    report = call(
        "fds_read_results",
        directory=str(RESULTS_DIR),
        chid="FM_15cm_Burner_C3H8_2cm",
        preview_rows=-3,
    )
    assert len(report["files"]) == 2
    hrr_only = call(
        "fds_read_results",
        directory=str(RESULTS_DIR),
        chid="FM_15cm_Burner_C3H8_2cm",
        file="hrr",
    )
    assert [file["kind"] for file in hrr_only["files"]] == ["hrr"]
    series = call(
        "fds_read_results",
        directory=str(RESULTS_DIR),
        chid="FM_15cm_Burner_C3H8_2cm",
        column="HRR",
        max_points=0,
    )
    assert len(series["series"]["points"]) <= 3


def test_read_results_errors(call: Call, tmp_path: Path) -> None:
    with pytest.raises(ToolError, match="directory not found"):
        call("fds_read_results", directory=str(tmp_path / "absent"), chid="x")
    with pytest.raises(ToolError, match=r"no x_hrr\.csv or x_devc\.csv"):
        call("fds_read_results", directory=str(tmp_path), chid="x")
    with pytest.raises(ToolError, match="invalid CHID"):
        call("fds_read_results", directory=str(tmp_path), chid="../secret")


def test_read_slice(call: Call, tmp_path: Path) -> None:
    listing = call("fds_read_slice", directory=str(SLICES_DIR), chid="slices")
    assert [item["slice"] for item in listing["slices"]] == [1, 2, 3]
    report = call(
        "fds_read_slice",
        directory=str(SLICES_DIR),
        chid="slices",
        slice_number=1,
        max_times=1,
    )
    assert report["quantity"] == "TEMPERATURE"
    assert len(report["series"]) == 2
    with pytest.raises(ToolError, match="slice 9 does not exist"):
        call("fds_read_slice", directory=str(SLICES_DIR), chid="slices", slice_number=9)
    with pytest.raises(ToolError, match=r"no x\.smv"):
        call("fds_read_slice", directory=str(tmp_path), chid="x")
    with pytest.raises(ToolError, match="invalid CHID"):
        call("fds_read_slice", directory=str(tmp_path), chid="../x")


def test_guide_tool_and_resources(call: Call, server: FastMCP) -> None:
    guide = call("fds_get_guide", topic="mesh_resolution")
    assert "D*/dx" in guide["content"]
    assert "mesh_resolution" not in guide["other_topics"]
    assert call("fds_get_guide")["topic"] == "workflow"
    resources = asyncio.run(server.list_resources())
    assert {str(resource.uri) for resource in resources} >= {
        "fds://guide/common_errors"
    }
    contents = list(asyncio.run(server.read_resource("fds://guide/outputs")))
    assert "CHID_hrr.csv" in str(contents[0].content)


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("fds_run_simulation", {"path": "case.fds"}),
        ("fds_get_status", {"job_id": "job-1"}),
        ("fds_stop_simulation", {"job_id": "job-1"}),
    ],
)
def test_simulation_placeholders(
    call: Call, tool: str, arguments: dict[str, object]
) -> None:
    result = call(tool, **arguments)
    assert result["available"] is False
    assert "FDS is not installed" in result["message"]


def test_workspace_confines_paths(tmp_path: Path) -> None:
    workspace = tmp_path / "work"
    (workspace / "cases").mkdir(parents=True)
    (workspace / "cases" / "room.fds").write_text(MINIMAL_CASE)
    outside = tmp_path / "outside.fds"
    outside.write_text(MINIMAL_CASE)
    server = build_server(Settings(workspace=workspace))

    def call(tool: str, **arguments: object) -> dict[str, Any]:
        result = asyncio.run(server.call_tool(tool, arguments))
        assert isinstance(result, tuple)
        return result[1]  # type: ignore[return-value]

    report = call("fds_validate_input", path="cases/room.fds")
    assert report["path"] == "cases/room.fds"
    for path in (str(outside), "../outside.fds", "cases/../../outside.fds"):
        with pytest.raises(ToolError, match="outside the allowed workspace"):
            call("fds_validate_input", path=path)
    with pytest.raises(ToolError, match="outside the allowed workspace"):
        call(
            "fds_read_results",
            directory=str(RESULTS_DIR),
            chid="FM_15cm_Burner_C3H8_2cm",
        )
    (workspace / "link.fds").symlink_to(outside)
    with pytest.raises(ToolError, match="outside the allowed workspace"):
        call("fds_validate_input", path="link.fds")
    with pytest.raises(ToolError, match=r"resolved against \.\)"):
        call("fds_summarize_input", path="absent.fds")
