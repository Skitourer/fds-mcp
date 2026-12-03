"""Simulation control tools: placeholders until FDS runs on the user's machine.

Planned design (see README, "Roadmap"):

* ``run_simulation`` starts ``fds`` (or ``mpiexec -n N fds``) asynchronously in the
  input file's directory and returns a ``job_id``; the executable comes from the
  ``FDS_EXECUTABLE`` environment variable or the PATH.
* ``get_status`` parses ``CHID.out`` with :mod:`fds_mcp.outfile` (simulated time,
  step size, progress, errors) and checks whether the process is alive.
* ``stop_simulation`` creates ``CHID.stop``, which makes FDS stop gracefully
  (FDS User Guide, "Stopping and Restarting Calculations").
"""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

NOT_AVAILABLE = "Not available: FDS is not installed on this server yet."


def _not_available(action: str) -> dict[str, object]:
    return {"available": False, "action": action, "message": NOT_AVAILABLE}


def register_simulation_tools(mcp: FastMCP) -> None:
    """Register run_simulation, get_status and stop_simulation (placeholders)."""

    @mcp.tool()
    def run_simulation(
        path: str, mpi_processes: int = 1, openmp_threads: int | None = None
    ) -> dict[str, object]:
        """
        Start an FDS run in the background (not available yet).

        Planned: validate the input, launch FDS in the file's directory and
        return a ``job_id`` immediately; poll it with get_status.

        Parameters
        ----------
        path : str
            Path to the .fds file.
        mpi_processes : int, optional
            MPI processes (at most one per mesh). Default: 1.
        openmp_threads : int or None, optional
            OpenMP threads per process. Default: FDS default.

        Returns
        -------
        dict
            For now ``available`` is False with an explanatory ``message``.
        """
        return _not_available("run_simulation")

    @mcp.tool()
    def get_status(job_id: str) -> dict[str, object]:
        """
        Report the progress of a run (not available yet).

        Planned: simulated time vs T_END, time step, CFL, wall-clock time and
        any ERROR/WARNING lines, read from CHID.out.

        Parameters
        ----------
        job_id : str
            Identifier returned by run_simulation.

        Returns
        -------
        dict
            For now ``available`` is False with an explanatory ``message``.
        """
        return _not_available("get_status")

    @mcp.tool()
    def stop_simulation(job_id: str) -> dict[str, object]:
        """
        Stop a run gracefully by creating CHID.stop (not available yet).

        Parameters
        ----------
        job_id : str
            Identifier returned by run_simulation.

        Returns
        -------
        dict
            For now ``available`` is False with an explanatory ``message``.
        """
        return _not_available("stop_simulation")
