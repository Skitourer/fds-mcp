# ADR 0002 – Own namelist parser, reference extracted from the FDS source

- Status: accepted (2026-12)
- Context: validation needs line numbers for every record and parameter, tolerance for
  free text between records (FDS ignores it), and the list of valid groups/parameters of
  the FDS version actually used.
- Decision: a small standard-library parser (`parser.py`) for FDS records; the reference
  list is generated from the `NAMELIST` declarations of FDS `Source/*.f90` by
  `scripts/extract_namelists.py` and shipped as `data/namelists.json` (FDS-6.11.2).
- Consequences: no runtime dependency; line numbers everywhere; the reference follows
  FDS releases by re-running one script.
- Rejected: `f90nml` (general Fortran namelists, no per-parameter line numbers, chokes on
  FDS free text); a hand-written list from the User Guide (drifts between versions).
