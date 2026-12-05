# Vehicle fires (passenger cars, combustion and electric)

`fds_build_case` places burning cars with `vehicles`: each is a 4 x 1.5 x 1 m block on
the floor, the burner on its top face follows the reference curve below, scaled by
`peak_hrr_kw`, and starts at `ignition_time_s`.

Reference heat release rate curve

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

- Source: BRANZ Study Report SR 255 (Collier, 2011), "Car Parks – Fires Involving
  Modern Cars and Stacking Systems", Appendix F: single modern car, 8 MW peak, burner
  1.5 x 4 m at 1330 kW/m2 on a 1 m high block. The same report uses 4 MW for older
  cars.
- Heat released by the whole curve at 8 MW: about 9.5 GJ. Full-scale tests of recent
  cars (three electric, two combustion, Hynynen et al. 2023, Fire Safety Journal 139,
  103829) released 5.0 to 6.7 GJ with burning times of about 90 min: the reference
  curve is on the safe side for heat and shorter in time.
- Electric and combustion cars share the curve: in the same tests, peak HRR and
  total heat release "were affected by the fire scenario and vehicle model (size of
  vehicle) but not significantly by the type of traction energy"; the time to the
  peak was shortest for the combustion cars (fuel tank rupture). Change
  `peak_hrr_kw` or the RAMP (fds_edit_input) for a larger vehicle or a specific test.

Hydrogen fluoride (HF)

- HF released = `body_hf_kg` + `battery_kwh` x `hf_mg_per_wh` (battery for `car_bev`
  only), spread over time like the HRR curve, emitted from the block's sides as the
  species `HYDROGEN FLUORIDE`. Set `body_hf_kg` to 0 for no HF from a combustion car.
- `body_hf_kg` default 0.8 kg: HF from the rest of the car (air-conditioning
  refrigerant, fluorinated plastics), released by combustion cars too.
- `hf_mg_per_wh` default 60 mg/Wh of nominal battery energy: Larsson et al. 2017
  (Scientific Reports 7, 10018) measured 20 to 200 mg/Wh in Li-ion cell fires.
- Both defaults cover the INERIS full-scale tests (Lecocq et al., FIVE 2012,
  pp. 183-194, HAL ineris-00973680, Table 1), where the battery added about 56 and
  28 mg/Wh:

| | Electric 1 | Diesel 1 | Electric 2 | Diesel 2 |
|---|---|---|---|---|
| Battery | 16.5 kWh | - | 23.5 kWh | - |
| Peak HRR | 4.2 MW | 4.8 MW | 4.7 MW | 6.1 MW |
| Heat released | 6.3 GJ | 6.9 GJ | 8.5 GJ | 10.0 GJ |
| HF | 1.54 kg | 0.62 kg | 1.47 kg | 0.81 kg |
| Model with defaults | 1.79 kg | 0.80 kg | 2.21 kg | 0.80 kg |

- Other tests measured much less: Hynynen et al. 2023 found 120 to 859 g for electric
  cars of 24 to 50 kWh and 11 to 15 g for combustion cars. The defaults are
  conservative design values; lower them for a sensitivity study.
- The battery HF peak came 25 to 30 min after ignition in the INERIS tests, in the
  plateau of the reference curve.
- Measure it with a device or slice of quantity "HYDROGEN FLUORIDE" (volume fraction,
  mol/mol; x 1e6 for ppm).

Limits

- FDS does not model the battery's thermal runaway: the curve is imposed. Jet flames,
  explosions and re-ignition hours later are outside this model; represent a delayed
  peak or a second peak by editing the RAMP.
- Water from sprinklers or firefighting reduces the HRR and dissolves HF; the curve
  assumes free burning.
- The fuel, soot and CO yields of `&REAC` stay design choices of the study; the
  vehicle sets only the HRR and HF.
- Fire spread from car to car: give each car its `ignition_time_s` (for example
  from the test series the study relies on), or an `ignition_heat_flux_kw_m2`, a
  design threshold with no default, so the car ignites when the gauge heat flux at
  the centre of one of its exposed faces reaches it (plus `ignition_delay_s`).
