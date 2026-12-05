"""Reader for FDS structured slice files (``CHID_n_m.sf``) and their index in ``CHID.smv``.

A slice file is Fortran unformatted sequential: every record is framed by its length in
bytes (4-byte integer, little endian). Records: quantity, short label and unit (30
characters each), the index bounds ``I1, I2, J1, J2, K1, K2``, then for each output time
the time (4-byte real) and the values (4-byte reals, ``I`` fastest). Source:
``Source/dump.f90`` (``INITIALIZE_GLOBAL_DUMPS``, ``WRITE_SMV_FILE``, ``DUMP_SLCF``) of
FDS 6.11.2. The ``.smv`` file lists each slice (``SLCF`` node values, ``SLCC``
cell-centred values) with its mesh, bounds and labels, and gives the node coordinates
of every mesh (``TRNX``, ``TRNY``, ``TRNZ``).
"""

from __future__ import annotations

import math
import struct
from array import array
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import BinaryIO, TypeVar

from .results import Crossing, ResultsError, first_crossing, is_local_file

LABEL_LENGTH = 30
RECORD_MARKER = struct.Struct("<i")
BOUNDS = struct.Struct("<6i")
TIME = struct.Struct("<f")
DEFAULT_MAX_TIMES = 20
# Slice types this reader understands; SLCT (terrain) and BNDS (geometry) are skipped.
STRUCTURED_KINDS = {"SLCF": False, "SLCC": True}
AXES = "xyz"


class SliceError(ResultsError):
    """Raised when slice files are missing, unsupported or unreadable."""


Bounds = tuple[int, int, int, int, int, int]


@dataclass(frozen=True)
class SliceFile:
    """One slice of one mesh, as declared in the ``.smv`` file."""

    mesh: int
    file_name: str
    quantity: str
    unit: str
    bounds: Bounds
    cell_centered: bool
    slice_id: str | None


@dataclass(frozen=True)
class SliceSeries:
    """Slices of the same quantity on the same plane (or box), across meshes."""

    number: int
    quantity: str
    unit: str
    location: str
    cell_centered: bool
    slice_id: str | None
    files: tuple[SliceFile, ...]

    def describe(self) -> dict[str, object]:
        """Compact entry for the list of available slices."""
        return {
            "slice": self.number,
            "quantity": self.quantity,
            "unit": self.unit,
            "location": self.location,
            "id": self.slice_id,
            "cell_centered": self.cell_centered,
            "meshes": len(self.files),
        }


@dataclass(frozen=True)
class SmvIndex:
    """Node coordinates of each mesh and the structured slices of a case."""

    coordinates: list[tuple[list[float], list[float], list[float]]]
    slices: list[SliceFile]


def parse_smv(path: Path) -> SmvIndex:
    """Read the mesh coordinates and the structured slice entries of ``CHID.smv``."""
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    coordinates: list[tuple[list[float], list[float], list[float]]] = []
    slices: list[SliceFile] = []
    current: dict[str, list[float]] = {}
    for index, line in enumerate(lines):
        keyword = line[:4]
        if keyword in {"TRNX", "TRNY", "TRNZ"}:
            current[keyword] = _node_coordinates(lines, index + 1)
            if len(current) == 3:
                coordinates.append((current["TRNX"], current["TRNY"], current["TRNZ"]))
                current = {}
        elif keyword in STRUCTURED_KINDS:
            slices.append(_slice_entry(lines, index, STRUCTURED_KINDS[keyword]))
    return SmvIndex(coordinates, slices)


def _node_coordinates(lines: list[str], start: int) -> list[float]:
    """Coordinates after a TRN line: a count line, then ``index coordinate`` lines."""
    values: list[float] = []
    for line in lines[start + 1 :]:
        parts = line.split()
        if len(parts) != 2:
            break
        values.append(float(parts[1]))
    return values


