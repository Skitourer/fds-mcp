"""Tool that reads FDS spreadsheet outputs: fds_read_results."""

from __future__ import annotations

from typing import Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from ..results import (
    DEFAULT_MAX_POINTS,
    DEFAULT_PREVIEW_ROWS,
    Crossing,
    ResultsError,
    read_results,
)
from .common import READ_ONLY, tool
from .paths import PathPolicy, check_chid

ResultFile = Literal["all", "hrr", "devc"]


def register_result_tools(mcp: MCPServer, paths: PathPolicy) -> None:
    """Register fds_read_results."""

    @tool(mcp, title="Read FDS results (hrr and devc CSV)", annotations=READ_ONLY)
    def fds_read_results(
        directory: str,
        chid: str,
        file: ResultFile = "all",
        column: str | None = None,
        t_start: float | None = None,
        t_end: float | None = None,
        preview_rows: int = DEFAULT_PREVIEW_ROWS,
        max_points: int = DEFAULT_MAX_POINTS,
        threshold: float | None = None,
        crossing: Crossing = "above",
    ) -> dict[str, object]:
        """Read the time series FDS writes to CHID_hrr.csv and CHID_devc.csv.

        Without `column`: per file, each column with unit, min, max, time of max
        and final value, plus the first and last `preview_rows` rows (first 8
        columns). With `column`: that column between `t_start` and `t_end`, at
        most `max_points` points (evenly downsampled) and its statistics.

        With `threshold`: the first time a column crosses it (tenability checks,
        e.g. temperature above 60 or visibility below 10), linearly interpolated
        from every row of the time window, not from downsampled points. With
        `column` the series gets a `threshold` entry; without it, `crossings`
        lists every column of the selected files (set `file`), earliest first,
        then those that never cross.

        Args:
            directory: folder holding the outputs (usually the folder of the .fds
                file), absolute or relative to the server workspace.
            chid: CHID of the case (&HEAD CHID), without suffix, e.g. "room_fire".
            file: "hrr" (heat release rate), "devc" (devices) or "all".
            column: exact column name, e.g. "HRR" or a DEVC ID; omit to get the
                overview with all column names.
            t_start: start of the time window in s (with `column`).
            t_end: end of the time window in s (with `column`).
            preview_rows: rows shown at each end of a file (0 to 50).
            max_points: maximum points returned for `column` (2 to 2000).
            threshold: value to test, in the unit of the column.
            crossing: "above" (value >= threshold, e.g. temperature) or "below"
                (value <= threshold, e.g. visibility, oxygen).

        Returns:
            `files` (overview), `series` (one column) or `crossings` (threshold
            without column); times in s, values in the unit given for each column;
            a crossing time is null when the threshold is never reached.
        """
        folder = paths.directory(directory)
        try:
            report = read_results(
                folder,
                check_chid(chid),
                kinds=("hrr", "devc") if file == "all" else (file,),
                column=column,
                t_start=t_start,
                t_end=t_end,
                preview_rows=min(max(0, preview_rows), 50),
                max_points=min(max(2, max_points), 2000),
                threshold=threshold,
                crossing=crossing,
            )
        except ResultsError as error:
            raise ToolError(str(error)) from error
        report["directory"] = paths.display(folder)
        return report
