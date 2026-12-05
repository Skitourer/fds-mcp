"""Stand-in for the OpenSSH ``ssh`` and ``scp`` clients in the remote run tests.

Usage: ``python fake_ssh.py [--scp] [options] ...`` with the arguments fds-mcp gives
the real clients. ``FAKE_SSH_MODE`` chooses the behaviour:
``echo`` (default) prints the arguments as JSON; ``fail`` prints an authentication
error and exits with 255, like ssh; ``sleep`` waits 5 s; ``bash`` really runs the
remote command with bash on this machine and copies files for scp, the "remote"
paths being local ones (Linux and macOS tests).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

# Options followed by a value, as fds-mcp passes them.
OPTIONS_WITH_VALUE = {"-o", "-F", "-i", "-p", "-P"}


def _operands(arguments: list[str]) -> list[str]:
    operands: list[str] = []
    skip = False
    for argument in arguments:
        if skip:
            skip = False
        elif argument in OPTIONS_WITH_VALUE:
            skip = True
        elif not argument.startswith("-"):
            operands.append(argument)
    return operands


def _local(path: str) -> Path:
    return Path(path.split(":", 1)[1] if ":" in path[2:] else path)


def main(arguments: list[str]) -> int:
    """Behave like ssh or scp according to FAKE_SSH_MODE."""
    scp = bool(arguments) and arguments[0] == "--scp"
    arguments = arguments[1:] if scp else arguments
    mode = os.environ.get("FAKE_SSH_MODE", "echo")
    if mode == "fail":
        print("me@cluster: Permission denied (publickey).", file=sys.stderr)
        return 255
    if mode == "sleep":
        time.sleep(5)
        return 0
    if mode == "echo":
        print(json.dumps({"scp": scp, "arguments": arguments}))
        return 0
    operands = _operands(arguments)
    if scp:
        *sources, target = operands
        for source in sources:
            destination = _local(target)
            if destination.is_dir():
                destination = destination / _local(source).name
            shutil.copyfile(_local(source), destination)
        return 0
    command = operands[1]
    bash = shutil.which("bash") or "bash"
    return subprocess.run([bash, "-c", command], check=False).returncode  # noqa: S603


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
