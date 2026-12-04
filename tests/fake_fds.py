"""Stand-in for the FDS executable in the runner tests (any OS, no FDS needed).

Usage: ``python fake_fds.py [-n N] input.fds``. It writes ``CHID.out`` in the formats
parsed by fds_mcp.outfile, 0.1 s of simulated time per step, and honours ``CHID.stop``.
``FAKE_FDS_MODE``: ``complete`` (default), ``error`` (input error on standard error,
exit code 0 and no CHID.out, like FDS 6.11.2), ``crash`` (exit code 3 mid-run) or
``missing_library`` (the Linux loader message and exit code 127, before any output).
``FAKE_FDS_STEP_S``: wall-clock seconds per step (default 0.01).
Each step adds a ``CHID_steps.csv`` row. A stop writes ``CHID_1.restart``; with
``RESTART=T`` in the input, the run goes on from it and is appended to ``CHID.out``
(after a short header) and ``CHID_steps.csv``, as FDS 6.11.2 does.
"""

from __future__ import annotations

import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import TextIO

STEP_S = 0.1


def main(arguments: list[str]) -> int:
    """Simulate a run of the input file named last on the command line."""
    processes = int(arguments[1]) if arguments[0] == "-n" else 1
    input_file = Path(arguments[-1])
    text = input_file.read_text(encoding="utf-8")
    chid_match = re.search(r"CHID\s*=\s*'([^']+)'", text)
    chid = chid_match.group(1) if chid_match else input_file.stem
    end_match = re.search(r"T_END\s*=\s*([0-9.]+)", text)
    t_end = float(end_match.group(1)) if end_match else 1.0
    mode = os.environ.get("FAKE_FDS_MODE", "complete")
    if mode == "missing_library":
        print(
            "fds: error while loading shared libraries: libmpi.so.12: cannot open "
            "shared object file: No such file or directory",
            file=sys.stderr,
        )
        return 127
    if mode == "error":
        print("ERROR(812): VENT 1 SURF_ID NOPE not found.", file=sys.stderr)
        print("ERROR: FDS was improperly set-up - FDS stopped", file=sys.stderr)
        return 0
    print(f"Starting fake FDS on {input_file.name}")
    print(f"token visible: {'FDS_MCP_TOKEN' in os.environ}")
    restart = re.search(r"RESTART\s*=\s*\.?T", text, re.IGNORECASE) is not None
    step = int(Path(f"{chid}_1.restart").read_text(encoding="utf-8")) if restart else 0
    if not restart:
        Path(f"{chid}_steps.csv").unlink(missing_ok=True)
    with Path(f"{chid}.out").open("a" if restart else "w", encoding="utf-8") as out:
        out.write(
            "\n Fire Dynamics Simulator\n\n"
            " Revision         : FDS-6.11.2-fake\n"
            f" Job ID string    : {chid}\n"
            f" Number of MPI Processes:  {processes}\n"
            f" Number of OpenMP Threads:  {os.environ.get('OMP_NUM_THREADS', '1')}\n"
        )
        if not restart:
            out.write(
                f" Simulation End Time (s)          {t_end}\n"
                " Total Number of Grid Cells          1000\n\n"
            )
        return _steps(out, chid, t_end, mode, step)


def _write_step(chid: str, step: int) -> None:
    """One CHID_steps.csv row in the FDS 6.11 format (header on the first step)."""
    path = Path(f"{chid}_steps.csv")
    with path.open("a" if path.exists() else "w", encoding="utf-8") as steps:
        if steps.tell() == 0:
            steps.write(
                ",,s,s,s\nTime Step,Wall Time,Step Size,Simulation Time,CPU Time\n"
            )
        wall = datetime.now().astimezone().isoformat(timespec="milliseconds")
        steps.write(f"{step:8d},{wall}, 0.100E+00, {step * STEP_S:9.5f}, 0.1E+01\n")


def _steps(out: TextIO, chid: str, t_end: float, mode: str, step: int) -> int:
    while step * STEP_S < t_end - 1e-9:
        step += 1
        out.write(
            f" Time Step:     {step}, Simulation Time:     {step * STEP_S:.2f} s, "
            f"Step Size: 0.100E+00 s\n"
        )
        out.flush()
        _write_step(chid, step)
        time.sleep(float(os.environ.get("FAKE_FDS_STEP_S", "0.01")))
        if mode == "crash" and step == 3:
            return 3
        if Path(f"{chid}.stop").exists():
            Path(f"{chid}_1.restart").write_text(str(step), encoding="utf-8")
            out.write(f"\nSTOP: FDS stopped by user (CHID: {chid})\n")
            return 0
    out.write(f"\nSTOP: FDS completed successfully (CHID: {chid})\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
