"""Computational domain built from &MESH records, including &MULT replication.

Boxes use the FDS ``XB`` order: ``(x1, x2, y1, y2, z1, z2)`` in metres.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass

from .parser import NamelistRecord

Box = tuple[float, float, float, float, float, float]
Point = tuple[float, float, float]

# Coordinates in input files are typically written with 2-4 decimals; this absorbs
# rounding when a vent or device sits exactly on a mesh face.
TOLERANCE = 1e-6


@dataclass(frozen=True)
class Mesh:
    """One (possibly MULT-replicated) mesh."""

    xb: Box
    ijk: tuple[int, int, int]
    line: int
    mesh_id: str | None = None
    mpi_process: int | None = None

    @property
    def cell_count(self) -> int:
        """Number of grid cells."""
        return self.ijk[0] * self.ijk[1] * self.ijk[2]

    @property
    def cell_size(self) -> tuple[float, float, float]:
        """Uniform cell size (dx, dy, dz) in metres; stretched grids are ignored."""
        x1, x2, y1, y2, z1, z2 = self.xb
        i, j, k = self.ijk
        return ((x2 - x1) / i, (y2 - y1) / j, (z2 - z1) / k)

    @property
    def max_cell_size(self) -> float:
        """Largest cell dimension, the conservative choice for D*/dx."""
        return max(self.cell_size)


@dataclass
class Domain:
    """All meshes of a case plus anything that prevented an exact reconstruction."""

    meshes: list[Mesh]
    notes: list[str]

    @property
    def cell_count(self) -> int:
        """Total number of grid cells."""
        return sum(mesh.cell_count for mesh in self.meshes)

    @property
    def bounding_box(self) -> Box | None:
        """Smallest box enclosing every mesh."""
        if not self.meshes:
            return None
        boxes = [mesh.xb for mesh in self.meshes]
        return (
            min(box[0] for box in boxes),
            max(box[1] for box in boxes),
            min(box[2] for box in boxes),
            max(box[3] for box in boxes),
            min(box[4] for box in boxes),
            max(box[5] for box in boxes),
        )

    def process_loads(self) -> list[tuple[int, list[Mesh]]]:
        """Cells and meshes of each MPI process, largest load first.

        Meshes are grouped by MPI_PROCESS when every mesh sets it; otherwise each mesh
        is assumed to run on its own process, the usual way of launching FDS with MPI
        (FDS User Guide, "Multiple Meshes").
        """
        groups: dict[int, list[Mesh]] = {}
        if all(mesh.mpi_process is not None for mesh in self.meshes):
            for mesh in self.meshes:
                groups.setdefault(mesh.mpi_process or 0, []).append(mesh)
        else:
            groups = {index: [mesh] for index, mesh in enumerate(self.meshes)}
        loads = [
            (sum(mesh.cell_count for mesh in meshes), meshes)
            for meshes in groups.values()
        ]
        return sorted(loads, key=lambda load: load[0], reverse=True)

    def meshes_containing(self, point: Point) -> list[Mesh]:
        """Meshes whose closed box contains the point."""
        return [mesh for mesh in self.meshes if point_in_box(point, mesh.xb)]

    def contains_point(self, point: Point) -> bool:
        """True when the point lies in at least one mesh."""
        return bool(self.meshes_containing(point))

    def overlaps(self, box: Box) -> bool:
        """True when the box touches at least one mesh (faces included)."""
        return any(boxes_overlap(box, mesh.xb) for mesh in self.meshes)

    def contains_box(self, box: Box) -> bool:
        """True when every corner and the centre of the box lie in some mesh."""
        return all(self.contains_point(point) for point in box_sample_points(box))


def normalise_box(values: list[float]) -> Box:
    """Order each coordinate pair, as FDS does when it reads XB."""
    x1, x2, y1, y2, z1, z2 = values
    return (
        min(x1, x2),
        max(x1, x2),
        min(y1, y2),
        max(y1, y2),
        min(z1, z2),
        max(z1, z2),
    )


def point_in_box(point: Point, box: Box) -> bool:
    """Closed-box containment with a small tolerance."""
    x, y, z = point
    return (
        box[0] - TOLERANCE <= x <= box[1] + TOLERANCE
        and box[2] - TOLERANCE <= y <= box[3] + TOLERANCE
        and box[4] - TOLERANCE <= z <= box[5] + TOLERANCE
    )


def boxes_overlap(first: Box, second: Box) -> bool:
    """True when two closed boxes share at least a face, edge or point."""
    return all(
        first[2 * axis] <= second[2 * axis + 1] + TOLERANCE
        and second[2 * axis] <= first[2 * axis + 1] + TOLERANCE
        for axis in range(3)
    )


def box_sample_points(box: Box) -> list[Point]:
    """The eight corners and the centre of a box."""
    corners = [(x, y, z) for x, y, z in itertools.product(box[0:2], box[2:4], box[4:6])]
    return [*corners, box_center(box)]


def box_center(box: Box) -> Point:
    """Centre of a box."""
    return ((box[0] + box[1]) / 2, (box[2] + box[3]) / 2, (box[4] + box[5]) / 2)


def box_volume(box: Box) -> float:
    """Volume of a box in cubic metres."""
    return (box[1] - box[0]) * (box[3] - box[2]) * (box[5] - box[4])


def is_plane(box: Box) -> bool:
    """True when exactly one dimension of the box is zero."""
    flat = [
        math.isclose(box[2 * a], box[2 * a + 1], abs_tol=TOLERANCE) for a in range(3)
    ]
    return flat.count(True) == 1


def plane_area(box: Box) -> float:
    """Area of a planar box (zero dimension ignored)."""
    sizes = [box[2 * axis + 1] - box[2 * axis] for axis in range(3)]
    non_zero = [size for size in sizes if size > TOLERANCE]
    return math.prod(non_zero) if len(non_zero) == 2 else 0.0


def mult_offsets(mult: NamelistRecord) -> list[Box]:
    """Offsets applied to XB by a &MULT record (Source/read.f90, READ_MULT)."""
    delta = mult.numbers("DXB", 6) or [0.0] * 6
    for axis, name in enumerate(("DX", "DY", "DZ")):
        value = mult.number(name)
        if value:
            delta[2 * axis] = delta[2 * axis + 1] = value
    origin = (
        mult.number("DX0") or 0.0,
        mult.number("DY0") or 0.0,
        mult.number("DZ0") or 0.0,
    )

    def offset(i: int, j: int, k: int) -> Box:
        return (
            origin[0] + i * delta[0],
            origin[0] + i * delta[1],
            origin[1] + j * delta[2],
            origin[1] + j * delta[3],
            origin[2] + k * delta[4],
            origin[2] + k * delta[5],
        )

    # Without any *_SKIP parameter no copy is skipped (READ_MULT defaults -999/999).
    has_skip = any(key.endswith("_SKIP") for key in mult.params)
    n_lower, n_upper = _int(mult, "N_LOWER"), _int(mult, "N_UPPER")
    if n_lower != 0 or n_upper != 0:
        skip = range(
            _int(mult, "N_LOWER_SKIP", -999), _int(mult, "N_UPPER_SKIP", 999) + 1
        )
        if not has_skip:
            skip = range(0)
        # Sequential copies shift every axis by the same counter.
        return [offset(n, n, n) for n in range(n_lower, n_upper + 1) if n not in skip]
    ranges = [
        range(_int(mult, f"{axis}_LOWER"), _int(mult, f"{axis}_UPPER") + 1)
        for axis in "IJK"
    ]
    skips = [
        range(
            _int(mult, f"{axis}_LOWER_SKIP", -999),
            _int(mult, f"{axis}_UPPER_SKIP", 999) + 1,
        )
        for axis in "IJK"
    ]
    return [
        offset(i, j, k)
        for i, j, k in itertools.product(*ranges)
        if not (has_skip and i in skips[0] and j in skips[1] and k in skips[2])
    ]


def _int(record: NamelistRecord, name: str, default: int = 0) -> int:
    value = record.number(name)
    return default if value is None else int(value)


def replicate(
    xb: Box, record: NamelistRecord, mults: dict[str, NamelistRecord]
) -> list[Box]:
    """Apply the record's MULT_ID, if any, to its XB."""
    mult_id = record.text("MULT_ID")
    if mult_id is None or mult_id not in mults:
        return [xb]
    return [
        normalise_box([xb[index] + shift[index] for index in range(6)])
        for shift in mult_offsets(mults[mult_id])
    ]


