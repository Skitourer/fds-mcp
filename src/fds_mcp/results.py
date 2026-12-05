"""Reader for FDS spreadsheet outputs (``CHID_hrr.csv``, ``CHID_devc.csv``).

FDS writes two header rows, units then column names (FDS User Guide, "Output File
Formats"). With ``DECIMAL_SPECIFIER='COMMA'`` on &DUMP the separator becomes ``;``
and the decimal mark ``,``. With ``COLUMN_DUMP_LIMIT=T``, devices beyond ``DEVC_COLUMN_LIMIT`` go to
``CHID_1_devc.csv``, ``CHID_2_devc.csv``... (Source/dump.f90).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

RESULT_KINDS = ("hrr", "devc")
DEFAULT_PREVIEW_ROWS = 5
DEFAULT_PREVIEW_COLUMNS = 8
DEFAULT_MAX_POINTS = 200
MAX_STAT_COLUMNS = 100
MAX_CROSSING_COLUMNS = 100
MAX_ACTIVATIONS = 100

Crossing = Literal["above", "below"]


class ResultsError(ValueError):
    """Raised when result files are missing or unreadable."""


@dataclass
class CsvTable:
    """A parsed FDS CSV file: units, names and numeric rows (first column is time)."""

    path: Path
    units: list[str]
    names: list[str]
    rows: list[list[float]]

    def column(self, name: str) -> list[float]:
        """Values of one column."""
        index = self.names.index(name)
        return [row[index] for row in self.rows]


def read_fds_csv(path: Path) -> CsvTable:
    """Read an FDS CSV file with its two header rows."""
    lines = [
        line
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines()
        if line.strip()
    ]
    if len(lines) < 2:
        raise ResultsError(f"{path.name}: expected two header rows (units, names)")
    separator = ";" if lines[0].count(";") > lines[0].count(",") else ","
    units = [cell.strip() for cell in lines[0].split(separator)]
    names = [cell.strip() for cell in lines[1].split(separator)]
    if len(units) != len(names):
        raise ResultsError(f"{path.name}: unit and name rows have different lengths")
    rows: list[list[float]] = []
    for number, line in enumerate(lines[2:], start=3):
        cells = line.split(separator)
        if len(cells) != len(names):
            # A run still in progress may leave a truncated last line.
            if number == len(lines):
                break
            raise ResultsError(
                f"{path.name}: line {number} has {len(cells)} values, expected {len(names)}"
            )
        rows.append([_to_float(cell, separator) for cell in cells])
    return CsvTable(path=path, units=units, names=names, rows=rows)


def _to_float(cell: str, separator: str) -> float:
    text = cell.strip()
    if separator == ";":
        text = text.replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return math.nan


def result_files(
    directory: Path, chid: str, kinds: tuple[str, ...] = RESULT_KINDS
) -> dict[str, list[Path]]:
    """Locate the hrr and/or devc files of a case, split devc files included."""
    found: dict[str, list[Path]] = {}
    for kind in kinds:
        single = directory / f"{chid}_{kind}.csv"
        pattern = re.compile(rf"{re.escape(chid)}_(\d+)_{kind}\.csv")
        numbered: list[tuple[int, Path]] = []
        for path in directory.iterdir():
            match = pattern.fullmatch(path.name)
            if match is not None:
                numbered.append((int(match.group(1)), path))
        candidates = [single, *(path for _, path in sorted(numbered))]
        paths = [path for path in candidates if is_local_file(path, directory)]
        if paths:
            found[kind] = paths
    return found


def is_local_file(path: Path, directory: Path) -> bool:
    """A regular file really located in ``directory``.

    Symbolic links pointing elsewhere are ignored, so the workspace confinement of the
    directory also holds for the files read from it.
    """
    return path.is_file() and path.resolve().parent == directory.resolve()


def column_statistics(table: CsvTable, index: int) -> dict[str, object]:
    """Min, max (with its time), final value of one column; NaN values skipped."""
    times = [row[0] for row in table.rows]
    values = [row[index] for row in table.rows]
    valid = [
        (time, value)
        for time, value in zip(times, values, strict=True)
        if not math.isnan(value)
    ]
    stats: dict[str, object] = {"name": table.names[index], "unit": table.units[index]}
    if not valid:
        return {**stats, "min": None, "max": None, "time_of_max": None, "final": None}
    time_of_max, maximum = max(valid, key=lambda pair: pair[1])
    return {
        **stats,
        "min": min(value for _, value in valid),
        "max": maximum,
        "time_of_max": time_of_max,
        "final": valid[-1][1],
    }


def describe_table(
    table: CsvTable, kind: str, preview_rows: int, preview_columns: int
) -> dict[str, object]:
    """Columns with statistics and a bounded preview (first and last rows)."""
    times = [row[0] for row in table.rows]
    stat_indices = range(1, min(len(table.names), MAX_STAT_COLUMNS + 1))
    shown = min(len(table.names), preview_columns + 1)
    head = table.rows[:preview_rows]
    # The last rows never repeat the first ones (short files, preview_rows=0).
    tail = table.rows[max(preview_rows, len(table.rows) - preview_rows) :]
    description: dict[str, object] = {
        "file": table.path.name,
        "kind": kind,
        "row_count": len(table.rows),
        "column_count": len(table.names) - 1,
        "time_range_s": [times[0], times[-1]] if times else None,
        "columns": [column_statistics(table, index) for index in stat_indices],
        "preview": {
            "columns": table.names[:shown],
            "first_rows": [row[:shown] for row in head],
            "last_rows": [row[:shown] for row in tail],
        },
    }
    if len(table.names) - 1 > MAX_STAT_COLUMNS:
        description["note"] = (
            f"statistics limited to the first {MAX_STAT_COLUMNS} columns; ask for one column by name."
        )
    return description


def first_crossing(
    times: list[float], values: list[float], threshold: float, crossing: Crossing
) -> float | None:
    """First time the values reach ``threshold``, linearly interpolated; None if never.

    ``above`` means value >= threshold, ``below`` value <= threshold. NaN values are
    skipped; a series already beyond the threshold at its first value returns that time.
    """
    previous: tuple[float, float] | None = None
    for time, value in zip(times, values, strict=True):
        if math.isnan(value):
            continue
        beyond = value >= threshold if crossing == "above" else value <= threshold
        if beyond:
            if previous is None:
                return time
            # previous is not beyond and value is, so the two values differ.
            previous_time, previous_value = previous
            fraction = (threshold - previous_value) / (value - previous_value)
            return previous_time + fraction * (time - previous_time)
        previous = (time, value)
    return None


def in_window(
    rows: list[list[float]], t_start: float | None, t_end: float | None
) -> list[list[float]]:
    """Rows whose time lies in [t_start, t_end] (either bound may be None)."""
    return [
        row
        for row in rows
        if (t_start is None or row[0] >= t_start) and (t_end is None or row[0] <= t_end)
    ]


def threshold_crossings(
    tables: list[CsvTable],
    threshold: float,
    crossing: Crossing,
    t_start: float | None,
    t_end: float | None,
) -> dict[str, object]:
    """First crossing time of every column, earliest first, bounded list."""
    reached: list[tuple[float, dict[str, object]]] = []
    never: list[dict[str, object]] = []
    for table in tables:
        window = in_window(table.rows, t_start, t_end)
        times = [row[0] for row in window]
        for index in range(1, len(table.names)):
            values = [row[index] for row in window]
            time = first_crossing(times, values, threshold, crossing)
            column: dict[str, object] = {
                "file": table.path.name,
                "name": table.names[index],
                "unit": table.units[index],
                "first_crossing_s": time,
            }
            if time is None:
                never.append(column)
            else:
                reached.append((time, column))
    # Stable sort: columns crossing at the same time keep the file order.
    reached.sort(key=lambda pair: pair[0])
    ordered = [column for _, column in reached] + never
    report: dict[str, object] = {
        "threshold": threshold,
        "crossing": crossing,
        "t_start": t_start,
        "t_end": t_end,
        "column_count": len(ordered),
        "reached_count": len(reached),
        "columns": ordered[:MAX_CROSSING_COLUMNS],
    }
    if len(ordered) > MAX_CROSSING_COLUMNS:
        report["note"] = (
            f"only the first {MAX_CROSSING_COLUMNS} columns are listed (earliest "
            "crossings first); ask for one column by name, or set file."
        )
    return report


def extract_series(
    table: CsvTable,
    column: str,
    t_start: float | None,
    t_end: float | None,
    max_points: int,
    threshold: float | None = None,
    crossing: Crossing = "above",
) -> dict[str, object]:
    """One column over a time window, evenly downsampled to ``max_points``."""
    index = table.names.index(column)
    window = in_window(table.rows, t_start, t_end)
    step = max(1, math.ceil(len(window) / max_points)) if max_points > 0 else 1
    sampled = window[::step]
    if window and sampled[-1] is not window[-1]:
        sampled.append(window[-1])
    window_table = CsvTable(table.path, table.units, table.names, window)
    series: dict[str, object] = {
        "file": table.path.name,
        "column": column,
        "unit": table.units[index],
        "t_start": t_start,
        "t_end": t_end,
        "points_in_window": len(window),
        "statistics": column_statistics(window_table, index) if window else None,
        "points": [[row[0], row[index]] for row in sampled],
    }
    if threshold is not None:
        # Every row of the window, not the downsampled points: a short peak between
        # two returned points still counts.
        series["threshold"] = {
            "value": threshold,
            "crossing": crossing,
            "first_crossing_s": first_crossing(
                [row[0] for row in window],
                [row[index] for row in window],
                threshold,
                crossing,
            ),
        }
    return series


def read_results(
    directory: str | Path,
    chid: str,
    kinds: tuple[str, ...] = RESULT_KINDS,
    column: str | None = None,
    t_start: float | None = None,
    t_end: float | None = None,
    preview_rows: int = DEFAULT_PREVIEW_ROWS,
    preview_columns: int = DEFAULT_PREVIEW_COLUMNS,
    max_points: int = DEFAULT_MAX_POINTS,
    threshold: float | None = None,
    crossing: Crossing = "above",
) -> dict[str, object]:
    """Describe the hrr and devc files of a case, or one column over a time window.

    With ``threshold``: the first time each column (or ``column``) crosses it.
    """
    if threshold is not None and not math.isfinite(threshold):
        raise ResultsError("threshold must be a finite number.")
    folder = Path(directory)
    if not folder.is_dir():
        raise ResultsError(f"directory not found: {folder.name}")
    files = result_files(folder, chid, kinds)
    if not files:
        names = " or ".join(f"{chid}_{kind}.csv" for kind in kinds)
        raise ResultsError(
            f"no {names} in this directory. Check the CHID (&HEAD CHID of the "
            "input file) and that FDS has run in this folder."
        )
    tables = [
        (kind, read_fds_csv(path)) for kind, paths in files.items() for path in paths
    ]
    report: dict[str, object] = {"directory": str(folder), "chid": chid}
    if column is None and threshold is not None:
        report["crossings"] = threshold_crossings(
            [table for _, table in tables], threshold, crossing, t_start, t_end
        )
        return report
    if column is None:
        report["files"] = [
            describe_table(table, kind, preview_rows, preview_columns)
            for kind, table in tables
        ]
        activations = read_activations(folder, chid)
        if activations is not None:
            report["activations"] = activations
        return report
    for _, table in tables:
        if column in table.names[1:]:
            report["series"] = extract_series(
                table, column, t_start, t_end, max_points, threshold, crossing
            )
            return report
    available = [name for _, table in tables for name in table.names[1:]]
    raise ResultsError(
        f"column '{column}' not found. Column names are case sensitive; "
        f"available: {', '.join(available[:50])}"
        + (f" (and {len(available) - 50} more)" if len(available) > 50 else "")
    )


def read_activations(directory: Path, chid: str) -> list[dict[str, object]] | None:
    """State changes FDS logs in CHID_devc_ctrl_log.csv: detectors, sprinklers, timers.

    Each row gives the time, DEVC or CTRL, its ID, the new state (true when
    activated) and the value that triggered it. None when the file does not exist.
    """
    path = directory / f"{chid}_devc_ctrl_log.csv"
    if not is_local_file(path, directory):
        return None
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()[1:]
    activations: list[dict[str, object]] = []
    for line in lines[:MAX_ACTIVATIONS]:
        cells = [cell.strip() for cell in line.split(",")]
        if len(cells) < 4:
            continue
        activations.append(
            {
                "time_s": _to_float(cells[0], ","),
                "type": cells[1],
                "id": cells[2],
                "activated": cells[3].upper().startswith("T"),
                "value": _to_float(cells[4], ",") if len(cells) > 4 else None,
                "unit": cells[5] if len(cells) > 5 else "",
            }
        )
    return activations
