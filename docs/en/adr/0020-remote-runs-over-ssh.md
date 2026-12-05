# ADR 0020 – Remote runs over SSH (Slurm or direct)

- Status: accepted (2026-12)
- Context: large FDS cases run on parallel compute servers (HPC clusters, often with
  Slurm), not on the machine that hosts the MCP server. Users reach them with SSH keys.
  The tools must stay the same for every client, and no tool may accept a command line.
- Decision: one remote target per server, configured only by environment variables
  (`FDS_MCP_REMOTE_HOST`, `FDS_MCP_REMOTE_DIR`, `FDS_MCP_REMOTE_SCHEDULER` = `slurm` or
  `ssh`, setup line, FDS and `mpiexec` commands, Slurm partition, account and other
  site options).
  `fds_run_simulation` gets `target` (`local` or `remote`) and `wall_time_min`. The
  server writes `CHID.job.sh` from typed fields (processes, threads, wall time),
  uploads it with the input file to a folder of the remote directory derived from the
  local folder, then submits it with `sbatch` (Slurm) or starts it with `nohup`
  (direct SSH). `CHID.remote.json` next to the input keeps the job, so a server restart
  loses nothing. `fds_get_status` asks the scheduler, downloads the text outputs
  (`.out`, `_steps.csv`, `_hrr.csv`, `_devc.csv`, `.log`) while the job runs and every
  `CHID*` output once it ends, then reads them like a local run;
  `fds_stop_simulation` creates `CHID.stop` remotely (or cancels a pending job). SSH and
  SCP are the system's OpenSSH client in batch mode (keys or agent, never passwords);
  every value placed in a remote command is validated and quoted.
- Consequences: results, charts and reports work unchanged on remote runs; outputs are
  copied, which takes time for large slice files; the remote folder is kept (restart
  files stay there). Tests use a fake cluster in Python and, on Linux, a fake `ssh`
  running commands with bash; a Slurm container tests the real commands
  (ADR 0027).
- Rejected: Paramiko or AsyncSSH (a dependency, and the system client already handles
  keys, agents, jump hosts and `~/.ssh/config`); a shared file system only (not
  available everywhere); PBS and LSF now (no user yet, the scheduler commands are
  isolated so they can be added); one target per call given by the client (hosts and
  commands stay server settings).
