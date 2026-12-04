from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from fds_mcp.validation import validate_file

from .conftest import INPUT_FILES, MINIMAL_CASE

WriteFds = Callable[[str], Path]


def _codes(report: dict[str, object], level: str | None = None) -> list[str]:
    issues: Any = report["issues"]
    return [
        issue["code"] for issue in issues if level is None or issue["level"] == level
    ]


def _all_issues(report: dict[str, object]) -> list[Any]:
    issues: Any = report["issues"]
    return issues


def _issue(report: dict[str, object], code: str) -> dict[str, object]:
    issues: Any = report["issues"]
    return next(issue for issue in issues if issue["code"] == code)


@pytest.mark.parametrize("path", INPUT_FILES, ids=lambda path: path.name)
def test_reference_files_have_no_error(path: Path) -> None:
    report = validate_file(path)
    assert report["valid"], report["summary"]


def test_minimal_case_is_valid(write_fds: WriteFds) -> None:
    report = validate_file(write_fds(MINIMAL_CASE))
    assert report["valid"]
    assert report["counts"] == {"error": 0, "warning": 0, "info": 1}
    assert "D*/dx" in str(report["summary"])


def test_unknown_group_and_parameter(write_fds: WriteFds) -> None:
    text = (
        MINIMAL_CASE
        + "&OBTS XB=0,1,0,1,0,1 /\n&OBST XB=0,.1,0,.1,0,.1, SURF_IDD='INERT' /\n"
    )
    report = validate_file(write_fds(text))
    assert report["valid"] is False
    assert _issue(report, "unknown-group")["line"] == 7
    unknown = _issue(report, "unknown-parameter")
    assert unknown["line"] == 8
    assert "SURF_IDD" in str(unknown["message"])


def test_missing_head_time_and_mesh(write_fds: WriteFds) -> None:
    report = validate_file(write_fds("&SURF ID='A', COLOR='RED' /\n"))
    assert set(_codes(report)) >= {"missing-head", "missing-time", "missing-mesh"}
    assert _codes(report, "error") == ["missing-mesh"]


def test_missing_chid_and_t_end(write_fds: WriteFds) -> None:
    text = "&HEAD TITLE='t' /\n&HEAD CHID='b' /\n&TIME DT=0.1 /\n&MESH IJK=1,1,1, XB=0,1,0,1,0,1 /\n"
    report = validate_file(write_fds(text))
    assert {"missing-chid", "duplicate-head", "missing-t-end"} <= set(
        _codes(report, "warning")
    )


def test_t_end_before_t_begin(write_fds: WriteFds) -> None:
    text = MINIMAL_CASE.replace("T_END=10.", "T_BEGIN=5., T_END=1.")
    assert "negative-duration" in _codes(validate_file(write_fds(text)), "error")


def test_objects_outside_domain(write_fds: WriteFds) -> None:
    text = MINIMAL_CASE + (
        "&OBST ID='far', XB=5,6,5,6,5,6 /\n"
        "&OBST ID='edge', XB=0.5,1.5,0,1,0,1 /\n"
        "&VENT ID='v', XB=3,3,0,1,0,1, SURF_ID='OPEN' /\n"
        "&VENT ID='box', XB=0,1,0,1,0,1, SURF_ID='OPEN' /\n"
        "&VENT ID='novb', SURF_ID='OPEN' /\n"
        "&VENT MB='XMAX', SURF_ID='OPEN' /\n"
        "&DEVC ID='p', XYZ=2,2,2, QUANTITY='TEMPERATURE' /\n"
        "&DEVC ID='line', XB=0.5,1.5,0.5,0.5,0.5,0.5, QUANTITY='TEMPERATURE', POINTS=5 /\n"
        "&DEVC ID='far line', XB=3,4,3,3,3,3, QUANTITY='TEMPERATURE', POINTS=5 /\n"
        "&DEVC ID='ok', XYZ=1,1,1, QUANTITY='TEMPERATURE' /\n"
    )
    report = validate_file(write_fds(text))
    codes = _codes(report)
    assert codes.count("obst-outside") == 1
    assert codes.count("obst-partly-outside") == 1
    assert codes.count("vent-outside") == 1
    assert codes.count("vent-not-plane") == 1
    assert codes.count("vent-no-xb") == 1
    assert codes.count("devc-outside") == 2
    assert codes.count("devc-partly-outside") == 1
    assert _issue(report, "obst-outside")["line"] == 7


def test_undefined_references(write_fds: WriteFds) -> None:
    text = MINIMAL_CASE + (
        "&SURF ID='WALL', MATL_ID='GYPSUM' /\n"
        "&SURF ID='LAYERED', MATL_ID(1,1)='STEEL', MATL_ID(2,1)='GHOST' /\n"
        "&MATL ID='STEEL', DENSITY=7850., CONDUCTIVITY=45., SPECIFIC_HEAT=0.46 /\n"
        "&OBST XB=0,.1,0,.1,0,.1, SURF_ID='MISSING', CTRL_ID='nope' /\n"
        "&OBST XB=0,.1,0,.1,0,.1, SURF_IDS='INERT','WALL','UNKNOWN' /\n"
        "&DEVC ID='sd', XYZ=.5,.5,.9, PROP_ID='detector', QUANTITY='CHAMBER OBSCURATION' /\n"
        "&CTRL ID='c', FUNCTION_TYPE='ANY', INPUT_ID='sd','ghost' /\n"
        "&SURF ID='R', HRRPUA=10., RAMP_Q='no ramp' /\n"
        "&RAMP ID='r', T=0, F=0, DEVC_ID='missing devc' /\n"
    )
    report = validate_file(write_fds(text))
    messages = [
        str(issue["message"])
        for issue in _all_issues(report)
        if issue["code"] == "undefined-reference"
    ]
    expected = [
        "GYPSUM",
        "GHOST",
        "MISSING",
        "nope",
        "UNKNOWN",
        "detector",
        "ghost",
        "no ramp",
        "missing devc",
    ]
    for name in expected:
        assert any(f"'{name}'" in message for message in messages), name
    assert len(messages) == len(expected)