def _slice_entry(lines: list[str], index: int, cell_centered: bool) -> SliceFile:
    """Parse ``SLCF mesh # STRUCTURED [%ID] & i1 i2 j1 j2 k1 k2 ! ...`` and its labels."""
    header = lines[index]
    try:
        mesh = int(header[4:].split()[0])
        before_bang = header.split("!")[0]
        identifier = (
            before_bang.split("%")[1].split("&")[0].strip() if "%" in header else None
        )
        numbers = before_bang.split("&")[1].split()
        bounds: Bounds = (
            int(numbers[0]),
            int(numbers[1]),
            int(numbers[2]),
            int(numbers[3]),
            int(numbers[4]),
            int(numbers[5]),
        )
        file_name, quantity, _, unit = (
            line.strip() for line in lines[index + 1 : index + 5]
        )
    except (IndexError, ValueError) as error:
        raise SliceError(
            f"unreadable slice entry in the .smv file at line {index + 1}"
        ) from error
    return SliceFile(
        mesh, file_name, quantity, unit, bounds, cell_centered, identifier or None
    )


def group_slices(index: SmvIndex) -> list[SliceSeries]:
    """Gather the slice files of one quantity and location, numbered from 1."""
    groups: dict[tuple[str, str, bool, str | None], list[SliceFile]] = {}
    for entry in index.slices:
        location = slice_location(entry, index)
        key = (entry.quantity, location, entry.cell_centered, entry.slice_id)
        groups.setdefault(key, []).append(entry)
    return [
        SliceSeries(
            number=number,
            quantity=quantity,
            unit=files[0].unit,
            location=location,
            cell_centered=cell_centered,
            slice_id=slice_id,
            files=tuple(files),
        )
        for number, ((quantity, location, cell_centered, slice_id), files) in enumerate(
            groups.items(), start=1
        )
    ]


def slice_location(entry: SliceFile, index: SmvIndex) -> str:
    """``y = 0.4 m`` for a plane, ``volume`` for a 3D slice."""
    coordinates = _mesh_coordinates(entry, index)
    for axis, nodes in enumerate(coordinates):
        low, high = entry.bounds[2 * axis], entry.bounds[2 * axis + 1]
        if low == high:
            position = _point_coordinate(nodes, low, entry.cell_centered)
            return f"{AXES[axis]} = {position:.4g} m"
    return "volume"


def _mesh_coordinates(
    entry: SliceFile, index: SmvIndex
) -> tuple[list[float], list[float], list[float]]:
    if not 1 <= entry.mesh <= len(index.coordinates):
        raise SliceError(
            f"slice {entry.file_name} refers to mesh {entry.mesh}, not in the .smv file"
        )
    return index.coordinates[entry.mesh - 1]


def _point_coordinate(nodes: list[float], position: int, cell_centered: bool) -> float:
    """Node coordinate, or cell-centre coordinate (cell ``i`` lies between nodes i-1, i)."""
    if cell_centered and position > 0:
        return (nodes[position - 1] + nodes[position]) / 2
    return nodes[position]


def read_frames(path: Path, bounds: Bounds) -> Iterator[tuple[float, array[float]]]:
    """Yield ``(time, values)`` for each complete output time of a slice file."""
    count = _point_count(bounds)
    with path.open("rb") as stream:
        for expected in (LABEL_LENGTH, LABEL_LENGTH, LABEL_LENGTH):
            _read_record(stream, path, expected)
        if BOUNDS.unpack(_read_record(stream, path, BOUNDS.size)) != bounds:
            raise SliceError(f"{path.name}: index bounds differ from the .smv file")
        while True:
            try:
                time = TIME.unpack(_read_record(stream, path, TIME.size))[0]
                values = array("f")
                values.frombytes(_read_record(stream, path, 4 * count))
            except EOFError:
                # A run still in progress may leave a partial last frame.
                return
            yield time, values


def _read_record(stream: BinaryIO, path: Path, expected: int) -> bytes:
    marker = stream.read(RECORD_MARKER.size)
    if len(marker) < RECORD_MARKER.size:
        raise EOFError
    (length,) = RECORD_MARKER.unpack(marker)
    if length != expected:
        raise SliceError(
            f"{path.name}: unexpected record of {length} bytes (expected {expected}); "
            "only little-endian files written by FDS 6 are supported."
        )
    data = stream.read(length + RECORD_MARKER.size)
    if len(data) < length + RECORD_MARKER.size:
        raise EOFError
    return data[:length]


