"""Study report: a Markdown document with PNG charts about 1 to 4 runs.

A study done in a chat leaves nothing once the conversation is closed; the report
gathers what an engineer checks and keeps: the cases, the input checks, how the runs
ended, the HRR against the prescribed one, the devices and the slices (ADR 0019).
The text is built here from the existing readers; writing files is the caller's job.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

from .comparison import ComparisonError, Run, find_column
from .effects import (
    ASSUMPTIONS as EFFECT_ASSUMPTIONS,
)
from .effects import (
    EffectsError,
    EffectSettings,
    assess_run_effects,
    check_settings,
)
from .fires import characteristic_diameter, find_fires, fire_cell_size
from .geometry import build_domain
from .hrrcheck import check_case
from .outfile import parse_out_file
from .parser import FDSParseError, NamelistRecord, parse_file
from .plots import PlotError, plot_effect_map, plot_plane, plot_results
from .results import (
    Crossing,
    ResultsError,
    is_local_file,
    read_activations,
    read_fds_csv,
)
from .slices import load_index, read_plane
from .summary import summarize_records
from .tenability import (
    ASSUMPTIONS,
    CRITERIA,
    IRRITANT_PPM,
    TenabilityError,
    Thresholds,
    assess_run,
    check_thresholds,
)
from .validation import validate_records

MAX_RUNS = 4
MAX_DEVICE_CHARTS = 8
MAX_SLICE_MAPS = 4
MAX_ISSUES_PER_RUN = 5
HRR_COLUMN = "HRR"
# D*/dx = 4 is the lower end of the range validated by NIST (FDS User Guide, "Mesh
# Resolution").
MIN_RESOLUTION = 4.0


class ReportError(ValueError):
    """Raised when a report cannot be written; the message says what to change."""


@dataclass(frozen=True)
class Threshold:
    """A limit for one result column, e.g. a visibility below 10 m."""

    column: str
    value: float
    crossing: Crossing = "above"


@dataclass(frozen=True)
class ReportRun:
    """One run of the study: its outputs and its input file."""

    run: Run
    input_file: Path


@dataclass
class StudyReport:
    """The Markdown text, its images by file name, and a compact summary."""

    markdown: str = ""
    images: dict[str, bytes] = field(default_factory=lambda: {})
    summary: dict[str, object] = field(default_factory=lambda: {})


@dataclass
class _Builder:
    lines: list[str] = field(default_factory=lambda: [])
    images: dict[str, bytes] = field(default_factory=lambda: {})
    notes: list[str] = field(default_factory=lambda: [])
    crossings: list[dict[str, object]] = field(default_factory=lambda: [])

    def add(self, *lines: str) -> None:
        self.lines.extend(lines)

    def image(self, name: str, png: bytes, caption: str) -> None:
        self.images[name] = png
        self.add(f"![{caption}]({name})", "")


def build_report(
    runs: list[ReportRun],
    generated: str,
    version: str,
    title: str | None = None,
    thresholds: list[Threshold] | None = None,
    tenability: Thresholds | None = None,
    effects: EffectSettings | None = None,
) -> StudyReport:
    """Assemble the report of a study; ``generated`` is the date shown in it."""
    if not 1 <= len(runs) <= MAX_RUNS:
        raise ReportError(f"give 1 to {MAX_RUNS} runs ({len(runs)} given).")
    limits = _check_thresholds(thresholds or [])
    tenability = tenability or Thresholds()
    try:
        check_thresholds(tenability)
    except TenabilityError as error:
        raise ReportError(str(error)) from error
    effects = effects or EffectSettings()
    try:
        check_settings(effects)
    except EffectsError as error:
        raise ReportError(str(error)) from error
    records = [_records(item) for item in runs]
    builder = _Builder()
    main = runs[0].run.chid
    builder.add(
        f"# {safe_title(title) if title else f'FDS study: {main}'}",
        "",
        f"Generated on {generated} by fds-mcp-server {version} from the input and "
        "output files of each run. Automatic report: the conclusions remain the "
        "engineer's.",
        "",
    )
    states = _runs_section(builder, runs, records)
    _checks_section(builder, runs, records)
    _hrr_section(builder, runs, limits)
    _device_sections(builder, runs, limits)
    _activation_section(builder, runs)
    aset = _tenability_section(builder, runs, tenability)
    _effects_section(builder, runs, effects)
    _slice_section(builder, runs[0])
    if builder.notes:
        builder.add("## Points to check", "", *[f"- {note}" for note in builder.notes])
        builder.add("")
    return StudyReport(
        markdown="\n".join(builder.lines).rstrip() + "\n",
        images=builder.images,
        summary={
            "runs": states,
            "charts": len(builder.images),
            "threshold_crossings": builder.crossings,
            "aset_s": aset,
            "points_to_check": builder.notes,
        },
    )


def _check_thresholds(thresholds: list[Threshold]) -> dict[str, Threshold]:
    limits: dict[str, Threshold] = {}
    for limit in thresholds:
        if not math.isfinite(limit.value):
            raise ReportError(f"threshold for '{limit.column}' must be finite.")
        if limit.column in limits:
            raise ReportError(f"two thresholds for '{limit.column}': keep one.")
        limits[limit.column] = limit
    return limits


def _records(item: ReportRun) -> list[NamelistRecord]:
    try:
        return parse_file(item.input_file)
    except FDSParseError as error:
        raise ReportError(
            f"{item.run.label}: {error}. Fix the input file (fds_validate_input "
            "lists the problem)."
        ) from error


def _runs_section(
    builder: _Builder, runs: list[ReportRun], records: list[list[NamelistRecord]]
) -> list[dict[str, object]]:
    builder.add(
        "## Runs",
        "",
        "| Run | CHID | Cells | Cell size (m) | T_END (s) | Prescribed peak HRR (kW) | D*/dx "
        "| State | Wall clock (s) |",
        "|---|---|---|---|---|---|---|---|---|",
    )
    states: list[dict[str, object]] = []
    for item, case in zip(runs, records, strict=True):
        state = _run_state(builder, item)
        summary = summarize_records(case)
        meshes: dict[str, object] = summary["meshes"]  # type: ignore[assignment]
        time: dict[str, object] = summary["time"]  # type: ignore[assignment]
        peak, ratio = _fire_resolution(case)
        if ratio is not None and ratio < MIN_RESOLUTION:
            builder.notes.append(
                f"{item.run.label}: D*/dx = {ratio:.1f}, below {MIN_RESOLUTION:g} "
                "(coarser than the range validated by NIST): treat its results "
                "with care or refine the mesh."
            )
        builder.add(
            f"| {item.run.label} | {item.run.chid} | {meshes['total_cells']} "
            f"| {_cell_sizes(meshes)} "
            f"| {_number(time['t_end_s'])} | {_number(peak)} | {_number(ratio, 1)} "
            f"| {state['state']} | {_number(state['wall_clock_s'])} |"
        )
        states.append(
            {"run": item.run.label, "chid": item.run.chid, "d_star_dx": ratio, **state}
        )
    builder.add("")
    return states


def _run_state(builder: _Builder, item: ReportRun) -> dict[str, object]:
    out = item.run.directory / f"{item.run.chid}.out"
    if not is_local_file(out, item.run.directory):
        builder.notes.append(f"{item.run.label}: not run yet (no {out.name}).")
        return {"state": "not started", "wall_clock_s": None}
    status = parse_out_file(out)
    if status.state != "completed":
        builder.notes.append(
            f"{item.run.label}: run {status.state} at "
            f"{_number(status.simulated_time_s)} s; its results are partial."
        )
    return {"state": status.state, "wall_clock_s": status.wall_clock_s}


def _fire_resolution(
    records: list[NamelistRecord],
) -> tuple[float | None, float | None]:
    """Total peak HRR and the smallest D*/dx of the fires."""
    domain = build_domain(records)
    fires = find_fires(records, domain)
    peaks = [fire.hrr for fire in fires if fire.hrr is not None]
    ratios: list[float] = []
    for fire in fires:
        cell = fire_cell_size(fire, domain)
        if fire.hrr is not None and cell is not None:
            ratios.append(characteristic_diameter(fire.hrr) / cell)
    return (sum(peaks) if peaks else None), (min(ratios) if ratios else None)


def _checks_section(
    builder: _Builder, runs: list[ReportRun], records: list[list[NamelistRecord]]
) -> None:
    builder.add("## Input checks", "")
    for item, case in zip(runs, records, strict=True):
        issues = validate_records(case)
        counts = {
            level: sum(issue.level == level for issue in issues)
            for level in ("error", "warning", "info")
        }
        builder.add(
            f"- {item.run.label}: {counts['error']} error(s), "
            f"{counts['warning']} warning(s), {counts['info']} info(s)."
        )
        builder.add(
            *[
                f"    - {issue.level} (line {issue.line}): {issue.message}"
                for issue in issues[:MAX_ISSUES_PER_RUN]
            ]
        )
        if counts["error"]:
            builder.notes.append(
                f"{item.run.label}: the input file has errors (see Input checks)."
            )
    builder.add("")


def _hrr_section(
    builder: _Builder, runs: list[ReportRun], limits: dict[str, Threshold]
) -> None:
    builder.add("## Heat release rate", "")
    with_hrr = _runs_with_column([item.run for item in runs], HRR_COLUMN)
    if not with_hrr:
        builder.add("No HRR output (CHID_hrr.csv) in these runs.", "")
        return
    _column_chart(builder, with_hrr, HRR_COLUMN, limits, "hrr.png")
    for item in runs:
        if item.run not in with_hrr:
            continue
        hrr_file = item.run.directory / f"{item.run.chid}_hrr.csv"
        check = check_case(item.input_file, hrr_file)
        if check.get("comparable"):
            builder.add(f"- {item.run.label}: {check['message']}")
            if check.get("verdict") != "as prescribed":
                builder.notes.append(f"{item.run.label}: {check['message']}")
        else:
            builder.add(f"- {item.run.label}: HRR not compared. {check['reason']}")
    builder.add("")


def _device_sections(
    builder: _Builder, runs: list[ReportRun], limits: dict[str, Threshold]
) -> None:
    builder.add("## Devices", "")
    columns = _device_columns(runs[0].run)
    for column in [name for name in limits if name != HRR_COLUMN]:
        if column not in columns:
            raise ReportError(
                f"threshold column '{column}' is not a device of {runs[0].run.label}. "
                "Column names are case sensitive: list them with fds_read_results."
            )
    if not columns:
        builder.add("No device output (CHID_devc.csv) in the first run.", "")
        return
    shown = columns[:MAX_DEVICE_CHARTS]
    for number, column in enumerate(shown, start=1):
        builder.add(f"### {column}", "")
        with_column = _runs_with_column([item.run for item in runs], column)
        _column_chart(builder, with_column, column, limits, f"device_{number}.png")
    if len(columns) > len(shown):
        builder.add(
            f"{len(columns) - len(shown)} more devices are not drawn: "
            f"{', '.join(columns[len(shown) :])}.",
            "",
        )


CRITERION_TITLES = {
    "visibility": "Visibility",
    "temperature": "Temperature",
    "radiant_flux": "Radiant flux",
    "fed": "FED",
    "fec": "FEC",
}


def _tenability_section(
    builder: _Builder, runs: list[ReportRun], thresholds: Thresholds
) -> dict[str, float | None]:
    """ASET of each run: first time per criterion, with the values and assumptions."""
    limits = {**IRRITANT_PPM, **thresholds.irritant_ppm}
    irritants = ", ".join(f"{name} {value:g}" for name, value in limits.items())
    builder.add(
        "## Tenability (ASET)",
        "",
        f"Limits: visibility below {thresholds.visibility_m:g} m, gas temperature "
        f"above {thresholds.temperature_c:g} °C, radiant flux above "
        f"{thresholds.radiant_flux_kw_m2:g} kW/m², FED above {thresholds.fed:g}, "
        f"FEC above {thresholds.fec:g} (F_i in ppm: {irritants}). First time (s) "
        "each limit is reached at any device; ASET is the earliest.",
        "",
        "| Run | "
        + " | ".join(CRITERION_TITLES[name] for name in CRITERIA)
        + " | ASET |",
        "|---" * (len(CRITERIA) + 2) + "|",
    )
    asets: dict[str, float | None] = {}
    for item in runs:
        run = item.run
        try:
            result = assess_run(run.directory, run.chid, item.input_file, thresholds)
        except TenabilityError as error:
            builder.add(f"| {run.label} |" + " |" * len(CRITERIA) + " not assessed |")
            builder.notes.append(f"{run.label}: tenability not assessed, {error}")
            continue
        criteria = cast(list[dict[str, object]], result["criteria"])
        cells = [_criterion_cell(criterion) for criterion in criteria]
        aset = result["aset_s"]
        asets[run.label] = aset if isinstance(aset, float) else None
        builder.add(f"| {run.label} | {' | '.join(cells)} | {_aset_cell(result)} |")
    builder.add(
        "",
        '"no device": the run has no device for this criterion '
        "(fds_check_tenability gives the records to add).",
        "",
        "Assumptions (reviewed by the engineer):",
        "",
        *[f"- {assumption}" for assumption in ASSUMPTIONS],
        "",
    )
    return asets


def _effects_section(
    builder: _Builder, runs: list[ReportRun], settings: EffectSettings
) -> None:
    """Effect distances of the runs that have target devices, map of the first."""
    rows: list[str] = []
    figure: tuple[bytes, str] | None = None
    for item in runs:
        run = item.run
        try:
            result = assess_run_effects(
                run.directory, run.chid, item.input_file, settings
            )
        except EffectsError as error:
            if "no burning surface" in str(error):
                builder.notes.append(
                    f"{run.label}: effect distances not assessed, {error}"
                )
            continue
        thresholds = cast(list[dict[str, object]], result["thresholds"])
        assessed = [entry for entry in thresholds if entry["sectors"]]
        if not assessed:
            continue
        for entry in assessed:
            rows.append(f"| {run.label} | {entry['label']} | {_farthest(entry)} |")
        if figure is None:
            chart = plot_effect_map(result, f"Effect distances: {run.chid}")
            figure = (chart.png, run.label)
    if not rows or figure is None:
        return
    builder.add(
        "## Effect distances",
        "",
        "Farthest distance (m, from the fire origin) at which each threshold is "
        'reached, and its direction (degrees from +x towards +y); "+" when the '
        "farthest device still reaches it. Thermal thresholds: "
        f"{', '.join(f'{value:g}' for value in sorted(settings.thermal_kw_m2))} kW/m² "
        "(arrêté du 29 septembre 2005).",
        "",
        "| Run | Threshold | Distance (direction) |",
        "|---|---|---|",
        *rows,
        "",
    )
    builder.image("effects.png", figure[0], f"Effect distances, {figure[1]}")
    builder.add(
        "Assumptions (reviewed by the engineer):",
        "",
        *[f"- {assumption}" for assumption in EFFECT_ASSUMPTIONS],
        "",
    )


def _farthest(entry: dict[str, object]) -> str:
    sectors = cast(list[dict[str, object]], entry["sectors"])
    reached = [sector for sector in sectors if sector["distance_m"] is not None]
    if not reached:
        return "not reached at any device"
    far = max(reached, key=lambda sector: float(str(sector["distance_m"])))
    plus = "+" if far["beyond_last_device"] else ""
    return f"{_number(far['distance_m'])}{plus} ({_number(far['direction_deg'])}°)"


def _criterion_cell(criterion: dict[str, object]) -> str:
    if not criterion["locations"]:
        return "no device"
    time = criterion["first_time_s"]
    if time is None:
        return "not reached"
    return f"{_number(time)} ({criterion['first_location']})"


def _aset_cell(result: dict[str, object]) -> str:
    aset = result["aset_s"]
    if aset is None:
        return f"> {_number(result['end_time_s'])}"
    return f"**{_number(aset)}**"


MAX_ACTIVATIONS_SHOWN = 10


def _activation_section(builder: _Builder, runs: list[ReportRun]) -> None:
    """Detectors, sprinklers and timers that switched on, from CHID_devc_ctrl_log.csv."""
    found = [
        (item.run, log)
        for item in runs
        if (log := read_activations(item.run.directory, item.run.chid))
    ]
    if not found:
        return
    builder.add(
        "## Activations",
        "",
        "| Run | Time (s) | Type | ID | Value |",
        "|---|---|---|---|---|",
    )
    for run, log in found:
        switched = [entry for entry in log if entry["activated"]]
        for entry in switched[:MAX_ACTIVATIONS_SHOWN]:
            value = f"{_number(entry['value'])} {entry['unit']}".strip()
            builder.add(
                f"| {run.label} | {_number(entry['time_s'])} | {entry['type']} | "
                f"{entry['id']} | {value} |"
            )
    builder.add("")


def _device_columns(run: Run) -> list[str]:
    path = run.directory / f"{run.chid}_devc.csv"
    if not is_local_file(path, run.directory):
        return []
    try:
        return read_fds_csv(path).names[1:]
    except ResultsError as error:
        raise ReportError(f"{run.label}: {error}") from error


def _runs_with_column(runs: list[Run], column: str) -> list[Run]:
    found: list[Run] = []
    for run in runs:
        try:
            find_column(run, column)
        except ComparisonError:
            continue
        found.append(run)
    return found


def _column_chart(
    builder: _Builder,
    runs: list[Run],
    column: str,
    limits: dict[str, Threshold],
    image: str,
) -> None:
    limit = limits.get(column)
    try:
        chart = plot_results(
            runs,
            [column],
            threshold=None if limit is None else limit.value,
            crossing="above" if limit is None else limit.crossing,
        )
    except (PlotError, ComparisonError) as error:
        builder.add(f"Not drawn: {error}", "")
        return
    unit = str(chart.summary["unit"])
    builder.image(image, chart.png, f"{column} over time")
    header = f"| Run | Max ({unit}) | Time of max (s) | Final ({unit}) |"
    if limit is not None:
        sign = ">=" if limit.crossing == "above" else "<="
        header += f" First time {sign} {limit.value:g} {unit} (s) |"
    builder.add(header, "|---" * (header.count("|") - 1) + "|")
    curves: list[dict[str, object]] = chart.summary["curves"]  # type: ignore[assignment]
    for curve in curves:
        row = (
            f"| {curve['run']} | {_number(curve['max'])} "
            f"| {_number(curve['time_of_max'])} | {_number(curve['final'])} |"
        )
        if limit is not None:
            crossing = curve["first_crossing_s"]
            row += f" {_number(crossing) if crossing is not None else 'never'} |"
            builder.crossings.append(
                {
                    "run": curve["run"],
                    "column": column,
                    "threshold": limit.value,
                    "first_crossing_s": crossing,
                }
            )
        builder.add(row)
    builder.add("")


def _slice_section(builder: _Builder, item: ReportRun) -> None:
    builder.add("## Slices", "")
    try:
        _, _, series = load_index(item.run.directory, item.run.chid)
    except ResultsError:
        builder.add(f"No slice output for {item.run.label}.", "")
        return
    planes = [entry for entry in series if entry.location != "volume"]
    if not planes:
        builder.add(f"No plane slice in {item.run.label}.", "")
        return
    builder.add(f"Last output time of {item.run.label}.", "")
    for entry in planes[:MAX_SLICE_MAPS]:
        try:
            chart = plot_plane(
                read_plane(item.run.directory, item.run.chid, entry.number)
            )
        except (PlotError, ResultsError) as error:
            builder.add(f"Slice {entry.number} not drawn: {error}", "")
            continue
        caption = f"{entry.quantity}, {entry.location}"
        builder.add(f"### {caption}", "")
        builder.image(f"slice_{entry.number}.png", chart.png, caption)
    if len(planes) > MAX_SLICE_MAPS:
        builder.add(f"{len(planes) - MAX_SLICE_MAPS} more plane slices not drawn.", "")


def _cell_sizes(meshes: dict[str, object]) -> str:
    smallest = _number(meshes["min_cell_size_m"])
    largest = _number(meshes["max_cell_size_m"])
    return smallest if smallest == largest else f"{smallest} to {largest}"


def _number(value: object, digits: int = 3) -> str:
    """Compact number for tables: 3 significant digits, n/a when unknown."""
    if value is None:
        return "n/a"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if digits == 1:
            return f"{value:.1f}"
        return f"{value:.{digits}g}"
    return str(value)


def safe_title(title: str) -> str:
    """A title on one line, without Markdown control characters."""
    return " ".join(re.sub(r"[#|]", " ", title).split())


REPORT_FILE = "report.md"


def report_folder(run: Run) -> Path:
    """Folder of a study's report: ``CHID_report`` next to the main case."""
    return run.directory / f"{run.chid}_report"


def save_report(report: StudyReport, folder: Path) -> list[Path]:
    """Write the report and its images, replacing those of an earlier report.

    The folder belongs to the report: one holding anything else (another file, a
    subfolder) is refused rather than mixed with the report.
    """
    if folder.exists():
        if not folder.is_dir():
            raise ReportError(f"{folder.name} exists and is not a folder: move it.")
        foreign = [
            entry.name
            for entry in folder.iterdir()
            if not (entry.is_file() and _is_report_file(entry.name))
        ]
        if foreign:
            raise ReportError(
                f"{folder.name} holds other files ({', '.join(sorted(foreign)[:3])}): "
                "move them, the report folder is rewritten on each report."
            )
        for entry in folder.iterdir():
            entry.unlink()
    folder.mkdir(exist_ok=True)
    written = [folder / REPORT_FILE]
    written[0].write_text(report.markdown, encoding="utf-8")
    for name, png in report.images.items():
        path = folder / name
        path.write_bytes(png)
        written.append(path)
    return written


def _is_report_file(name: str) -> bool:
    return name == REPORT_FILE or name.endswith(".png")
