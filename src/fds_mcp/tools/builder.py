"""Tool that writes a room fire input file from a structured description: fds_build_case."""

from __future__ import annotations

import math
from typing import NotRequired, TypedDict

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from ..casebuilder import (
    Axis,
    CaseError,
    Device,
    Fire,
    Fuel,
    Growth,
    Opening,
    Quantity,
    RoomCase,
    Slice,
    Wall,
    build_room_case,
)
from ..files import FilesError, write_input
from ..inputedit import InputEditError
from ..runner import JobManager
from .common import tool
from .files import WRITES, validation_report, writable_input
from .paths import CHID_PATTERN, PathPolicy


class FireSpec(TypedDict):
    """Square burner on the floor."""

    x: float
    y: float
    side: float
    hrr_kw: float
    growth: NotRequired[Growth]


class OpeningSpec(TypedDict):
    """Opening to the outside in a wall."""

    wall: Wall
    start: float
    end: float
    bottom: float
    top: float


class DeviceSpec(TypedDict):
    """Point measurement."""

    id: str
    quantity: Quantity
    x: float
    y: float
    z: float


class SliceSpec(TypedDict):
    """Plane output."""

    quantity: Quantity
    axis: Axis
    position: float


def register_builder_tools(
    mcp: MCPServer, paths: PathPolicy, manager: JobManager
) -> None:
    """Register fds_build_case."""

    @tool(mcp, title="Build an FDS room fire case", annotations=WRITES)
    def fds_build_case(
        path: str,
        title: str,
        room: list[float],
        cell_size: float,
        fire: FireSpec,
        fuel: Fuel,
        soot_yield: float,
        co_yield: float,
        t_end: float,
        openings: list[OpeningSpec] | None = None,
        devices: list[DeviceSpec] | None = None,
        slices: list[SliceSpec] | None = None,
        meshes: int = 1,
        ambient_temperature: float = 20.0,
        overwrite: bool = False,
    ) -> dict[str, object]:
        """Write a complete, valid input file for a fire in a rectangular room.

        The room spans x from 0 to length, y from 0 to width, z from 0 (floor) to
        height; its walls, floor and ceiling are inert solid boundaries, and
        openings in the walls lead to the outside (open boundary). The server
        chooses cell counts with factors 2, 3 and 5 close to `cell_size`, splits
        the room along x into `meshes` meshes (one MPI process each), snaps the
        burner to the grid and sets HRRPUA so the HRR is exactly `hrr_kw`, and
        gives t² growth its standard coefficient. Then check the file with
        fds_summarize_input (D*/dx), change details with fds_edit_input, and run
        it with fds_run_simulation.

        Args:
            path: new .fds file relative to the workspace, e.g. "study/office.fds";
                its name without .fds becomes the CHID (letters, digits, '_', '-').
            title: description of the case.
            room: [length along x, width along y, height] in m.
            cell_size: target cell size in m, e.g. 0.1 (D*/dx of 10 or more is
                the usual aim; see fds_get_guide topic mesh_resolution).
            fire: burner on the floor: centre `x`, `y` in m, square `side` in m,
                peak `hrr_kw` in kW, `growth` "steady" (default), "slow",
                "medium", "fast" or "ultrafast" (t² curves reaching 1055 kW in
                600, 300, 150 and 75 s).
            fuel: gaseous fuel predefined in FDS.
            soot_yield: kg of soot per kg of fuel (drives visibility), a design
                value for the burning material, e.g. from the SFPE Handbook.
            co_yield: kg of CO per kg of fuel, also a design value.
            t_end: simulated duration in s.
            openings: wall openings: `wall` ("x_min", "x_max", "y_min", "y_max"),
                `start` and `end` along the wall in m (y for x walls, x for y
                walls), `bottom` and `top` heights in m. Without any, the room is
                closed.
            devices: point measurements: `id`, `quantity` ("TEMPERATURE",
                "VISIBILITY", "EXTINCTION COEFFICIENT", "VELOCITY"), `x`, `y`, `z`
                in m.
            slices: planes: `quantity`, `axis` ("x", "y" or "z"), `position` in m.
            meshes: meshes along x (1 to 64), for MPI runs.
            ambient_temperature: in °C.
            overwrite: true to replace an existing file (kept as NAME.fds.bak).

        Returns:
            `path`, `chid`, `cells` (I, J, K over the room) and `total_cells`,
            `cell_sizes_m`, `burner` (XB, area, HRRPUA), `growth_time_s` (time to
            the peak HRR, null if steady), `notes` (adjustments made) and
            `validation`.
        """
        target = writable_input(paths, manager, path)
        chid = target.stem
        if not CHID_PATTERN.fullmatch(chid):
            raise ToolError(
                f"'{target.name}': the file name becomes the CHID and may only hold "
                "letters, digits, '_' and '-' (e.g. office_fire.fds)."
            )
        if len(room) != 3:
            raise ToolError("room must be [length, width, height] in m.")
        case = RoomCase(
            chid=chid,
            title=title,
            room=(room[0], room[1], room[2]),
            cell_size=cell_size,
            fire=Fire(**fire),
            fuel=fuel,
            soot_yield=soot_yield,
            co_yield=co_yield,
            t_end=t_end,
            meshes=meshes,
            ambient_temperature=ambient_temperature,
            openings=[Opening(**item) for item in openings or []],
            devices=[Device(**item) for item in devices or []],
            slices=[Slice(**item) for item in slices or []],
        )
        try:
            built = build_room_case(case)
            backup = write_input(target, built.text, overwrite)
        except (CaseError, InputEditError, FilesError) as error:
            raise ToolError(str(error)) from error
        low_x, high_x, low_y, high_y = built.burner
        return {
            "path": paths.display(target),
            "chid": chid,
            "backup": backup,
            "cells": list(built.cells),
            "total_cells": math.prod(built.cells),
            "cell_sizes_m": [round(size, 4) for size in built.cell_sizes],
            "burner": {
                "xb": [round(value, 4) for value in (low_x, high_x, low_y, high_y)],
                "area_m2": round((high_x - low_x) * (high_y - low_y), 4),
                "hrrpua_kw_m2": round(built.hrrpua, 1),
            },
            "growth_time_s": round(built.growth_time_s, 1)
            if built.growth_time_s
            else None,
            "notes": built.notes,
            "validation": validation_report(target),
        }
