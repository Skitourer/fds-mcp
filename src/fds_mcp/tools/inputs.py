"""Tools that read FDS input files: fds_validate_input, fds_summarize_input."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from ..parser import FDSParseError
from ..summary import summarize_file
from ..validation import Level, validate_file
from .common import READ_ONLY, tool
from .paths import PathPolicy


def register_input_tools(mcp: MCPServer, paths: PathPolicy) -> None:
    """Register fds_validate_input and fds_summarize_input."""

    @tool(mcp, title="Validate an FDS input file", annotations=READ_ONLY)
    def fds_validate_input(path: str, min_level: Level = "info") -> dict[str, object]:
        """Check an FDS input file (.fds) for mistakes before running it.

        Checks: unknown namelist groups or parameters (FDS 6.11 reference); &HEAD,
        &TIME with T_END, and &MESH present; OBST, VENT and DEVC inside the meshes;
        undefined SURF_ID, MATL_ID, PROP_ID, CTRL_ID, DEVC_ID, PART_ID or RAMP
        references; duplicate IDs; mesh resolution D*/dx of each fire.

        Args:
            path: .fds file, absolute or relative to the server workspace.
            min_level: lowest severity listed in `issues` ("error", "warning" or
                "info"); `counts` always covers all issues.

        Returns:
            `valid` (true when there is no error), `counts` per level, `issues`
            (level, code, message, line, group) and a plain-text `summary`.
            Fix errors first, then call again. For background on a finding, call
            fds_get_guide (topics common_errors, mesh_resolution).
        """
        source = paths.input_file(path)
        report = validate_file(source, min_level)
        report["path"] = paths.display(source)
        return report

    @tool(mcp, title="Summarize an FDS input file", annotations=READ_ONLY)
    def fds_summarize_input(path: str) -> dict[str, object]:
        """Describe an FDS input file (.fds): what will be simulated.

        Args:
            path: .fds file, absolute or relative to the server workspace.

        Returns:
            CHID and title, duration (T_BEGIN, T_END in s), meshes (count, total
            cells, cell sizes in m, first 20 meshes), fires (SURF, HRRPUA in kW/m2,
            area in m2, estimated peak HRR in kW), defined IDs, geometry counts,
            devices by QUANTITY, requested outputs, and a plain-text `text`.
        """
        source = paths.input_file(path)
        try:
            summary = summarize_file(source)
        except FDSParseError as error:
            raise ToolError(
                f"cannot read '{path}': {error}. Fix that record (fds_validate_input "
                "lists the problem) and call again."
            ) from error
        summary["path"] = paths.display(source)
        return summary
