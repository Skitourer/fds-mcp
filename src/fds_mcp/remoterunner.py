"""Submit, follow and stop FDS runs on the remote target (ADR 0020).

``SshCluster`` runs the commands built by :mod:`fds_mcp.remote` with the system's
OpenSSH client; ``RemoteRunner`` keeps the job next to the input file
(``CHID.remote.json``) and copies the outputs back so that every result tool reads
them like those of a local run.
"""

from __future__ import annotations

import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from .parser import NamelistRecord
from .remote import (
    JOB_SCRIPT_SUFFIX,
    RECORD_SUFFIX,
    RemoteError,
    RemoteJob,
    RemoteSettings,
    RemoteState,
    cancel_command,
    job_script,
    list_command,
    mkdir_command,
    outputs_to_copy,
    parse_job_id,
    parse_state,
    remote_folder,
    state_command,
    stop_command,
    submit_command,
)
from .runner import Case

COMMAND_TIMEOUT_S = 60
COPY_TIMEOUT_S = 3600
# Batch mode never asks for a password: a missing key fails at once instead of
# hanging the server.
SSH_OPTIONS = ("-o", "BatchMode=yes", "-o", "ConnectTimeout=20")
# Groups whose files FDS reads besides the input file; a remote run only has the input.
FILE_GROUPS = ("CATF",)


class Cluster(Protocol):
    """Operations on the remote target."""

    def run(self, command: str) -> str:
        """Run a shell command remotely and return its standard output."""
        ...

    def upload(self, files: list[Path], remote_dir: str) -> None:
        """Copy local files into a remote folder."""
        ...

    def download(self, remote_dir: str, names: list[str], local_dir: Path) -> None:
        """Copy remote files of a folder into a local folder."""
        ...


class SshCluster:
    """The remote target reached with ``ssh`` and ``scp`` (keys or agent only)."""

    def __init__(self, settings: RemoteSettings) -> None:
        """Keep the settings; nothing is contacted before the first command."""
        self.settings = settings

    def run(self, command: str) -> str:
        """Run ``command`` through ssh."""
        arguments = [*self.settings.ssh, *SSH_OPTIONS, self.settings.host, command]
        return self._call(arguments, COMMAND_TIMEOUT_S)

    def upload(self, files: list[Path], remote_dir: str) -> None:
        """Copy files with scp."""
        target = f"{self.settings.host}:{remote_dir}/"
        self._call(
            [*self.settings.scp, "-B", "-q", *SSH_OPTIONS, *map(str, files), target],
            COPY_TIMEOUT_S,
        )

    def download(self, remote_dir: str, names: list[str], local_dir: Path) -> None:
        """Copy remote files with scp (one call for all of them)."""
        sources = [f"{self.settings.host}:{remote_dir}/{name}" for name in names]
        self._call(
            [*self.settings.scp, "-B", "-q", *SSH_OPTIONS, *sources, str(local_dir)],
            COPY_TIMEOUT_S,
        )

    def _call(self, arguments: list[str], timeout: float) -> str:
        try:
            result = subprocess.run(  # noqa: S603 - argument list, values validated
                arguments,
                capture_output=True,
                text=True,
                timeout=timeout,
                stdin=subprocess.DEVNULL,
                check=False,
            )
        except FileNotFoundError as error:
            raise RemoteError(
                f"'{arguments[0]}' not found: install the OpenSSH client or set "
                "FDS_MCP_SSH and FDS_MCP_SCP."
            ) from error
        except subprocess.TimeoutExpired as error:
            raise RemoteError(
                f"no answer from {self.settings.host} within {timeout:g} s: check the "
                "network and that the server is up."
            ) from error
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip().splitlines()
            raise RemoteError(
                f"{arguments[0]} to {self.settings.host} failed: "
                f"{detail[-1] if detail else f'exit code {result.returncode}'}. "
                f"Check that 'ssh -o BatchMode=yes {self.settings.host}' works "
                "without a password on the server."
            )
        return result.stdout


