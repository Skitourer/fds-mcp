"""Fire protection for fds_build_case: smoke detectors, sprinklers, mechanical vents.

Each item becomes FDS records (FDS 6.11.2 User Guide, "Devices", "Sprinklers",
"Fans"). Defaults are FDS defaults (``Source/read.f90``, SET_PROP_DEFAULTS and
``cons.f90``) or cited values; inputs with no safe default (sprinkler flow rate, drop
size and speed) are required. Every default is a field the user can change (ADR 0025).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from .inputedit import format_value

Face = Literal["ceiling", "x_min", "x_max", "y_min", "y_max"]
VentKind = Literal["extraction", "supply"]
Box = tuple[float, float, float, float, float, float]

# FDS defaults of a smoke detector PROP (Source/read.f90, SET_PROP_DEFAULTS):
# activation at 3.24 %/m, Heskestad length scale 1.8 m.
DEFAULT_OBSCURATION_PCT_M = 3.24
DEFAULT_DETECTOR_LENGTH_M = 1.8
# Sprinkler link: 68 °C is the usual rating of standard glass bulbs (red bulb, EN
# 12259-1 / NFPA 13 "ordinary" class); RTI 50 (m.s)^0.5 is the upper bound of quick
# response sprinklers (EN 12259-1, NFPA 13). Spray angles 60-75° are FDS defaults.
DEFAULT_ACTIVATION_C = 68.0
DEFAULT_RTI = 50.0
DEFAULT_SPRAY_ANGLES_DEG = (60.0, 75.0)
# FDS default ramp-up time of a vent flow, TAU_V (Source/cons.f90, TAU_DEFAULT).
DEFAULT_RAMP_S = 1.0
WATER_PART = "WATER_DROPS"

ASSUMPTIONS: tuple[str, ...] = (
    "Smoke detectors use the FDS chamber obscuration model (QUANTITY='CHAMBER "
    "OBSCURATION') with the given LENGTH and ACTIVATION_OBSCURATION (FDS defaults "
    "1.8 m and 3.24 %/m).",
    "Sprinklers use the FDS link temperature model (RTI, C_FACTOR=0, given "
    "activation temperature) and spray water drops of one given diameter at the "
    "given flow rate and speed; each sprinkler has its own PROP.",
    "Mechanical vents blow or extract the given volume flow over the snapped vent "
    "area (VOLUME_FLOW, positive out of the room), reaching it with the FDS tanh "
    "ramp TAU_V, from time 0, a given time (DEVC QUANTITY='TIME') or a detector's "
    "activation (VENT DEVC_ID).",
)


class ProtectionError(ValueError):
    """Raised when a detector, sprinkler or vent is not valid; says what to change."""


@dataclass(frozen=True)
class SmokeDetector:
    """A spot smoke detector, usually just below the ceiling."""

    id: str
    x: float
    y: float
    z: float
    activation_obscuration_pct_m: float = DEFAULT_OBSCURATION_PCT_M
    length_m: float = DEFAULT_DETECTOR_LENGTH_M


@dataclass(frozen=True)
class Sprinkler:
    """A sprinkler head with its water spray."""

    id: str
    x: float
    y: float
    z: float
    flow_rate_l_min: float
    drop_diameter_um: float
    drop_speed_m_s: float
    activation_temperature_c: float = DEFAULT_ACTIVATION_C
    rti: float = DEFAULT_RTI
    spray_angle_min_deg: float = DEFAULT_SPRAY_ANGLES_DEG[0]
    spray_angle_max_deg: float = DEFAULT_SPRAY_ANGLES_DEG[1]


@dataclass(frozen=True)
class MechanicalVent:
    """A smoke extraction or air supply vent on the ceiling or a wall.

    On the ceiling, ``start``/``end`` run along x and ``low``/``high`` along y; on
    a wall, ``start``/``end`` run along it and ``low``/``high`` are heights.
    """

    id: str
    kind: VentKind
    face: Face
    start: float
    end: float
    low: float
    high: float
    flow_m3_s: float
    activation_time_s: float | None = None
    detector_id: str | None = None
    ramp_time_s: float = DEFAULT_RAMP_S


def check_protection(
    detectors: list[SmokeDetector],
    sprinklers: list[Sprinkler],
    vents: list[MechanicalVent],
    room: tuple[float, float, float],
    taken_ids: set[str],
) -> None:
    """Raise ProtectionError for values out of range, bad positions or IDs."""
    ids = [item.id for item in (*detectors, *sprinklers, *vents)]
    if len(set(ids)) != len(ids) or set(ids) & taken_ids:
        raise ProtectionError(
            "detector, sprinkler and vent IDs must be unique and differ from devices."
        )
    for item in (*detectors, *sprinklers):
        if not _inside((item.x, item.y, item.z), room):
            raise ProtectionError(f"{item.id} is outside the room.")
    for detector in detectors:
        _positive(
            detector.id,
            "activation_obscuration_pct_m",
            detector.activation_obscuration_pct_m,
        )
        _positive(detector.id, "length_m", detector.length_m)
    for sprinkler in sprinklers:
        _check_sprinkler(sprinkler)
    sensors = {item.id for item in (*detectors, *sprinklers)}
    for vent in vents:
        _check_vent(vent, room, sensors)


def _positive(name: str, field: str, value: float) -> None:
    if not (math.isfinite(value) and value > 0):
        raise ProtectionError(f"{name}: {field} must be positive.")


def _check_sprinkler(sprinkler: Sprinkler) -> None:
    for field, value in (
        ("flow_rate_l_min", sprinkler.flow_rate_l_min),
        ("drop_diameter_um", sprinkler.drop_diameter_um),
        ("drop_speed_m_s", sprinkler.drop_speed_m_s),
        ("rti", sprinkler.rti),
    ):
        _positive(sprinkler.id, field, value)
    if not 30 <= sprinkler.activation_temperature_c <= 350:
        raise ProtectionError(
            f"{sprinkler.id}: activation_temperature_c must be between 30 and 350."
        )
    if not 0 <= sprinkler.spray_angle_min_deg < sprinkler.spray_angle_max_deg <= 180:
        raise ProtectionError(
            f"{sprinkler.id}: spray angles must satisfy 0 <= min < max <= 180."
        )


def _check_vent(
    vent: MechanicalVent, room: tuple[float, float, float], sensors: set[str]
) -> None:
    _positive(vent.id, "flow_m3_s", vent.flow_m3_s)
    if not (math.isfinite(vent.ramp_time_s) and vent.ramp_time_s >= 0):
        raise ProtectionError(f"{vent.id}: ramp_time_s must be 0 or more.")
    length, width, height = room
    along, across = {
        "ceiling": (length, width),
        "x_min": (width, height),
        "x_max": (width, height),
        "y_min": (length, height),
        "y_max": (length, height),
    }[vent.face]
    if not (
        0 <= vent.start < vent.end <= along and 0 <= vent.low < vent.high <= across
    ):
        raise ProtectionError(
            f"{vent.id}: start < end must lie within 0 and {along:g} m and "
            f"low < high within 0 and {across:g} m on the {vent.face}."
        )
    if vent.activation_time_s is not None and vent.detector_id is not None:
        raise ProtectionError(
            f"{vent.id}: give activation_time_s or detector_id, not both."
        )
    if vent.activation_time_s is not None and not (
        math.isfinite(vent.activation_time_s) and vent.activation_time_s >= 0
    ):
        raise ProtectionError(f"{vent.id}: activation_time_s must be 0 or more.")
    if vent.detector_id is not None and vent.detector_id not in sensors:
        raise ProtectionError(
            f"{vent.id}: detector_id '{vent.detector_id}' is not a smoke detector or "
            "sprinkler of the case."
        )


def _inside(
    point: tuple[float, float, float], room: tuple[float, float, float]
) -> bool:
    return all(0 <= value <= extent for value, extent in zip(point, room, strict=True))


def vent_box(vent: MechanicalVent, room: tuple[float, float, float]) -> Box:
    """XB of a vent on its face of the room."""
    length, width, height = room
    if vent.face == "ceiling":
        return (vent.start, vent.end, vent.low, vent.high, height, height)
    plane = {"x_min": 0.0, "x_max": length, "y_min": 0.0, "y_max": width}[vent.face]
    if vent.face in ("x_min", "x_max"):
        return (plane, plane, vent.start, vent.end, vent.low, vent.high)
    return (vent.start, vent.end, plane, plane, vent.low, vent.high)


def detector_lines(detectors: list[SmokeDetector]) -> list[str]:
    """One PROP per detector setting, and one DEVC per detector."""
    lines: list[str] = []
    for detector in detectors:
        prop = f"{detector.id}_PROP"
        lines += [
            f"&PROP ID={format_value(prop)}, QUANTITY='CHAMBER OBSCURATION', "
            f"LENGTH={_number(detector.length_m)}, "
            f"ACTIVATION_OBSCURATION={_number(detector.activation_obscuration_pct_m)} /",
            f"&DEVC ID={format_value(detector.id)}, PROP_ID={format_value(prop)}, "
            f"XYZ={_point(detector.x, detector.y, detector.z)} /",
        ]
    return lines


def sprinkler_lines(sprinklers: list[Sprinkler]) -> list[str]:
    """Water vapour species, one drop class per diameter, PROP and DEVC per head."""
    if not sprinklers:
        return []
    lines = ["&SPEC ID='WATER VAPOR' /"]
    diameters = sorted({item.drop_diameter_um for item in sprinklers})
    parts = {
        diameter: WATER_PART if len(diameters) == 1 else f"{WATER_PART}_{index}"
        for index, diameter in enumerate(diameters, 1)
    }
    lines += [
        f"&PART ID='{name}', SPEC_ID='WATER VAPOR', DIAMETER={_number(diameter)}, "
        "SAMPLING_FACTOR=1 /"
        for diameter, name in parts.items()
    ]
    for sprinkler in sprinklers:
        prop = f"{sprinkler.id}_PROP"
        lines += [
            f"&PROP ID={format_value(prop)}, QUANTITY='SPRINKLER LINK TEMPERATURE', "
            f"ACTIVATION_TEMPERATURE={_number(sprinkler.activation_temperature_c)}, "
            f"RTI={_number(sprinkler.rti)}, C_FACTOR=0, "
            f"FLOW_RATE={_number(sprinkler.flow_rate_l_min)}, "
            f"PART_ID='{parts[sprinkler.drop_diameter_um]}', "
            f"PARTICLE_VELOCITY={_number(sprinkler.drop_speed_m_s)}, "
            f"SPRAY_ANGLE={_number(sprinkler.spray_angle_min_deg)},"
            f"{_number(sprinkler.spray_angle_max_deg)} /",
            f"&DEVC ID={format_value(sprinkler.id)}, PROP_ID={format_value(prop)}, "
            f"XYZ={_point(sprinkler.x, sprinkler.y, sprinkler.z)} /",
        ]
    return lines


def vent_lines(vent: MechanicalVent, box: Box) -> list[str]:
    """SURF with VOLUME_FLOW, the VENT, and the TIME device that starts it if any."""
    flow = vent.flow_m3_s if vent.kind == "extraction" else -vent.flow_m3_s
    name = format_value(vent.id)
    color = "GRAY" if vent.kind == "extraction" else "BLUE"
    lines = [
        f"&SURF ID={name}, VOLUME_FLOW={_number(flow)}, "
        f"TAU_V={_number(vent.ramp_time_s)}, COLOR='{color}' /"
    ]
    trigger = ""
    if vent.activation_time_s is not None:
        start = format_value(f"{vent.id}_START")
        centre = _point(
            (box[0] + box[1]) / 2, (box[2] + box[3]) / 2, (box[4] + box[5]) / 2
        )
        lines.append(
            f"&DEVC ID={start}, QUANTITY='TIME', XYZ={centre}, "
            f"SETPOINT={_number(vent.activation_time_s)} /"
        )
        trigger = f", DEVC_ID={start}"
    elif vent.detector_id is not None:
        trigger = f", DEVC_ID={format_value(vent.detector_id)}"
    lines.append(
        f"&VENT ID={name}, XB={','.join(_number(value) for value in box)}, "
        f"SURF_ID={name}{trigger} /"
    )
    return lines


def _point(x: float, y: float, z: float) -> str:
    return f"{_number(x)},{_number(y)},{_number(z)}"


def _number(value: float) -> str:
    return f"{round(value, 4):g}"
