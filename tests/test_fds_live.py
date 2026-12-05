"""Integration tests against a real FDS executable.

They run only where FDS is available (``FDS_EXECUTABLE`` or ``fds`` on the PATH), such
as the ``FDS (Linux)`` CI job that runs in the FDS Docker image; elsewhere they are
skipped. Each case simulates about one second on a 1000-cell mesh.
"""

from __future__ import annotations

import asyncio
import csv
import itertools
import os
import shutil
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, get_args

import pytest
from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from fds_mcp.casebuilder import Fire, Fuel, RoomCase, Vehicle, build_room_case
from fds_mcp.config import Settings
from fds_mcp.effects import EffectSettings, assess_run_effects
from fds_mcp.outfile import parse_out_file
from fds_mcp.results import read_results
from fds_mcp.runner import Job, JobManager, start_failure
from fds_mcp.server import build_server
from fds_mcp.slices import list_slices, read_slice, read_slice_point
from fds_mcp.validation import validate_file

from .conftest import DATA_DIR

pytestmark = pytest.mark.fds

TINY_CASE = DATA_DIR / "fds_runs" / "tiny.fds"
RUN_TIMEOUT_S = 300


@pytest.fixture(scope="session")
def fds_executable(tmp_path_factory: pytest.TempPathFactory) -> str:
    """Path of an FDS executable that starts, or skip the test."""
    executable = os.environ.get("FDS_EXECUTABLE") or shutil.which("fds")
    if not executable:
        message = "FDS not installed: set FDS_EXECUTABLE or put fds on the PATH"
        # The CI job that provides FDS sets FDS_REQUIRED so a broken image fails
        # instead of silently skipping every test.
        if os.environ.get("FDS_REQUIRED"):
            pytest.fail(message)
        pytest.skip(message)
    # Without an input file FDS prints its version and exits with code 0; an FDS
    # that cannot load its libraries would otherwise make each test wait for time
    # steps until RUN_TIMEOUT_S.
    probe = subprocess.run(  # noqa: S603 - fixed argument list, no shell
        [executable],
        cwd=tmp_path_factory.mktemp("probe"),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=60,
        check=False,
    )
    if probe.returncode != 0:
        reason = start_failure(probe.returncode, probe.stdout + probe.stderr)
        pytest.fail(reason or f"{executable} exited with code {probe.returncode}")
    return executable


def _case(tmp_path: Path, chid: str, t_end: float = 1.0) -> Path:
    text = TINY_CASE.read_text(encoding="utf-8")
    text = text.replace("CHID='tiny'", f"CHID='{chid}'").replace(
        "T_END=1.", f"T_END={t_end:g}."
    )
    path = tmp_path / f"{chid}.fds"
    path.write_text(text, encoding="utf-8")
    return path


def _run(executable: str, case: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - fixed argument list, no shell
        [executable, case.name],
        cwd=case.parent,
        capture_output=True,
        text=True,
        timeout=RUN_TIMEOUT_S,
        check=False,
    )


def test_completed_run_is_read_by_every_parser(
    fds_executable: str, tmp_path: Path
) -> None:
    case = _case(tmp_path, "live")
    assert validate_file(case)["valid"]
    result = _run(fds_executable, case)
    assert result.returncode == 0, result.stderr[-2000:]
    status = parse_out_file(tmp_path / "live.out")
    assert status.state == "completed"
    assert status.revision is not None and status.revision.startswith("FDS-6.")
    assert status.total_cells == 1000
    assert status.simulated_time_s == pytest.approx(1.0)
    assert status.progress == 1.0
    report: Any = read_results(tmp_path, "live")
    hrr = report["files"][0]["columns"][0]
    assert hrr["name"] == "HRR"
    assert hrr["max"] > 0