def multipliers(records: list[NamelistRecord]) -> dict[str, NamelistRecord]:
    """Index &MULT records by ID."""
    return {
        mult_id: record
        for record in records
        if record.group == "MULT" and (mult_id := record.text("ID")) is not None
    }


def build_domain(records: list[NamelistRecord]) -> Domain:
    """Build every mesh of the case, expanding MULT_ID."""
    mults = multipliers(records)
    meshes: list[Mesh] = []
    notes: list[str] = []
    for record in records:
        if record.group != "MESH":
            continue
        xb_values = record.numbers("XB", 6)
        ijk_values = record.numbers("IJK", 3)
        if xb_values is None or ijk_values is None:
            notes.append(f"MESH at line {record.line} has no numeric XB/IJK; ignored.")
            continue
        ijk = (int(ijk_values[0]), int(ijk_values[1]), int(ijk_values[2]))
        mult_id = record.text("MULT_ID")
        if mult_id is not None and mult_id not in mults:
            notes.append(
                f"MESH at line {record.line}: MULT_ID '{mult_id}' not defined."
            )
        mpi_process = record.number("MPI_PROCESS")
        # MULT copies keep the MPI_PROCESS of their MESH line (Source/read.f90, READ_MESH).
        for xb in replicate(normalise_box(xb_values), record, mults):
            meshes.append(
                Mesh(
                    xb=xb,
                    ijk=ijk,
                    line=record.line,
                    mesh_id=record.text("ID"),
                    mpi_process=None if mpi_process is None else int(mpi_process),
                )
            )
    if any(record.group in {"TRNX", "TRNY", "TRNZ"} for record in records):
        notes.append("Stretched grid (TRNX/TRNY/TRNZ): cell sizes are averages.")
    return Domain(meshes=meshes, notes=notes)