def _point_count(bounds: Bounds) -> int:
    i1, i2, j1, j2, k1, k2 = bounds
    return (i2 - i1 + 1) * (j2 - j1 + 1) * (k2 - k1 + 1)


def valid_points(entry: SliceFile) -> list[int]:
    """Positions in a frame that hold real values.

    Cell-centred slices start one cell before the first real cell on each axis that is
    not collapsed; FDS skips that layer when computing slice bounds (``DUMP_SLCF``).
    """
    i1, i2, j1, j2, k1, k2 = entry.bounds
    ranges = [range(i1, i2 + 1), range(j1, j2 + 1), range(k1, k2 + 1)]
    if entry.cell_centered:
        ranges = [r[1:] if len(r) > 1 else r for r in ranges]
    width, depth = i2 - i1 + 1, j2 - j1 + 1
    return [
        (i - i1) + width * ((j - j1) + depth * (k - k1))
        for k in ranges[2]
        for j in ranges[1]
        for i in ranges[0]
    ]


def point_location(entry: SliceFile, index: SmvIndex, position: int) -> list[float]:
    """``[x, y, z]`` of a position in a frame."""
    i1, i2, j1, j2, k1, _ = entry.bounds
    width, depth = i2 - i1 + 1, j2 - j1 + 1
    offsets = (
        position % width,
        (position // width) % depth,
        position // (width * depth),
    )
    starts = (i1, j1, k1)
    coordinates = _mesh_coordinates(entry, index)
    return [
        round(
            _point_coordinate(
                coordinates[axis], starts[axis] + offsets[axis], entry.cell_centered
            ),
            6,
        )
        for axis in range(3)
    ]


@dataclass
class Extreme:
    """Running extreme of a series: value, time and location."""

    value: float = math.nan
    time: float | None = None
    location: list[float] | None = None

    def offer(
        self, value: float, time: float, location: list[float], larger: bool
    ) -> None:
        """Keep the value when it beats the current one."""
        if math.isnan(self.value) or (
            value > self.value if larger else value < self.value
        ):
            self.value, self.time, self.location = value, time, location

    def to_dict(self) -> dict[str, object]:
        """Value, time and location, or nulls when nothing was read."""
        if math.isnan(self.value):
            return {"value": None, "time": None, "location": None}
        return {"value": self.value, "time": self.time, "location": self.location}


@dataclass(frozen=True)
class FrameStats:
    """Statistics of one output time over every mesh of a slice series."""

    time: float
    minimum: float
    maximum: float
    mean: float
    min_location: list[float]
    max_location: list[float]


def series_frames(
    series: SliceSeries, index: SmvIndex, folder: Path
) -> Iterator[FrameStats]:
    """Statistics of each output time common to every file of the series."""
    readers = [
        read_frames(_local_file(folder, entry), entry.bounds) for entry in series.files
    ]
    points = [valid_points(entry) for entry in series.files]
    for frames in zip(*readers, strict=False):
        yield _frame_stats(series, index, frames, points)


def _frame_stats(
    series: SliceSeries,
    index: SmvIndex,
    frames: tuple[tuple[float, array[float]], ...],
    points: list[list[int]],
) -> FrameStats:
    total, count = 0.0, 0
    low: tuple[float, SliceFile, int] | None = None
    high: tuple[float, SliceFile, int] | None = None
    for entry, (_, values), valid in zip(series.files, frames, points, strict=True):
        selected = [values[position] for position in valid]
        total += math.fsum(selected)
        count += len(selected)
        smallest, largest = min(selected), max(selected)
        if low is None or smallest < low[0]:
            low = (smallest, entry, valid[selected.index(smallest)])
        if high is None or largest > high[0]:
            high = (largest, entry, valid[selected.index(largest)])
    assert low is not None and high is not None  # noqa: S101 - every series has a file
    return FrameStats(
        time=round(frames[0][0], 6),
        minimum=low[0],
        maximum=high[0],
        mean=total / count,
        min_location=point_location(low[1], index, low[2]),
        max_location=point_location(high[1], index, high[2]),
    )


def _local_file(folder: Path, entry: SliceFile) -> Path:
    path = folder / entry.file_name
    if Path(entry.file_name).name != entry.file_name or not is_local_file(path, folder):
        raise SliceError(
            f"slice file {entry.file_name} listed in the .smv file is missing from the "
            "results folder; copy every CHID_*.sf file next to CHID.smv."
        )
    return path


def load_index(
    directory: str | Path, chid: str
) -> tuple[Path, SmvIndex, list[SliceSeries]]:
    """Folder, parsed ``CHID.smv`` and slice series of a case."""
    folder = Path(directory)
    if not folder.is_dir():
        raise SliceError(f"directory not found: {folder.name}")
    smv = folder / f"{chid}.smv"
    if not is_local_file(smv, folder):
        raise SliceError(
            f"no {chid}.smv in this directory. Check the CHID (&HEAD CHID of the input "
            "file) and that FDS has run in this folder."
        )
    index = parse_smv(smv)
    return folder, index, group_slices(index)


def list_slices(directory: str | Path, chid: str) -> dict[str, object]:
    """Structured slices of a case, numbered for :func:`read_slice`."""
    _, _, series = load_index(directory, chid)
    return {
        "chid": chid,
        "slices": [item.describe() for item in series],
        "note": "Give one slice number to get its statistics over time."
        if series
        else "No structured slice (&SLCF) in this case.",
    }


def read_slice(
    directory: str | Path,
    chid: str,
    number: int,
    t_start: float | None = None,
    t_end: float | None = None,
    max_times: int = DEFAULT_MAX_TIMES,
) -> dict[str, object]:
    """Minimum, maximum and mean of one slice at each output time, with extremes."""
    folder, index, all_series = load_index(directory, chid)
    series = _numbered(all_series, number)
    frames = [
        frame
        for frame in series_frames(series, index, folder)
        if (t_start is None or frame.time >= t_start)
        and (t_end is None or frame.time <= t_end)
    ]
    return {
        "chid": chid,
        **series.describe(),
        "points_per_time": sum(len(valid_points(entry)) for entry in series.files),
        "t_start": t_start,
        "t_end": t_end,
        "times_in_window": len(frames),
        **_overall(frames),
        "series_columns": ["time", "min", "max", "mean"],
        "series": [
            [frame.time, frame.minimum, frame.maximum, frame.mean]
            for frame in _downsample(frames, max_times)
        ],
        "note": "mean is the plain average of the slice points (not area weighted).",
    }


def _overall(frames: list[FrameStats]) -> dict[str, object]:
    maximum, minimum = Extreme(), Extreme()
    for frame in frames:
        maximum.offer(frame.maximum, frame.time, frame.max_location, larger=True)
        minimum.offer(frame.minimum, frame.time, frame.min_location, larger=False)
    last = frames[-1] if frames else None
    return {
        "max": maximum.to_dict(),
        "min": minimum.to_dict(),
        "last_time": None
        if last is None
        else {
            "time": last.time,
            "min": last.minimum,
            "max": last.maximum,
            "mean": last.mean,
        },
    }


Sample = TypeVar("Sample")


def _downsample(frames: list[Sample], max_times: int) -> list[Sample]:
    """At most ``max_times`` evenly spaced frames, the last one always kept."""
    if len(frames) <= max_times:
        return frames
    step = math.ceil(len(frames) / max_times)
    sampled = frames[::step]
    if sampled[-1] is not frames[-1]:
        sampled = [*sampled[: max_times - 1], frames[-1]]
    return sampled


@dataclass(frozen=True)
class _Nearest:
    """The slice point chosen for a requested location."""

    entry: SliceFile
    position: int
    location: list[float]
    distance: float


def read_slice_point(
    directory: str | Path,
    chid: str,
    number: int,
    point: list[float],
    t_start: float | None = None,
    t_end: float | None = None,
    max_times: int = DEFAULT_MAX_TIMES,
    threshold: float | None = None,
    crossing: Crossing = "above",
) -> dict[str, object]:
    """Value of one slice at the slice point nearest to ``point``, at every time.

    No interpolation: the value is the one FDS wrote at that node or cell centre. On a
    plane, the coordinate across the plane is ignored (the point is projected).
    """
    if len(point) != 3 or not all(math.isfinite(value) for value in point):
        raise SliceError("point must be three finite numbers [x, y, z] in m.")
    if threshold is not None and not math.isfinite(threshold):
        raise SliceError("threshold must be a finite number.")
    folder, index, all_series = load_index(directory, chid)
    series = _numbered(all_series, number)
    nearest = _nearest_point(series, index, point)
    rows = [
        (round(time, 6), values[nearest.position])
        for time, values in read_frames(
            _local_file(folder, nearest.entry), nearest.entry.bounds
        )
        if (t_start is None or time >= t_start) and (t_end is None or time <= t_end)
    ]
    report: dict[str, object] = {
        "chid": chid,
        **series.describe(),
        "point": point,
        "used_point": nearest.location,
        "distance_m": round(nearest.distance, 6),
        "mesh": nearest.entry.mesh,
        "t_start": t_start,
        "t_end": t_end,
        "times_in_window": len(rows),
        "statistics": _point_statistics(rows),
        "points": [list(row) for row in _downsample(rows, max_times)],
    }
    if threshold is not None:
        report["threshold"] = {
            "value": threshold,
            "crossing": crossing,
            "first_crossing_s": first_crossing(
                [time for time, _ in rows],
                [value for _, value in rows],
                threshold,
                crossing,
            ),
        }
    projected = [
        f"{AXES[axis]} = {nearest.location[axis]:.4g} m"
        for axis in _collapsed_axes(series)
        if abs(point[axis] - nearest.location[axis]) > 1e-9
    ]
    if projected:
        report["note"] = (
            f"the point was projected onto the plane {', '.join(projected)}; "
            "distance_m is measured in the plane."
        )
    return report


def _numbered(all_series: list[SliceSeries], number: int) -> SliceSeries:
    if not 1 <= number <= len(all_series):
        raise SliceError(
            f"slice {number} does not exist: this case has {len(all_series)} slices. "
            "Call again without a slice number to list them."
        )
    return all_series[number - 1]


def _collapsed_axes(series: SliceSeries) -> list[int]:
    bounds = series.files[0].bounds
    return [axis for axis in range(3) if bounds[2 * axis] == bounds[2 * axis + 1]]


def _axis_points(
    entry: SliceFile, index: SmvIndex, axis: int
) -> list[tuple[int, float]]:
    """(index, coordinate) of the valid slice points along one axis."""
    low, high = entry.bounds[2 * axis], entry.bounds[2 * axis + 1]
    positions = range(low, high + 1)
    if entry.cell_centered and len(positions) > 1:
        positions = positions[1:]
    nodes = _mesh_coordinates(entry, index)[axis]
    return [
        (position, _point_coordinate(nodes, position, entry.cell_centered))
        for position in positions
    ]


def _nearest_point(
    series: SliceSeries, index: SmvIndex, point: list[float]
) -> _Nearest:
    """Nearest slice point among the meshes whose slice extent holds ``point``."""
    collapsed = _collapsed_axes(series)
    best: _Nearest | None = None
    extents: dict[int, tuple[float, float]] = {}
    for entry in series.files:
        chosen: list[int] = []
        location: list[float] = []
        inside, squared = True, 0.0
        for axis in range(3):
            points = _axis_points(entry, index, axis)
            coordinates = [coordinate for _, coordinate in points]
            low, high = min(coordinates), max(coordinates)
            if axis not in collapsed:
                previous = extents.get(axis, (low, high))
                extents[axis] = (min(previous[0], low), max(previous[1], high))
            position, coordinate = min(
                points, key=lambda item: abs(item[1] - point[axis])
            )
            chosen.append(position)
            location.append(round(coordinate, 6))
            if axis in collapsed:
                continue
            # Half a cell of tolerance beyond the outermost slice points.
            margin = _half_spacing(coordinates)
            inside = inside and low - margin <= point[axis] <= high + margin
            squared += (coordinate - point[axis]) ** 2
        if inside and (best is None or math.sqrt(squared) < best.distance):
            best = _Nearest(
                entry, _frame_position(entry, chosen), location, math.sqrt(squared)
            )
    if best is None:
        covered = ", ".join(
            f"{AXES[axis]} from {low:.4g} to {high:.4g}"
            for axis, (low, high) in sorted(extents.items())
        )
        raise SliceError(
            f"point {point} is outside slice {series.number} ({series.location}): it "
            f"covers {covered} m."
        )
    return best


def _half_spacing(coordinates: list[float]) -> float:
    gaps = [abs(b - a) for a, b in pairwise(coordinates)]
    return max(gaps) / 2 if gaps else 0.0


def _frame_position(entry: SliceFile, chosen: list[int]) -> int:
    i1, i2, j1, j2, k1, _ = entry.bounds
    width, depth = i2 - i1 + 1, j2 - j1 + 1
    return (chosen[0] - i1) + width * ((chosen[1] - j1) + depth * (chosen[2] - k1))


def _point_statistics(rows: list[tuple[float, float]]) -> dict[str, object] | None:
    valid = [(time, value) for time, value in rows if not math.isnan(value)]
    if not valid:
        return None
    time_of_max, maximum = max(valid, key=lambda row: row[1])
    return {
        "min": min(value for _, value in valid),
        "max": maximum,
        "time_of_max": time_of_max,
        "final": valid[-1][1],
    }


@dataclass(frozen=True)
class PlaneGrid:
    """Values of one mesh of a plane slice: ``values[row][column]``.

    Columns follow the first in-plane axis, rows the second (x then y, x then z, or
    y then z).
    """

    columns: list[float]
    rows: list[float]
    values: list[list[float]]


@dataclass(frozen=True)
class Plane:
    """A plane slice at one output time, over every mesh it crosses."""

    series: SliceSeries
    axes: tuple[str, str]
    time: float
    grids: list[PlaneGrid]


def read_plane(
    directory: str | Path, chid: str, number: int, time: float | None = None
) -> Plane:
    """Values of a plane slice at the output time nearest to ``time`` (last if None)."""
    folder, index, all_series = load_index(directory, chid)
    series = _numbered(all_series, number)
    collapsed = _collapsed_axes(series)
    if len(collapsed) != 1:
        raise SliceError(
            f"slice {number} is a volume (3D) slice: only planes can be drawn. Give "
            "a plane slice; fds_read_slice lists them with their location."
        )
    in_plane = [axis for axis in range(3) if axis != collapsed[0]]
    readers = [
        read_frames(_local_file(folder, entry), entry.bounds) for entry in series.files
    ]
    chosen: tuple[tuple[float, array[float]], ...] | None = None
    for frames in zip(*readers, strict=False):
        if (
            chosen is None
            or time is None
            or abs(frames[0][0] - time) < abs(chosen[0][0] - time)
        ):
            chosen = frames
    if chosen is None:
        raise SliceError(
            f"slice {number} has no output time yet: wait for the run to write one."
        )
    grids = [
        _plane_grid(entry, index, values, in_plane)
        for entry, (_, values) in zip(series.files, chosen, strict=True)
    ]
    return Plane(
        series=series,
        axes=(AXES[in_plane[0]], AXES[in_plane[1]]),
        time=round(chosen[0][0], 6),
        grids=grids,
    )


def _plane_grid(
    entry: SliceFile, index: SmvIndex, values: array[float], in_plane: list[int]
) -> PlaneGrid:
    first, second = in_plane
    collapsed = 3 - first - second
    columns = _axis_points(entry, index, first)
    rows = _axis_points(entry, index, second)
    fixed = entry.bounds[2 * collapsed]
    grid: list[list[float]] = []
    for row_position, _ in rows:
        line: list[float] = []
        for column_position, _ in columns:
            ijk = [0, 0, 0]
            ijk[first], ijk[second], ijk[collapsed] = (
                column_position,
                row_position,
                fixed,
            )
            line.append(values[_frame_position(entry, ijk)])
        grid.append(line)
    return PlaneGrid(
        columns=[coordinate for _, coordinate in columns],
        rows=[coordinate for _, coordinate in rows],
        values=grid,
    )
