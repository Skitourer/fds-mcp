"""Tools called in process through the MCP server, as any MCP client would."""

from __future__ import annotations

import asyncio
import base64
import inspect
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

from fds_mcp.config import Settings
from fds_mcp.server import build_server

from .conftest import DATA_DIR, MINIMAL_CASE, RESULTS_DIR, SLICES_DIR
from .test_report import _case as _report_case  # pyright: ignore[reportPrivateUsage]

Call = Callable[..., dict[str, Any]]
PNG_SIGNATURE = bytes.fromhex("89504e470d0a1a0a")
EXPECTED_TOOLS = {
    "fds_validate_input",
    "fds_summarize_input",
    "fds_read_results",
    "fds_compare_results",
    "fds_read_slice",
    "fds_get_guide",
    "fds_run_simulation",
    "fds_get_status",
    "fds_stop_simulation",
    "fds_list_files",
    "fds_read_input",
    "fds_write_input",
    "fds_edit_input",
    "fds_build_case",
    "fds_create_variant",
    "fds_plot_results",
    "fds_plot_slice",
    "fds_write_report",
    "fds_check_tenability",
    "fds_effect_distances",
}


def _tools(server: MCPServer) -> dict[str, Any]:
    return {tool.name: tool for tool in asyncio.run(server.list_tools())}


def test_tool_inventory_is_prefixed_and_described(server: MCPServer) -> None:
    tools = _tools(server)
    assert set(tools) == EXPECTED_TOOLS
    for tool in tools.values():
        assert tool.title
        assert tool.description
        assert "claude" not in tool.description.lower()
        assert tool.description == inspect.cleandoc(tool.description), "no indentation"
        assert tool.annotations is not None


def test_read_only_annotations(server: MCPServer) -> None:
    tools = _tools(server)
    for name in (
        "fds_validate_input",
        "fds_summarize_input",
        "fds_read_results",
        "fds_compare_results",
        "fds_read_slice",
        "fds_get_guide",
        "fds_list_files",
        "fds_read_input",
        "fds_plot_results",
        "fds_plot_slice",
        "fds_check_tenability",
        "fds_effect_distances",
    ):
        assert tools[name].annotations.read_only_hint is True
    for name in (
        "fds_stop_simulation",
        "fds_write_input",
        "fds_edit_input",
        "fds_build_case",
        "fds_create_variant",
        "fds_write_report",
    ):
        assert tools[name].annotations.destructive_hint is True


def test_enum_parameters_in_schemas(server: MCPServer) -> None:
    tools = _tools(server)
    schema = json.dumps(tools["fds_validate_input"].input_schema)
    assert '"enum": ["error", "warning", "info"]' in schema
    results_schema = json.dumps(tools["fds_read_results"].input_schema)
    assert '"all", "hrr", "devc"' in results_schema
    assert '"above", "below"' in results_schema
    assert '"mesh_resolution"' in json.dumps(tools["fds_get_guide"].input_schema)
    builder_schema = json.dumps(tools["fds_build_case"].input_schema)
    assert '"steady", "slow", "medium", "fast", "ultrafast"' in builder_schema
    assert '"x_min", "x_max", "y_min", "y_max"' in builder_schema
    assert '"car_ice", "car_bev"' in builder_schema


def test_server_instructions_are_client_neutral(server: MCPServer) -> None:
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
    # The input file is not next to these outputs.
    assert report["hrr_check"]["comparable"] is False
    hrr_only = call(
        "fds_read_results",
        directory=str(RESULTS_DIR),
        chid="FM_15cm_Burner_C3H8_2cm",
        file="hrr",
    )
    assert [file["kind"] for file in hrr_only["files"]] == ["hrr"]
    checked = call(
        "fds_read_results", directory=str(DATA_DIR / "hrr"), chid="sealed_burner"
    )
    assert checked["hrr_check"]["verdict"] == "below"
    hrr_file_only = call(
        "fds_read_results",
        directory=str(DATA_DIR / "hrr"),
        chid="sealed_burner",
        file="hrr",
    )
    assert "hrr_check" in hrr_file_only
    series = call(
        "fds_read_results",
        directory=str(RESULTS_DIR),
        chid="FM_15cm_Burner_C3H8_2cm",
        column="HRR",
        max_points=0,
    )
    assert len(series["series"]["points"]) <= 3


