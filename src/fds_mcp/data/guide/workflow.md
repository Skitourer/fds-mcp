# Working with FDS through this server

Typical sequence for an FDS input file (`.fds`):

1. `fds_validate_input` — fix every `error` (FDS would stop or silently drop
   something), review `warning`s, read `info`s (mesh resolution D*/dx).
2. `fds_summarize_input` — check meshes, cell count, duration, fires and requested
   outputs against the intent of the study.
3. Run FDS (`fds_run_simulation`, then `fds_get_status` until it ends;
   `fds_stop_simulation` to stop cleanly). These three tools are not available yet:
   run FDS outside this server for now.
4. `fds_read_results` — heat release rate (`CHID_hrr.csv`) and device time series
   (`CHID_devc.csv`); ask for one column over a time window for details.
5. `fds_read_slice` — planes of a quantity (`&SLCF`): list them, then get the minimum,
   maximum and mean over time of one plane, e.g. temperature or visibility.

Issue levels: `error` = must be fixed before running; `warning` = probably a mistake;
`info` = worth knowing.

Other topics: `mesh_resolution`, `best_practices`, `common_errors`, `outputs`.

Paths: relative paths are resolved against the server's workspace; when the server runs
over HTTP, files outside its workspace are refused.
