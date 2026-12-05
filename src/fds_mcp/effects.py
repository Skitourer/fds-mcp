"""Thermal and toxic effect distances around an open-air fire, from device outputs.

Outdoors a study gives, for each effect threshold, how far from the fire it is reached
in each direction. Targets are &DEVC points: radiative heat flux devices for thermal
effects, gas volume fraction devices for toxic effects. Around an origin (the fire),
devices are grouped by direction sector; in each sector the effect distance is the
farthest distance where the peak value reaches the threshold, linearly interpolated
towards the next device that does not reach it (ADR 0024).

Default thermal thresholds are those of the French arrêté du 29 septembre 2005 (annex
2) for continuous exposure: 3 kW/m² (irreversible effects), 5 kW/m² (first lethal
effects) and 8 kW/m² (significant lethal effects, domino effects on structures). Toxic
thresholds have no default: the user gives the published value of each gas for an
exposure duration (e.g. French SEI/SEL values, AEGL).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from .fires import find_fires
from .geometry import build_domain
from .parser import FDSParseError, NamelistRecord, parse_file
from .tenability import (
    PPM_PER_UNIT,
    SPECIES_ALIASES,
    Device,
    Series,
    TenabilityError,
    devices_of,
    read_device_series,
)

DEFAULT_THERMAL_KW_M2 = (3.0, 5.0, 8.0)
THERMAL_QUANTITIES = ("RADIATIVE HEAT FLUX GAS",)
MAX_THRESHOLDS = 10
MAX_SECTORS = 36
ToxicGas = Literal[
    "CO", "CO2", "HCN", "HF", "HCL", "HBR", "SO2", "NO2", "ACROLEIN", "FORMALDEHYDE"
]
THERMAL_SOURCE = "arrêté du 29 septembre 2005, annex 2 (France)"

ASSUMPTIONS: tuple[str, ...] = (
    "Targets are the devices: QUANTITY='RADIATIVE HEAT FLUX GAS' with XYZ (a small "
    "gas-phase target whose ORIENTATION faces the fire) for thermal effects, 'VOLUME FRACTION' of a gas with XYZ for "
    "toxic effects; their height and orientation are the user's choice.",
    "Thermal effects: the peak flux of each device over the run is compared with the "
    "thresholds (steady exposure). The arrêté du 29 septembre 2005 also gives thermal "
    "dose thresholds for short exposures; they are not computed.",
    "Toxic effects: at each device, the highest mean concentration over a window of "
    "the exposure duration starting or ending at an output time (trapezoidal rule, "
    "concentration 0 before the first and after the last output time) is compared "
    "with the threshold; no toxic load exponent (C^n t) is used.",
    "Directions: angle of the device seen from the origin, counted from +x towards "
    "+y; devices are grouped in equal sectors centred on 0°.",
    "Effect distance in a sector: horizontal distance from the origin to the "
    "farthest device reaching the threshold, linearly interpolated (peak value "
    "against distance) towards the next farther device of the sector that does not "
    "reach it. When the farthest device still reaches it, the distance is a lower "
    "bound (beyond_last_device).",
    "Default origin: the centre of the burning surfaces weighted by their heat "
    "release rate per unit area times area.",
)


class EffectsError(ValueError):
    """Raised when effect distances cannot be computed; says what to change."""


@dataclass(frozen=True)
class ToxicThreshold:
    """A published toxic threshold: gas, concentration in ppm, exposure duration."""

    gas: ToxicGas
    ppm: float
    duration_min: float
    label: str = ""


@dataclass(frozen=True)
class EffectSettings:
    """Thresholds, direction sectors and origin of an effect distance assessment."""

    thermal_kw_m2: list[float] = field(
        default_factory=lambda: list(DEFAULT_THERMAL_KW_M2)
    )
    toxic: list[ToxicThreshold] = field(default_factory=lambda: [])
    sectors: int = 8
    origin: tuple[float, float] | None = None


@dataclass(frozen=True)
class Target:
    """One device seen from the origin, with its peak value for one threshold."""

    id: str
    distance_m: float
    angle_deg: float
    peak: float


def check_settings(settings: EffectSettings) -> None:
    """Raise EffectsError when a threshold, the sectors or the origin are invalid."""
    if not settings.thermal_kw_m2 and not settings.toxic:
        raise EffectsError("give at least one thermal or toxic threshold.")
    if len(settings.thermal_kw_m2) + len(settings.toxic) > MAX_THRESHOLDS:
        raise EffectsError(f"at most {MAX_THRESHOLDS} thresholds in all.")
    if not all(math.isfinite(value) and value > 0 for value in settings.thermal_kw_m2):
        raise EffectsError("thermal thresholds must be positive, in kW/m².")
    for item in settings.toxic:
        if SPECIES_ALIASES.get(item.gas.strip().upper()) is None:
            raise EffectsError(
                f"unknown gas '{item.gas}': use one of "
                f"{', '.join(sorted(set(SPECIES_ALIASES.values())))}."
            )
        if not (math.isfinite(item.ppm) and item.ppm > 0):
            raise EffectsError(f"{item.gas}: ppm must be positive.")
        if not (math.isfinite(item.duration_min) and item.duration_min > 0):
            raise EffectsError(f"{item.gas}: duration_min must be positive.")
    if not 1 <= settings.sectors <= MAX_SECTORS:
        raise EffectsError(f"sectors must be between 1 and {MAX_SECTORS}.")
    if settings.origin is not None and not all(map(math.isfinite, settings.origin)):
        raise EffectsError("origin must be two finite numbers [x, y].")


def fire_origin(records: list[NamelistRecord]) -> tuple[float, float]:
    """Centre of the burning surfaces, weighted by HRRPUA x area."""
    weights: list[tuple[float, float, float]] = []
    for fire in find_fires(records, build_domain(records)):
        if fire.location is None or fire.hrrpua is None or fire.area <= 0:
            continue
        weights.append((fire.location[0], fire.location[1], fire.hrrpua * fire.area))
    total = sum(weight for _, _, weight in weights)
    if total <= 0:
        raise EffectsError(
            "no burning surface (HRRPUA) found to place the origin: give origin [x, y]."
        )
    return (
        sum(x * weight for x, _, weight in weights) / total,
        sum(y * weight for _, y, weight in weights) / total,
    )


def peak_mean(times: list[float], values: list[float], duration_s: float) -> float:
    """Highest mean over a window of ``duration_s`` starting or ending at an output time.

    Concentrations are 0 before the first and after the last output time; NaN values
    count as 0.
    """
    cumulative = [0.0]
    for index in range(1, len(times)):
        low, high = _clean(values[index - 1]), _clean(values[index])
        cumulative.append(
            cumulative[-1] + 0.5 * (low + high) * (times[index] - times[index - 1])
        )

    def integral_to(time: float) -> float:
        if not times or time <= times[0]:
            return 0.0
        for index in range(1, len(times)):
            if time <= times[index]:
                span = times[index] - times[index - 1]
                low, high = _clean(values[index - 1]), _clean(values[index])
                at_time = low + (high - low) * (time - times[index - 1]) / span
                return cumulative[index - 1] + 0.5 * (low + at_time) * (
                    time - times[index - 1]
                )
        return cumulative[-1]

    windows = [(time - duration_s, time) for time in times]
    windows += [(time, time + duration_s) for time in times]
    return max(
        (
            (integral_to(end) - integral_to(start)) / duration_s
            for start, end in windows
        ),
        default=0.0,
    )


def _clean(value: float) -> float:
    return 0.0 if math.isnan(value) else max(value, 0.0)


def sector_of(angle_deg: float, sectors: int) -> float:
    """Centre angle (degrees) of the sector holding ``angle_deg``."""
    width = 360.0 / sectors
    return (round(angle_deg / width) % sectors) * width


def effect_distance(targets: list[Target], threshold: float) -> dict[str, object]:
    """Distance at which the peak value falls below the threshold, in one sector."""
    ordered = sorted(targets, key=lambda item: item.distance_m)
    reached = [index for index, item in enumerate(ordered) if item.peak >= threshold]
    nearest = ordered[0].distance_m if ordered else None
    if not reached:
        return {
            "distance_m": None,
            "beyond_last_device": False,
            "nearest_device_m": nearest,
        }
    last = reached[-1]
    item = ordered[last]
    if last == len(ordered) - 1:
        return {
            "distance_m": round(item.distance_m, 2),
            "beyond_last_device": True,
            "nearest_device_m": nearest,
        }
    following = ordered[last + 1]
    fraction = (item.peak - threshold) / (item.peak - following.peak)
    distance = item.distance_m + fraction * (following.distance_m - item.distance_m)
    return {
        "distance_m": round(distance, 2),
        "beyond_last_device": False,
        "nearest_device_m": nearest,
    }


def _targets(
    devices: list[Device],
    series: dict[str, Series],
    origin: tuple[float, float],
    peak: dict[str, float],
) -> list[Target]:
    found: list[Target] = []
    for device in devices:
        if device.id not in peak or device.point is None:
            continue
        dx, dy = device.point[0] - origin[0], device.point[1] - origin[1]
        angle = math.degrees(math.atan2(dy, dx)) % 360.0
        found.append(Target(device.id, math.hypot(dx, dy), angle, peak[device.id]))
    return found


def _thermal_peaks(
    devices: list[Device], series: dict[str, Series]
) -> dict[str, float]:
    peaks: dict[str, float] = {}
    for device in devices:
        if device.quantity in THERMAL_QUANTITIES and device.id in series:
            values = [
                value for value in series[device.id].values if not math.isnan(value)
            ]
            if values:
                peaks[device.id] = max(values)
    return peaks


def _toxic_peaks(
    devices: list[Device],
    series: dict[str, Series],
    threshold: ToxicThreshold,
    notes: list[str],
) -> dict[str, float]:
    gas = SPECIES_ALIASES[threshold.gas.strip().upper()]
    peaks: dict[str, float] = {}
    for device in devices:
        if device.quantity != "VOLUME FRACTION" or device.species != gas:
            continue
        if device.id not in series:
            continue
        data = series[device.id]
        factor = PPM_PER_UNIT.get(data.unit.strip())
        if factor is None:
            notes.append(f"{device.id}: unit '{data.unit}' not understood; ignored.")
            continue
        ppm = [value * factor for value in data.values]
        peaks[device.id] = peak_mean(data.times, ppm, threshold.duration_min * 60.0)
    if peaks and series:
        end = max(item.times[-1] for item in series.values() if item.times)
        if end < threshold.duration_min * 60.0:
            notes.append(
                f"{threshold.label or gas}: the run ({end:g} s) is shorter than the "
                f"exposure duration ({threshold.duration_min:g} min); concentrations "
                "after its end are taken as zero."
            )
    return peaks


def _sectors(
    targets: list[Target], threshold: float, sectors: int
) -> list[dict[str, object]]:
    grouped: dict[float, list[Target]] = {}
    for item in targets:
        grouped.setdefault(sector_of(item.angle_deg, sectors), []).append(item)
    return [
        {
            "direction_deg": angle,
            "devices": len(items),
            **effect_distance(items, threshold),
        }
        for angle, items in sorted(grouped.items())
    ]


def assess_effects(
    records: list[NamelistRecord],
    series: dict[str, Series],
    settings: EffectSettings,
) -> dict[str, object]:
    """Effect distances per threshold and direction, with the targets for a map."""
    check_settings(settings)
    devices = devices_of(records)
    origin = settings.origin or fire_origin(records)
    notes: list[str] = []
    results: list[dict[str, object]] = []
    all_targets: dict[str, list[Target]] = {}
    thermal = _thermal_peaks(devices, series)
    thermal_targets = _targets(devices, series, origin, thermal)
    if settings.thermal_kw_m2:
        all_targets["thermal"] = thermal_targets
    for value in sorted(settings.thermal_kw_m2):
        results.append(
            {
                "kind": "thermal",
                "label": f"{value:g} kW/m²",
                "threshold": value,
                "unit": "kW/m2",
                "source": THERMAL_SOURCE,
                "sectors": _sectors(thermal_targets, value, settings.sectors),
            }
        )
    for item in settings.toxic:
        peaks = _toxic_peaks(devices, series, item, notes)
        targets = _targets(devices, series, origin, peaks)
        label = item.label or f"{item.gas} {item.ppm:g} ppm, {item.duration_min:g} min"
        all_targets[label] = targets
        results.append(
            {
                "kind": "toxic",
                "label": label,
                "gas": SPECIES_ALIASES[item.gas.strip().upper()],
                "threshold": item.ppm,
                "unit": "ppm",
                "duration_min": item.duration_min,
                "sectors": _sectors(targets, item.ppm, settings.sectors),
            }
        )
    missing = [str(entry["label"]) for entry in results if not entry["sectors"]]
    return {
        "origin": [round(origin[0], 3), round(origin[1], 3)],
        "sectors": settings.sectors,
        "thresholds": results,
        "missing": missing,
        "hints": _hints(missing, results),
        "notes": notes,
        "assumptions": list(ASSUMPTIONS),
        "targets": {
            name: [
                {
                    "id": t.id,
                    "distance_m": round(t.distance_m, 2),
                    "angle_deg": round(t.angle_deg, 1),
                    "peak": t.peak,
                }
                for t in items
            ]
            for name, items in all_targets.items()
        },
    }


def _hints(missing: list[str], results: list[dict[str, object]]) -> list[str]:
    hints: list[str] = []
    kinds = {str(entry["kind"]) for entry in results if entry["label"] in missing}
    if "thermal" in kinds:
        hints.append(
            "add lines of &DEVC ID='RAD_E_10', QUANTITY='RADIATIVE HEAT FLUX GAS', "
            "XYZ=x,y,z, ORIENTATION=nx,ny,nz / at target height, facing the fire, "
            "at increasing distances in each direction"
        )
    if "toxic" in kinds:
        hints.append(
            "add lines of &DEVC ID='HF_E_10', QUANTITY='VOLUME FRACTION', "
            "SPEC_ID='HYDROGEN FLUORIDE', XYZ=x,y,z / (one per gas) at breathing "
            "height and increasing distances in each direction"
        )
    return hints


def assess_run_effects(
    directory: Path, chid: str, input_file: Path | None, settings: EffectSettings
) -> dict[str, object]:
    """Effect distances of a run from its input file and device outputs."""
    if input_file is None:
        raise EffectsError(
            f"no .fds file with CHID '{chid}' in this folder: the input file tells "
            "what and where each device measures; keep it next to its outputs."
        )
    try:
        records = parse_file(input_file)
        series = read_device_series(directory, chid)
    except (FDSParseError, TenabilityError) as error:
        raise EffectsError(str(error)) from error
    return assess_effects(records, series, settings)
