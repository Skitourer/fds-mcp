"""Tenability criteria and ASET (tenability module and fds_check_tenability)."""

from __future__ import annotations

import math
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from fds_mcp.parser import parse_text
from fds_mcp.tenability import (
    ASSUMPTIONS,
    IRRITANT_PPM,
    Series,
    TenabilityError,
    Thresholds,
    assess,
    assess_run,
    devices_of,
    fec_value,
    fed_rate,
)

Call = Callable[..., dict[str, Any]]
TIMES = [0.0, 60.0, 120.0, 180.0, 240.0, 300.0]
INPUT = """\
&HEAD CHID='ten' /
&DEVC ID='VIS', QUANTITY='VISIBILITY', XYZ=1,1,1.8 /
&DEVC ID='TEMP', QUANTITY='TEMPERATURE', XYZ=1,1,1.8 /
&DEVC ID='CO_A', QUANTITY='VOLUME FRACTION', SPEC_ID='CARBON MONOXIDE', XYZ=2,1,1.8 /
&DEVC ID='CO2_A', QUANTITY='VOLUME FRACTION', SPEC_ID='CARBON DIOXIDE', XYZ=2,1,1.8 /
&DEVC ID='HF_B', QUANTITY='VOLUME FRACTION', SPEC_ID='HYDROGEN FLUORIDE', XYZ=3,1,1.8 /
&TAIL /
"""
# Visibility 30 -> 3 m (10 m at 230 s), temperature 20 -> 70 C (60 C at 240 s), CO
# 3500 ppm (FED 0.1 per min) with 5 % CO2 (x e), HF 0 -> 500 ppm in 300 s.
DEVC = """\
s,m,C,mol/mol,mol/mol,mol/mol
Time,VIS,TEMP,CO_A,CO2_A,HF_B
0,30,20,0.0035,0.05,0
60,27,30,0.0035,0.05,0.0001
120,21,40,0.0035,0.05,0.0002
180,15,50,0.0035,0.05,0.0003
240,9,60,0.0035,0.05,0.0004
300,3,70,0.0035,0.05,0.0005
"""


def _case(tmp_path: Path, devc: str = DEVC) -> Path:
    (tmp_path / "ten.fds").write_text(INPUT, encoding="utf-8")
    (tmp_path / "ten_devc.csv").write_text(devc, encoding="utf-8")
    return tmp_path


def _criterion(report: dict[str, Any], name: str) -> dict[str, Any]:
    return next(item for item in report["criteria"] if item["criterion"] == name)


def test_fed_rate_follows_iso_13571() -> None:
    assert fed_rate(3500.0, 0.0, 0.0) == pytest.approx(0.1)
    assert fed_rate(3500.0, 0.0, 50_000.0) == pytest.approx(0.1 * math.e)
    assert fed_rate(0.0, 100.0, 0.0) == pytest.approx(100.0**2.36 / 1.2e6)


def test_fec_sums_concentration_over_limits() -> None:
    assert fec_value({"HF": 250.0, "HCL": 500.0}, IRRITANT_PPM) == pytest.approx(1.0)
    assert fec_value({"HF": 250.0}, {"HF": 1000.0}) == pytest.approx(0.25)


def test_assess_run_gives_first_times_and_aset(tmp_path: Path) -> None:
    folder = _case(tmp_path)
    report: dict[str, Any] = assess_run(folder, "ten", folder / "ten.fds", Thresholds())
    assert _criterion(report, "visibility")["first_time_s"] == pytest.approx(230.0)
    assert _criterion(report, "temperature")["first_time_s"] == pytest.approx(240.0)
    fed = _criterion(report, "fed")
    # 0.1 x e per minute reaches 0.3 after 0.3 / (0.1 e) min = 66.2 s.
    assert fed["first_time_s"] == pytest.approx(60.0 * 3.0 / math.e)
    assert fed["first_location"] == "XYZ=2,1,1.8"
    assert fed["locations"][0]["devices"] == ["CO_A", "CO2_A"]
    # HF alone: FEC = ppm / 500 reaches 0.3 at 150 ppm, at 90 s.
    assert _criterion(report, "fec")["first_time_s"] == pytest.approx(90.0)
    assert report["aset_s"] == pytest.approx(60.0 * 3.0 / math.e)
    assert report["aset_criterion"] == "fed"
    assert report["end_time_s"] == 300.0
    assert report["message"].startswith("ASET 66.2 s: fed limit reached first")
    assert [item["criterion"] for item in report["missing"]] == ["radiant_flux"]
    assert "RADIATIVE HEAT FLUX GAS" in report["missing"][0]["add"]
    assert report["assumptions"] == list(ASSUMPTIONS)
    assert report["thresholds"]["irritant_ppm"]["HF"] == 500.0
    assert any("without HCN" in note for note in report["notes"])


