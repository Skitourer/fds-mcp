"""Reference list of FDS namelist groups and parameters.

The list is extracted from the ``NAMELIST`` declarations of the FDS Fortran source by
``scripts/extract_namelists.py`` and shipped as ``data/namelists.json``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cache
from importlib import resources
from typing import cast

# Surfaces FDS defines before reading the input (Source/read.f90, READ_SURF).
PREDEFINED_SURF_IDS = frozenset(
    {
        "INERT",
        "OPEN",
        "MIRROR",
        "INTERPOLATED",
        "PERIODIC",
        "HVAC",
        "MASSLESS TRACER",
        "DROPLET",
        "MASSLESS TARGET",
        "PERIODIC FLOW ONLY",
    }
)


@dataclass(frozen=True)
class NamelistReference:
    """Known groups and, for each, its accepted parameter names."""

    fds_version: str
    groups: dict[str, frozenset[str]]

    def is_known_group(self, group: str) -> bool:
        """Return True when FDS declares this namelist group."""
        return group in self.groups

    def is_known_parameter(self, group: str, name: str) -> bool:
        """Return True when ``name`` (without index) belongs to ``group``."""
        return name in self.groups.get(group, frozenset())


@cache
def load_reference() -> NamelistReference:
    """Load the namelist reference shipped with the package."""
    raw = resources.files("fds_mcp").joinpath("data/namelists.json").read_text("utf-8")
    payload = cast("dict[str, object]", json.loads(raw))
    groups = cast("dict[str, list[str]]", payload["groups"])
    return NamelistReference(
        fds_version=str(payload["fds_version"]),
        groups={group: frozenset(names) for group, names in groups.items()},
    )
