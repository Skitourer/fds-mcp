"""Simulation control tools: fds_run_simulation, fds_get_status, fds_stop_simulation.

The program that runs is fixed by the server settings (FDS_EXECUTABLE, FDS_MPIEXEC);
clients only choose a .fds file of the workspace and process counts.
"""

from __future__ import annotations

from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from ..hrrcheck import check_case
from ..parser import FDSParseError
from ..runner import LOG_SUFFIX, Case, JobManager, LaunchError, QueuedRun, RunStatus
from ..validation import validate_file
from .common import tool
from .paths import PathPolicy

MAX_LISTED_ERRORS = 5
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


def register_simulation_tools(mcp: MCPServer, paths: PathPolicy) -> None:
    """Register fds_run_simulation, fds_get_status and fds_stop_simulation."""
    settings = paths.settings
    manager = JobManager(
        settings.fds_command,
        settings.mpiexec_command,
        settings.max_jobs,
        settings.workspace,
    )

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

        Args:
            path: .fds file, absolute or relative to the server workspace.
            mpi_processes: MPI processes (1 = no MPI); at most one per mesh, and
                MPI_PROCESS must be set on every MESH if there are more meshes.
            openmp_threads: OpenMP threads per MPI process.
            restart: true writes RESTART=.TRUE. in &MISC (continue from the
                restart files); false removes it (start again from 0); omit to
                run the file as written.
            t_end: new end time in s, written to &TIME T_END.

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
        case, status = _status(manager, source)
        return _status_report(paths, source, case, status)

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
