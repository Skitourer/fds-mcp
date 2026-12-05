"""Tool that writes a room fire input file from a structured description: fds_build_case."""

from __future__ import annotations

import math

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from ..carpark import ASSUMPTIONS as CARPARK_ASSUMPTIONS
from ..carpark import JetFan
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
from ..outdoor import ASSUMPTIONS as OUTDOOR_ASSUMPTIONS
from ..outdoor import DomainMargins, Wind
from ..protection import ASSUMPTIONS as PROTECTION_ASSUMPTIONS
from ..protection import MechanicalVent, SmokeDetector, Sprinkler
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
        outdoor: bool = False,
        wind: Wind | None = None,
        domain_margins: DomainMargins | None = None,
        detectors: list[SmokeDetector] | None = None,
        sprinklers: list[Sprinkler] | None = None,
        mechanical_vents: list[MechanicalVent] | None = None,
        jet_fans: list[JetFan] | None = None,
        overwrite: bool = False,
    ) -> dict[str, object]:
        """Write a complete, valid input file for a fire in a rectangular room or outdoors.

        The fire is a burner (`fire`), burning vehicles (`vehicles`), or both.
        The room spans x from 0 to length, y from 0 to width, z from 0 (floor) to
        height; its walls, floor and ceiling are inert solid boundaries, and
        openings in the walls lead to the outside (open boundary). The server
        chooses cell counts with factors 2, 3 and 5 close to `cell_size`, splits
        the room along x into `meshes` meshes (one MPI process each), snaps the
        burner and openings to the grid and sets HRRPUA so the HRR is exactly
        `hrr_kw`, and gives t² growth its standard coefficient. Vehicles burn
        with a published car fire curve (see fds_get_guide topic vehicle_fires).
        With `outdoor`, the room becomes an open-air domain: every boundary but
        the ground is open, an optional `wind` blows through it, and
        `domain_check` compares the room left around each fire with multiples of
        its flame height, suggesting a larger domain when it is short. A room
        can get smoke detectors, sprinklers and mechanical vents (smoke
        extraction, air supply) started at a time or by a detector; their
        activation times are then given by fds_read_results (`activations`), and
        a case without them is a variant (fds_create_variant). For car parks,
        a vehicle can ignite when the heat flux it receives reaches a threshold
        (fire spread from car to car), and jet fans push the smoke along.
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
                Instead of ignition_time_s, `ignition_heat_flux_kw_m2` (no
                default: a design value for the vehicle) ignites the car when the
                gauge heat flux at the centre of one of its exposed faces reaches
                it, then after `ignition_delay_s` (default 0); its curve starts
                then. A fire or one car ignited by time must start the spread.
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
            outdoor: true for an open-air domain (no walls, no ceiling; openings
                not allowed).
            wind: with outdoor, `speed_m_s` (0 to 50), `direction_deg` the
                direction the wind comes from (FDS convention, default 270: from
                -x, blowing towards +x; 180 blows towards +y), `profile`
                "uniform" (default, same speed at every height) or "atmospheric"
                (Monin-Obukhov: speed given at `reference_height_m`, default 10,
                over ground of `roughness_m`, default 0.03, and
                `obukhov_length_m`, default 100000 for a neutral atmosphere,
                negative unstable, positive stable).
            domain_margins: with outdoor, room to leave between each fire and
                the domain sides, in flame heights (Heskestad): `upwind` (default
                1), `lateral` (2), `downwind` (5), domain `height` (3), and
                `downwind_angle_deg` (60) within which a side counts as downwind
                or upwind. Project defaults, not from a standard.
            detectors: smoke detectors (FDS chamber obscuration model): `id`,
                `x`, `y`, `z` (just below the ceiling),
                `activation_obscuration_pct_m` (default 3.24) and `length_m`
                (default 1.8), both FDS defaults.
            sprinklers: sprinkler heads: `id`, `x`, `y`, `z`, and required
                `flow_rate_l_min`, `drop_diameter_um` (median drop size) and
                `drop_speed_m_s` from the sprinkler data sheet;
                `activation_temperature_c` (default 68, usual glass bulb
                rating), `rti` (default 50 (m.s)^0.5, quick response upper
                bound), `spray_angle_min_deg` and `spray_angle_max_deg`
                (defaults 60 and 75, FDS defaults).
            mechanical_vents: `id`, `kind` "extraction" or "supply", `face`
                "ceiling", "x_min", "x_max", "y_min" or "y_max", `start`/`end`
                (along x on the ceiling, along the wall otherwise) and
                `low`/`high` (along y on the ceiling, heights on a wall) in m,
                `flow_m3_s` (volume flow), and when to start: from 0 (default),
                `activation_time_s`, or `detector_id` (a detector or sprinkler
                ID); `ramp_time_s` to reach the flow (default 1, FDS TAU_V).
            jet_fans: car park jet fans, each a block of square section blowing
                its volume flow out of its downstream end: `id`, centre `x`, `y`,
                `z` in m, `direction` "+x", "-x", "+y" or "-y" (where the air
                goes), required `flow_m3_s` and `section_m` (side of the square
                outlet, from the fan data sheet), `length_m` (default 2, a project
                default), and when to start as for mechanical_vents
                (`activation_time_s`, `detector_id`, `ramp_time_s`).
            overwrite: true to replace an existing file (kept as NAME.fds.bak).

        Returns:
            `path`, `chid`, `cells` (I, J, K over the room) and `total_cells`,
            `cell_sizes_m`, `burner` (XB, area, HRRPUA; null without `fire`),
            `growth_time_s` (time to the peak HRR, null if steady), `vehicles`
            (ID, XB, HRRPUA, peak, ignition, curve end or null when ignited by
            heat flux, total energy, HF in kg), `notes`
            (adjustments made, domain too small), `validation`, and for an outdoor
            case `domain_check` (flame heights, room available and needed per
            side, suggested room and shift, margins used); `assumptions` lists
            the modelling assumptions of outdoor, protection and car park
            features used.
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
            outdoor=outdoor,
            wind=wind,
            margins=domain_margins or DomainMargins(),
            detectors=list(detectors or []),
            sprinklers=list(sprinklers or []),
            mechanical_vents=list(mechanical_vents or []),
            jet_fans=list(jet_fans or []),
        )
        try:
            built = build_room_case(case)
            backup = write_input(target, built.text, overwrite)
        except (CaseError, InputEditError, FilesError) as error:
            raise ToolError(str(error)) from error
        report: dict[str, object] = {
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
        assumptions: list[str] = []
        if built.domain_check is not None:
            report["domain_check"] = built.domain_check
            assumptions += OUTDOOR_ASSUMPTIONS
        if detectors or sprinklers or mechanical_vents:
            assumptions += PROTECTION_ASSUMPTIONS
        spread = any(
            item.ignition_heat_flux_kw_m2 is not None for item in vehicles or []
        )
        if spread or jet_fans:
            assumptions += CARPARK_ASSUMPTIONS
        if assumptions:
            report["assumptions"] = assumptions
        return report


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
        "curve_end_s": None
        if vehicle.ignition_heat_flux_kw_m2 is not None
        else vehicle.ignition_time_s + curve_duration_s(),
        "ignition_heat_flux_kw_m2": vehicle.ignition_heat_flux_kw_m2,
        "ignition_delay_s": vehicle.ignition_delay_s,
        "total_energy_mj": round(total_energy_mj(vehicle.peak_hrr_kw)),
        "hf_kg": None if placed.hf_kg is None else round(placed.hf_kg, 3),
    }
