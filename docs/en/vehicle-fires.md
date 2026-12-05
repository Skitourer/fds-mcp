# Vehicle fires

`fds_build_case` places burning passenger cars, combustion (`car_ice`) or battery
electric (`car_bev`), in a room or a car park section. Each car is a 4 x 1.5 x 1 m
block on the floor; the burner on its top face follows a published car fire curve,
and an electric car also releases hydrogen fluoride (HF). The same text is served to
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
| `battery_kwh` | required for `car_bev` | Nominal battery energy. |
| `hf_mg_per_wh` | 20 | HF released per Wh of battery (tests: 20 to 200). |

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

- HF released = `battery_kwh` x `hf_mg_per_wh`, spread over time like the HRR
  curve, emitted from the block's sides as the FDS species `HYDROGEN FLUORIDE`.
- Default 20 mg/Wh, the low end of Li-ion cell fire tests (20 to 200 mg/Wh, Larsson
  et al. 2017, *Scientific Reports* 7, 10018). Electric cars of 24 to 50 kWh released
  120 to 859 g in the full-scale tests above, so 20 mg/Wh (1 kg for 50 kWh) covers
  them; raise it for a sensitivity study.
- Devices and slices of quantity `HYDROGEN FLUORIDE` give its volume fraction
  (mol/mol; x 10⁶ for ppm).

## Limits

- FDS does not model the battery's thermal runaway: the curve is imposed. Jet flames,
  explosions and re-ignition hours later are outside this model; edit the RAMP
  (`fds_edit_input`) for a delayed or second peak.
- Water from sprinklers or firefighting lowers the HRR and dissolves HF; the curve
  assumes free burning.
- Fire spread between cars is not predicted: give each car its `ignition_time_s`.

Design: [ADR 0021](adr/0021-vehicle-design-fires.md).
