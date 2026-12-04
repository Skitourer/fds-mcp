"""Tool that reads FDS slice files: fds_read_slice."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from ..results import Crossing, ResultsError
from ..slices import DEFAULT_MAX_TIMES, list_slices, read_slice, read_slice_point
from .common import READ_ONLY, tool
from .paths import PathPolicy, check_chid


def register_slice_tools(mcp: MCPServer, paths: PathPolicy) -> None:
    """Register fds_read_slice."""

    @tool(mcp, title="Read FDS slices (planes of a quantity)", annotations=READ_ONLY)
    def fds_read_slice(
        directory: str,
        chid: str,
        slice_number: int = 0,
        t_start: float | None = None,
        t_end: float | None = None,
        max_times: int = DEFAULT_MAX_TIMES,
        point: list[float] | None = None,
        threshold: float | None = None,
        crossing: Crossing = "above",
    ) -> dict[str, object]:
        """Statistics of the planes FDS writes with &SLCF (CHID.smv, CHID_*.sf).

        With `slice_number` = 0: the list of structured slices of the case, numbered,
        each with quantity, unit, location (e.g. "y = 0.4 m"), ID and number of
        meshes. With a slice number: for that quantity and plane, over every mesh,
        the minimum, maximum and mean at each output time between `t_start` and
        `t_end` (at most `max_times` times, evenly downsampled, last kept), and the
        overall maximum and minimum with their time and [x, y, z] location in m.
        Cell-centred slices (CELL_CENTERED=T) are located at cell centres. Terrain
        and geometry slices are not read.

        With a slice number and a `point` [x, y, z] in m: the value over time at the
        slice point nearest to it (no interpolation), with `used_point`, its
        `distance_m` from the requested point, `statistics` (min, max, time_of_max,
        final) and `points` [[t, value], ...]. On a plane, the coordinate across the
        plane is ignored. With `threshold`, the first time that value reaches it
        (`crossing` "above" or "below"), e.g. when a temperature exceeds 60 °C at
        head height.

        Args:
            directory: folder holding the outputs (usually the folder of the .fds
                file), absolute or relative to the server workspace.
            chid: CHID of the case (&HEAD CHID), without suffix, e.g. "room_fire".
            slice_number: number from the list (0 to list the slices).
            t_start: start of the time window in s.
            t_end: end of the time window in s.
            max_times: maximum output times returned in `series` or `points` (2 to
                200).
            point: [x, y, z] in m, to read the slice at one place.
            threshold: value whose first crossing at `point` is reported.
            crossing: "above" (value >= threshold) or "below" (value <= threshold).

        Returns:
            `slices` (list) or the statistics of one slice; times in s, values in
            the unit of the quantity.
        """
        folder = paths.directory(directory)
        try:
            if slice_number <= 0:
                if point is not None:
                    raise ToolError(
                        "point needs a slice: call without point to list the slices, "
                        "then again with slice_number and point."
                    )
                report = list_slices(folder, check_chid(chid))
            elif point is not None:
                report = read_slice_point(
                    folder,
                    check_chid(chid),
                    slice_number,
                    point,
                    t_start=t_start,
                    t_end=t_end,
                    max_times=min(max(2, max_times), 200),
                    threshold=threshold,
                    crossing=crossing,
                )
            else:
                if threshold is not None:
                    raise ToolError(
                        "threshold applies to a point: call again with point [x, y, z]."
                    )
                report = read_slice(
                    folder,
                    check_chid(chid),
                    slice_number,
                    t_start=t_start,
                    t_end=t_end,
                    max_times=min(max(2, max_times), 200),
                )
        except ResultsError as error:
            raise ToolError(str(error)) from error
        report["directory"] = paths.display(folder)
        return report
