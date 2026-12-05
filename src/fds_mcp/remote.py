"""Remote runs over SSH: settings, job script and scheduler commands (pure).

A remote target is a compute server reached with the system's OpenSSH client, where
runs go through Slurm (``sbatch``) or start directly (``nohup``). Everything here
only builds text: the job script and the remote shell commands, from validated
settings and typed fields (ADR 0020). No value from a client enters a command
without being validated and quoted.
"""

from __future__ import annotations

import hashlib
import json
import re
import shlex
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

Scheduler = Literal["slurm", "ssh"]
RemoteState = Literal["pending", "running", "ended"]

HOST_ENV = "FDS_MCP_REMOTE_HOST"
DIR_ENV = "FDS_MCP_REMOTE_DIR"
SCHEDULER_ENV = "FDS_MCP_REMOTE_SCHEDULER"
SETUP_ENV = "FDS_MCP_REMOTE_SETUP"
FDS_ENV = "FDS_MCP_REMOTE_FDS"
MPIEXEC_ENV = "FDS_MCP_REMOTE_MPIEXEC"
PARTITION_ENV = "FDS_MCP_SLURM_PARTITION"
ACCOUNT_ENV = "FDS_MCP_SLURM_ACCOUNT"
OPTIONS_ENV = "FDS_MCP_SLURM_OPTIONS"
SSH_ENV = "FDS_MCP_SSH"
SCP_ENV = "FDS_MCP_SCP"

# user@host or an alias of ~/.ssh/config; never starting with "-" (an ssh option).
SAFE_HOST = re.compile(r"[A-Za-z0-9_.][A-Za-z0-9_.@-]*")
SAFE_REMOTE_DIR = re.compile(r"/[A-Za-z0-9_.\-/]*")
SAFE_NAME = re.compile(r"[A-Za-z0-9_.\-]+")
SAFE_JOB_ID = re.compile(r"[0-9]+")
# Long sbatch options only (--name or --name=value): one #SBATCH line each, nothing
# a shell or Slurm could read as another directive.
SAFE_SLURM_OPTION = re.compile(r"--([a-z][a-z0-9-]*)(=[A-Za-z0-9_.,:=@%+/-]+)?")
# Options fds-mcp writes itself from the tool parameters.
MANAGED_SLURM_OPTIONS = {
    "job-name",
    "ntasks",
    "cpus-per-task",
    "time",
    "output",
    "error",
    "partition",
    "account",
}
MAX_WALL_TIME_MIN = 30 * 24 * 60
JOB_SCRIPT_SUFFIX = ".job.sh"
RECORD_SUFFIX = ".remote.json"
# Outputs copied back while the job runs: small text files read by fds_get_status
# and the result tools.
LIVE_OUTPUTS = (".out", "_steps.csv", "_hrr.csv", "_devc.csv", ".log")
# Slurm job states (squeue %T): waiting ones; every other listed state is going.
SLURM_PENDING = {"PENDING", "CONFIGURING", "REQUEUED", "REQUEUE_HOLD", "RESIZING"}
SLURM_ENDED = {
    "BOOT_FAIL",
    "CANCELLED",
    "COMPLETED",
    "DEADLINE",
    "FAILED",
    "NODE_FAIL",
    "OUT_OF_MEMORY",
    "PREEMPTED",
    "TIMEOUT",
}


class RemoteError(ValueError):
    """A remote run cannot be configured, submitted or followed; says what to do."""


@dataclass(frozen=True)
class RemoteSettings:
    """The remote target of this server, from its environment variables."""

    host: str
    base_dir: str
    scheduler: Scheduler = "slurm"
    setup: str = ""
    fds: str = "fds"
    mpiexec: str = "mpiexec"
    partition: str | None = None
    account: str | None = None
    slurm_options: tuple[str, ...] = ()
    ssh: tuple[str, ...] = ("ssh",)
    scp: tuple[str, ...] = ("scp",)


