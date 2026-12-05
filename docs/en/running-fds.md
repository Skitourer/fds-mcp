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

## Remote runs

!!! note "Tested on a single-node Slurm cluster"
    Each change is tested against a real single-node Slurm cluster in a container
    (real `ssh`, `scp`, `sbatch`, `squeue`, `scancel`; [ADR 0027](adr/0027-remote-runs-against-a-slurm-container.md)),
    not on a production cluster. If you use one, please report its setup (scheduler,
    launcher, login method) and what worked or failed in an issue.

Large cases can run on a compute server (an HPC cluster with Slurm, or a big machine
reached over SSH) instead of the machine of the MCP server. The target is configured on
the server only:

| Variable | Default | Meaning |
|---|---|---|
| `FDS_MCP_REMOTE_HOST` | none (no remote target) | SSH destination: `user@host` or an alias of `~/.ssh/config`. |
| `FDS_MCP_REMOTE_DIR` | required | Absolute folder on the remote server; each local case folder gets a subfolder. |
| `FDS_MCP_REMOTE_SCHEDULER` | `slurm` | `slurm` (`sbatch`, `squeue`, `scancel`) or `ssh` (started with `nohup`). |
| `FDS_MCP_REMOTE_SETUP` | none | Shell line run before FDS, e.g. `module load fds/6.11.2`. |
| `FDS_MCP_REMOTE_FDS`, `FDS_MCP_REMOTE_MPIEXEC` | `fds`, `mpiexec` | Commands on the remote server. |
| `FDS_MCP_SLURM_PARTITION`, `FDS_MCP_SLURM_ACCOUNT` | none | Slurm partition and account of the jobs. |
| `FDS_MCP_SLURM_OPTIONS` | none | Other `#SBATCH` options the site requires, space-separated, in the `--name=value` form: `--qos=normal --mem-per-cpu=2G --constraint=skylake`. Job name, tasks, CPUs per task, time, output, partition and account are refused (set by fds-mcp-server). |
| `FDS_MCP_SSH`, `FDS_MCP_SCP` | `ssh`, `scp` | OpenSSH clients, with options if needed (`ssh -F /path/config`). |

SSH runs in batch mode: the key (or an SSH agent) must let
`ssh -o BatchMode=yes <host>` connect without a password, from the account that runs
the MCP server. Hosts and commands are never chosen by the client.

- `fds_run_simulation(path, target="remote", wall_time_min=…, mpi_processes=…)` writes
  `CHID.job.sh` next to the input (Slurm directives, setup line, `OMP_NUM_THREADS`,
  `mpiexec -n N fds`), uploads it with the input file, submits it and saves the job in
  `CHID.remote.json`. The CPU count of the MCP server does not limit remote runs; the
  scheduler refuses a job too large for the cluster. Inputs with `&CATF` are refused
  (only the input file is uploaded).
- `fds_get_status` asks the scheduler: `queued` while the job waits, then `running`;
  the text outputs (`.out`, `_steps.csv`, `_hrr.csv`, `_devc.csv`, `.log`) are copied
  back at each call, every `CHID*` output once the job has ended. A job that ends
  without FDS's final message (time limit, node failure) is `failed`. The result,
  chart and report tools then read the copied files.
- `fds_stop_simulation` cancels a waiting job, or creates `CHID.stop` remotely.
- The remote folder is kept: a restart (`restart=true`) finds its restart files there.
  `CHID.remote.json` keeps the job across server restarts.

### Connection and site settings

- **Jump host**: when the cluster is reached through a gateway, declare it in
  `~/.ssh/config` and use the alias as `FDS_MCP_REMOTE_HOST`:

    ```text
    Host cluster
        HostName login.cluster.example.org
        User me
        ProxyJump gateway.example.org
    ```

- **One-time code at each login** (two-factor authentication): batch mode cannot type
  it. Let OpenSSH share one connection: add to the same `Host` block

    ```text
        ControlMaster auto
        ControlPath ~/.ssh/cm-%r@%h-%p
        ControlPersist 12h
    ```

    then open the connection once by hand (`ssh cluster`, code typed), before using
    remote runs. Every call of the server goes through it until it expires. This needs a
    Linux or macOS client: the Windows OpenSSH client does not share connections.

- **Launcher**: many Slurm sites ask for `srun` instead of `mpiexec`:
  `FDS_MCP_REMOTE_MPIEXEC=srun` (the job script runs `srun -n N fds`).

- **Site options**: a refused job (`sbatch: error: …`) often means a mandatory option
  (`--qos`, `--mem-per-cpu`, `--constraint`): add it to `FDS_MCP_SLURM_OPTIONS`.

### Limits

- Schedulers: Slurm, or none (direct SSH). PBS Pro, LSF and SGE are not supported yet.
- The remote server runs Linux with bash; Windows compute servers are not supported.
- One cluster account per MCP server: on a server shared over HTTP, every user's run
  goes to that account.
- Every output is copied back at the end of the run, large slice files included,
  which can take long on a slow link.
- Remote folders are never deleted: clean `FDS_MCP_REMOTE_DIR` from time to time.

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
[ADR 0012](adr/0012-restart-edits-the-input-file.md),
[ADR 0020](adr/0020-remote-runs-over-ssh.md).
