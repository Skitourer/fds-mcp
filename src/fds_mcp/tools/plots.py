"""Tools that draw FDS results as PNG images: fds_plot_results, fds_plot_slice."""

from __future__ import annotations

import base64
import json

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult, ImageContent, TextContent

from ..comparison import ComparisonError
from ..parser import FDSParseError
from ..plots import Chart, PlotError, plot_plane, plot_results
from ..results import Crossing, ResultsError
from ..runner import LaunchError
from ..slices import read_plane
from .common import READ_ONLY, tool
from .comparison import run_of_input
from .paths import PathPolicy, check_chid


def _chart_result(chart: Chart, extra: dict[str, object]) -> CallToolResult:
    """The summary as text, then the image."""
    summary = {**chart.summary, **extra}
    return CallToolResult(
        content=[
            TextContent(type="text", text=json.dumps(summary, ensure_ascii=False)),
            ImageContent(
                type="image",
                data=base64.b64encode(chart.png).decode("ascii"),
                mime_type="image/png",
            ),
        ]
    )


def register_plot_tools(mcp: MCPServer, paths: PathPolicy) -> None:
    """Register fds_plot_results and fds_plot_slice."""

    @tool(mcp, title="Plot FDS results over time (image)", annotations=READ_ONLY)
    def fds_plot_results(
        inputs: list[str],
        columns: list[str],
        t_start: float | None = None,
        t_end: float | None = None,
        threshold: float | None = None,
        crossing: Crossing = "above",
    ) -> CallToolResult:
        """Draw result columns over time as a PNG chart, for 1 to 4 runs.

        Use it to show the user a curve: the HRR, a temperature or visibility
        device, or the same device in several runs (mesh sensitivity, design
        variants). Each run is given by its .fds input file; its CHID_hrr.csv and
        CHID_devc.csv are read next to it. Columns drawn together must have the same
        unit; at most 8 curves (runs x columns). With `threshold`, a dashed line is
        drawn and each curve reports the first time it crosses it.

        Args:
            inputs: 1 to 4 .fds files, absolute or relative to the server
                workspace.
            columns: 1 to 4 exact column names, e.g. ["HRR"] or DEVC IDs (case
                sensitive; fds_read_results lists them).
            t_start: start of the time window in s.
            t_end: end of the time window in s.
            threshold: optional value drawn as a line, e.g. 10 for a visibility of
                10 m.
            crossing: "above" (value >= threshold) or "below" (value <= threshold).

        Returns:
            A summary (per curve: max, time of max, final value, first crossing)
            and the chart as a PNG image.
        """
        if not inputs:
            raise ToolError("give at least one .fds input file.")
        files = [paths.input_file(raw) for raw in inputs]
        if len(set(files)) != len(files):
            raise ToolError("the same input file is given twice: give different runs.")
        try:
            chart = plot_results(
                [run_of_input(paths, path) for path in files],
                columns,
                t_start=t_start,
                t_end=t_end,
                threshold=threshold,
                crossing=crossing,
            )
        except (PlotError, ComparisonError, FDSParseError, LaunchError) as error:
            raise ToolError(str(error)) from error
        return _chart_result(chart, {})

    @tool(mcp, title="Plot an FDS slice (image)", annotations=READ_ONLY)
    def fds_plot_slice(
        directory: str,
        chid: str,
        slice_number: int,
        time: float | None = None,
        value_min: float | None = None,
        value_max: float | None = None,
    ) -> CallToolResult:
        """Draw a plane slice (&SLCF) at one time as a PNG colour map.

        Use it to show the user where smoke, heat or low visibility are, e.g. the
        visibility on a horizontal plane at head height. Slice numbers come from
        fds_read_slice (called with slice_number 0). The output time nearest to
        `time` is drawn (the last one if omitted); every mesh of the plane is drawn
        on one colour scale.

        Args:
            directory: folder holding the outputs (usually the folder of the .fds
                file), absolute or relative to the server workspace.
            chid: CHID of the case (&HEAD CHID), without suffix.
            slice_number: number of a plane slice, from fds_read_slice.
            time: time in s to draw (nearest output time).
            value_min: lower end of the colour scale (default: smallest value).
            value_max: upper end of the colour scale (default: largest value),
                e.g. 30 to read visibility up to 30 m.

        Returns:
            A summary (quantity, location, time drawn, min and max) and the map as
            a PNG image.
        """
        folder = paths.directory(directory)
        if slice_number <= 0:
            raise ToolError(
                "give a slice number: fds_read_slice with slice_number 0 lists them."
            )
        try:
            plane = read_plane(folder, check_chid(chid), slice_number, time)
            chart = plot_plane(plane, value_min, value_max)
        except (PlotError, ResultsError) as error:
            raise ToolError(str(error)) from error
        return _chart_result(
            chart, {"slice": slice_number, "directory": paths.display(folder)}
        )
