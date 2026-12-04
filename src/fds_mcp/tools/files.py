"""Tools for clients without a file system: list, read, write and edit .fds files.

fds_list_files, fds_read_input, fds_write_input and fds_edit_input.
"""

from __future__ import annotations

from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from ..files import (
    MAX_READ_LINES,
    FilesError,
    list_folder,
    read_input_text,
    read_lines,
    write_input,
)
from ..inputedit import InputEditError, Value, edit_parameter, format_value
from ..runner import SAFE_INPUT_NAME, JobManager
from ..validation import validate_file
from .common import READ_ONLY, tool
from .paths import CHID_PATTERN, PathPolicy

WRITES = ToolAnnotations(
    read_only_hint=False, destructive_hint=True, open_world_hint=False
)


def register_file_tools(mcp: MCPServer, paths: PathPolicy, manager: JobManager) -> None:
    """Register fds_list_files, fds_read_input, fds_write_input and fds_edit_input."""

    @tool(mcp, title="List FDS files in a folder", annotations=READ_ONLY)
    def fds_list_files(directory: str = ".") -> dict[str, object]:
        """List one folder of the workspace: subfolders, .fds files, cases with outputs.

        Args:
            directory: folder, absolute or relative to the server workspace ("."
                for the workspace itself).

        Returns:
            `folders` (names), `inputs` (name, size_kb), `cases` (CHID and the
            outputs found: out, smv, hrr, devc), `other_files` (count) and
            `truncated` (true when a list was cut at 200 entries). Hidden files are
            skipped.
        """
        folder = paths.directory(directory)
        report = list_folder(folder)
        report["directory"] = paths.display(folder)
        return report

    @tool(mcp, title="Read an FDS input file", annotations=READ_ONLY)
    def fds_read_input(
        path: str, start_line: int = 1, max_lines: int = MAX_READ_LINES
    ) -> dict[str, object]:
        """Return the text of an FDS input file (.fds), a range of lines at a time.

        Args:
            path: .fds file, absolute or relative to the server workspace.
            start_line: first line returned (1 = start of the file).
            max_lines: lines returned at most (1 to 500).

        Returns:
            `text`, `first_line`, `last_line`, `total_lines` and `next_start_line`
            (null at the end of the file; otherwise call again from there).
        """
        source = paths.input_file(path)
        report = read_lines(source, start_line, max_lines)
        report["path"] = paths.display(source)
        return report

    @tool(mcp, title="Write an FDS input file", annotations=WRITES)
    def fds_write_input(
        path: str, content: str, overwrite: bool = False
    ) -> dict[str, object]:
        """Create or replace an FDS input file (.fds) in the workspace, then validate it.

        The file is written even if it has errors, so it can be fixed with
        fds_edit_input or written again; the validation report says what to fix
        before fds_run_simulation. Missing folders are created. A file being run
        or queued cannot be replaced.

        Args:
            path: new .fds file, relative to the server workspace (e.g.
                "study/room_fine.fds"); letters, digits, spaces, '_', '-', '.' and
                parentheses in the file name.
            content: the whole input file, from &HEAD to &TAIL /.
            overwrite: true to replace an existing file; its previous version is
                kept as NAME.fds.bak.

        Returns:
            `path`, `backup` (name of the copy of the previous version, or null),
            `total_lines` and `validation` (valid, counts, issues of level error
            and warning, summary).
        """
        target = writable_input(paths, manager, path)
        try:
            backup = write_input(target, content, overwrite)
        except FilesError as error:
            raise ToolError(str(error)) from error
        return {
            "path": paths.display(target),
            "backup": backup,
            "total_lines": len(content.splitlines()),
            "validation": validation_report(target),
        }

    @tool(mcp, title="Edit one parameter of an FDS input file", annotations=WRITES)
    def fds_edit_input(
        path: str,
        group: str,
        parameter: str,
        value: Value | None = None,
        record_id: str | None = None,
        line: int | None = None,
    ) -> dict[str, object]:
        """Set or remove one parameter of one record of an FDS input file.

        The rest of the text (comments, layout) is kept as written, then the file
        is validated. The record is the one of `group` whose ID is `record_id`, the one starting
        on `line`, or the only record of that group (a missing record is added
        before &TAIL). The previous version is kept as NAME.fds.bak. A file being
        run or queued cannot be edited. To change many things, write the whole
        file with fds_write_input instead.

        Args:
            path: .fds file, absolute or relative to the server workspace.
            group: namelist group, e.g. "SURF", "MESH", "TIME".
            parameter: parameter name without index, e.g. "HRRPUA", "IJK", "XB".
            value: new value: a number, true/false, a string (written between
                quotes, e.g. "BURNER") or a list of numbers (e.g. [0, 1, 0, 1, 0,
                0.5] for XB); omit or null to remove the parameter.
            record_id: ID of the record to edit, e.g. "BURNER".
            line: line where the record starts (as given by fds_validate_input or
                fds_read_input), for records without ID.

        Returns:
            `path`, `change` (what was done and on which line), `backup` and
            `validation` (valid, counts, issues of level error and warning,
            summary).
        """
        source = paths.input_file(path)
        _check_idle(paths, manager, source)
        try:
            text = read_input_text(source)
            literal = None if value is None else format_value(value)
            edited, record_line = edit_parameter(
                text, group, parameter, literal, record_id, line
            )
            backup = write_input(source, edited, overwrite=True)
        except (InputEditError, FilesError) as error:
            raise ToolError(str(error)) from error
        name = f"&{group.upper()}" + (f" ID '{record_id}'" if record_id else "")
        where = f"line {record_line}" if record_line else "new record before &TAIL"
        action = (
            f"removed {parameter}" if literal is None else f"set {parameter}={literal}"
        )
        return {
            "path": paths.display(source),
            "change": f"{action} in {name} ({where})",
            "backup": backup,
            "validation": validation_report(source),
        }


def writable_input(paths: PathPolicy, manager: JobManager, raw: str) -> Path:
    """Target of a write: a safe .fds name in the workspace, not running or queued."""
    target = paths.resolve(raw)
    if target.suffix.lower() != ".fds" or not SAFE_INPUT_NAME.fullmatch(target.name):
        raise ToolError(
            f"'{raw}' is not a valid input file name: end it with .fds and use only "
            "letters, digits, spaces, '_', '-', '.' and parentheses."
        )
    if target.is_dir():
        raise ToolError(f"'{raw}' is a folder: give a file name ending in .fds.")
    _check_idle(paths, manager, target)
    return target


def chid_of(target: Path) -> str:
    """CHID of a new input file: its name without .fds, checked like a CHID."""
    if not CHID_PATTERN.fullmatch(target.stem):
        raise ToolError(
            f"'{target.name}': the file name becomes the CHID and may only hold "
            "letters, digits, '_' and '-' (e.g. office_fire.fds)."
        )
    return target.stem


def _check_idle(paths: PathPolicy, manager: JobManager, target: Path) -> None:
    # A queued run reads its input file only when it starts.
    if manager.is_busy(target):
        raise ToolError(
            f"{paths.display(target)} is running or queued: stop it with "
            "fds_stop_simulation, or write the change to a new file."
        )


def validation_report(path: Path) -> dict[str, object]:
    """Validation of a file just written: errors and warnings, without its path."""
    report = validate_file(path, "warning")
    report.pop("path", None)
    report.pop("fds_reference_version", None)
    return report
