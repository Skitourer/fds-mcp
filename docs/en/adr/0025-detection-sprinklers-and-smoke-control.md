# ADR 0025 – Detection, sprinklers and smoke control in the case builder

- Status: accepted (2026-12)
- Context: studies of offices and public buildings compare cases with and without
  detection, sprinklers and smoke extraction. These need several linked FDS records
  (PROP, DEVC, PART, SURF, VENT) whose defaults matter.
- Decision: `fds_build_case` gains `detectors`, `sprinklers` and `mechanical_vents`,
  in a pure module `protection.py`. Defaults are FDS 6.11.2 defaults (obscuration
  3.24 %/m, length 1.8 m, spray angles, `TAU_V`) or cited values (68 °C bulbs, RTI 50
  quick response); flow rate, drop size and drop speed of a sprinkler are required.
  Vents start at time 0, at a given time (TIME device) or on a detector. The FDS log
  `CHID_devc_ctrl_log.csv` is read by `fds_read_results` (`activations`) and the report.
- Consequences: a with/without comparison is a build plus a variant; activation
  times come without reading curves. Ducts, fans and pressure losses are not modelled
  (`VOLUME_FLOW` on the vent).
- Rejected: HVAC networks in the builder (too many inputs for a structured
  description); one shared PROP for all sprinklers (a per-head PROP keeps each value
  editable by `fds_edit_input`).
