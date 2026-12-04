"""Build a complete FDS input file for a rectangular room fire from a structured description.

The client fills a few typed fields; the server turns them into a consistent file:
meshes aligned on the room with cell counts made of the factors 2, 3 and 5 (the FDS
pressure solver is fastest for such counts, FDS User Guide, "Mesh Resolution"), a
square burner snapped to the grid so its area, hence its HRR, is exact, and a t²
growth given by its standard coefficient. Engineering choices with no safe default
(fuel yields) are required fields.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Literal

from .inputedit import format_value

Wall = Literal["x_min", "x_max", "y_min", "y_max"]
Axis = Literal["x", "y", "z"]
Growth = Literal["steady", "slow", "medium", "fast", "ultrafast"]
# Fuels FDS 6.11.2 accepts in &REAC FUEL without a &SPEC (each run with FDS 6.11.2;
# see test_fds_live.py), plus POLYURETHANE, which FDS does not predefine.
Fuel = Literal[
    "PROPANE",
    "METHANE",
    "ETHYLENE",
    "N-HEPTANE",
    "N-HEXANE",
    "ETHANOL",
    "ACETONE",
    "BENZENE",
    "TOLUENE",
    "POLYURETHANE",
]
# Defined as in the FDS 6.11.2 verification case Fires/couch.fds.
DEFINED_FUELS: dict[str, tuple[str, float]] = {
    "POLYURETHANE": ("C6.3H7.1N1.0O2.1", 22700.0),
}
Quantity = Literal["TEMPERATURE", "VISIBILITY", "EXTINCTION COEFFICIENT", "VELOCITY"]

# t² fire growth coefficients in kW/s² (time to reach 1055 kW: 600, 300, 150, 75 s),
# NFPA 92 and SFPE Handbook.
GROWTH_COEFFICIENTS: dict[Growth, float] = {
    "steady": 0.0,
    "slow": 0.00293,
    "medium": 0.01172,
    "fast": 0.0469,
    "ultrafast": 0.1876,
}
MAX_MESHES = 64
MAX_CELLS = 20_000_000
MAX_ITEMS = 100


class CaseError(ValueError):
    """Raised when the description cannot give a consistent input file."""


@dataclass(frozen=True)
class Opening:
    """Opening to the outside in one wall, e.g. a door: horizontal span and heights."""

    wall: Wall
    start: float
    end: float
    bottom: float
    top: float


@dataclass(frozen=True)
class Fire:
    """Square burner on the floor, centred on (x, y)."""

    x: float
    y: float
    side: float
    hrr_kw: float
    growth: Growth = "steady"


@dataclass(frozen=True)
class Device:
    """Point measurement."""

    id: str
    quantity: Quantity
    x: float
    y: float
    z: float


@dataclass(frozen=True)
class Slice:
    """Plane output across the room."""

    quantity: Quantity
    axis: Axis
    position: float


@dataclass(frozen=True)
class RoomCase:
    """Everything the builder needs; lengths in m, HRR in kW, times in s."""

    chid: str
    title: str
    room: tuple[float, float, float]
    cell_size: float
    fire: Fire
    fuel: Fuel
    soot_yield: float
    co_yield: float
    t_end: float
    meshes: int = 1
    ambient_temperature: float = 20.0
    openings: list[Opening] = field(default_factory=lambda: [])
    devices: list[Device] = field(default_factory=lambda: [])
    slices: list[Slice] = field(default_factory=lambda: [])


@dataclass(frozen=True)
class BuiltCase:
    """The input text and what the builder decided."""

    text: str
    cells: tuple[int, int, int]
    cell_sizes: tuple[float, float, float]
    burner: tuple[float, float, float, float]
    hrrpua: float
    growth_time_s: float | None
    notes: list[str]


def smooth_count(target: float) -> int:
    """Nearest whole number >= 1 whose only prime factors are 2, 3 and 5."""
    start = max(1, round(target))
    for distance in range(start + 1):
        for candidate in (start - distance, start + distance):
            if candidate >= 1 and _is_smooth(candidate):
                return candidate
    return 1  # pragma: no cover - 1 is smooth, reached at the latest


def _is_smooth(number: int) -> bool:
    for factor in (2, 3, 5):
        while number % factor == 0:
            number //= factor
    return number == 1


def build_room_case(case: RoomCase) -> BuiltCase:
    """Input text of the case, or CaseError naming the field to fix."""
    _check(case)
    length, width, height = case.room
    per_mesh = smooth_count(length / case.cell_size / case.meshes)
    cells = (
        per_mesh * case.meshes,
        smooth_count(width / case.cell_size),
        smooth_count(height / case.cell_size),
    )
    if math.prod(cells) > MAX_CELLS:
        raise CaseError(
            f"{math.prod(cells)} cells, more than {MAX_CELLS}: increase cell_size."
        )
    sizes = (length / cells[0], width / cells[1], height / cells[2])
    notes: list[str] = []
    burner = _burner(case, sizes, notes)
    openings = [_snapped_opening(item, sizes, notes) for item in case.openings]
    area = (burner[1] - burner[0]) * (burner[3] - burner[2])
    hrrpua = case.fire.hrr_kw / area
    coefficient = GROWTH_COEFFICIENTS[case.fire.growth]
    growth_time = math.sqrt(case.fire.hrr_kw / coefficient) if coefficient else None
    lines = [
        f"&HEAD CHID={format_value(case.chid)}, TITLE={format_value(case.title)} /",
        *_meshes(case, per_mesh, cells),
        f"&TIME T_END={_number(case.t_end)} /",
        f"&MISC TMPA={_number(case.ambient_temperature)} /",
        "",
        *_reaction(case),
        _burner_surface(hrrpua, growth_time),
        f"&VENT XB={_box(*burner, 0.0, 0.0)}, SURF_ID='BURNER' /",
        *(_opening(opening, case.room) for opening in openings),
        "",
        *(_device(device) for device in case.devices),
        *(_slice(item) for item in case.slices),
        "",
        "&TAIL /",
    ]
    return BuiltCase(
        "\n".join(lines) + "\n", cells, sizes, burner, hrrpua, growth_time, notes
    )


def _check(case: RoomCase) -> None:
    length, width, _ = case.room
    numbers = [*case.room, case.cell_size, case.t_end, case.fire.hrr_kw]
    if not all(math.isfinite(value) and value > 0 for value in numbers):
        raise CaseError(
            "room dimensions, cell_size, t_end and the fire HRR must be positive."
        )
    if case.cell_size > min(case.room):
        raise CaseError("cell_size is larger than the room: reduce it.")
    if not 1 <= case.meshes <= MAX_MESHES:
        raise CaseError(f"meshes must be between 1 and {MAX_MESHES}.")
    for name, value in (("soot_yield", case.soot_yield), ("co_yield", case.co_yield)):
        if not 0 <= value <= 1:
            raise CaseError(f"{name} must be between 0 and 1 (kg per kg of fuel).")
    if max(len(case.openings), len(case.devices), len(case.slices)) > MAX_ITEMS:
        raise CaseError(f"at most {MAX_ITEMS} openings, devices and slices each.")
    fire = case.fire
    if not (0 < fire.x < length and 0 < fire.y < width and fire.side > 0):
        raise CaseError("the fire centre must be inside the room, with side > 0.")
    for opening in case.openings:
        _check_opening(opening, case.room)
    for device in case.devices:
        if not _inside((device.x, device.y, device.z), case.room):
            raise CaseError(f"device {device.id} is outside the room.")
    if len({device.id for device in case.devices}) != len(case.devices):
        raise CaseError("device IDs must be unique.")
    for item in case.slices:
        extent = case.room["xyz".index(item.axis)]
        if not 0 <= item.position <= extent:
            raise CaseError(
                f"slice {item.axis} = {item.position} m is outside the room."
            )


def _check_opening(opening: Opening, room: tuple[float, float, float]) -> None:
    length, width, height = room
    span = width if opening.wall in ("x_min", "x_max") else length
    if not (0 <= opening.start < opening.end <= span):
        raise CaseError(
            f"opening in {opening.wall}: start < end must lie within 0 and {span} m "
            "along the wall."
        )
    if not (0 <= opening.bottom < opening.top <= height):
        raise CaseError(
            f"opening in {opening.wall}: bottom < top must lie within 0 and {height} m."
        )


def _inside(point: tuple[float, float, float], room: tuple[float, ...]) -> bool:
    return all(0 <= value <= extent for value, extent in zip(point, room, strict=True))


def _meshes(case: RoomCase, per_mesh: int, cells: tuple[int, int, int]) -> list[str]:
    length, width, height = case.room
    step = length / case.meshes
    return [
        f"&MESH IJK={per_mesh},{cells[1]},{cells[2]}, "
        f"XB={_box(index * step, (index + 1) * step, 0, width, 0, height)} /"
        for index in range(case.meshes)
    ]


def _burner(
    case: RoomCase, sizes: tuple[float, float, float], notes: list[str]
) -> tuple[float, float, float, float]:
    """Burner edges on grid lines, so FDS needs no area adjustment."""
    fire = case.fire
    edges: list[float] = []
    for centre, size, extent in (
        (fire.x, sizes[0], case.room[0]),
        (fire.y, sizes[1], case.room[1]),
    ):
        count = max(1, round(fire.side / size))
        low = math.floor((centre - count * size / 2) / size + 0.5) * size
        low = min(max(0.0, low), extent - count * size)
        edges += [low, low + count * size]
    sides = (edges[1] - edges[0], edges[3] - edges[2])
    centre = ((edges[0] + edges[1]) / 2, (edges[2] + edges[3]) / 2)
    if (
        any(abs(side - fire.side) > 1e-6 for side in sides)
        or math.dist(centre, (fire.x, fire.y)) > 1e-6
    ):
        notes.append(
            f"burner snapped to the grid: {_number(sides[0])} x {_number(sides[1])} m "
            f"centred on ({_number(centre[0])}, {_number(centre[1])}) instead of "
            f"{_number(fire.side)} m on ({_number(fire.x)}, {_number(fire.y)}); "
            f"HRRPUA set so the HRR stays {_number(fire.hrr_kw)} kW."
        )
    return edges[0], edges[1], edges[2], edges[3]


def _snapped_opening(
    opening: Opening, sizes: tuple[float, float, float], notes: list[str]
) -> Opening:
    """Opening edges on grid lines: FDS would move them there without saying so."""
    along = sizes[1] if opening.wall in ("x_min", "x_max") else sizes[0]
    start, end = _snap_span(opening.start, opening.end, along)
    bottom, top = _snap_span(opening.bottom, opening.top, sizes[2])
    snapped = Opening(opening.wall, start, end, bottom, top)
    if any(
        abs(new - old) > 1e-6
        for new, old in zip(
            (start, end, bottom, top),
            (opening.start, opening.end, opening.bottom, opening.top),
            strict=True,
        )
    ):
        notes.append(
            f"opening in {opening.wall} snapped to the grid: {_number(start)} to "
            f"{_number(end)} m along the wall, {_number(bottom)} to {_number(top)} m "
            "high (FDS moves faces to the nearest grid line)."
        )
    return snapped


def _snap_span(low: float, high: float, size: float) -> tuple[float, float]:
    """Both ends on the nearest grid lines, at least one cell apart."""
    first = math.floor(low / size + 0.5)
    last = max(first + 1, math.floor(high / size + 0.5))
    return first * size, last * size


def _reaction(case: RoomCase) -> list[str]:
    yields = f"SOOT_YIELD={_number(case.soot_yield)}, CO_YIELD={_number(case.co_yield)}"
    fuel = format_value(case.fuel)
    if case.fuel not in DEFINED_FUELS:
        return [f"&REAC FUEL={fuel}, {yields} /"]
    formula, heat_of_combustion = DEFINED_FUELS[case.fuel]
    return [
        f"&SPEC ID={fuel}, FORMULA={format_value(formula)} /",
        f"&REAC FUEL={fuel}, HEAT_OF_COMBUSTION={_number(heat_of_combustion)}, "
        f"{yields} /",
    ]


def _burner_surface(hrrpua: float, growth_time: float | None) -> str:
    ramp = f", TAU_Q={_number(-growth_time)}" if growth_time else ""
    return f"&SURF ID='BURNER', HRRPUA={_number(hrrpua)}{ramp}, COLOR='RED' /"


def _opening(opening: Opening, room: tuple[float, float, float]) -> str:
    length, width, _ = room
    plane = {"x_min": 0.0, "x_max": length, "y_min": 0.0, "y_max": width}[opening.wall]
    if opening.wall in ("x_min", "x_max"):
        box = _box(
            plane, plane, opening.start, opening.end, opening.bottom, opening.top
        )
    else:
        box = _box(
            opening.start, opening.end, plane, plane, opening.bottom, opening.top
        )
    return f"&VENT XB={box}, SURF_ID='OPEN' /"


def _device(device: Device) -> str:
    return (
        f"&DEVC ID={format_value(device.id)}, QUANTITY={format_value(device.quantity)}, "
        f"XYZ={_number(device.x)},{_number(device.y)},{_number(device.z)} /"
    )


def _slice(item: Slice) -> str:
    return (
        f"&SLCF PB{item.axis.upper()}={_number(item.position)}, "
        f"QUANTITY={format_value(item.quantity)} /"
    )


def _box(*values: float) -> str:
    return ",".join(_number(value) for value in values)


def _number(value: float) -> str:
    """Up to 4 decimals, no trailing zeros: enough for metres, kW and seconds."""
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text
