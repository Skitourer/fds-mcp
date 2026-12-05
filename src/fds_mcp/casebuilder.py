"""Build a complete FDS input file for a rectangular room fire from a structured description.

The client fills a few typed fields; the server turns them into a consistent file:
meshes aligned on the room with cell counts made of the factors 2, 3 and 5 (the FDS
pressure solver is fastest for such counts, FDS User Guide, "Mesh Resolution"), a
square burner snapped to the grid so its area, hence its HRR, is exact, and a t²
growth given by its standard coefficient. Engineering choices with no safe default
(fuel yields) are required fields. Vehicles are blocks burning with the reference
car fire curve of :mod:`fds_mcp.vehicles` and release HF (body and battery). An
outdoor case (:mod:`fds_mcp.outdoor`) is open on every side but the ground, with an
optional wind and a check of the room left around the fires.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Literal

from . import carpark as carpark_data
from . import outdoor as outdoor_data
from . import vehicles as vehicle_data
from .carpark import CarParkError, JetFan
from .inputedit import format_value
from .outdoor import DomainMargins, FireSource, OutdoorError, Wind
from .protection import (
    MechanicalVent,
    ProtectionError,
    SmokeDetector,
    Sprinkler,
    check_protection,
    detector_lines,
    sprinkler_lines,
    vent_box,
    vent_lines,
)
from .vehicles import VehicleKind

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
Quantity = Literal[
    "TEMPERATURE",
    "VISIBILITY",
    "EXTINCTION COEFFICIENT",
    "VELOCITY",
    "HYDROGEN FLUORIDE",
]
# Builder quantities written as a species volume fraction (mol/mol).
SPECIES_QUANTITIES: dict[str, str] = {"HYDROGEN FLUORIDE": vehicle_data.HF_SPECIES}
Orientation = Literal["x", "y"]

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
class Vehicle:
    """Passenger car on the floor, centred on (x, y), long side along ``orientation``."""

    kind: VehicleKind
    x: float
    y: float
    orientation: Orientation = "x"
    peak_hrr_kw: float = vehicle_data.REFERENCE_PEAK_KW
    ignition_time_s: float = 0.0
    battery_kwh: float | None = None
    hf_mg_per_wh: float = vehicle_data.DEFAULT_HF_MG_PER_WH
    body_hf_kg: float = vehicle_data.DEFAULT_BODY_HF_KG
    ignition_heat_flux_kw_m2: float | None = None
    ignition_delay_s: float = 0.0


@dataclass(frozen=True)
class PlacedVehicle:
    """A vehicle as written: block snapped to the grid, burner and HF source."""

    id: str
    vehicle: Vehicle
    box: tuple[float, float, float, float, float, float]
    hrrpua: float
    hf_kg: float | None
    hf_mass_flux: float | None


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
    fire: Fire | None
    fuel: Fuel
    soot_yield: float
    co_yield: float
    t_end: float
    meshes: int = 1
    ambient_temperature: float = 20.0
    openings: list[Opening] = field(default_factory=lambda: [])
    devices: list[Device] = field(default_factory=lambda: [])
    slices: list[Slice] = field(default_factory=lambda: [])
    vehicles: list[Vehicle] = field(default_factory=lambda: [])
    outdoor: bool = False
    wind: Wind | None = None
    margins: DomainMargins = field(default_factory=DomainMargins)
    detectors: list[SmokeDetector] = field(default_factory=lambda: [])
    sprinklers: list[Sprinkler] = field(default_factory=lambda: [])
    mechanical_vents: list[MechanicalVent] = field(default_factory=lambda: [])
    jet_fans: list[JetFan] = field(default_factory=lambda: [])


@dataclass(frozen=True)
class BuiltCase:
    """The input text and what the builder decided."""

    text: str
    cells: tuple[int, int, int]
    cell_sizes: tuple[float, float, float]
    burner: tuple[float, float, float, float] | None
    hrrpua: float | None
    growth_time_s: float | None
    notes: list[str]
    vehicles: list[PlacedVehicle] = field(default_factory=lambda: [])
    domain_check: dict[str, object] | None = None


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
    burner_lines: list[str] = []
    burner = hrrpua = growth_time = None
    if case.fire is not None:
        burner = _burner(case.fire, case.room, sizes, notes)
        area = (burner[1] - burner[0]) * (burner[3] - burner[2])
        hrrpua = case.fire.hrr_kw / area
        coefficient = GROWTH_COEFFICIENTS[case.fire.growth]
        growth_time = math.sqrt(case.fire.hrr_kw / coefficient) if coefficient else None
        burner_lines = [
            _burner_surface(hrrpua, growth_time),
            f"&VENT XB={_box(*burner, 0.0, 0.0)}, SURF_ID='BURNER' /",
        ]
    openings = [_snapped_opening(item, sizes, notes) for item in case.openings]
    mechanical = [
        line
        for vent in case.mechanical_vents
        for line in vent_lines(vent, _snapped_vent_box(vent, case.room, sizes, notes))
    ]
    placed = _place_vehicles(case, sizes, burner, notes)
    fans = [
        line
        for fan in case.jet_fans
        for line in carpark_data.jet_fan_lines(
            fan, _snapped_fan_box(fan, case.room, sizes, placed, notes)
        )
    ]
    domain_check = None
    if case.outdoor:
        domain_check = _domain_check(case, burner, placed)
        if not domain_check["large_enough"]:
            notes.append(str(domain_check["message"]))
    lines = [
        f"&HEAD CHID={format_value(case.chid)}, TITLE={format_value(case.title)} /",
        *_meshes(case, per_mesh, cells),
        f"&TIME T_END={_number(case.t_end)} /",
        f"&MISC TMPA={_number(case.ambient_temperature)} /",
        *([outdoor_data.wind_line(case.wind)] if case.wind else []),
        "",
        *_reaction(case),
        *_species(case, placed),
        *burner_lines,
        *(
            line
            for vehicle in placed
            for line in _vehicle_lines(vehicle, case.room, placed)
        ),
        *(_opening(opening, case.room) for opening in openings),
        *(outdoor_data.boundary_lines() if case.outdoor else []),
        *mechanical,
        *fans,
        "",
        *sprinkler_lines(case.sprinklers),
        *detector_lines(case.detectors),
        *(_device(device) for device in case.devices),
        *(_slice(item) for item in case.slices),
        "",
        "&TAIL /",
    ]
    return BuiltCase(
        "\n".join(lines) + "\n",
        cells,
        sizes,
        burner,
        hrrpua,
        growth_time,
        notes,
        placed,
        domain_check,
    )


def _domain_check(
    case: RoomCase,
    burner: tuple[float, float, float, float] | None,
    placed: list[PlacedVehicle],
) -> dict[str, object]:
    sources = [
        FireSource(item.id, item.box[:4], item.vehicle.peak_hrr_kw) for item in placed
    ]
    if burner is not None and case.fire is not None:
        sources.insert(0, FireSource("BURNER", burner, case.fire.hrr_kw))
    return outdoor_data.check_domain(case.room, sources, case.wind, case.margins)


def _check(case: RoomCase) -> None:
    length, width, _ = case.room
    numbers = [*case.room, case.cell_size, case.t_end]
    if case.fire is not None:
        numbers.append(case.fire.hrr_kw)
    if not all(math.isfinite(value) and value > 0 for value in numbers):
        raise CaseError(
            "room dimensions, cell_size, t_end and the fire HRR must be positive."
        )
    if case.fire is None and not case.vehicles:
        raise CaseError("give a fire, vehicles, or both.")
    if case.fire is None and all(
        vehicle.ignition_heat_flux_kw_m2 is not None for vehicle in case.vehicles
    ):
        raise CaseError(
            "nothing ignites first: give a fire or a vehicle ignited at "
            "ignition_time_s (without ignition_heat_flux_kw_m2)."
        )
    _check_outdoor(case)
    if case.cell_size > min(case.room):
        raise CaseError("cell_size is larger than the room: reduce it.")
    if not 1 <= case.meshes <= MAX_MESHES:
        raise CaseError(f"meshes must be between 1 and {MAX_MESHES}.")
    for name, value in (("soot_yield", case.soot_yield), ("co_yield", case.co_yield)):
        if not 0 <= value <= 1:
            raise CaseError(f"{name} must be between 0 and 1 (kg per kg of fuel).")
    items = (
        case.openings,
        case.devices,
        case.slices,
        case.vehicles,
        case.detectors,
        case.sprinklers,
        case.mechanical_vents,
        case.jet_fans,
    )
    if max(len(item) for item in items) > MAX_ITEMS:
        raise CaseError(
            f"at most {MAX_ITEMS} openings, devices, slices, vehicles, detectors, "
            "sprinklers, mechanical vents and jet fans each."
        )
    if case.outdoor and (case.mechanical_vents or case.jet_fans):
        raise CaseError(
            "mechanical vents and jet fans need a room: an outdoor domain has no "
            "walls or ceiling."
        )
    try:
        check_protection(
            case.detectors,
            case.sprinklers,
            case.mechanical_vents,
            case.room,
            {device.id for device in case.devices},
        )
    except ProtectionError as error:
        raise CaseError(str(error)) from error
    _check_jet_fans(case)
    fire = case.fire
    if fire is not None and not (
        0 < fire.x < length and 0 < fire.y < width and fire.side > 0
    ):
        raise CaseError("the fire centre must be inside the room, with side > 0.")
    for number, vehicle in enumerate(case.vehicles, 1):
        _check_vehicle(number, vehicle)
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


def _check_outdoor(case: RoomCase) -> None:
    if case.wind is not None and not case.outdoor:
        raise CaseError(
            "wind needs outdoor true: FDS blows it in through open boundaries."
        )
    if case.outdoor and case.openings:
        raise CaseError(
            "an outdoor domain is open on every side but the ground: remove openings."
        )
    try:
        if case.wind is not None:
            outdoor_data.check_wind(case.wind)
        outdoor_data.check_margins(case.margins)
    except OutdoorError as error:
        raise CaseError(str(error)) from error


def _check_jet_fans(case: RoomCase) -> None:
    sensors = {item.id for item in (*case.detectors, *case.sprinklers)}
    taken = sensors | {item.id for item in (*case.devices, *case.mechanical_vents)}
    try:
        carpark_data.check_jet_fans(case.jet_fans, case.room, sensors, taken)
    except CarParkError as error:
        raise CaseError(str(error)) from error


def _check_vehicle(number: int, vehicle: Vehicle) -> None:
    name = f"vehicle {number}"
    try:
        carpark_data.check_ignition(
            name, vehicle.ignition_heat_flux_kw_m2, vehicle.ignition_delay_s
        )
    except CarParkError as error:
        raise CaseError(str(error)) from error
    if vehicle.ignition_heat_flux_kw_m2 is not None and vehicle.ignition_time_s:
        raise CaseError(
            f"{name}: give ignition_time_s or ignition_heat_flux_kw_m2, not both."
        )
    if not (math.isfinite(vehicle.peak_hrr_kw) and 0 < vehicle.peak_hrr_kw <= 100_000):
        raise CaseError(f"{name}: peak_hrr_kw must be between 0 and 100000 kW.")
    if not (math.isfinite(vehicle.ignition_time_s) and vehicle.ignition_time_s >= 0):
        raise CaseError(f"{name}: ignition_time_s must be 0 or more.")
    if not (
        math.isfinite(vehicle.body_hf_kg)
        and 0 <= vehicle.body_hf_kg <= vehicle_data.MAX_BODY_HF_KG
    ):
        raise CaseError(
            f"{name}: body_hf_kg must be between 0 and "
            f"{vehicle_data.MAX_BODY_HF_KG:g} kg (INERIS 2012 measured 0.6 to 0.8 kg)."
        )
    if vehicle.kind == "car_ice":
        if vehicle.battery_kwh is not None:
            raise CaseError(
                f"{name}: battery_kwh is for kind car_bev; remove it or change kind."
            )
        return
    battery = vehicle.battery_kwh
    if battery is None or not 0 < battery <= vehicle_data.MAX_BATTERY_KWH:
        raise CaseError(
            f"{name}: car_bev needs battery_kwh, the nominal battery energy, "
            f"between 0 and {vehicle_data.MAX_BATTERY_KWH:g} kWh."
        )
    if not 0 < vehicle.hf_mg_per_wh <= vehicle_data.MAX_HF_MG_PER_WH:
        raise CaseError(
            f"{name}: hf_mg_per_wh must be between 0 and "
            f"{vehicle_data.MAX_HF_MG_PER_WH:g} (Larsson et al. 2017 measured 20 to "
            "200 mg of HF per Wh)."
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
    fire: Fire,
    room: tuple[float, float, float],
    sizes: tuple[float, float, float],
    notes: list[str],
) -> tuple[float, float, float, float]:
    """Burner edges on grid lines, so FDS needs no area adjustment."""
    edges: list[float] = []
    for centre, size, extent in (
        (fire.x, sizes[0], room[0]),
        (fire.y, sizes[1], room[1]),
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


def _place_vehicles(
    case: RoomCase,
    sizes: tuple[float, float, float],
    burner: tuple[float, float, float, float] | None,
    notes: list[str],
) -> list[PlacedVehicle]:
    """Vehicle blocks on grid lines, inside the room and apart from each other."""
    taken: list[tuple[str, tuple[float, float, float, float]]] = []
    if burner is not None:
        taken.append(("the fire", burner))
    placed: list[PlacedVehicle] = []
    for number, vehicle in enumerate(case.vehicles, 1):
        name = f"vehicle {number}"
        box = _vehicle_box(vehicle, sizes)
        footprint = box[:4]
        if not (
            footprint[0] >= 0
            and footprint[2] >= 0
            and footprint[1] <= case.room[0]
            and footprint[3] <= case.room[1]
            and box[5] < case.room[2]
        ):
            raise CaseError(
                f"{name} ({_number(vehicle_data.CAR_LENGTH_M)} x "
                f"{_number(vehicle_data.CAR_WIDTH_M)} m, "
                f"{_number(vehicle_data.CAR_HEIGHT_M)} m high) does not fit in the "
                "room at that position: move its centre or enlarge the room."
            )
        for other, other_box in taken:
            if _overlap(footprint, other_box):
                raise CaseError(f"{name} overlaps {other}: move it.")
        taken.append((name, footprint))
        placed.append(_placed_vehicle(number, vehicle, box, case, notes))
    return placed


def _vehicle_box(
    vehicle: Vehicle, sizes: tuple[float, float, float]
) -> tuple[float, float, float, float, float, float]:
    along_x = vehicle.orientation == "x"
    half_x = (vehicle_data.CAR_LENGTH_M if along_x else vehicle_data.CAR_WIDTH_M) / 2
    half_y = (vehicle_data.CAR_WIDTH_M if along_x else vehicle_data.CAR_LENGTH_M) / 2
    low_x, high_x = _snap_span(vehicle.x - half_x, vehicle.x + half_x, sizes[0])
    low_y, high_y = _snap_span(vehicle.y - half_y, vehicle.y + half_y, sizes[1])
    _, top = _snap_span(0.0, vehicle_data.CAR_HEIGHT_M, sizes[2])
    return low_x, high_x, low_y, high_y, 0.0, top


def _overlap(
    first: tuple[float, ...], second: tuple[float, float, float, float]
) -> bool:
    return (
        first[0] < second[1] - 1e-9
        and second[0] < first[1] - 1e-9
        and first[2] < second[3] - 1e-9
        and second[2] < first[3] - 1e-9
    )


def _placed_vehicle(
    number: int,
    vehicle: Vehicle,
    box: tuple[float, float, float, float, float, float],
    case: RoomCase,
    notes: list[str],
) -> PlacedVehicle:
    name = f"vehicle {number}"
    length_x, length_y, height = box[1] - box[0], box[3] - box[2], box[5] - box[4]
    nominal = (
        (vehicle_data.CAR_LENGTH_M, vehicle_data.CAR_WIDTH_M)
        if vehicle.orientation == "x"
        else (vehicle_data.CAR_WIDTH_M, vehicle_data.CAR_LENGTH_M)
    )
    if any(
        abs(new - old) > 1e-6
        for new, old in zip(
            (length_x, length_y, height),
            (*nominal, vehicle_data.CAR_HEIGHT_M),
            strict=False,
        )
    ):
        notes.append(
            f"{name} snapped to the grid: {_number(length_x)} x {_number(length_y)} "
            f"x {_number(height)} m; HRRPUA set so the peak stays "
            f"{_number(vehicle.peak_hrr_kw)} kW."
        )
    end = vehicle.ignition_time_s + vehicle_data.curve_duration_s()
    if vehicle.ignition_heat_flux_kw_m2 is None and case.t_end < end:
        notes.append(
            f"{name}: t_end {_number(case.t_end)} s stops before the end of its fire "
            f"curve at {_number(end)} s (ignition + "
            f"{_number(vehicle_data.curve_duration_s())} s): heat and HF are partial."
        )
    hf_kg = hf_flux = None
    total_hf = vehicle_data.vehicle_hf_kg(
        vehicle.body_hf_kg, vehicle.battery_kwh, vehicle.hf_mg_per_wh
    )
    if total_hf > 0:
        hf_kg = total_hf
        side_area = 2 * (length_x + length_y) * height
        hf_flux = hf_kg / (side_area * vehicle_data.curve_integral_s())
    return PlacedVehicle(
        f"VEHICLE_{number}",
        vehicle,
        box,
        vehicle.peak_hrr_kw / (length_x * length_y),
        hf_kg,
        hf_flux,
    )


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


def _snapped_vent_box(
    vent: MechanicalVent,
    room: tuple[float, float, float],
    sizes: tuple[float, float, float],
    notes: list[str],
) -> tuple[float, float, float, float, float, float]:
    """Vent edges on grid lines, noted when moved; the volume flow is kept."""
    box = vent_box(vent, room)
    snapped = list(box)
    for axis in range(3):
        low, high = box[2 * axis], box[2 * axis + 1]
        if high > low:
            snapped[2 * axis], snapped[2 * axis + 1] = _snap_span(
                low, high, sizes[axis]
            )
    if any(abs(new - old) > 1e-6 for new, old in zip(snapped, box, strict=True)):
        notes.append(
            f"vent {vent.id} snapped to the grid: XB="
            f"{','.join(_number(value) for value in snapped)}; its volume flow is kept."
        )
    return (snapped[0], snapped[1], snapped[2], snapped[3], snapped[4], snapped[5])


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


def _species(case: RoomCase, placed: list[PlacedVehicle]) -> list[str]:
    """Tracked species needed by vehicles releasing HF or species outputs."""
    wanted = {item.hf_kg is not None for item in placed} | {
        item.quantity in SPECIES_QUANTITIES for item in (*case.devices, *case.slices)
    }
    if True not in wanted:
        return []
    return [f"&SPEC ID={format_value(vehicle_data.HF_SPECIES)} /"]


def _vehicle_lines(
    vehicle: PlacedVehicle,
    room: tuple[float, float, float],
    placed: list[PlacedVehicle],
) -> list[str]:
    """Burner on the top face; HF from the sides, following the same curve.

    FDS 6.11.2 runs unstable when one surface has both HRRPUA and a species
    MASS_FLUX, so HF comes from the side faces (checked with FDS). A vehicle ignited
    by heat flux has its burner and HF on vents switched on by its ignition control,
    and its ramp starts at that control's activation.
    """
    name = format_value(vehicle.id)
    lines = [
        f"&SURF ID={name}, HRRPUA={_number(vehicle.hrrpua)}, RAMP_Q={name}, "
        "COLOR='RED' /"
    ]
    sides = "'INERT'"
    if vehicle.hf_mass_flux is not None:
        hf_name = format_value(vehicle.id + "_HF")
        lines.append(
            f"&SURF ID={hf_name}, SPEC_ID(1)={format_value(vehicle_data.HF_SPECIES)}, "
            f"MASS_FLUX(1)={vehicle.hf_mass_flux:.4E}, RAMP_MF(1)={name}, "
            "COLOR='ORANGE' /"
        )
        sides = hf_name
    threshold = vehicle.vehicle.ignition_heat_flux_kw_m2
    start = vehicle.vehicle.ignition_time_s if threshold is None else 0.0
    lines += [
        f"&RAMP ID={name}, T={_number(start + time)}, F={_number(fraction)} /"
        for time, fraction in vehicle_data.REFERENCE_CURVE
    ]
    if threshold is None:
        lines.append(
            f"&OBST ID={name}, XB={_box(*vehicle.box)}, "
            f"SURF_IDS={name},{sides},'INERT' /"
        )
        return lines
    others = [item.box for item in placed if item is not vehicle]
    faces = carpark_data.exposed_faces(vehicle.box, room, others)
    if not faces:
        raise CaseError(
            f"{vehicle.id} has no face open to the air to measure the heat flux it "
            "receives: move it away from the walls and other vehicles."
        )
    control_lines, trigger = carpark_data.ignition_lines(
        vehicle.id, faces, threshold, vehicle.vehicle.ignition_delay_s
    )
    lines.append(f"&OBST ID={name}, XB={_box(*vehicle.box)}, SURF_ID='INERT' /")
    control = format_value(trigger)
    x0, x1, y0, y1, z0, z1 = vehicle.box
    face_boxes = {
        "TOP": (x0, x1, y0, y1, z1, z1),
        "XMIN": (x0, x0, y0, y1, z0, z1),
        "XMAX": (x1, x1, y0, y1, z0, z1),
        "YMIN": (x0, x1, y0, y0, z0, z1),
        "YMAX": (x0, x1, y1, y1, z0, z1),
    }
    for face, _, _ in faces:
        surface = name if face == "TOP" else sides
        if surface != "'INERT'":
            lines.append(
                f"&VENT XB={_box(*face_boxes[face])}, SURF_ID={surface}, "
                f"CTRL_ID={control} /"
            )
    return [*lines, *control_lines]


def _snapped_fan_box(
    fan: JetFan,
    room: tuple[float, float, float],
    sizes: tuple[float, float, float],
    placed: list[PlacedVehicle],
    notes: list[str],
) -> tuple[float, float, float, float, float, float]:
    """Jet fan block on grid lines, inside the room with air at both ends."""
    nominal = carpark_data.jet_fan_box(fan)
    spans = [
        _snap_span(nominal[2 * axis], nominal[2 * axis + 1], sizes[axis])
        for axis in range(3)
    ]
    box = (*spans[0], *spans[1], *spans[2])
    if not all(
        box[2 * axis] > 1e-9 and box[2 * axis + 1] < room[axis] - 1e-9
        for axis in range(3)
    ):
        raise CaseError(
            f"{fan.id} does not fit in the room with air around it: move it away "
            "from the walls, floor and ceiling, or shorten it."
        )
    for vehicle in placed:
        if _overlap(box, vehicle.box[:4]) and box[4] < vehicle.box[5] - 1e-9:
            raise CaseError(f"{fan.id} overlaps {vehicle.id}: move it.")
    if any(abs(new - old) > 1e-6 for new, old in zip(box, nominal, strict=True)):
        notes.append(
            f"jet fan {fan.id} snapped to the grid: "
            f"{_number(box[1] - box[0])} x {_number(box[3] - box[2])} x "
            f"{_number(box[5] - box[4])} m; its volume flow is kept, outlet velocity "
            f"{_number(carpark_data.outlet_velocity_m_s(fan, box))} m/s."
        )
    return box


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
        f"&DEVC ID={format_value(device.id)}, {_quantity(device.quantity)}, "
        f"XYZ={_number(device.x)},{_number(device.y)},{_number(device.z)} /"
    )


def _slice(item: Slice) -> str:
    return (
        f"&SLCF PB{item.axis.upper()}={_number(item.position)}, "
        f"{_quantity(item.quantity)} /"
    )


def _quantity(quantity: Quantity) -> str:
    species = SPECIES_QUANTITIES.get(quantity)
    if species is None:
        return f"QUANTITY={format_value(quantity)}"
    return f"QUANTITY='VOLUME FRACTION', SPEC_ID={format_value(species)}"


def _box(*values: float) -> str:
    return ",".join(_number(value) for value in values)


def _number(value: float) -> str:
    """Up to 4 decimals, no trailing zeros: enough for metres, kW and seconds."""
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text
