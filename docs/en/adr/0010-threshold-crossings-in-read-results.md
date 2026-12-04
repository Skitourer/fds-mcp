# ADR 0010 – Threshold crossings in `fds_read_results`

- Status: accepted (2026-12)
- Context: tenability checks ask when a device first crosses a limit (temperature,
  visibility, oxygen, smoke layer height). Downsampled series from `fds_read_results`
  can hide the crossing between two returned points, and the client had to find it
  itself.
- Decision: two typed parameters on `fds_read_results`, `threshold` and `crossing`
  (`above`: value >= threshold, `below`: value <= threshold). The server scans every
  row of the time window and interpolates linearly between the last row before the
  crossing and the first row beyond it; NaN values are skipped; a column already beyond
  at the first time reports that time; never reached is `null`. With `column`, the
  series gets a `threshold` entry; without it, `crossings` lists every column of the
  selected files, earliest first, then the columns that never cross, at most 100.
- Consequences: no new tool (ADR 0003, few tools); limits stay the client's choice,
  the server holds no tenability criteria, which depend on the code and the study.
  Columns of different units are listed together, each with its unit: the client
  narrows with `file` or `column`.
- Rejected: a separate `fds_check_tenability` tool with built-in criteria (values
  differ between codes and jurisdictions); crossing times computed by the client from
  downsampled points (misses short peaks).
