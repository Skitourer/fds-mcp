"""Variant of an input file: new CHID, parameter changes and mesh refinement (pure).

A study compares runs of one case that differ by a few parameters (fire size,
opening, cell size). Copying the file and editing it textually keeps everything
else as written; the CHID is always changed so the outputs of the variant do not
overwrite those of the source in the same folder.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .geometry import TOLERANCE, Box, boxes_overlap, build_domain, normalise_box
from .inputedit import InputEditError, Value, edit_parameter, format_value
from .parser import FDSParseError, NamelistRecord, parse_text

MAX_CHANGES = 50
MAX_LISTED_OFF_GRID = 10
# Fraction of a cell: coordinates written with a few decimals land within it.
GRID_TOLERANCE = 1e-3
# Pressure solver FFTs are fastest when cell counts have only the factors 2, 3
# and 5 (FDS User Guide, "Mesh Resolution").
SMOOTH_FACTORS = (2, 3, 5)


class VariantError(ValueError):
    """Raised when a variant cannot be made as asked."""


@dataclass(frozen=True)
class Change:
    """One parameter set (or removed, when value is None) in one record."""

    group: str
    parameter: str
    value: Value | None = None
    record_id: str | None = None
    line: int | None = None


@dataclass
class Variant:
    """Text of the variant and what was done to obtain it."""

    text: str
    changes: list[str]
    cells_before: int
    cells_after: int
    notes: list[str] = field(default_factory=lambda: [])


def make_variant(
    text: str, chid: str, changes: list[Change], refine_mesh: float | None
) -> Variant:
    """Source text with CHID ``chid``, ``changes`` applied, then meshes refined."""
    if len(changes) > MAX_CHANGES:
        raise VariantError(
            f"{len(changes)} changes: at most {MAX_CHANGES}; write the file whole "
            "with fds_write_input instead."
        )
    cells_before = _cell_count(text)
    try:
        edited, _ = edit_parameter(text, "HEAD", "CHID", format_value(chid))
    except InputEditError as error:
        raise VariantError(f"cannot set the CHID: {error}") from error
    done = [f"set CHID='{chid}' in &HEAD"]
    for number, change in enumerate(changes, start=1):
        edited = _apply(edited, change, number, done)
    notes: list[str] = []
    if refine_mesh is not None:
        edited = _refine(edited, refine_mesh, done, notes)
    return Variant(
        text=edited,
        changes=done,
        cells_before=cells_before,
        cells_after=_cell_count(edited),
        notes=notes,
    )


def _apply(text: str, change: Change, number: int, done: list[str]) -> str:
    if change.group.upper() == "HEAD" and change.parameter.upper() == "CHID":
        raise VariantError(
            f"change {number}: the CHID comes from the variant's file name; "
            "choose the name of the new file instead."
        )
    try:
        literal = None if change.value is None else format_value(change.value)
        edited, line = edit_parameter(
            text, change.group, change.parameter, literal, change.record_id, change.line
        )
    except InputEditError as error:
        raise VariantError(f"change {number}: {error}") from error
    record = f"&{change.group.upper()}" + (
        f" ID '{change.record_id}'" if change.record_id else ""
    )
    where = f"line {line}" if line else "new record before &TAIL"
    action = (
        f"removed {change.parameter}"
        if literal is None
        else f"set {change.parameter}={literal}"
    )
    done.append(f"{action} in {record} ({where})")
    return edited


def _refine(text: str, factor: float, done: list[str], notes: list[str]) -> str:
    if not 0.1 <= factor <= 8:
        raise VariantError(
            f"refine_mesh {factor:g}: give a factor between 0.1 and 8 (2 halves "
            "the cell size, 0.5 doubles it)."
        )
    source = _parse(text)
    records = [record for record in source if record.group == "MESH"]
    if not records:
        raise VariantError("the file has no &MESH record to refine.")
    refined_meshes: list[str] = []
    # From the last record up: a rewritten IJK never moves the lines above it.
    for record in reversed(records):
        counts = record.numbers("IJK", 3)
        if counts is None:
            raise VariantError(
                f"&MESH at line {record.line} has no IJK of three numbers to refine."
            )
        refined = [_scaled(count, factor, record.line) for count in counts]
        try:
            text, _ = edit_parameter(
                text,
                "MESH",
                "IJK",
                format_value([float(count) for count in refined]),
                line=record.line,
            )
        except InputEditError as error:
            raise VariantError(f"cannot refine: {error}") from error
        refined_meshes.append(
            f"set IJK={','.join(str(count) for count in refined)} in &MESH "
            f"(line {record.line})"
        )
        rough = [count for count in refined if not _is_smooth(count)]
        if rough:
            notes.append(
                f"&MESH line {record.line}: {', '.join(str(count) for count in rough)} "
                "cells has factors other than 2, 3 and 5; the pressure solver is "
                "slower."
            )
    done.extend(reversed(refined_meshes))
    notes.append(
        f"cells change in proportion to {factor:g}³ and the time step shrinks with "
        f"the cell size: expect the run to take about {factor**4:g} times as long."
    )
    notes.extend(off_grid(source, _parse(text)))
    return text


def off_grid(before: list[NamelistRecord], after: list[NamelistRecord]) -> list[str]:
    """Obstructions and vents on the grid lines before refinement but not after.

    FDS moves each face to the nearest grid line, so such an object changes size;
    for a burner the area, hence the HRR, changes too. Objects already off the
    grid in the source are not the variant's doing and are not reported.
    """
    already = set(_off_grid_objects(before))
    found = [
        label for key, label in _off_grid_objects(after).items() if key not in already
    ]
    if not found:
        return []
    listed = ", ".join(found[:MAX_LISTED_OFF_GRID])
    more = len(found) - MAX_LISTED_OFF_GRID
    return [
        f"off the new grid: {listed}{f' and {more} more' if more > 0 else ''}; FDS "
        "moves their faces to the nearest grid line, so their size (and a burner's "
        "HRR) changes: adjust their XB or choose another factor."
    ]


def _off_grid_objects(records: list[NamelistRecord]) -> dict[tuple[str, Box], str]:
    """OBST and VENT off the grid, keyed by group and box (lines may move)."""
    meshes = build_domain(records).meshes
    found: dict[tuple[str, Box], str] = {}
    for record in records:
        values = record.numbers("XB", 6) if record.group in ("OBST", "VENT") else None
        if values is None or "MULT_ID" in record.params:
            continue
        box = normalise_box(values)
        if any(_misses_grid(box, mesh.xb, mesh.ijk) for mesh in meshes):
            found[(record.group, box)] = f"&{record.group} line {record.line}"
    return found


def _misses_grid(box: Box, mesh: Box, cells: tuple[int, int, int]) -> bool:
    if not boxes_overlap(box, mesh):
        return False
    for axis in range(3):
        low, high = mesh[2 * axis], mesh[2 * axis + 1]
        size = (high - low) / cells[axis]
        for coordinate in box[2 * axis : 2 * axis + 2]:
            if not low - TOLERANCE <= coordinate <= high + TOLERANCE:
                continue
            steps = (coordinate - low) / size
            if abs(steps - round(steps)) > GRID_TOLERANCE:
                return True
    return False


def _scaled(count: float, factor: float, line: int) -> int:
    scaled = count * factor
    rounded = round(scaled)
    if rounded < 1 or not math.isclose(scaled, rounded, abs_tol=1e-6):
        raise VariantError(
            f"&MESH line {line}: {count:g} cells times {factor:g} is {scaled:g}, not "
            "a whole number; choose a factor that gives whole cell counts, or "
            "change IJK with changes."
        )
    return rounded


def _is_smooth(count: int) -> bool:
    for prime in SMOOTH_FACTORS:
        while count % prime == 0:
            count //= prime
    return count == 1


def _parse(text: str) -> list[NamelistRecord]:
    try:
        return parse_text(text)
    except FDSParseError as error:
        raise VariantError(f"the source file cannot be read: {error}") from error


def _cell_count(text: str) -> int:
    return build_domain(_parse(text)).cell_count
