# Effect distances

In the open, a fire study gives effect distances rather than an ASET: how far from the
fire each thermal or toxic threshold is reached, in each direction.
`fds_effect_distances(directory, chid, …)` computes them from the devices of a finished
run and returns a plan map; `fds_write_report` adds an "Effect distances" section for
runs that have target devices. Every value used and every assumption is returned with
the result.

## Targets to place

Lines of devices at increasing distances in each direction of interest, at target
height:

```text
&DEVC ID='RAD_E_10', QUANTITY='RADIATIVE HEAT FLUX GAS', XYZ=x,y,z, ORIENTATION=-1,0,0 /
&DEVC ID='HF_E_10', QUANTITY='VOLUME FRACTION', SPEC_ID='HYDROGEN FLUORIDE', XYZ=x,y,z /
```

`RADIATIVE HEAT FLUX GAS` is a small gas-phase target; its `ORIENTATION` should face
the fire. (`RADIATIVE HEAT FLUX` is a boundary quantity: FDS 6.11.2 refuses it at a
point in the gas.) The closer the devices, the more precise the distances.

## Thresholds

| Kind | Default | Parameter | Source |
|---|---|---|---|
| Thermal | 3, 5 and 8 kW/m² (irreversible, first lethal and significant lethal effects) | `thermal_thresholds_kw_m2` | arrêté du 29 septembre 2005, annex 2 (France) |
| Toxic | none | `toxic_thresholds`: `gas`, `ppm`, `duration_min`, `label` | the published values of your regulation (for example SEI/SEL values, AEGL) |

Gases: CO, CO2, HCN, HF, HCl, HBr, SO2, NO2, acrolein, formaldehyde.

## Method

- Origin: `origin` [x, y], or by default the centre of the burning surfaces weighted by
  HRRPUA × area.
- Directions: each device's angle seen from the origin, counted from +x towards +y,
  grouped into `sectors` equal sectors (default 8, 45° each) centred on 0°.
- Thermal value of a device: its peak flux over the run.
- Toxic value of a device: its highest mean concentration over a window of
  `duration_min` starting or ending at an output time (trapezoidal rule; 0 before the
  first and after the last output time).
- Effect distance in a sector: horizontal distance from the origin to the farthest
  device reaching the threshold, linearly interpolated (value against distance) towards
  the next farther device that does not reach it. If the farthest device still reaches
  it, the distance is a lower bound, flagged `beyond_last_device` (shown "+" in the
  report).

## Assumptions

The result lists them under `assumptions`:

- Targets are the devices; their height and orientation are the user's choice.
- Thermal thresholds are compared with the peak flux (steady exposure). The arrêté also
  gives thermal dose thresholds for short exposures; they are not computed.
- No toxic load exponent (C^n t) is used: the mean concentration over the duration is
  compared with the threshold.
- Distances are measured from the origin, not from the edge of the flames.

## Result

`origin`, `sectors`, `thresholds` (per threshold its kind, label, value, unit, source or
duration, and per sector `direction_deg`, `devices`, `distance_m`, `beyond_last_device`,
`nearest_device_m`), `missing` (thresholds without target devices) with `hints`,
`notes`, `assumptions`, then a PNG map: devices coloured by peak value of the first
threshold kind, and the outline of each distance. See
[ADR 0024](adr/0024-effect-distances.md).
