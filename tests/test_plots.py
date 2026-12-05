"""PNG charts of results and slices (plots module)."""

from __future__ import annotations

import math
import struct
from pathlib import Path
from typing import Any

import pytest

from fds_mcp.comparison import Run
from fds_mcp.plots import PlotError, plot_plane, plot_results
from fds_mcp.slices import read_plane

from .conftest import SLICES_DIR

DEVC = """\
s,C,m,C
Time,TC,VIS,TC2
0.0,20.0,30.0,20.0
10.0,40.0,20.0,30.0
20.0,80.0,10.0,50.0
30.0,60.0,5.0,45.0
"""
HRR = """\
s,kW
Time,HRR
0.0,0.0
10.0,100.0
"""


def _run(tmp_path: Path, name: str) -> Run:
    folder = tmp_path / name
    folder.mkdir()
    (folder / f"{name}_devc.csv").write_text(DEVC, encoding="utf-8")
    (folder / f"{name}_hrr.csv").write_text(HRR, encoding="utf-8")
    return Run(label=f"{name}/{name}.fds", directory=folder, chid=name)


def _png_size(png: bytes) -> tuple[int, int]:
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    width, height = struct.unpack(">II", png[16:24])
    return width, height


def test_curves_of_one_run(tmp_path: Path) -> None:
    chart = plot_results([_run(tmp_path, "a")], ["TC", "TC2"])
    assert _png_size(chart.png) == (800, 450)
    summary: Any = chart.summary
    assert summary["unit"] == "C"
    assert [curve["label"] for curve in summary["curves"]] == ["TC", "TC2"]
    assert summary["curves"][0]["max"] == 80.0
    assert summary["curves"][0]["time_of_max"] == 20.0
    assert "threshold" not in summary


def test_curves_of_several_runs_with_a_threshold(tmp_path: Path) -> None:
    runs = [_run(tmp_path, "coarse"), _run(tmp_path, "fine")]
    chart = plot_results(runs, ["VIS"], t_end=25.0, threshold=10.0, crossing="below")
    summary: Any = chart.summary
    assert summary["threshold"] == {"value": 10.0, "crossing": "below"}
    curves = summary["curves"]
    assert [curve["label"] for curve in curves] == [
        "coarse/coarse.fds",
        "fine/fine.fds",
    ]
    assert curves[0]["first_crossing_s"] == 20.0
    assert curves[0]["time_range_s"] == [0.0, 20.0]
    both: Any = plot_results(runs, ["TC", "TC2"]).summary
    assert both["curves"][-1]["label"] == "TC2, fine/fine.fds"


def test_curve_errors(tmp_path: Path) -> None:
    run = _run(tmp_path, "a")
    with pytest.raises(PlotError, match="different units"):
        plot_results([run], ["TC", "HRR"])
    with pytest.raises(PlotError, match="1 to 4 runs"):
        plot_results([], ["TC"])
    with pytest.raises(PlotError, match="1 to 4 columns"):
        plot_results([run], [])
    with pytest.raises(PlotError, match="more than 8 curves"):
        plot_results([run, run, run], ["TC", "TC2", "VIS"])
    with pytest.raises(PlotError, match="given twice"):
        plot_results([run], ["TC", "TC"])
    with pytest.raises(PlotError, match="no value of 'TC'"):
        plot_results([run], ["TC"], t_start=100.0)
    with pytest.raises(PlotError, match="not found"):
        plot_results([run], ["NOPE"])
    with pytest.raises(PlotError, match="finite"):
        plot_results([run], ["TC"], threshold=math.inf)


def test_slice_map() -> None:
    chart = plot_plane(read_plane(SLICES_DIR, "slices", 1, time=0.75))
    assert _png_size(chart.png) == (800, 450)
    summary: Any = chart.summary
    assert summary["location"] == "y = 0.4 m"
    assert summary["max"] == pytest.approx(515.51904296875)
    assert summary["color_scale"] == [summary["min"], summary["max"]]
    assert summary["meshes"] == 2


def test_slice_map_with_a_fixed_or_flat_scale() -> None:
    plane = read_plane(SLICES_DIR, "slices", 2, time=0.0)
    flat: Any = plot_plane(plane).summary
    assert flat["color_scale"][1] - flat["color_scale"][0] >= 1.0
    fixed: Any = plot_plane(plane, value_min=0.0, value_max=30.0).summary
    assert fixed["color_scale"] == [0.0, 30.0]


def test_slice_map_without_finite_values() -> None:
    plane = read_plane(SLICES_DIR, "slices", 2)
    for grid in plane.grids:
        for line in grid.values:
            line[:] = [math.nan] * len(line)
    with pytest.raises(PlotError, match="no finite value"):
        plot_plane(plane)