def test_thresholds_and_irritant_limits_can_be_changed(tmp_path: Path) -> None:
    folder = _case(tmp_path)
    thresholds = Thresholds(visibility_m=5.0, fed=1.0, irritant_ppm={"HF": 1000.0})
    report: dict[str, Any] = assess_run(folder, "ten", folder / "ten.fds", thresholds)
    assert _criterion(report, "visibility")["first_time_s"] == pytest.approx(280.0)
    assert _criterion(report, "fed")["first_time_s"] == pytest.approx(600.0 / math.e)
    assert _criterion(report, "fec")["first_time_s"] == pytest.approx(180.0)
    assert report["thresholds"]["irritant_ppm"]["HF"] == 1000.0
    assert report["thresholds"]["irritant_ppm"]["HCL"] == 1000.0


def test_no_criterion_reached_and_ppm_units() -> None:
    devices = devices_of(
        parse_text(
            "&DEVC ID='CO', QUANTITY='VOLUME FRACTION', SPEC_ID='CO', XYZ=0,0,2 /\n"
            "&DEVC ID='FED', QUANTITY='FED', XYZ=1,0,2 /\n"
            "&DEVC ID='GONE', QUANTITY='TEMPERATURE', XYZ=1,0,2 /\n"
        )
    )
    series = {
        "CO": Series(TIMES, [100.0] * 6, "ppm"),
        "FED": Series(TIMES, [0.0, 0.01, 0.02, 0.03, 0.04, 0.05], ""),
    }
    report: dict[str, Any] = assess(devices, series, Thresholds())
    assert report["aset_s"] is None
    assert report["message"].startswith("No criterion reached before the end")
    assert len(_criterion(report, "fed")["locations"]) == 2
    assert any("GONE" in note for note in report["notes"])


def test_unknown_units_and_unplaced_gases_are_noted() -> None:
    devices = devices_of(
        parse_text(
            "&DEVC ID='CO', QUANTITY='VOLUME FRACTION', SPEC_ID='CO', XYZ=0,0,2 /\n"
            "&DEVC ID='HF', QUANTITY='VOLUME FRACTION', SPEC_ID='HF', "
            "XB=0,1,0,1,2,2, STATISTICS='MAX' /\n"
        )
    )
    series = {
        "CO": Series(TIMES, [1.0] * 6, "mg/m3"),
        "HF": Series(TIMES, [1.0] * 6, "mol/mol"),
    }
    report: dict[str, Any] = assess(devices, series, Thresholds())
    notes = " ".join(report["notes"])
    assert "unit 'mg/m3' not understood" in notes
    assert "without XYZ are not used" in notes
    assert _criterion(report, "fed")["locations"] == []


@pytest.mark.parametrize(
    ("thresholds", "message"),
    [
        (Thresholds(visibility_m=0.0), "visibility threshold must be a positive"),
        (Thresholds(fed=math.nan), "fed threshold must be a positive"),
        (Thresholds(irritant_ppm={"CO": 10.0}), "unknown irritant gas 'CO'"),
        (Thresholds(irritant_ppm={"HF": -1.0}), "F_i of HF must be a positive"),
    ],
)
def test_invalid_thresholds(thresholds: Thresholds, message: str) -> None:
    with pytest.raises(TenabilityError, match=message):
        assess([], {}, thresholds)


def test_missing_files(tmp_path: Path) -> None:
    with pytest.raises(TenabilityError, match=r"no \.fds file with CHID 'ten'"):
        assess_run(tmp_path, "ten", None, Thresholds())
    (tmp_path / "ten.fds").write_text(INPUT, encoding="utf-8")
    with pytest.raises(TenabilityError, match=r"no ten_devc\.csv"):
        assess_run(tmp_path, "ten", tmp_path / "ten.fds", Thresholds())


def test_split_devc_files_are_merged(tmp_path: Path) -> None:
    folder = _case(tmp_path, DEVC.replace(",HF_B", ",SPARE"))
    (folder / "ten_1_devc.csv").write_text(
        "s,mol/mol\nTime,HF_B\n0,0\n300,0.0005\n", encoding="utf-8"
    )
    report: dict[str, Any] = assess_run(folder, "ten", folder / "ten.fds", Thresholds())
    assert _criterion(report, "fec")["first_time_s"] == pytest.approx(90.0)


def test_tool_checks_tenability(tmp_path: Path, call: Call) -> None:
    folder = _case(tmp_path)
    report = call(
        "fds_check_tenability",
        directory=str(folder),
        chid="ten",
        irritant_limits_ppm={"HF": 1000.0},
    )
    assert report["aset_criterion"] == "fed"
    assert _criterion(report, "fec")["first_time_s"] == pytest.approx(180.0)
    assert report["assumptions"]
    with pytest.raises(ToolError, match=r"no \.fds file with CHID 'other'"):
        call("fds_check_tenability", directory=str(folder), chid="other")
    with pytest.raises(ToolError, match="temperature threshold must be a positive"):
        call(
            "fds_check_tenability",
            directory=str(folder),
            chid="ten",
            temperature_c=-5.0,
        )