class RemoteRunner:
    """Remote jobs of this server, saved next to their input files."""

    def __init__(self, settings: RemoteSettings, cluster: Cluster) -> None:
        """Use ``cluster`` to reach the target described by ``settings``."""
        self.settings = settings
        self.cluster = cluster

    def submit(
        self,
        case: Case,
        records: list[NamelistRecord],
        mpi_processes: int,
        openmp_threads: int,
        wall_time_min: int,
    ) -> RemoteJob:
        """Upload the input file and its job script, then submit the job."""
        _check_single_file(records)
        current = self.job(case)
        if current is not None and not current.collected:
            raise RemoteError(
                "a remote run of this input file is not finished: follow it with "
                "fds_get_status or stop it with fds_stop_simulation."
            )
        remote_dir = remote_folder(self.settings, case.directory)
        script = case.output(JOB_SCRIPT_SUFFIX)
        # Unlink first: a link planted as the script name is replaced, not followed.
        script.unlink(missing_ok=True)
        script.write_text(
            job_script(
                self.settings,
                remote_dir,
                case.chid,
                case.input_file.name,
                mpi_processes,
                openmp_threads,
                wall_time_min,
            ),
            encoding="utf-8",
            newline="\n",
        )
        self.cluster.run(mkdir_command(remote_dir))
        self.cluster.upload([case.input_file, script], remote_dir)
        output = self.cluster.run(submit_command(self.settings, remote_dir, case.chid))
        job = RemoteJob(
            host=self.settings.host,
            scheduler=self.settings.scheduler,
            remote_dir=remote_dir,
            job_id=parse_job_id(output),
            submitted=datetime.now(UTC).isoformat(timespec="seconds"),
        )
        self._save(case, job)
        return job

    def job(self, case: Case) -> RemoteJob | None:
        """The remote job of this input file, if it was submitted remotely."""
        record = case.output(RECORD_SUFFIX)
        if not record.is_file():
            return None
        job = RemoteJob.from_json(record.read_text(encoding="utf-8"))
        if job.host != self.settings.host:
            raise RemoteError(
                f"this run was submitted to {job.host}, but the server now targets "
                f"{self.settings.host}: restore FDS_MCP_REMOTE_HOST to follow it."
            )
        return job

    def refresh(self, case: Case, job: RemoteJob) -> RemoteState:
        """Ask the scheduler, then copy the outputs back (all of them at the end)."""
        if job.collected:
            return "ended"
        state = parse_state(self.cluster.run(state_command(self.settings, job.job_id)))
        if state == "pending":
            return state
        names = self.cluster.run(list_command(job.remote_dir)).split()
        wanted = outputs_to_copy(names, case.chid, ended=state == "ended")
        if wanted:
            self.cluster.download(job.remote_dir, wanted, case.directory)
        if state == "ended":
            job.collected = True
            self._save(case, job)
        return state

    def stop(self, case: Case, job: RemoteJob) -> RemoteState:
        """Cancel a pending job, or ask a running FDS to stop cleanly."""
        if job.collected:
            return "ended"
        state = parse_state(self.cluster.run(state_command(self.settings, job.job_id)))
        if state == "pending":
            self.cluster.run(cancel_command(self.settings, job.job_id))
        elif state == "running":
            self.cluster.run(stop_command(job.remote_dir, case.chid))
        return state

    def _save(self, case: Case, job: RemoteJob) -> None:
        record = case.output(RECORD_SUFFIX)
        record.unlink(missing_ok=True)
        record.write_text(job.to_json(), encoding="utf-8")


def _check_single_file(records: list[NamelistRecord]) -> None:
    for record in records:
        if record.group in FILE_GROUPS:
            raise RemoteError(
                f"line {record.line}: &{record.group} reads other files, but a "
                "remote run only uploads the input file: merge them into it."
            )
