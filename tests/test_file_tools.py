"""fds_list_files, fds_read_input, fds_write_input and fds_edit_input in a workspace."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

from fds_mcp.config import Settings
from fds_mcp.files import MAX_INPUT_BYTES
from fds_mcp.server import build_server

from .conftest import MINIMAL_CASE
from .test_runner import CASE, FAKE_FDS

Call = Callable[..., dict[str, Any]]

ROOM = """\
&HEAD CHID='room', TITLE='Room fire' /
&MESH IJK=10,10,10, XB=0,1,0,1,0,1 /
&TIME T_END=10. /
&REAC FUEL='PROPANE' /
&SURF ID='BURNER', HRRPUA=500. /
&VENT XB=0.4,0.6,0.4,0.6,0,0, SURF_ID='BURNER' /
&OBST XB=0,0.1,0,0.1,0,0.1 /
&OBST XB=0.9,1,0,0.1,0,0.1 /
&TAIL /
"""


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    path = tmp_path / "work"
    path.mkdir()
    return path


@pytest.fixture
def server(workspace: Path) -> MCPServer:
    return build_server(Settings(workspace=workspace, fds_command=FAKE_FDS))


@pytest.fixture
def call(server: MCPServer) -> Call:
    def _call(tool: str, **arguments: object) -> dict[str, Any]:
        result = asyncio.run(server.call_tool(tool, arguments))
        assert isinstance(result, CallToolResult)
        return result.structured_content  # type: ignore[return-value]

    return _call


def test_write_read_and_list(call: Call, workspace: Path) -> None:
    written = call("fds_write_input", path="study/room.fds", content=ROOM)
    assert written["path"] == "study/room.fds"
    assert written["backup"] is None
    assert written["validation"]["valid"] is True
    assert "fds_reference_version" not in written["validation"]
    # Line ends are LF whatever the client sends.
    assert b"\r" not in (workspace / "study" / "room.fds").read_bytes()
    with pytest.raises(ToolError, match="already exists: pass overwrite=true"):
        call("fds_write_input", path="study/room.fds", content=ROOM)
    replaced = call(
        "fds_write_input",
        path="study/room.fds",
        content=ROOM.replace("T_END=10.", "T_END=20.").replace("\n", "\r\n"),
        overwrite=True,
    )
    assert replaced["backup"] == "room.fds.bak"
    assert "T_END=10." in (workspace / "study" / "room.fds.bak").read_text()
    part = call("fds_read_input", path="study/room.fds", start_line=2, max_lines=2)
    assert part["text"] == "&MESH IJK=10,10,10, XB=0,1,0,1,0,1 /\n&TIME T_END=20. /"
    assert part["next_start_line"] == 4 and part["total_lines"] == 9
    end = call("fds_read_input", path="study/room.fds", start_line=8)
    assert end["next_start_line"] is None
    (workspace / "study" / "room.out").write_text("")
    (workspace / "study" / "room_hrr.csv").write_text("")
    (workspace / "study" / "notes.txt").write_text("")
    (workspace / "study" / ".hidden").write_text("")
    (workspace / "study" / "sub").mkdir()
    listing = call("fds_list_files", directory="study")
    assert listing["folders"] == ["sub"]
    assert [item["name"] for item in listing["inputs"]] == ["room.fds"]
    assert listing["cases"] == [{"chid": "room", "outputs": ["hrr", "out"]}]
    assert listing["other_files"] == 2  # notes.txt and room.fds.bak
    assert call("fds_list_files")["folders"] == ["study"]


def test_write_reports_errors_and_refuses_bad_targets(
    call: Call, workspace: Path
) -> None:
    broken = call("fds_write_input", path="broken.fds", content="&HEAD CHID='x' /\n")
    assert broken["validation"]["valid"] is False
    assert (workspace / "broken.fds").is_file()
    for path, message in (
        ("notes.txt", "end it with .fds"),
        ("bad;name.fds", "end it with .fds"),
        ("../outside.fds", "outside the allowed workspace"),
    ):
        with pytest.raises(ToolError, match=message):
            call("fds_write_input", path=path, content=MINIMAL_CASE)
    (workspace / "folder.fds").mkdir()
    with pytest.raises(ToolError, match="is a folder"):
        call("fds_write_input", path="folder.fds", content=MINIMAL_CASE)
    with pytest.raises(ToolError, match="more than the 1000000 allowed"):
        call("fds_write_input", path="big.fds", content="!" * (MAX_INPUT_BYTES + 1))


def test_edit_one_parameter(call: Call, workspace: Path) -> None:
    call("fds_write_input", path="room.fds", content=ROOM)
    edited = call(
        "fds_edit_input",
        path="room.fds",
        group="surf",
        parameter="HRRPUA",
        value=1000,
        record_id="BURNER",
    )
    assert edited["change"] == "set HRRPUA=1000 in &SURF ID 'BURNER' (line 5)"
    assert edited["backup"] == "room.fds.bak"
    assert edited["validation"]["valid"] is True
    call(
        "fds_edit_input",
        path="room.fds",
        group="OBST",
        parameter="XB",
        value=[0.8, 1, 0, 0.2, 0, 0.2],
        line=8,
    )
    call("fds_edit_input", path="room.fds", group="MISC", parameter="TMPA", value=25)
    call(
        "fds_edit_input",
        path="room.fds",
        group="HEAD",
        parameter="TITLE",
        value="Room fire, fine mesh",
    )
    removed = call(
        "fds_edit_input",
        path="room.fds",
        group="TIME",
        parameter="T_END",
    )
    assert removed["change"] == "removed T_END in &TIME (line 3)"
    text = (workspace / "room.fds").read_text()
    assert "HRRPUA=1000" in text
    assert "&OBST XB=0.8,1,0,0.2,0,0.2 /" in text
    assert "&MISC TMPA=25 /\n&TAIL /" in text
    assert "TITLE='Room fire, fine mesh'" in text
    assert "&TIME /" in text
    with pytest.raises(ToolError, match=r"2 &OBST records \(line 7, line 8\)"):
        call(
            "fds_edit_input",
            path="room.fds",
            group="OBST",
            parameter="COLOR",
            value="RED",
        )
    with pytest.raises(ToolError, match="must be a plain name"):
        call("fds_edit_input", path="room.fds", group="SURF", parameter="A(1)", value=1)


def test_busy_input_files_are_protected(
    call: Call, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_FDS_STEP_S", "0.05")
    (workspace / "run.fds").write_text(CASE.replace("T_END=1.", "T_END=600."))
    (workspace / "next.fds").write_text(CASE.replace("'run'", "'next'"))
    (workspace / "room.fds").write_text(ROOM)
    call("fds_run_simulation", path="run.fds")
    call("fds_run_simulation", path="next.fds")
    try:
        for path in ("run.fds", "next.fds"):
            with pytest.raises(ToolError, match="running or queued"):
                call("fds_write_input", path=path, content=CASE, overwrite=True)
            with pytest.raises(ToolError, match="running or queued"):
                call("fds_create_variant", source="room.fds", path=path)
            with pytest.raises(ToolError, match="running or queued"):
                call(
                    "fds_edit_input",
                    path=path,
                    group="TIME",
                    parameter="T_END",
                    value=2,
                )
    finally:
        call("fds_stop_simulation", job_id="next.fds")
        call("fds_stop_simulation", job_id="run.fds")


def test_links_leading_outside_are_not_listed(
    call: Call, workspace: Path, tmp_path: Path, symlink: Callable[[Path, Path], None]
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.fds").write_text(MINIMAL_CASE)
    symlink(workspace / "linked", outside)
    symlink(workspace / "linked.fds", outside / "secret.fds")
    listing = call("fds_list_files")
    assert listing["folders"] == [] and listing["inputs"] == []


def test_backup_link_is_replaced_not_followed(
    call: Call, workspace: Path, tmp_path: Path, symlink: Callable[[Path, Path], None]
) -> None:
    target = tmp_path / "outside.txt"
    target.write_text("keep")
    call("fds_write_input", path="room.fds", content=ROOM)
    symlink(workspace / "room.fds.bak", target)
    call("fds_write_input", path="room.fds", content=ROOM, overwrite=True)
    assert target.read_text() == "keep"
    assert not (workspace / "room.fds.bak").is_symlink()


def test_edit_refuses_a_file_that_is_not_utf8(call: Call, workspace: Path) -> None:
    (workspace / "latin.fds").write_bytes(ROOM.encode() + b"! d\xe9bit\n")
    with pytest.raises(ToolError, match="not UTF-8 text"):
        call(
            "fds_edit_input", path="latin.fds", group="TIME", parameter="T_END", value=5
        )


OFFICE: dict[str, Any] = {
    "path": "study/office.fds",
    "title": "Office fire",
    "room": [4, 3, 2.5],
    "cell_size": 0.1,
    "fire": {"x": 2, "y": 1.5, "side": 0.6, "hrr_kw": 500, "growth": "fast"},
    "fuel": "POLYURETHANE",
    "soot_yield": 0.1,
    "co_yield": 0.04,
    "t_end": 300,
    "openings": [{"wall": "x_max", "start": 1, "end": 1.9, "bottom": 0, "top": 2}],
    "devices": [{"id": "T_head", "quantity": "TEMPERATURE", "x": 1, "y": 1, "z": 1.8}],
    "slices": [{"quantity": "VISIBILITY", "axis": "z", "position": 1.8}],
}


def test_build_case(call: Call, workspace: Path) -> None:
    built = call("fds_build_case", **OFFICE)
    assert built["path"] == "study/office.fds" and built["chid"] == "office"
    assert built["cells"] == [40, 30, 25] and built["total_cells"] == 30000
    assert built["burner"] == {
        "xb": [1.7, 2.3, 1.2, 1.8],
        "area_m2": 0.36,
        "hrrpua_kw_m2": 1388.9,
    }
    assert built["growth_time_s"] == pytest.approx(103.3)
    assert built["validation"]["valid"] is True
    summary = call("fds_summarize_input", path="study/office.fds")
    assert summary["fires"][0]["hrr_kw"] == pytest.approx(500, rel=1e-4)
    with pytest.raises(ToolError, match="already exists"):
        call("fds_build_case", **OFFICE)
    with pytest.raises(ToolError, match="fire centre must be inside"):
        call(
            "fds_build_case",
            **{**OFFICE, "overwrite": True, "fire": {**OFFICE["fire"], "x": 9}},
        )
    with pytest.raises(ToolError, match="becomes the CHID"):
        call("fds_build_case", **{**OFFICE, "path": "office fire.fds"})
    with pytest.raises(ToolError, match=r"room must be \[length, width, height\]"):
        call("fds_build_case", **{**OFFICE, "path": "b.fds", "room": [4, 3]})
    with pytest.raises(ToolError, match="cannot contain both"):
        call("fds_build_case", **{**OFFICE, "path": "c.fds", "title": 'it\'s "x"'})


def test_build_case_with_vehicles(call: Call, workspace: Path) -> None:
    built = call(
        "fds_build_case",
        path="park/ev.fds",
        title="Electric car in a car park",
        room=[12, 8, 3],
        cell_size=0.25,
        fuel="PROPANE",
        soot_yield=0.1,
        co_yield=0.05,
        t_end=4080,
        vehicles=[{"kind": "car_bev", "x": 4, "y": 4, "battery_kwh": 60}],
        devices=[{"id": "HF", "quantity": "HYDROGEN FLUORIDE", "x": 6, "y": 4, "z": 2}],
    )
    assert built["burner"] is None and built["notes"] == []
    assert built["vehicles"] == [
        {
            "id": "VEHICLE_1",
            "kind": "car_bev",
            "xb": [2.0, 6.0, 3.25, 4.75, 0.0, 1.0],
            "hrrpua_kw_m2": 1333.3,
            "peak_hrr_kw": 8000.0,
            "ignition_time_s": 0.0,
            "curve_end_s": 4080.0,
            "ignition_heat_flux_kw_m2": None,
            "ignition_delay_s": 0.0,
            "total_energy_mj": 9523,
            "hf_kg": 4.4,
        }
    ]
    assert built["validation"]["valid"] is True
    with pytest.raises(ToolError, match="give a fire, vehicles, or both"):
        call("fds_build_case", **{**OFFICE, "path": "none.fds", "fire": None})


def test_create_variant(call: Call, workspace: Path) -> None:
    call("fds_write_input", path="study/room.fds", content=ROOM)
    variant = call(
        "fds_create_variant",
        source="study/room.fds",
        path="study/room_fine.fds",
        changes=[
            {
                "group": "SURF",
                "parameter": "HRRPUA",
                "value": 1000,
                "record_id": "BURNER",
            },
            {"group": "OBST", "parameter": "SURF_ID", "value": "INERT", "line": 8},
        ],
        cell_size_factor=0.5,
    )
    assert variant["chid"] == "room_fine" and variant["source"] == "study/room.fds"
    assert variant["changes"][1] == "set HRRPUA=1000 in &SURF ID 'BURNER' (line 5)"
    assert (variant["cells_before"], variant["cells_after"]) == (1000, 8000)
    assert variant["validation"]["valid"] is True
    text = (workspace / "study" / "room_fine.fds").read_text()
    assert "CHID='room_fine'" in text and "IJK=20,20,20" in text
    assert "CHID='room'" in (workspace / "study" / "room.fds").read_text()
    with pytest.raises(ToolError, match="path is the source file"):
        call("fds_create_variant", source="study/room.fds", path="study/room.fds")
    with pytest.raises(ToolError, match="already exists"):
        call("fds_create_variant", source="study/room.fds", path="study/room_fine.fds")
    with pytest.raises(ToolError, match="becomes the CHID"):
        call("fds_create_variant", source="study/room.fds", path="study/room b.fds")
    with pytest.raises(ToolError, match="change 1: 2 &OBST records"):
        call(
            "fds_create_variant",
            source="study/room.fds",
            path="study/room_c.fds",
            changes=[{"group": "OBST", "parameter": "COLOR", "value": "RED"}],
        )
    assert not (workspace / "study" / "room_c.fds").exists()


def test_build_outdoor_case_with_wind(call: Call, workspace: Path) -> None:
    report = call(
        "fds_build_case",
        path="study/yard.fds",
        title="Car in the open",
        room=[12, 10, 6],
        cell_size=0.5,
        fuel="PROPANE",
        soot_yield=0.024,
        co_yield=0.005,
        t_end=60,
        vehicles=[{"kind": "car_ice", "x": 4, "y": 5}],
        outdoor=True,
        wind={"speed_m_s": 4, "direction_deg": 270, "profile": "atmospheric"},
        domain_margins={"downwind": 4},
    )
    assert report["validation"]["valid"]
    check = report["domain_check"]
    assert check["margins"]["downwind"] == 4
    assert check["large_enough"] is False
    assert report["assumptions"]
    text = (workspace / "study" / "yard.fds").read_text(encoding="utf-8")
    assert "&WIND SPEED=4, DIRECTION=270, L=100000, Z_0=0.03, Z_REF=10 /" in text


def test_build_case_with_protection(call: Call, workspace: Path) -> None:
    report = call(
        "fds_build_case",
        path="study/protected.fds",
        title="Office with smoke control",
        room=[4, 4, 3],
        cell_size=0.2,
        fuel="PROPANE",
        soot_yield=0.1,
        co_yield=0.02,
        t_end=60,
        fire={"x": 2, "y": 2, "side": 0.8, "hrr_kw": 640},
        detectors=[{"id": "SD_1", "x": 3, "y": 2, "z": 2.9}],
        sprinklers=[
            {
                "id": "SPR_1",
                "x": 2.6,
                "y": 2,
                "z": 2.9,
                "flow_rate_l_min": 60,
                "drop_diameter_um": 1000,
                "drop_speed_m_s": 5,
            }
        ],
        mechanical_vents=[
            {
                "id": "EXTRACT_1",
                "kind": "extraction",
                "face": "ceiling",
                "start": 0.4,
                "end": 1,
                "low": 0.4,
                "high": 1,
                "flow_m3_s": 0.5,
                "detector_id": "SD_1",
            }
        ],
    )
    assert report["validation"]["valid"]
    assert any("CHAMBER OBSCURATION" in item for item in report["assumptions"])
    text = (workspace / "study" / "protected.fds").read_text(encoding="utf-8")
    assert "&VENT ID='EXTRACT_1'" in text


def test_build_case_with_spread_and_jet_fan(call: Call, workspace: Path) -> None:
    report = call(
        "fds_build_case",
        path="study/park.fds",
        title="Car park",
        room=[15, 6, 3],
        cell_size=0.25,
        fuel="PROPANE",
        soot_yield=0.1,
        co_yield=0.05,
        t_end=600,
        vehicles=[
            {"kind": "car_ice", "x": 4, "y": 2.75},
            {"kind": "car_ice", "x": 8.5, "y": 2.75, "ignition_heat_flux_kw_m2": 15},
        ],
        jet_fans=[
            {
                "id": "JF_1",
                "x": 2,
                "y": 5,
                "z": 2.5,
                "direction": "+x",
                "flow_m3_s": 2,
                "section_m": 0.5,
            }
        ],
    )
    assert report["validation"]["valid"]
    assert report["vehicles"][1]["curve_end_s"] is None
    assert report["vehicles"][1]["ignition_heat_flux_kw_m2"] == 15
    assert any("jet fan" in item for item in report["assumptions"])
    text = (workspace / "study" / "park.fds").read_text(encoding="utf-8")
    assert "&CTRL ID='VEHICLE_2_IGNITION', FUNCTION_TYPE='ANY'" in text
