"""Tool that reads FDS spreadsheet outputs: read_results."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from ..results import (
    DEFAULT_MAX_POINTS,
    DEFAULT_PREVIEW_COLUMNS,
    DEFAULT_PREVIEW_ROWS,
    ResultsError,
    read_results,
)
from .paths import existing_directory


def register_result_tools(mcp: FastMCP) -> None:
    """Register read_results."""

    @mcp.tool(name="read_results")
    def read_results_tool(
        directory: str,
        chid: str,
        column: str | None = None,
        t_start: float | None = None,
        t_end: float | None = None,
        preview_rows: int = DEFAULT_PREVIEW_ROWS,
        preview_columns: int = DEFAULT_PREVIEW_COLUMNS,
        max_points: int = DEFAULT_MAX_POINTS,
    ) -> dict[str, object]:
        """
        Read <chid>_hrr.csv and <chid>_devc.csv (split CHID_n_devc.csv included).

        Without ``column``: for each file, the columns with unit, min, max,
        time of max and final value, plus a bounded preview (first and last
        rows, first columns). With ``column``: that column's points between
        ``t_start`` and ``t_end``, downsampled to ``max_points``.

        Parameters
        ----------
        directory : str
            Directory holding the FDS outputs.
        chid : str
            Case identifier (CHID on &HEAD).
        column : str or None, optional
            Column name as in the second header row (e.g. ``HRR`` or a DEVC
            ID). Default: None (describe all files).
        t_start, t_end : float or None, optional
            Time window in s for ``column``. Default: whole run.
        preview_rows : int, optional
            Rows shown at the start and at the end of each file. Default: 5.
        preview_columns : int, optional
            Data columns shown in the preview. Default: 8.
        max_points : int, optional
            Maximum points returned for ``column``. Default: 200.

        Returns
        -------
        dict
            ``files`` (descriptions) or ``series`` (one column).
        """
        folder = existing_directory(directory)
        try:
            return read_results(
                folder,
                chid,
                column=column,
                t_start=t_start,
                t_end=t_end,
                preview_rows=max(0, preview_rows),
                preview_columns=max(1, preview_columns),
                max_points=max(2, max_points),
            )
        except ResultsError as error:
            raise ToolError(str(error)) from error
