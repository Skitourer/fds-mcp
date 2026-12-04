"""Static checks of an FDS input file, run before spending hours of CPU on it.

Each check returns :class:`Issue` objects with a level (``error``: FDS would stop or
silently ignore something; ``warning``: probably a mistake; ``info``: worth knowing)
and the line number of the record concerned.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

from .fires import characteristic_diameter, find_fires, resolution_category
from .geometry import (
    Domain,
    build_domain,
    is_plane,
    multipliers,
    normalise_box,
    replicate,
)
from .parser import FDSParseError, NamelistRecord, base_name, parse_file
from .reference import PREDEFINED_SURF_IDS, load_reference

Level = Literal["error", "warning", "info"]
LEVELS: tuple[Level, ...] = ("error", "warning", "info")
MAX_SUMMARY_ISSUES = 20
MAX_REPORTED_ISSUES = 100

# Parameters that refer to the ID of another record, mapped to that record's group.
REFERENCE_TARGETS = {
    "SURF_ID": "SURF",
    "SURF_IDS": "SURF",
    "SURF_ID6": "SURF",
    "MATL_ID": "MATL",
    "PROP_ID": "PROP",
    "CTRL_ID": "CTRL",
    "DEVC_ID": "DEVC",
    "PART_ID": "PART",
    "MULT_ID": "MULT",
}
# Groups whose IDs must be unique (RAMP lines repeat their ID on purpose).
UNIQUE_ID_GROUPS = ("SURF", "MATL", "PROP", "CTRL", "DEVC", "PART", "MULT", "MESH")
# The FDS User Guide ("Multiple Meshes") asks for a comparable number of cells per MPI
# process but gives no figure. Project choice: report when the largest process holds
# at least 1.5 times the mean load, i.e. processes idle a third of each time step on
# average.
IMBALANCE_RATIO = 1.5
# VENT placement keywords that replace XB (whole domain or mesh face, or a plane).
VENT_PLACEMENT_KEYWORDS = ("DB", "MB", "PBX", "PBY", "PBZ")


@dataclass(frozen=True)
class Issue:
    """One finding of the validation."""

    level: str
    code: str
    message: str
    line: int | None = None
    group: str | None = None

    def describe(self) -> str:
        """One-line human-readable form."""
        where = f"line {self.line}" if self.line is not None else "file"
        group = f" &{self.group}" if self.group else ""
        return f"[{self.level}] {where}{group}: {self.message}"


def validate_file(path: str | Path, min_level: Level = "info") -> dict[str, object]:
    """Parse and check an FDS input file; return the structured report.

    ``min_level`` keeps only issues at that level or more severe in ``issues`` and in
    the summary; ``counts`` always covers every issue.
    """
    try:
        records = parse_file(path)
    except FDSParseError as error:
        issue = Issue("error", "parse-error", error.reason, error.line)
        return build_report(path, [issue], min_level)
    return build_report(path, validate_records(records), min_level)


def validate_records(records: list[NamelistRecord]) -> list[Issue]:
    """Run every check on already-parsed records."""
    domain = build_domain(records)
    issues: list[Issue] = []
    issues += check_known_names(records)
    issues += check_required_records(records)
    issues += check_domain(records, domain)
    issues += check_references(records)
    issues += check_duplicate_ids(records)
    issues += check_resolution(records, domain)
    issues += check_mesh_balance(domain)
    return sorted(
        issues, key=lambda issue: (LEVELS.index(issue.level), issue.line or 0)
    )


def build_report(
    path: str | Path, issues: list[Issue], min_level: Level = "info"
) -> dict[str, object]:
    """Assemble the report: counts, the kept issues (bounded) and a readable summary."""
    counts = {level: sum(issue.level == level for issue in issues) for level in LEVELS}
    kept = [i for i in issues if LEVELS.index(i.level) <= LEVELS.index(min_level)]
    report: dict[str, object] = {
        "path": str(path),
        "fds_reference_version": load_reference().fds_version,
        "valid": counts["error"] == 0,
        "counts": counts,
        "issues": [asdict(issue) for issue in kept[:MAX_REPORTED_ISSUES]],
        "summary": summarize_issues(Path(path).name, counts, kept),
    }
    if len(kept) > MAX_REPORTED_ISSUES:
        report["issues_omitted"] = len(kept) - MAX_REPORTED_ISSUES
    return report


def summarize_issues(name: str, counts: dict[str, int], issues: list[Issue]) -> str:
    """Readable text: verdict, counts, then the first issues (errors first)."""
    verdict = "FAILED" if counts["error"] else "OK"
    lines = [
        f"{name}: {verdict} - {counts['error']} error(s), "
        f"{counts['warning']} warning(s), {counts['info']} info(s)"
    ]
    lines += [issue.describe() for issue in issues[:MAX_SUMMARY_ISSUES]]
    if len(issues) > MAX_SUMMARY_ISSUES:
        lines.append(f"... {len(issues) - MAX_SUMMARY_ISSUES} more in 'issues'.")
    return "\n".join(lines)


def check_known_names(records: list[NamelistRecord]) -> list[Issue]:
    """Unknown groups or parameters make FDS stop while reading the input."""
    reference = load_reference()
    issues: list[Issue] = []
    for record in records:
        if not reference.is_known_group(record.group):
            issues.append(
                Issue(
                    "error",
                    "unknown-group",
                    f"unknown namelist group &{record.group}",
                    record.line,
                    record.group,
                )
            )
            continue
        for key in record.params:
            if not reference.is_known_parameter(record.group, base_name(key)):
                line = record.param_lines.get(key, record.line)
                issues.append(
                    Issue(
                        "error",
                        "unknown-parameter",
                        f"unknown parameter {key} for &{record.group}",
                        line,
                        record.group,
                    )
                )
    return issues


def check_required_records(records: list[NamelistRecord]) -> list[Issue]:
    """HEAD, TIME with T_END and at least one MESH."""
    issues: list[Issue] = []
    heads = _of_group(records, "HEAD")
    times = _of_group(records, "TIME")
    if not heads:
        issues.append(
            Issue(
                "warning",
                "missing-head",
                "no &HEAD: CHID defaults to the input file name",
                group="HEAD",
            )
        )
    elif heads[0].text("CHID") is None:
        issues.append(
            Issue(
                "warning",
                "missing-chid",
                "&HEAD has no CHID: output files are named after the input file",
                heads[0].line,
                "HEAD",
            )
        )
    if len(heads) > 1:
        issues.append(
            Issue(
                "warning",
                "duplicate-head",
                "several &HEAD records: only the first is used",
                heads[1].line,
                "HEAD",
            )
        )
    if not times:
        issues.append(
            Issue(
                "warning",
                "missing-time",
                "no &TIME: the simulation stops at the default T_END = 1 s",
                group="TIME",
            )
        )
    elif times[0].number("T_END") is None:
        issues.append(
            Issue(
                "warning",
                "missing-t-end",
                "T_END not set: FDS uses the default 1 s",
                times[0].line,
                "TIME",
            )
        )
    else:
        t_end = times[0].number("T_END") or 0.0
        t_begin = times[0].number("T_BEGIN") or 0.0
        if t_end < t_begin:
            issues.append(
                Issue(
                    "error",
                    "negative-duration",
                    f"T_END ({t_end}) is before T_BEGIN ({t_begin})",
                    times[0].line,
                    "TIME",
                )
            )
    if not _of_group(records, "MESH"):
        issues.append(
            Issue(
                "error",
                "missing-mesh",
                "no &MESH: the computational domain is undefined",
                group="MESH",
            )
        )
    return issues


def check_domain(records: list[NamelistRecord], domain: Domain) -> list[Issue]:
    """Obstructions, vents and devices must lie inside the meshes."""
    issues = [Issue("info", "domain-note", note) for note in domain.notes]
    if not domain.meshes:
        return issues
    mults = multipliers(records)
    for record in records:
        if record.group == "OBST":
            issues += _check_obstruction(record, domain, mults)
        elif record.group == "VENT":
            issues += _check_vent(record, domain, mults)
        elif record.group == "DEVC":
            issues += _check_device(record, domain, mults)
    return issues


def _check_obstruction(
    record: NamelistRecord, domain: Domain, mults: dict[str, NamelistRecord]
) -> list[Issue]:
    xb_values = record.numbers("XB", 6)
    if xb_values is None:
        return []
    boxes = replicate(normalise_box(xb_values), record, mults)
    label = _label(record)
    if not any(domain.overlaps(box) for box in boxes):
        return [
            Issue(
                "warning",
                "obst-outside",
                f"OBST{label} lies outside every mesh: FDS discards it",
                record.line,
                "OBST",
            )
        ]
    if not all(domain.contains_box(box) for box in boxes if domain.overlaps(box)):
        return [
            Issue(
                "info",
                "obst-partly-outside",
                f"OBST{label} extends beyond the meshes: FDS cuts it",
                record.line,
                "OBST",
            )
        ]
    return []


def _check_vent(
    record: NamelistRecord, domain: Domain, mults: dict[str, NamelistRecord]
) -> list[Issue]:
    if any(keyword in record.params for keyword in VENT_PLACEMENT_KEYWORDS):
        return []
    xb_values = record.numbers("XB", 6)
    label = _label(record)
    if xb_values is None:
        return [
            Issue(
                "error",
                "vent-no-xb",
                f"VENT{label} has no XB (nor DB, MB, PBX/PBY/PBZ)",
                record.line,
                "VENT",
            )
        ]
    box = normalise_box(xb_values)
    if not is_plane(box):
        return [
            Issue(
                "error",
                "vent-not-plane",
                f"VENT{label} XB must be a plane (exactly one zero dimension)",
                record.line,
                "VENT",
            )
        ]
    if not any(domain.overlaps(copy) for copy in replicate(box, record, mults)):
        return [
            Issue(
                "warning",
                "vent-outside",
                f"VENT{label} lies outside every mesh",
                record.line,
                "VENT",
            )
        ]
    return []


def _check_device(
    record: NamelistRecord, domain: Domain, mults: dict[str, NamelistRecord]
) -> list[Issue]:
    label = _label(record)
    xyz = record.numbers("XYZ", 3)
    xb_values = record.numbers("XB", 6)
    if xb_values is not None:
        boxes = replicate(normalise_box(xb_values), record, mults)
        if not any(domain.overlaps(box) for box in boxes):
            return [
                Issue(
                    "warning",
                    "devc-outside",
                    f"DEVC{label} XB lies outside every mesh",
                    record.line,
                    "DEVC",
                )
            ]
        if not all(domain.contains_box(box) for box in boxes):
            # Source/read.f90, ERROR(937): DEVC ... is partially outside of the domain.
            return [
                Issue(
                    "error",
                    "devc-partly-outside",
                    f"DEVC{label} XB is partially outside the domain",
                    record.line,
                    "DEVC",
                )
            ]
        return []
    if xyz is not None:
        point = (xyz[0], xyz[1], xyz[2])
        if not domain.contains_point(point):
            # Source/read.f90: WARNING: DEVC ... is not within any mesh.
            return [
                Issue(
                    "warning",
                    "devc-outside",
                    f"DEVC{label} XYZ={xyz} is not within any mesh",
                    record.line,
                    "DEVC",
                )
            ]
    return []


def check_references(records: list[NamelistRecord]) -> list[Issue]:
    """IDs referenced by SURF_ID, MATL_ID, PROP_ID, CTRL_ID... must be defined."""
    defined = _defined_ids(records)
    issues: list[Issue] = []
    for record in records:
        for key in record.params:
            target = _reference_target(record.group, base_name(key))
            if target is None:
                continue
            known = defined.get(target, set())
            if target == "SURF":
                known = known | PREDEFINED_SURF_IDS
            for value in _string_values(record, key):
                if value not in known:
                    line = record.param_lines.get(key, record.line)
                    issues.append(
                        Issue(
                            "error",
                            "undefined-reference",
                            f"{key}='{value}' refers to an undefined &{target}",
                            line,
                            record.group,
                        )
                    )
        if record.group == "CTRL":
            issues += _check_ctrl_inputs(record, defined)
    return issues


def _reference_target(group: str, name: str) -> str | None:
    """Group referenced by parameter ``name`` of ``group``, or None."""
    if group == "RAMP" and name in {"DEVC_ID", "CTRL_ID"}:
        return REFERENCE_TARGETS[name]
    if group in {"SURF", "MATL"} and name == "PART_ID":
        return "PART"
    if name.startswith("RAMP_"):
        return "RAMP"
    return REFERENCE_TARGETS.get(name)


def _check_ctrl_inputs(
    record: NamelistRecord, defined: dict[str, set[str]]
) -> list[Issue]:
    """CTRL INPUT_ID may name a DEVC, a CTRL or the keyword CONSTANT."""
    known = defined.get("DEVC", set()) | defined.get("CTRL", set()) | {"CONSTANT"}
    line = record.param_lines.get("INPUT_ID", record.line)
    return [
        Issue(
            "error",
            "undefined-reference",
            f"INPUT_ID='{value}' is neither a DEVC nor a CTRL",
            line,
            "CTRL",
        )
        for value in record.strings("INPUT_ID")
        if value not in known
    ]


def check_duplicate_ids(records: list[NamelistRecord]) -> list[Issue]:
    """Two records of the same group sharing an ID make references ambiguous."""
    seen: dict[tuple[str, str], int] = {}
    issues: list[Issue] = []
    for record in records:
        record_id = record.text("ID")
        if record.group not in UNIQUE_ID_GROUPS or record_id is None:
            continue
        key = (record.group, record_id)
        if key in seen:
            issues.append(
                Issue(
                    "warning",
                    "duplicate-id",
                    f"ID '{record_id}' already used by &{record.group} at line {seen[key]}",
                    record.line,
                    record.group,
                )
            )
        else:
            seen[key] = record.line
    return issues


def check_resolution(records: list[NamelistRecord], domain: Domain) -> list[Issue]:
    """D*/dx for each burning surface, against the 4 / 10 / 16 thresholds."""
    issues: list[Issue] = []
    for fire in find_fires(records, domain):
        hrr = fire.hrr
        if hrr is None or fire.location is None:
            reason = " ".join(fire.notes) or "no burning area found."
            issues.append(
                Issue(
                    "info",
                    "resolution-unknown",
                    f"fire SURF '{fire.surf_id}': D*/dx not computed. {reason}",
                    fire.surf_line,
                    "SURF",
                )
            )
            continue
        meshes = domain.meshes_containing(fire.location)
        if not meshes:
            issues.append(
                Issue(
                    "warning",
                    "fire-outside",
                    f"fire SURF '{fire.surf_id}' is outside every mesh",
                    fire.surf_line,
                    "SURF",
                )
            )
            continue
        cell = min(mesh.max_cell_size for mesh in meshes)
        d_star = characteristic_diameter(hrr)
        ratio = d_star / cell
        level = "warning" if ratio < 4 else "info"
        message = (
            f"fire SURF '{fire.surf_id}': HRR ~ {hrr:.1f} kW "
            f"({fire.hrrpua:g} kW/m2 x {fire.area:.4g} m2), D* = {d_star:.3f} m, "
            f"dx = {cell:.4g} m, D*/dx = {ratio:.1f} ({resolution_category(ratio)})"
        )
        if ratio < 4:
            # D*/dx = 4 is the lower end of the range validated by NIST (FDS User
            # Guide, "Mesh Resolution"); 10 is the usual design aim.
            message += (
                f"; mesh too coarse for this fire: use cells of at most "
                f"{d_star / 4:.3g} m (D*/dx = 4), {d_star / 10:.3g} m for D*/dx = 10"
            )
        if fire.notes:
            message += ". " + " ".join(fire.notes)
        issues.append(Issue(level, "resolution", message, fire.surf_line, "SURF"))
    return issues


def check_mesh_balance(domain: Domain) -> list[Issue]:
    """Uneven cell counts across MPI processes, which leave most processes idle."""
    loads = domain.process_loads()
    if len(loads) < 2:
        return []
    largest, meshes = loads[0]
    mean = sum(cells for cells, _ in loads) / len(loads)
    if largest < IMBALANCE_RATIO * mean:
        return []
    idle = 1 - mean / largest
    lines = sorted({mesh.line for mesh in meshes})
    where = ", ".join(str(line) for line in lines[:5])
    message = (
        f"unbalanced meshes: the largest MPI process has {largest} cells "
        f"(MESH line {where}), {largest / mean:.1f} times the mean of "
        f"{mean:.0f} over {len(loads)} processes; the others wait about "
        f"{idle:.0%} of each time step. Split the largest mesh, or group small "
        "meshes on one process with MPI_PROCESS, so that each process has a "
        "comparable number of cells."
    )
    return [Issue("info", "mesh-imbalance", message, lines[0], "MESH")]


def _defined_ids(records: list[NamelistRecord]) -> dict[str, set[str]]:
    defined: dict[str, set[str]] = {}
    for record in records:
        record_id = record.text("ID")
        if record_id is not None:
            defined.setdefault(record.group, set()).add(record_id)
    return defined


def _string_values(record: NamelistRecord, key: str) -> Iterable[str]:
    value = record.params[key]
    items = value if isinstance(value, list) else [value]
    return [item for item in items if isinstance(item, str)]


def _of_group(records: list[NamelistRecord], group: str) -> list[NamelistRecord]:
    return [record for record in records if record.group == group]


def _label(record: NamelistRecord) -> str:
    record_id = record.text("ID")
    return f" '{record_id}'" if record_id else ""
