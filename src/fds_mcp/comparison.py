"""Comparison of one result column across FDS runs (fds_compare_results).

Mesh sensitivity studies and design variants compare the same device or the HRR of
several runs. Runs write at different times (``DT_DEVC``, ``DT_HRR``, mesh time
steps), so the other runs are interpolated linearly onto the times of the first run,
the reference, over the time range every run covers.
"""

from __future__ import annotations

import bisect
import math
from dataclasses import dataclass
from pathlib import Path

from .results import (
    Crossing,
    CsvTable,
    ResultsError,
    column_statistics,
    first_crossing,
    in_window,
    read_fds_csv,
    result_files,
)

DEFAULT_COMPARE_POINTS = 50


class ComparisonError(ValueError):
    """Raised when runs cannot be compared; the message says what to change."""


@dataclass(frozen=True)
class Run:
    """One run: a label for the client, its output folder and its CHID."""

    label: str
    directory: Path
    chid: str


@dataclass(frozen=True)
class _Column:
    run: Run
    table: CsvTable
    index: int
    window: list[list[float]]


def interpolate(
    times: list[float], values: list[float], at: list[float]
) -> list[float]:
    """Linear interpolation of a series at given times; NaN outside its valid range."""
    valid = [
        (time, value)
        for time, value in zip(times, values, strict=True)
        if not math.isnan(value)
    ]
    valid_times = [time for time, _ in valid]
    result: list[float] = []
    for time in at:
        position = bisect.bisect_left(valid_times, time)
        if position < len(valid) and valid_times[position] == time:
            result.append(valid[position][1])
        elif 0 < position < len(valid):
            (time_0, value_0), (time_1, value_1) = valid[position - 1], valid[position]
            result.append(
                value_0 + (value_1 - value_0) * (time - time_0) / (time_1 - time_0)
            )
        else:
            result.append(math.nan)
    return result


def find_column(run: Run, column: str) -> tuple[CsvTable, int]:
    """The CSV table of a run holding ``column`` and the column's index in it."""
    files = result_files(run.directory, run.chid)
    if not files:
        raise ComparisonError(
            f"no {run.chid}_hrr.csv or {run.chid}_devc.csv next to {run.label}: "
            "run FDS on it first (fds_run_simulation)."
        )
    for paths in files.values():
        for path in paths:
            try:
                table = read_fds_csv(path)
            except ResultsError as error:
                raise ComparisonError(f"{run.label}: {error}") from error
            if column in table.names[1:]:
                return table, table.names.index(column)
    raise ComparisonError(
        f"column '{column}' not found in {run.label}. Column names are case "
        "sensitive: list them with fds_read_results."
    )


def _columns(
    runs: list[Run], column: str, t_start: float | None, t_end: float | None
) -> list[_Column]:
    columns: list[_Column] = []
    for run in runs:
        table, index = find_column(run, column)
        window = [
            row
            for row in in_window(table.rows, t_start, t_end)
            if not math.isnan(row[index])
        ]
        if not window:
            raise ComparisonError(
                f"{run.label}: no value of '{column}' in the time window."
            )
        columns.append(_Column(run, table, index, window))
    reference_unit = columns[0].table.units[columns[0].index]
    for item in columns[1:]:
        unit = item.table.units[item.index]
        if unit != reference_unit:
            raise ComparisonError(
                f"'{column}' has unit {reference_unit} in {columns[0].run.label} but "
                f"{unit} in {item.run.label}: compare columns of the same quantity."
            )
    return columns


def _difference(
    times: list[float], reference: list[float], values: list[float]
) -> dict[str, object]:
    gaps = [
        (time, abs(value - base))
        for time, base, value in zip(times, reference, values, strict=True)
        if not math.isnan(value)
    ]
    time_of_max, largest = max(gaps, key=lambda pair: pair[1])
    peak = max(abs(value) for value in reference)
    return {
        "max_abs": largest,
        "time_of_max_abs": time_of_max,
        "mean_abs": sum(gap for _, gap in gaps) / len(gaps),
        "max_relative_to_peak": largest / peak if peak > 0 else None,
    }


def _downsample(count: int, max_points: int) -> list[int]:
    step = max(1, math.ceil(count / max(2, max_points)))
    indices = list(range(0, count, step))
    if indices[-1] != count - 1:
        indices.append(count - 1)
    return indices


def compare_runs(
    runs: list[Run],
    column: str,
    t_start: float | None = None,
    t_end: float | None = None,
    threshold: float | None = None,
    crossing: Crossing = "above",
    max_points: int = DEFAULT_COMPARE_POINTS,
) -> dict[str, object]:
    """Compare one column of several runs against the first one (the reference)."""
    if threshold is not None and not math.isfinite(threshold):
        raise ComparisonError("threshold must be a finite number.")
    columns = _columns(runs, column, t_start, t_end)
    start = max(item.window[0][0] for item in columns)
    end = min(item.window[-1][0] for item in columns)
    reference = columns[0]
    grid = [row[0] for row in reference.window if start <= row[0] <= end]
    if not grid:
        raise ComparisonError(
            "the runs have no common time in the window: check t_start, t_end and "
            "that every run has gone far enough."
        )
    aligned = [
        interpolate(
            [row[0] for row in item.window],
            [row[item.index] for row in item.window],
            grid,
        )
        for item in columns
    ]
    summaries: list[dict[str, object]] = []
    for position, item in enumerate(columns):
        statistics = column_statistics(
            CsvTable(item.table.path, item.table.units, item.table.names, item.window),
            item.index,
        )
        summary: dict[str, object] = {
            "input": item.run.label,
            "chid": item.run.chid,
            "file": item.table.path.name,
            "max": statistics["max"],
            "time_of_max": statistics["time_of_max"],
            "final": statistics["final"],
            "difference": None
            if position == 0
            else _difference(grid, aligned[0], aligned[position]),
        }
        if threshold is not None:
            summary["first_crossing_s"] = first_crossing(
                [row[0] for row in item.window],
                [row[item.index] for row in item.window],
                threshold,
                crossing,
            )
        summaries.append(summary)
    shown = _downsample(len(grid), max_points)
    return {
        "column": column,
        "unit": reference.table.units[reference.index],
        "reference": reference.run.label,
        "t_start": t_start,
        "t_end": t_end,
        "compared_range_s": [grid[0], grid[-1]],
        "point_count": len(grid),
        "runs": summaries,
        "columns": ["Time", *(item.run.label for item in columns)],
        "points": [
            [grid[index], *(values[index] for values in aligned)] for index in shown
        ],
    }
