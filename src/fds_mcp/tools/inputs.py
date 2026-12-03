"""Tools that read FDS input files: validate_input, summarize_input."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from ..parser import FDSParseError
from ..summary import summarize_file
from ..validation import validate_file
from .paths import existing_input_file


def register_input_tools(mcp: FastMCP) -> None:
    """Register validate_input and summarize_input."""

    @mcp.tool()
    def validate_input(path: str) -> dict[str, object]:
        """
        Check an FDS input file (.fds) before running it.

        Checks: unknown namelist groups or parameters (reference: FDS Fortran
        source), &HEAD/&TIME/T_END/&MESH presence, OBST/VENT/DEVC inside the
        meshes (MULT expanded), undefined SURF_ID/MATL_ID/PROP_ID/CTRL_ID/
        DEVC_ID/PART_ID/RAMP references, duplicate IDs, and mesh resolution
        D*/dx for each burning surface (thresholds 4, 10, 16).

        Parameters
        ----------
        path : str
            Path to the .fds file.

        Returns
        -------
        dict
            ``valid`` (no error), ``counts`` per level, ``issues`` (level
            error/warning/info, code, message, line, group) and a readable
            ``summary``.
        """
        return validate_file(existing_input_file(path))

    @mcp.tool()
    def summarize_input(path: str) -> dict[str, object]:
        """
        Summarise an FDS input file (.fds).

        Parameters
        ----------
        path : str
            Path to the .fds file.

        Returns
        -------
        dict
            CHID and title, duration (T_BEGIN, T_END), meshes (count, total
            cells, cell sizes, first 20 meshes), fires (burning SURF, HRRPUA,
            area, estimated peak HRR in kW), defined IDs, geometry counts,
            devices by QUANTITY, requested outputs (SLCF, BNDF, ISOF, DUMP
            intervals) and a readable ``text`` overview.
        """
        try:
            return summarize_file(existing_input_file(path))
        except FDSParseError as error:
            raise ToolError(f"cannot parse {path}: {error}") from error
