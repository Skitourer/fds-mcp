"""Open-air domains for fds_build_case: wind (&WIND), open boundaries, domain size check.

An outdoor domain is open on every side but the ground. Wind is written as FDS reads
it (FDS 6.11.2 ``Source/read.f90``, READ_WIND): ``DIRECTION`` is where the wind comes
from in degrees (270, the FDS default, is a westerly wind blowing towards +x), so
U0 = -SPEED sin(DIRECTION) and V0 = -SPEED cos(DIRECTION); ``L = 0`` gives a uniform
wind, any other Obukhov length ``L`` a Monin-Obukhov profile with roughness ``Z_0``
and ``SPEED`` at height ``Z_REF``.

The domain check compares, on each side of every fire, the room left to the domain
boundary with a multiple of the flame height (Heskestad, SFPE Handbook of Fire
Protection Engineering, "Fire Plumes, Flame Height, and Air Entrainment"). The
multiples are not from a standard: they are adjustable project defaults (ADR 0023),
returned with the result.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

Profile = Literal["uniform", "atmospheric"]
Side = Literal["x_min", "x_max", "y_min", "y_max"]
Role = Literal["upwind", "lateral", "downwind"]
SIDE_NORMALS: dict[Side, tuple[float, float]] = {
    "x_min": (-1.0, 0.0),
    "x_max": (1.0, 0.0),
    "y_min": (0.0, -1.0),
    "y_max": (0.0, 1.0),
}
# Neutral atmosphere: |L| so large that the stability corrections vanish.
NEUTRAL_OBUKHOV_LENGTH_M = 1e5
MAX_WIND_SPEED_M_S = 50.0


class OutdoorError(ValueError):
    """Raised when the wind or the margins are not valid; says what to change."""


@dataclass(frozen=True)
class Wind:
    """Ambient wind: speed, the direction it comes from, and its vertical profile."""

    speed_m_s: float
    direction_deg: float = 270.0
    profile: Profile = "uniform"
    reference_height_m: float = 10.0
    roughness_m: float = 0.03
    obukhov_length_m: float = NEUTRAL_OBUKHOV_LENGTH_M


@dataclass(frozen=True)
class DomainMargins:
    """Room to leave around each fire, in flame heights, and the side classification."""

    upwind: float = 1.0
    lateral: float = 2.0
    downwind: float = 5.0
    height: float = 3.0
    downwind_angle_deg: float = 60.0


@dataclass(frozen=True)
class FireSource:
    """A burning footprint on the ground: XB in plan and peak HRR in kW."""

    name: str
    box: tuple[float, float, float, float]
    peak_hrr_kw: float


ASSUMPTIONS: tuple[str, ...] = (
    "Outdoor domain: every boundary but the ground is OPEN (&VENT DB=..., "
    "SURF_ID='OPEN'); the ground is inert.",
    "Wind DIRECTION is where the wind comes from (FDS convention): 270 blows "
    "towards +x, 180 towards +y.",
    "Uniform profile: L=0, the same speed at every height. Atmospheric profile: "
    "Monin-Obukhov with the given roughness Z_0, SPEED at Z_REF and Obukhov length "
    "L (1e5 m by default: neutral).",
    "Flame height (Heskestad): 0.235 Q^(2/5) - 1.02 D, Q the peak HRR in kW, D the "
    "diameter of a circle with the fire's footprint area; at least D. Wind tilts "
    "flames, which this does not account for.",
    "A side faces downwind (or upwind) when its outward normal is within "
    "downwind_angle_deg of the direction the wind blows to (or comes from); other "
    "sides are lateral, every side is lateral without wind.",
    "Suggested room on each side: margin x flame height from the fire's footprint, "
    "and a domain height of `height` x flame height; the multiples are project "
    "defaults, not from a standard: set those of your study.",
)


def check_wind(wind: Wind) -> None:
    """Raise OutdoorError if a wind field is out of range."""
    if not (math.isfinite(wind.speed_m_s) and 0 < wind.speed_m_s <= MAX_WIND_SPEED_M_S):
        raise OutdoorError(
            f"wind speed_m_s must be between 0 and {MAX_WIND_SPEED_M_S:g} m/s."
        )
    if not (math.isfinite(wind.direction_deg) and 0 <= wind.direction_deg < 360):
        raise OutdoorError("wind direction_deg must be from 0 to 360 (excluded).")
    if wind.profile == "atmospheric":
        if not (math.isfinite(wind.reference_height_m) and wind.reference_height_m > 0):
            raise OutdoorError("wind reference_height_m must be positive.")
        if not (math.isfinite(wind.roughness_m) and 0 < wind.roughness_m < 10):
            raise OutdoorError("wind roughness_m must be between 0 and 10 m.")
        if not math.isfinite(wind.obukhov_length_m) or wind.obukhov_length_m == 0:
            raise OutdoorError(
                "wind obukhov_length_m must be non-zero: negative for an unstable "
                "atmosphere, positive for a stable one, very large for neutral."
            )


def check_margins(margins: DomainMargins) -> None:
    """Raise OutdoorError if a margin is negative or the angle out of range."""
    values = (margins.upwind, margins.lateral, margins.downwind, margins.height)
    if not all(math.isfinite(value) and value >= 0 for value in values):
        raise OutdoorError("domain margins must be 0 or more flame heights.")
    if not 0 < margins.downwind_angle_deg < 90:
        raise OutdoorError("downwind_angle_deg must be between 0 and 90.")


def wind_line(wind: Wind) -> str:
    """The &WIND record of a wind."""
    text = f"&WIND SPEED={_number(wind.speed_m_s)}, DIRECTION={_number(wind.direction_deg)}"
    if wind.profile == "atmospheric":
        text += (
            f", L={_number(wind.obukhov_length_m)}, Z_0={_number(wind.roughness_m)}, "
            f"Z_REF={_number(wind.reference_height_m)}"
        )
    return text + " /"


def boundary_lines() -> list[str]:
    """Open vents on every domain boundary but the ground."""
    return [
        f"&VENT DB='{side}', SURF_ID='OPEN' /"
        for side in ("XMIN", "XMAX", "YMIN", "YMAX", "ZMAX")
    ]


def flame_height(peak_hrr_kw: float, area_m2: float) -> float:
    """Heskestad flame height in m, at least the equivalent fire diameter."""
    diameter = math.sqrt(4.0 * area_m2 / math.pi)
    return max(0.235 * peak_hrr_kw**0.4 - 1.02 * diameter, diameter)


def blow_vector(wind: Wind) -> tuple[float, float]:
    """Unit vector of the direction the wind blows to (FDS U0, V0 over SPEED)."""
    angle = math.radians(wind.direction_deg)
    return -math.sin(angle), -math.cos(angle)


def side_roles(wind: Wind | None, margins: DomainMargins) -> dict[Side, Role]:
    """Whether each side of the domain is upwind, lateral or downwind."""
    if wind is None:
        return dict.fromkeys(SIDE_NORMALS, "lateral")
    blow = blow_vector(wind)
    limit = math.cos(math.radians(margins.downwind_angle_deg))
    roles: dict[Side, Role] = {}
    for side, normal in SIDE_NORMALS.items():
        alignment = blow[0] * normal[0] + blow[1] * normal[1]
        roles[side] = (
            "downwind"
            if alignment >= limit - 1e-9
            else "upwind"
            if alignment <= -limit + 1e-9
            else "lateral"
        )
    return roles


def check_domain(
    room: tuple[float, float, float],
    sources: list[FireSource],
    wind: Wind | None,
    margins: DomainMargins,
) -> dict[str, object]:
    """Room left around the fires against the margins, and a suggested domain."""
    roles = side_roles(wind, margins)
    factors: dict[Role, float] = {
        "upwind": margins.upwind,
        "lateral": margins.lateral,
        "downwind": margins.downwind,
    }
    heights = {
        source.name: flame_height(source.peak_hrr_kw, _area(source.box))
        for source in sources
    }
    sides: list[dict[str, object]] = []
    shortfalls: dict[Side, float] = {}
    for side, role in roles.items():
        worst: tuple[float, float, str] | None = None
        for source in sources:
            available = _distance(side, source.box, room)
            needed = factors[role] * heights[source.name]
            if worst is None or needed - available > worst[1] - worst[0]:
                worst = (available, needed, source.name)
        if worst is None:
            continue
        available, needed, name = worst
        shortfalls[side] = max(0.0, needed - available)
        sides.append(
            {
                "side": side,
                "role": role,
                "fire": name,
                "available_m": round(available, 2),
                "needed_m": round(needed, 2),
            }
        )
    needed_height = margins.height * max(heights.values(), default=0.0)
    shortfalls = {side: _round_up(value) for side, value in shortfalls.items()}
    suggested = (
        room[0] + shortfalls.get("x_min", 0.0) + shortfalls.get("x_max", 0.0),
        room[1] + shortfalls.get("y_min", 0.0) + shortfalls.get("y_max", 0.0),
        max(room[2], _round_up(needed_height)),
    )
    shift = (shortfalls.get("x_min", 0.0), shortfalls.get("y_min", 0.0))
    large_enough = suggested == room
    return {
        "large_enough": large_enough,
        "flame_heights_m": {name: round(value, 2) for name, value in heights.items()},
        "sides": sides,
        "needed_height_m": round(needed_height, 2),
        "suggested_room": [round(value, 2) for value in suggested],
        "suggested_shift": [round(value, 2) for value in shift],
        "margins": {
            "upwind": margins.upwind,
            "lateral": margins.lateral,
            "downwind": margins.downwind,
            "height": margins.height,
            "downwind_angle_deg": margins.downwind_angle_deg,
        },
        "message": _message(large_enough, suggested, shift),
    }


def _message(
    large_enough: bool,
    suggested: tuple[float, float, float],
    shift: tuple[float, float],
) -> str:
    if large_enough:
        return "the domain leaves the suggested room around every fire."
    text = (
        "the domain is small for the plume and smoke: suggested room "
        f"[{_number(suggested[0])}, {_number(suggested[1])}, {_number(suggested[2])}] m"
    )
    if any(value > 0 for value in shift):
        text += (
            f", with every item moved by +{_number(shift[0])} m in x and "
            f"+{_number(shift[1])} m in y"
        )
    return text + " (see domain_check; margins can be changed)."


def _round_up(value: float) -> float:
    """Up to the next 0.1 m, so a suggested size is never short."""
    return math.ceil(round(value * 10.0, 6)) / 10.0


def _area(box: tuple[float, float, float, float]) -> float:
    return (box[1] - box[0]) * (box[3] - box[2])


def _distance(
    side: Side, box: tuple[float, float, float, float], room: tuple[float, float, float]
) -> float:
    return {
        "x_min": box[0],
        "x_max": room[0] - box[1],
        "y_min": box[2],
        "y_max": room[1] - box[3],
    }[side]


def _number(value: float) -> str:
    return f"{round(value, 4):g}"
