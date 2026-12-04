# ADR 0014 – Run queue in memory

- Status: accepted (2026-12)
- Context: `fds_run_simulation` refused a launch when `FDS_MCP_MAX_JOBS` runs were
  going, so a series (mesh sensitivity study, variants) needed the client to come back
  and launch each run in turn.
- Decision: a run checked at submission is queued instead of refused (state `queued`,
  `queue_position`); a daemon thread of the `JobManager` starts queued runs in
  submission order as slots free up (checked every second) and ends when the queue is
  empty. At most 20 queued runs; the same file cannot be queued twice;
  `fds_stop_simulation` takes a run out of the queue; a run FDS cannot start when its
  turn comes is reported `failed` with the reason.
- Consequences: no new tool or parameter (ADR 0003). The queue is in memory only:
  lost if the server stops, as the tracking of processes already was (runs going carry
  on and are rebuilt from their files). `restart` and `t_end` edit the input file at
  submission.
- Rejected: a queue persisted on disk (a server restarted with other settings or
  another workspace would start stale runs, and stdio servers stop with their client);
  starting queued runs only when a client calls a tool (the series would stall once
  the client stops polling); an opt-in `queue` parameter (refusing is never what the
  caller wants).
