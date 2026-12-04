# ADR 0016 – Room fire case builder

- Status: accepted (2026-12)
- Context: a model writing a whole `.fds` file makes syntax and consistency mistakes
  (meshes not aligned, burner area off the grid so the HRR differs, wrong `TAU_Q`
  sign), more so a smaller model running on a company's own servers.
- Decision: `fds_build_case` takes a typed description of the most common study, a
  fire in a rectangular room (dimensions, target cell size, burner centre, side, peak
  HRR and growth, fuel, soot and CO yields, wall openings, devices, slices, meshes) and
  writes the file. The pure module `casebuilder.py` picks cell counts with factors 2,
  3 and 5 (FDS pressure solver), splits the room along x, snaps the burner and the
  openings to grid lines and derives HRRPUA from the snapped area, and turns t² growth into a negative
  `TAU_Q` from the NFPA 92 / SFPE coefficients; adjustments are listed in `notes`.
- Consequences: the client fills fields, the server guarantees a consistent file;
  other geometries start from it and go on with `fds_edit_input` or
  `fds_write_input`. Fuel yields have no default: they are engineering choices.
  Fuels are limited to those FDS 6.11.2 accepts without a `&SPEC` (each run by a
  live test), plus `POLYURETHANE`, which FDS does not predefine: it is written with
  its `&SPEC FORMULA` and heat of combustion from the FDS verification case
  `couch.fds`.
- Rejected: templates with placeholders (no consistency checks); a general geometry
  description (obstructions, several rooms) in the first version (a large schema that
  small models fill badly); default yields (a silent choice that drives visibility
  results).
