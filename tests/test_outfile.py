from __future__ import annotations

import pytest

from fds_mcp.outfile import parse_out_file, parse_out_text

from .conftest import OUT_DIR


def test_completed_run() -> None:
    status = parse_out_file(OUT_DIR / "completed.out")
    assert status.state == "completed"
    assert status.chid == "simple_test"
    assert status.revision == "FDS-6.11.2-0-g8e4c2c4-release"
    assert status.end_time_s == 60.0
    assert status.total_cells == 20736
    assert (status.mpi_processes, status.openmp_threads) == (1, 4)
    assert status.time_step == 1754
    assert status.simulated_time_s == 60.0
    assert status.step_size_s == pytest.approx(0.0342)
    assert status.max_cfl == pytest.approx(0.91)
    assert status.wall_clock_s == pytest.approx(510.874)
    assert status.progress == 1.0


def test_running() -> None:
    status = parse_out_file(OUT_DIR / "running.out")
    assert status.state == "running"
    assert status.stop_message is None
    assert status.progress == pytest.approx(19.87 / 60)
    assert status.to_dict()["progress"] == status.progress


def test_numerical_instability() -> None:
    status = parse_out_file(OUT_DIR / "instability.out")
    assert status.state == "failed"
    assert status.errors == [status.stop_message]
    assert "Numerical Instability" in str(status.stop_message)


def test_abridged_format_stopped_by_user() -> None:
    status = parse_out_file(OUT_DIR / "abridged.out")
    assert status.state == "stopped by user"
    assert status.mpi_processes == 48
    assert (status.time_step, status.simulated_time_s) == (200, 8.31)
    assert status.step_size_s == pytest.approx(0.0419)


@pytest.mark.parametrize(
    ("text", "state"),
    [
        ("", "not started"),
        ("ERROR(101): Problem with the HEAD line (CHID: x)", "failed"),
        ("STOP: Set-up only (CHID: x)", "completed"),
        (
            "STOP: FDS was stopped by KILL control function and completed successfully (CHID: x)",
            "completed",
        ),
        ("ERROR: FDS was improperly set-up - FDS stopped (CHID: x)", "failed"),
    ],
)
def test_states(text: str, state: str) -> None:
    assert parse_out_text(text).state == state


def test_overflowed_fields_and_warnings() -> None:
    text = (
        "   Simulation End Time (s)          ******\n"
        "WARNING: DEVC tc is not within any mesh.\n"
        "       Time Step       10   December 3, 2026  10:00:00\n"
    )
    status = parse_out_text(text)
    assert status.end_time_s is None
    assert status.progress is None
    assert status.warnings == ["WARNING: DEVC tc is not within any mesh."]
    assert status.state == "running"


def test_real_outputs_of_fds_6_11_2() -> None:
    completed = parse_out_file(OUT_DIR / "real_completed.out")
    assert completed.state == "completed"
    assert (completed.chid, completed.total_cells) == ("tiny", 1000)
    assert completed.revision == "FDS-6.11.2-0-g8e4c2c4-release"
    assert completed.simulated_time_s == 1.0
    assert completed.progress == 1.0
    stopped = parse_out_file(OUT_DIR / "real_stopped.out")
    assert stopped.state == "stopped by user"
    assert stopped.stop_message == "STOP: FDS stopped by user (CHID: tiny_stop)"
    assert stopped.progress == pytest.approx(2.48617 / 60)
    running = parse_out_file(OUT_DIR / "real_running.out")
    assert running.state == "running"
    assert running.stop_message is None
    assert running.time_step == 40


def test_restart_appends_a_run_to_the_out_file() -> None:
    # &MISC RESTART=T appends a short header (no domain, no end time) and the new
    # run to CHID.out: only that last run tells the state.
    running = parse_out_file(OUT_DIR / "real_restart_running.out")
    assert running.state == "running"
    assert running.stop_message is None
    assert running.time_step == 4200
    assert running.simulated_time_s == pytest.approx(126.3481)
    assert running.end_time_s is None and running.progress is None
    assert (running.chid, running.total_cells) == ("rs", 1000)
    assert running.title == "Tiny burner for integration tests"
    finished = parse_out_file(OUT_DIR / "real_restarted.out")
    assert finished.state == "completed"
    assert finished.simulated_time_s == pytest.approx(130.0)
    assert finished.errors == [] and finished.end_time_s is None
