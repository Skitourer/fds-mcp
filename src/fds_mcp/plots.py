# matplotlib's stubs leave **kwargs untyped, so every call is "partially unknown".
# pyright: reportUnknownMemberType=false
"""PNG charts of FDS results: curves over time and maps of a plane slice.

Chat clients show images a tool returns, so a user without the output files sees the
result itself (ADR 0018). Each chart comes with a compact summary of what it shows,
for clients and models that do not read images.
"""

from __future__ import annotations

import io
import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

from .comparison import ComparisonError, Run, find_column
from .results import Crossing, first_crossing, in_window
from .slices import Plane

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure

MAX_RUNS = 4
MAX_COLUMNS = 4
MAX_CURVES = 8
FIGURE_SIZE_IN = (8.0, 4.5)
DPI = 100


class PlotError(ValueError):
    """Raised when a chart cannot be drawn; the message says what to change."""


@dataclass(frozen=True)
class Chart:
    """A rendered chart and the summary of what it shows."""

    png: bytes
    summary: dict[str, object]


@dataclass(frozen=True)
class _Curve:
    run: Run
    column: str
    unit: str
    times: list[float]
    values: list[float]


def _new_figure() -> tuple[Figure, Axes]:
    # Imported here: matplotlib takes about a second to load and only charts need it.
    from matplotlib.figure import Figure

    figure = Figure(figsize=FIGURE_SIZE_IN, dpi=DPI, layout="constrained")
    return figure, figure.add_subplot()


def _png(figure: Figure) -> bytes:
    buffer = io.BytesIO()
    figure.savefig(buffer, format="png")
    return buffer.getvalue()


def _curves(
    runs: list[Run], columns: list[str], t_start: float | None, t_end: float | None
) -> list[_Curve]:
    curves: list[_Curve] = []
    for run in runs:
        for column in columns:
            table, index = find_column(run, column)
            rows = [
                row
                for row in in_window(table.rows, t_start, t_end)
                if not math.isnan(row[index])
            ]
            if not rows:
                raise PlotError(
                    f"{run.label}: no value of '{column}' in the time window."
                )
            curves.append(
                _Curve(
                    run=run,
                    column=column,
                    unit=table.units[index],
                    times=[row[0] for row in rows],
                    values=[row[index] for row in rows],
                )
            )
    units = sorted({curve.unit for curve in curves})
    if len(units) > 1:
        raise PlotError(
            f"the columns have different units ({', '.join(units)}): draw columns of "
            "the same quantity together, one chart per unit."
        )
    return curves


def _check_counts(runs: list[Run], columns: list[str]) -> None:
    if not 1 <= len(runs) <= MAX_RUNS:
        raise PlotError(f"give 1 to {MAX_RUNS} runs ({len(runs)} given).")
    if not 1 <= len(columns) <= MAX_COLUMNS:
        raise PlotError(f"give 1 to {MAX_COLUMNS} columns ({len(columns)} given).")
    if len(runs) * len(columns) > MAX_CURVES:
        raise PlotError(
            f"{len(runs)} runs x {len(columns)} columns make more than {MAX_CURVES} "
            "curves: draw fewer runs or columns per chart."
        )
    if len(set(columns)) != len(columns):
        raise PlotError("a column is given twice.")


def _label(curve: _Curve, runs: int, columns: int) -> str:
    if runs == 1:
        return curve.column
    if columns == 1:
        return curve.run.label
    return f"{curve.column}, {curve.run.label}"


def plot_results(
    runs: list[Run],
    columns: list[str],
    t_start: float | None = None,
    t_end: float | None = None,
    threshold: float | None = None,
    crossing: Crossing = "above",
) -> Chart:
    """Curves of HRR or DEVC columns over time, for one or several runs."""
    _check_counts(runs, columns)
    if threshold is not None and not math.isfinite(threshold):
        raise PlotError("threshold must be a finite number.")
    try:
        curves = _curves(runs, columns, t_start, t_end)
    except ComparisonError as error:
        raise PlotError(str(error)) from error
    unit = curves[0].unit
    figure, axes = _new_figure()
    summaries: list[dict[str, object]] = []
    for curve in curves:
        label = _label(curve, len(runs), len(columns))
        axes.plot(curve.times, curve.values, label=label)
        summaries.append(_curve_summary(curve, label, threshold, crossing))
    if threshold is not None:
        axes.axhline(threshold, color="black", linestyle="--", linewidth=1)
    axes.set_xlabel("Time (s)")
    axes.set_ylabel(f"{columns[0]} ({unit})" if len(columns) == 1 else f"({unit})")
    axes.grid(visible=True, alpha=0.3)
    if len(curves) > 1:
        axes.legend()
    summary: dict[str, object] = {
        "chart": "curves over time",
        "unit": unit,
        "curves": summaries,
    }
    if threshold is not None:
        summary["threshold"] = {"value": threshold, "crossing": crossing}
    return Chart(png=_png(figure), summary=summary)


