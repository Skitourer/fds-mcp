"""Tests of the car park features: ignition by heat flux and jet fans."""

from __future__ import annotations

from dataclasses import replace

import pytest

from fds_mcp.carpark import (
    CarParkError,
    JetFan,
    check_ignition,
    check_jet_fans,
    exposed_faces,
    ignition_lines,
    jet_fan_box,
    jet_fan_lines,
    outlet_velocity_m_s,
)
from fds_mcp.casebuilder import CaseError, RoomCase, Vehicle, build_room_case
from fds_mcp.parser import parse_text
from fds_mcp.validation import validate_records

ROOM = (20.0, 10.0, 3.0)
FAN = JetFan("JF_1", x=10.0, y=5.0, z=2.6, direction="+x", flow_m3_s=2.0, section_m=0.4)


def test_ignition_without_threshold_accepts_no_delay() -> None:
    check_ignition("vehicle 1", None, 0.0)


@pytest.mark.parametrize(
    ("flux", "delay", "message"),
    [
        (None, 10.0, "needs ignition_heat_flux_kw_m2"),
        (0.0, 0.0, "between 0 and 200"),
        (250.0, 0.0, "between 0 and 200"),
        (15.0, -1.0, "0 or more"),
    ],
)
def test_ignition_rejects_bad_values(
    flux: float | None, delay: float, message: str
) -> None:
    with pytest.raises(CarParkError, match=message):
        check_ignition("vehicle 2", flux, delay)


def test_exposed_faces_skip_walls_and_neighbours() -> None:
    against_wall = (0.0, 4.0, 2.0, 3.5, 0.0, 1.0)
    neighbour = (4.0, 8.0, 2.0, 3.5, 0.0, 1.0)
    names = [name for name, _, _ in exposed_faces(against_wall, ROOM, [neighbour])]
    assert names == ["TOP", "YMIN", "YMAX"]


def test_exposed_face_centres_and_orientation() -> None:
    faces = exposed_faces((2.0, 6.0, 2.0, 3.6, 0.0, 1.0), ROOM, [])
    assert faces[0] == ("TOP", (4.0, 2.8, 1.0), 3)
    assert faces[1] == ("XMIN", (2.0, 2.8, 0.5), -1)
    assert [ior for _, _, ior in faces] == [3, -1, 1, -2, 2]


def test_ignition_lines_without_delay() -> None:
    faces = [("TOP", (4.0, 2.8, 1.0), 3), ("XMIN", (2.0, 2.8, 0.5), -1)]
    lines, trigger = ignition_lines("VEHICLE_2", faces, 15.0, 0.0)
    assert trigger == "VEHICLE_2_IGNITION"
    assert lines[0] == (
        "&DEVC ID='VEHICLE_2_FLUX_TOP', QUANTITY='GAUGE HEAT FLUX', XYZ=4,2.8,1, "
        "IOR=3, SETPOINT=15 /"
    )
    assert lines[-1] == (
        "&CTRL ID='VEHICLE_2_IGNITION', FUNCTION_TYPE='ANY', "
        "INPUT_ID='VEHICLE_2_FLUX_TOP','VEHICLE_2_FLUX_XMIN' /"
    )


def test_ignition_lines_with_delay() -> None:
    lines, trigger = ignition_lines("VEHICLE_3", [("TOP", (1, 1, 1), 3)], 20.0, 60.0)
    assert trigger == "VEHICLE_3_IGNITION"
    assert lines[-2].startswith("&CTRL ID='VEHICLE_3_FLUX', FUNCTION_TYPE='ANY'")
    assert lines[-1] == (
        "&CTRL ID='VEHICLE_3_IGNITION', FUNCTION_TYPE='TIME_DELAY', "
        "INPUT_ID='VEHICLE_3_FLUX', DELAY=60 /"
    )


def test_jet_fan_box_follows_direction() -> None:
    assert jet_fan_box(FAN) == pytest.approx((9.0, 11.0, 4.8, 5.2, 2.4, 2.8))
    along_y = JetFan("JF_2", 10.0, 5.0, 2.6, "-y", 2.0, 0.4, length_m=3.0)
    assert jet_fan_box(along_y) == pytest.approx((9.8, 10.2, 3.5, 6.5, 2.4, 2.8))


