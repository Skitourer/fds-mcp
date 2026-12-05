"""Simulation control tools: fds_run_simulation, fds_get_status, fds_stop_simulation.

The program that runs is fixed by the server settings (FDS_EXECUTABLE, FDS_MPIEXEC);
clients only choose a .fds file of the workspace and process counts.
"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path
from typing import Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from ..geometry import build_domain
from ..hrrcheck import check_case
from ..parser import FDSParseError
from ..remote import JOB_SCRIPT_SUFFIX, RemoteError, RemoteJob, RemoteState
from ..remoterunner import RemoteRunner
from ..runner import (
    LOG_SUFFIX,
    Case,
    JobManager,
    LaunchError,
    QueuedRun,
    RunStatus,
    check_file_references,
    check_processes,
    check_restart,
)
from ..validation import validate_file
from .common import tool
from .paths import PathPolicy

MAX_LISTED_ERRORS = 5
DEFAULT_WALL_TIME_MIN = 60
NO_REMOTE = (
    "no remote target is configured on this server: its administrator sets "
    "FDS_MCP_REMOTE_HOST and FDS_MCP_REMOTE_DIR; or use target 'local'."
)
NEXT_STEP = {
    "queued": "Waiting for a running simulation to end; call fds_get_status again "
    "later. fds_stop_simulation takes it out of the queue.",
    "running": "Call fds_get_status again later; fds_stop_simulation ends the run "
    "cleanly.",
    "completed": "Read the outputs with fds_read_results and fds_read_slice.",
    "stopped by user": "Outputs up to the stop time can be read with fds_read_results "
    "and fds_read_slice.",
    "failed": "Fix the errors (see `errors` and the log), check the file with "
    "fds_validate_input, then run it again.",
    "not started": "No run found for this file: start one with fds_run_simulation.",
}


def register_simulation_tools(
    mcp: MCPServer,
    paths: PathPolicy,
    manager: JobManager,
    remote: RemoteRunner | None = None,
) -> None:
    """Register fds_run_simulation, fds_get_status and fds_stop_simulation."""

    @tool(
        mcp,
        title="Run an FDS simulation",
        annotations=ToolAnnotations(
            read_only_hint=False, destructive_hint=False, open_world_hint=False
        ),
    )
    def fds_run_simulation(
        path: str,
        mpi_processes: int = 1,
        openmp_threads: int = 1,
        restart: bool | None = None,
        t_end: float | None = None,
        target: Literal["local", "remote"] = "local",
        wall_time_min: int = DEFAULT_WALL_TIME_MIN,
    ) -> dict[str, object]:
        """Start FDS on an input file in the background and return at once.

        The file is validated first and refused if it has errors. When the server
        already runs as many simulations as it allows, the run is queued (state
        "queued") and starts by itself when one ends, in submission order: submit
        a whole series (e.g. a mesh sensitivity study) at once. The queue is lost
        if the server stops. FDS runs in the file's folder (outputs are written there, overwriting those of an earlier
        run of the same CHID) with the FDS program configured on the server. The
        run goes on if the client disconnects.

        To resume a run stopped with fds_stop_simulation (or prolong a finished
        one that wrote restart files), pass `restart=true`, with a larger `t_end`
        if needed: FDS continues from CHID_n.restart and appends to the outputs.
        These two options edit the input file (`&MISC RESTART`, `&TIME T_END`);
        `notes` says what changed.

        With `target="remote"` the run goes to the compute server configured on
        this server (a cluster with Slurm, or a machine reached over SSH): the
        input file is uploaded, the job submitted, and fds_get_status copies the
        outputs back next to the input file, so every result tool works as for a
        local run. `wall_time_min` is the time limit asked of the scheduler.

        Args:
            path: .fds file, absolute or relative to the server workspace.
            mpi_processes: MPI processes (1 = no MPI); at most one per mesh, and
                MPI_PROCESS must be set on every MESH if there are more meshes.
            openmp_threads: OpenMP threads per MPI process.
            restart: true writes RESTART=.TRUE. in &MISC (continue from the
                restart files); false removes it (start again from 0); omit to
                run the file as written.
            t_end: new end time in s, written to &TIME T_END.
            target: "local" (this server) or "remote" (the configured compute
                server).
            wall_time_min: remote runs only, time limit of the job in minutes.

        Returns:
            `job_id` (the input path, to pass to fds_get_status and
            fds_stop_simulation), `chid`, `state` "started" (with `pid`, `log`
            for the FDS console output) or "queued" (with `queue_position`), and
            `notes`. Then call fds_get_status every few
            minutes until `state` is no longer "running".
        """
        source = paths.input_file(path)
        try:
            edits = manager.prepare(source, restart, t_end)
        except LaunchError as error:
            raise ToolError(str(error)) from error
        report = validate_file(source, "error")
        if not report["valid"]:
            raise ToolError(
                f"{report['summary']}\nFix these errors (fds_validate_input lists "
                "them), then call fds_run_simulation again."
            )
        if target == "remote":
            return _submit_remote(
                paths,
                manager,
                remote,
                source,
                edits,
                mpi_processes,
                openmp_threads,
                wall_time_min,
            )
        try:
            job, launch_notes = manager.start(source, mpi_processes, openmp_threads)
            notes = edits + launch_notes
        except LaunchError as error:
            raise ToolError(str(error)) from error
        except OSError as error:
            raise ToolError(
                f"FDS could not be started ({error.strerror or error}): check "
                "FDS_EXECUTABLE and FDS_MPIEXEC on the server."
            ) from error
        if isinstance(job, QueuedRun):
            return {
                "job_id": paths.display(source),
                "chid": job.case.chid,
                "state": "queued",
                # None if a slot freed up meanwhile and the run has started.
                "queue_position": manager.status(source)[1].queue_position,
                "notes": notes,
                "message": NEXT_STEP["queued"],
            }
        return {
            "job_id": paths.display(source),
            "chid": job.case.chid,
            "state": "started",
            "pid": job.process.pid,
            "command": [Path(part).name for part in job.command],
            "mpi_processes": job.mpi_processes,
            "openmp_threads": job.openmp_threads,
            "directory": paths.display(job.case.directory),
            "log": paths.display(job.case.output(LOG_SUFFIX)),
            "notes": notes,
            "message": "Started. Call fds_get_status with this job_id to follow it.",
        }

    @tool(
        mcp,
        title="Status of an FDS simulation",
        annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
    )
    def fds_get_status(job_id: str) -> dict[str, object]:
        """Report the progress of a simulation.

        Works for runs started by fds_run_simulation and for runs started outside
        the server (read from CHID.out only).

        Args:
            job_id: value returned by fds_run_simulation, i.e. the path of the
                .fds file.

        Returns:
            `state` ("queued", "running", "completed", "stopped by user",
            "failed" or "not started"), `queue_position` while queued, simulated time and T_END in s, `progress` (0 to 1), time
            step, step size, maximum CFL, `remaining_wall_s` (estimated wall-clock
            seconds left at the recent speed, from CHID_steps.csv; null when not
            running or unknown), `errors` and `warnings` from CHID.out and the FDS
            console log, and `message` with the next step. A completed or
            stopped run also gets `hrr_check`: the HRR obtained compared with the
            prescribed one, as in fds_read_results.
        """
        source = paths.input_file(job_id)
        found = _remote_job(manager, remote, source)
        if found is None:
            case, status = _status(manager, source)
            return _status_report(paths, source, case, status)
        runner, case, job = found
        try:
            remote_state = runner.refresh(case, job)
        except RemoteError as error:
            raise ToolError(str(error)) from error
        case, status = _status(manager, source)
        report = _status_report(
            paths, source, case, _remote_status(status, remote_state, case)
        )
        report["remote"] = _remote_info(job, remote_state)
        if remote_state == "pending":
            report["message"] = (
                "Waiting in the remote scheduler's queue; call fds_get_status again "
                "later. fds_stop_simulation cancels it."
            )
        return report

    @tool(
        mcp,
        title="Stop an FDS simulation",
        annotations=ToolAnnotations(
            read_only_hint=False, destructive_hint=True, open_world_hint=False
        ),
    )
    def fds_stop_simulation(job_id: str) -> dict[str, object]:
        """Stop a running simulation cleanly by creating CHID.stop.

        FDS checks for this file at each time step, writes its outputs and a
        restart file, then ends; this can take a few time steps. A queued run is
        taken out of the queue and never starts.

        Args:
            job_id: value returned by fds_run_simulation, i.e. the path of the
                .fds file.

        Returns:
            `stop_requested` (false when the run was neither running nor
            queued), `state` found
            and `message`; then call fds_get_status to see "stopped by user".
        """
        source = paths.input_file(job_id)
        found = _remote_job(manager, remote, source)
        if found is not None:
            return _stop_remote(paths, source, *found)
        try:
            case, state = manager.request_stop(source)
        except (FDSParseError, LaunchError) as error:
            raise ToolError(str(error)) from error
        messages = {
            "running": f"Created {case.chid}.stop; call fds_get_status in a moment.",
            "queued": "Taken out of the queue: it will not start.",
        }
        return {
            "job_id": paths.display(source),
            "chid": case.chid,
            "stop_requested": state in messages,
            "state": state,
            "message": messages.get(state, f"Nothing to stop: the run is {state}."),
        }


def _status(manager: JobManager, source: Path) -> tuple[Case, RunStatus]:
    try:
        return manager.status(source)
    except (FDSParseError, LaunchError) as error:
        raise ToolError(str(error)) from error


def _status_report(
    paths: PathPolicy, source: Path, case: Case, status: RunStatus
) -> dict[str, object]:
    out = status.out
    errors = (out.errors if out else []) + status.errors
    report: dict[str, object] = {
        "job_id": paths.display(source),
        "chid": case.chid,
        "state": status.state,
        "queue_position": status.queue_position,
        "tracked": status.tracked,
        "exit_code": status.exit_code,
        "elapsed_s": round(status.elapsed_s, 1)
        if status.elapsed_s is not None
        else None,
        "simulated_time_s": out.simulated_time_s if out else None,
        "end_time_s": out.end_time_s if out else None,
        "progress": out.progress if out else None,
        "time_step": out.time_step if out else None,
        "step_size_s": out.step_size_s if out else None,
        "max_cfl": out.max_cfl if out else None,
        "wall_clock_s": out.wall_clock_s if out else None,
        "remaining_wall_s": round(status.remaining_wall_s)
        if status.remaining_wall_s is not None
        else None,
        "errors": list(dict.fromkeys(errors))[:MAX_LISTED_ERRORS],
        "warnings": (out.warnings if out else [])[:MAX_LISTED_ERRORS],
        "message": NEXT_STEP[status.state],
    }
    hrr_file = case.output("_hrr.csv")
    if status.state in ("completed", "stopped by user") and hrr_file.is_file():
        report["hrr_check"] = check_case(source, hrr_file)
    log_file = case.output(LOG_SUFFIX)
    if log_file.is_file():
        report["log"] = paths.display(log_file)
    if not status.tracked and status.state == "running":
        report["note"] = (
            "This run was not started by this server (or the server restarted): "
            "the state comes from CHID.out, which a crashed run leaves unfinished."
        )
    return report


def _submit_remote(
    paths: PathPolicy,
    manager: JobManager,
    remote: RemoteRunner | None,
    source: Path,
    edits: list[str],
    mpi_processes: int,
    openmp_threads: int,
    wall_time_min: int,
) -> dict[str, object]:
    if remote is None:
        raise ToolError(NO_REMOTE)
    if manager.is_busy(source):
        raise ToolError(
            "this input file is running or queued on this server: stop it first."
        )
    try:
        case, records = manager.load_case(source)
        domain = build_domain(records)
        # The CPU count of this server does not limit a remote run: the scheduler
        # refuses a job larger than the cluster.
        check_processes(domain, mpi_processes, openmp_threads, sys.maxsize)
        check_file_references(records, case.directory, None)
        notes = edits + check_restart(records, case, len(domain.meshes))
        job = remote.submit(case, records, mpi_processes, openmp_threads, wall_time_min)
    except (LaunchError, RemoteError, FDSParseError) as error:
        raise ToolError(str(error)) from error
    return {
        "job_id": paths.display(source),
        "chid": case.chid,
        "state": "submitted",
        "target": "remote",
        "remote": _remote_info(job, None),
        "mpi_processes": mpi_processes,
        "openmp_threads": openmp_threads,
        "wall_time_min": wall_time_min,
        "script": paths.display(case.output(JOB_SCRIPT_SUFFIX)),
        "notes": notes,
        "message": f"Submitted to {job.host}. Call fds_get_status with this job_id "
        "to follow it; outputs are copied back next to the input file.",
    }


def _remote_job(
    manager: JobManager, remote: RemoteRunner | None, source: Path
) -> tuple[RemoteRunner, Case, RemoteJob] | None:
    """The remote job of an input file, unless it runs here or nothing is remote."""
    if remote is None or manager.is_busy(source):
        return None
    try:
        case, _ = manager.load_case(source)
        job = remote.job(case)
    except (FDSParseError, LaunchError, RemoteError) as error:
        raise ToolError(str(error)) from error
    return None if job is None else (remote, case, job)


def _remote_status(status: RunStatus, state: RemoteState, case: Case) -> RunStatus:
    """Combine the scheduler's view with what the copied outputs say."""
    if state == "pending":
        return RunStatus("queued", tracked=True)
    if state == "running":
        running = "running" if status.state == "not started" else status.state
        return replace(status, state=running, tracked=True)
    if status.state in ("running", "not started"):
        # The job is gone but FDS never wrote its final message.
        return replace(
            status,
            state="failed",
            tracked=True,
            errors=[
                *status.errors,
                "the remote job ended without FDS's final message (time limit "
                f"reached, node failure or job killed?): read {case.chid}.log.",
            ],
        )
    return replace(status, tracked=True)


def _remote_info(job: RemoteJob, state: RemoteState | None) -> dict[str, object]:
    info: dict[str, object] = {
        "host": job.host,
        "scheduler": job.scheduler,
        "job_id": job.job_id,
        "remote_dir": job.remote_dir,
        "submitted": job.submitted,
    }
    if state is not None:
        info["state"] = state
        info["outputs_copied"] = job.collected
    return info


def _stop_remote(
    paths: PathPolicy, source: Path, runner: RemoteRunner, case: Case, job: RemoteJob
) -> dict[str, object]:
    try:
        state = runner.stop(case, job)
    except RemoteError as error:
        raise ToolError(str(error)) from error
    messages = {
        "pending": "Cancelled in the remote scheduler's queue: it will not start.",
        "running": f"Created {case.chid}.stop on {job.host}; FDS ends at its next "
        "time step. Call fds_get_status in a moment to copy the outputs back.",
    }
    return {
        "job_id": paths.display(source),
        "chid": case.chid,
        "stop_requested": state in messages,
        "state": {"pending": "queued"}.get(state, state),
        "remote": _remote_info(job, state),
        "message": messages.get(state, "Nothing to stop: the remote job has ended."),
    }
