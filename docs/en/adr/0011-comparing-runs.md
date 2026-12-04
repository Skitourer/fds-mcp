# ADR 0011 – Comparing runs with `fds_compare_results`

- Status: accepted (2026-12)
- Context: mesh sensitivity studies and design variants compare the same column (HRR,
  a device) of several runs. Runs write at different times (`DT_DEVC`, `DT_HRR`, mesh
  time steps) and may end at different times; aligning them by hand from
  `fds_read_results` was slow and error-prone for a client.
- Decision: a read-only tool `fds_compare_results` (pure logic in `comparison.py`).
  Runs are given as 2 to 4 `.fds` input files, like `job_id`: outputs are read next to
  each file with the CHID FDS gives them. The first run is the reference; the others
  are interpolated linearly onto its output times, over the time range every run
  covers. Per run: max, time of max, final value (own window), optional threshold
  crossing (ADR 0010); per other run: max and mean absolute difference, time of the
  max, max difference relative to the reference peak. Aligned points are bounded.
- Consequences: one more tool, justified by a use distinct from reading one run (ADR
  0003). Interpolation smooths peaks shorter than the reference output step, so the
  reference should be the run with the finest output step when it matters. Different
  units are refused.
- Rejected: `directory` + `chid` pairs (two parallel lists, easy to mismatch);
  interpolation onto a common uniform grid (adds points no run wrote); a convergence
  verdict computed by the server (acceptance criteria belong to the study).
