# Detection, sprinklers and smoke control

`fds_build_case` can add smoke detectors, sprinklers and mechanical vents (smoke
extraction, air supply) to a room, so that a study can compare a case with and without
them. Defaults are FDS defaults or cited values, all changeable; inputs with no safe
default are required. The tool returns the assumptions with the result.

## Smoke detectors (`detectors`)

| Field | Default | Source |
|---|---|---|
| `id`, `x`, `y`, `z` | required | position, usually just below the ceiling |
| `activation_obscuration_pct_m` | 3.24 %/m | FDS default (`Source/read.f90`) |
| `length_m` | 1.8 m | FDS default, Heskestad length scale of the chamber model |

Written as a `&PROP QUANTITY='CHAMBER OBSCURATION'` and a `&DEVC` per detector.

## Sprinklers (`sprinklers`)

| Field | Default | Source |
|---|---|---|
| `id`, `x`, `y`, `z` | required | head position |
| `flow_rate_l_min` | required | sprinkler data sheet (K-factor and pressure) |
| `drop_diameter_um` | required | median drop size of the spray |
| `drop_speed_m_s` | required | drop speed at the head |
| `activation_temperature_c` | 68 °C | usual glass bulb rating (red bulb, EN 12259-1 / NFPA 13 ordinary class) |
| `rti` | 50 (m·s)^½ | upper bound of quick response sprinklers (EN 12259-1, NFPA 13) |
| `spray_angle_min_deg`, `spray_angle_max_deg` | 60°, 75° | FDS defaults |

Written as `&SPEC ID='WATER VAPOR'`, one `&PART` per drop diameter, and a `&PROP
QUANTITY='SPRINKLER LINK TEMPERATURE'` (with `C_FACTOR=0`) and a `&DEVC` per head.
Water sprays make a run slower.

## Mechanical vents (`mechanical_vents`)

| Field | Default | Meaning |
|---|---|---|
| `id` | required | ID of the `&SURF` and `&VENT` |
| `kind` | required | `extraction` (out of the room) or `supply` (into it) |
| `face` | required | `ceiling`, `x_min`, `x_max`, `y_min`, `y_max` |
| `start`, `end` | required | along x on the ceiling, along the wall otherwise (m) |
| `low`, `high` | required | along y on the ceiling, heights on a wall (m) |
| `flow_m3_s` | required | volume flow (`VOLUME_FLOW`, positive for extraction) |
| `activation_time_s` | none | start at this time (a `&DEVC QUANTITY='TIME'` with `SETPOINT`) |
| `detector_id` | none | start when this detector or sprinkler activates (`VENT DEVC_ID`) |
| `ramp_time_s` | 1 s | time to reach the flow, FDS default `TAU_V` |

Without `activation_time_s` or `detector_id` the vent runs from time 0. Vent edges are
moved to the nearest grid line (noted); the volume flow is kept.

## Activation times

FDS logs every state change in `CHID_devc_ctrl_log.csv`. `fds_read_results` returns it
as `activations` (time, DEVC or CTRL, ID, activated, triggering value) and
`fds_write_report` lists them in an "Activations" section.

## With and without

A case without extraction is a variant: `fds_create_variant` with
`{"group": "SURF", "parameter": "VOLUME_FLOW", "value": 0, "record_id": "EXTRACT_1"}`,
then `fds_compare_results` or `fds_write_report` on both runs.

## Assumptions

- Detectors use the FDS chamber obscuration model; sprinklers the FDS link temperature
  model with one drop size per head.
- Mechanical vents set a volume flow over the vent area, reached with the FDS tanh ramp;
  ducts and fans are not modelled.

See [ADR 0025](adr/0025-detection-sprinklers-and-smoke-control.md).