def remote_settings(environment: Mapping[str, str]) -> RemoteSettings | None:
    """Read the remote target; None when ``FDS_MCP_REMOTE_HOST`` is not set."""
    host = environment.get(HOST_ENV, "").strip()
    if not host:
        return None
    if not SAFE_HOST.fullmatch(host):
        raise RemoteError(
            f"{HOST_ENV} '{host}' must be a host name, user@host or an alias of "
            "~/.ssh/config (letters, digits, '.', '_', '-', '@')."
        )
    base_dir = environment.get(DIR_ENV, "").strip().rstrip("/")
    if not SAFE_REMOTE_DIR.fullmatch(base_dir) or ".." in base_dir.split("/"):
        raise RemoteError(
            f"{DIR_ENV} must be an absolute folder of the remote server made of "
            "letters, digits, '.', '_', '-' and '/', e.g. /scratch/me/fds."
        )
    scheduler = environment.get(SCHEDULER_ENV, "slurm").strip() or "slurm"
    if scheduler not in ("slurm", "ssh"):
        raise RemoteError(f"{SCHEDULER_ENV} must be 'slurm' or 'ssh'.")
    return RemoteSettings(
        host=host,
        base_dir=base_dir,
        scheduler=scheduler,  # type: ignore[arg-type]
        setup=environment.get(SETUP_ENV, "").strip(),
        fds=environment.get(FDS_ENV, "").strip() or "fds",
        mpiexec=environment.get(MPIEXEC_ENV, "").strip() or "mpiexec",
        partition=_optional_name(environment, PARTITION_ENV),
        account=_optional_name(environment, ACCOUNT_ENV),
        slurm_options=_slurm_options(environment.get(OPTIONS_ENV, "")),
        ssh=tuple(shlex.split(environment.get(SSH_ENV, "ssh"))) or ("ssh",),
        scp=tuple(shlex.split(environment.get(SCP_ENV, "scp"))) or ("scp",),
    )


def _optional_name(environment: Mapping[str, str], name: str) -> str | None:
    value = environment.get(name, "").strip()
    if not value:
        return None
    if not SAFE_NAME.fullmatch(value):
        raise RemoteError(f"{name} may only contain letters, digits, '.', '_', '-'.")
    return value


def _slurm_options(value: str) -> tuple[str, ...]:
    options = tuple(value.split())
    for option in options:
        match = SAFE_SLURM_OPTION.fullmatch(option)
        if match is None:
            raise RemoteError(
                f"{OPTIONS_ENV}: '{option}' is not a long sbatch option such as "
                "--qos=normal or --mem-per-cpu=2G (use the --name=value form)."
            )
        if match.group(1) in MANAGED_SLURM_OPTIONS:
            raise RemoteError(
                f"{OPTIONS_ENV}: --{match.group(1)} is set by fds-mcp-server (tool "
                "parameters, FDS_MCP_SLURM_PARTITION, FDS_MCP_SLURM_ACCOUNT); "
                "remove it."
            )
    return options


def remote_folder(settings: RemoteSettings, local_folder: Path) -> str:
    """Remote folder of a local case folder: its name and a short hash of its path.

    The hash keeps two local folders of the same name apart; the same local folder
    always maps to the same remote one, so restart files are found again.
    """
    name = re.sub(r"[^A-Za-z0-9_.\-]+", "_", local_folder.name).strip("._") or "case"
    digest = hashlib.sha256(str(local_folder.resolve()).encode()).hexdigest()[:8]
    return f"{settings.base_dir}/{name}-{digest}"


def check_wall_time(wall_time_min: int) -> int:
    """Wall time asked for a job, in minutes."""
    if not 1 <= wall_time_min <= MAX_WALL_TIME_MIN:
        raise RemoteError(
            f"wall_time_min must be between 1 and {MAX_WALL_TIME_MIN} (30 days)."
        )
    return wall_time_min


def job_script(
    settings: RemoteSettings,
    remote_dir: str,
    chid: str,
    input_name: str,
    mpi_processes: int,
    openmp_threads: int,
    wall_time_min: int,
) -> str:
    """Bash script that runs FDS in ``remote_dir``; its #SBATCH lines are for Slurm."""
    directives = [
        f"--job-name={chid}",
        f"--ntasks={mpi_processes}",
        f"--cpus-per-task={openmp_threads}",
        f"--time={check_wall_time(wall_time_min)}",
        f"--output={chid}.log",
    ]
    if settings.partition:
        directives.append(f"--partition={settings.partition}")
    if settings.account:
        directives.append(f"--account={settings.account}")
    directives.extend(settings.slurm_options)
    launcher = settings.fds
    if mpi_processes > 1:
        launcher = f"{settings.mpiexec} -n {mpi_processes} {settings.fds}"
    lines = [
        "#!/usr/bin/env bash",
        *[f"#SBATCH {directive}" for directive in directives],
        f"# Written by fds-mcp-server: runs {input_name} with FDS in this folder.",
        f"cd {shlex.quote(remote_dir)}",
        *([settings.setup] if settings.setup else []),
        f"export OMP_NUM_THREADS={openmp_threads}",
        # A CHID.stop left by an earlier stop makes FDS refuse to start (ERROR(109)).
        f"rm -f {shlex.quote(chid + '.stop')}",
        f"{launcher} {shlex.quote(input_name)}",
    ]
    return "\n".join(lines) + "\n"


def mkdir_command(remote_dir: str) -> str:
    """Create the remote case folder."""
    return f"mkdir -p {shlex.quote(remote_dir)}"


