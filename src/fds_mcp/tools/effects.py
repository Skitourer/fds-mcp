"""Tool that gives thermal and toxic effect distances of a run: fds_effect_distances."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

from ..effects import (
    DEFAULT_THERMAL_KW_M2,
    EffectsError,
    EffectSettings,
    ToxicThreshold,
    assess_run_effects,
)
from ..hrrcheck import find_input
from ..plots import PlotError, plot_effect_map
from .common import READ_ONLY, tool
from .paths import PathPolicy, check_chid
from .plots import chart_result


def register_effect_tools(mcp: MCPServer, paths: PathPolicy) -> None:
    """Register fds_effect_distances."""

    @tool(mcp, title="Thermal and toxic effect distances (map)", annotations=READ_ONLY)
    def fds_effect_distances(
        directory: str,
        chid: str,
        thermal_thresholds_kw_m2: list[float] | None = None,
        toxic_thresholds: list[ToxicThreshold] | None = None,
        sectors: int = 8,
        origin: list[float] | None = None,
    ) -> CallToolResult:
        """Give how far from an open-air fire each thermal or toxic threshold reaches.

        Reads the .fds file (what and where each &DEVC measures) and CHID_devc.csv
        of a finished run. Targets are devices with XYZ: QUANTITY='RADIATIVE HEAT
        FLUX GAS' with ORIENTATION facing the fire (thermal), 'VOLUME FRACTION' of a gas
        (toxic), ideally lines of devices at increasing distances in several
        directions. Devices are grouped in direction sectors around the origin;
        in each sector the effect distance is the farthest distance where the
        peak value (thermal) or the highest mean over the exposure duration
        (toxic) reaches the threshold, interpolated towards the next device. The
        result lists the values used and every assumption: show them with the
        distances. Returns a JSON summary, then a PNG plan map (devices coloured
        by peak value, outline of each distance).

        Args:
            directory: folder holding the .fds file and its outputs, absolute or
                relative to the server workspace.
            chid: CHID of the case (&HEAD CHID).
            thermal_thresholds_kw_m2: radiative heat flux thresholds in kW/m²;
                default [3, 5, 8], the French thresholds of irreversible, first
                lethal and significant lethal effects (arrêté du 29 septembre
                2005); [] for none.
            toxic_thresholds: published toxic values, each `gas` ("CO", "HCN",
                "HF", "HCL", "HBR", "SO2", "NO2", "ACROLEIN", "FORMALDEHYDE",
                "CO2"), `ppm`, `duration_min` (exposure duration of the value)
                and an optional `label`, e.g. "HF SEI 30 min". No default: give
                the values of your regulation and their source.
            sectors: number of equal direction sectors (1 to 36, default 8: 45°
                each, centred on 0° = +x, counted towards +y).
            origin: [x, y] of the fire in m; default the centre of the burning
                surfaces weighted by their HRR.

        Returns:
            Summary with `origin`, `thresholds` (per threshold its source or
            duration and per sector `direction_deg`, `devices`, `distance_m`,
            `beyond_last_device` when the farthest device still reaches it,
            `nearest_device_m`), `missing` and `hints` (devices to add), `notes`
            and `assumptions`; then the map.
        """
        folder = paths.directory(directory)
        name = check_chid(chid)
        if origin is not None and len(origin) != 2:
            raise ToolError("origin must be [x, y] in m.")
        settings = EffectSettings(
            thermal_kw_m2=list(
                DEFAULT_THERMAL_KW_M2
                if thermal_thresholds_kw_m2 is None
                else thermal_thresholds_kw_m2
            ),
            toxic=list(toxic_thresholds or []),
            sectors=sectors,
            origin=(origin[0], origin[1]) if origin else None,
        )
        try:
            result = assess_run_effects(
                folder, name, find_input(folder, name), settings
            )
            chart = plot_effect_map(result, f"Effect distances: {name}")
        except (EffectsError, PlotError) as error:
            raise ToolError(str(error)) from error
        result.pop("targets")
        result["directory"] = paths.display(folder)
        return chart_result(chart, result)
