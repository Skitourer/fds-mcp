"""Remote runs: SSH client calls, and the simulation tools on a simulated cluster."""

from __future__ import annotations

import asyncio
import json
import shlex
import shutil
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

from fds_mcp.config import Settings
from fds_mcp.remote import RemoteError, RemoteSettings
from fds_mcp.remoterunner import SshCluster
from fds_mcp.server import build_server

from .conftest import MINIMAL_CASE, OUT_DIR

HERE = Path(__file__).parent
FAKE_SSH = (sys.executable, str(HERE / "fake_ssh.py"))
FAKE_SCP = (*FAKE_SSH, "--scp")
FAKE_FDS = f"{shlex.quote(sys.executable)} {shlex.quote(str(HERE / 'fake_fds.py'))}"
SLURM = RemoteSettings(host="me@cluster", base_dir="/scratch/me/fds")


class FakeCluster:
    """A Slurm cluster in a local folder: the tests decide how jobs progress."""

    def __init__(self, root: Path) -> None:  # noqa: D107 - test double
        self.root = root
        self.states: dict[str, str] = {}
        self.commands: list[str] = []

    def path(self, remote: str) -> Path:
        return self.root / remote.lstrip("/")

    def run(self, command: str) -> str:
        self.commands.append(command)
        words = shlex.split(command)
        if words[0] == "mkdir":
            self.path(words[-1]).mkdir(parents=True, exist_ok=True)
            return ""
        if words[:1] == ["cd"] and "sbatch" in words:
            job_id = str(100 + len(self.states))
            self.states[job_id] = "PENDING"
            return f"{job_id}\n"
        if words[0] == "squeue":
            state = self.states[words[3]]
            return "" if state == "GONE" else f"{state}\n"
        if words[0] == "ls":
            return "\n".join(sorted(p.name for p in self.path(words[-1]).iterdir()))
        if words[0] == "touch":
            self.path(words[-1]).touch()
            return ""
        if words[0] == "scancel":
            self.states[words[1]] = "GONE"
            return ""
        raise AssertionError(f"unexpected command: {command}")

    def upload(self, files: list[Path], remote_dir: str) -> None:
        for file in files:
            shutil.copyfile(file, self.path(remote_dir) / file.name)

    def download(self, remote_dir: str, names: list[str], local_dir: Path) -> None:
        for name in names:
            shutil.copyfile(self.path(remote_dir) / name, local_dir / name)

    def only_folder(self) -> Path:
        (folder,) = [p for p in self.path(SLURM.base_dir).iterdir() if p.is_dir()]
        return folder


Tool = Callable[..., dict[str, Any]]