def test_read_results_threshold_crossings(call: Call) -> None:
    every = call(
        "fds_read_results",
        directory=str(RESULTS_DIR),
        chid="FM_15cm_Burner_C3H8_2cm",
        file="devc",
        threshold=0.15,
        crossing="below",
    )
    crossings = every["crossings"]
    assert crossings["crossing"] == "below"
    assert [column["name"] for column in crossings["columns"]] == ["XO2"]
    one = call(
        "fds_read_results",
        directory=str(RESULTS_DIR),
        chid="FM_15cm_Burner_C3H8_2cm",
        column="HRR",
        threshold=5.0,
    )
    assert one["series"]["threshold"]["first_crossing_s"] is not None
    with pytest.raises(ToolError, match="finite number"):
        call(
            "fds_read_results",
            directory=str(RESULTS_DIR),
            chid="FM_15cm_Burner_C3H8_2cm",
            threshold=float("nan"),
        )


def _copied_run(tmp_path: Path, name: str, scale: float) -> Path:
    """A run folder: an input file and the real FM burner HRR, scaled."""
    folder = tmp_path / name
    folder.mkdir()
    chid = "FM_15cm_Burner_C3H8_2cm"
    source = (RESULTS_DIR / f"{chid}_hrr.csv").read_text(encoding="utf-8").splitlines()
    rows = [
        ",".join([cells[0], f"{float(cells[1]) * scale:.6E}", *cells[2:]])
        for cells in (line.split(",") for line in source[2:])
    ]
    (folder / f"{chid}_hrr.csv").write_text(
        "\n".join([*source[:2], *rows]) + "\n", encoding="utf-8"
    )
    input_file = folder / f"{name}.fds"
    input_file.write_text(f"&HEAD CHID='{chid}' /\n&TAIL /\n", encoding="utf-8")
    return input_file


def test_compare_results(call: Call, tmp_path: Path) -> None:
    coarse = _copied_run(tmp_path, "coarse", 1.0)
    fine = _copied_run(tmp_path, "fine", 1.1)
    report = call(
        "fds_compare_results",
        inputs=[str(coarse), str(fine)],
        column="HRR",
        threshold=5.0,
        max_points=10,
    )
    assert report["unit"] == "kW"
    reference, other = report["runs"]
    assert reference["difference"] is None
    assert other["difference"]["max_relative_to_peak"] == pytest.approx(0.1, rel=1e-4)
    assert other["first_crossing_s"] <= reference["first_crossing_s"]
    assert len(report["points"]) <= 11
    with pytest.raises(ToolError, match="2 to 4 input files"):
        call("fds_compare_results", inputs=[str(coarse)], column="HRR")
    with pytest.raises(ToolError, match="given twice"):
        call("fds_compare_results", inputs=[str(coarse), str(coarse)], column="HRR")
    with pytest.raises(ToolError, match="not found in"):
        call("fds_compare_results", inputs=[str(coarse), str(fine)], column="NOPE")
    with pytest.raises(ToolError, match="file not found"):
        call(
            "fds_compare_results",
            inputs=[str(coarse), str(tmp_path / "absent.fds")],
            column="HRR",
        )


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


def test_read_slice_at_a_point(call: Call) -> None:
    report = call(
        "fds_read_slice",
        directory=str(SLICES_DIR),
        chid="slices",
        slice_number=2,
        point=[0.85, 0.35, 0.65],
        threshold=20.5,
    )
    assert report["used_point"] == [0.85, 0.35, 0.65]
    assert report["threshold"]["first_crossing_s"] is not None
    assert report["directory"]
    with pytest.raises(ToolError, match="point needs a slice"):
        call(
            "fds_read_slice", directory=str(SLICES_DIR), chid="slices", point=[0, 0, 0]
        )
    with pytest.raises(ToolError, match="threshold applies to a point"):
        call(
            "fds_read_slice",
            directory=str(SLICES_DIR),
            chid="slices",
            slice_number=2,
            threshold=20.5,
        )
    with pytest.raises(ToolError, match="outside slice 2"):
        call(
            "fds_read_slice",
            directory=str(SLICES_DIR),
            chid="slices",
            slice_number=2,
            point=[0.5, 3.0, 0.65],
        )


def test_guide_tool_and_resources(call: Call, server: MCPServer) -> None:
    guide = call("fds_get_guide", topic="mesh_resolution")
    assert "D*/dx" in guide["content"]
    assert "mesh_resolution" not in guide["other_topics"]
    assert call("fds_get_guide")["topic"] == "workflow"
    resources = asyncio.run(server.list_resources())
    assert {str(resource.uri) for resource in resources} >= {
        "fds://guide/common_errors"
    }
    contents = asyncio.run(server.read_resource("fds://guide/outputs"))
    assert isinstance(contents, list)
    assert "CHID_hrr.csv" in str(contents[0].content)


