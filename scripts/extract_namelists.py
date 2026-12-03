"""Extract the FDS namelist reference (groups and parameters) from the Fortran source.

Usage (from the repository root)::

    uv run python scripts/extract_namelists.py <path/to/fds/Source> <fds-version-label>

The output replaces ``src/fds_mcp/data/namelists.json``. Every ``NAMELIST /GROUP/``
declaration in ``Source/*.f90`` is read, continuation lines included, so the reference
follows the FDS version the user runs instead of a hand-maintained list.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

NAMELIST_START = re.compile(r"^\s*NAMELIST\s*/\s*(\w+)\s*/(.*)$", re.IGNORECASE)
OUTPUT_PATH = Path(__file__).resolve().parents[1] / "src/fds_mcp/data/namelists.json"

# Groups FDS accepts in an input file without a NAMELIST declaration:
# &TAIL closes the file by convention (read.f90 stops copying at "&TAIL ").
EXTRA_GROUPS: dict[str, list[str]] = {"TAIL": []}


def strip_fortran_comment(line: str) -> str:
    """Remove a trailing ``!`` comment (NAMELIST declarations contain no strings)."""
    return line.split("!", 1)[0]


def read_declarations(source_file: Path) -> dict[str, list[str]]:
    """Return ``{group: parameters}`` for every NAMELIST declared in one Fortran file."""
    lines = source_file.read_text(encoding="utf-8", errors="replace").splitlines()
    declarations: dict[str, list[str]] = {}
    index = 0
    while index < len(lines):
        match = NAMELIST_START.match(lines[index])
        index += 1
        if match is None:
            continue
        group = match.group(1).upper()
        body = strip_fortran_comment(match.group(2)).rstrip()
        while body.endswith("&") and index < len(lines):
            body = body[:-1] + strip_fortran_comment(lines[index]).strip().lstrip("&")
            body = body.rstrip()
            index += 1
        names = [name.strip().upper() for name in body.split(",") if name.strip()]
        declarations.setdefault(group, [])
        declarations[group] = sorted(set(declarations[group]) | set(names))
    return declarations


def main(argv: list[str]) -> int:
    """Write the JSON reference extracted from the FDS ``Source`` directory."""
    if len(argv) != 3:
        print(__doc__)
        return 2
    source_dir = Path(argv[1])
    groups: dict[str, list[str]] = dict(EXTRA_GROUPS)
    for source_file in sorted(source_dir.glob("*.f90")):
        for group, names in read_declarations(source_file).items():
            groups[group] = sorted(set(groups.get(group, [])) | set(names))
    payload = {
        "fds_version": argv[2],
        "source": "https://github.com/firemodels/fds (Source/*.f90, NAMELIST declarations)",
        "groups": dict(sorted(groups.items())),
    }
    OUTPUT_PATH.write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8")
    print(f"{len(groups)} groups written to {OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
