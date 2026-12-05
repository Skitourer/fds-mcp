"""Smoke detectors, sprinklers and mechanical vents in the case builder; activations."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from fds_mcp.casebuilder import CaseError, Device, Fire, RoomCase, build_room_case
from fds_mcp.comparison import Run
from fds_mcp.parser import parse_text
from fds_mcp.protection import MechanicalVent, SmokeDetector, Sprinkler
from fds_mcp.report import ReportRun, build_report
from fds_mcp.results import read_activations
from fds_mcp.validation import validate_records

from .conftest import DATA_DIR

DETECTOR = SmokeDetector("SD_1", 3.0, 2.0, 2.9)
SPRINKLER = Sprinkler("SPR_1", 2.6, 2.0, 2.9, 60.0, 1000.0, 5.0)
EXTRACTION = MechanicalVent(
    "EXTRACT_1", "extraction", "ceiling", 0.4, 1.0, 0.4, 1.0, 0.5, detector_id="SD_1"
)
SUPPLY = MechanicalVent(
    "SUPPLY_1", "supply", "x_min", 1.0, 2.0, 0.0, 1.0, 0.5, activation_time_s=5.0
)
PROTECTED = RoomCase(
    chid="prot",
    title="Protected room",
    room=(4.0, 4.0, 3.0),
    cell_size=0.2,
    fire=Fire(2.0, 2.0, 0.8, 640.0),
    fuel="PROPANE",
    soot_yield=0.1,
    co_yield=0.02,
    t_end=20.0,
    detectors=[DETECTOR],
    sprinklers=[SPRINKLER],
    mechanical_vents=[EXTRACTION, SUPPLY],
)
LOG = """\
Time (s),Type,ID,State,Value,Units
 2.34661E+00,DEVC,SD_1,T, 3.62695E+00,%/m
 5.00419E+00,DEVC,SUPPLY_1_START,T, 5.00419E+00,s
 1.11536E+01,DEVC,SPR_1,T, 6.81008E+01,C
 1.5E+01,DEVC,SPR_1,F, 4.0E+01,C
"""


def test_protected_case_records() -> None:
    built = build_room_case(PROTECTED)
    text = built.text
    issues = validate_records(parse_text(text))
    assert [issue for issue in issues if issue.level == "error"] == []
    assert (
        "&PROP ID='SD_1_PROP', QUANTITY='CHAMBER OBSCURATION', LENGTH=1.8, "
        "ACTIVATION_OBSCURATION=3.24 /" in text
    )
    assert (
        "&PROP ID='SPR_1_PROP', QUANTITY='SPRINKLER LINK TEMPERATURE', "
        "ACTIVATION_TEMPERATURE=68, RTI=50, C_FACTOR=0, FLOW_RATE=60, "
        "PART_ID='WATER_DROPS', PARTICLE_VELOCITY=5, SPRAY_ANGLE=60,75 /" in text
    )
    assert "&SURF ID='EXTRACT_1', VOLUME_FLOW=0.5, TAU_V=1, COLOR='GRAY' /" in text
    assert "DEVC_ID='SD_1' /" in text
    assert "&SURF ID='SUPPLY_1', VOLUME_FLOW=-0.5, TAU_V=1, COLOR='BLUE' /" in text
    assert "QUANTITY='TIME', XYZ=0,1.5,0.5, SETPOINT=5 /" in text
    assert built.notes == []


def test_vents_are_snapped_and_drops_grouped() -> None:
    case = replace(
        PROTECTED,
        sprinklers=[SPRINKLER, replace(SPRINKLER, id="SPR_2", drop_diameter_um=500.0)],
        mechanical_vents=[replace(EXTRACTION, start=0.45)],
    )
    built = build_room_case(case)
    assert "&PART ID='WATER_DROPS_1', SPEC_ID='WATER VAPOR', DIAMETER=500" in built.text
    assert "PART_ID='WATER_DROPS_2'" in built.text
    assert any("vent EXTRACT_1 snapped to the grid" in note for note in built.notes)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"devices": [Device("SD_1", "TEMPERATURE", 1, 1, 1)]}, "IDs must be unique"),
        ({"detectors": [replace(DETECTOR, z=4.0)]}, "SD_1 is outside the room"),
        ({"detectors": [replace(DETECTOR, length_m=0.0)]}, "length_m must be positive"),
        ({"sprinklers": [replace(SPRINKLER, flow_rate_l_min=0.0)]}, "flow_rate_l_min"),
        (
            {"sprinklers": [replace(SPRINKLER, activation_temperature_c=20.0)]},
            "between 30 and 350",
        ),
        (
            {"sprinklers": [replace(SPRINKLER, spray_angle_min_deg=80.0)]},
            "spray angles",
        ),
        (
            {"mechanical_vents": [replace(EXTRACTION, end=5.0)]},
            "start < end must lie within 0 and 4 m",
        ),
        (
            {"mechanical_vents": [replace(EXTRACTION, activation_time_s=3.0)]},
            "not both",
        ),
        (
            {"mechanical_vents": [replace(SUPPLY, activation_time_s=-1.0)]},
            "activation_time_s must be 0 or more",
        ),
        (
            {"mechanical_vents": [replace(EXTRACTION, detector_id="NOPE")]},
            "'NOPE' is not a smoke detector",
        ),
        ({"mechanical_vents": [replace(SUPPLY, ramp_time_s=-1.0)]}, "ramp_time_s"),
        ({"mechanical_vents": [replace(SUPPLY, flow_m3_s=0.0)]}, "flow_m3_s"),
        (
            {"outdoor": True, "mechanical_vents": [SUPPLY]},
            "mechanical vents and jet fans need a room",
        ),
    ],
)
def test_invalid_protection(changes: dict[str, Any], message: str) -> None:
    case = replace(PROTECTED, **{"mechanical_vents": [], **changes})
    with pytest.raises(CaseError, match=message):
        build_room_case(case)


def test_activations_are_read(tmp_path: Path) -> None:
    assert read_activations(tmp_path, "prot") is None
    (tmp_path / "prot_devc_ctrl_log.csv").write_text(LOG, encoding="utf-8")
    log = read_activations(tmp_path, "prot")
    assert log is not None and len(log) == 4
    assert log[0] == {
        "time_s": pytest.approx(2.34661),
        "type": "DEVC",
        "id": "SD_1",
        "activated": True,
        "value": pytest.approx(3.62695),
        "unit": "%/m",
    }
    assert log[3]["activated"] is False


def test_report_lists_activations(tmp_path: Path) -> None:
    (tmp_path / "prot.fds").write_text(build_room_case(PROTECTED).text, "utf-8")
    (tmp_path / "prot_devc_ctrl_log.csv").write_text(LOG, encoding="utf-8")
    (tmp_path / "prot_hrr.csv").write_text(
        (DATA_DIR / "results" / "FM_15cm_Burner_C3H8_2cm_hrr.csv").read_text("utf-8"),
        "utf-8",
    )
    run = ReportRun(Run("prot.fds", tmp_path, "prot"), tmp_path / "prot.fds")
    text = build_report([run], "2026", "1").markdown
    assert "## Activations" in text
    assert "| prot.fds | 2.35 | DEVC | SD_1 | 3.63 %/m |" in text
    assert text.count("| SPR_1 |") == 1
