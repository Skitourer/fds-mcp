# Running FDS

`fds_run_simulation` starts FDS on a `.fds` file of the workspace and returns at once;
`fds_get_status` follows the run and `fds_stop_simulation` ends it cleanly.

## Settings

The program is fixed by the server, never by the client:

| Variable | Default | Meaning |
|---|---|---|
| `FDS_EXECUTABLE` | `fds` on the PATH | FDS program. |
| `FDS_MPIEXEC` | `mpiexec` on the PATH | MPI launcher, used when `mpi_processes > 1` (`mpiexec -n N fds case.fds`). |
| `FDS_MCP_MAX_JOBS` | 1 | Runs allowed at the same time; further runs are queued. |

On Windows, start the server from a shell where `fds` works (the FDS command prompt, or
after `fdsinit`) so that FDS and Intel MPI find their libraries. Otherwise FDS exits at
once and `fds_get_status` reports `failed` with the missing library in `errors`.

The first parallel run (`mpi_processes > 1`) on Windows opens two Windows Firewall
prompts, for `mpiexec.exe` and `hydra_pmi_proxy.exe` (Intel MPI, in the `bin\mpi`
folder of FDS): the MPI processes talk to each other over network ports, even on one
computer. Allowing them on private networks is enough; Windows does not ask again.

## Before the start

The run is refused, with the reason and the fix, when:

- `fds_validate_input` finds an error in the file;
- the process counts break the FDS rules: more MPI processes than meshes, more meshes
  than processes without `MPI_PROCESS` on every `MESH`, an `MPI_PROCESS` beyond the
  last process (FDS `ERROR(112)`, `ERROR(115)`, `ERROR(114)`);
- `mpi_processes × openmp_threads` exceeds the CPUs of the server;
- the same file is already running or queued, or the queue already holds 20 runs;
- the file would make FDS run shell text or read files outside the workspace (see
  [security](http.md#security-model)).

A `CHID.stop` left by an earlier stop is removed (FDS refuses to start with it).

## Queue

When `FDS_MCP_MAX_JOBS` runs are already going, a checked run is queued instead of
refused ([ADR 0014](adr/0014-run-queue.md)): `fds_run_simulation` returns `state`
`queued` and `queue_position`, and the server starts it by itself when a run ends, in
submission order. A whole series (mesh sensitivity study, variants) can be submitted at
once and compared with `fds_compare_results` once done.

- `fds_get_status` reports `queued` and the position; `fds_stop_simulation` takes the
  run out of the queue.
- The checks run at submission; `restart` and `t_end` edit the input file at once.
- If FDS cannot be started when the turn comes, the run is `failed` with the reason.
- The queue lives in the server's memory: it is lost if the server stops (runs already
  going carry on).

## During and after the run

- FDS runs in the folder of the input file, writes its outputs there and its console
  output to `CHID.log`. It keeps running if the client closes the server.
- `fds_get_status` combines the process state, `CHID.out` and `CHID.log`: FDS 6.11
  reports input errors only on its console and exits with code 0.
- `remaining_wall_s` estimates the wall-clock time left: the median speed of the last
  intervals of `CHID_steps.csv` (simulated seconds per second), so a pause or a
  restart does not skew it; null when the run is not going or FDS has not written
  enough rows.
- The `job_id` is the path of the input file: after a server restart, or for a run
  started by hand, `fds_get_status` rebuilds the state from the files.
- `fds_stop_simulation` creates `CHID.stop`; FDS checks it at each time step, writes its
  outputs and a restart file, then ends. A run that ignores it must be stopped by hand.

## Restarting a run

FDS resumes a run from its `CHID_n.restart` files (one per mesh, written when the run is
stopped or every `DT_RESTART` s) when the input file has `&MISC RESTART=.TRUE.`.

- `fds_run_simulation(path, restart=true, t_end=…)` writes `RESTART=.TRUE.` in `&MISC`
  (the record is added before `&TAIL` if absent) and `T_END` in `&TIME`; nothing else
  in the file changes, and `notes` lists the changes. `restart=false` removes
  `RESTART` to start again from 0; without `restart` the file runs as written.
- The launch is refused if a restart file is missing (`RESTART_CHID` is honoured) or
  if `T_END` is not beyond the time already simulated.
- FDS appends the restarted run to `CHID.out` and to the CSV files; `fds_get_status`
  reads the last run and takes the end time from the input file.

Design: [ADR 0007](adr/0007-running-fds-from-the-server.md),
[ADR 0012](adr/0012-restart-edits-the-input-file.md).
