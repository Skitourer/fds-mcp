"""Tool that writes a room fire input file from a structured description: fds_build_case."""

from __future__ import annotations

import math

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from ..casebuilder import (
    CaseError,
    Device,
    Fire,
    Fuel,
    Opening,
    PlacedVehicle,
    RoomCase,
    Slice,
    Vehicle,
    build_room_case,
)
from ..files import FilesError, write_input
from ..inputedit import InputEditError
from ..runner import JobManager
from ..vehicles import curve_duration_s, total_energy_mj
from .common import tool
from .files import WRITES, chid_of, validation_report, writable_input
from .paths import PathPolicy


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
        fuel: Fuel,
        soot_yield: float,
        co_yield: float,
        t_end: float,
        fire: Fire | None = None,
        vehicles: list[Vehicle] | None = None,
        openings: list[Opening] | None = None,
        devices: list[Device] | None = None,
        slices: list[Slice] | None = None,
        meshes: int = 1,
        ambient_temperature: float = 20.0,
        overwrite: bool = False,
    ) -> dict[str, object]:
        """Write a complete, valid input file for a fire in a rectangular room.

        The fire is a burner (`fire`), burning vehicles (`vehicles`), or both.
        The room spans x from 0 to length, y from 0 to width, z from 0 (floor) to
        height; its walls, floor and ceiling are inert solid boundaries, and
        openings in the walls lead to the outside (open boundary). The server
        chooses cell counts with factors 2, 3 and 5 close to `cell_size`, splits
        the room along x into `meshes` meshes (one MPI process each), snaps the
        burner and openings to the grid and sets HRRPUA so the HRR is exactly
        `hrr_kw`, and gives t² growth its standard coefficient. Vehicles burn
        with a published car fire curve (see fds_get_guide topic vehicle_fires).
        Then check the file with
        fds_summarize_input (D*/dx), change details with fds_edit_input, and run
        it with fds_run_simulation.

        Args:
            path: new .fds file relative to the workspace, e.g. "study/office.fds";
                its name without .fds becomes the CHID (letters, digits, '_', '-').
            title: description of the case.
            room: [length along x, width along y, height] in m.
            cell_size: target cell size in m, e.g. 0.1 (D*/dx of 10 or more is
                the usual aim; see fds_get_guide topic mesh_resolution).
            fuel: fuel of the reaction; POLYURETHANE is defined by its formula
                C6.3H7.1N1.0O2.1 and a heat of combustion of 22700 kJ/kg (FDS
                verification case couch.fds), the others are predefined in FDS.
            soot_yield: kg of soot per kg of fuel (drives visibility), a design
                value for the burning material, e.g. from the SFPE Handbook.
            co_yield: kg of CO per kg of fuel, also a design value.
            t_end: simulated duration in s (a vehicle fire curve lasts 4080 s
                after its ignition).
            fire: burner on the floor: centre `x`, `y` in m, square `side` in m,
                peak `hrr_kw` in kW, `growth` "steady" (default), "slow",
                "medium", "fast" or "ultrafast" (t² curves reaching 1055 kW in
                600, 300, 150 and 75 s).
            vehicles: burning passenger cars, each a 4 x 1.5 x 1 m block on the
                floor with the reference car fire curve on its top face (BRANZ
                SR 255, about 8 MW peak 25 min after ignition): `kind` "car_ice"
                (combustion engine) or "car_bev" (battery electric), centre `x`,
                `y` in m, `orientation` "x" (default) or "y" for its long side,
                `peak_hrr_kw` (default 8000; scales the whole curve),
                `ignition_time_s` (default 0), `body_hf_kg` (HF from the rest of
                the car, default 0.8), and for car_bev `battery_kwh` (nominal
                battery energy, required) and `hf_mg_per_wh` (default 60, range
                of tests 20 to 200): the HF released, body_hf_kg + battery_kwh x
                hf_mg_per_wh, follows the HRR curve from the block's sides.
            openings: wall openings: `wall` ("x_min", "x_max", "y_min", "y_max"),
                `start` and `end` along the wall in m (y for x walls, x for y
                walls), `bottom` and `top` heights in m; edges are moved to the
                nearest grid line. Without any, the room is closed.
            devices: point measurements: `id`, `quantity` ("TEMPERATURE",
                "VISIBILITY", "EXTINCTION COEFFICIENT", "VELOCITY", or
                "HYDROGEN FLUORIDE" for its volume fraction in mol/mol), `x`, `y`,
                `z` in m.
            slices: planes: `quantity`, `axis` and `position` in m: axis "z" is
                a horizontal plane at height `position` (e.g. 1.8 for head
                height), "x" or "y" a vertical plane across the room.
            meshes: meshes along x (1 to 64), for MPI runs.
            ambient_temperature: in °C.
            overwrite: true to replace an existing file (kept as NAME.fds.bak).

        Returns:
            `path`, `chid`, `cells` (I, J, K over the room) and `total_cells`,
            `cell_sizes_m`, `burner` (XB, area, HRRPUA; null without `fire`),
            `growth_time_s` (time to the peak HRR, null if steady), `vehicles`
            (ID, XB, HRRPUA, peak, curve end, total energy, HF in kg), `notes`
            (adjustments made) and `validation`.
        """
        target = writable_input(paths, manager, path)
        chid = chid_of(target)
        if len(room) != 3:
            raise ToolError("room must be [length, width, height] in m.")
        case = RoomCase(
            chid=chid,
            title=title,
            room=(room[0], room[1], room[2]),
            cell_size=cell_size,
            fire=fire,
            fuel=fuel,
            soot_yield=soot_yield,
            co_yield=co_yield,
            t_end=t_end,
            meshes=meshes,
            ambient_temperature=ambient_temperature,
            openings=list(openings or []),
            devices=list(devices or []),
            slices=list(slices or []),
            vehicles=list(vehicles or []),
        )
        try:
            built = build_room_case(case)
            backup = write_input(target, built.text, overwrite)
        except (CaseError, InputEditError, FilesError) as error:
            raise ToolError(str(error)) from error
        return {
            "path": paths.display(target),
            "chid": chid,
            "backup": backup,
            "cells": list(built.cells),
            "total_cells": math.prod(built.cells),
            "cell_sizes_m": [round(size, 4) for size in built.cell_sizes],
            "burner": _burner_report(built.burner, built.hrrpua),
            "growth_time_s": round(built.growth_time_s, 1)
            if built.growth_time_s
            else None,
            "vehicles": [_vehicle_report(item) for item in built.vehicles],
            "notes": built.notes,
            "validation": validation_report(target),
        }


def _burner_report(
    burner: tuple[float, float, float, float] | None, hrrpua: float | None
) -> dict[str, object] | None:
    if burner is None or hrrpua is None:
        return None
    low_x, high_x, low_y, high_y = burner
    return {
        "xb": [round(value, 4) for value in burner],
        "area_m2": round((high_x - low_x) * (high_y - low_y), 4),
        "hrrpua_kw_m2": round(hrrpua, 1),
    }


def _vehicle_report(placed: PlacedVehicle) -> dict[str, object]:
    vehicle = placed.vehicle
    return {
        "id": placed.id,
        "kind": vehicle.kind,
        "xb": [round(value, 4) for value in placed.box],
        "hrrpua_kw_m2": round(placed.hrrpua, 1),
        "peak_hrr_kw": vehicle.peak_hrr_kw,
        "ignition_time_s": vehicle.ignition_time_s,
        "curve_end_s": vehicle.ignition_time_s + curve_duration_s(),
        "total_energy_mj": round(total_energy_mj(vehicle.peak_hrr_kw)),
        "hf_kg": None if placed.hf_kg is None else round(placed.hf_kg, 3),
    }
