"""Workspace files for clients without a file system: list a folder, read and write .fds.

Web chats reach the server over HTTP and cannot see or write the case files
themselves; these helpers keep that access to FDS input files and output names.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

from .results import is_local_file

MAX_LISTED = 200
MAX_READ_LINES = 500
# A large FDS input file is a few hundred kB; the limit stops runaway writes.
MAX_INPUT_BYTES = 1_000_000
BACKUP_SUFFIX = ".bak"
# Output files that identify a case: CHID.out, CHID.smv, CHID_hrr.csv, CHID_devc.csv.
OUTPUT_KINDS = {
    ".out": "out",
    ".smv": "smv",
    "_hrr.csv": "hrr",
    "_devc.csv": "devc",
}
OUTPUT_NAME = re.compile(r"([A-Za-z0-9_\-]+?)(\.out|\.smv|_hrr\.csv|_devc\.csv)$")


class FilesError(ValueError):
    """Raised when a file cannot be read or written as asked."""


def list_folder(folder: Path) -> dict[str, object]:
    """Subfolders, .fds files and cases with outputs (by CHID) of one folder."""
    folders: list[str] = []
    inputs: list[dict[str, object]] = []
    cases: dict[str, list[str]] = {}
    other_files = 0
    for entry in sorted(folder.iterdir(), key=lambda path: path.name.lower()):
        if entry.name.startswith("."):
            continue
        if entry.is_dir():
            # A link to a folder elsewhere would lead outside the workspace.
            if entry.resolve().parent == folder.resolve():
                folders.append(entry.name)
            continue
        if not is_local_file(entry, folder):
            continue
        output = OUTPUT_NAME.fullmatch(entry.name)
        if entry.suffix.lower() == ".fds":
            inputs.append({"name": entry.name, "size_kb": _size_kb(entry)})
        elif output is not None:
            cases.setdefault(output.group(1), []).append(OUTPUT_KINDS[output.group(2)])
        else:
            other_files += 1
    listed_cases = [
        {"chid": chid, "outputs": sorted(kinds)}
        for chid, kinds in sorted(cases.items())
    ]
    return {
        "folders": folders[:MAX_LISTED],
        "inputs": inputs[:MAX_LISTED],
        "cases": listed_cases[:MAX_LISTED],
        "other_files": other_files,
        "truncated": max(len(folders), len(inputs), len(listed_cases)) > MAX_LISTED,
    }


def _size_kb(path: Path) -> float:
    return round(path.stat().st_size / 1024, 1)


def read_lines(path: Path, start_line: int, max_lines: int) -> dict[str, object]:
    """Lines ``start_line`` onwards of a text file, at most ``max_lines``."""
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    first = max(1, start_line)
    count = min(max(1, max_lines), MAX_READ_LINES)
    chosen = lines[first - 1 : first - 1 + count]
    last = first + len(chosen) - 1
    return {
        "total_lines": len(lines),
        "first_line": first,
        "last_line": last,
        "next_start_line": last + 1 if last < len(lines) else None,
        "text": "\n".join(chosen),
    }


def read_input_text(path: Path) -> str:
    """Text of an input file to edit; refused if not UTF-8 (an edit would alter it)."""
    try:
        return path.read_bytes().decode("utf-8")
    except UnicodeDecodeError as error:
        raise FilesError(
            f"{path.name} is not UTF-8 text (byte {error.start}): rewrite it whole "
            "with fds_write_input."
        ) from error


def write_input(path: Path, content: str, overwrite: bool) -> str | None:
    """Write an input file with LF line ends; return the backup name if one was made.

    An existing file is replaced only with ``overwrite``, after a copy to
    ``NAME.fds.bak`` (one level: the previous backup is replaced).
    """
    text = content.replace("\r\n", "\n").replace("\r", "\n")
    if not text.endswith("\n"):
        text += "\n"
    data = text.encode("utf-8")
    if len(data) > MAX_INPUT_BYTES:
        raise FilesError(
            f"content is {len(data)} bytes, more than the {MAX_INPUT_BYTES} allowed "
            "for an input file."
        )
    backup: str | None = None
    if path.exists():
        if not overwrite:
            raise FilesError(
                f"{path.name} already exists: pass overwrite=true to replace it (the "
                f"current version is kept as {path.name}{BACKUP_SUFFIX}), or choose "
                "another name."
            )
        backup_path = path.with_name(path.name + BACKUP_SUFFIX)
        # Unlinking first: a symbolic link planted as the backup name is replaced,
        # not followed to overwrite a file outside the workspace.
        backup_path.unlink(missing_ok=True)
        shutil.copyfile(path, backup_path)
        backup = backup_path.name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return backup
