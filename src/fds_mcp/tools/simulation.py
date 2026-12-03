"""Simulation control tools: placeholders until FDS runs next to the server.

Planned design (see README, "Roadmap"):

* ``fds_run_simulation`` starts the configured FDS executable (``FDS_EXECUTABLE`` or
  ``fds`` on the PATH; optionally through ``mpiexec``) on a .fds file of the workspace,
  asynchronously, and returns a ``job_id``. No other command can be run: the
  executable is fixed by the server configuration, never by the client.
* ``fds_get_status`` parses ``CHID.out`` with :mod:`fds_mcp.outfile` (simulated time,
  step size, progress, errors) and checks whether the process is alive.
* ``fds_stop_simulation`` creates ``CHID.stop``, which makes FDS stop gracefully
  (FDS User Guide, "Stopping and Restarting Calculations").
"""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from .common import tool

NOT_AVAILABLE = (
    "Not available: FDS is not installed next to this server yet. Run FDS outside "
    "the server, then use fds_read_results on its outputs."
)


def _not_available(action: str) -> dict[str, object]:
    return {"available": False, "action": action, "message": NOT_AVAILABLE}


def register_simulation_tools(mcp: FastMCP) -> None:
    """Register fds_run_simulation, fds_get_status and fds_stop_simulation."""

    @tool(
        mcp,
        title="Run an FDS simulation (not available yet)",
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=False, openWorldHint=False
        ),
    )
    def fds_run_simulation(
        path: str, mpi_processes: int = 1, openmp_threads: int = 1
    ) -> dict[str, object]:
        """Start FDS on an input file in the background (not available yet).

        Planned: validate the file, start FDS in the file's folder, return a
        `job_id` at once; follow it with fds_get_status.

        Args:
            path: .fds file, absolute or relative to the server workspace.
            mpi_processes: MPI processes, at most one per mesh.
            openmp_threads: OpenMP threads per MPI process.

        Returns:
            For now `available` is false and `message` explains what to do.
        """
        return _not_available("fds_run_simulation")

    @tool(
        mcp,
        title="Status of an FDS simulation (not available yet)",
        annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False),
    )
    def fds_get_status(job_id: str) -> dict[str, object]:
        """Report the progress of a simulation (not available yet).

        Planned: state (running, completed, failed, stopped by user), simulated
        time versus T_END, time step, CFL, ERROR and WARNING lines from CHID.out.

        Args:
            job_id: identifier returned by fds_run_simulation.

        Returns:
            For now `available` is false and `message` explains what to do.
        """
        return _not_available("fds_get_status")

    @tool(
        mcp,
        title="Stop an FDS simulation (not available yet)",
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=True, openWorldHint=False
        ),
    )
    def fds_stop_simulation(job_id: str) -> dict[str, object]:
        """Stop a simulation cleanly by creating CHID.stop (not available yet).

        Args:
            job_id: identifier returned by fds_run_simulation.

        Returns:
            For now `available` is false and `message` explains what to do.
        """
        return _not_available("fds_stop_simulation")