def test_jet_fan_lines_blow_downstream() -> None:
    box = (9.0, 11.0, 4.8, 5.2, 2.4, 2.8)
    lines = jet_fan_lines(FAN, box)
    assert lines[0] == "&SURF ID='JF_1_IN', VOLUME_FLOW=2, TAU_V=1, COLOR='GRAY' /"
    assert lines[1] == "&SURF ID='JF_1_OUT', VOLUME_FLOW=-2, TAU_V=1, COLOR='BLUE' /"
    assert lines[2] == "&OBST ID='JF_1', XB=9,11,4.8,5.2,2.4,2.8, SURF_ID='INERT' /"
    assert lines[3] == "&VENT XB=9,9,4.8,5.2,2.4,2.8, SURF_ID='JF_1_IN' /"
    assert lines[4] == "&VENT XB=11,11,4.8,5.2,2.4,2.8, SURF_ID='JF_1_OUT' /"


def test_jet_fan_lines_with_start_time_and_detector() -> None:
    box = (9.8, 10.2, 3.5, 6.5, 2.4, 2.8)
    timed = JetFan("JF_2", 10.0, 5.0, 2.6, "-y", 2.0, 0.4, activation_time_s=30.0)
    lines = jet_fan_lines(timed, box)
    assert lines[3] == (
        "&DEVC ID='JF_2_START', QUANTITY='TIME', XYZ=10,5,2.8, SETPOINT=30 /"
    )
    assert lines[4] == (
        "&VENT XB=9.8,10.2,6.5,6.5,2.4,2.8, SURF_ID='JF_2_IN', DEVC_ID='JF_2_START' /"
    )
    detected = JetFan("JF_3", 10.0, 5.0, 2.6, "-x", 2.0, 0.4, detector_id="SD_1")
    assert jet_fan_lines(detected, (9.0, 11.0, 4.8, 5.2, 2.4, 2.8))[3] == (
        "&VENT XB=11,11,4.8,5.2,2.4,2.8, SURF_ID='JF_3_IN', DEVC_ID='SD_1' /"
    )


def test_outlet_velocity() -> None:
    assert outlet_velocity_m_s(FAN, (9.0, 11.0, 4.8, 5.2, 2.4, 2.8)) == pytest.approx(
        12.5
    )


def test_check_jet_fans_accepts_valid_fans() -> None:
    check_jet_fans([FAN], ROOM, set(), {"TC_1"})


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"flow_m3_s": 0.0}, "flow_m3_s must be positive"),
        ({"section_m": -1.0}, "section_m must be positive"),
        ({"ramp_time_s": -1.0}, "ramp_time_s"),
        ({"z": 3.0}, "outside the room"),
        ({"activation_time_s": 1.0, "detector_id": "SD_1"}, "not both"),
        ({"activation_time_s": -1.0}, "0 or more"),
        ({"detector_id": "SD_9"}, "not a smoke detector"),
        ({"id": "TC_1"}, "unique"),
    ],
)
def test_check_jet_fans_rejects(changes: dict[str, object], message: str) -> None:
    fan = replace(FAN, **changes)
    with pytest.raises(CarParkError, match=message):
        check_jet_fans([fan], ROOM, {"SD_1"}, {"TC_1"})


CAR_PARK = RoomCase(
    chid="spread",
    title="Car park spread",
    room=(15.0, 6.0, 3.0),
    cell_size=0.25,
    fire=None,
    fuel="PROPANE",
    soot_yield=0.1,
    co_yield=0.05,
    t_end=600.0,
    vehicles=[
        Vehicle("car_ice", 4.0, 2.75),
        Vehicle(
            "car_bev",
            8.5,
            2.75,
            battery_kwh=50.0,
            ignition_heat_flux_kw_m2=15.0,
            ignition_delay_s=30.0,
        ),
    ],
    jet_fans=[JetFan("JF_1", 2.0, 5.0, 2.5, "+x", 2.0, 0.5, activation_time_s=30.0)],
)


def _records(text: str, group: str) -> list[dict[str, object]]:
    return [dict(record.params) for record in parse_text(text) if record.group == group]


