"""Thermal and toxic effect distances (effects module and fds_effect_distances)."""

from __future__ import annotations

import asyncio
import base64
import json
from pathlib import Path
from typing import Any

import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

from fds_mcp.comparison import Run
from fds_mcp.effects import (
    ASSUMPTIONS,
    EffectsError,
    EffectSettings,
    Target,
    ToxicThreshold,
    assess_run_effects,
    check_settings,
    effect_distance,
    peak_mean,
    sector_of,
)
from fds_mcp.report import ReportError, ReportRun, build_report

INPUT = """\
&HEAD CHID='yard' /
&MESH IJK=10,10,5, XB=0,10,0,10,0,5 /
&REAC FUEL='PROPANE' /
&SURF ID='BURNER', HRRPUA=1000. /
&VENT XB=4,6,4,6,0,0, SURF_ID='BURNER' /
&DEVC ID='R_E2', QUANTITY='RADIATIVE HEAT FLUX GAS', XYZ=7,5,1, ORIENTATION=-1,0,0 /
&DEVC ID='R_E4', QUANTITY='RADIATIVE HEAT FLUX GAS', XYZ=9,5,1, ORIENTATION=-1,0,0 /
&DEVC ID='R_E6', QUANTITY='RADIATIVE HEAT FLUX GAS', XYZ=11,5,1, ORIENTATION=-1,0,0 /
&DEVC ID='R_N2', QUANTITY='RADIATIVE HEAT FLUX GAS', XYZ=5,7,1, ORIENTATION=0,-1,0 /
&DEVC ID='R_N4', QUANTITY='RADIATIVE HEAT FLUX GAS', XYZ=5,9,1, ORIENTATION=0,-1,0 /
&DEVC ID='HF_E2', QUANTITY='VOLUME FRACTION', SPEC_ID='HYDROGEN FLUORIDE', XYZ=7,5,1.5 /
&DEVC ID='HF_E4', QUANTITY='VOLUME FRACTION', SPEC_ID='HYDROGEN FLUORIDE', XYZ=9,5,1.5 /
&TAIL /
"""
# Peak fluxes 20, 10, 4 kW/m2 at 2, 4, 6 m east; 6, 2 at 2, 4 m north. HF 100 and
# 20 ppm from 60 s on, at 2 and 4 m east.
DEVC = """\
s,kW/m2,kW/m2,kW/m2,kW/m2,kW/m2,mol/mol,mol/mol
Time,R_E2,R_E4,R_E6,R_N2,R_N4,HF_E2,HF_E4
0,0,0,0,0,0,0,0
60,20,10,4,6,2,1e-4,2e-5
120,10,5,2,3,1,1e-4,2e-5
"""
HF_1_MIN = ToxicThreshold("HF", 50.0, 1.0, "HF 50 ppm 1 min")


def _case(tmp_path: Path) -> Path:
    (tmp_path / "yard.fds").write_text(INPUT, encoding="utf-8")
    (tmp_path / "yard_devc.csv").write_text(DEVC, encoding="utf-8")
    return tmp_path


def _sectors(result: dict[str, Any], label: str) -> dict[float, Any]:
    entry = next(item for item in result["thresholds"] if item["label"] == label)
    return {sector["direction_deg"]: sector for sector in entry["sectors"]}


def test_peak_mean_over_exposure_duration() -> None:
    times, ppm = [0.0, 60.0, 120.0], [0.0, 100.0, 100.0]
    assert peak_mean(times, ppm, 60.0) == pytest.approx(100.0)
    # [0, 120 s]: (3000 + 6000) / 120 = 75 ppm.
    assert peak_mean(times, ppm, 120.0) == pytest.approx(75.0)
    # After the run the concentration is taken as zero: 9000 / 600.
    assert peak_mean(times, ppm, 600.0) == pytest.approx(15.0)


def test_effect_distance_interpolates_and_flags_last_device() -> None:
    line = [Target("A", 2, 0, 20), Target("B", 4, 0, 10), Target("C", 6, 0, 4)]
    assert effect_distance(line, 5.0)["distance_m"] == pytest.approx(5.67, abs=0.01)
    assert effect_distance(line, 3.0) == {
        "distance_m": 6,
        "beyond_last_device": True,
        "nearest_device_m": 2,
    }
    assert effect_distance(line, 30.0)["distance_m"] is None
    assert sector_of(350.0, 8) == 0.0
    assert sector_of(100.0, 8) == 90.0