def submit_command(settings: RemoteSettings, remote_dir: str, chid: str) -> str:
    """Submit the job script; the command prints the job ID (Slurm) or the PID."""
    script = shlex.quote(chid + JOB_SCRIPT_SUFFIX)
    folder = shlex.quote(remote_dir)
    if settings.scheduler == "slurm":
        return f"cd {folder} && sbatch --parsable {script}"
    log = shlex.quote(chid + ".log")
    return f"cd {folder} && nohup bash {script} > {log} 2>&1 < /dev/null & echo $!"


def parse_job_id(output: str) -> str:
    """Job ID from ``sbatch --parsable`` (``ID`` or ``ID;cluster``) or the PID."""
    first = output.strip().splitlines()[-1].split(";")[0].strip() if output else ""
    if not SAFE_JOB_ID.fullmatch(first):
        raise RemoteError(
            f"the remote server did not return a job ID (got '{output.strip()[:80]}')."
        )
    return first


def state_command(settings: RemoteSettings, job_id: str) -> str:
    """Ask the scheduler about a job."""
    job = _job_id(job_id)
    if settings.scheduler == "slurm":
        # squeue exits with an error for a job it has already forgotten (MinJobAge,
        # 300 s by default): the message is parsed instead of failing the call.
        return f"squeue -h -j {job} -o %T 2>&1 || true"
    return f"kill -0 {job} 2>/dev/null && echo RUNNING || echo ENDED"


def parse_state(output: str) -> RemoteState:
    """Pending, running or ended, from ``squeue -h -o %T`` or the PID check.

    A job no longer listed by ``squeue``, or that it no longer knows, has ended; any
    other squeue error (controller down) is raised rather than read as an end.
    """
    text = output.lower()
    if "invalid job id" in text:
        return "ended"
    if "error" in text:
        raise RemoteError(
            f"the scheduler did not answer: {output.strip()[:200]}. Try again later."
        )
    words = output.split()
    word = words[0].upper() if words else ""
    if not word or word in SLURM_ENDED or word == "ENDED":
        return "ended"
    if word in SLURM_PENDING:
        return "pending"
    return "running"


def cancel_command(settings: RemoteSettings, job_id: str) -> str:
    """Cancel a job that has not started (Slurm) or end the process (direct)."""
    job = _job_id(job_id)
    return f"scancel {job}" if settings.scheduler == "slurm" else f"kill {job}"


def stop_command(remote_dir: str, chid: str) -> str:
    """Create CHID.stop: FDS ends cleanly at its next time step."""
    return f"touch {shlex.quote(remote_dir + '/' + chid + '.stop')}"


def list_command(remote_dir: str) -> str:
    """List the remote case folder, one name per line."""
    return f"ls -1 {shlex.quote(remote_dir)}"


def outputs_to_copy(names: list[str], chid: str, ended: bool) -> list[str]:
    """Remote files to copy back: text outputs while running, every output at the end.

    The input file, the job script and anything not named after the CHID stay
    remote; names that are not plain file names are skipped.
    """
    wanted: list[str] = []
    for name in names:
        if not SAFE_NAME.fullmatch(name) or not name.startswith(chid):
            continue
        suffix = name[len(chid) :]
        if suffix in (JOB_SCRIPT_SUFFIX, RECORD_SUFFIX, ".stop") or name.endswith(
            ".fds"
        ):
            continue
        if ended or suffix in LIVE_OUTPUTS:
            wanted.append(name)
    return wanted


def _job_id(job_id: str) -> str:
    if not SAFE_JOB_ID.fullmatch(job_id):
        raise RemoteError(f"invalid job ID '{job_id}'.")
    return job_id


@dataclass
class RemoteJob:
    """A job submitted to the remote target, saved as CHID.remote.json."""

    host: str
    scheduler: Scheduler
    remote_dir: str
    job_id: str
    submitted: str
    # True once every output has been copied back after the end of the job.
    collected: bool = False

    def to_json(self) -> str:
        """Text of CHID.remote.json."""
        return json.dumps(asdict(self), indent=2) + "\n"

    @classmethod
    def from_json(cls, text: str) -> RemoteJob:
        """Read CHID.remote.json; refuse a file that was edited into a bad state."""
        try:
            data = json.loads(text)
            job = cls(
                host=str(data["host"]),
                scheduler=data["scheduler"],
                remote_dir=str(data["remote_dir"]),
                job_id=str(data["job_id"]),
                submitted=str(data["submitted"]),
                collected=bool(data.get("collected", False)),
            )
        except (ValueError, KeyError, TypeError) as error:
            raise RemoteError(f"unreadable remote job record: {error}") from error
        if (
            job.scheduler not in ("slurm", "ssh")
            or not SAFE_REMOTE_DIR.fullmatch(job.remote_dir)
            or not SAFE_JOB_ID.fullmatch(job.job_id)
        ):
            raise RemoteError("the remote job record holds invalid values.")
        return job
