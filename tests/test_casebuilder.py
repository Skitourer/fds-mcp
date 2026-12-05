"""Room fire input files built from a structured description (pure)."""

from __future__ import annotations

import math
from dataclasses import replace

import pytest

from fds_mcp.casebuilder import (
    CaseError,
    Device,
    Fire,
    Opening,
    RoomCase,
    Slice,
    build_room_case,
    smooth_count,
)
from fds_mcp.hrrcheck import prescribed_hrr
from fds_mcp.parser import parse_text
from fds_mcp.validation import validate_records

ROOM = RoomCase(
    chid="office",
    title="Office fire",
    room=(4.0, 3.0, 2.5),
    cell_size=0.1,
    fire=Fire(x=2.0, y=1.5, side=0.6, hrr_kw=500.0, growth="fast"),
    fuel="POLYURETHANE",
    soot_yield=0.1,
    co_yield=0.04,
    t_end=300.0,
    openings=[Opening("x_max", 1.0, 1.9, 0.0, 2.0)],
    devices=[Device("T_head", "TEMPERATURE", 1.0, 1.0, 1.8)],
    slices=[Slice("VISIBILITY", "z", 1.8)],
)


def _records(text: str, group: str) -> list[dict[str, object]]:
    return [dict(record.params) for record in parse_text(text) if record.group == group]


def test_smooth_counts_have_only_factors_2_3_5() -> None:
    assert [smooth_count(value) for value in (0.2, 7, 11, 13, 14, 40, 97)] == [
        1,
        6,
        10,
        12,
        15,
        40,
        96,
    ]


def test_room_case_is_valid_and_consistent() -> None:
    built = build_room_case(ROOM)
    records = parse_text(built.text)
    issues = validate_records(records)
    assert [issue for issue in issues if issue.level == "error"] == []
    assert built.cells == (40, 30, 25)
    assert _records(built.text, "MESH") == [
        {"IJK": [40, 30, 25], "XB": [0, 4, 0, 3, 0, 2.5]}
    ]
    assert built.burner == pytest.approx((1.7, 2.3, 1.2, 1.8))
    assert built.hrrpua == pytest.approx(500 / 0.36)
    # Fast t² growth reaches 500 kW after sqrt(500 / 0.0469) s.
    assert built.growth_time_s == pytest.approx(math.sqrt(500 / 0.0469))
    surface = _records(built.text, "SURF")[0]
    assert surface["TAU_Q"] == pytest.approx(-math.sqrt(500 / 0.0469), rel=1e-5)
    assert prescribed_hrr(records).peak_kw == pytest.approx(500.0, rel=1e-4)
    assert _records(built.text, "VENT")[1] == {
        "XB": [4, 4, 1, 1.9, 0, 2],
        "SURF_ID": "OPEN",
    }
    assert _records(built.text, "SPEC") == [
        {"ID": "POLYURETHANE", "FORMULA": "C6.3H7.1N1.0O2.1"}
    ]
    assert _records(built.text, "REAC")[0]["HEAT_OF_COMBUSTION"] == 22700
    assert _records(built.text, "DEVC")[0]["ID"] == "T_head"
    assert _records(built.text, "SLCF")[0] == {"PBZ": 1.8, "QUANTITY": "VISIBILITY"}
    assert built.notes == []


def test_meshes_split_along_x_and_burner_snapped() -> None:
    built = build_room_case(
        replace(
            ROOM,
            meshes=4,
            cell_size=0.15,
            fire=Fire(x=0.1, y=2.9, side=0.4, hrr_kw=300.0),
            fuel="PROPANE",
            openings=[Opening("y_min", 0.5, 1.5, 0.0, 2.0)],
        )
    )
    meshes = _records(built.text, "MESH")
    assert len(meshes) == 4
    assert meshes[1]["XB"] == [1, 2, 0, 3, 0, 2.5]
    assert built.cells[0] % 4 == 0
    assert built.burner is not None
    low_x, _, _, high_y = built.burner
    assert low_x == 0 and high_y == pytest.approx(3.0)
    assert (
        "snapped to the grid: 0.3333 x 0.45 m centred on (0.1667, 2.775)"
        in built.notes[0]
    )
    assert "TAU_Q" not in _records(built.text, "SURF")[0]
    assert _records(built.text, "SPEC") == []
    # 16 cells over 2.5 m: the top of the door moves from 2 m to 13 cells.
    assert _records(built.text, "VENT")[1]["XB"] == [0.5, 1.5, 0, 0, 0, 2.0312]
    assert built.notes[1] == (
        "opening in y_min snapped to the grid: 0.5 to 1.5 m along the wall, 0 to "
        "2.0312 m high (FDS moves faces to the nearest grid line)."
    )


def test_narrow_opening_keeps_one_cell() -> None:
    built = build_room_case(replace(ROOM, openings=[Opening("y_max", 1.0, 1.02, 0, 2)]))
    assert _records(built.text, "VENT")[1]["XB"] == [1, 1.1, 3, 3, 0, 2]
    assert "1 to 1.1 m along the wall" in built.notes[0]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"room": (4.0, 0.0, 2.5)}, "must be positive"),
        ({"cell_size": 3.0}, "larger than the room"),
        ({"meshes": 0}, "meshes must be between"),
        ({"soot_yield": 1.5}, "soot_yield must be between 0 and 1"),
        ({"fire": Fire(5.0, 1.0, 0.5, 100.0)}, "fire centre must be inside"),
        ({"openings": [Opening("y_max", 3.0, 5.0, 0, 2)]}, "within 0 and 4.0 m along"),
        ({"openings": [Opening("x_min", 0.5, 1.0, 1.0, 3.0)]}, "within 0 and 2.5 m"),
        ({"devices": [Device("D", "VELOCITY", 1, 1, 3)]}, "device D is outside"),
        (
            {"devices": [Device("D", "VELOCITY", 1, 1, 1)] * 2},
            "device IDs must be unique",
        ),
        ({"slices": [Slice("TEMPERATURE", "y", 4.0)]}, "slice y = 4.0 m is outside"),
        ({"devices": [Device("D", "VELOCITY", 1, 1, 1)] * 101}, "at most 100"),
        ({"cell_size": 0.005}, "cells, more than 20000000"),
    ],
)
def test_inconsistent_descriptions_are_refused(
    change: dict[str, object], message: str
) -> None:
    with pytest.raises(CaseError, match=message):
        build_room_case(replace(ROOM, **change))  # type: ignore[arg-type]
