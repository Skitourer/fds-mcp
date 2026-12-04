"""Launch checks and the job manager, with a fake FDS that runs on any OS."""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path
from typing import cast

import pytest

from fds_mcp.geometry import build_domain
from fds_mcp.outfile import OutStatus
from fds_mcp.parser import parse_text
from fds_mcp.runner import (
    Job,
    JobManager,
    LaunchError,
    QueuedRun,
    RunStatus,
    build_command,
    case_chid,
    check_file_references,
    check_processes,
    combine_state,
    file_signature,
    fortran_real,
    log_errors,
    start_failure,
)

FAKE_FDS = (sys.executable, str(Path(__file__).parent / "fake_fds.py"))
CASE = """\
&HEAD CHID='run', TITLE='Runner test' /
&MESH IJK=10,10,10, XB=0,1,0,1,0,1 /
&TIME T_END=1. /
&TAIL /
"""
TWO_MESHES = """\
&MESH IJK=10,10,10, XB=0,1,0,1,0,1 /
&MESH IJK=10,10,10, XB=1,2,0,1,0,1 /
"""
TWO_MESH_CASE = CASE.replace("&MESH IJK=10,10,10, XB=0,1,0,1,0,1 /\n", TWO_MESHES)
WAIT_S = 30


def _case(tmp_path: Path, text: str = CASE, name: str = "run.fds") -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def _manager(tmp_path: Path, **options: object) -> JobManager:
    settings: dict[str, object] = {
        "fds_command": FAKE_FDS,
        "workspace": tmp_path,
        "cpu_count": 8,
    }
    settings.update(options)
    return JobManager(**settings)  # type: ignore[arg-type]


def _wait(manager: JobManager, case: Path, until: str | None = None) -> RunStatus:
    deadline = time.monotonic() + WAIT_S
    while True:
        status = manager.status(case)[1]
        done = status.state == until if until else status.state != "running"
        if done:
            return status
        assert time.monotonic() < deadline, f"still {status.state}"
        time.sleep(0.05)


def _wait_for_steps(manager: JobManager, case: Path) -> None:
    deadline = time.monotonic() + WAIT_S
    while not ((out := manager.status(case)[1].out) and out.time_step):
        assert time.monotonic() < deadline, "the fake FDS did not start"
        time.sleep(0.05)


def test_chid_comes_from_head_or_file_name(tmp_path: Path) -> None:
    assert case_chid(parse_text(CASE), tmp_path / "x.fds") == "run"
    assert (
        case_chid(parse_text("&HEAD TITLE='t' /"), tmp_path / "room_1.fds") == "room_1"
    )
    with pytest.raises(LaunchError, match="simple CHID"):
        case_chid(parse_text("&HEAD CHID='a b' /"), tmp_path / "x.fds")


@pytest.mark.parametrize(
    ("text", "mpi", "threads", "message"),
    [
        (TWO_MESHES, 0, 1, "at least 1"),
        (TWO_MESHES, 2, 8, "exceed the 8 CPU"),
        (TWO_MESHES, 3, 1, "at least one mesh per process"),
        (TWO_MESHES.replace("/\n&MESH", "MPI_PROCESS=2 /\n&MESH", 1), 2, 1, ">= 2"),
        (TWO_MESHES + "&MESH IJK=10,10,10, XB=2,3,0,1,0,1 /\n", 2, 1, "every MESH"),
    ],
)
def test_process_counts_fds_would_reject(
    text: str, mpi: int, threads: int, message: str
) -> None:
    with pytest.raises(LaunchError, match=message):
        check_processes(build_domain(parse_text(text)), mpi, threads, cpu_count=8)


def test_process_counts_fds_accepts() -> None:
    domain = build_domain(parse_text(TWO_MESHES))
    check_processes(domain, 1, 4, cpu_count=8)
    check_processes(domain, 2, 2, cpu_count=8)
    three = TWO_MESHES.replace(" /", ", MPI_PROCESS=0 /") + (
        "&MESH IJK=10,10,10, XB=2,3,0,1,0,1, MPI_PROCESS=1 /\n"
    )
    check_processes(build_domain(parse_text(three)), 2, 1, cpu_count=8)


@pytest.mark.parametrize(
    "results_dir", ["out; rm -rf ~", "/abs/out", "../out", "a b", "$(id)"]
)
def test_unsafe_results_dir_is_refused(tmp_path: Path, results_dir: str) -> None:
    records = parse_text(f"&DUMP RESULTS_DIR='{results_dir}' /")
    with pytest.raises(LaunchError, match="RESULTS_DIR"):
        check_file_references(records, tmp_path, None)