@pytest.fixture
def cluster(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeCluster:
    fake = FakeCluster(tmp_path / "remote")

    def _cluster(_settings: RemoteSettings) -> FakeCluster:
        return fake

    monkeypatch.setattr("fds_mcp.tools.SshCluster", _cluster)
    return fake


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    folder = tmp_path / "workspace"
    (folder / "study").mkdir(parents=True)
    (folder / "study" / "mini.fds").write_text(MINIMAL_CASE, encoding="utf-8")
    return folder


def _tool_caller(server: MCPServer) -> Tool:
    def _call(name: str, **arguments: object) -> dict[str, Any]:
        result = asyncio.run(server.call_tool(name, arguments))
        assert isinstance(result, CallToolResult)
        assert result.structured_content is not None
        return result.structured_content

    return _call


@pytest.fixture
def tool(cluster: FakeCluster, workspace: Path) -> Tool:
    return _tool_caller(build_server(Settings(workspace=workspace, remote=SLURM)))


def test_submit_follow_stop_and_collect(
    tool: Tool, cluster: FakeCluster, workspace: Path
) -> None:
    submitted = tool(
        "fds_run_simulation", path="study/mini.fds", target="remote", wall_time_min=30
    )
    assert submitted["state"] == "submitted"
    assert submitted["remote"]["job_id"] == "100"
    assert submitted["remote"]["scheduler"] == "slurm"
    folder = cluster.only_folder()
    assert folder.name.startswith("study-")
    assert sorted(p.name for p in folder.iterdir()) == ["mini.fds", "mini.job.sh"]
    assert "#SBATCH --time=30" in (folder / "mini.job.sh").read_text(encoding="utf-8")
    record = json.loads((workspace / "study" / "mini.remote.json").read_text("utf-8"))
    assert record["job_id"] == "100"

    pending = tool("fds_get_status", job_id="study/mini.fds")
    assert pending["state"] == "queued"
    assert pending["remote"]["state"] == "pending"
    assert "remote scheduler" in pending["message"]

    cluster.states["100"] = "RUNNING"
    shutil.copy(OUT_DIR / "running.out", folder / "mini.out")
    (folder / "mini_1_1.sf").write_bytes(b"slice")
    running = tool("fds_get_status", job_id="study/mini.fds")
    assert running["state"] == "running"
    assert running["tracked"] is True
    assert running["remote"]["outputs_copied"] is False
    assert (workspace / "study" / "mini.out").exists()
    assert not (workspace / "study" / "mini_1_1.sf").exists()

    stopped = tool("fds_stop_simulation", job_id="study/mini.fds")
    assert stopped["stop_requested"] is True
    assert (folder / "mini.stop").exists()

    cluster.states["100"] = "GONE"
    shutil.copy(OUT_DIR / "completed.out", folder / "mini.out")
    done = tool("fds_get_status", job_id="study/mini.fds")
    assert done["state"] == "completed"
    assert done["remote"]["outputs_copied"] is True
    assert (workspace / "study" / "mini_1_1.sf").read_bytes() == b"slice"
    assert not (workspace / "study" / "mini.stop").exists()
    calls = len(cluster.commands)
    assert tool("fds_get_status", job_id="study/mini.fds")["state"] == "completed"
    assert len(cluster.commands) == calls, "collected runs are not asked again"
    nothing = tool("fds_stop_simulation", job_id="study/mini.fds")
    assert nothing["stop_requested"] is False

    again = tool("fds_run_simulation", path="study/mini.fds", target="remote")
    assert again["remote"]["job_id"] == "101"
    assert again["remote"]["remote_dir"] == submitted["remote"]["remote_dir"]


def test_job_that_ends_without_the_final_message_failed(
    tool: Tool, cluster: FakeCluster
) -> None:
    tool("fds_run_simulation", path="study/mini.fds", target="remote")
    cluster.states["100"] = "TIMEOUT"
    shutil.copy(OUT_DIR / "running.out", cluster.only_folder() / "mini.out")
    status = tool("fds_get_status", job_id="study/mini.fds")
    assert status["state"] == "failed"
    assert any("time limit" in error for error in status["errors"])


def test_job_that_never_wrote_an_output_failed(
    tool: Tool, cluster: FakeCluster
) -> None:
    tool("fds_run_simulation", path="study/mini.fds", target="remote")
    cluster.states["100"] = "GONE"
    assert tool("fds_get_status", job_id="study/mini.fds")["state"] == "failed"


def test_running_job_before_fds_writes(tool: Tool, cluster: FakeCluster) -> None:
    tool("fds_run_simulation", path="study/mini.fds", target="remote")
    cluster.states["100"] = "RUNNING"
    assert tool("fds_get_status", job_id="study/mini.fds")["state"] == "running"


def test_pending_job_is_cancelled(tool: Tool, cluster: FakeCluster) -> None:
    tool("fds_run_simulation", path="study/mini.fds", target="remote")
    stopped = tool("fds_stop_simulation", job_id="study/mini.fds")
    assert stopped["state"] == "queued"
    assert stopped["stop_requested"] is True
    assert cluster.commands[-1] == "scancel 100"


def test_submission_refusals(tool: Tool, cluster: FakeCluster, workspace: Path) -> None:
    tool("fds_run_simulation", path="study/mini.fds", target="remote")
    with pytest.raises(ToolError, match="not finished"):
        tool("fds_run_simulation", path="study/mini.fds", target="remote")
    other = workspace / "study" / "catf.fds"
    other.write_text(
        MINIMAL_CASE.replace("&TAIL", "&CATF OTHER_FILES='more.fds' /\n&TAIL"),
        encoding="utf-8",
    )
    with pytest.raises(ToolError, match="only uploads the input file"):
        tool("fds_run_simulation", path="study/catf.fds", target="remote")
    (workspace / "study" / "fresh.fds").write_text(
        MINIMAL_CASE.replace("CHID='mini'", "CHID='fresh'"), encoding="utf-8"
    )
    with pytest.raises(ToolError, match="between 1 and"):
        tool(
            "fds_run_simulation",
            path="study/fresh.fds",
            target="remote",
            wall_time_min=0,
        )
    with pytest.raises(ToolError, match="MPI processes for 1 mesh"):
        tool(
            "fds_run_simulation",
            path="study/mini.fds",
            target="remote",
            mpi_processes=2,
        )


def test_no_remote_target(workspace: Path) -> None:
    tool = _tool_caller(build_server(Settings(workspace=workspace)))
    with pytest.raises(ToolError, match="no remote target"):
        tool("fds_run_simulation", path="study/mini.fds", target="remote")


def test_target_changed_since_submission(cluster: FakeCluster, workspace: Path) -> None:
    _tool_caller(build_server(Settings(workspace=workspace, remote=SLURM)))(
        "fds_run_simulation", path="study/mini.fds", target="remote"
    )
    moved = RemoteSettings(host="other", base_dir="/x")
    tool = _tool_caller(build_server(Settings(workspace=workspace, remote=moved)))
    with pytest.raises(ToolError, match="submitted to me@cluster"):
        tool("fds_get_status", job_id="study/mini.fds")


def _ssh(mode: str, monkeypatch: pytest.MonkeyPatch) -> SshCluster:
    monkeypatch.setenv("FAKE_SSH_MODE", mode)
    return SshCluster(
        RemoteSettings(host="me@cluster", base_dir="/s", ssh=FAKE_SSH, scp=FAKE_SCP)
    )


def test_ssh_client_arguments(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    cluster = _ssh("echo", monkeypatch)
    sent = json.loads(cluster.run("ls -1 /s"))
    assert sent == {
        "scp": False,
        "arguments": [
            "-o",
            "BatchMode=yes",
            "-o",
            "ConnectTimeout=20",
            "me@cluster",
            "ls -1 /s",
        ],
    }
    cluster.upload([tmp_path / "a.fds"], "/s/x")
    cluster.download("/s/x", ["a.out"], tmp_path)


def test_ssh_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(RemoteError, match=r"Permission denied \(publickey\)"):
        _ssh("fail", monkeypatch).run("ls")
    monkeypatch.setattr("fds_mcp.remoterunner.COMMAND_TIMEOUT_S", 0.5)
    with pytest.raises(RemoteError, match="no answer from me@cluster"):
        _ssh("sleep", monkeypatch).run("ls")
    missing = SshCluster(
        RemoteSettings(host="h", base_dir="/s", ssh=("no-such-ssh-client",))
    )
    with pytest.raises(RemoteError, match="install the OpenSSH client"):
        missing.run("ls")


@pytest.mark.skipif(
    sys.platform == "win32" or shutil.which("bash") is None,
    reason="the fake ssh runs remote commands with bash on POSIX paths",
)
def test_direct_ssh_run_end_to_end(
    tmp_path: Path, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_SSH_MODE", "bash")
    settings = RemoteSettings(
        host="bigbox",
        base_dir=str(tmp_path / "remote"),
        scheduler="ssh",
        fds=FAKE_FDS,
        ssh=FAKE_SSH,
        scp=FAKE_SCP,
    )
    tool = _tool_caller(build_server(Settings(workspace=workspace, remote=settings)))
    submitted = tool("fds_run_simulation", path="study/mini.fds", target="remote")
    assert submitted["remote"]["scheduler"] == "ssh"
    deadline = time.monotonic() + 30
    while (status := tool("fds_get_status", job_id="study/mini.fds"))["state"] in (
        "queued",
        "running",
    ):
        assert time.monotonic() < deadline, status
        time.sleep(0.2)
    assert status["state"] == "completed", status
    assert status["remote"]["outputs_copied"] is True
    assert (workspace / "study" / "mini_steps.csv").exists()
