"""Parser for the FDS diagnostic file ``CHID.out``.

Formats follow Source/dump.f90 (``WRITE_DIAGNOSTICS``, ``INITIALIZE_DIAGNOSTIC_FILE``,
``TIMINGS``) and Source/main.f90 (``END_FDS`` stop messages), FDS 6.11:

* verbose blocks: ``Time Step  137431   December 27, 2015  00:29:49`` followed by
  ``Step Size:    0.563E-01 s, Total Time:    1800.04 s``;
* abridged lines (more than 32 meshes or ``SUPPRESS_DIAGNOSTICS``):
  ``Time Step:     100, Simulation Time:     12.34 s, Step Size: 0.123E-01 s, ...``;
* final line ``STOP: FDS completed successfully (CHID: ...)`` or ``ERROR(...)...``.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

MAX_MESSAGES = 20

FLOAT = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[EeDd][-+]?\d+)?"
VERBOSE_STEP = re.compile(r"^\s*Time Step\s+(\d+)\s+(\S.*?)\s*$")
VERBOSE_TIME = re.compile(
    rf"(?:Scaled )?Step Size:\s*({FLOAT})\s*s,\s*(?:Scaled )?Total Time:\s*({FLOAT})\s*s"
)
ABRIDGED = re.compile(
    rf"Time Step:\s*(\d+),\s*(?:Scaled )?Simulation Time:\s*({FLOAT})\s*s"
    rf"(?:,\s*(?:Scaled )?Step Size:\s*({FLOAT})\s*s)?"
)
CFL = re.compile(rf"Max(?:imum)? CFL [Nn]umber\s*:\s*({FLOAT})")
HEADER_FIELDS = {
    "revision": re.compile(r"^\s*Revision\s*:\s*(.+?)\s*$"),
    "title": re.compile(r"^\s*Job TITLE\s*:\s*(.*?)\s*$"),
    "chid": re.compile(r"^\s*Job ID string\s*:\s*(.+?)\s*$"),
}
END_TIME = re.compile(rf"^\s*Simulation End Time \(s\)\s*({FLOAT})")
TOTAL_CELLS = re.compile(r"^\s*Total Number of Grid Cells\s*(\d+)")
MPI = re.compile(r"Number of MPI Processes:\s*(\d+)")
OPENMP = re.compile(r"Number of OpenMP Threads:\s*(\d+)")
WALL_CLOCK = re.compile(rf"Total Elapsed Wall Clock Time \(s\):\s*({FLOAT})")

# Source/main.f90, END_FDS: the STOP messages that mean a normal end.
SUCCESS_MESSAGES = ("completed successfully", "finished successfully", "Set-up only")


@dataclass
class OutStatus:
    """What the .out file says about a run."""

    chid: str | None = None
    title: str | None = None
    revision: str | None = None
    end_time_s: float | None = None
    total_cells: int | None = None
    mpi_processes: int | None = None
    openmp_threads: int | None = None
    time_step: int | None = None
    simulated_time_s: float | None = None
    step_size_s: float | None = None
    last_wall_date: str | None = None
    max_cfl: float | None = None
    wall_clock_s: float | None = None
    state: str = "not started"
    stop_message: str | None = None
    errors: list[str] = field(default_factory=lambda: [])
    warnings: list[str] = field(default_factory=lambda: [])

    @property
    def progress(self) -> float | None:
        """Fraction of T_END reached, between 0 and 1."""
        if self.simulated_time_s is None or not self.end_time_s:
            return None
        return max(0.0, min(1.0, self.simulated_time_s / self.end_time_s))

    def to_dict(self) -> dict[str, object]:
        """Plain dictionary, progress included."""
        return {**asdict(self), "progress": self.progress}


def parse_out_file(path: str | Path) -> OutStatus:
    """Parse a ``CHID.out`` file from disk."""
    return parse_out_text(Path(path).read_text(encoding="utf-8", errors="replace"))


def parse_out_text(text: str) -> OutStatus:
    """Parse the content of a ``CHID.out`` file."""
    status = OutStatus()
    for line in text.splitlines():
        _read_header(status, line)
        _read_progress(status, line)
        _read_messages(status, line)
    status.state = _state(status)
    return status


def _read_header(status: OutStatus, line: str) -> None:
    for name, pattern in HEADER_FIELDS.items():
        match = pattern.match(line)
        if match and getattr(status, name) is None:
            setattr(status, name, match.group(1))
    if match := END_TIME.match(line):
        status.end_time_s = _float(match.group(1))
    if match := TOTAL_CELLS.match(line):
        status.total_cells = int(match.group(1))
    if match := MPI.search(line):
        status.mpi_processes = int(match.group(1))
    if match := OPENMP.search(line):
        status.openmp_threads = int(match.group(1))
    if match := WALL_CLOCK.search(line):
        status.wall_clock_s = _float(match.group(1))


def _read_progress(status: OutStatus, line: str) -> None:
    if match := ABRIDGED.search(line):
        status.time_step = int(match.group(1))
        status.simulated_time_s = _float(match.group(2))
        if match.group(3):
            status.step_size_s = _float(match.group(3))
        return
    if match := VERBOSE_STEP.match(line):
        status.time_step = int(match.group(1))
        status.last_wall_date = match.group(2)
        return
    if match := VERBOSE_TIME.search(line):
        status.step_size_s = _float(match.group(1))
        status.simulated_time_s = _float(match.group(2))
        return
    if match := CFL.search(line):
        status.max_cfl = _float(match.group(1))


def _read_messages(status: OutStatus, line: str) -> None:
    text = line.strip()
    if text.startswith("STOP:") or (text.startswith("ERROR") and "FDS stopped" in text):
        status.stop_message = text
    if text.startswith("ERROR") and len(status.errors) < MAX_MESSAGES:
        status.errors.append(text)
    elif text.startswith("WARNING") and len(status.warnings) < MAX_MESSAGES:
        status.warnings.append(text)


def _state(status: OutStatus) -> str:
    """Summarise the run: completed, stopped by user, failed, running or not started."""
    message = status.stop_message
    if message is not None:
        if message.startswith("STOP: FDS stopped by user"):
            return "stopped by user"
        if message.startswith("STOP:") and any(
            word in message for word in SUCCESS_MESSAGES
        ):
            return "completed"
        return "failed"
    if status.errors:
        return "failed"
    if status.time_step is not None:
        return "running"
    return "not started"


def _float(text: str) -> float | None:
    """Fortran reals may use a D exponent; overflowed fields print as asterisks."""
    try:
        return float(text.replace("D", "E").replace("d", "e"))
    except ValueError:
        return None
