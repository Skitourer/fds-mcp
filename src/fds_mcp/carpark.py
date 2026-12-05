"""Car park features for fds_build_case: fire spread between vehicles and jet fans.

A vehicle may ignite when the heat flux it receives reaches a threshold the user
gives: gauge heat flux devices at the centre of its exposed faces, an ``ANY``
control, an optional ``TIME_DELAY`` control, and burner and HF vents switched on by
that control (FDS 6.11.2 User Guide, "Devices and Control Logic"). FDS starts the
ramps of a vent switched on by a control at its activation time (``Source/init.f90``,
vent activation sets ``T_IGN = T``; ``Source/wall.f90`` evaluates ramps at
``T - T_IGN``). A jet fan is a block blowing the given volume flow from one end and
drawing it in at the other. Thresholds, flows and sizes with no safe default are
required; every default is a field the user can change (ADR 0026).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from .inputedit import format_value

Direction = Literal["+x", "-x", "+y", "-y"]
Box = tuple[float, float, float, float, float, float]

# Project default, not from a standard: unidirectional jet fans with silencers are
# about 2 to 4 m long; the length only sets the block the flow goes around.
DEFAULT_JET_FAN_LENGTH_M = 2.0
# FDS default ramp-up time of a vent flow, TAU_V (Source/cons.f90, TAU_DEFAULT).
DEFAULT_RAMP_S = 1.0
MAX_FLUX_KW_M2 = 200.0

ASSUMPTIONS: tuple[str, ...] = (
    "A vehicle with ignition_heat_flux_kw_m2 ignites when the gauge heat flux "
    "(QUANTITY='GAUGE HEAT FLUX', a cold gauge at ambient temperature) at the centre "
    "of any of its exposed faces (top and sides not against a wall or another "
    "vehicle) reaches that value, then after ignition_delay_s; the flux on the rest "
    "of a face is not checked.",
    "Once ignited, a vehicle follows the reference car fire curve from its start, "
    "whatever the flux it received; it does not depend on the fire that ignited it.",
    "A jet fan is a block of square section blowing the given volume flow out of its "
    "downstream end and drawing the same flow in at its upstream end (VOLUME_FLOW), "
    "reached with the FDS tanh ramp TAU_V; swirl and the fan's own thrust "
    "coefficient are not modelled.",
)


class CarParkError(ValueError):
    """Raised when a jet fan or an ignition setting is not valid; says what to change."""


@dataclass(frozen=True)
class JetFan:
    """A jet fan centred on (x, y, z), blowing along ``direction``."""

    id: str
    x: float
    y: float
    z: float
    direction: Direction
    flow_m3_s: float
    section_m: float
    length_m: float = DEFAULT_JET_FAN_LENGTH_M
    activation_time_s: float | None = None
    detector_id: str | None = None
    ramp_time_s: float = DEFAULT_RAMP_S


def check_ignition(name: str, heat_flux_kw_m2: float | None, delay_s: float) -> None:
    """Raise CarParkError for an ignition threshold or delay out of range."""
    if not (math.isfinite(delay_s) and delay_s >= 0):
        raise CarParkError(f"{name}: ignition_delay_s must be 0 or more.")
    if heat_flux_kw_m2 is None:
        if delay_s:
            raise CarParkError(
                f"{name}: ignition_delay_s needs ignition_heat_flux_kw_m2; for a "
                "fixed ignition time use ignition_time_s."
            )
        return
    if not (math.isfinite(heat_flux_kw_m2) and 0 < heat_flux_kw_m2 <= MAX_FLUX_KW_M2):
        raise CarParkError(
            f"{name}: ignition_heat_flux_kw_m2 must be between 0 and "
            f"{MAX_FLUX_KW_M2:g} kW/m2."
        )


def check_jet_fans(
    fans: list[JetFan],
    room: tuple[float, float, float],
    sensors: set[str],
    taken_ids: set[str],
) -> None:
    """Raise CarParkError for values out of range, bad references or IDs."""
    ids = [fan.id for fan in fans]
    if len(set(ids)) != len(ids) or set(ids) & taken_ids:
        raise CarParkError("jet fan IDs must be unique and differ from other IDs.")
    for fan in fans:
        for field, value in (
            ("flow_m3_s", fan.flow_m3_s),
            ("section_m", fan.section_m),
            ("length_m", fan.length_m),
        ):
            if not (math.isfinite(value) and value > 0):
                raise CarParkError(f"{fan.id}: {field} must be positive.")
        if not (math.isfinite(fan.ramp_time_s) and fan.ramp_time_s >= 0):
            raise CarParkError(f"{fan.id}: ramp_time_s must be 0 or more.")
        if not all(
            0 < value < extent
            for value, extent in zip((fan.x, fan.y, fan.z), room, strict=True)
        ):
            raise CarParkError(f"{fan.id} is outside the room.")
        _check_trigger(fan, sensors)


def _check_trigger(fan: JetFan, sensors: set[str]) -> None:
    if fan.activation_time_s is not None and fan.detector_id is not None:
        raise CarParkError(
            f"{fan.id}: give activation_time_s or detector_id, not both."
        )
    if fan.activation_time_s is not None and not (
        math.isfinite(fan.activation_time_s) and fan.activation_time_s >= 0
    ):
        raise CarParkError(f"{fan.id}: activation_time_s must be 0 or more.")
    if fan.detector_id is not None and fan.detector_id not in sensors:
        raise CarParkError(
            f"{fan.id}: detector_id '{fan.detector_id}' is not a smoke detector or "
            "sprinkler of the case."
        )


def jet_fan_box(fan: JetFan) -> Box:
    """Nominal block of a jet fan, before snapping to the grid."""
    half_section = fan.section_m / 2
    half_length = fan.length_m / 2
    along_x = fan.direction in ("+x", "-x")
    half_x = half_length if along_x else half_section
    half_y = half_section if along_x else half_length
    return (
        fan.x - half_x,
        fan.x + half_x,
        fan.y - half_y,
        fan.y + half_y,
        fan.z - half_section,
        fan.z + half_section,
    )


def jet_fan_lines(fan: JetFan, box: Box) -> list[str]:
    """Inlet and outlet surfaces, the block, its two end vents and the start device."""
    name = format_value(fan.id)
    inlet = format_value(f"{fan.id}_IN")
    outlet = format_value(f"{fan.id}_OUT")
    ramp = f"TAU_V={_number(fan.ramp_time_s)}"
    lines = [
        f"&SURF ID={inlet}, VOLUME_FLOW={_number(fan.flow_m3_s)}, {ramp}, "
        "COLOR='GRAY' /",
        f"&SURF ID={outlet}, VOLUME_FLOW={_number(-fan.flow_m3_s)}, {ramp}, "
        "COLOR='BLUE' /",
        f"&OBST ID={name}, XB={_box(box)}, SURF_ID='INERT' /",
    ]
    trigger = ""
    if fan.activation_time_s is not None:
        start = format_value(f"{fan.id}_START")
        lines.append(
            f"&DEVC ID={start}, QUANTITY='TIME', "
            f"XYZ={_number(fan.x)},{_number(fan.y)},{_number(box[5])}, "
            f"SETPOINT={_number(fan.activation_time_s)} /"
        )
        trigger = f", DEVC_ID={start}"
    elif fan.detector_id is not None:
        trigger = f", DEVC_ID={format_value(fan.detector_id)}"
    upstream, downstream = _end_faces(fan.direction, box)
    lines += [
        f"&VENT XB={_box(upstream)}, SURF_ID={inlet}{trigger} /",
        f"&VENT XB={_box(downstream)}, SURF_ID={outlet}{trigger} /",
    ]
    return lines


def outlet_velocity_m_s(fan: JetFan, box: Box) -> float:
    """Mean velocity at the outlet of the snapped block."""
    along_x = fan.direction in ("+x", "-x")
    width = box[3] - box[2] if along_x else box[1] - box[0]
    return fan.flow_m3_s / (width * (box[5] - box[4]))


def _end_faces(direction: Direction, box: Box) -> tuple[Box, Box]:
    x0, x1, y0, y1, z0, z1 = box
    low_x, high_x = (x0, x0, y0, y1, z0, z1), (x1, x1, y0, y1, z0, z1)
    low_y, high_y = (x0, x1, y0, y0, z0, z1), (x0, x1, y1, y1, z0, z1)
    return {
        "+x": (low_x, high_x),
        "-x": (high_x, low_x),
        "+y": (low_y, high_y),
        "-y": (high_y, low_y),
    }[direction]


def exposed_faces(
    box: Box, room: tuple[float, float, float], others: list[Box]
) -> list[tuple[str, tuple[float, float, float], int]]:
    """(name, centre, IOR) of the faces of a vehicle block open to the gas."""
    x0, x1, y0, y1, _, z1 = box
    centre_x, centre_y, centre_z = (x0 + x1) / 2, (y0 + y1) / 2, z1 / 2
    faces = [
        ("TOP", (centre_x, centre_y, z1), 3),
        ("XMIN", (x0, centre_y, centre_z), -1),
        ("XMAX", (x1, centre_y, centre_z), 1),
        ("YMIN", (centre_x, y0, centre_z), -2),
        ("YMAX", (centre_x, y1, centre_z), 2),
    ]
    return [
        face
        for face in faces
        if not _on_room_boundary(face[1], face[2], room)
        and not any(_inside_closed(face[1], other) for other in others)
    ]


def _on_room_boundary(
    point: tuple[float, float, float], ior: int, room: tuple[float, float, float]
) -> bool:
    axis = abs(ior) - 1
    return point[axis] <= 1e-9 or point[axis] >= room[axis] - 1e-9


def _inside_closed(point: tuple[float, float, float], box: Box) -> bool:
    return all(
        box[2 * axis] - 1e-9 <= point[axis] <= box[2 * axis + 1] + 1e-9
        for axis in range(3)
    )


def ignition_lines(
    vehicle_id: str,
    faces: list[tuple[str, tuple[float, float, float], int]],
    heat_flux_kw_m2: float,
    delay_s: float,
) -> tuple[list[str], str]:
    """Flux devices, the ANY control and the optional delay; returns the trigger ID."""
    lines: list[str] = []
    device_ids: list[str] = []
    for face, (x, y, z), ior in faces:
        device = f"{vehicle_id}_FLUX_{face}"
        device_ids.append(format_value(device))
        lines.append(
            f"&DEVC ID={format_value(device)}, QUANTITY='GAUGE HEAT FLUX', "
            f"XYZ={_number(x)},{_number(y)},{_number(z)}, IOR={ior}, "
            f"SETPOINT={_number(heat_flux_kw_m2)} /"
        )
    trigger = f"{vehicle_id}_IGNITION"
    flux = f"{vehicle_id}_FLUX" if delay_s else trigger
    lines.append(
        f"&CTRL ID={format_value(flux)}, FUNCTION_TYPE='ANY', "
        f"INPUT_ID={','.join(device_ids)} /"
    )
    if delay_s:
        lines.append(
            f"&CTRL ID={format_value(trigger)}, FUNCTION_TYPE='TIME_DELAY', "
            f"INPUT_ID={format_value(flux)}, DELAY={_number(delay_s)} /"
        )
    return lines, trigger


def _box(box: Box) -> str:
    return ",".join(_number(value) for value in box)


def _number(value: float) -> str:
    return f"{round(value, 4):g}"
