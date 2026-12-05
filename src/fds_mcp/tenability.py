"""Tenability criteria and ASET from the device outputs of a run.

Each criterion is tested at every device (or group of gas devices at one point) that
measures it; the ASET (available safe egress time) is the earliest time any criterion
is reached anywhere. Every default value is a parameter the user can change, and every
assumption is returned with the result (``ASSUMPTIONS``), so that the user can review
them (ADR 0022). Default thresholds are common values from the literature, to be
replaced by those of the applicable regulation:

- visibility below 10 m: large or unfamiliar spaces (Jin; SFPE Handbook of Fire
  Protection Engineering; PD 7974-6:2019);
- gas temperature above 60 °C: limit commonly used for exposure to hot, humid smoke
  (PD 7974-6:2019);
- radiant heat flux above 2.5 kW/m²: below it a person tolerates radiation for a long
  time (ISO 13571:2012);
- fractional effective dose (FED) of asphyxiant gases above 0.3 and fractional
  effective concentration (FEC) of irritant gases above 0.3: the values ISO 13571:2012
  gives to protect most of the population, susceptible people included.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from .parser import FDSParseError, NamelistRecord, parse_file
from .results import Crossing, ResultsError, first_crossing, read_fds_csv, result_files

IrritantGas = Literal["HCL", "HBR", "HF", "SO2", "NO2", "ACROLEIN", "FORMALDEHYDE"]
Criterion = Literal["visibility", "temperature", "radiant_flux", "fed", "fec"]
CRITERIA: tuple[Criterion, ...] = (
    "visibility",
    "temperature",
    "radiant_flux",
    "fed",
    "fec",
)
MAX_LOCATIONS = 50
MAX_NOTES = 20

# FDS species names (and the short names users often give to their own &SPEC).
SPECIES_ALIASES: dict[str, str] = {
    "CARBON MONOXIDE": "CO",
    "CO": "CO",
    "CARBON DIOXIDE": "CO2",
    "CO2": "CO2",
    "HYDROGEN CYANIDE": "HCN",
    "HCN": "HCN",
    "HYDROGEN FLUORIDE": "HF",
    "HF": "HF",
    "HYDROGEN CHLORIDE": "HCL",
    "HCL": "HCL",
    "HYDROGEN BROMIDE": "HBR",
    "HBR": "HBR",
    "SULFUR DIOXIDE": "SO2",
    "SO2": "SO2",
    "NITROGEN DIOXIDE": "NO2",
    "NO2": "NO2",
    "ACROLEIN": "ACROLEIN",
    "FORMALDEHYDE": "FORMALDEHYDE",
}
# Default concentrations (ppm) of irritants expected to seriously impair escape, F_i of
# the FEC (ISO 13571:2012); each can be changed by the user.
IRRITANT_PPM: dict[str, float] = {
    "HCL": 1000.0,
    "HBR": 1000.0,
    "HF": 500.0,
    "SO2": 150.0,
    "NO2": 250.0,
    "ACROLEIN": 30.0,
    "FORMALDEHYDE": 250.0,
}
ASPHYXIANTS = ("CO", "CO2", "HCN")
PPM_PER_UNIT: dict[str, float] = {"mol/mol": 1e6, "ppm": 1.0, "%": 1e4}

SOURCES: dict[Criterion, str] = {
    "visibility": "Jin; SFPE Handbook of Fire Protection Engineering; PD 7974-6:2019",
    "temperature": "PD 7974-6:2019",
    "radiant_flux": "ISO 13571:2012",
    "fed": "ISO 13571:2012 (CO, HCN, CO2 hyperventilation)",
    "fec": "ISO 13571:2012 (irritant gases)",
}
# What the assessment assumes, returned with every result so the user can review it.
ASSUMPTIONS: tuple[str, ...] = (
    "Occupants are exposed from time 0 (ignition) at every device; the devices to "
    "place (escape routes, head height) are the user's choice, the ASET is the "
    "earliest time any criterion is reached at any device.",
    "Visibility, temperature and radiant flux are compared instantaneously with "
    "their thresholds; no heat dose (ISO 13571 convective or radiant FED) is "
    "computed.",
    "Gas temperature is QUANTITY='TEMPERATURE'; THERMOCOUPLE devices, which lag "
    "behind the gas, are not used.",
    "VISIBILITY is the value FDS outputs (its VISIBILITY_FACTOR, 3 by default for "
    "light-reflecting signs, set on &MISC).",
    "Asphyxiant FED (ISO 13571:2012): sum over time of (CO/35000 + HCN^2.36/1.2e6) x "
    "exp(CO2/5) x dt, CO and HCN in ppm, CO2 in %, dt in min; trapezoidal "
    "integration between output times, so a coarse DEVC output interval "
    "(DT_DEVC) makes it less precise. Oxygen depletion is not counted.",
    "A missing CO2 device gives no hyperventilation factor (exp(0) = 1), a missing "
    "HCN device counts as no HCN; both underestimate the dose and are noted.",
    "QUANTITY='FED' devices are read as FDS computes them (its own model, FDS User "
    "Guide) and compared with the FED threshold.",
    "Irritant FEC (ISO 13571:2012): sum of concentration / F_i at each output time, "
    "with the F_i given in `thresholds` (ppm, changeable).",
    "Gas devices (QUANTITY='VOLUME FRACTION') at the same XYZ, within 1 mm, are "
    "combined into one point; gas devices without XYZ are not used.",
    "Volume fractions in mol/mol are multiplied by 1e6 to give ppm; ppm and % "
    "units are also read, other units are ignored and noted.",
    "Crossing times are linearly interpolated between output times; missing (NaN) "
    "values are skipped, and add no dose.",
)
UNITS: dict[Criterion, str] = {
    "visibility": "m",
    "temperature": "C",
    "radiant_flux": "kW/m2",
    "fed": "-",
    "fec": "-",
}
CROSSINGS: dict[Criterion, Crossing] = {
    "visibility": "below",
    "temperature": "above",
    "radiant_flux": "above",
    "fed": "above",
    "fec": "above",
}
# Records to add when a criterion has no device; head height 1.8 m is a usual choice.
HINTS: dict[Criterion, str] = {
    "visibility": "&DEVC ID='VIS_1', QUANTITY='VISIBILITY', XYZ=x,y,1.8 / at head "
    "height on the escape routes (and &SLCF PBZ=1.8, QUANTITY='VISIBILITY' / for a "
    "map)",
    "temperature": "&DEVC ID='TEMP_1', QUANTITY='TEMPERATURE', XYZ=x,y,1.8 / at "
    "head height on the escape routes",
    "radiant_flux": "&DEVC ID='RAD_1', QUANTITY='RADIATIVE HEAT FLUX GAS', "
    "XYZ=x,y,1.8, ORIENTATION=nx,ny,nz / with the orientation pointing to the fire",
    "fed": "&DEVC ID='CO_1', QUANTITY='VOLUME FRACTION', SPEC_ID='CARBON MONOXIDE', "
    "XYZ=x,y,1.8 / and the same with SPEC_ID='CARBON DIOXIDE' at the same point "
    "(CO needs CO_YIELD on &REAC), or QUANTITY='FED'",
    "fec": "&DEVC ID='HF_1', QUANTITY='VOLUME FRACTION', SPEC_ID='HYDROGEN FLUORIDE', "
    "XYZ=x,y,1.8 / for each irritant gas the case releases (HF, HCl...)",
}


class TenabilityError(ValueError):
    """Raised when the tenability of a run cannot be assessed."""


@dataclass(frozen=True)
class Thresholds:
    """Limits of the five criteria, in m, °C, kW/m² and dimensionless doses."""

    visibility_m: float = 10.0
    temperature_c: float = 60.0
    radiant_flux_kw_m2: float = 2.5
    fed: float = 0.3
    fec: float = 0.3
    irritant_ppm: dict[str, float] = field(default_factory=lambda: dict(IRRITANT_PPM))

    def value(self, criterion: Criterion) -> float:
        """Threshold of one criterion."""
        return {
            "visibility": self.visibility_m,
            "temperature": self.temperature_c,
            "radiant_flux": self.radiant_flux_kw_m2,
            "fed": self.fed,
            "fec": self.fec,
        }[criterion]


@dataclass(frozen=True)
class Device:
    """A &DEVC record: its ID (the CSV column), quantity, species and point."""

    id: str
    quantity: str
    species: str | None
    point: tuple[float, float, float] | None


@dataclass(frozen=True)
class Series:
    """One device column: times (s), values and unit."""

    times: list[float]
    values: list[float]
    unit: str


@dataclass
class _Location:
    name: str
    devices: list[str]
    first_time: float | None


def devices_of(records: list[NamelistRecord]) -> list[Device]:
    """The &DEVC records that have an ID and a QUANTITY."""
    found: list[Device] = []
    for record in records:
        if record.group != "DEVC":
            continue
        device_id = record.text("ID")
        quantity = record.text("QUANTITY")
        if not device_id or not quantity:
            continue
        species = record.text("SPEC_ID")
        xyz = record.numbers("XYZ", 3)
        found.append(
            Device(
                id=device_id.strip(),
                quantity=quantity.strip().upper(),
                species=SPECIES_ALIASES.get(species.strip().upper())
                if species
                else None,
                point=(xyz[0], xyz[1], xyz[2]) if xyz else None,
            )
        )
    return found


def read_device_series(directory: Path, chid: str) -> dict[str, Series]:
    """Every device column of CHID_devc.csv, split files included."""
    files = result_files(directory, chid, ("devc",)).get("devc", [])
    if not files:
        raise TenabilityError(
            f"no {chid}_devc.csv in this folder: run the case first, with the "
            "devices of the criteria to check."
        )
    series: dict[str, Series] = {}
    for path in files:
        try:
            table = read_fds_csv(path)
        except ResultsError as error:
            raise TenabilityError(str(error)) from error
        times = [row[0] for row in table.rows]
        for index in range(1, len(table.names)):
            values = [row[index] for row in table.rows]
            series[table.names[index]] = Series(times, values, table.units[index])
    return series


def assess(
    devices: list[Device], series: dict[str, Series], thresholds: Thresholds
) -> dict[str, object]:
    """Per criterion the first time it is reached at each location, and the ASET."""
    check_thresholds(thresholds)
    notes: list[str] = []
    found = [device for device in devices if device.id in series]
    absent = [device.id for device in devices if device.id not in series]
    if absent:
        notes.append(
            f"{len(absent)} device(s) of the input file are not in the outputs: "
            f"{', '.join(absent[:10])}."
        )
    locations: dict[Criterion, list[_Location]] = {
        "visibility": _direct(found, series, "VISIBILITY", thresholds.visibility_m),
        "temperature": _direct(found, series, "TEMPERATURE", thresholds.temperature_c),
        "radiant_flux": _direct(
            found, series, "RADIATIVE HEAT FLUX GAS", thresholds.radiant_flux_kw_m2
        ),
        "fed": _fed(found, series, thresholds.fed, notes),
        "fec": _fec(
            found,
            series,
            thresholds.fec,
            {**IRRITANT_PPM, **thresholds.irritant_ppm},
            notes,
        ),
    }
    end_time = max(
        (item.times[-1] for item in series.values() if item.times), default=0.0
    )
    criteria = [
        _criterion_report(criterion, thresholds, locations[criterion])
        for criterion in CRITERIA
    ]
    aset = _aset(locations)
    missing = [
        {"criterion": criterion, "add": HINTS[criterion]}
        for criterion in CRITERIA
        if not locations[criterion]
    ]
    return {
        "aset_s": aset[0] if aset else None,
        "aset_criterion": aset[1] if aset else None,
        "aset_location": aset[2] if aset else None,
        "end_time_s": end_time,
        "message": _message(aset, end_time, missing),
        "criteria": criteria,
        "missing": missing,
        "notes": _bounded(notes),
        "thresholds": thresholds_used(thresholds),
        "assumptions": list(ASSUMPTIONS),
    }


def _bounded(notes: list[str]) -> list[str]:
    if len(notes) <= MAX_NOTES:
        return notes
    return [*notes[:MAX_NOTES], f"... and {len(notes) - MAX_NOTES} more notes."]


def check_thresholds(thresholds: Thresholds) -> None:
    """Raise TenabilityError if a threshold or an F_i is not a positive number."""
    for criterion in CRITERIA:
        value = thresholds.value(criterion)
        if not math.isfinite(value) or value <= 0:
            raise TenabilityError(
                f"the {criterion} threshold must be a positive number ({value} given)."
            )
    for name, value in thresholds.irritant_ppm.items():
        if name not in IRRITANT_PPM:
            raise TenabilityError(
                f"unknown irritant gas '{name}': use one of {', '.join(IRRITANT_PPM)}."
            )
        if not math.isfinite(value) or value <= 0:
            raise TenabilityError(
                f"the F_i of {name} must be a positive number in ppm ({value} given)."
            )


def thresholds_used(thresholds: Thresholds) -> dict[str, object]:
    """Every value the assessment used, defaults included, for the result."""
    return {
        "visibility_m": thresholds.visibility_m,
        "temperature_c": thresholds.temperature_c,
        "radiant_flux_kw_m2": thresholds.radiant_flux_kw_m2,
        "fed": thresholds.fed,
        "fec": thresholds.fec,
        "irritant_ppm": {**IRRITANT_PPM, **thresholds.irritant_ppm},
    }


def _direct(
    devices: list[Device],
    series: dict[str, Series],
    quantity: str,
    threshold: float,
) -> list[_Location]:
    # Only visibility gets worse as it decreases.
    crossing: Crossing = "below" if quantity == "VISIBILITY" else "above"
    locations: list[_Location] = []
    for device in devices:
        if device.quantity != quantity:
            continue
        data = series[device.id]
        time = first_crossing(data.times, data.values, threshold, crossing)
        locations.append(_Location(device.id, [device.id], time))
    return locations


def _gas_groups(
    devices: list[Device], species: set[str], notes: list[str]
) -> dict[tuple[float, float, float], dict[str, Device]]:
    """Volume fraction devices of the given species, grouped by point."""
    groups: dict[tuple[float, float, float], dict[str, Device]] = {}
    unplaced: list[str] = []
    for device in devices:
        if device.quantity != "VOLUME FRACTION" or device.species not in species:
            continue
        if device.point is None:
            unplaced.append(device.id)
            continue
        key = (
            round(device.point[0], 3),
            round(device.point[1], 3),
            round(device.point[2], 3),
        )
        groups.setdefault(key, {})[device.species] = device
    if unplaced:
        notes.append(
            "gas devices without XYZ are not used for FED or FEC: "
            f"{', '.join(unplaced[:10])}."
        )
    return groups


def _ppm(device: Device, data: Series, notes: list[str]) -> list[float] | None:
    factor = PPM_PER_UNIT.get(data.unit.strip())
    if factor is None:
        notes.append(
            f"{device.id}: unit '{data.unit}' not understood for a volume fraction "
            "(expected mol/mol, ppm or %); device ignored."
        )
        return None
    return [value * factor for value in data.values]


def _point_name(point: tuple[float, float, float]) -> str:
    return "XYZ=" + ",".join(f"{value:g}" for value in point)


def _fed(
    devices: list[Device], series: dict[str, Series], threshold: float, notes: list[str]
) -> list[_Location]:
    """FED read from QUANTITY='FED' devices, or integrated from CO, HCN and CO2."""
    locations = [
        _Location(device.id, [device.id], _crossing(series[device.id], threshold))
        for device in devices
        if device.quantity == "FED"
    ]
    for point, group in _gas_groups(devices, set(ASPHYXIANTS), notes).items():
        if "CO" not in group and "HCN" not in group:
            continue
        concentrations: dict[str, list[float]] = {}
        times: list[float] | None = None
        for name, device in group.items():
            data = series[device.id]
            values = _ppm(device, data, notes)
            if values is not None:
                concentrations[name] = values
                times = data.times
        if times is None or (
            "CO" not in concentrations and "HCN" not in concentrations
        ):
            continue
        for gas in ("CO2", "HCN", "CO"):
            if gas not in concentrations:
                notes.append(
                    f"FED at {_point_name(point)} without {gas}: counted as zero, "
                    "the dose is underestimated if the fire releases it."
                )
        dose = _dose(times, concentrations)
        names = [group[name].id for name in sorted(concentrations)]
        time = first_crossing(times, dose, threshold, "above")
        locations.append(_Location(_point_name(point), names, time))
    return locations


def _crossing(data: Series, threshold: float) -> float | None:
    return first_crossing(data.times, data.values, threshold, "above")


def fed_rate(co_ppm: float, hcn_ppm: float, co2_ppm: float) -> float:
    """Asphyxiant FED per minute (ISO 13571:2012).

    FED_CO = φCO / 35 000 and FED_HCN = φHCN^2.36 / 1.2e6 per minute (φ in ppm), both
    multiplied by V_CO2 = exp(φCO2 / 5) (φCO2 in %) for the faster breathing CO2
    causes.
    """
    hyperventilation = math.exp(co2_ppm / 1e4 / 5.0)
    hcn = max(hcn_ppm, 0.0) ** 2.36 / 1.2e6
    return (max(co_ppm, 0.0) / 35_000.0 + hcn) * hyperventilation


def _dose(times: list[float], concentrations: dict[str, list[float]]) -> list[float]:
    """Cumulative FED at each output time, trapezoidal integration (times in s)."""

    def rate(index: int) -> float:
        values = {
            name: concentrations[name][index] if name in concentrations else 0.0
            for name in ASPHYXIANTS
        }
        if any(math.isnan(value) for value in values.values()):
            return 0.0
        return fed_rate(values["CO"], values["HCN"], values["CO2"])

    dose = [0.0]
    for index in range(1, len(times)):
        minutes = (times[index] - times[index - 1]) / 60.0
        dose.append(dose[-1] + 0.5 * (rate(index - 1) + rate(index)) * minutes)
    return dose


def fec_value(ppm: dict[str, float], limits: dict[str, float]) -> float:
    """Irritant FEC: Σ φi / Fi (ISO 13571:2012), concentrations and F_i in ppm."""
    return sum(max(value, 0.0) / limits[name] for name, value in ppm.items())


def _fec(
    devices: list[Device],
    series: dict[str, Series],
    threshold: float,
    limits: dict[str, float],
    notes: list[str],
) -> list[_Location]:
    locations: list[_Location] = []
    for point, group in _gas_groups(devices, set(IRRITANT_PPM), notes).items():
        concentrations: dict[str, list[float]] = {}
        times: list[float] = []
        for name, device in group.items():
            data = series[device.id]
            values = _ppm(device, data, notes)
            if values is not None:
                concentrations[name] = values
                times = data.times
        if not concentrations:
            continue
        fec = [
            fec_value(
                {name: values[index] for name, values in concentrations.items()},
                limits,
            )
            for index in range(len(times))
        ]
        names = [group[name].id for name in sorted(concentrations)]
        time = first_crossing(times, fec, threshold, "above")
        locations.append(_Location(_point_name(point), names, time))
    return locations


def _criterion_report(
    criterion: Criterion, thresholds: Thresholds, locations: list[_Location]
) -> dict[str, object]:
    ordered = sorted(
        locations,
        key=lambda item: (item.first_time is None, item.first_time or 0.0, item.name),
    )
    first = ordered[0] if ordered and ordered[0].first_time is not None else None
    report: dict[str, object] = {
        "criterion": criterion,
        "threshold": thresholds.value(criterion),
        "unit": UNITS[criterion],
        "crossing": CROSSINGS[criterion],
        "source": SOURCES[criterion],
        "first_time_s": first.first_time if first else None,
        "first_location": first.name if first else None,
        "locations": [
            {
                "location": item.name,
                "devices": item.devices,
                "first_time_s": item.first_time,
            }
            for item in ordered[:MAX_LOCATIONS]
        ],
    }
    if len(ordered) > MAX_LOCATIONS:
        report["more_locations"] = len(ordered) - MAX_LOCATIONS
    return report


def _aset(
    locations: dict[Criterion, list[_Location]],
) -> tuple[float, str, str] | None:
    """Earliest (time, criterion, location) over every criterion; None if none."""
    reached = [
        (item.first_time, criterion, item.name)
        for criterion, items in locations.items()
        for item in items
        if item.first_time is not None
    ]
    return min(reached) if reached else None


def _message(
    aset: tuple[float, str, str] | None, end_time: float, missing: list[dict[str, str]]
) -> str:
    if aset is not None:
        text = f"ASET {aset[0]:.1f} s: {aset[1]} limit reached first at {aset[2]}."
    else:
        text = f"No criterion reached before the end of the run ({end_time:g} s)."
    if missing:
        names = ", ".join(item["criterion"] for item in missing)
        text += f" Not assessed (no device): {names}."
    return text


def assess_run(
    directory: Path, chid: str, input_file: Path | None, thresholds: Thresholds
) -> dict[str, object]:
    """Assess a run from its input file (what each device measures) and outputs."""
    if input_file is None:
        raise TenabilityError(
            f"no .fds file with CHID '{chid}' in this folder: the input file tells "
            "what each device measures; keep it next to its outputs."
        )
    try:
        records = parse_file(input_file)
    except FDSParseError as error:
        raise TenabilityError(f"{input_file.name}: {error}") from error
    return assess(devices_of(records), read_device_series(directory, chid), thresholds)