def test_duplicate_ids(write_fds: WriteFds) -> None:
    text = (
        MINIMAL_CASE
        + "&SURF ID='FIRE', HRRPUA=10. /\n&RAMP ID='r', T=0, F=0 /\n&RAMP ID='r', T=1, F=1 /\n"
    )
    report = validate_file(write_fds(text))
    assert _codes(report).count("duplicate-id") == 1


def test_resolution_levels(write_fds: WriteFds) -> None:
    coarse = MINIMAL_CASE.replace("IJK=40,40,40", "IJK=2,2,2")
    report = validate_file(write_fds(coarse))
    resolution = _issue(report, "resolution")
    assert resolution["level"] == "warning"
    assert "below 4" in str(resolution["message"])
    assert "mesh too coarse for this fire: use cells of at most" in str(
        resolution["message"]
    )
    assert resolution["line"] == 4


def test_resolution_not_computed_and_fire_outside(write_fds: WriteFds) -> None:
    text = (
        MINIMAL_CASE
        + "&SURF ID='LOST', HRRPUA=10. /\n&VENT XB=3,4,3,4,0,0, SURF_ID='LOST' /\n&SURF ID='IDLE', HRRPUA=5. /\n"
    )
    report = validate_file(write_fds(text))
    assert "fire-outside" in _codes(report, "warning")
    assert "resolution-unknown" in _codes(report, "info")


def test_parse_error_is_reported(write_fds: WriteFds) -> None:
    report = validate_file(write_fds("&HEAD CHID='a' /\n&SURF ID=FIRE /\n"))
    assert report["valid"] is False
    assert _issue(report, "parse-error")["line"] == 2


def test_summary_is_bounded(write_fds: WriteFds) -> None:
    many = "".join(f"&OBST XB=5,6,5,6,5,6, ID='o{index}' /\n" for index in range(30))
    report = validate_file(write_fds(MINIMAL_CASE + many))
    summary = str(report["summary"])
    assert summary.startswith("case.fds: OK")
    assert "more in 'issues'" in summary


def test_min_level_filters_issues_but_not_counts(write_fds: WriteFds) -> None:
    text = (
        MINIMAL_CASE
        + "&OBST XB=5,6,5,6,5,6 /\n&OBST XB=0,.1,0,.1,0,.1, SURF_ID='NOPE' /\n"
    )
    path = write_fds(text)
    errors_only = validate_file(path, "error")
    assert _codes(errors_only) == ["undefined-reference"]
    assert errors_only["counts"] == {"error": 1, "warning": 1, "info": 1}
    assert len(_codes(validate_file(path, "warning"))) == 2


def test_reported_issues_are_capped(write_fds: WriteFds) -> None:
    many = "".join(f"&OBST XB=5,6,5,6,5,6, ID='o{index}' /\n" for index in range(120))
    report = validate_file(write_fds(MINIMAL_CASE + many))
    assert len(_all_issues(report)) == 100
    assert report["issues_omitted"] == 21


def _balance_case(meshes: str) -> str:
    return MINIMAL_CASE.replace("&MESH IJK=40,40,40, XB=0,1,0,1,0,1 /\n", meshes)


def test_balanced_meshes_are_not_reported(write_fds: WriteFds) -> None:
    text = _balance_case(
        "&MULT ID='m', DX=0.5, I_UPPER=1 /\n"
        "&MESH IJK=20,40,40, XB=0,0.5,0,1,0,1, MULT_ID='m' /\n"
    )
    assert "mesh-imbalance" not in _codes(validate_file(write_fds(text)))


def test_unbalanced_meshes_are_reported(write_fds: WriteFds) -> None:
    text = _balance_case(
        "&MESH IJK=40,40,40, XB=0,1,0,1,0,1 /\n"
        "&MESH IJK=10,10,10, XB=1,2,0,1,0,1 /\n"
        "&MESH IJK=10,10,10, XB=2,3,0,1,0,1 /\n"
    )
    issue = _issue(validate_file(write_fds(text)), "mesh-imbalance")
    assert issue["level"] == "info"
    assert issue["line"] == 2
    assert "64000 cells" in str(issue["message"])
    assert "MPI_PROCESS" in str(issue["message"])


def test_mpi_process_grouping_balances_small_meshes(write_fds: WriteFds) -> None:
    small = "".join(
        f"&MESH IJK=20,20,40, XB={x},{x + 0.5},0,0.5,0,1, MPI_PROCESS=1 /\n"
        for x in (1, 1.5)
    )
    text = _balance_case(
        "&MESH IJK=40,40,40, XB=0,1,0,1,0,1, MPI_PROCESS=0 /\n"
        + small
        + "&MESH IJK=20,20,40, XB=1,1.5,0.5,1,0,1, MPI_PROCESS=1 /\n"
        + "&MESH IJK=20,20,40, XB=1.5,2,0.5,1,0,1, MPI_PROCESS=1 /\n"
    )
    assert "mesh-imbalance" not in _codes(validate_file(write_fds(text)))
    unbalanced = text.replace("MPI_PROCESS=1 /", "/")
    assert "mesh-imbalance" in _codes(validate_file(write_fds(unbalanced)))