def test_concatenated_files_stay_in_the_workspace(tmp_path: Path) -> None:
    check_file_references(
        parse_text("&DUMP RESULTS_DIR='results/run_1/' /"), tmp_path, tmp_path
    )
    inside = parse_text("&CATF OTHER_FILES='walls.fds','sub/fires.fds' /")
    check_file_references(inside, tmp_path, tmp_path)
    check_file_references(parse_text("&CATF OTHER_FILES='../x.fds' /"), tmp_path, None)
    with pytest.raises(LaunchError, match="outside the workspace"):
        check_file_references(
            parse_text("&CATF OTHER_FILES='../x.fds' /"), tmp_path, tmp_path
        )


def test_command_is_an_argument_list() -> None:
    assert build_command(["fds"], [], 1, "a b.fds") == ["fds", "a b.fds"]
    assert build_command(["fds"], ["mpiexec"], 4, "c.fds") == [
        "mpiexec",
        "-n",
        "4",
        "fds",
        "c.fds",
    ]


def test_log_errors_keeps_error_lines() -> None:
    log = "Starting FDS\n ERROR(812): VENT 1 SURF_ID NOPE not found.\nWARNING: x\n"
    assert log_errors(log) == ["ERROR(812): VENT 1 SURF_ID NOPE not found."]


def _out(state: str) -> OutStatus:
    return OutStatus(state=state)


@pytest.mark.parametrize(
    ("out", "errors", "running", "expected"),
    [
        (_out("completed"), [], False, "completed"),
        (_out("stopped by user"), [], True, "stopped by user"),
        (_out("running"), [], True, "running"),
        (None, [], True, "running"),
        (None, ["ERROR: x"], False, "failed"),
        (None, [], False, "failed"),
        (_out("running"), [], False, "failed"),
        (_out("running"), [], None, "running"),
        (None, [], None, "not started"),
        (None, ["ERROR: x"], None, "failed"),
    ],
)
def test_combined_state(
    out: OutStatus | None, errors: list[str], running: bool | None, expected: str
) -> None:
    assert combine_state(out, errors, running) == expected


def test_unsafe_file_name_is_refused(tmp_path: Path) -> None:
    case = _case(tmp_path, name="a&calc.fds")
    with pytest.raises(LaunchError, match="rename the file"):
        _manager(tmp_path).start(case)


def test_run_completes_and_is_followed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FDS_MCP_TOKEN", "secret-token-for-tests")
    case = _case(tmp_path)
    (tmp_path / "run.stop").touch()
    (tmp_path / "run.log").write_text("old log", encoding="utf-8")
    manager = _manager(tmp_path)
    job, notes = manager.start(case, openmp_threads=2)
    assert isinstance(job, Job)
    assert notes == ["removed run.stop left by an earlier stop"]
    assert job.command == [*FAKE_FDS, "run.fds"]
    status = _wait(manager, case)
    assert status.state == "completed", status
    # FDS writes its final message before it exits: CHID.out can say "completed"
    # while the process is still closing.
    job.process.wait(timeout=WAIT_S)
    status = manager.status(case)[1]
    assert status.tracked and status.exit_code == 0
    assert status.out is not None and status.out.openmp_threads == 2
    assert status.out.progress == 1.0
    log = (tmp_path / "run.log").read_text(encoding="utf-8")
    assert "Starting fake FDS" in log
    assert "token visible: False" in log
    # A new manager (server restart) rebuilds the state from the files.
    _, untracked = _manager(tmp_path).status(case)
    assert untracked.state == "completed" and not untracked.tracked


def test_stop_file_ends_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_FDS_STEP_S", "0.05")
    case = _case(tmp_path, CASE.replace("T_END=1.", "T_END=600."))
    manager = _manager(tmp_path)
    manager.start(case)
    _wait_for_steps(manager, case)
    assert manager.request_stop(case)[1] == "running"
    status = _wait(manager, case)
    assert status.state == "stopped by user"
    assert manager.request_stop(case)[1] == "stopped by user"


def test_setup_error_from_the_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_FDS_MODE", "error")
    case = _case(tmp_path)
    manager = _manager(tmp_path)
    manager.start(case)
    status = _wait(manager, case, until="failed")
    assert status.exit_code == 0
    assert status.errors[0].startswith("ERROR(812)")


