# Tenability and ASET

`fds_check_tenability(directory, chid, …)` reads the input file of a finished run (what
each `&DEVC` measures) and its `CHID_devc.csv`, then gives, for each tenability
criterion, the first time it is reached at each device, and the **ASET** (available safe
egress time): the earliest of these times. `fds_write_report` adds the same assessment
to the study report, as a "Tenability (ASET)" section. The same text is served to MCP
clients by `fds_get_guide(topic="tenability")`.

The result is an aid for the engineer, not a verdict: every value used and every
assumption is returned with it, and every default value can be changed.

## Criteria and default limits

| Criterion | Devices read | Reached when | Default | Parameter | Source of the default |
|---|---|---|---|---|---|
| Visibility | `QUANTITY='VISIBILITY'` | value ≤ limit | 10 m | `visibility_m` | Jin; SFPE Handbook of Fire Protection Engineering; PD 7974-6:2019 (5 m is often used for small, familiar rooms) |
| Gas temperature | `QUANTITY='TEMPERATURE'` | value ≥ limit | 60 °C | `temperature_c` | PD 7974-6:2019 |
| Radiant heat flux | `QUANTITY='RADIATIVE HEAT FLUX GAS'` | value ≥ limit | 2.5 kW/m² | `radiant_flux_kw_m2` | ISO 13571:2012 |
| FED, asphyxiant gases | `QUANTITY='FED'`, or `'VOLUME FRACTION'` of CO, HCN, CO2 at one point | dose ≥ limit | 0.3 | `fed` | ISO 13571:2012 |
| FEC, irritant gases | `'VOLUME FRACTION'` of HF, HCl, HBr, SO2, NO2, acrolein, formaldehyde at one point | value ≥ limit | 0.3 | `fec` | ISO 13571:2012 |

The defaults are common literature values; replace them with those of the regulation or
the specification that applies to the study.

## Formulas

Asphyxiant fractional effective dose (ISO 13571:2012), CO and HCN in ppm, CO2 in %,
Δt in minutes:

FED = Σ (φCO / 35 000 + φHCN^2.36 / 1.2 × 10⁶) × exp(φCO2 / 5) × Δt

Irritant fractional effective concentration (ISO 13571:2012), at each output time:

FEC = Σ φi / Fi

| Gas | Fi (ppm), default | Species names read (`SPEC_ID`) |
|---|---|---|
| HCl | 1000 | `HYDROGEN CHLORIDE`, `HCL` |
| HBr | 1000 | `HYDROGEN BROMIDE`, `HBR` |
| HF | 500 | `HYDROGEN FLUORIDE`, `HF` |
| SO2 | 150 | `SULFUR DIOXIDE`, `SO2` |
| NO2 | 250 | `NITROGEN DIOXIDE`, `NO2` |
| Acrolein | 30 | `ACROLEIN` |
| Formaldehyde | 250 | `FORMALDEHYDE` |

Each Fi can be changed with `irritant_limits_ppm`, e.g. `{"HF": 1000}`; the gases not
given keep the default. Asphyxiant species are read under `CARBON MONOXIDE`/`CO`,
`HYDROGEN CYANIDE`/`HCN` and `CARBON DIOXIDE`/`CO2`.

## Assumptions

The result lists them under `assumptions`, and the report prints them:

- Occupants are exposed from time 0 (ignition) at every device; the devices to place
  (escape routes, head height) are the user's choice, the ASET is the earliest time any
  criterion is reached at any device.
- Visibility, temperature and radiant flux are compared instantaneously with their
  limits; no heat dose (ISO 13571 convective or radiant FED) is computed.
- Gas temperature is `QUANTITY='TEMPERATURE'`; `THERMOCOUPLE` devices, which lag
  behind the gas, are not used.
- Visibility is the value FDS outputs (its `VISIBILITY_FACTOR`, 3 by default for
  light-reflecting signs, set on `&MISC`).
- The FED is integrated with the trapezoidal rule between output times, so a coarse
  device output interval (`DT_DEVC`) makes it less precise. Oxygen depletion is not
  counted.
- A missing CO2 device gives no hyperventilation factor (exp(0) = 1), a missing HCN
  device counts as no HCN; both underestimate the dose and are listed in `notes`.
- `QUANTITY='FED'` devices are read as FDS computes them (its own model, FDS User
  Guide) and compared with the FED limit.
- Gas devices at the same `XYZ`, within 1 mm, are combined into one point; gas devices
  without `XYZ` are not used.
- Volume fractions in mol/mol are multiplied by 10⁶ to give ppm; ppm and % units are
  also read, other units are ignored and listed in `notes`.
- Crossing times are linearly interpolated between output times; missing (NaN) values
  are skipped and add no dose.

## Missing devices

A criterion without device is listed in `missing` with the record to add, e.g.

```text
&DEVC ID='VIS_1', QUANTITY='VISIBILITY', XYZ=x,y,1.8 /
&DEVC ID='CO_1', QUANTITY='VOLUME FRACTION', SPEC_ID='CARBON MONOXIDE', XYZ=x,y,1.8 /
&DEVC ID='CO2_1', QUANTITY='VOLUME FRACTION', SPEC_ID='CARBON DIOXIDE', XYZ=x,y,1.8 /
```

CO is only produced when `&REAC` has a `CO_YIELD`. For an electric car built by
`fds_build_case`, add HF devices (`HYDROGEN FLUORIDE` quantity of the builder) to get
the FEC.

## Result

`aset_s` (null when no criterion is reached before the end of the run),
`aset_criterion`, `aset_location`, `end_time_s`, a one-line `message`, `criteria`
(limit, unit, direction, source, first time and up to 50 locations each, earliest
first), `missing`, `notes`, `thresholds` (every value used, defaults included) and
`assumptions`. See [ADR 0022](adr/0022-tenability-and-aset.md).
