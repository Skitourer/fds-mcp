"""Server settings shared by the tools, set from the command line or the environment."""

from __future__ import annotations

import os
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from .remote import RemoteSettings, remote_settings

FDS_EXECUTABLE_ENV = "FDS_EXECUTABLE"
MPIEXEC_ENV = "FDS_MPIEXEC"
MAX_JOBS_ENV = "FDS_MCP_MAX_JOBS"


@dataclass(frozen=True)
class Settings:
    """Runtime settings.

    ``workspace``: when set, every path received by a tool must resolve inside this
    directory (mandatory for the HTTP transport, optional for stdio).
    ``fds_command`` / ``mpiexec_command``: programs that start FDS and MPI runs; empty
    means ``fds`` / ``mpiexec`` on the PATH. Only the server sets them, never a client.
    ``max_jobs``: FDS runs allowed at the same time.
    ``remote``: the remote compute target (SSH, Slurm), None when not configured.
    """

    workspace: Path | None = None
    fds_command: tuple[str, ...] = ()
    mpiexec_command: tuple[str, ...] = ()
    max_jobs: int = 1
    remote: RemoteSettings | None = None

    def __post_init__(self) -> None:
        """Store the workspace as an absolute, symlink-free path; check max_jobs."""
        if self.workspace is not None:
            object.__setattr__(self, "workspace", self.workspace.expanduser().resolve())
        if self.max_jobs < 1:
            raise ValueError(f"{MAX_JOBS_ENV} must be at least 1, got {self.max_jobs}")


def execution_settings(workspace: Path | None) -> Settings:
    """Settings with the FDS execution options read from the environment."""
    executable = os.environ.get(FDS_EXECUTABLE_ENV, "").strip()
    mpiexec = os.environ.get(MPIEXEC_ENV, "").strip()
    max_jobs = os.environ.get(MAX_JOBS_ENV, "").strip() or "1"
    if not max_jobs.isdigit():
        raise ValueError(f"{MAX_JOBS_ENV} must be a whole number, got '{max_jobs}'")
    return Settings(
        workspace=workspace,
        fds_command=(executable,) if executable else (),
        mpiexec_command=(mpiexec,) if mpiexec else (),
        max_jobs=int(max_jobs),
        remote=remote_settings(os.environ),
    )


def package_version() -> str:
    """Installed version of the distribution."""
    try:
        return version("fds-mcp-server")
    except PackageNotFoundError:  # pragma: no cover - source tree without install
        return "unknown"
