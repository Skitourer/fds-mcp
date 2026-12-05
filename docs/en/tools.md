# Tools

Everything is exposed as tools (no client needs resources or prompts); names start with
`fds_`, choices are enums. Paths are absolute or relative to the server
[workspace](install.md#options-and-environment-variables).

Usual order: `fds_validate_input` → `fds_summarize_input` → `fds_run_simulation` →
`fds_get_status` until the run ends → `fds_read_results` and `fds_read_slice`;
`fds_compare_results` to compare runs; `fds_plot_results` and `fds_plot_slice` to show
them as images; `fds_check_tenability` for the ASET; `fds_write_report` to end a study
with a report.

## Input files

| Tool | Purpose |
|---|---|
| `fds_validate_input(path, min_level)` | Checks an `.fds` file: unknown groups/parameters (reference extracted from the FDS 6.11.2 source), `&HEAD`, `&TIME`/`T_END`, `&MESH`, OBST/VENT/DEVC inside the meshes (`MULT` expanded), undefined `SURF_ID`/`MATL_ID`/`PROP_ID`/`CTRL_ID`/`DEVC_ID`/`PART_ID`/`RAMP` references, duplicate IDs, D*/dx of each fire, cells unevenly spread across MPI processes (`MESH`/`MPI_PROCESS`). Issues have a level (`error`, `warning`, `info`), a code and a line; `min_level` filters them. |
| `fds_summarize_input(path)` | Meshes, cells, cell sizes, duration, fires (HRRPUA × area → HRR), devices by `QUANTITY`, requested outputs. |
| `fds_list_files(directory)` | Subfolders, `.fds` files and cases with outputs (by CHID: `out`, `smv`, `hrr`, `devc`) of one workspace folder, bounded. |
| `fds_read_input(path, start_line, max_lines)` | Text of an `.fds` file, at most 500 lines at a time, with the next line to read. |
| `fds_write_input(path, content, overwrite)` | Creates or replaces an `.fds` file (missing folders created, previous version kept as `NAME.fds.bak`), then returns its validation; written even with errors so it can be fixed. |
| `fds_edit_input(path, group, parameter, value, record_id, line)` | Sets (number, true/false, string, list of numbers) or removes one parameter of one record, chosen by ID, by line or as the only record of its group; the rest of the text is kept; returns the validation. |
| `fds_build_case(path, title, room, cell_size, fuel, soot_yield, co_yield, t_end, fire, vehicles, openings, devices, slices, meshes, outdoor, wind, domain_margins, detectors, sprinklers, mechanical_vents, jet_fans, …)` | Writes a complete, valid input file for a fire in a rectangular room or outdoors: meshes aligned on the room with cell counts made of 2, 3 and 5, split along x for MPI; square burner snapped to the grid with HRRPUA set so the HRR is exact; t² growth (`slow` to `ultrafast`) or steady; wall openings to the outside, snapped to the grid too; devices and slices. `vehicles` adds burning cars, combustion or electric, with a published car fire curve and its HF, more for an electric car ([Vehicle fires](vehicle-fires.md)); a case has a `fire`, `vehicles` or both. `outdoor` opens every boundary but the ground, `wind` adds an `&WIND` (speed, direction, uniform or atmospheric profile) and `domain_check` compares the room left around each fire with multiples of its flame height, suggesting a larger domain ([Open-air fires and wind](outdoor.md)). In a room, `detectors`, `sprinklers` and `mechanical_vents` (extraction or supply, started at a time or by a detector) add fire protection ([Detection, sprinklers and smoke control](protection.md)). For car parks, a car can ignite when the heat flux it receives reaches a threshold, and `jet_fans` push smoke along ([Car parks](carpark.md)). Fuel yields are required ([ADR 0016](adr/0016-case-builder.md)). |
| `fds_create_variant(source, path, changes, cell_size_factor, overwrite)` | Copies an `.fds` file under a new name whose stem becomes the CHID (outputs never collide), sets a list of parameters (as `fds_edit_input`), and multiplies the cell size of every mesh by `cell_size_factor` (0.5: a mesh twice as fine); returns the changes, the cells before and after, the expected cost, obstructions and vents off the new grid, and the validation ([ADR 0017](adr/0017-case-variants.md)). |

Clients without access to the server's files (web chats) create and change cases with
the last six tools ([ADR 0015](adr/0015-tools-write-input-files.md)). A file being run
or queued cannot be written or edited.

Example `fds_validate_input` summary:

```text
simple_test.fds: OK - 0 error(s), 0 warning(s), 1 info(s)
[info] line 9 &SURF: fire SURF 'BURNER': HRR ~ 160.0 kW (1000 kW/m2 x 0.16 m2), D* = 0.461 m, dx = 0.1 m, D*/dx = 4.6 (4-10: coarse)
```

## Running FDS

| Tool | Purpose |
|---|---|
| `fds_run_simulation(path, mpi_processes, openmp_threads, restart, t_end, target, wall_time_min)` | Validates the file (refused if it has errors), then starts FDS in the background in the file's folder and returns a `job_id` (the input path); when the server already runs `FDS_MCP_MAX_JOBS` runs, the run is queued and starts by itself ([Running FDS](running-fds.md#queue)). `restart=true` resumes a stopped run from its restart files, `t_end` sets a new end time; both edit the input file ([Running FDS](running-fds.md#restarting-a-run)). `target="remote"` submits the run to the compute server configured on the MCP server (Slurm or SSH), with `wall_time_min` as its time limit; status, stop and the outputs copied back work the same ([Running FDS](running-fds.md#remote-runs)). |
| `fds_get_status(job_id)` | `running`, `completed`, `stopped by user`, `failed` or `not started`; simulated time, progress, estimated wall-clock time left (`remaining_wall_s`, from the recent speed in `CHID_steps.csv`), time step, CFL, `ERROR`/`WARNING` lines from `CHID.out` and `CHID.log`; once the run has ended, `hrr_check` as in `fds_read_results`. Also follows runs started outside the server. |
| `fds_stop_simulation(job_id)` | Creates `CHID.stop`: FDS ends cleanly at the next time step and writes a restart file. A queued run is taken out of the queue. |

Details and settings: [Running FDS](running-fds.md).

## Results

| Tool | Purpose |
|---|---|
| `fds_read_results(directory, chid, file, column, t_start, t_end, threshold, crossing, …)` | `file` = `all`/`hrr`/`devc`: columns, units, min/max/time of max/final value, bounded preview; with `column`, one series over a time window, downsampled. With `threshold` and `crossing` (`above`/`below`): first time each column crosses the threshold, interpolated from every row (tenability checks, [ADR 0010](adr/0010-threshold-crossings-in-read-results.md)). The overview adds `hrr_check`: mean HRR obtained against the HRR the input file prescribes (HRRPUA x area, `RAMP_Q`/`TAU_Q`), verdict `as prescribed`/`below`/`above` and what to check, e.g. an under-ventilated fire ([ADR 0013](adr/0013-hrr-check.md)), and `activations`: the state changes FDS logs in `CHID_devc_ctrl_log.csv` (detectors, sprinklers, timers). |
| `fds_compare_results(inputs, column, t_start, t_end, threshold, crossing, max_points)` | One column (HRR or a DEVC ID) of 2 to 4 runs given by their `.fds` files, reference first: the others are interpolated onto the reference times over the common time range. Per run max, time of max, final value, optional threshold crossing; per other run max and mean absolute difference and max difference relative to the reference peak; bounded aligned points. For mesh sensitivity studies and variants ([ADR 0011](adr/0011-comparing-runs.md)). |
| `fds_read_slice(directory, chid, slice_number, t_start, t_end, max_times, point, threshold, crossing)` | Without `slice_number`: the structured slices (`&SLCF`) of the case, numbered, with quantity, unit and plane (`y = 0.4 m`). With a number: minimum, maximum and mean of that plane over every mesh at each output time (bounded), overall extremes with time and location. With a `point` [x, y, z]: the value over time at the nearest slice point (no interpolation; on a plane, the coordinate across it is ignored), with its distance, statistics and, with `threshold`, the first time it is crossed. Reads `CHID.smv` and `CHID_*.sf` directly. |
| `fds_plot_results(inputs, columns, t_start, t_end, threshold, crossing)` | PNG chart of 1 to 4 columns (HRR or DEVC IDs, same unit) of 1 to 4 runs given by their `.fds` files, at most 8 curves, with an optional dashed threshold line. Returns a JSON summary (per curve max, time of max, final value, first crossing) then the image, which chat clients show ([ADR 0018](adr/0018-charts-as-images.md)). |
| `fds_plot_slice(directory, chid, slice_number, time, value_min, value_max)` | PNG colour map of a plane slice at the output time nearest to `time` (the last one by default), every mesh on one colour scale, optionally fixed by `value_min` and `value_max` (e.g. visibility 0 to 30 m). Returns a summary (quantity, plane, time drawn, min, max) then the image. Volume slices are refused. |
| `fds_check_tenability(directory, chid, visibility_m, temperature_c, radiant_flux_kw_m2, fed, fec, irritant_limits_ppm)` | Tenability of a finished run: per criterion (visibility, gas temperature, radiant flux, asphyxiant FED from CO/HCN/CO2, irritant FEC from HF/HCl/…, ISO 13571) the first time it is reached at each device, and the ASET, the earliest. Every limit can be changed; the result gives the values used, their sources, the assumptions, and the records to add for criteria without devices ([Tenability and ASET](tenability.md)). |
| `fds_effect_distances(directory, chid, thermal_thresholds_kw_m2, toxic_thresholds, sectors, origin)` | Effect distances around an open-air fire: per threshold (thermal 3, 5, 8 kW/m² by default, arrêté du 29 septembre 2005; toxic values given with their exposure duration) and per direction sector, the farthest distance where target devices reach it, interpolated; a summary with the values and assumptions, then a plan map ([Effect distances](effects.md)). |
| `fds_write_report(inputs, title, thresholds, tenability, effects)` | Markdown study report with PNG charts for 1 to 4 runs (main case first), written to `CHID_report/` next to the main case: per run cells, cell size, T_END, prescribed peak HRR, D*/dx, state and wall clock; input checks; HRR curves and `hrr_check`; activations; curves and tables of up to 8 devices across runs, with first crossing times of optional `thresholds` (`column`, `value`, `crossing`); the tenability criteria and ASET of each run (as `fds_check_tenability`, limits changed with `tenability`, assumptions printed); effect distances of runs with target devices, with a map (as `fds_effect_distances`, thresholds changed with `effects`); maps of the main case's plane slices at its last output time; points to check. Returns the path, the files, a summary and the report text ([ADR 0019](adr/0019-study-report.md)). |

## Guide

| Tool | Purpose |
|---|---|
| `fds_get_guide(topic)` | `topic` = `workflow`, `mesh_resolution` (D*/dx, cell size table), `best_practices`, `common_errors`, `outputs`, `vehicle_fires` (car fire curve, HF, sources and limits), `tenability` (ASET criteria, limits, formulas, assumptions). Also published as resources `fds://guide/{topic}` for clients that use them. |
