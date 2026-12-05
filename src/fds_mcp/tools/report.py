"""Tool that writes a study report next to a case: fds_write_report."""

from __future__ import annotations

from datetime import datetime

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from ..comparison import ComparisonError
from ..config import package_version
from ..effects import EffectSettings
from ..parser import FDSParseError
from ..plots import PlotError
from ..report import (
    MAX_RUNS,
    ReportError,
    ReportRun,
    Threshold,
    build_report,
    report_folder,
    save_report,
)
from ..results import ResultsError
from ..runner import LaunchError
from ..tenability import Thresholds as TenabilityThresholds
from .common import tool
from .comparison import run_of_input
from .files import WRITES
from .paths import PathPolicy

# The report text is returned for clients that cannot open files; a long one is cut.
MAX_RETURNED_CHARS = 12_000


def register_report_tools(mcp: MCPServer, paths: PathPolicy) -> None:
    """Register fds_write_report."""

    @tool(mcp, title="Write an FDS study report", annotations=WRITES)
    def fds_write_report(
        inputs: list[str],
        title: str | None = None,
        thresholds: list[Threshold] | None = None,
        tenability: TenabilityThresholds | None = None,
        effects: EffectSettings | None = None,
    ) -> dict[str, object]:
        """Write a Markdown study report with PNG charts for 1 to 4 finished runs.

        Use it at the end of a study to leave a document the user can keep: the
        first input is the main case, the others its variants or mesh sensitivity
        runs. The report has, per run, the case (cells, cell size, T_END, fire,
        D*/dx), the input checks, how the run ended, the HRR against the prescribed
        HRR, then curves and tables for the HRR and every device (up to 8) across
        the runs, the tenability criteria and ASET of each run (as
        fds_check_tenability, with the limits and assumptions used), the effect
        distances of runs with target devices (as fds_effect_distances, with a
        map), maps of the
        plane slices of the main case at its last output time, and the points to
        check. It is written in the folder CHID_report next to
        the main case (report.md and PNG files), replacing an earlier report there.

        Args:
            inputs: 1 to 4 .fds files, main case first, absolute or relative to
                the server workspace.
            title: report title (default "FDS study: CHID").
            thresholds: limits drawn on the charts and reported as first
                crossing times, e.g. [{"column": "VIS_EXIT", "value": 10,
                "crossing": "below"}]; column is "HRR" or a DEVC ID.
            tenability: limits of the ASET section, defaults {"visibility_m": 10,
                "temperature_c": 60, "radiant_flux_kw_m2": 2.5, "fed": 0.3,
                "fec": 0.3, "irritant_ppm": {"HF": 500, ...}}; give only those to
                change.
            effects: thresholds of the effect distances section, written for
                runs with target devices (as fds_effect_distances): default
                {"thermal_kw_m2": [3, 5, 8], "toxic": [], "sectors": 8};
                toxic values have no default, e.g. [{"gas": "HF", "ppm": ...,
                "duration_min": 30, "label": "HF SEI 30 min"}].

        Returns:
            `report` (path of report.md), `files` written, a `summary` (runs and
            their state, threshold crossings, ASET per run, points to check) and `markdown`, the
            report text (cut beyond 12000 characters) to show to the user.
        """
        if not 1 <= len(inputs) <= MAX_RUNS:
            raise ToolError(f"give 1 to {MAX_RUNS} input files, main case first.")
        files = [paths.input_file(raw) for raw in inputs]
        if len(set(files)) != len(files):
            raise ToolError("the same input file is given twice: give different runs.")
        try:
            runs = [
                ReportRun(run_of_input(paths, path), input_file=path) for path in files
            ]
            report = build_report(
                runs,
                generated=datetime.now().astimezone().strftime("%Y-%m-%d %H:%M"),
                version=package_version(),
                title=title,
                thresholds=thresholds,
                tenability=tenability,
                effects=effects,
            )
            written = save_report(report, report_folder(runs[0].run))
        except (
            ReportError,
            PlotError,
            ComparisonError,
            ResultsError,
            FDSParseError,
            LaunchError,
        ) as error:
            raise ToolError(str(error)) from error
        markdown = report.markdown
        if len(markdown) > MAX_RETURNED_CHARS:
            markdown = (
                markdown[:MAX_RETURNED_CHARS]
                + "\n\n[cut: read the whole report in the file]\n"
            )
        return {
            "report": paths.display(written[0]),
            "files": [path.name for path in written],
            "summary": report.summary,
            "markdown": markdown,
        }
