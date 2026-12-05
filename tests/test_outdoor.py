"""Open-air domains: wind record, open boundaries and domain size check."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any

import pytest

from fds_mcp.casebuilder import CaseError, Fire, Opening, RoomCase, build_room_case
from fds_mcp.outdoor import (
    DomainMargins,
    FireSource,
    Wind,
    blow_vector,
    boundary_lines,
    check_domain,
    flame_height,
    side_roles,
    wind_line,
)
from fds_mcp.parser import parse_text
from fds_mcp.validation import validate_records

OPEN_AIR = RoomCase(
    chid="yard",
    title="Open-air fire",
    room=(20.0, 12.0, 8.0),
    cell_size=0.5,
    fire=Fire(x=5.0, y=6.0, side=1.0, hrr_kw=1000.0),
    fuel="PROPANE",
    soot_yield=0.024,
    co_yield=0.005,
    t_end=30.0,
    outdoor=True,
    wind=Wind(speed_m_s=3.0),
)


def test_wind_record_follows_fds_conventions() -> None:
    assert wind_line(Wind(3.0)) == "&WIND SPEED=3, DIRECTION=270 /"
    assert (
        wind_line(Wind(4.0, 180.0, "atmospheric", 2.0, 0.1, -50.0))
        == "&WIND SPEED=4, DIRECTION=180, L=-50, Z_0=0.1, Z_REF=2 /"
    )
    # FDS: U0 = -SPEED sin(DIRECTION), V0 = -SPEED cos(DIRECTION).
    assert blow_vector(Wind(1.0, 270.0)) == pytest.approx((1.0, 0.0))
    assert blow_vector(Wind(1.0, 180.0)) == pytest.approx((0.0, 1.0))
    assert len(boundary_lines()) == 5


def test_flame_height_is_heskestad_at_least_the_diameter() -> None:
    # 1000 kW on 1 m2: 0.235 x 1000^0.4 - 1.02 x 1.128 = 2.57 m.
    assert flame_height(1000.0, 1.0) == pytest.approx(2.5736, abs=1e-3)
    assert flame_height(10.0, 100.0) == pytest.approx(math.sqrt(400 / math.pi))


def test_side_roles() -> None:
    margins = DomainMargins()
    assert set(side_roles(None, margins).values()) == {"lateral"}
    assert side_roles(Wind(1.0, 270.0), margins) == {
        "x_min": "upwind",
        "x_max": "downwind",
        "y_min": "lateral",
        "y_max": "lateral",
    }
    diagonal = side_roles(Wind(1.0, 225.0), margins)
    assert diagonal["x_max"] == diagonal["y_max"] == "downwind"
    assert diagonal["x_min"] == diagonal["y_min"] == "upwind"


def test_domain_check_suggests_a_larger_domain() -> None:
    source = FireSource("BURNER", (4.5, 5.5, 5.5, 6.5), 1000.0)
    check: dict[str, Any] = check_domain(
        (20.0, 12.0, 8.0), [source], Wind(3.0), DomainMargins()
    )
    height = flame_height(1000.0, 1.0)
    sides = {item["side"]: item for item in check["sides"]}
    assert sides["x_max"]["role"] == "downwind"
    assert sides["x_max"]["needed_m"] == pytest.approx(5 * height, abs=0.01)
    assert check["large_enough"] is True
    small = check_domain((10.0, 12.0, 6.0), [source], Wind(3.0), DomainMargins())
    # Downwind: 4.5 m available, 12.87 m needed; height 7.72 m needed.
    assert small["large_enough"] is False
    assert small["suggested_room"] == [18.4, 12.0, 7.8]
    assert small["suggested_shift"] == [0.0, 0.0]
    assert "suggested room [18.4, 12, 7.8] m" in str(small["message"])
    relaxed = check_domain(
        (10.0, 12.0, 6.0), [source], Wind(3.0), DomainMargins(downwind=1, height=2)
    )
    assert relaxed["large_enough"] is True


def test_outdoor_case_is_valid_and_open() -> None:
    built = build_room_case(OPEN_AIR)
    records = parse_text(built.text)
    assert [
        issue for issue in validate_records(records) if issue.level == "error"
    ] == []
    vents = [record.params for record in records if record.group == "VENT"]
    assert {str(vent.get("DB")) for vent in vents if "DB" in vent} == {
        "XMIN",
        "XMAX",
        "YMIN",
        "YMAX",
        "ZMAX",
    }
    assert "&WIND SPEED=3, DIRECTION=270 /" in built.text
    assert built.domain_check is not None and built.domain_check["large_enough"]
    assert not any("domain is small" in note for note in built.notes)


def test_small_outdoor_domain_is_noted() -> None:
    built = build_room_case(replace(OPEN_AIR, room=(10.0, 12.0, 6.0)))
    assert any("domain is small" in note for note in built.notes)
    calm = build_room_case(replace(OPEN_AIR, wind=None))
    assert "&WIND" not in calm.text
    assert calm.domain_check is not None


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"outdoor": False}, "wind needs outdoor true"),
        (
            {"openings": [Opening("x_max", 1.0, 2.0, 0.0, 2.0)]},
            "remove openings",
        ),
        ({"wind": Wind(0.0)}, "speed_m_s must be between 0 and 50"),
        ({"wind": Wind(3.0, 360.0)}, "direction_deg must be from 0 to 360"),
        (
            {"wind": Wind(3.0, profile="atmospheric", obukhov_length_m=0.0)},
            "obukhov_length_m must be non-zero",
        ),
        (
            {"wind": Wind(3.0, profile="atmospheric", roughness_m=0.0)},
            "roughness_m must be between",
        ),
        (
            {"wind": Wind(3.0, profile="atmospheric", reference_height_m=-1.0)},
            "reference_height_m must be positive",
        ),
        ({"margins": DomainMargins(downwind=-1.0)}, "0 or more flame heights"),
        ({"margins": DomainMargins(downwind_angle_deg=90.0)}, "between 0 and 90"),
    ],
)
def test_invalid_outdoor_cases(changes: dict[str, Any], message: str) -> None:
    with pytest.raises(CaseError, match=message):
        build_room_case(replace(OPEN_AIR, **changes))
