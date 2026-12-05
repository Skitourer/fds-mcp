"""Remote runs against a real Slurm cluster: real sbatch, squeue, scancel, ssh and scp.

The CI job ``remote`` starts the single-node cluster of ``ci/slurm`` (one CPU) and sets
the ``FDS_MCP_REMOTE_*`` variables; elsewhere the test is skipped, or fails when
``SLURM_REQUIRED`` is set so that a broken cluster does not pass silently.
"""

from __future__ import annotations

import asyncio
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from fds_mcp.config import Settings
from fds_mcp.remote import RemoteSettings, remote_settings
from fds_mcp.remoterunner import SshCluster
from fds_mcp.server import build_server

pytestmark = pytest.mark.slurm

DATA_DIR = Path(__file__).parent / "data" / "fds_runs"
TIMEOUT_S = 300
FINAL = ("completed", "stopped by user", "failed")


@pytest.fixture(scope="module")
def settings() -> RemoteSettings:
    """The cluster of the environment, or skip."""
    found = remote_settings(os.environ)
    if found is None or found.scheduler != "slurm":
        message = "no Slurm target: set FDS_MCP_REMOTE_HOST (see ci/slurm)"
        if os.environ.get("SLURM_REQUIRED"):
            pytest.fail(message)
        pytest.skip(message)
    return found


def _tool(server: MCPServer, name: str, **arguments: object) -> dict[str, Any]:
    result = asyncio.run(server.call_tool(name, arguments))
    assert isinstance(result, CallToolResult)
    assert result.structured_content is not None, result
    return result.structured_content


def _until(
    server: MCPServer, path: str, done: Callable[[dict[str, Any]], bool]
) -> dict[str, Any]:
    deadline = time.monotonic() + TIMEOUT_S
    while not done(status := _tool(server, "fds_get_status", job_id=path)):
        assert time.monotonic() < deadline, status
        time.sleep(1)
    return status


def _case(folder: Path, chid: str, t_end: float) -> str:
    text = (DATA_DIR / "tiny.fds").read_text(encoding="utf-8")
    text = text.replace("CHID='tiny'", f"CHID='{chid}'").replace(
        "T_END=1.", f"T_END={t_end:g}"
    )
    (folder / f"{chid}.fds").write_text(text, encoding="utf-8")
    return f"{chid}.fds"


def test_submit_follow_stop_cancel_on_slurm(
    settings: RemoteSettings, tmp_path: Path
) -> None:
    server = build_server(Settings(workspace=tmp_path, remote=settings))
    long_case = _case(tmp_path, "long_run", 100000)
    short_case = _case(tmp_path, "short_run", 1)

    # The long run takes the only CPU of the node.
    _tool(server, "fds_run_simulation", path=long_case, target="remote")
    running = _until(server, long_case, lambda s: s["state"] != "queued")
    assert running["state"] == "running", running

    # A second job waits for the CPU; stopping it cancels it in the queue.
    _tool(server, "fds_run_simulation", path=short_case, target="remote")
    queued = _tool(server, "fds_get_status", job_id=short_case)
    assert queued["state"] == "queued", queued
    cancelled = _tool(server, "fds_stop_simulation", job_id=short_case)
    assert cancelled["stop_requested"] is True, cancelled
    assert _until(server, short_case, lambda s: s["state"] in FINAL)["state"] == (
        "failed"
    )

    # Stopping the running FDS lets it write its outputs, which come back.
    _until(server, long_case, lambda s: (tmp_path / "long_run.out").is_file())
    stopped = _tool(server, "fds_stop_simulation", job_id=long_case)
    assert stopped["stop_requested"] is True, stopped
    ended = _until(server, long_case, lambda s: s["state"] in FINAL)
    assert ended["state"] == "stopped by user", ended
    assert (tmp_path / "long_run_hrr.csv").is_file()

    # The freed node runs the short case to the end.
    _tool(server, "fds_run_simulation", path=short_case, target="remote")
    done = _until(server, short_case, lambda s: s["state"] in FINAL)
    assert done["state"] == "completed", done
    assert done["remote"]["outputs_copied"] is True
    for suffix in ("_hrr.csv", "_devc.csv", ".smv"):
        assert (tmp_path / f"short_run{suffix}").is_file(), suffix
    results = _tool(server, "fds_read_results", directory=".", chid="short_run")
    assert results["files"][0]["columns"][0]["name"] == "HRR"


def test_status_of_a_job_already_purged_by_slurm(
    settings: RemoteSettings, tmp_path: Path
) -> None:
    server = build_server(Settings(workspace=tmp_path, remote=settings))
    case = _case(tmp_path, "purged_run", 1)
    job_id = _tool(server, "fds_run_simulation", path=case, target="remote")["remote"][
        "job_id"
    ]
    # Wait, without asking the tools, until Slurm forgets the job (MinJobAge).
    cluster = SshCluster(settings)
    deadline = time.monotonic() + TIMEOUT_S
    command = f"scontrol -o show job {job_id} > /dev/null 2>&1 && echo known || true"
    while cluster.run(command).strip():
        assert time.monotonic() < deadline, "Slurm kept the job"
        time.sleep(2)
    print("PROBE", repr(cluster.run(f"squeue -h -j {job_id} -o %T 2>&1; echo rc=$?")))
    status = _tool(server, "fds_get_status", job_id=case)
    assert status["state"] == "completed", status
