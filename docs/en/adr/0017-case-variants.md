# ADR 0017 – Case variants

- Status: accepted (2026-12)
- Context: a study is several runs of one case (larger fire, another opening, finer
  mesh). Without file access, a client would read the whole file and write it again
  for each variant, a long and error-prone round trip, and could forget to change the
  CHID, so the variant's outputs would overwrite the source's in the same folder.
- Decision: `fds_create_variant` copies an input file under a new name, sets
  `&HEAD CHID` to that name, applies a list of single-parameter changes with the same
  textual edit as `fds_edit_input`, then multiplies the `IJK` of every `&MESH` by
  `refine_mesh`. The pure module `variants.py` refuses a change to the CHID, a factor
  outside 0.1 to 8, and cell counts that would not stay whole; it reports the cells
  before and after, cell counts with factors other than 2, 3 and 5, and the expected
  cost (cells × factor³, time step ÷ factor, so about factor⁴ times as long), and
  lists the obstructions and vents that were on the grid and fall off the new one (FDS would move their
  faces, changing their size and a burner's HRR).
- Consequences: one call per variant, comments and layout kept; the variants then go
  through the run queue (ADR 0014) and `fds_compare_results`. Obstructions, vents and
  burners keep their coordinates: the client adjusts those reported off the grid.
- Rejected: a parameter sweep that writes and runs many files in one call (a large
  output, and runs started without the user seeing each file); refining by a target
  cell size (meshes of different sizes would need different factors, which breaks
  the alignment of neighbouring meshes).
