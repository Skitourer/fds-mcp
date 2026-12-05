"""Remote target settings, job script and scheduler commands (pure)."""

from __future__ import annotations

from pathlib import Path

import pytest

from fds_mcp.remote import (
    RemoteError,
    RemoteJob,
    RemoteSettings,
    cancel_command,
    check_wall_time,
    job_script,
    list_command,
    mkdir_command,
    outputs_to_copy,
    parse_job_id,
    parse_state,
    remote_folder,
    remote_settings,
    state_command,
    stop_command,
    submit_command,
)

SLURM = RemoteSettings(host="me@cluster", base_dir="/scratch/me/fds")
DIRECT = RemoteSettings(host="bigbox", base_dir="/data/fds", scheduler="ssh")


def test_settings_from_the_environment() -> None:
    assert remote_settings({}) is None
    settings = remote_settings(
        {
            "FDS_MCP_REMOTE_HOST": "me@cluster",
            "FDS_MCP_REMOTE_DIR": "/scratch/me/fds/",
            "FDS_MCP_REMOTE_SETUP": "module load fds/6.11.2",
            "FDS_MCP_REMOTE_FDS": "fds_impi",
            "FDS_MCP_SLURM_PARTITION": "compute",
            "FDS_MCP_SLURM_ACCOUNT": "fire-01",
            "FDS_MCP_SLURM_OPTIONS": " --qos=normal  --mem-per-cpu=2G --exclusive",
            "FDS_MCP_SSH": "ssh -F /etc/fds-mcp/ssh_config",
        }
    )
    assert settings == RemoteSettings(
        host="me@cluster",
        base_dir="/scratch/me/fds",
        setup="module load fds/6.11.2",
        fds="fds_impi",
        partition="compute",
        account="fire-01",
        slurm_options=("--qos=normal", "--mem-per-cpu=2G", "--exclusive"),
        ssh=("ssh", "-F", "/etc/fds-mcp/ssh_config"),
    )


@pytest.mark.parametrize(
    ("variables", "message"),
    [
        ({"FDS_MCP_REMOTE_HOST": "-oProxyCommand=x"}, "host name"),
        ({"FDS_MCP_REMOTE_HOST": "h", "FDS_MCP_REMOTE_DIR": "data"}, "absolute"),
        ({"FDS_MCP_REMOTE_HOST": "h", "FDS_MCP_REMOTE_DIR": "/a/../b"}, "absolute"),
        ({"FDS_MCP_REMOTE_HOST": "h", "FDS_MCP_REMOTE_DIR": "/a b"}, "absolute"),
        (
            {
                "FDS_MCP_REMOTE_HOST": "h",
                "FDS_MCP_REMOTE_DIR": "/a",
                "FDS_MCP_REMOTE_SCHEDULER": "pbs",
            },
            "'slurm' or 'ssh'",
        ),
        (
            {
                "FDS_MCP_REMOTE_HOST": "h",
                "FDS_MCP_REMOTE_DIR": "/a",
                "FDS_MCP_SLURM_PARTITION": "a;b",
            },
            "PARTITION",
        ),
        (
            {
                "FDS_MCP_REMOTE_HOST": "h",
                "FDS_MCP_REMOTE_DIR": "/a",
                "FDS_MCP_SLURM_OPTIONS": "-N 2",
            },
            "long sbatch option",
        ),
        (
            {
                "FDS_MCP_REMOTE_HOST": "h",
                "FDS_MCP_REMOTE_DIR": "/a",
                "FDS_MCP_SLURM_OPTIONS": "--qos=a;b",
            },
            "long sbatch option",
        ),
        (
            {
                "FDS_MCP_REMOTE_HOST": "h",
                "FDS_MCP_REMOTE_DIR": "/a",
                "FDS_MCP_SLURM_OPTIONS": "--time=10",
            },
            "set by fds-mcp-server",
        ),
    ],
)
def test_invalid_settings(variables: dict[str, str], message: str) -> None:
    with pytest.raises(RemoteError, match=message):
        remote_settings(variables)


def test_remote_folder_is_stable_and_distinct(tmp_path: Path) -> None:
    first = remote_folder(SLURM, tmp_path / "a" / "office study")
    assert first.startswith("/scratch/me/fds/office_study-")
    assert first == remote_folder(SLURM, tmp_path / "a" / "office study")
    assert first != remote_folder(SLURM, tmp_path / "b" / "office study")


