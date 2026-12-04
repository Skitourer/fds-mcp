"""fds_run_simulation, fds_get_status and fds_stop_simulation through the MCP server."""

from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Any

import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

from fds_mcp.config import Settings
from fds_mcp.server import build_server

from .test_runner import CASE, FAKE_FDS, WAIT_S


def _server(workspace: Path) -> MCPServer:
    return build_server(Settings(workspace=workspace, fds_command=FAKE_FDS))


def _call(server: MCPServer, tool: str, **arguments: object) -> dict[str, Any]:
    result = asyncio.run(server.call_tool(tool, arguments))
    assert isinstance(result, CallToolResult)
    return result.structured_content  # type: ignore[return-value]


def _wait(server: MCPServer, job_id: str) -> dict[str, Any]:
    deadline = time.monotonic() + WAIT_S
    while (status := _call(server, "fds_get_status", job_id=job_id))["state"] in (
        "queued",
        "running",
    ):
        assert time.monotonic() < deadline, status
        time.sleep(0.05)
    return status


def test_run_then_status_then_results(tmp_path: Path) -> None:
    (tmp_path / "cases").mkdir()
    (tmp_path / "cases" / "run.fds").write_text(CASE, encoding="utf-8")
    server = _server(tmp_path)
    started = _call(server, "fds_run_simulation", path="cases/run.fds")
    assert started["job_id"] == "cases/run.fds"
    assert started["state"] == "started"
    assert started["log"] == "cases/run.log"
    assert started["command"][-1] == "run.fds"
    status = _wait(server, started["job_id"])
    assert status["state"] == "completed"
    assert status["progress"] == 1.0
    assert status["tracked"] is True
    assert "fds_read_results" in status["message"]
    assert "hrr_check" not in status
    (tmp_path / "cases" / "run_hrr.csv").write_text(
        "s,kW\nTime,HRR\n0,0\n1,0\n", encoding="utf-8"
    )
    checked = _call(server, "fds_get_status", job_id="cases/run.fds")
    assert checked["hrr_check"]["reason"].startswith("no burner")
    stop = _call(server, "fds_stop_simulation", job_id="cases/run.fds")
    assert stop["stop_requested"] is False
    assert not (tmp_path / "cases" / "run.stop").exists()


