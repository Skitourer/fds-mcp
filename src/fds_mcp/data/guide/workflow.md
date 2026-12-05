# Working with FDS through this server

Typical sequence for an FDS input file (`.fds`):

0. Without access to the server's files (e.g. a web chat): `fds_list_files` to find
   cases, `fds_read_input` to read one, `fds_write_input` to create a file (each
   write returns the validation) and `fds_edit_input` to change one parameter.
   For a fire in a rectangular room, `fds_build_case` writes a complete, valid file
   from a short description (room, cell size, fire, fuel yields, openings, devices).
   `fds_create_variant` copies a case under a new name (and CHID) with some
   parameters changed or the mesh refined, for a study of several runs.

1. `fds_validate_input` — fix every `error` (FDS would stop or silently drop
   something), review `warning`s, read `info`s (mesh resolution D*/dx).
2. `fds_summarize_input` — check meshes, cell count, duration, fires and requested
   outputs against the intent of the study.
3. `fds_run_simulation` — starts FDS in the background (the file is validated
   first); then `fds_get_status` every few minutes until `state` is no longer
   `running`; `fds_stop_simulation` stops cleanly, and `fds_run_simulation` with
   `restart=true` (and a larger `t_end`) resumes it. Runs started outside the server
   can be followed with `fds_get_status` too. Use `mpi_processes` only with several
   meshes (one process per mesh, or `MPI_PROCESS` on every `MESH`).
4. `fds_read_results` — heat release rate (`CHID_hrr.csv`) and device time series
   (`CHID_devc.csv`); ask for one column over a time window for details, or give a
   `threshold` to get the first time each device crosses a tenability limit. Check
   `hrr_check`: a fire that releases less than prescribed is often under-ventilated.
5. `fds_compare_results` — the same column (HRR or a device) of 2 to 4 runs, e.g. a
   mesh sensitivity study (same case, cells halved) or design variants. Submit all
   the runs at once: those beyond the server's limit are queued and start by themselves.
6. `fds_read_slice` — planes of a quantity (`&SLCF`): list them, then get the minimum,
   maximum and mean over time of one plane, e.g. temperature or visibility.
   With `point`, the value over time at one place, e.g. visibility at head height on
   an escape route, and with `threshold` when it first drops below a tenability limit.
7. `fds_plot_results` and `fds_plot_slice` — show the user a curve (HRR, devices,
   several runs) or a map of a plane at one time as an image, with its key numbers.
8. `fds_check_tenability` — the ASET of a run: first time each tenability criterion
   (visibility, temperature, radiant flux, FED, FEC) is reached at each device, with
   the limits and assumptions used; show them to the user (topic `tenability`).
   Outdoors, `fds_effect_distances` gives how far each thermal or toxic threshold
   reaches in each direction, with a map.
9. `fds_write_report` — at the end of a study, a Markdown report with charts next to
   the main case (variants and mesh sensitivity runs after it), with tenability
   thresholds such as visibility below 10 m; show the user its points to check.

Issue levels: `error` = must be fixed before running; `warning` = probably a mistake;
`info` = worth knowing.

Other topics: `mesh_resolution`, `best_practices`, `common_errors`, `outputs`,
`vehicle_fires`, `tenability`.

Paths: relative paths are resolved against the server's workspace; when the server runs
over HTTP, files outside its workspace are refused.
