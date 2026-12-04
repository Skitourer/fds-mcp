"""Comparison of one result column across runs (pure module)."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import pytest

from fds_mcp.comparison import ComparisonError, Run, compare_runs, interpolate

COARSE_DEVC = """\
s,C,m
Time,TC,VIS
0.0,20.0,30.0
10.0,40.0,20.0
20.0,80.0,10.0
30.0,60.0,5.0
"""
# Finer output step, 10 % hotter at every time, and a longer run (to 35 s).
FINE_DEVC = """\
s,C,m
Time,TC,VIS
0.0,22.0,30.0
5.0,33.0,25.0
10.0,44.0,20.0
15.0,66.0,15.0
20.0,88.0,10.0
25.0,77.0,7.5
30.0,66.0,5.0
35.0,55.0,4.0
"""


def _run(tmp_path: Path, name: str, devc: str) -> Run:
    folder = tmp_path / name
    folder.mkdir(exist_ok=True)
    (folder / f"{name}_devc.csv").write_text(devc, encoding="utf-8")
    return Run(label=f"{name}/{name}.fds", directory=folder, chid=name)


def _runs(tmp_path: Path) -> list[Run]:
    return [_run(tmp_path, "coarse", COARSE_DEVC), _run(tmp_path, "fine", FINE_DEVC)]


def test_interpolation_skips_missing_values_and_stays_in_range() -> None:
    times = [0.0, 10.0, 20.0, 30.0]
    values = [0.0, math.nan, 20.0, 30.0]
    result = interpolate(times, values, [0.0, 5.0, 25.0, 30.0, 40.0])
    assert result[:4] == [0.0, 5.0, 25.0, 30.0]
    assert math.isnan(result[4])


def test_runs_are_aligned_on_the_reference_times(tmp_path: Path) -> None:
    report = compare_runs(_runs(tmp_path), "TC")
    assert report["column"] == "TC" and report["unit"] == "C"
    assert report["reference"] == "coarse/coarse.fds"
    assert report["compared_range_s"] == [0.0, 30.0]
    assert report["columns"] == ["Time", "coarse/coarse.fds", "fine/fine.fds"]
    assert report["points"] == [
        [0.0, 20.0, 22.0],
        [10.0, 40.0, 44.0],
        [20.0, 80.0, 88.0],
        [30.0, 60.0, 66.0],
    ]
    runs: Any = report["runs"]
    coarse, fine = runs
    assert coarse["difference"] is None
    assert (coarse["max"], coarse["time_of_max"], coarse["final"]) == (80.0, 20.0, 60.0)
    # The fine run keeps its own statistics, beyond the compared range too.
    assert (fine["max"], fine["final"]) == (88.0, 55.0)
    assert fine["file"] == "fine_devc.csv"
    difference: Any = fine["difference"]
    assert difference["max_abs"] == pytest.approx(8.0)
    assert difference["time_of_max_abs"] == 20.0
    assert difference["mean_abs"] == pytest.approx((2 + 4 + 8 + 6) / 4)
    assert difference["max_relative_to_peak"] == pytest.approx(0.1)


def test_threshold_crossing_per_run(tmp_path: Path) -> None:
    report = compare_runs(_runs(tmp_path), "VIS", threshold=10.0, crossing="below")
    runs: Any = report["runs"]
    times = [run["first_crossing_s"] for run in runs]
    assert times == [pytest.approx(20.0), pytest.approx(20.0)]
    without = compare_runs(_runs(tmp_path), "VIS")
    without_runs: Any = without["runs"]
    assert "first_crossing_s" not in without_runs[0]


def test_time_window_and_bounded_points(tmp_path: Path) -> None:
    report = compare_runs(_runs(tmp_path), "TC", t_start=5.0, max_points=2)
    assert report["compared_range_s"] == [10.0, 30.0]
    points: Any = report["points"]
    assert len(points) == 2 and points[-1][0] == 30.0
    assert report["point_count"] == 3


def test_comparison_errors(tmp_path: Path) -> None:
    runs = _runs(tmp_path)
    with pytest.raises(
        ComparisonError, match=r"'NOPE' not found in coarse/coarse[.]fds"
    ):
        compare_runs([runs[0], _run(tmp_path, "other", COARSE_DEVC), runs[1]], "NOPE")
    other_unit = _run(tmp_path, "kelvin", COARSE_DEVC.replace("s,C,m", "s,K,m"))
    with pytest.raises(ComparisonError, match="unit"):
        compare_runs([runs[0], other_unit], "TC")
    late = _run(tmp_path, "late", "s,C\nTime,TC\n40.0,20.0\n50.0,30.0\n")
    with pytest.raises(ComparisonError, match="no common time"):
        compare_runs([runs[0], late], "TC")
    with pytest.raises(
        ComparisonError, match=r"no missing_hrr[.]csv or missing_devc[.]csv"
    ):
        compare_runs([runs[0], Run("x", tmp_path / "fine", "missing")], "TC")


def test_unreadable_or_empty_runs(tmp_path: Path) -> None:
    runs = _runs(tmp_path)
    broken = _run(tmp_path, "broken", "s,C\n")
    with pytest.raises(
        ComparisonError, match=r"broken/broken[.]fds: broken_devc[.]csv"
    ):
        compare_runs([runs[0], broken], "TC")
    with pytest.raises(ComparisonError, match="no value of 'TC' in the time window"):
        compare_runs(runs, "TC", t_start=100.0)
    with pytest.raises(ComparisonError, match="finite number"):
        compare_runs(runs, "TC", threshold=math.nan)
