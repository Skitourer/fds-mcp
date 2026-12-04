"""Tests for the comparison of the obtained HRR with the prescribed one."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import pytest

from fds_mcp.hrrcheck import (
    NotComparable,
    Ramp,
    check_case,
    compare_hrr,
    find_input,
    prescribed_hrr,
)
from fds_mcp.parser import parse_text

from .conftest import DATA_DIR

HRR_DIR = DATA_DIR / "hrr"

BURNER = """
&HEAD CHID='case' /
&MESH IJK=10,10,10, XB=0,1,0,1,0,1 /
&SURF ID='FIRE', HRRPUA=1000.{surface} /
&VENT XB=0.4,0.6,0.4,0.6,0,0, SURF_ID='FIRE' /
{extra}
&TAIL /
"""


def _prescribed(surface: str = "", extra: str = "") -> Any:
    return prescribed_hrr(parse_text(BURNER.format(surface=surface, extra=extra)))


def test_default_ramp_is_tanh_of_one_second() -> None:
    prescribed = _prescribed()
    assert prescribed.peak_kw == pytest.approx(40.0)
    assert prescribed.at(1.0) == pytest.approx(40.0 * math.tanh(1.0))


def test_negative_tau_q_is_a_t_squared_growth() -> None:
    prescribed = _prescribed(", TAU_Q=-100.")
    assert prescribed.at(50.0) == pytest.approx(10.0)
    assert prescribed.at(300.0) == pytest.approx(40.0)


def test_ramp_q_scales_the_peak() -> None:
    ramp = "&RAMP ID='R', T=10., F=0.5 /\n&RAMP ID='R', T=0., F=0. /"
    prescribed = _prescribed(", RAMP_Q='R'", ramp)
    assert prescribed.at(-1.0) == 0.0
    assert prescribed.at(5.0) == pytest.approx(10.0)
    assert prescribed.at(60.0) == pytest.approx(20.0)
    assert Ramp([0.0, 0.0], [0.0, 1.0]).fraction(0.0) == 0.0


@pytest.mark.parametrize(
    ("surface", "extra", "reason"),
    [
        ("", "&MATL ID='WOOD', DENSITY=500. /", "MATL records"),
        (", SPREAD_RATE=0.01", "", "SPREAD_RATE"),
        (", RAMP_Q='NONE'", "", "RAMP_Q NONE has no"),
    ],
)
def test_cases_that_cannot_be_compared(surface: str, extra: str, reason: str) -> None:
    with pytest.raises(NotComparable, match=reason):
        _prescribed(surface, extra)


def test_no_burner_or_unknown_hrr() -> None:
    with pytest.raises(NotComparable, match="no burner"):
        prescribed_hrr(parse_text("&MESH IJK=1,1,1, XB=0,1,0,1,0,1 /"))
    unknown = """&MESH IJK=10,10,10, XB=0,1,0,1,0,1 /
&SURF ID='FIRE', MLRPUA=0.01 /
&VENT XB=0.4,0.6,0.4,0.6,0,0, SURF_ID='FIRE' /"""
    with pytest.raises(NotComparable, match="HRR of SURF FIRE is unknown"):
        prescribed_hrr(parse_text(unknown))


def test_comparison_window_and_verdicts() -> None:
    prescribed = _prescribed(", TAU_Q=-10.")
    times = [float(time) for time in range(21)]
    # Before 7.07 s the prescribed HRR is below half its peak: left out.
    burning = [prescribed.at(time) for time in times]
    report: Any = compare_hrr(prescribed, times, burning)
    assert report["window_s"] == [8.0, 20.0]
    assert report["ratio"] == pytest.approx(1.0)
    assert report["verdict"] == "as prescribed"
    assert "within 10%" in report["message"]
    half: Any = compare_hrr(prescribed, times, [value / 2 for value in burning])
    assert half["verdict"] == "below" and "ventilation" in half["message"]
    more: Any = compare_hrr(prescribed, times, [value * 1.5 for value in burning])
    assert more["verdict"] == "above" and "other fuel" in more["message"]
    with pytest.raises(NotComparable, match="zero over the simulated times"):
        compare_hrr(prescribed, [-1.0, 0.0], [math.nan, 0.0])


def test_real_runs_of_an_open_and_a_sealed_burner() -> None:
    # FDS 6.11.2 outputs: an open 20 kW burner and a 200 kW one in a closed 1 m3 box
    # that runs out of oxygen after about 16 s.
    open_burner: Any = check_case(
        find_input(HRR_DIR, "open_burner"), HRR_DIR / "open_burner_hrr.csv"
    )
    assert open_burner["verdict"] == "as prescribed"
    assert open_burner["prescribed_peak_kw"] == pytest.approx(20.0)
    sealed: Any = check_case(
        find_input(HRR_DIR, "sealed_burner"), HRR_DIR / "sealed_burner_hrr.csv"
    )
    assert sealed["verdict"] == "below"
    assert sealed["ratio"] < 0.5


def test_input_found_by_chid_or_missing(tmp_path: Path) -> None:
    (tmp_path / "other.fds").write_text("&HEAD CHID='run_a' /\n", encoding="utf-8")
    (tmp_path / "broken.fds").write_text("&HEAD CHID='run_a\n", encoding="utf-8")
    (tmp_path / "run_b.fds").write_text("&MESH IJK=1,1,1 /\n", encoding="utf-8")
    assert find_input(tmp_path, "run_a") == tmp_path / "other.fds"
    assert find_input(tmp_path, "run_b") == tmp_path / "run_b.fds"
    assert find_input(tmp_path, "run_c") is None
    report: Any = check_case(None, tmp_path / "run_c_hrr.csv")
    assert report == {
        "comparable": False,
        "reason": "no .fds file with this CHID in the output folder: the prescribed "
        "HRR is unknown.",
    }


def test_hrr_file_without_hrr_column(tmp_path: Path) -> None:
    hrr_file = tmp_path / "case_hrr.csv"
    hrr_file.write_text("s,kW\nTime,Q_RADI\n0,1\n", encoding="utf-8")
    case = tmp_path / "case.fds"
    case.write_text(BURNER.format(surface="", extra=""), encoding="utf-8")
    report: Any = check_case(case, hrr_file)
    assert report["reason"] == "no HRR column in case_hrr.csv."