def _curve_summary(
    curve: _Curve, label: str, threshold: float | None, crossing: Crossing
) -> dict[str, object]:
    index_of_max = max(range(len(curve.values)), key=curve.values.__getitem__)
    summary: dict[str, object] = {
        "label": label,
        "run": curve.run.label,
        "column": curve.column,
        "time_range_s": [curve.times[0], curve.times[-1]],
        "max": curve.values[index_of_max],
        "time_of_max": curve.times[index_of_max],
        "final": curve.values[-1],
    }
    if threshold is not None:
        summary["first_crossing_s"] = first_crossing(
            curve.times, curve.values, threshold, crossing
        )
    return summary


def _extent(coordinates: list[list[float]]) -> tuple[float, float]:
    flat = [value for values in coordinates for value in values]
    return min(flat), max(flat)


def plot_plane(
    plane: Plane, value_min: float | None = None, value_max: float | None = None
) -> Chart:
    """Colour map of a plane slice at one time, every mesh on the same scale."""
    finite = [
        value
        for grid in plane.grids
        for row in grid.values
        for value in row
        if math.isfinite(value)
    ]
    if not finite:
        raise PlotError("the slice has no finite value at this time.")
    low = min(finite) if value_min is None else value_min
    high = max(finite) if value_max is None else value_max
    if not low < high:
        # A uniform field (e.g. ambient temperature at t = 0) still gets a scale.
        low, high = low - 0.5, high + 0.5
    figure, axes = _new_figure()
    meshes = [
        axes.pcolormesh(
            grid.columns,
            grid.rows,
            grid.values,
            shading="nearest",
            vmin=low,
            vmax=high,
            cmap="viridis",
        )
        for grid in plane.grids
    ]
    series = plane.series
    if not series.cell_centered:
        # Node values sit on the domain boundary: keep the half cell beyond it out.
        axes.set_xlim(_extent([grid.columns for grid in plane.grids]))
        axes.set_ylim(_extent([grid.rows for grid in plane.grids]))
    figure.colorbar(meshes[0], ax=axes, label=f"{series.quantity} ({series.unit})")
    axes.set_aspect("equal")
    axes.set_xlabel(f"{plane.axes[0]} (m)")
    axes.set_ylabel(f"{plane.axes[1]} (m)")
    axes.set_title(f"{series.quantity}, {series.location}, t = {plane.time:g} s")
    return Chart(
        png=_png(figure),
        summary={
            "chart": "slice map",
            "quantity": series.quantity,
            "unit": series.unit,
            "location": series.location,
            "time": plane.time,
            "min": min(finite),
            "max": max(finite),
            "color_scale": [low, high],
            "meshes": len(plane.grids),
        },
    )


def plot_effect_map(effects: dict[str, object], title: str) -> Chart:
    """Plan map: devices coloured by peak value, effect distance outlines, origin."""
    thresholds = cast(list[dict[str, Any]], effects["thresholds"])
    targets = cast(dict[str, list[dict[str, Any]]], effects["targets"])
    origin = cast(list[float], effects["origin"])
    figure, axes = _new_figure()
    first = thresholds[0]
    key = "thermal" if first["kind"] == "thermal" else str(first["label"])
    points = targets.get(key, [])
    if points:
        xs = [
            origin[0] + p["distance_m"] * math.cos(math.radians(p["angle_deg"]))
            for p in points
        ]
        ys = [
            origin[1] + p["distance_m"] * math.sin(math.radians(p["angle_deg"]))
            for p in points
        ]
        scatter = axes.scatter(
            xs, ys, c=[p["peak"] for p in points], cmap="inferno_r", s=18
        )
        figure.colorbar(scatter, ax=axes, label=f"peak ({first['unit']})")
    drawn: list[str] = []
    for item in thresholds:
        if item["kind"] != first["kind"] or (
            item["kind"] == "toxic" and item is not first
        ):
            continue
        outline = [
            (sector["direction_deg"], sector["distance_m"])
            for sector in item["sectors"]
            if sector["distance_m"] is not None
        ]
        if not outline:
            continue
        xs = [origin[0] + d * math.cos(math.radians(a)) for a, d in outline]
        ys = [origin[1] + d * math.sin(math.radians(a)) for a, d in outline]
        if len(outline) > 2:
            xs.append(xs[0])
            ys.append(ys[0])
        axes.plot(xs, ys, marker="o", label=str(item["label"]))
        drawn.append(str(item["label"]))
    axes.plot(
        [origin[0]], [origin[1]], marker="*", color="red", markersize=12, linestyle=""
    )
    axes.set_aspect("equal", adjustable="datalim")
    axes.set_xlabel("x (m)")
    axes.set_ylabel("y (m)")
    axes.set_title(title)
    if drawn:
        axes.legend(fontsize="small")
    return Chart(
        png=_png(figure),
        summary={"title": title, "outlines": drawn, "devices": len(points)},
    )
