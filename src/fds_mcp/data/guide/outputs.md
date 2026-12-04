# FDS output files

| File | Content | Read with |
|---|---|---|
| `CHID.out` | diagnostics: set-up summary, time step, simulated time, CFL, final `STOP:` or `ERROR` message | `fds_get_status` |
| `CHID_hrr.csv` | heat release rate `HRR` (kW), its components (`Q_RADI`, `Q_CONV`, `Q_COND`…), mass loss rates `MLR_*` (kg/s), zone pressures; every `DT_HRR` s | `fds_read_results` |
| `CHID_devc.csv` | one column per `&DEVC` (ID = column name), every `DT_DEVC` s; with `&DUMP COLUMN_DUMP_LIMIT=T`, split into `CHID_1_devc.csv`, `CHID_2_devc.csv`… beyond `DEVC_COLUMN_LIMIT` (default 254) | `fds_read_results` |
| `CHID_ctrl.csv` | state of `&CTRL` functions (-1 false, +1 true) | – |
| `CHID.smv`, `CHID_n_m.sf` | Smokeview index and slice files (`&SLCF`, one file per slice and mesh) | `fds_read_slice` (structured slices), Smokeview |
| `*.bf`, `*.s3d`, `*.q` | boundary files, 3D smoke, Plot3D | Smokeview |
| `CHID.log` | console output of a run started by `fds_run_simulation`; input and set-up errors appear only there | `fds_get_status` |
| `CHID.stop` | not an output: creating it stops the run cleanly | `fds_stop_simulation` |

CSV format: first row units, second row column names, then one row per output time;
the first column is time in s. With `&DUMP DECIMAL_SPECIFIER='COMMA'` the separator is
`;` and the decimal mark `,`.

Useful `&DUMP` parameters: `DT_DEVC`, `DT_HRR`, `DT_SLCF`, `DT_BNDF`, `NFRAMES`.