def test_build_spread_and_jet_fan_case_is_valid() -> None:
    built = build_room_case(CAR_PARK)
    records = parse_text(built.text)
    assert [i for i in validate_records(records) if i.level == "error"] == []
    controls = _records(built.text, "CTRL")
    assert [item["ID"] for item in controls] == ["VEHICLE_2_FLUX", "VEHICLE_2_IGNITION"]
    assert controls[1]["DELAY"] == 30.0
    devices = [item["ID"] for item in _records(built.text, "DEVC")]
    # Vehicle 2's faces are all open: 0.5 m from vehicle 1, away from the walls.
    assert [name for name in devices if str(name).startswith("VEHICLE_2_FLUX")] == [
        f"VEHICLE_2_FLUX_{face}" for face in ("TOP", "XMIN", "XMAX", "YMIN", "YMAX")
    ]
    vents = [item for item in _records(built.text, "VENT") if "CTRL_ID" in item]
    assert {item["SURF_ID"] for item in vents} == {"VEHICLE_2", "VEHICLE_2_HF"}
    assert len(vents) == 5
    ramp = [item for item in _records(built.text, "RAMP") if item["ID"] == "VEHICLE_2"]
    assert ramp[0]["T"] == 0.0  # starts at the ignition control's activation
    obstructions = {item["ID"]: item for item in _records(built.text, "OBST")}
    assert obstructions["VEHICLE_2"]["SURF_ID"] == "INERT"
    assert obstructions["JF_1"]["XB"] == [1.0, 3.0, 4.75, 5.25, 2.25, 2.75]
    assert not any("snapped" in note for note in built.notes)


def test_jet_fan_snapping_keeps_flow() -> None:
    fan = JetFan("JF_1", 2.0, 5.0, 2.5, "+x", 2.0, 0.4)
    built = build_room_case(replace(CAR_PARK, jet_fans=[fan]))
    note = next(note for note in built.notes if "JF_1" in note)
    assert "0.5 x 0.5 m" in note and "outlet velocity 8 m/s" in note


def test_vehicle_against_wall_measures_open_faces_only() -> None:
    against = Vehicle("car_ice", 13.0, 0.75, ignition_heat_flux_kw_m2=15.0)
    built = build_room_case(replace(CAR_PARK, vehicles=[CAR_PARK.vehicles[0], against]))
    devices = [str(item["ID"]) for item in _records(built.text, "DEVC")]
    assert [name for name in devices if "FLUX" in name] == [
        "VEHICLE_2_FLUX_TOP",
        "VEHICLE_2_FLUX_XMIN",
        "VEHICLE_2_FLUX_YMAX",
    ]
    assert "VEHICLE_2_IGNITION" in built.text


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        (
            {"vehicles": [Vehicle("car_ice", 4.0, 2.75, ignition_heat_flux_kw_m2=15)]},
            "nothing ignites first",
        ),
        (
            {
                "vehicles": [
                    Vehicle("car_ice", 4.0, 2.75),
                    Vehicle(
                        "car_ice",
                        8.5,
                        2.75,
                        ignition_time_s=10.0,
                        ignition_heat_flux_kw_m2=15.0,
                    ),
                ]
            },
            "not both",
        ),
        (
            {"vehicles": [Vehicle("car_ice", 4.0, 2.75, ignition_delay_s=5.0)]},
            "needs ignition_heat_flux_kw_m2",
        ),
        (
            {"jet_fans": [JetFan("JF_1", 0.8, 5.0, 2.5, "+x", 2.0, 0.5)]},
            "does not fit",
        ),
        (
            {"jet_fans": [JetFan("JF_1", 4.0, 2.75, 0.8, "+y", 2.0, 0.5)]},
            "overlaps VEHICLE_1",
        ),
        (
            {"jet_fans": [JetFan("JF_1", 2.0, 5.0, 2.5, "+x", 0.0, 0.5)]},
            "flow_m3_s must be positive",
        ),
        ({"outdoor": True}, "need a room"),
    ],
)
def test_build_rejects(changes: dict[str, object], message: str) -> None:
    with pytest.raises(CaseError, match=message):
        build_room_case(replace(CAR_PARK, **changes))
