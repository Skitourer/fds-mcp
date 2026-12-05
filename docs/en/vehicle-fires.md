# Vehicle fires

`fds_build_case` places burning passenger cars, combustion (`car_ice`) or battery
electric (`car_bev`), in a room or a car park section. Each car is a 4 x 1.5 x 1 m
block on the floor; the burner on its top face follows a published car fire curve,
and the car releases hydrogen fluoride (HF), more for an electric car. The same text is served to
MCP clients by `fds_get_guide(topic="vehicle_fires")`.

## Example

```json
{
  "path": "car_park/ev.fds",
  "title": "Electric car next to a combustion car",
  "room": [12, 8, 3],
  "cell_size": 0.25,
  "fuel": "PROPANE",
  "soot_yield": 0.1,
  "co_yield": 0.05,
  "t_end": 4800,
  "vehicles": [
    {"kind": "car_bev", "x": 4, "y": 4, "battery_kwh": 50},
    {"kind": "car_ice", "x": 8.5, "y": 4, "ignition_time_s": 720}
  ],
  "devices": [{"id": "HF_1", "quantity": "HYDROGEN FLUORIDE", "x": 6, "y": 4, "z": 1.8}]
}
```

Fuel, soot and CO yields stay design choices of the study, as for any built case.
The tool returns, for each car, its grid-snapped block, HRRPUA, curve end, total
energy and HF mass.

| Vehicle field | Default | Meaning |
|---|---|---|
| `kind` | required | `car_ice` or `car_bev`. |
| `x`, `y` | required | Centre of the car on the floor, in m. |
| `orientation` | `x` | Axis of the car's long side. |
| `peak_hrr_kw` | 8000 | Peak of the curve; scales the whole curve. |
| `ignition_time_s` | 0 | Start of the curve, e.g. for a second car. |
| `ignition_heat_flux_kw_m2`, `ignition_delay_s` | none, 0 | Ignition by received heat flux instead ([Car parks](carpark.md)). |
| `battery_kwh` | required for `car_bev` | Nominal battery energy. |
| `hf_mg_per_wh` | 60 | HF released per Wh of battery (tests: 20 to 200). |
| `body_hf_kg` | 0.8 | HF from the rest of the car (refrigerant, fluorinated plastics); 0 for none. |

## Reference heat release rate curve

| Time after ignition (min) | Fraction of the peak |
|---|---|
| 0 | 0 |
| 3 | 0.1625 |
| 15 | 0.1625 |
| 24 | 0.675 |
| 25 | 1 |
| 34 | 1 |
| 38 | 0.12 |
| 68 | 0 |

- Source: BRANZ Study Report SR 255 (Collier, 2011), *Car Parks – Fires Involving
  Modern Cars and Stacking Systems*, Appendix F: single modern car, 8 MW peak, burner
  1.5 x 4 m at 1330 kW/m² on a 1 m high block.
- Heat released by the whole curve at 8 MW: about 9.5 GJ. Full-scale tests of recent
  cars (three electric, two combustion; Hynynen et al. 2023, *Fire Safety Journal*
  139, 103829) released 5.0 to 6.7 GJ and burned for about 90 min: the curve is on
  the safe side for heat, shorter in time.
- Electric and combustion cars share the curve: in those tests, peak HRR and total
  heat release depended on the scenario and the vehicle model, not significantly on
  the type of traction energy; combustion cars reached their peak sooner (fuel tank
  rupture).

## Hydrogen fluoride

- HF released = `body_hf_kg` + `battery_kwh` x `hf_mg_per_wh` (battery for `car_bev`
  only), spread over time like the HRR curve, emitted from the block's sides as the
  FDS species `HYDROGEN FLUORIDE`.
- `body_hf_kg` default 0.8 kg: HF from the rest of the car, combustion cars included.
- `hf_mg_per_wh` default 60 mg/Wh of nominal battery energy; Li-ion cell fire tests
  gave 20 to 200 mg/Wh (Larsson et al. 2017, *Scientific Reports* 7, 10018).
- Both defaults cover the INERIS full-scale tests (Lecocq, Bertana, Truchot, Marlair,
  *Comparison of the fire consequences of an electric vehicle and an internal
  combustion engine vehicle*, FIVE 2012, pp. 183-194, HAL ineris-00973680, Table 1),
  where the battery added about 56 and 28 mg/Wh:

| | Electric 1 | Diesel 1 | Electric 2 | Diesel 2 |
|---|---|---|---|---|
| Battery | 16.5 kWh | - | 23.5 kWh | - |
| Peak HRR | 4.2 MW | 4.8 MW | 4.7 MW | 6.1 MW |
| Heat released | 6.3 GJ | 6.9 GJ | 8.5 GJ | 10.0 GJ |
| HF measured | 1.54 kg | 0.62 kg | 1.47 kg | 0.81 kg |
| HF with the defaults | 1.79 kg | 0.80 kg | 2.21 kg | 0.80 kg |

- Other tests measured much less: Hynynen et al. 2023 (above) found 120 to 859 g for
  electric cars of 24 to 50 kWh and 11 to 15 g for combustion cars. The defaults are
  conservative design values; lower them for a sensitivity study.
- The battery HF peak came 25 to 30 min after ignition in the INERIS tests, in the
  plateau of the reference curve, and their peak HRR and heat stayed below the
  reference curve.
- Devices and slices of quantity `HYDROGEN FLUORIDE` give its volume fraction
  (mol/mol; x 10⁶ for ppm).

## Limits

- FDS does not model the battery's thermal runaway: the curve is imposed. Jet flames,
  explosions and re-ignition hours later are outside this model; edit the RAMP
  (`fds_edit_input`) for a delayed or second peak.
- Water from sprinklers or firefighting lowers the HRR and dissolves HF; the curve
  assumes free burning.
- Fire spread between cars: give each car its `ignition_time_s`, or a heat flux
  threshold ([Car parks](carpark.md)).

Design: [ADR 0021](adr/0021-vehicle-design-fires.md).
