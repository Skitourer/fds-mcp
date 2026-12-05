# ADR 0021 – Vehicle design fires from public sources

- Status: accepted (2026-12)
- Context: users model electric vehicle fires in enclosed and open spaces. The heat
  release rate curve is the most debated input of such a study, and electric cars add
  hydrogen fluoride (HF). The project is open source: every value must come from a
  public, citable source, never from client or internal data.
- Decision: `fds_build_case` gains `vehicles` (`car_ice`, `car_bev`), each a
  4 x 1.5 x 1 m block whose top face burns with the single modern car curve of BRANZ
  Study Report SR 255 (2011, Appendix F, 8 MW peak), scaled by `peak_hrr_kw` and
  shifted by `ignition_time_s`. Both kinds share the curve because full-scale tests
  (Hynynen et al. 2023, Fire Safety Journal, CC BY) found peak HRR and total heat
  release not significantly affected by the traction energy. A `car_bev` releases
  `battery_kwh` x `hf_mg_per_wh` of HF (default 20 mg/Wh, low end of Larsson et al.
  2017, Scientific Reports, CC BY; above the vehicle-scale measurements) from the
  block's sides, following the same curve: FDS 6.11.2 became unstable with HRRPUA and
  a species MASS_FLUX on one surface. Values and sources live in `vehicles.py` and the
  guide topic `vehicle_fires`.
- Update (#90): full-scale INERIS tests (FIVE 2012) measured more HF than the default
  gave, and HF from combustion cars too. The battery default became 60 mg/Wh and every
  car releases `body_hf_kg` (default 0.8 kg) more; both cover those tests.
- Consequences: a car fire case is one tool call; HF can be measured by devices and
  slices; heat and HF totals were checked against a real FDS run. The curve releases
  more heat (9.5 GJ) than recent tests (5.0 to 6.7 GJ) over a shorter time; thermal
  runaway, jet flames, re-ignition and suppression are not modelled.
- Rejected: one curve per powertrain (no public test series shows a significant
  difference); digitised test curves (licence and accuracy of digitising); HF as a
  reaction product (HF does not come from the burning fuel but from the battery);
  predicting spread between cars (planned separately, #86).
