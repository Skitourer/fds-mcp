"""Vehicle design fires from public sources (ADR 0021).

One reference heat release rate curve for a passenger car, and the hydrogen fluoride
(HF) a Li-ion traction battery may release. Every number cites its source; the
guide topic ``vehicle_fires`` explains the choices and their limits.
"""

from __future__ import annotations

import itertools
from typing import Literal

VehicleKind = Literal["car_ice", "car_bev"]

# Single modern car fire of BRANZ Study Report SR 255 (Collier, 2011, "Car Parks -
# Fires Involving Modern Cars and Stacking Systems"), Appendix F: RAMP of a
# 1.5 m x 4 m burner at 1330 kW/m2 on a 1 m high block, about 8 MW at its peak.
# Points: (time after ignition in s, fraction of the peak HRR).
REFERENCE_CURVE: tuple[tuple[float, float], ...] = (
    (0.0, 0.0),
    (180.0, 0.1625),
    (900.0, 0.1625),
    (1440.0, 0.675),
    (1500.0, 1.0),
    (2040.0, 1.0),
    (2280.0, 0.12),
    (4080.0, 0.0),
)
REFERENCE_PEAK_KW = 8000.0
CAR_LENGTH_M = 4.0
CAR_WIDTH_M = 1.5
CAR_HEIGHT_M = 1.0
# Larsson et al. 2017 (Sci. Rep. 7:10018, CC BY 4.0) measured 20 to 200 mg of HF
# per Wh of nominal battery energy in Li-ion cell fires. Full-scale tests give the
# share of the battery in a whole car: INERIS (Lecocq et al., FIVE 2012, pp. 183-194,
# HAL ineris-00973680, Table 1) measured 1540 g and 1470 g of HF for electric cars of
# 16.5 and 23.5 kWh against 621 g and 813 g for the same models with a Diesel engine,
# so the battery added about 56 and 28 mg/Wh. The default covers both; Hynynen et al.
# 2023 (Fire Safety Journal 139:103829, CC BY 4.0) measured less, 120 to 859 g for
# 24 to 50 kWh cars, so the default is a conservative design value.
DEFAULT_HF_MG_PER_WH = 60.0
# HF from the rest of the car (air-conditioning refrigerant, fluorinated plastics),
# released by combustion-engine cars too: 621 g and 813 g in the INERIS 2012 Diesel
# car tests, rounded up to cover both.
DEFAULT_BODY_HF_KG = 0.8
MAX_BODY_HF_KG = 10.0
MAX_HF_MG_PER_WH = 200.0
MAX_BATTERY_KWH = 300.0
# Hynynen et al. 2023: peak HRR and total heat release depended on the scenario and
# the vehicle model, "but not significantly by the type of traction energy"; both
# kinds therefore share the reference curve, the battery adds HF.
HF_SPECIES = "HYDROGEN FLUORIDE"


def curve_duration_s() -> float:
    """Time from ignition to the end of the reference curve."""
    return REFERENCE_CURVE[-1][0]


def curve_integral_s() -> float:
    """Integral of the curve fraction over time: total energy / peak HRR, in s."""
    return sum(
        (end - start) * (low + high) / 2
        for (start, low), (end, high) in itertools.pairwise(REFERENCE_CURVE)
    )


def total_energy_mj(peak_kw: float) -> float:
    """Heat released by the whole curve scaled to ``peak_kw``."""
    return peak_kw * curve_integral_s() / 1000.0


def hf_mass_kg(battery_kwh: float, hf_mg_per_wh: float) -> float:
    """HF released by a battery of ``battery_kwh`` at ``hf_mg_per_wh``."""
    return battery_kwh * 1000.0 * hf_mg_per_wh * 1e-6


def vehicle_hf_kg(
    body_hf_kg: float, battery_kwh: float | None, hf_mg_per_wh: float
) -> float:
    """HF released by a whole car: its body plus its battery, if any."""
    battery = 0.0 if battery_kwh is None else hf_mass_kg(battery_kwh, hf_mg_per_wh)
    return body_hf_kg + battery
