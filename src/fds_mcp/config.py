"""Server settings shared by the tools, set from the command line or the environment."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    """Runtime settings.

    ``workspace``: when set, every path received by a tool must resolve inside this
    directory (mandatory for the HTTP transport, optional for stdio).
    """

    workspace: Path | None = None

    def __post_init__(self) -> None:
        """Store the workspace as an absolute, symlink-free path."""
        if self.workspace is not None:
            object.__setattr__(self, "workspace", self.workspace.expanduser().resolve())