def test_crash_is_a_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_FDS_MODE", "crash")
    case = _case(tmp_path)
    manager = _manager(tmp_path)
    manager.start(case)
    deadline = time.monotonic() + WAIT_S
    while manager.jobs[case].process.poll() is None:
        assert time.monotonic() < deadline
        time.sleep(0.05)
    status = manager.status(case)[1]
    assert status.state == "failed" and status.exit_code == 3


class _FinishingProcess:
    """A process that writes its final CHID.out and exits when it is first polled."""

    def __init__(self, out_file: Path) -> None:
        self.out_file = out_file

    def poll(self) -> int:
        if not self.out_file.read_text(encoding="utf-8").endswith("successfully\n"):
            with self.out_file.open("a", encoding="utf-8") as out:
                out.write("\nSTOP: FDS completed successfully (CHID: run)\n")
        return 0


def test_run_ending_during_a_status_check_is_not_failed(tmp_path: Path) -> None:
    case = _case(tmp_path)
    out_file = tmp_path / "run.out"
    out_file.write_text(
        " Time Step:     1, Simulation Time:     0.10 s, Step Size: 0.100E+00 s\n",
        encoding="utf-8",
    )
    manager = _manager(tmp_path)
    manager.jobs[case] = Job(
        case=manager.load_case(case)[0],
        process=cast("subprocess.Popen[bytes]", _FinishingProcess(out_file)),
        command=[],
        started=time.monotonic(),
        mpi_processes=1,
        openmp_threads=1,
    )
    # FDS can write its final message and exit between the reading of CHID.out and
    # the poll of the process: the status must not call that run failed.
    assert manager.status(case)[1].state == "completed"


LINUX_LOADER_LOG = (
    "fds: error while loading shared libraries: libmpi.so.12: cannot open shared "
    "object file: No such file or directory\n"
)


@pytest.mark.parametrize(
    ("exit_code", "log", "expected"),
    [
        (3221225781, "", "a DLL (Windows status 0xC0000135) is missing"),
        (-1073741515, "", "a DLL (Windows status 0xC0000135) is missing"),
        (127, LINUX_LOADER_LOG, "libmpi.so.12 is missing"),
        (None, LINUX_LOADER_LOG, "libmpi.so.12 is missing"),
    ],
)
def test_start_failure_names_the_missing_library(
    exit_code: int | None, log: str, expected: str
) -> None:
    message = start_failure(exit_code, log)
    assert message is not None
    assert message.startswith(f"FDS could not start: {expected}")
    assert "fdsinit" in message


@pytest.mark.parametrize(
    ("exit_code", "log"), [(None, ""), (0, ""), (3, "ERROR(812): x"), (127, "")]
)
def test_start_failure_ignores_other_ends(exit_code: int | None, log: str) -> None:
    assert start_failure(exit_code, log) is None


