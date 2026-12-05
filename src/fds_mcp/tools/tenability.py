"""Tool that checks tenability criteria and the ASET of a run: fds_check_tenability."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from ..hrrcheck import find_input
from ..tenability import IrritantGas, TenabilityError, Thresholds, assess_run
from .common import READ_ONLY, tool
from .paths import PathPolicy, check_chid


def register_tenability_tools(mcp: MCPServer, paths: PathPolicy) -> None:
    """Register fds_check_tenability."""

    @tool(mcp, title="Check tenability criteria and ASET", annotations=READ_ONLY)
    def fds_check_tenability(
        directory: str,
        chid: str,
        visibility_m: float = 10.0,
        temperature_c: float = 60.0,
        radiant_flux_kw_m2: float = 2.5,
        fed: float = 0.3,
        fec: float = 0.3,
        irritant_limits_ppm: dict[IrritantGas, float] | None = None,
    ) -> dict[str, object]:
        """Check the tenability criteria of a finished run and give its ASET.

        Reads the .fds file (what each &DEVC measures) and CHID_devc.csv, then gives
        per criterion the first time it is reached at each device or point, and the
        ASET (available safe egress time): the earliest of these times. Criteria:
        visibility (QUANTITY='VISIBILITY', below the limit), gas temperature
        ('TEMPERATURE'), radiant heat flux ('RADIATIVE HEAT FLUX GAS'), FED of
        asphyxiant gases (QUANTITY='FED', or ISO 13571 integrated from 'VOLUME
        FRACTION' devices of CARBON MONOXIDE, HYDROGEN CYANIDE and CARBON DIOXIDE at
        the same XYZ) and FEC of irritant gases (HF, HCl, HBr, SO2, NO2, acrolein,
        formaldehyde volume fractions, ISO 13571). Every default value can be
        changed: defaults are common literature values with their source in the
        result; set those of the applicable regulation. The result lists every
        value used (`thresholds`) and every assumption (`assumptions`): show them
        to the user with the ASET. A criterion without device is listed in
        `missing` with the record to add.

        Args:
            directory: folder holding the .fds file and its outputs, absolute or
                relative to the server workspace.
            chid: CHID of the case (&HEAD CHID), e.g. "room_fire".
            visibility_m: visibility limit in m, reached when visibility falls
                below it (10 m; 5 m is often used for small, familiar rooms).
            temperature_c: gas temperature limit in °C (60).
            radiant_flux_kw_m2: radiant heat flux limit in kW/m² (2.5).
            fed: limit of the asphyxiant fractional effective dose (0.3).
            fec: limit of the irritant fractional effective concentration (0.3).
            irritant_limits_ppm: F_i of the FEC in ppm, the concentration of one
                gas that alone reaches FEC 1, e.g. {"HF": 500}; the gases not
                given keep the ISO 13571 values (HCL 1000, HBR 1000, HF 500, SO2
                150, NO2 250, ACROLEIN 30, FORMALDEHYDE 250).

        Returns:
            `aset_s` (null if no criterion is reached), `aset_criterion`,
            `aset_location`, `end_time_s`, a `message`, `criteria` (threshold, unit,
            source, first time and up to 50 locations each, earliest first),
            `missing` (criteria without device, with the record to add),
            `notes` (ignored devices, missing gases), `thresholds` (every value
            used) and `assumptions` (how each criterion is computed).
        """
        folder = paths.directory(directory)
        name = check_chid(chid)
        thresholds = Thresholds(
            visibility_m=visibility_m,
            temperature_c=temperature_c,
            radiant_flux_kw_m2=radiant_flux_kw_m2,
            fed=fed,
            fec=fec,
            irritant_ppm={
                str(gas): value for gas, value in (irritant_limits_ppm or {}).items()
            },
        )
        try:
            report = assess_run(folder, name, find_input(folder, name), thresholds)
        except TenabilityError as error:
            raise ToolError(str(error)) from error
        report["directory"] = paths.display(folder)
        return report