def test_slurm_job_script() -> None:
    settings = RemoteSettings(
        host="h",
        base_dir="/s",
        setup="module load fds",
        partition="compute",
        account="fire",
        slurm_options=("--qos=long", "--constraint=skylake"),
    )
    script = job_script(settings, "/s/case-1", "room", "room (v2).fds", 4, 2, 90)
    lines = script.splitlines()
    assert lines[0] == "#!/usr/bin/env bash"
    assert "#SBATCH --ntasks=4" in lines
    assert "#SBATCH --cpus-per-task=2" in lines
    assert "#SBATCH --time=90" in lines
    assert "#SBATCH --partition=compute" in lines
    assert "#SBATCH --account=fire" in lines
    assert lines.index("#SBATCH --account=fire") < lines.index("#SBATCH --qos=long")
    assert "#SBATCH --constraint=skylake" in lines
    assert "#SBATCH --output=room.log" in lines
    assert lines.index("cd /s/case-1") < lines.index("module load fds")
    assert "export OMP_NUM_THREADS=2" in lines
    assert lines[-1] == "mpiexec -n 4 fds 'room (v2).fds'"


def test_single_process_script_runs_fds_alone() -> None:
    script = job_script(DIRECT, "/data/fds/x", "room", "room.fds", 1, 1, 60)
    assert script.splitlines()[-1] == "fds room.fds"
    assert "--partition" not in script


def test_wall_time_bounds() -> None:
    assert check_wall_time(60) == 60
    with pytest.raises(RemoteError, match="between 1 and"):
        check_wall_time(0)


def test_commands() -> None:
    assert mkdir_command("/s/a") == "mkdir -p /s/a"
    assert submit_command(SLURM, "/s/a", "room") == (
        "cd /s/a && sbatch --parsable room.job.sh"
    )
    assert submit_command(DIRECT, "/s/a", "room") == (
        "cd /s/a && nohup bash room.job.sh > room.log 2>&1 < /dev/null & echo $!"
    )
    assert state_command(SLURM, "42") == "squeue -h -j 42 -o %T 2>&1 || true"
    assert state_command(DIRECT, "42").startswith("kill -0 42")
    assert cancel_command(SLURM, "42") == "scancel 42"
    assert cancel_command(DIRECT, "42") == "kill 42"
    assert stop_command("/s/a", "room") == "touch /s/a/room.stop"
    assert list_command("/s/a") == "ls -1 /s/a"
    with pytest.raises(RemoteError, match="invalid job ID"):
        state_command(SLURM, "42; rm -rf /")


def test_job_id_and_state_parsing() -> None:
    assert parse_job_id("12345\n") == "12345"
    assert parse_job_id("12345;cluster\n") == "12345"
    with pytest.raises(RemoteError, match="did not return a job ID"):
        parse_job_id("sbatch: error: invalid partition\n")
    with pytest.raises(RemoteError, match="did not return a job ID"):
        parse_job_id("")
    assert parse_state("PENDING\n") == "pending"
    assert parse_state("RUNNING\n") == "running"
    assert parse_state("COMPLETING\n") == "running"
    assert parse_state("TIMEOUT\n") == "ended"
    assert parse_state("") == "ended"
    assert parse_state("slurm_load_jobs error: Invalid job id specified\n") == "ended"
    with pytest.raises(RemoteError, match="did not answer"):
        parse_state("slurm_load_jobs error: Unable to contact slurm controller\n")
    assert parse_state("ENDED\n") == "ended"


def test_outputs_to_copy() -> None:
    names = [
        "room.fds",
        "room.job.sh",
        "room.remote.json",
        "room.stop",
        "room.out",
        "room.log",
        "room_hrr.csv",
        "room_devc.csv",
        "room_steps.csv",
        "room_1_1.sf",
        "room.smv",
        "other.out",
        "room bad.out",
    ]
    assert outputs_to_copy(names, "room", ended=False) == [
        "room.out",
        "room.log",
        "room_hrr.csv",
        "room_devc.csv",
        "room_steps.csv",
    ]
    assert outputs_to_copy(names, "room", ended=True) == [
        "room.out",
        "room.log",
        "room_hrr.csv",
        "room_devc.csv",
        "room_steps.csv",
        "room_1_1.sf",
        "room.smv",
    ]


def test_job_record_round_trip_and_tampering() -> None:
    job = RemoteJob("h", "slurm", "/s/a", "42", "2026-01-01T00:00:00+00:00")
    assert RemoteJob.from_json(job.to_json()) == job
    with pytest.raises(RemoteError, match="unreadable"):
        RemoteJob.from_json("{}")
    with pytest.raises(RemoteError, match="invalid values"):
        RemoteJob.from_json(job.to_json().replace('"42"', '"42; rm"'))
