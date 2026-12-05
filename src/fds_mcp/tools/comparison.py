"""Tool that compares one result column across runs: fds_compare_results."""

from __future__ import annotations

from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from ..comparison import DEFAULT_COMPARE_POINTS, ComparisonError, Run, compare_runs
from ..parser import FDSParseError, parse_file
from ..results import Crossing
from ..runner import LaunchError, case_chid
from .common import READ_ONLY, tool
from .paths import PathPolicy

MIN_RUNS = 2
MAX_RUNS = 4


def register_comparison_tools(mcp: MCPServer, paths: PathPolicy) -> None:
    """Register fds_compare_results."""

    @tool(mcp, title="Compare FDS runs (one result column)", annotations=READ_ONLY)
    def fds_compare_results(
        inputs: list[str],
        column: str,
        t_start: float | None = None,
        t_end: float | None = None,
        threshold: float | None = None,
        crossing: Crossing = "above",
        max_points: int = DEFAULT_COMPARE_POINTS,
    ) -> dict[str, object]:
        """Compare one result column (HRR or a DEVC ID) across 2 to 4 finished runs.

        Use it for mesh sensitivity studies (same case, finer mesh) and design
        variants. Each run is given by its .fds input file; its CHID_hrr.csv and
        CHID_devc.csv are read next to it. The first input is the reference: the
        other runs are interpolated linearly onto its output times, over the time
        range every run covers.

        Args:
            inputs: 2 to 4 .fds files, reference first, absolute or relative to
                the server workspace.
            column: exact column name, e.g. "HRR" or a DEVC ID (case sensitive;
                fds_read_results lists them).
            t_start: start of the time window in s.
            t_end: end of the time window in s.
            threshold: optional value; each run then reports the first time the
                column crosses it (`first_crossing_s`, null if never).
            crossing: "above" (value >= threshold) or "below" (value <= threshold).
            max_points: maximum aligned points returned (2 to 500).

        Returns:
            `runs`: per run max, time of max, final value and, except for the
            reference, `difference` (max and mean absolute difference, time of the
            max, max difference relative to the reference peak); `points`: rows
            [time, reference, other runs...] in the order of `columns`.
        """
        if not MIN_RUNS <= len(inputs) <= MAX_RUNS:
            raise ToolError(
                f"give {MIN_RUNS} to {MAX_RUNS} input files, reference first "
                f"({len(inputs)} given)."
            )
        files = [paths.input_file(raw) for raw in inputs]
        if len(set(files)) != len(files):
            raise ToolError("the same input file is given twice: give different runs.")
        try:
            return compare_runs(
                [run_of_input(paths, path) for path in files],
                column,
                t_start=t_start,
                t_end=t_end,
                threshold=threshold,
                crossing=crossing,
                max_points=min(max(2, max_points), 500),
            )
        except (ComparisonError, FDSParseError, LaunchError) as error:
            raise ToolError(str(error)) from error


def run_of_input(paths: PathPolicy, input_file: Path) -> Run:
    """The outputs of an input file: its folder and the CHID FDS gives them."""
    chid = case_chid(parse_file(input_file), input_file)
    return Run(label=paths.display(input_file), directory=input_file.parent, chid=chid)