def test_missing_library_is_explained(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_FDS_MODE", "missing_library")
    case = _case(tmp_path)
    manager = _manager(tmp_path)
    manager.start(case)
    status = _wait(manager, case, until="failed")
    assert status.errors[0].startswith("FDS could not start: libmpi.so.12 is missing")


def test_mpi_run_goes_through_mpiexec(tmp_path: Path) -> None:
    case = _case(tmp_path, TWO_MESH_CASE)
    manager = _manager(tmp_path, mpiexec_command=FAKE_FDS)
    job, _ = manager.start(case, mpi_processes=2)
    assert isinstance(job, Job)
    assert job.command[2:4] == ["-n", "2"]
    status = _wait(manager, case)
    assert status.out is not None and status.out.mpi_processes == 2


def test_capacity_and_duplicates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_FDS_STEP_S", "0.05")
    first = _case(tmp_path, CASE.replace("T_END=1.", "T_END=600."))
    second = _case(tmp_path, CASE.replace("'run'", "'other'"), "other.fds")
    manager = _manager(tmp_path)
    manager.start(first)
    try:
        with pytest.raises(LaunchError, match="already running"):
            manager.start(first)
        queued, notes = manager.start(second)
        assert isinstance(queued, QueuedRun)
        assert notes[-1].startswith("queued at position 1: 1 run(s) going")
        status = manager.status(second)[1]
        assert status.state == "queued" and status.queue_position == 1
        with pytest.raises(LaunchError, match="already queued"):
            manager.start(second)
    finally:
        manager.request_stop(first)
        _wait(manager, first)
    # The queued run starts by itself once the first has ended.
    assert _wait(manager, second, until="completed").tracked


def test_queued_run_taken_out_of_the_queue(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_FDS_STEP_S", "0.05")
    monkeypatch.setattr("fds_mcp.runner.MAX_QUEUED", 1)
    first = _case(tmp_path, CASE.replace("T_END=1.", "T_END=600."))
    second = _case(tmp_path, CASE.replace("'run'", "'other'"), "other.fds")
    third = _case(tmp_path, CASE.replace("'run'", "'third'"), "third.fds")
    manager = _manager(tmp_path)
    manager.start(first)
    try:
        manager.start(second)
        with pytest.raises(LaunchError, match=r"queue is full \(1 runs\)"):
            manager.start(third)
        assert manager.request_stop(second)[1] == "queued"
        assert manager.status(second)[1].state == "not started"
    finally:
        manager.request_stop(first)
        _wait(manager, first)
    assert manager.queue == []
    assert second not in manager.jobs


def test_queued_run_that_cannot_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_FDS_STEP_S", "0.05")
    first = _case(tmp_path, CASE.replace("T_END=1.", "T_END=600."))
    second = _case(tmp_path, CASE.replace("'run'", "'other'"), "other.fds")
    manager = _manager(tmp_path)
    manager.start(first)
    try:
        queued, _ = manager.start(second)
        assert isinstance(queued, QueuedRun)
        # The FDS program disappears while the run waits.
        queued.command[0] = str(tmp_path / "missing_fds")
    finally:
        manager.request_stop(first)
        _wait(manager, first)
    status = _wait(manager, second, until="failed")
    assert status.errors[0].startswith("FDS could not be started")
    # Submitting it again clears the error.
    manager.start(second)
    assert _wait(manager, second, until="completed").tracked


def _not_found(name: str) -> None:
    return None


def _in_opt(name: str) -> str:
    return f"/opt/{name}"


def test_missing_programs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("shutil.which", _not_found)
    case = _case(tmp_path, TWO_MESH_CASE)
    with pytest.raises(LaunchError, match="FDS_EXECUTABLE"):
        _manager(tmp_path, fds_command=()).start(case)
    with pytest.raises(LaunchError, match="FDS_MPIEXEC"):
        _manager(tmp_path).start(case, mpi_processes=2)


def test_programs_found_on_the_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("shutil.which", _in_opt)
    manager = _manager(tmp_path, fds_command=())
    assert manager._fds() == ("/opt/fds",)  # pyright: ignore[reportPrivateUsage]
    assert manager._mpiexec(2) == ("/opt/mpiexec",)  # pyright: ignore[reportPrivateUsage]


def test_restarted_run_takes_its_end_time_from_the_input(tmp_path: Path) -> None:
    case = _case(tmp_path, CASE.replace("T_END=1.", "T_END=130."))
    out_dir = Path(__file__).parent / "data" / "out"
    (tmp_path / "run.out").write_text(
        (out_dir / "real_restart_running.out").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    status = _manager(tmp_path).status(case)[1]
    assert status.state == "running"
    assert status.out is not None and status.out.end_time_s == 130.0
    assert status.out.progress == pytest.approx(126.3481 / 130)


def test_prepare_edits_restart_and_end_time(tmp_path: Path) -> None:
    case = _case(tmp_path)
    manager = _manager(tmp_path)
    assert manager.prepare(case, restart=None, t_end=None) == []
    notes = manager.prepare(case, restart=True, t_end=130.0)
    assert notes == ["set RESTART=.TRUE. in &MISC", "set T_END=130 in &TIME"]
    records = {record.group: record for record in parse_text(case.read_text())}
    assert records["MISC"].params["RESTART"] is True
    assert records["TIME"].number("T_END") == 130.0
    assert manager.prepare(case, restart=False, t_end=None) == [
        "removed RESTART from &MISC (the run starts from the beginning)"
    ]
    assert "RESTART" not in case.read_text()
    with pytest.raises(LaunchError, match="t_end must be a positive number"):
        manager.prepare(case, restart=None, t_end=-1.0)


def test_restart_needs_restart_files_and_a_later_end(tmp_path: Path) -> None:
    case = _case(
        tmp_path, TWO_MESH_CASE.replace("&TAIL /", "&MISC RESTART=T /\n&TAIL /")
    )
    manager = _manager(tmp_path)
    with pytest.raises(LaunchError, match=r"run_1\.restart and run_2\.restart missing"):
        manager.start(case)
    (tmp_path / "run_1.restart").write_bytes(b"")
    (tmp_path / "run_2.restart").write_bytes(b"")
    (tmp_path / "run.out").write_text(
        " Time Step:     10, Simulation Time:      1.00 s\n"
        "STOP: FDS stopped by user (CHID: run)\n",
        encoding="utf-8",
    )
    with pytest.raises(LaunchError, match=r"T_END = 1 s is not beyond the 1 s"):
        manager.start(case)
    case.write_text(case.read_text().replace("T_END=1.", "T_END=2."))
    job, notes = manager.start(case)
    assert isinstance(job, Job)
    assert "restarts from run_1.restart" in " ".join(notes)
    job.process.wait(timeout=WAIT_S)


def test_restart_chid_names_the_restart_files(tmp_path: Path) -> None:
    case = _case(
        tmp_path,
        CASE.replace("&TAIL /", "&MISC RESTART=T, RESTART_CHID='old' /\n&TAIL /"),
    )
    with pytest.raises(LaunchError, match=r"old_1\.restart missing"):
        _manager(tmp_path).start(case)


@pytest.mark.parametrize(
    ("value", "literal"),
    [(130.0, "130."), (1.5, "1.5"), (0.25, "0.25"), (1e6, "1000000.")],
)
def test_fortran_real(value: float, literal: str) -> None:
    assert fortran_real(value) == literal


class _RunningProcess:
    """A process that has started but not written anything yet."""

    def poll(self) -> None:
        return None


def test_outputs_of_an_earlier_run_are_ignored(tmp_path: Path) -> None:
    case = _case(tmp_path)
    out_file = tmp_path / "run.out"
    out_file.write_text(
        " Time Step:     10, Simulation Time:      1.00 s\n"
        "STOP: FDS stopped by user (CHID: run)\n",
        encoding="utf-8",
    )
    manager = _manager(tmp_path)
    manager.jobs[case] = Job(
        case=manager.load_case(case)[0],
        process=cast("subprocess.Popen[bytes]", _RunningProcess()),
        command=[],
        started=time.monotonic(),
        mpi_processes=1,
        openmp_threads=1,
        earlier_out=file_signature(out_file),
    )
    # FDS has just been started again on this file and has not written CHID.out
    # yet: the earlier run's final message must not end the new run.
    status = manager.status(case)[1]
    assert status.state == "running"
    assert status.out is None
    with out_file.open("a", encoding="utf-8") as out:
        out.write(
            "\n Fire Dynamics Simulator\n Time Step: 11, Simulation Time: 1.1 s\n"
        )
    assert manager.status(case)[1].out is not None


class _ClosingProcess:
    """A process that has written its final message and exits when waited for."""

    def __init__(self) -> None:
        self.waited = False

    def poll(self) -> int | None:
        return 0 if self.waited else None

    def wait(self, timeout: float | None = None) -> int:
        self.waited = True
        return 0


def _tracked(manager: JobManager, case: Path, process: object) -> None:
    manager.jobs[case] = Job(
        case=manager.load_case(case)[0],
        process=cast("subprocess.Popen[bytes]", process),
        command=[],
        started=time.monotonic(),
        mpi_processes=1,
        openmp_threads=1,
    )


def test_run_can_start_again_as_soon_as_the_last_one_reports_its_end(
    tmp_path: Path,
) -> None:
    case = _case(tmp_path)
    (tmp_path / "run.out").write_text(
        " Time Step:     10, Simulation Time:      1.00 s\n"
        "STOP: FDS completed successfully (CHID: run)\n",
        encoding="utf-8",
    )
    manager = _manager(tmp_path)
    closing = _ClosingProcess()
    _tracked(manager, case, closing)
    # fds_get_status already says "completed" while FDS closes its files: a new
    # launch waits for that exit instead of refusing the file as still running.
    assert manager.status(case)[1].state == "completed"
    job, _ = manager.start(case)
    assert isinstance(job, Job)
    assert closing.waited
    job.process.wait(timeout=WAIT_S)


def test_a_run_still_going_is_not_waited_for(tmp_path: Path) -> None:
    case = _case(tmp_path)
    manager = _manager(tmp_path)
    _tracked(manager, case, _RunningProcess())
    with pytest.raises(LaunchError, match="already running"):
        manager.start(case)


class _HangingProcess(_ClosingProcess):
    """A process that reported its end but never exits."""

    def wait(self, timeout: float | None = None) -> int:
        raise subprocess.TimeoutExpired("fds", timeout or 0)


def test_a_run_that_never_exits_is_still_refused(tmp_path: Path) -> None:
    case = _case(tmp_path)
    (tmp_path / "run.out").write_text(
        "STOP: FDS completed successfully (CHID: run)\n", encoding="utf-8"
    )
    manager = _manager(tmp_path)
    _tracked(manager, case, _HangingProcess())
    with pytest.raises(LaunchError, match="already running"):
        manager.start(case)
