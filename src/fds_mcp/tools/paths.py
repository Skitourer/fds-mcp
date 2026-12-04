"""Resolution of the paths received by the tools, confined to the workspace if any."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

from ..config import Settings

# FDS output names are CHID + suffix; FDS forbids spaces and periods in CHID
# (FDS User Guide, &HEAD). Refusing separators also blocks "../" tricks.
CHID_PATTERN = re.compile(r"[A-Za-z0-9_\-]+")


@dataclass(frozen=True)
class PathPolicy:
    """Turns user-supplied paths into absolute paths inside the allowed workspace."""

    settings: Settings

    @property
    def base(self) -> Path:
        """Directory against which relative paths are resolved."""
        return self.settings.workspace or Path.cwd()

    def resolve(self, raw: str) -> Path:
        """Resolve ``raw``; refuse it if it escapes the workspace."""
        if not raw.strip():
            raise ToolError("empty path: give the path of a file or directory.")
        path = Path(raw).expanduser()
        if not path.is_absolute():
            path = self.base / path
        resolved = path.resolve()
        workspace = self.settings.workspace
        if workspace is not None and not resolved.is_relative_to(workspace):
            raise ToolError(
                f"'{raw}' is outside the allowed workspace. Give a path inside the "
                "workspace, preferably relative to it (e.g. 'cases/room.fds')."
            )
        return resolved

    def display(self, path: Path) -> str:
        """Path as shown to the client: relative to the workspace when there is one."""
        workspace = self.settings.workspace
        if workspace is not None and path.is_relative_to(workspace):
            return path.relative_to(workspace).as_posix() or "."
        return str(path)

    def input_file(self, raw: str) -> Path:
        """An existing ``.fds`` file."""
        path = self.resolve(raw)
        if path.suffix.lower() != ".fds":
            raise ToolError(
                f"'{raw}' is not an FDS input file: give a path ending in .fds."
            )
        if not path.is_file():
            raise ToolError(
                f"file not found: '{raw}' (resolved against {self.display(self.base)}). "
                "Check the spelling or give the path relative to the workspace."
            )
        return path

    def directory(self, raw: str) -> Path:
        """An existing directory."""
        path = self.resolve(raw)
        if not path.is_dir():
            raise ToolError(
                f"directory not found: '{raw}'. Give the folder that holds the FDS "
                "outputs (usually the folder of the .fds file)."
            )
        return path


def check_chid(chid: str) -> str:
    """Validate a CHID used to build output file names."""
    if not CHID_PATTERN.fullmatch(chid):
        raise ToolError(
            f"invalid CHID '{chid}': use the CHID of &HEAD (letters, digits, '_' or '-', "
            "no path, no extension), e.g. 'room_fire'."
        )
    return chid
