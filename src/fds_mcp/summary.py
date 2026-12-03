"""Compact description of an FDS case: meshes, duration, fires, devices and outputs."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from .fires import Fire, find_fires
from .geometry import Domain, Mesh, build_domain
from .parser import NamelistRecord, parse_file

MAX_LISTED_MESHES = 20
# Default T_END when &TIME is absent or does not set it (FDS User Guide, &TIME).
DEFAULT_T_END = 1.0


def summarize_file(path: str | Path) -> dict[str, object]:
    """Parse an FDS input file and describe it."""
    records = parse_file(path)
    summary = summarize_records(records)
    summary["path"] = str(path)
    return summary


def summarize_records(records: list[NamelistRecord]) -> dict[str, object]:
    """Describe already-parsed records."""
    domain = build_domain(records)
    head = _first(records, "HEAD")
    time = _first(records, "TIME")
    t_begin = (time.number("T_BEGIN") if time else None) or 0.0
    t_end_value = time.number("T_END") if time else None
    t_end = DEFAULT_T_END if t_end_value is None else t_end_value
    fires = find_fires(records, domain)
    summary: dict[str, object] = {
        "chid": head.text("CHID") if head else None,
        "title": head.text("TITLE") if head else None,
        "time": {
            "t_begin_s": t_begin,
            "t_end_s": t_end,
            "t_end_is_default": t_end_value is None,
        },
        "meshes": _describe_meshes(domain),
        "fires": [_describe_fire(fire) for fire in fires],
        "reactions": [
            record.text("FUEL") for record in records if record.group == "REAC"
        ],
        "ids": {
            group: _ids(records, group)
            for group in ("SURF", "MATL", "RAMP", "PROP", "CTRL")
        },
        "geometry_counts": {
            group: _count(records, group)
            for group in ("OBST", "VENT", "HOLE", "GEOM", "INIT")
        },
        "devices": _describe_devices(records),
        "outputs": _describe_outputs(records),
        "record_counts": dict(Counter(record.group for record in records)),
    }
    summary["text"] = _text(summary, domain, fires, records)
    return summary


def _describe_meshes(domain: Domain) -> dict[str, object]:
    sizes = [mesh.cell_size for mesh in domain.meshes]
    flat_sizes = [size for triple in sizes for size in triple]
    return {
        "count": len(domain.meshes),
        "total_cells": domain.cell_count,
        "bounding_box": domain.bounding_box,
        "min_cell_size_m": min(flat_sizes) if flat_sizes else None,
        "max_cell_size_m": max(flat_sizes) if flat_sizes else None,
        "listed": [_describe_mesh(mesh) for mesh in domain.meshes[:MAX_LISTED_MESHES]],
        "notes": domain.notes,
    }


def _describe_mesh(mesh: Mesh) -> dict[str, object]:
    return {
        "id": mesh.mesh_id,
        "line": mesh.line,
        "xb": mesh.xb,
        "ijk": mesh.ijk,
        "cells": mesh.cell_count,
        "cell_size_m": tuple(round(size, 6) for size in mesh.cell_size),
    }


def _describe_fire(fire: Fire) -> dict[str, object]:
    return {
        "surf_id": fire.surf_id,
        "line": fire.surf_line,
        "hrrpua_kw_m2": fire.hrrpua,
        "area_m2": round(fire.area, 6),
        "hrr_kw": None if fire.hrr is None else round(fire.hrr, 3),
        "objects": len(fire.objects),
        "location": fire.location,
        "notes": fire.notes,
    }


def _describe_devices(records: list[NamelistRecord]) -> dict[str, object]:
    devices = [record for record in records if record.group == "DEVC"]
    quantities = Counter(record.text("QUANTITY") or "(none)" for record in devices)
    return {"count": len(devices), "by_quantity": dict(quantities.most_common())}


def _describe_outputs(records: list[NamelistRecord]) -> dict[str, object]:
    dump = _first(records, "DUMP")
    dump_settings = (
        {
            key: value
            for key, value in dump.params.items()
            if key.startswith(("DT_", "NFRAMES"))
        }
        if dump
        else {}
    )
    return {
        "slices": _quantities(records, "SLCF"),
        "boundary_files": _quantities(records, "BNDF"),
        "isosurfaces": _quantities(records, "ISOF"),
        "profiles": _count(records, "PROF"),
        "dump": dump_settings,
    }


def _quantities(records: list[NamelistRecord], group: str) -> dict[str, int]:
    found = Counter(
        record.text("QUANTITY") or "(none)"
        for record in records
        if record.group == group
    )
    return dict(found.most_common())


def _text(
    summary: dict[str, object],
    domain: Domain,
    fires: list[Fire],
    records: list[NamelistRecord],
) -> str:
    """Readable multi-line overview."""
    lines = [f"CHID: {summary['chid']} - {summary['title'] or '(no title)'}"]
    time = _first(records, "TIME")
    t_end = time.number("T_END") if time else None
    lines.append(
        f"Duration: T_END = {t_end if t_end is not None else f'{DEFAULT_T_END} (default)'} s"
    )
    lines.append(f"Meshes: {len(domain.meshes)}, {domain.cell_count:,} cells")
    for mesh in domain.meshes[:5]:
        dx, dy, dz = mesh.cell_size
        lines.append(f"  - IJK={mesh.ijk}, cell {dx:.4g} x {dy:.4g} x {dz:.4g} m")
    if len(domain.meshes) > 5:
        lines.append(f"  ... {len(domain.meshes) - 5} more")
    for fire in fires:
        hrr = "unknown" if fire.hrr is None else f"{fire.hrr:.1f} kW"
        lines.append(
            f"Fire '{fire.surf_id}': {hrr} on {fire.area:.4g} m2 ({len(fire.objects)} object(s))"
        )
    if not fires:
        lines.append("Fires: no SURF with HRRPUA or MLRPUA")
    devices = Counter(
        record.text("QUANTITY") or "(none)"
        for record in records
        if record.group == "DEVC"
    )
    lines.append(f"Devices: {sum(devices.values())} {dict(devices.most_common())}")
    lines.append(
        f"Slices: {_quantities(records, 'SLCF')}; boundary files: {_quantities(records, 'BNDF')}"
    )
    return "\n".join(lines)


def _first(records: list[NamelistRecord], group: str) -> NamelistRecord | None:
    return next((record for record in records if record.group == group), None)


def _count(records: list[NamelistRecord], group: str) -> int:
    return sum(record.group == group for record in records)


def _ids(records: list[NamelistRecord], group: str) -> list[str]:
    ids = (record.text("ID") for record in records if record.group == group)
    return sorted({record_id for record_id in ids if record_id is not None})
