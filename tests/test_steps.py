"""Speed and remaining time from CHID_steps.csv (pure)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from fds_mcp.steps import (
    read_recent_steps,
    remaining_wall_time,
    simulation_speed,
)

from .conftest import DATA_DIR

REAL_STEPS = DATA_DIR / "steps" / "real_restarted_steps.csv"
START = datetime(2026, 12, 4, 14, 0, tzinfo=timezone(timedelta(hours=1)))


def _rows(pairs: list[tuple[float, float]]) -> list[tuple[datetime, float]]:
    """(wall seconds after START, simulated time) pairs."""
    return [(START + timedelta(seconds=wall), simulated) for wall, simulated in pairs]


def test_real_file_with_a_restart() -> None:
    rows = read_recent_steps(REAL_STEPS)
    assert len(rows) == 39
    assert rows[-1][1] == pytest.approx(22.7)
    assert rows[-1][0] == datetime.fromisoformat("2026-12-04T14:32:49.041+01:00")
    speed = simulation_speed(rows)
    # About 0.029 s simulated every 2 ms before the stop; the restart gap (1.46 s of
    # wall time for 1.06 s simulated) must not drag the median down.
    assert speed is not None and 5.0 < speed < 30.0


def test_median_ignores_a_pause() -> None:
    pairs = [(float(second), 2.0 * second) for second in range(10)]
    pairs.append((100.0, 20.0))  # restarted after a long pause
    pairs.append((101.0, 22.0))
    speed = simulation_speed(_rows(pairs))
    assert speed == pytest.approx(2.0)
    assert remaining_wall_time(_rows(pairs), simulated=22.0, end=42.0) == (
        pytest.approx(10.0)
    )


def test_not_enough_data() -> None:
    assert simulation_speed([]) is None
    assert simulation_speed(_rows([(0.0, 0.0)])) is None
    # Same wall time (millisecond resolution) or no progress: no speed.
    assert simulation_speed(_rows([(0.0, 0.0), (0.0, 1.0)])) is None
    assert simulation_speed(_rows([(0.0, 1.0), (1.0, 1.0)])) is None
    assert remaining_wall_time([], simulated=1.0, end=2.0) is None
    assert remaining_wall_time(_rows([(0.0, 0.0), (1.0, 1.0)]), 1.0, None) is None
    assert remaining_wall_time(_rows([(0.0, 0.0), (1.0, 1.0)]), 3.0, 2.0) == 0.0


def test_only_the_end_of_a_long_file_is_read(tmp_path: Path) -> None:
    path = tmp_path / "long_steps.csv"
    lines = [",,s,s,s", "Time Step,Wall Time,Step Size,Simulation Time,CPU Time"]
    lines += [
        f"{step:8d},{(START + timedelta(seconds=step)).isoformat()}, 0.1E+00,"
        f" {step * 0.5:9.5f}, 0.1E+01"
        for step in range(1, 20001)
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    rows = read_recent_steps(path, max_bytes=2000)
    assert 0 < len(rows) < 40
    assert rows[-1][1] == pytest.approx(10000.0)
    assert simulation_speed(rows) == pytest.approx(0.5)


def test_missing_or_malformed_files(tmp_path: Path) -> None:
    assert read_recent_steps(tmp_path / "absent_steps.csv") == []
    broken = tmp_path / "broken_steps.csv"
    broken.write_text(
        "Time Step,Wall Time\n1,not a date, x, y, z\n2\n", encoding="utf-8"
    )
    assert read_recent_steps(broken) == []
