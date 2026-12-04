"""Start, follow and stop FDS runs (fds_run_simulation, fds_get_status, fds_stop_simulation).

The checks before a launch are pure functions; :class:`JobManager` owns the processes.
A job is identified by its input file, so the state of a run can be rebuilt from the
files FDS writes (``CHID.out``, the run log) after a server restart, and runs started
outside the server can be followed too.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO

from .geometry import Domain, build_domain
from .outfile import MAX_MESSAGES, OutStatus, parse_out_file
from .parser import NamelistRecord, parse_file
from .summary import DEFAULT_T_END

LOG_SUFFIX = ".log"
FINAL_STATES = ("completed", "stopped by user", "failed")
# Relative folder made of plain names: FDS passes RESULTS_DIR to a shell `mkdir -p`
# without quoting (Source/read.f90, READ_DUMP), so anything else could run commands.
SAFE_RESULTS_DIR = re.compile(r"[A-Za-z0-9_\-]+(?:/[A-Za-z0-9_\-]+)*/?")
CHID_PATTERN = re.compile(r"[A-Za-z0-9_\-]+")
# On Windows a .bat or .cmd FDS_EXECUTABLE (e.g. fds_local) runs through cmd.exe,
# which interprets &, |, % and quotes even in an argument list: keep names plain.
SAFE_INPUT_NAME = re.compile(r"[A-Za-z0-9_\-. ()]+\.fds", re.IGNORECASE)
# Never hand the HTTP bearer token to the simulation.
HIDDEN_VARIABLES = ("FDS_MCP_TOKEN",)
# FDS prints input and set-up errors only on standard error, e.g.
# "ERROR(812): VENT 1 SURF_ID NOPE not found." (checked with FDS 6.11.2).
LOG_ERROR = re.compile(r"^\s*(ERROR\b.*)$")
# Windows NTSTATUS STATUS_DLL_NOT_FOUND: fds.exe started outside the FDS command prompt
# does not find Intel MPI's impi.dll and exits at once, with an empty log (FDS 6.11.2).
DLL_NOT_FOUND = 0xC0000135
# glibc loader message when FDS cannot load a shared library (e.g. the MPI library).
MISSING_LIBRARY = re.compile(r"error while loading shared libraries: ([^:\s]+)")


class LaunchError(ValueError):
    """The run cannot be started; the message says what to change."""


@dataclass(frozen=True)
class Case:
    """An input file about to be run, or whose run is followed."""

    input_file: Path
    chid: str

    @property
    def directory(self) -> Path:
        """FDS runs in the folder of its input file and writes its outputs there."""
        return self.input_file.parent

    def output(self, suffix: str) -> Path:
        """Path of an output file ``CHID<suffix>``."""
        return self.directory / f"{self.chid}{suffix}"


@dataclass
class Job:
    """A process started by this server."""

    case: Case
    process: subprocess.Popen[bytes]
    command: list[str]
    started: float
    mpi_processes: int
    openmp_threads: int


@dataclass
class RunStatus:
    """What fds_get_status reports."""

    state: str
    tracked: bool
    exit_code: int | None = None
    elapsed_s: float | None = None
    out: OutStatus | None = None
    errors: list[str] = field(default_factory=lambda: [])


def case_chid(records: list[NamelistRecord], input_file: Path) -> str:
    """CHID of &HEAD, else the input file name, as FDS does (Source/read.f90)."""
    for record in records:
        if record.group == "HEAD":
            chid = record.text("CHID")
            if chid:
                return _checked_chid(chid.strip())
    return _checked_chid(input_file.stem)


def _checked_chid(chid: str) -> str:
    if not CHID_PATTERN.fullmatch(chid):
        raise LaunchError(
            f"CHID '{chid}' contains characters other than letters, digits, '_' and "
            "'-': set a simple CHID in &HEAD (FDS forbids spaces and periods)."
        )
    return chid


def check_processes(
    domain: Domain, mpi_processes: int, openmp_threads: int, cpu_count: int
) -> None:
    """Refuse process counts that FDS rejects at start-up or that overload the machine.

    Mesh rules from Source/read.f90 (READ_MESH, FDS 6.11): ERROR(112) more processes
    than meshes, ERROR(114) MPI_PROCESS beyond the last process, ERROR(115) more
    meshes than processes without MPI_PROCESS on every mesh.
    """
    if mpi_processes < 1 or openmp_threads < 1:
        raise LaunchError("mpi_processes and openmp_threads must be at least 1.")
    if mpi_processes * openmp_threads > cpu_count:
        raise LaunchError(
            f"{mpi_processes} MPI process(es) x {openmp_threads} thread(s) exceed the "
            f"{cpu_count} CPU(s) of the server: lower mpi_processes or openmp_threads."
        )
    meshes = len(domain.meshes)
    if mpi_processes == 1:
        return
    if mpi_processes > meshes:
        raise LaunchError(
            f"{mpi_processes} MPI processes for {meshes} mesh(es): FDS needs at least "
            "one mesh per process. Lower mpi_processes or split the domain."
        )
    assigned = [mesh.mpi_process for mesh in domain.meshes]
    if any(process is not None and process >= mpi_processes for process in assigned):
        raise LaunchError(
            f"a MESH has MPI_PROCESS >= {mpi_processes}: MPI_PROCESS counts from 0, "
            "so use as many processes as the largest MPI_PROCESS + 1."
        )
    if meshes > mpi_processes and None in assigned:
        raise LaunchError(
            f"{meshes} meshes for {mpi_processes} MPI processes: set MPI_PROCESS on "
            "every MESH, or use one process per mesh."
        )


def check_file_references(
    records: list[NamelistRecord], directory: Path, workspace: Path | None
) -> None:
    """Refuse inputs that make FDS run shell text or read files outside the workspace."""
    for record in records:
        if record.group == "DUMP":
            results_dir = record.text("RESULTS_DIR")
            if results_dir and not SAFE_RESULTS_DIR.fullmatch(results_dir.strip()):
                raise LaunchError(
                    f"line {record.line}: RESULTS_DIR '{results_dir}' must be a "
                    "relative folder made of letters, digits, '_', '-' and '/'."
                )
        if record.group == "CATF" and workspace is not None:
            for name in record.strings("OTHER_FILES"):
                _check_inside(name, directory, workspace, record.line)


def _check_inside(name: str, directory: Path, workspace: Path, line: int) -> None:
    if not (directory / name).resolve().is_relative_to(workspace):
        raise LaunchError(
            f"line {line}: &CATF file '{name}' is outside the workspace: move it "
            "next to the input file."
        )


def build_command(
    fds_command: Sequence[str],
    mpiexec_command: Sequence[str],
    mpi_processes: int,
    input_name: str,
) -> list[str]:
    """Argument list (never a shell string): FDS alone, or behind ``mpiexec -n N``."""
    command = [*fds_command, input_name]
    if mpi_processes > 1:
        return [*mpiexec_command, "-n", str(mpi_processes), *command]
    return command


def input_end_time(records: list[NamelistRecord]) -> float:
    """T_END of &TIME, or the FDS default."""
    for record in records:
        if record.group == "TIME":
            value = record.number("T_END")
            if value is not None:
                return value
    return DEFAULT_T_END


def log_errors(text: str) -> list[str]:
    """ERROR lines of the run log (FDS writes set-up errors only there)."""
    errors = [
        match.group(1).strip()
        for match in map(LOG_ERROR.match, text.splitlines())
        if match
    ]
    return errors[:MAX_MESSAGES]


def start_failure(exit_code: int | None, log_text: str) -> str | None:
    """Explain a run that ended before FDS started because a library is missing."""
    match = MISSING_LIBRARY.search(log_text)
    if match:
        library = match.group(1)
    elif exit_code is not None and exit_code & 0xFFFFFFFF == DLL_NOT_FOUND:
        library = "a DLL (Windows status 0xC0000135)"
    else:
        return None
    return (
        f"FDS could not start: {library} is missing. Start the server from a shell "
        "where `fds` runs (on Windows, the FDS command prompt or after fdsinit, which "
        "puts Intel MPI on the PATH), then run the file again."
    )


def combine_state(
    out: OutStatus | None,
    errors: list[str],
    running: bool | None,
) -> str:
    """One state from the process (``running`` is None when untracked), CHID.out and log.

    FDS 6.11.2 exits with code 0 after an input error and writes no CHID.out, so the
    log errors decide when CHID.out says nothing.
    """
    out_state = out.state if out is not None else "not started"
    if out_state in FINAL_STATES:
        return out_state
    if running:
        return "running"
    if errors or running is False:
        # A tracked process that ended without a final CHID.out message crashed or
        # never started; exit_code tells which in the report.
        return "failed"
    return out_state


class JobManager:
    """Processes started by this server, keyed by absolute input file path."""

    def __init__(
        self,
        fds_command: Sequence[str] = (),
        mpiexec_command: Sequence[str] = (),
        max_jobs: int = 1,
        workspace: Path | None = None,
        cpu_count: int | None = None,
    ) -> None:
        """Store the configuration; executables are looked up at launch time."""
        self.fds_command = tuple(fds_command)
        self.mpiexec_command = tuple(mpiexec_command)
        self.max_jobs = max_jobs
        self.workspace = workspace
        self.cpu_count = cpu_count or os.cpu_count() or 1
        self.jobs: dict[Path, Job] = {}
        self._lock = threading.Lock()

    def load_case(self, input_file: Path) -> tuple[Case, list[NamelistRecord]]:
        """Parse the input file and find its CHID."""
        records = parse_file(input_file)
        return Case(input_file, case_chid(records, input_file)), records

    def start(
        self, input_file: Path, mpi_processes: int = 1, openmp_threads: int = 1
    ) -> tuple[Job, list[str]]:
        """Check and launch a run; return the job and notes about what was done."""
        if not SAFE_INPUT_NAME.fullmatch(input_file.name):
            raise LaunchError(
                f"file name '{input_file.name}' may only contain letters, digits, "
                "spaces, '_', '-', '.' and parentheses: rename the file."
            )
        case, records = self.load_case(input_file)
        check_processes(
            build_domain(records), mpi_processes, openmp_threads, self.cpu_count
        )
        check_file_references(records, case.directory, self.workspace)
        command = build_command(
            self._fds(), self._mpiexec(mpi_processes), mpi_processes, input_file.name
        )
        with self._lock:
            self._check_capacity(input_file)
            notes = _remove_stale_stop_file(case)
            job = Job(
                case=case,
                process=_spawn(command, case, openmp_threads),
                command=command,
                started=time.monotonic(),
                mpi_processes=mpi_processes,
                openmp_threads=openmp_threads,
            )
            self.jobs[input_file] = job
        return job, notes

    def status(self, input_file: Path) -> tuple[Case, RunStatus]:
        """State of the run of this input file, tracked or not."""
        case, records = self.load_case(input_file)
        job = self.jobs.get(input_file)
        # Poll before reading the files: FDS writes its final CHID.out message just
        # before it exits, so an ended process always comes with its final files.
        exit_code = job.process.poll() if job is not None else None
        out_file = case.output(".out")
        out = parse_out_file(out_file) if out_file.is_file() else None
        if out is not None and out.end_time_s is None:
            # A restart does not print the end time in CHID.out.
            out.end_time_s = input_end_time(records)
        log_file = case.output(LOG_SUFFIX)
        log_text = (
            log_file.read_text(encoding="utf-8", errors="replace")
            if log_file.is_file()
            else ""
        )
        failure = start_failure(exit_code, log_text)
        errors = [failure] if failure else []
        errors += log_errors(log_text)
        if job is None:
            state = combine_state(out, errors, None)
            return case, RunStatus(state, tracked=False, out=out, errors=errors)
        state = combine_state(out, errors, exit_code is None)
        elapsed = time.monotonic() - job.started
        return case, RunStatus(state, True, exit_code, elapsed, out, errors)

    def request_stop(self, input_file: Path) -> tuple[Case, str]:
        """Create CHID.stop when the run is going; return the state found."""
        case, status = self.status(input_file)
        if status.state == "running":
            # FDS checks for CHID.stop at each time step and ends cleanly with a
            # restart file (FDS User Guide, "Stopping and Restarting Calculations").
            case.output(".stop").touch()
        return case, status.state

    def _check_capacity(self, input_file: Path) -> None:
        running = [
            path for path, job in self.jobs.items() if job.process.poll() is None
        ]
        if input_file in running:
            raise LaunchError(
                "this input file is already running: follow it with fds_get_status "
                "or stop it with fds_stop_simulation."
            )
        if len(running) >= self.max_jobs:
            raise LaunchError(
                f"{len(running)} run(s) already going, the server allows "
                f"{self.max_jobs} (FDS_MCP_MAX_JOBS): wait or stop one."
            )

    def _fds(self) -> tuple[str, ...]:
        if self.fds_command:
            return self.fds_command
        found = shutil.which("fds")
        if found is None:
            raise LaunchError(
                "FDS executable not found on the server: install FDS, or set "
                "FDS_EXECUTABLE before starting the server."
            )
        return (found,)

    def _mpiexec(self, mpi_processes: int) -> tuple[str, ...]:
        if mpi_processes == 1:
            return ()
        if self.mpiexec_command:
            return self.mpiexec_command
        found = shutil.which("mpiexec")
        if found is None:
            raise LaunchError(
                "mpiexec not found on the server: use mpi_processes=1, or set "
                "FDS_MPIEXEC before starting the server."
            )
        return (found,)


def _remove_stale_stop_file(case: Case) -> list[str]:
    """A CHID.stop left by an earlier stop makes FDS refuse to start (ERROR(109))."""
    stop_file = case.output(".stop")
    if not stop_file.exists():
        return []
    stop_file.unlink()
    return [f"removed {stop_file.name} left by an earlier stop"]


def _spawn(
    command: list[str], case: Case, openmp_threads: int
) -> subprocess.Popen[bytes]:
    """Start FDS detached from the server, output to the run log."""
    environment = {
        name: value
        for name, value in os.environ.items()
        if name not in HIDDEN_VARIABLES
    }
    environment["OMP_NUM_THREADS"] = str(openmp_threads)
    log_file = case.output(LOG_SUFFIX)
    # Unlinking first means a symbolic link planted as CHID.log is replaced, not
    # followed to overwrite a file outside the case folder.
    log_file.unlink(missing_ok=True)
    with log_file.open("xb") as log:
        return _popen(command, case.directory, environment, log)


def _popen(
    command: list[str], directory: Path, environment: dict[str, str], log: IO[bytes]
) -> subprocess.Popen[bytes]:
    # A new session / process group keeps the run alive when the client closes the
    # server (stdio) and keeps the client's Ctrl+C away from FDS.
    if sys.platform == "win32":
        return subprocess.Popen(  # noqa: S603 - argument list from server settings
            command,
            cwd=directory,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
        )
    return subprocess.Popen(  # noqa: S603 - argument list from server settings
        command,
        cwd=directory,
        env=environment,
        stdin=subprocess.DEVNULL,
        stdout=log,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