def test_workspace_confines_paths(
    tmp_path: Path, symlink: Callable[[Path, Path], None]
) -> None:
    workspace = tmp_path / "work"
    (workspace / "cases").mkdir(parents=True)
    (workspace / "cases" / "room.fds").write_text(MINIMAL_CASE)
    outside = tmp_path / "outside.fds"
    outside.write_text(MINIMAL_CASE)
    server = build_server(Settings(workspace=workspace))

    def call(tool: str, **arguments: object) -> dict[str, Any]:
        result = asyncio.run(server.call_tool(tool, arguments))
        assert isinstance(result, CallToolResult)
        return result.structured_content  # type: ignore[return-value]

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
    symlink(workspace / "link.fds", outside)
    with pytest.raises(ToolError, match="outside the allowed workspace"):
        call("fds_validate_input", path="link.fds")
    with pytest.raises(ToolError, match=r"resolved against \.\)"):
        call("fds_summarize_input", path="absent.fds")


def _chart(server: MCPServer, tool: str, **arguments: object) -> dict[str, Any]:
    """Call a chart tool: a JSON summary, then a PNG image."""
    result = asyncio.run(server.call_tool(tool, arguments))
    assert isinstance(result, CallToolResult)
    assert not result.is_error
    text, image = result.content
    assert text.type == "text"
    assert image.type == "image"
    assert image.mime_type == "image/png"
    assert base64.b64decode(image.data).startswith(PNG_SIGNATURE)
    return json.loads(text.text)


def test_plot_results(server: MCPServer, call: Call, tmp_path: Path) -> None:
    coarse = _copied_run(tmp_path, "coarse", 1.0)
    fine = _copied_run(tmp_path, "fine", 1.1)
    summary = _chart(
        server,
        "fds_plot_results",
        inputs=[str(coarse), str(fine)],
        columns=["HRR"],
        threshold=5.0,
    )
    assert summary["unit"] == "kW"
    assert len(summary["curves"]) == 2
    assert summary["curves"][1]["max"] == pytest.approx(
        1.1 * summary["curves"][0]["max"], rel=1e-4
    )
    with pytest.raises(ToolError, match="at least one"):
        call("fds_plot_results", inputs=[], columns=["HRR"])
    with pytest.raises(ToolError, match="given twice"):
        call("fds_plot_results", inputs=[str(coarse), str(coarse)], columns=["HRR"])
    with pytest.raises(ToolError, match="not found in"):
        call("fds_plot_results", inputs=[str(coarse)], columns=["NOPE"])


def test_plot_slice(server: MCPServer, call: Call) -> None:
    summary = _chart(
        server,
        "fds_plot_slice",
        directory=str(SLICES_DIR),
        chid="slices",
        slice_number=2,
        value_max=25.0,
    )
    assert summary["location"] == "z = 0.65 m"
    assert summary["slice"] == 2
    assert summary["color_scale"][1] == 25.0
    with pytest.raises(ToolError, match="give a slice number"):
        call("fds_plot_slice", directory=str(SLICES_DIR), chid="slices", slice_number=0)
    with pytest.raises(ToolError, match="slice 7 does not exist"):
        call("fds_plot_slice", directory=str(SLICES_DIR), chid="slices", slice_number=7)


def test_write_report(call: Call, tmp_path: Path) -> None:
    main = _report_case(tmp_path)
    report = call(
        "fds_write_report",
        inputs=[str(main.input_file)],
        title="Burner",
        thresholds=[{"column": "VIS", "value": 10, "crossing": "below"}],
    )
    folder = tmp_path / "slices" / "slices_report"
    assert Path(report["report"]) == folder / "report.md"
    assert report["files"][0] == "report.md"
    assert sorted(path.name for path in folder.iterdir()) == sorted(report["files"])
    assert report["markdown"].startswith("# Burner\n")
    assert report["summary"]["threshold_crossings"][0]["column"] == "VIS"
    with pytest.raises(ToolError, match="1 to 4 input files"):
        call("fds_write_report", inputs=[])
    with pytest.raises(ToolError, match="given twice"):
        call("fds_write_report", inputs=[str(main.input_file)] * 2)
    with pytest.raises(ToolError, match="not a device"):
        call(
            "fds_write_report",
            inputs=[str(main.input_file)],
            thresholds=[{"column": "NOPE", "value": 1}],
        )


def test_long_report_text_is_cut(
    call: Call, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("fds_mcp.tools.report.MAX_RETURNED_CHARS", 100)
    main = _report_case(tmp_path)
    report = call("fds_write_report", inputs=[str(main.input_file)])
    assert report["markdown"].endswith("[cut: read the whole report in the file]\n")
