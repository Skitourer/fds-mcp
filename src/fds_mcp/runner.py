"""Start, follow and stop FDS runs (fds_run_simulation, fds_get_status, fds_stop_simulation).

The checks before a launch are pure functions; :class:`JobManager` owns the processes.
A job is identified by its input file, so the state of a run can be rebuilt from the
files FDS writes (``CHID.out``, the run log) after a server restart, and runs started
outside the server can be followed too.
"""

from __future__ import annotations

import math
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
from .inputedit import InputEditError, remove_parameter, set_parameter
from .outfile import MAX_MESSAGES, OutStatus, parse_out_file
from .parser import NamelistRecord, parse_file
from .steps import read_recent_steps, remaining_wall_time
from .summary import DEFAULT_T_END

LOG_SUFFIX = ".log"
FINAL_STATES = ("completed", "stopped by user", "failed")
FINAL_EXIT_WAIT_S = 30
# Runs waiting for a free slot; bounded so a client loop cannot grow it without end.
MAX_QUEUED = 20
DISPATCH_INTERVAL_S = 1.0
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
    # CHID.out as it was before the launch (modification time in ns, size), if any.
    earlier_out: tuple[int, int] | None = None


@dataclass
class QueuedRun:
    """A checked run waiting for a free slot (FDS_MCP_MAX_JOBS)."""

    case: Case
    command: list[str]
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
    remaining_wall_s: float | None = None
    queue_position: int | None = None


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


def edit_for_run(
    text: str, restart: bool | None, t_end: float | None
) -> tuple[str, list[str]]:
    """Input text with RESTART and T_END as asked, and notes on what changed."""
    notes: list[str] = []
    try:
        if restart is True:
            edited = set_parameter(text, "MISC", "RESTART", ".TRUE.")
            if edited != text:
                notes.append("set RESTART=.TRUE. in &MISC")
            text = edited
        elif restart is False:
            edited = remove_parameter(text, "MISC", "RESTART")
            if edited != text:
                notes.append(
                    "removed RESTART from &MISC (the run starts from the beginning)"
                )
            text = edited
        if t_end is not None:
            text = set_parameter(text, "TIME", "T_END", fortran_real(t_end))
            notes.append(f"set T_END={t_end:g} in &TIME")
    except InputEditError as error:
        raise LaunchError(str(error)) from error
    return text, notes


def fortran_real(value: float) -> str:
    """A real literal as FDS inputs write it: ``130.``, ``1.5``, ``2.5e-05``."""
    return f"{int(value)}." if value == int(value) else repr(value)