def test_stop_file_ends_a_running_simulation(
    fds_executable: str, tmp_path: Path
) -> None:
    case = _case(tmp_path, "live_stop", t_end=600)
    out_file = tmp_path / "live_stop.out"
    process = subprocess.Popen(  # noqa: S603 - fixed argument list, no shell
        [fds_executable, case.name],
        cwd=tmp_path,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + RUN_TIMEOUT_S
        while not (out_file.exists() and parse_out_file(out_file).time_step):
            assert process.poll() is None, f"FDS exited with code {process.returncode}"
            assert time.monotonic() < deadline, "FDS did not start time stepping"
            time.sleep(0.2)
        assert parse_out_file(out_file).state == "running"
        # FDS checks for CHID.stop at every time step (FDS User Guide, "Stopping and
        # Restarting Calculations").
        (tmp_path / "live_stop.stop").touch()
        process.wait(timeout=RUN_TIMEOUT_S)
    finally:
        if process.poll() is None:
            process.kill()
    status = parse_out_file(out_file)
    assert status.state == "stopped by user"
    assert status.simulated_time_s is not None and status.simulated_time_s < 600


def test_setup_error_is_only_on_standard_error(
    fds_executable: str, tmp_path: Path
) -> None:
    case = _case(tmp_path, "live_error")
    case.write_text(
        case.read_text(encoding="utf-8").replace("SURF_ID='BURNER'", "SURF_ID='NOPE'"),
        encoding="utf-8",
    )
    result = _run(fds_executable, case)
    # FDS 6.11.2 exits with code 0 and writes no CHID.out for an input error: a
    # status check must read the process's standard error, not only the exit code
    # and CHID.out.
    assert "ERROR(812): VENT 1 SURF_ID NOPE not found." in result.stderr
    assert "FDS was improperly set-up" in result.stderr
    assert not (tmp_path / "live_error.out").exists()


def test_slices_written_by_fds_are_read(fds_executable: str, tmp_path: Path) -> None:
    case = tmp_path / "slices.fds"
    case.write_text(
        (DATA_DIR / "fds_runs" / "slices.fds").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    result = _run(fds_executable, case)
    assert "completed successfully" in result.stdout + result.stderr
    listing: Any = list_slices(tmp_path, "slices")
    assert [item["location"] for item in listing["slices"]] == [
        "y = 0.4 m",
        "z = 0.65 m",
        "x = 0.5 m",
    ]
    report: Any = read_slice(tmp_path, "slices", 1)
    assert report["points_per_time"] == 198
    assert report["times_in_window"] > 1
    assert report["max"]["value"] > 100
    at_point: Any = read_slice_point(tmp_path, "slices", 1, report["max"]["location"])
    assert at_point["distance_m"] == 0
    assert at_point["statistics"]["max"] == report["max"]["value"]


def _tool(server: MCPServer, name: str, **arguments: object) -> dict[str, Any]:
    result = asyncio.run(server.call_tool(name, arguments))
    assert isinstance(result, CallToolResult)
    return result.structured_content  # type: ignore[return-value]


def _status_until(
    server: MCPServer, job_id: str, done: Callable[[dict[str, Any]], bool]
) -> dict[str, Any]:
    deadline = time.monotonic() + RUN_TIMEOUT_S
    while not done(status := _tool(server, "fds_get_status", job_id=job_id)):
        assert time.monotonic() < deadline, status
        time.sleep(0.5)
    return status


def test_tools_run_follow_and_read_a_simulation(
    fds_executable: str, tmp_path: Path
) -> None:
    _case(tmp_path, "tool_run")
    server = build_server(Settings(workspace=tmp_path, fds_command=(fds_executable,)))
    started = _tool(server, "fds_run_simulation", path="tool_run.fds")
    status = _status_until(server, started["job_id"], lambda s: s["state"] != "running")
    assert status["state"] == "completed", status
    assert status["progress"] == 1.0
    assert status["hrr_check"]["comparable"] is True, status["hrr_check"]
    results = _tool(server, "fds_read_results", directory=".", chid="tool_run")
    assert results["files"][0]["columns"][0]["name"] == "HRR"
    assert results["hrr_check"]["prescribed_peak_kw"] == pytest.approx(20.0)


def test_tools_stop_a_simulation(fds_executable: str, tmp_path: Path) -> None:
    _case(tmp_path, "tool_stop", t_end=600)
    server = build_server(Settings(workspace=tmp_path, fds_command=(fds_executable,)))
    _tool(server, "fds_run_simulation", path="tool_stop.fds")
    running = _status_until(
        server, "tool_stop.fds", lambda s: s["remaining_wall_s"] is not None
    )
    # FDS writes CHID_steps.csv as it goes: the estimate comes from its real format.
    assert running["state"] == "running" and running["remaining_wall_s"] > 0
    assert _tool(server, "fds_stop_simulation", job_id="tool_stop.fds")[
        "stop_requested"
    ]
    stopped = _status_until(server, "tool_stop.fds", lambda s: s["state"] != "running")
    assert stopped["state"] == "stopped by user"


def test_runner_reports_setup_errors_from_the_log(
    fds_executable: str, tmp_path: Path
) -> None:
    # The tools refuse this file (undefined SURF_ID) before FDS starts; the manager is
    # called directly to check how a run that FDS rejects is reported.
    case = _case(tmp_path, "run_error")
    case.write_text(
        case.read_text(encoding="utf-8").replace("SURF_ID='BURNER'", "SURF_ID='NOPE'"),
        encoding="utf-8",
    )
    manager = JobManager((fds_executable,), workspace=tmp_path)
    job, _ = manager.start(case)
    assert isinstance(job, Job)
    job.process.wait(timeout=RUN_TIMEOUT_S)
    _, status = manager.status(case)
    assert status.state == "failed"
    assert status.errors[0].startswith("ERROR(812): VENT 1 SURF_ID NOPE not found.")


def test_tools_compare_a_mesh_sensitivity_pair(
    fds_executable: str, tmp_path: Path
) -> None:
    coarse = _case(tmp_path, "coarse")
    fine = _case(tmp_path, "fine")
    fine.write_text(
        fine.read_text(encoding="utf-8").replace("IJK=10,10,10", "IJK=20,20,20"),
        encoding="utf-8",
    )
    server = build_server(Settings(workspace=tmp_path, fds_command=(fds_executable,)))
    # One run at a time (FDS_MCP_MAX_JOBS defaults to 1): the second one is queued
    # and starts by itself.
    assert _tool(server, "fds_run_simulation", path=coarse.name)["state"] == "started"
    assert _tool(server, "fds_run_simulation", path=fine.name)["state"] == "queued"
    for case in (coarse, fine):
        done = _status_until(
            server, case.name, lambda s: s["state"] not in ("queued", "running")
        )
        assert done["state"] == "completed", done
    report = _tool(
        server,
        "fds_compare_results",
        inputs=["coarse.fds", "fine.fds"],
        column="HRR",
        threshold=1.0,
    )
    assert report["compared_range_s"][1] == pytest.approx(1.0)
    reference, other = report["runs"]
    assert reference["max"] > 0 and other["max"] > 0
    assert other["difference"]["max_abs"] >= 0
    assert reference["first_crossing_s"] is not None
    chart = asyncio.run(
        server.call_tool(
            "fds_plot_results",
            {"inputs": ["coarse.fds", "fine.fds"], "columns": ["HRR"]},
        )
    )
    assert isinstance(chart, CallToolResult)
    assert [item.type for item in chart.content] == ["text", "image"]


def test_tools_restart_a_stopped_simulation(
    fds_executable: str, tmp_path: Path
) -> None:
    case = _case(tmp_path, "tool_restart", t_end=600)
    server = build_server(Settings(workspace=tmp_path, fds_command=(fds_executable,)))
    _tool(server, "fds_run_simulation", path=case.name)
    _status_until(server, case.name, lambda s: s["time_step"] is not None)
    _tool(server, "fds_stop_simulation", job_id=case.name)
    stopped = _status_until(server, case.name, lambda s: s["state"] != "running")
    assert stopped["state"] == "stopped by user"
    assert (tmp_path / "tool_restart_1.restart").is_file()
    end = round(stopped["simulated_time_s"] + 2.0, 1)
    started = _tool(
        server, "fds_run_simulation", path=case.name, restart=True, t_end=end
    )
    assert "restarts from tool_restart_1.restart" in started["notes"]
    finished = _status_until(server, case.name, lambda s: s["state"] != "running")
    assert finished["state"] == "completed", finished
    assert finished["simulated_time_s"] == pytest.approx(end)
    assert finished["progress"] == 1.0
    hrr: Any = read_results(tmp_path, "tool_restart", column="HRR")["series"]
    # FDS appends the restarted run to the CSV files: times run up to the new end.
    assert hrr["statistics"]["final"] is not None
    assert hrr["points"][-1][0] == pytest.approx(end)


def test_built_case_runs_and_burns_as_prescribed(
    fds_executable: str, tmp_path: Path
) -> None:
    server = build_server(Settings(workspace=tmp_path, fds_command=(fds_executable,)))
    built = _tool(
        server,
        "fds_build_case",
        path="built.fds",
        title="Built by fds_build_case",
        room=[1, 1, 1],
        cell_size=0.1,
        fire={"x": 0.5, "y": 0.5, "side": 0.2, "hrr_kw": 20},
        fuel="PROPANE",
        soot_yield=0.024,
        co_yield=0.005,
        t_end=3,
        openings=[{"wall": "x_max", "start": 0.2, "end": 0.8, "bottom": 0, "top": 0.9}],
        devices=[{"id": "T", "quantity": "TEMPERATURE", "x": 0.5, "y": 0.5, "z": 0.8}],
        slices=[{"quantity": "TEMPERATURE", "axis": "y", "position": 0.5}],
    )
    assert built["validation"]["valid"], built["validation"]
    _tool(server, "fds_run_simulation", path="built.fds")
    done = _status_until(
        server, "built.fds", lambda s: s["state"] not in ("queued", "running")
    )
    assert done["state"] == "completed", done
    assert done["hrr_check"]["verdict"] == "as prescribed", done["hrr_check"]
    variant = _tool(
        server,
        "fds_create_variant",
        source="built.fds",
        path="built_coarse.fds",
        changes=[
            {
                "group": "SURF",
                "parameter": "HRRPUA",
                "value": 1000,
                "record_id": "BURNER",
            }
        ],
        cell_size_factor=2,
    )
    assert variant["cells_after"] == variant["cells_before"] // 8
    _tool(server, "fds_run_simulation", path="built_coarse.fds")
    coarse = _status_until(
        server, "built_coarse.fds", lambda s: s["state"] not in ("queued", "running")
    )
    assert coarse["state"] == "completed", coarse
    assert coarse["hrr_check"]["verdict"] == "as prescribed", coarse["hrr_check"]
    assert (tmp_path / "built_coarse_hrr.csv").exists()
    report = _tool(
        server,
        "fds_write_report",
        inputs=["built.fds", "built_coarse.fds"],
        thresholds=[{"column": "T", "value": 30}],
    )
    # The small test fire is coarse on purpose (fast runs): only D*/dx is flagged.
    notes = report["summary"]["points_to_check"]
    assert notes and all("D*/dx" in note for note in notes), notes
    assert [run["state"] for run in report["summary"]["runs"]] == ["completed"] * 2
    assert {"hrr.png", "device_1.png", "slice_1.png"} <= set(report["files"])
    assert (tmp_path / "built_report" / "report.md").exists()


def test_electric_car_releases_the_prescribed_heat_and_hf(
    fds_executable: str, tmp_path: Path
) -> None:
    """HRR and HF follow the car fire curve; the HF surface keeps FDS stable."""
    case = RoomCase(
        chid="ev",
        title="Electric car",
        room=(8.0, 4.0, 3.0),
        cell_size=0.5,
        fire=None,
        fuel="PROPANE",
        soot_yield=0.1,
        co_yield=0.05,
        t_end=180.0,
        vehicles=[Vehicle("car_bev", 4.0, 2.0, battery_kwh=50.0)],
    )
    path = tmp_path / "ev.fds"
    path.write_text(build_room_case(case).text, encoding="utf-8")
    result = _run(fds_executable, path)
    assert "completed successfully" in result.stdout + result.stderr, result.stderr
    rows = list(csv.reader((tmp_path / "ev_hrr.csv").open(encoding="utf-8")))
    header = [name.strip() for name in rows[1]]
    data = [[float(value) for value in row] for row in rows[2:]]

    def released(column: str) -> float:
        index, time = header.index(column), header.index("Time")
        return sum(
            (after[time] - before[time]) * (before[index] + after[index]) / 2
            for before, after in itertools.pairwise(data)
        )

    # Curve integral over the first 180 s: 180 x 0.1625 / 2 = 14.625 s.
    assert released("HRR") == pytest.approx(8000 * 14.625, rel=0.05)
    assert released("MLR_HYDROGEN FLUORIDE") == pytest.approx(
        3.8 * 14.625 / 1190.4, rel=0.05
    )


@pytest.mark.parametrize("fuel", get_args(Fuel))
def test_every_builder_fuel_is_accepted_by_fds(
    fds_executable: str, tmp_path: Path, fuel: str
) -> None:
    case = RoomCase(
        chid="fuel",
        title=fuel,
        room=(0.4, 0.4, 0.4),
        cell_size=0.1,
        fire=Fire(x=0.2, y=0.2, side=0.2, hrr_kw=5.0),
        fuel=fuel,  # type: ignore[arg-type]
        soot_yield=0.01,
        co_yield=0.01,
        t_end=0.05,
    )
    path = tmp_path / "fuel.fds"
    path.write_text(build_room_case(case).text, encoding="utf-8")
    result = _run(fds_executable, path)
    assert "completed successfully" in result.stdout + result.stderr, result.stderr


TENABILITY_DEVICES = """\
&REAC FUEL='PROPANE', CO_YIELD=0.1, SOOT_YIELD=0.1 /
&DEVC ID='VIS', XYZ=0.5,0.5,0.8, QUANTITY='VISIBILITY' /
&DEVC ID='RAD', XYZ=0.9,0.5,0.3, QUANTITY='RADIATIVE HEAT FLUX GAS', ORIENTATION=-1,0,0 /
&DEVC ID='CO', XYZ=0.5,0.5,0.8, QUANTITY='VOLUME FRACTION', SPEC_ID='CARBON MONOXIDE' /
&DEVC ID='CO2', XYZ=0.5,0.5,0.8, QUANTITY='VOLUME FRACTION', SPEC_ID='CARBON DIOXIDE' /
&DEVC ID='FED', XYZ=0.5,0.5,0.8, QUANTITY='FED' /
"""


def test_tenability_reads_real_fds_devices(fds_executable: str, tmp_path: Path) -> None:
    case = _case(tmp_path, "tenable", t_end=3.0)
    text = case.read_text(encoding="utf-8").replace(
        "&REAC FUEL='PROPANE' /\n", TENABILITY_DEVICES
    )
    case.write_text(text, encoding="utf-8")
    result = _run(fds_executable, case)
    assert "completed successfully" in result.stdout + result.stderr
    report = _tool(
        build_server(Settings(workspace=tmp_path)),
        "fds_check_tenability",
        directory=".",
        chid="tenable",
    )
    criteria = {item["criterion"]: item for item in report["criteria"]}
    assert [item["criterion"] for item in report["missing"]] == ["fec"]
    assert report["notes"] == [
        "FED at XYZ=0.5,0.5,0.8 without HCN: counted as zero, the dose is "
        "underestimated if the fire releases it."
    ]
    # Over the burner the plume is above 60 C, and FDS units are read (mol/mol).
    assert criteria["temperature"]["first_time_s"] is not None
    assert {item["location"] for item in criteria["fed"]["locations"]} == {
        "FED",
        "XYZ=0.5,0.5,0.8",
    }
    assert report["end_time_s"] == pytest.approx(3.0, abs=0.1)


def test_outdoor_case_with_wind_runs(fds_executable: str, tmp_path: Path) -> None:
    server = build_server(Settings(workspace=tmp_path, fds_command=(fds_executable,)))
    built = _tool(
        server,
        "fds_build_case",
        path="yard.fds",
        title="Burner in the wind",
        room=[4, 2, 2],
        cell_size=0.2,
        fire={"x": 1.5, "y": 1, "side": 0.4, "hrr_kw": 50},
        fuel="PROPANE",
        soot_yield=0.024,
        co_yield=0.005,
        t_end=3,
        devices=[{"id": "V_UP", "quantity": "VELOCITY", "x": 0.3, "y": 1, "z": 1}],
        outdoor=True,
        wind={"speed_m_s": 3, "direction_deg": 270},
    )
    assert built["validation"]["valid"], built["validation"]
    assert "domain_check" in built
    _tool(server, "fds_run_simulation", path="yard.fds")
    done = _status_until(
        server, "yard.fds", lambda s: s["state"] not in ("queued", "running")
    )
    assert done["state"] == "completed", done
    # Upwind of the fire the flow is the wind FDS blows in through the open sides.
    series = read_results(tmp_path, "yard", kinds=("devc",), column="V_UP")["series"]
    assert series["points"][-1][1] == pytest.approx(3.0, abs=0.5)  # type: ignore[index]


EFFECTS_CASE = """\
&HEAD CHID='effects', TITLE='Open-air burner with targets' /
&MESH IJK=20,20,10, XB=0,10,0,10,0,5 /
&TIME T_END=3. /
&REAC FUEL='PROPANE', SOOT_YIELD=0.02 /
&SURF ID='BURNER', HRRPUA=1000. /
&VENT XB=4,6,4,6,0,0, SURF_ID='BURNER' /
&VENT DB='XMIN', SURF_ID='OPEN' /
&VENT DB='XMAX', SURF_ID='OPEN' /
&VENT DB='YMIN', SURF_ID='OPEN' /
&VENT DB='YMAX', SURF_ID='OPEN' /
&VENT DB='ZMAX', SURF_ID='OPEN' /
&DEVC ID='R1', QUANTITY='RADIATIVE HEAT FLUX GAS', XYZ=6.5,5,1, ORIENTATION=-1,0,0 /
&DEVC ID='R2', QUANTITY='RADIATIVE HEAT FLUX GAS', XYZ=8,5,1, ORIENTATION=-1,0,0 /
&DEVC ID='R3', QUANTITY='RADIATIVE HEAT FLUX GAS', XYZ=9.5,5,1, ORIENTATION=-1,0,0 /
&TAIL /
"""


def test_effect_distances_of_a_real_run(fds_executable: str, tmp_path: Path) -> None:
    case = tmp_path / "effects.fds"
    case.write_text(EFFECTS_CASE, encoding="utf-8")
    result = _run(fds_executable, case)
    assert "completed successfully" in result.stdout + result.stderr
    effects: Any = assess_run_effects(tmp_path, "effects", case, EffectSettings())
    assert effects["origin"] == [5.0, 5.0]
    # The 2 MW burner gives kW/m2 levels decreasing away from it, east of it.
    targets = sorted(effects["targets"]["thermal"], key=lambda item: item["distance_m"])
    peaks = [item["peak"] for item in targets]
    assert peaks == sorted(peaks, reverse=True) and peaks[0] > 3.0
    three = effects["thresholds"][0]["sectors"][0]
    assert three["direction_deg"] == 0.0 and three["distance_m"] is not None


def test_detection_sprinkler_and_extraction_run(
    fds_executable: str, tmp_path: Path
) -> None:
    server = build_server(Settings(workspace=tmp_path, fds_command=(fds_executable,)))
    sprinkler = {"id": "SPR_1", "x": 2.6, "y": 2, "z": 2.9, "flow_rate_l_min": 60}
    built = _tool(
        server,
        "fds_build_case",
        path="office.fds",
        title="Detection, sprinkler and extraction",
        room=[4, 4, 3],
        cell_size=0.2,
        fire={"x": 2, "y": 2, "side": 0.8, "hrr_kw": 640},
        fuel="PROPANE",
        soot_yield=0.1,
        co_yield=0.02,
        t_end=12,
        detectors=[{"id": "SD_1", "x": 3, "y": 2, "z": 2.9}],
        sprinklers=[{**sprinkler, "drop_diameter_um": 1000, "drop_speed_m_s": 5}],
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
    assert built["validation"]["valid"], built["validation"]
    _tool(server, "fds_run_simulation", path="office.fds")
    done = _status_until(
        server, "office.fds", lambda s: s["state"] not in ("queued", "running")
    )
    assert done["state"] == "completed", done
    results = _tool(server, "fds_read_results", directory=".", chid="office")
    switched = {item["id"] for item in results["activations"] if item["activated"]}
    assert {"SD_1", "SPR_1"} <= switched
    # The case without extraction is a variant.
    variant = _tool(
        server,
        "fds_create_variant",
        source="office.fds",
        path="office_no_extraction.fds",
        changes=[
            {
                "group": "SURF",
                "parameter": "VOLUME_FLOW",
                "value": 0,
                "record_id": "EXTRACT_1",
            }
        ],
    )
    assert variant["validation"]["valid"], variant["validation"]


def test_vehicle_ignition_by_heat_flux_and_jet_fan_run(
    fds_executable: str, tmp_path: Path
) -> None:
    server = build_server(Settings(workspace=tmp_path, fds_command=(fds_executable,)))
    built = _tool(
        server,
        "fds_build_case",
        path="park.fds",
        title="Car ignited by a burner, jet fan",
        room=[8, 4, 3],
        cell_size=0.25,
        fire={"x": 1, "y": 2, "side": 1, "hrr_kw": 1000},
        fuel="PROPANE",
        soot_yield=0.1,
        co_yield=0.02,
        t_end=15,
        vehicles=[
            {
                "kind": "car_ice",
                "x": 5,
                "y": 2,
                "ignition_heat_flux_kw_m2": 1,
                "ignition_delay_s": 2,
            }
        ],
        jet_fans=[
            {
                "id": "JF_1",
                "x": 2,
                "y": 3.5,
                "z": 2.5,
                "direction": "+x",
                "flow_m3_s": 1,
                "section_m": 0.5,
                "activation_time_s": 1,
            }
        ],
    )
    assert built["validation"]["valid"], built["validation"]
    _tool(server, "fds_run_simulation", path="park.fds")
    done = _status_until(
        server, "park.fds", lambda s: s["state"] not in ("queued", "running")
    )
    assert done["state"] == "completed", done
    results = _tool(server, "fds_read_results", directory=".", chid="park")
    times = {
        item["id"]: item["time_s"]
        for item in results["activations"]
        if item["activated"]
    }
    assert {"JF_1_START", "VEHICLE_1_FLUX", "VEHICLE_1_IGNITION"} <= set(times)
    # The delay control switches 2 s after the flux control.
    assert times["VEHICLE_1_IGNITION"] - times["VEHICLE_1_FLUX"] == pytest.approx(
        2, abs=0.2
    )
