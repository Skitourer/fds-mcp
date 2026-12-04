# ADR 0006 – Own reader for FDS slice files

- Status: accepted (2026-12)
- Context: `fds_read_slice` needs the values of `&SLCF` planes (`CHID.smv` index,
  `CHID_n_m.sf` binary files). FDSReader (FireDynamics, listed on the FDS wiki) reads
  them and much more.
- Decision: a small reader in `slices.py` using only the standard library (`struct`,
  `array`), for structured slices (`SLCF`, `SLCC`): Fortran records, little endian,
  format taken from `Source/dump.f90` and `Source/read.f90` of FDS 6.11.2. Its
  statistics are checked against fdsreader 1.14.0 on real FDS outputs.
- Consequences: no new runtime dependency, `uvx fds-mcp-server` stays light; frames
  are streamed, so large slices do not fill memory. Terrain (`SLCT`) and geometry
  (`BNDS`) slices, boundary files and Plot3D are not read; a format change in a later
  FDS version must be followed by hand (the real outputs in `tests/data/slices` and
  the `FDS (Linux)` job detect it).
- Rejected: fdsreader as a dependency (numpy, LGPL-3.0, an API much larger than three
  statistics per time); pyfdstools (heavier still).