def test_stop_through_the_tools(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_FDS_STEP_S", "0.05")
    (tmp_path / "run.fds").write_text(CASE.replace("T_END=1.", "T_END=600."))
    server = _server(tmp_path)
    _call(server, "fds_run_simulation", path="run.fds")
    deadline = time.monotonic() + WAIT_S
    while _call(server, "fds_get_status", job_id="run.fds")["time_step"] is None:
        assert time.monotonic() < deadline
        time.sleep(0.05)
    stop = _call(server, "fds_stop_simulation", job_id="run.fds")
    assert stop["stop_requested"] is True
    assert _wait(server, "run.fds")["state"] == "stopped by user"


def test_untracked_run_and_not_started(tmp_path: Path) -> None:
    (tmp_path / "run.fds").write_text(CASE, encoding="utf-8")
    server = _server(tmp_path)
    assert _call(server, "fds_get_status", job_id="run.fds")["state"] == "not started"
    (tmp_path / "run.out").write_text(
        " Simulation End Time (s)          1.0\n"
        " Time Step:     1, Simulation Time:     0.10 s, Step Size: 0.100E+00 s\n",
        encoding="utf-8",
    )
    status = _call(server, "fds_get_status", job_id="run.fds")
    assert status["state"] == "running" and status["tracked"] is False
    assert "not started by this server" in status["note"]


def test_failed_run_reports_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_FDS_MODE", "error")
    (tmp_path / "run.fds").write_text(CASE, encoding="utf-8")
    server = _server(tmp_path)
    _call(server, "fds_run_simulation", path="run.fds")
    deadline = time.monotonic() + WAIT_S
    while (status := _call(server, "fds_get_status", job_id="run.fds"))[
        "state"
    ] != "failed":
        assert time.monotonic() < deadline
        time.sleep(0.05)
    assert status["errors"][0].startswith("ERROR(812)")
    assert status["log"] == "run.log"


@pytest.mark.parametrize(
    ("text", "arguments", "message"),
    [
        (
            CASE + "&OBST XB=0,1,0,1,0,1, SURF_ID='NOPE' /\n",
            {},
            "Fix these errors",
        ),
        (CASE, {"mpi_processes": 2}, "one mesh per process"),
        (CASE + "&DUMP RESULTS_DIR='x;id' /\n", {}, "RESULTS_DIR"),
    ],
)
def test_refused_runs(
    tmp_path: Path, text: str, arguments: dict[str, object], message: str
) -> None:
    (tmp_path / "run.fds").write_text(text, encoding="utf-8")
    with pytest.raises(ToolError, match=message):
        _call(_server(tmp_path), "fds_run_simulation", path="run.fds", **arguments)


def test_program_that_cannot_start(tmp_path: Path) -> None:
    (tmp_path / "run.fds").write_text(CASE, encoding="utf-8")
    server = build_server(
        Settings(workspace=tmp_path, fds_command=(str(tmp_path / "missing-fds"),))
    )
    with pytest.raises(ToolError, match="could not be started"):
        _call(server, "fds_run_simulation", path="run.fds")


def test_job_outside_the_workspace_is_refused(tmp_path: Path) -> None:
    (tmp_path / "work").mkdir()
    (tmp_path / "run.fds").write_text(CASE, encoding="utf-8")
    server = _server(tmp_path / "work")
    for tool, argument in (
        ("fds_run_simulation", {"path": "../run.fds"}),
        ("fds_get_status", {"job_id": "../run.fds"}),
        ("fds_stop_simulation", {"job_id": "../run.fds"}),
    ):
        with pytest.raises(ToolError, match="outside the allowed workspace"):
            _call(server, tool, **argument)


def test_unreadable_input_in_status(tmp_path: Path) -> None:
    (tmp_path / "run.fds").write_text("&HEAD CHID='a b' /\n", encoding="utf-8")
    server = _server(tmp_path)
    for tool in ("fds_get_status", "fds_stop_simulation"):
        with pytest.raises(ToolError, match="simple CHID"):
            _call(server, tool, job_id="run.fds")


def test_restart_through_the_tools(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_FDS_STEP_S", "0.02")
    case = tmp_path / "run.fds"
    case.write_text(CASE.replace("T_END=1.", "T_END=600."))
    server = _server(tmp_path)
    with pytest.raises(ToolError, match=r"run_1\.restart missing"):
        _call(server, "fds_run_simulation", path="run.fds", restart=True)
    _call(server, "fds_run_simulation", path="run.fds", restart=False)
    deadline = time.monotonic() + WAIT_S
    while _call(server, "fds_get_status", job_id="run.fds")["time_step"] is None:
        assert time.monotonic() < deadline
        time.sleep(0.05)
    _call(server, "fds_stop_simulation", job_id="run.fds")
    stopped = _wait(server, "run.fds")
    assert stopped["state"] == "stopped by user"
    end = stopped["simulated_time_s"] + 0.5
    started = _call(
        server, "fds_run_simulation", path="run.fds", restart=True, t_end=end
    )
    assert started["notes"][:2] == [
        "set RESTART=.TRUE. in &MISC",
        f"set T_END={end:g} in &TIME",
    ]
    assert "restarts from run_1.restart" in started["notes"]
    finished = _wait(server, "run.fds")
    assert finished["state"] == "completed"
    assert finished["simulated_time_s"] == pytest.approx(end, abs=0.11)
    assert finished["progress"] == 1.0
    with pytest.raises(ToolError, match="not beyond"):
        _call(server, "fds_run_simulation", path="run.fds")
    _call(server, "fds_run_simulation", path="run.fds", restart=False, t_end=0.5)
    assert "RESTART" not in case.read_text()
    assert _wait(server, "run.fds")["state"] == "completed"


def test_remaining_time_while_running(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 0.1 s simulated every 0.02 s of wall time: about 5 s simulated per second.
    monkeypatch.setenv("FAKE_FDS_STEP_S", "0.02")
    (tmp_path / "run.fds").write_text(CASE.replace("T_END=1.", "T_END=600."))
    server = _server(tmp_path)
    _call(server, "fds_run_simulation", path="run.fds")
    deadline = time.monotonic() + WAIT_S
    while (status := _call(server, "fds_get_status", job_id="run.fds"))[
        "remaining_wall_s"
    ] is None:
        assert time.monotonic() < deadline, status
        time.sleep(0.05)
    assert 30 < status["remaining_wall_s"] < 600
    _call(server, "fds_stop_simulation", job_id="run.fds")
    assert _wait(server, "run.fds")["remaining_wall_s"] is None


def test_series_queued_through_the_tools(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_FDS_STEP_S", "0.02")
    (tmp_path / "coarse.fds").write_text(CASE.replace("'run'", "'coarse'"))
    (tmp_path / "fine.fds").write_text(CASE.replace("'run'", "'fine'"))
    (tmp_path / "extra.fds").write_text(CASE.replace("'run'", "'extra'"))
    server = _server(tmp_path)
    assert _call(server, "fds_run_simulation", path="coarse.fds")["state"] == "started"
    queued = _call(server, "fds_run_simulation", path="fine.fds")
    assert queued["state"] == "queued"
    assert queued["queue_position"] in (1, None)
    assert "queued at position 1" in queued["notes"][-1]
    _call(server, "fds_run_simulation", path="extra.fds")
    removed = _call(server, "fds_stop_simulation", job_id="extra.fds")
    assert removed["stop_requested"] and "queue" in removed["message"]
    assert _wait(server, "coarse.fds")["state"] == "completed"
    assert _wait(server, "fine.fds")["state"] == "completed"
    assert _call(server, "fds_get_status", job_id="extra.fds")["state"] == "not started"
