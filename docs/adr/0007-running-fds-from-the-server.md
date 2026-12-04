# ADR 0007 – Running FDS from the server

- Status: accepted (2026-12)
- Context: `fds_run_simulation`, `fds_get_status` and `fds_stop_simulation` must start
  and follow runs of hours or days from any MCP client, including over HTTP, without
  letting a client run arbitrary commands.
- Decision: `runner.py` starts the program fixed by the server (`FDS_EXECUTABLE`, else
  `fds` on the PATH; `FDS_MPIEXEC -n N` in front when `mpi_processes > 1`) as an
  argument list, never through a shell, in the folder of a `.fds` file of the
  workspace, detached from the server (new session / process group), console output
  in `CHID.log`. The `job_id` is the input path: the state is rebuilt from `CHID.out`
  and `CHID.log`, so it survives a server restart and covers runs started elsewhere.
  Before starting: `fds_validate_input` errors, the MPI rules of `Source/read.f90`
  (ERROR 112/114/115), CPU count, `FDS_MCP_MAX_JOBS` (default 1), and inputs that
  would make FDS run shell text (`&DUMP RESULTS_DIR` goes unquoted to `mkdir -p`) or
  read files outside the workspace (`&CATF OTHER_FILES`), and input file names with
  shell characters (a `.bat` launcher goes through `cmd.exe` on Windows). FDS gets
  the server environment without `FDS_MCP_TOKEN`. Stop = `CHID.stop`.
- Consequences: no job database; a run whose process died without a final message
  in `CHID.out` reads as `running` once the server has restarted (reported as not
  tracked). No forced kill: a run that ignores `CHID.stop` is stopped by hand.
- Rejected: client-supplied command lines or `fds_local` options; an in-memory job
  table only (lost on every restart of a stdio client); a job queue (one machine,
  few long runs).
