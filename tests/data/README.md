# Test data

## Provenance

| Folder | Source | Version |
|---|---|---|
| `inputs/Fires/`, `inputs/Flowfields/` | all `.fds` of `Verification/Fires` and `Verification/Flowfields`, [firemodels/fds](https://github.com/firemodels/fds) | tag `FDS-6.11.2` (8e4c2c4) |
| `inputs/Validation/` | `Validation/FM_Burner/FDS_Input_Files/FM_15cm_Burner_C3H8_2cm.fds` and `Validation/ATF_Corridors/FDS_Input_Files/ATF_Corridors_050_kW.fds`, same repository | tag `FDS-6.11.2` |
| `results/` | real FDS outputs (`_hrr.csv`, `_devc.csv`) of those two validation cases, [firemodels/out](https://github.com/firemodels/out) (`FM_Burner/`, `ATF_Corridors/`); the `_git.txt` files give the FDS build that produced them | out@3ab71ad |
| `out/` (except `real_*`) | **synthetic** `.out` files written for this project, following the formats of FDS `Source/dump.f90` and `Source/main.f90` and the example in the FDS User Guide ("Diagnostic Output"); no real `.out` file is published in the FDS repositories | – |
| `fds_runs/tiny.fds` | written for this project: 1000-cell burner case used by the tests that run FDS | – |
| `fds_runs/slices.fds`, `slices/` | `slices.fds` written for this project (two meshes, a node slice, a cell-centred slice, a slice with an ID); `slices/` holds its real `CHID.smv` and `.sf` outputs, produced in `openbcl/fds:6.11.2`; the statistics in `test_slices.py` were checked against fdsreader 1.14.0 | FDS-6.11.2-0-g8e4c2c4 |
| `hrr/` | `open_burner.fds` (20 kW burner, open top) and `sealed_burner.fds` (200 kW burner in a closed 1 m³ box, out of oxygen after about 16 s), variants of `fds_runs/tiny.fds` written for this project, with their real `_hrr.csv` outputs; produced with the Windows build of FDS 6.11.2 | FDS-6.11.2-0-g8e4c2c4 |
| `out/real_*.out` | real outputs of `fds_runs/tiny.fds` (CHID `tiny`, and `tiny_stop` with `T_END=60` stopped by a `.stop` file; `real_running.out` is a copy taken during that run), produced in the Docker image `openbcl/fds:6.11.2` (see ADR 0005) | FDS-6.11.2-0-g8e4c2c4 |
| `steps/real_restarted_steps.csv` | real `CHID_steps.csv` of `fds_runs/tiny.fds` (CHID `long`, `T_END=600`) stopped at 19.7 s, then restarted with `restart=true, t_end=22.7` through fds-mcp-server 0.8.0; produced with the Windows build of FDS 6.11.2 | FDS-6.11.2-0-g8e4c2c4 |
| `out/real_restarted.out`, `out/real_restart_running.out` | real output of `fds_runs/tiny.fds` (CHID `rs`, `T_END=600`) stopped by a `.stop` file, then restarted with `&MISC RESTART=.TRUE.` and `T_END=130`: FDS appends the second run to the same file; `real_restart_running.out` is its first lines up to the third time step of the restarted run. Produced with the Windows build of FDS 6.11.2 | FDS-6.11.2-0-g8e4c2c4 |

Files are copied unmodified (except the truncation of `real_restart_running.out`).

The `real_*.out` files carry the date of their run and no machine name or path.

## Licence

The FDS files are NIST software and data, not subject to copyright protection in the
United States (public domain), distributed under the NIST notice reproduced in
[`LICENSE-NIST.md`](LICENSE-NIST.md). Source: National Institute of Standards and
Technology (NIST), Fire Dynamics Simulator.
