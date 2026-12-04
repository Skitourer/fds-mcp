# ADR 0013 – Obtained HRR compared with the prescribed HRR

- Status: accepted (2026-12)
- Context: a burner whose fuel does not burn (under-ventilated fire, burner blocked or
  partly outside the meshes) still gives a plausible HRR curve; noticing it requires
  comparing that curve with HRRPUA x area and its ramp, which clients rarely do.
- Decision: the overview of `fds_read_results` and `fds_get_status` (completed or
  stopped run) add `hrr_check`. The prescribed curve sums every applied burner: peak
  HRR from `fires.py`, scaled by `RAMP_Q` or `TAU_Q` (tanh, or t² when negative,
  1 s by default, FDS User Guide). The window starts once the prescribed HRR passes
  half the highest value it reaches, so the growth phase does not dominate; the ratio
  of mean obtained to mean prescribed HRR gives `as prescribed` within 10 %, else
  `below` or `above`, with a message on what to check. `fds_read_results` finds the
  input file in the output folder: `CHID.fds` first, then the `.fds` whose `&HEAD
  CHID` matches (at most 50 scanned).
- Consequences: no new tool or parameter (ADR 0003). Cases the model cannot predict
  (`MATL` pyrolysis, `SPREAD_RATE`, unknown HRR, no input file) give `comparable:
  false` with the reason instead of a misleading ratio. The 10 % tolerance is a
  project heuristic: FDS adjusts burner mass fluxes to the specified area, so a fully
  burning burner stays within a few percent.
- Rejected: an input-file parameter on `fds_read_results` (the folder already holds
  it in nearly every case); comparing peaks only (one fluctuation decides); a separate
  tool (ADR 0003, few tools).
