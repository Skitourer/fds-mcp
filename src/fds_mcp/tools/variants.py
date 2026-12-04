"""Tool that derives a new input file from an existing one: fds_create_variant."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from ..files import FilesError, read_input_text, write_input
from ..runner import JobManager
from ..variants import Change, VariantError, make_variant
from .common import tool
from .files import WRITES, chid_of, validation_report, writable_input
from .paths import PathPolicy


def register_variant_tools(
    mcp: MCPServer, paths: PathPolicy, manager: JobManager
) -> None:
    """Register fds_create_variant."""

    @tool(mcp, title="Create a variant of an FDS case", annotations=WRITES)
    def fds_create_variant(
        source: str,
        path: str,
        changes: list[Change] | None = None,
        cell_size_factor: float | None = None,
        overwrite: bool = False,
    ) -> dict[str, object]:
        """Copy an input file under a new name with some parameters changed, then validate it.

        For a study of several runs of one case: a larger fire, another opening,
        a finer mesh (mesh sensitivity). The CHID of the copy is its file name,
        so its outputs never overwrite those of the source; comments and layout
        are kept. Run the variants with fds_run_simulation (extra runs are
        queued) and compare them with fds_compare_results.

        Args:
            source: existing .fds file, absolute or relative to the workspace.
            path: new .fds file relative to the workspace, e.g.
                "study/office_fine.fds"; its name without .fds becomes the CHID
                (letters, digits, '_', '-').
            changes: parameters to set, in order (at most 50): `group` (e.g.
                "SURF"), `parameter` (e.g. "HRRPUA"), `value` (number, true/false,
                string or list of numbers; null removes the parameter), and to
                pick one record among several of the group, `record_id` (its ID)
                or `line` (where it starts in the source, as fds_read_input shows).
            cell_size_factor: multiplies the cell size of every mesh, after the
                changes: 0.5 for a mesh twice as fine (8 times the cells), 2 for
                a mesh twice as coarse. The cell counts (IJK) must stay whole.
            overwrite: true to replace an existing file (kept as NAME.fds.bak).

        Returns:
            `path`, `chid`, `changes` (what was done, with lines), `cells_before`
            and `cells_after` (whole domain), `notes` (cost of a new cell size,
            unusual cell counts, obstructions and vents off the new grid),
            `backup` and `validation`.
        """
        origin = paths.input_file(source)
        target = writable_input(paths, manager, path)
        if target == origin:
            raise ToolError(
                "path is the source file: give a new name for the variant (or use "
                "fds_edit_input to change the source itself)."
            )
        chid = chid_of(target)
        try:
            variant = make_variant(
                read_input_text(origin), chid, list(changes or []), cell_size_factor
            )
            backup = write_input(target, variant.text, overwrite)
        except (VariantError, FilesError) as error:
            raise ToolError(str(error)) from error
        return {
            "path": paths.display(target),
            "chid": chid,
            "source": paths.display(origin),
            "changes": variant.changes,
            "cells_before": variant.cells_before,
            "cells_after": variant.cells_after,
            "notes": variant.notes,
            "backup": backup,
            "validation": validation_report(target),
        }