def test_distances_per_threshold_and_direction(tmp_path: Path) -> None:
    folder = _case(tmp_path)
    settings = EffectSettings(toxic=[HF_1_MIN])
    result: dict[str, Any] = assess_run_effects(
        folder, "yard", folder / "yard.fds", settings
    )
    assert result["origin"] == [5.0, 5.0]
    three = _sectors(result, "3 kW/m²")
    assert three[0.0]["distance_m"] == 6 and three[0.0]["beyond_last_device"]
    assert three[90.0]["distance_m"] == pytest.approx(3.5)
    five = _sectors(result, "5 kW/m²")
    assert five[0.0]["distance_m"] == pytest.approx(5.67, abs=0.01)
    assert five[90.0]["distance_m"] == pytest.approx(2.5)
    eight = _sectors(result, "8 kW/m²")
    assert eight[90.0]["distance_m"] is None
    toxic = _sectors(result, "HF 50 ppm 1 min")
    # 100 ppm at 2 m, 20 ppm at 4 m: 50 ppm at 2 + 50 / 80 x 2 m.
    assert toxic[0.0]["distance_m"] == pytest.approx(3.25)
    assert result["assumptions"] == list(ASSUMPTIONS)
    assert result["missing"] == []


def test_missing_targets_get_hints(tmp_path: Path) -> None:
    folder = _case(tmp_path)
    settings = EffectSettings(
        thermal_kw_m2=[],
        toxic=[ToxicThreshold("CO", 1000.0, 30.0), ToxicThreshold("HF", 50.0, 30.0)],
        origin=(0, 0),
    )
    result: dict[str, Any] = assess_run_effects(
        folder, "yard", folder / "yard.fds", settings
    )
    assert result["missing"] == ["CO 1000 ppm, 30 min"]
    assert "SPEC_ID='HYDROGEN FLUORIDE'" in result["hints"][0]
    assert any("shorter than the exposure duration" in note for note in result["notes"])


@pytest.mark.parametrize(
    ("settings", "message"),
    [
        (EffectSettings(thermal_kw_m2=[]), "at least one"),
        (EffectSettings(thermal_kw_m2=[0.0]), "must be positive"),
        (EffectSettings(sectors=0), "sectors must be between"),
        (EffectSettings(toxic=[ToxicThreshold("HF", -1.0, 30.0)]), "ppm must be"),
        (EffectSettings(toxic=[ToxicThreshold("HF", 1.0, 0.0)]), "duration_min"),
        (EffectSettings(origin=(float("nan"), 0.0)), "origin must be"),
        (EffectSettings(thermal_kw_m2=[1.0] * 11), "at most 10"),
    ],
)
def test_invalid_settings(settings: EffectSettings, message: str) -> None:
    with pytest.raises(EffectsError, match=message):
        check_settings(settings)


def test_origin_needs_a_fire(tmp_path: Path) -> None:
    folder = _case(tmp_path)
    (folder / "yard.fds").write_text(
        INPUT.replace("HRRPUA=1000.", "TMP_FRONT=300."), "utf-8"
    )
    with pytest.raises(EffectsError, match=r"give origin \[x, y\]"):
        assess_run_effects(folder, "yard", folder / "yard.fds", EffectSettings())
    with pytest.raises(EffectsError, match=r"no .fds file"):
        assess_run_effects(folder, "yard", None, EffectSettings())


def test_tool_returns_summary_and_map(tmp_path: Path, server: MCPServer) -> None:
    folder = _case(tmp_path)
    result = asyncio.run(
        server.call_tool(
            "fds_effect_distances",
            {
                "directory": str(folder),
                "chid": "yard",
                "toxic_thresholds": [
                    {"gas": "HF", "ppm": 50, "duration_min": 1, "label": "HF test"}
                ],
                "sectors": 4,
            },
        )
    )
    assert isinstance(result, CallToolResult) and not result.is_error
    text, image = result.content
    assert text.type == "text" and image.type == "image"
    summary = json.loads(text.text)
    assert [item["label"] for item in summary["thresholds"]][-1] == "HF test"
    assert "targets" not in summary
    assert base64.b64decode(image.data).startswith(b"\x89PNG")
    with pytest.raises(ToolError, match=r"origin must be \[x, y\]"):
        asyncio.run(
            server.call_tool(
                "fds_effect_distances",
                {"directory": str(folder), "chid": "yard", "origin": [1.0]},
            )
        )


def test_report_has_effect_distances(tmp_path: Path) -> None:
    folder = _case(tmp_path)
    run = ReportRun(Run("yard/yard.fds", folder, "yard"), folder / "yard.fds")
    report = build_report(
        [run], "2026-01-01", "1.0", effects=EffectSettings(toxic=[HF_1_MIN])
    )
    text = report.markdown
    assert "## Effect distances" in text
    assert "| yard/yard.fds | 3 kW/m² | 6+ (0°) |" in text
    assert "| yard/yard.fds | HF 50 ppm 1 min | 3.25 (0°) |" in text
    assert "effects.png" in report.images
    with pytest.raises(ReportError, match="sectors must be between"):
        build_report([run], "2026", "1", effects=EffectSettings(sectors=99))