def check_restart(
    records: list[NamelistRecord], case: Case, mesh_count: int
) -> list[str]:
    """Refuse a restart FDS would reject: missing CHID_n.restart, or nothing left to run.

    FDS writes one ``CHID_n.restart`` per mesh when stopped by ``CHID.stop`` or every
    ``DT_RESTART`` s, and reads those of ``RESTART_CHID`` if set (checked with FDS 6.11.2).
    """
    misc = next((record for record in records if record.group == "MISC"), None)
    if misc is None or misc.params.get("RESTART") is not True:
        return []
    restart_chid = _checked_chid((misc.text("RESTART_CHID") or case.chid).strip())
    names = [
        f"{restart_chid}_{mesh}.restart" for mesh in range(1, max(1, mesh_count) + 1)
    ]
    missing = [name for name in names if not (case.directory / name).is_file()]
    if missing:
        raise LaunchError(
            f"&MISC RESTART=.TRUE. but {' and '.join(missing[:3])}"
            + (f" (and {len(missing) - 3} more)" if len(missing) > 3 else "")
            + " missing: FDS writes restart files when a run is stopped "
            "(fds_stop_simulation) or every DT_RESTART s. Use restart=false to start "
            "from the beginning."
        )
    out_file = case.output(".out")
    if restart_chid == case.chid and out_file.is_file():
        simulated = parse_out_file(out_file).simulated_time_s
        end = input_end_time(records)
        if simulated is not None and end <= simulated:
            raise LaunchError(
                f"T_END = {end:g} s is not beyond the {simulated:g} s already "
                "simulated: give a larger t_end."
            )
    return [
        f"restarts from {names[0]}"
        + (" and the other meshes" if len(names) > 1 else "")
    ]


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
        self.queue: list[QueuedRun] = []
        # Why a queued run could not be started, until the file is submitted again.
        self.launch_errors: dict[Path, str] = {}
        self._dispatcher: threading.Thread | None = None
        # Reentrant: the dispatcher holds it while it checks the runs' status.
        self._lock = threading.RLock()

    def load_case(self, input_file: Path) -> tuple[Case, list[NamelistRecord]]:
        """Parse the input file and find its CHID."""
        records = parse_file(input_file)
        return Case(input_file, case_chid(records, input_file)), records

    def start(
        self, input_file: Path, mpi_processes: int = 1, openmp_threads: int = 1
    ) -> tuple[Job | QueuedRun, list[str]]:
        """Check a run and launch it, or queue it when every slot is taken.

        Returns the job (or the queued run) and notes about what was done. Queued
        runs start in submission order as runs end; the queue lives in memory and
        is lost if the server stops.
        """
        if not SAFE_INPUT_NAME.fullmatch(input_file.name):
            raise LaunchError(
                f"file name '{input_file.name}' may only contain letters, digits, "
                "spaces, '_', '-', '.' and parentheses: rename the file."
            )
        case, records = self.load_case(input_file)
        domain = build_domain(records)
        check_processes(domain, mpi_processes, openmp_threads, self.cpu_count)
        check_file_references(records, case.directory, self.workspace)
        restart_notes = check_restart(records, case, len(domain.meshes))
        command = build_command(
            self._fds(), self._mpiexec(mpi_processes), mpi_processes, input_file.name
        )
        run = QueuedRun(case, command, mpi_processes, openmp_threads)
        with self._lock:
            running = self._check_capacity(input_file)
            self.launch_errors.pop(input_file, None)
            if self.queue or len(running) >= self.max_jobs:
                self.queue.append(run)
                self._start_dispatcher()
                return run, [
                    *restart_notes,
                    f"queued at position {len(self.queue)}: {len(running)} run(s) "
                    f"going, the server allows {self.max_jobs} (FDS_MCP_MAX_JOBS); "
                    "it starts when a slot is free",
                ]
            job, launch_notes = self._launch(run)
        return job, restart_notes + launch_notes

    def _launch(self, run: QueuedRun) -> tuple[Job, list[str]]:
        """Spawn FDS for a checked run (the lock is held)."""
        notes = _remove_stale_stop_file(run.case)
        earlier_out = file_signature(run.case.output(".out"))
        job = Job(
            case=run.case,
            process=_spawn(run.command, run.case, run.openmp_threads),
            command=run.command,
            started=time.monotonic(),
            mpi_processes=run.mpi_processes,
            openmp_threads=run.openmp_threads,
            earlier_out=earlier_out,
        )
        self.jobs[run.case.input_file] = job
        return job, notes

    def _start_dispatcher(self) -> None:
        if self._dispatcher is None or not self._dispatcher.is_alive():
            self._dispatcher = threading.Thread(
                target=self._dispatch, name="fds-queue", daemon=True
            )
            self._dispatcher.start()

    def _dispatch(self) -> None:
        """Start queued runs as slots free up; end when the queue is empty."""
        while True:
            time.sleep(DISPATCH_INTERVAL_S)
            with self._lock:
                if not self.queue:
                    return
                self._start_queued()

    def _start_queued(self) -> None:
        going = len([job for job in self.jobs.values() if self._is_going(job)])
        while self.queue and going < self.max_jobs:
            run = self.queue.pop(0)
            try:
                self._launch(run)
            except OSError as error:
                self.launch_errors[run.case.input_file] = (
                    f"FDS could not be started ({error.strerror or error}): check "
                    "FDS_EXECUTABLE and FDS_MPIEXEC on the server."
                )
                continue
            going += 1

    def prepare(
        self, input_file: Path, restart: bool | None, t_end: float | None
    ) -> list[str]:
        """Write RESTART and T_END into the input file; return what was changed.

        ``restart``: True sets ``&MISC RESTART=.TRUE.``, False removes it, None keeps
        the file as is.
        """
        if t_end is not None and not (math.isfinite(t_end) and t_end > 0):
            raise LaunchError("t_end must be a positive number of seconds.")
        original = input_file.read_text(encoding="utf-8")
        text, notes = edit_for_run(original, restart, t_end)
        if text != original:
            input_file.write_text(text, encoding="utf-8")
        return notes

    def status(self, input_file: Path) -> tuple[Case, RunStatus]:
        """State of the run of this input file, tracked or not."""
        case, records = self.load_case(input_file)
        with self._lock:
            position = self._queue_position(input_file)
            launch_error = self.launch_errors.get(input_file)
        if position is not None:
            return case, RunStatus("queued", tracked=True, queue_position=position)
        if launch_error is not None:
            return case, RunStatus("failed", tracked=True, errors=[launch_error])
        job = self.jobs.get(input_file)
        # Poll before reading the files: FDS writes its final CHID.out message just
        # before it exits, so an ended process always comes with its final files.
        exit_code = job.process.poll() if job is not None else None
        out_file = case.output(".out")
        # A CHID.out unchanged since the launch belongs to an earlier run: FDS has not
        # written yet, and that run's final message must not end this one. Size and
        # time together: some file systems stamp times with a coarse clock.
        signature = file_signature(out_file)
        stale = job is not None and signature == job.earlier_out
        out = parse_out_file(out_file) if signature and not stale else None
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
            return case, RunStatus(
                state,
                tracked=False,
                out=out,
                errors=errors,
                remaining_wall_s=_remaining(case, out, state),
            )
        state = combine_state(out, errors, exit_code is None)
        elapsed = time.monotonic() - job.started
        return case, RunStatus(
            state,
            True,
            exit_code,
            elapsed,
            out,
            errors,
            remaining_wall_s=_remaining(case, out, state),
        )

    def is_busy(self, input_file: Path) -> bool:
        """Queued, or started by this server and still running."""
        with self._lock:
            if self._queue_position(input_file) is not None:
                return True
            job = self.jobs.get(input_file)
        return job is not None and job.process.poll() is None

    def request_stop(self, input_file: Path) -> tuple[Case, str]:
        """Create CHID.stop when the run is going, or take it out of the queue.

        Returns the state found.
        """
        with self._lock:
            position = self._queue_position(input_file)
            if position is not None:
                run = self.queue.pop(position - 1)
                return run.case, "queued"
        case, status = self.status(input_file)
        if status.state == "running":
            # FDS checks for CHID.stop at each time step and ends cleanly with a
            # restart file (FDS User Guide, "Stopping and Restarting Calculations").
            case.output(".stop").touch()
        return case, status.state

    def _queue_position(self, input_file: Path) -> int | None:
        for position, run in enumerate(self.queue, start=1):
            if run.case.input_file == input_file:
                return position
        return None

    def _check_capacity(self, input_file: Path) -> list[Path]:
        """Input files of the runs going; refuse a file already running or queued."""
        running = [path for path, job in self.jobs.items() if self._is_going(job)]
        if input_file in running:
            raise LaunchError(
                "this input file is already running: follow it with fds_get_status "
                "or stop it with fds_stop_simulation."
            )
        if self._queue_position(input_file) is not None:
            raise LaunchError(
                "this input file is already queued: follow it with fds_get_status, "
                "or take it out of the queue with fds_stop_simulation."
            )
        if len(self.queue) >= MAX_QUEUED:
            raise LaunchError(
                f"the queue is full ({MAX_QUEUED} runs): wait for runs to end or "
                "take some out with fds_stop_simulation."
            )
        return running

    def _is_going(self, job: Job) -> bool:
        """Process alive and not just closing after its final CHID.out message."""
        if job.process.poll() is not None:
            return False
        if self.status(job.case.input_file)[1].state not in FINAL_STATES:
            return True
        # FDS writes its final message, then closes its files and exits: a client
        # that sees "completed" and launches again must not be refused.
        try:
            job.process.wait(timeout=FINAL_EXIT_WAIT_S)
        except subprocess.TimeoutExpired:
            return True
        return False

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


def _remaining(case: Case, out: OutStatus | None, state: str) -> float | None:
    """Wall-clock seconds left at the recent speed (CHID_steps.csv), while running."""
    if state != "running" or out is None:
        return None
    rows = read_recent_steps(case.output("_steps.csv"))
    return remaining_wall_time(rows, out.simulated_time_s, out.end_time_s)


def file_signature(path: Path) -> tuple[int, int] | None:
    """Modification time (ns) and size of a file, or None when it does not exist."""
    try:
        stat = path.stat()
    except FileNotFoundError:
        return None
    return stat.st_mtime_ns, stat.st_size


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
