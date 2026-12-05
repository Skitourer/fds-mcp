"""Fire sources of a case and the D*/dx mesh-resolution indicator.

The characteristic fire diameter is D* = (Q / (rho cp T sqrt(g)))^(2/5)
(FDS User Guide, "Mesh Resolution"). The thresholds 4, 10 and 16 for D*/dx are the
range covered by the US NRC validation study (NUREG-1824) and are commonly read as
coarse / moderate / fine.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .geometry import Box, Domain, box_center, normalise_box, plane_area, replicate
from .geometry import multipliers as index_multipliers
from .parser import NamelistRecord

AMBIENT_DENSITY = 1.204  # kg/m3, air at 20 C (FDS User Guide)
AMBIENT_SPECIFIC_HEAT = 1.005  # kJ/(kg.K)
AMBIENT_TEMPERATURE = 293.0  # K
GRAVITY = 9.81  # m/s2

RESOLUTION_THRESHOLDS = (4.0, 10.0, 16.0)

# Order of SURF_ID6 faces in FDS: x-, x+, y-, y+, z-, z+.
FACE_COUNT = 6


@dataclass
class Fire:
    """A burning surface (all objects using one SURF), with its estimated peak HRR."""

    surf_id: str
    surf_line: int
    hrrpua: float | None
    area: float = 0.0
    objects: list[tuple[str, int]] = field(default_factory=lambda: [])
    location: tuple[float, float, float] | None = None
    notes: list[str] = field(default_factory=lambda: [])

    @property
    def hrr(self) -> float | None:
        """Peak heat release rate in kW (HRRPUA times burning area)."""
        if self.hrrpua is None or self.area <= 0:
            return None
        return self.hrrpua * self.area


def characteristic_diameter(hrr_kw: float) -> float:
    """D* in metres for a fire of ``hrr_kw`` kilowatts."""
    scale = (
        AMBIENT_DENSITY
        * AMBIENT_SPECIFIC_HEAT
        * AMBIENT_TEMPERATURE
        * math.sqrt(GRAVITY)
    )
    return (hrr_kw / scale) ** 0.4


def fire_cell_size(fire: Fire, domain: Domain) -> float | None:
    """Cell size at the fire: the finest of the meshes holding its location.

    None when the fire has no location or lies outside every mesh.
    """
    if fire.location is None:
        return None
    meshes = domain.meshes_containing(fire.location)
    if not meshes:
        return None
    return min(mesh.max_cell_size for mesh in meshes)


def resolution_category(ratio: float) -> str:
    """Name the D*/dx band using the 4 / 10 / 16 thresholds."""
    coarse, moderate, fine = RESOLUTION_THRESHOLDS
    if ratio < coarse:
        return "below 4: coarser than the validated range"
    if ratio < moderate:
        return "4-10: coarse"
    if ratio < fine:
        return "10-16: moderate"
    return "16 or more: fine"


def burning_surfaces(
    records: list[NamelistRecord],
) -> dict[str, tuple[NamelistRecord, float | None, list[str]]]:
    """SURF records that release heat, with their HRR per unit area (kW/m2)."""
    heat_of_combustion = _heat_of_combustion(records)
    surfaces: dict[str, tuple[NamelistRecord, float | None, list[str]]] = {}
    for record in records:
        surf_id = record.text("ID")
        if record.group != "SURF" or surf_id is None:
            continue
        hrrpua = record.number("HRRPUA")
        mlrpua = record.number("MLRPUA")
        notes: list[str] = []
        if hrrpua is not None and hrrpua > 0:
            surfaces[surf_id] = (record, hrrpua, notes)
        elif mlrpua is not None and mlrpua > 0:
            if heat_of_combustion is None:
                notes.append(
                    "MLRPUA given but no REAC HEAT_OF_COMBUSTION: HRR not estimated."
                )
                surfaces[surf_id] = (record, None, notes)
            else:
                notes.append("HRRPUA = MLRPUA x REAC HEAT_OF_COMBUSTION.")
                surfaces[surf_id] = (record, mlrpua * heat_of_combustion, notes)
    return surfaces


def _heat_of_combustion(records: list[NamelistRecord]) -> float | None:
    """HEAT_OF_COMBUSTION (kJ/kg) of the first REAC that sets it."""
    for record in records:
        if record.group == "REAC" and (value := record.number("HEAT_OF_COMBUSTION")):
            return value
    return None


def find_fires(records: list[NamelistRecord], domain: Domain) -> list[Fire]:
    """Collect each burning SURF and the area of the VENT/OBST faces that use it."""
    surfaces = burning_surfaces(records)
    fires = {
        surf_id: Fire(
            surf_id=surf_id, surf_line=record.line, hrrpua=hrrpua, notes=list(notes)
        )
        for surf_id, (record, hrrpua, notes) in surfaces.items()
    }
    mults = index_multipliers(records)
    for record in records:
        if record.group == "VENT":
            _add_vent(record, fires, mults)
        elif record.group == "OBST":
            _add_obstruction(record, fires, mults)
    for fire in fires.values():
        if not fire.objects:
            fire.notes.append("Surface defined but not applied to any VENT or OBST.")
        if fire.location is not None and not domain.contains_point(fire.location):
            fire.notes.append("Fire location is outside every mesh.")
    return list(fires.values())


def _add_vent(
    record: NamelistRecord, fires: dict[str, Fire], mults: dict[str, NamelistRecord]
) -> None:
    surf_id = record.text("SURF_ID")
    xb_values = record.numbers("XB", 6)
    if surf_id is None or surf_id not in fires:
        return
    fire = fires[surf_id]
    fire.objects.append(("VENT", record.line))
    if xb_values is None:
        fire.notes.append(f"VENT at line {record.line} has no XB: area not counted.")
        return
    radius = record.number("RADIUS")
    for box in replicate(normalise_box(xb_values), record, mults):
        area = math.pi * radius**2 if radius else plane_area(box)
        _add_area(fire, area, box)


def _add_obstruction(
    record: NamelistRecord, fires: dict[str, Fire], mults: dict[str, NamelistRecord]
) -> None:
    xb_values = record.numbers("XB", 6)
    faces = _face_surfaces(record)
    burning = [surf_id for surf_id in faces if surf_id is not None and surf_id in fires]
    if xb_values is None or not burning:
        return
    surf_id = burning[0]
    burning_faces = [index for index, face in enumerate(faces) if face == surf_id]
    fire = fires[surf_id]
    fire.objects.append(("OBST", record.line))
    if record.text("SURF_ID") is not None:
        note = "OBST with SURF_ID: area counts the top and four sides, not the bottom."
        if note not in fire.notes:
            fire.notes.append(note)
    for box in replicate(normalise_box(xb_values), record, mults):
        area = sum(_face_area(box, index) for index in burning_faces)
        _add_area(fire, area, box)


def _face_surfaces(record: NamelistRecord) -> list[str | None]:
    """SURF of each face in SURF_ID6 order (x-, x+, y-, y+, z-, z+)."""
    six = record.strings("SURF_ID6")
    if len(six) == FACE_COUNT:
        return list(six)
    three = record.strings("SURF_IDS")
    if len(three) == 3:
        top, sides, bottom = three
        return [sides, sides, sides, sides, bottom, top]
    single = record.text("SURF_ID")
    if single is not None:
        # The bottom face of a burning obstruction usually rests on the floor.
        return [single, single, single, single, None, single]
    return [None] * FACE_COUNT


def _face_area(box: Box, face: int) -> float:
    sizes = (box[1] - box[0], box[3] - box[2], box[5] - box[4])
    axis = face // 2
    other = [sizes[index] for index in range(3) if index != axis]
    return other[0] * other[1]


def _add_area(fire: Fire, area: float, box: Box) -> None:
    fire.area += area
    if fire.location is None:
        fire.location = box_center(box)
