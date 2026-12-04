"""Simulation speed and remaining wall-clock time from ``CHID_steps.csv``.

FDS 6.11 writes one row per diagnostic time step: ``Time Step, Wall Time`` (ISO 8601
with milliseconds and offset), ``Step Size, Simulation Time, CPU Time`` (checked with
FDS 6.11.2). A restart appends to the file after a pause, so the speed is the median of
the most recent intervals rather than an average over the file.
"""

from __future__ import annotations

import math
import statistics
from datetime import datetime
from itertools import pairwise
from pathlib import Path

DEFAULT_TAIL_BYTES = 16384
RECENT_INTERVALS = 10
WALL_COLUMN = 1
SIMULATED_COLUMN = 3

Step = tuple[datetime, float]


def read_recent_steps(path: Path, max_bytes: int = DEFAULT_TAIL_BYTES) -> list[Step]:
    """(wall time, simulated time) of the last rows; only the end of the file is read."""
    try:
        with path.open("rb") as file:
            size = file.seek(0, 2)
            file.seek(max(0, size - max_bytes))
            tail = file.read().decode("utf-8", errors="replace")
    except FileNotFoundError:
        return []
    lines = tail.splitlines()
    if max_bytes < size:
        lines = lines[1:]  # the first line read is probably cut
    rows = [_row(line) for line in lines]
    return [row for row in rows if row is not None]


def _row(line: str) -> Step | None:
    cells = line.split(",")
    if len(cells) <= SIMULATED_COLUMN:
        return None
    try:
        wall = datetime.fromisoformat(cells[WALL_COLUMN].strip())
        simulated = float(cells[SIMULATED_COLUMN])
    except ValueError:
        return None
    return wall, simulated


def simulation_speed(rows: list[Step]) -> float | None:
    """Simulated seconds per wall-clock second over the last intervals (median)."""
    rates: list[float] = []
    for (wall_0, simulated_0), (wall_1, simulated_1) in pairwise(rows):
        elapsed = (wall_1 - wall_0).total_seconds()
        # Rows written in the same millisecond carry no speed information.
        if elapsed > 0:
            rates.append((simulated_1 - simulated_0) / elapsed)
    recent = rates[-RECENT_INTERVALS:]
    if not recent:
        return None
    speed = statistics.median(recent)
    return speed if speed > 0 and math.isfinite(speed) else None


def remaining_wall_time(
    rows: list[Step], simulated: float | None, end: float | None
) -> float | None:
    """Estimated wall-clock seconds until ``end`` at the recent speed."""
    speed = simulation_speed(rows)
    if speed is None or simulated is None or end is None:
        return None
    return max(0.0, end - simulated) / speed
