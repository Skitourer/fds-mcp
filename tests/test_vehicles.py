"""Vehicle design fires: curve, energy and HF from batteries (pure)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from fds_mcp import vehicles
from fds_mcp.casebuilder import (
    CaseError,
    Device,
    Fire,
    RoomCase,
    Slice,
    Vehicle,
    build_room_case,
)
from fds_mcp.hrrcheck import prescribed_hrr
from fds_mcp.parser import parse_text
from fds_mcp.validation import validate_records

CAR_PARK = RoomCase(
    chid="car_park",
    title="Car park",
    room=(12.0, 8.0, 3.0),
    cell_size=0.25,
    fire=None,
    fuel="PROPANE",
    soot_yield=0.1,
    co_yield=0.05,
    t_end=4800.0,
    vehicles=[
        Vehicle("car_bev", 4.0, 4.0, battery_kwh=50.0),
        Vehicle("car_ice", 8.5, 4.0, ignition_time_s=720.0),
    ],
    devices=[Device("HF_1", "HYDROGEN FLUORIDE", 6.0, 4.0, 2.5)],
    slices=[Slice("HYDROGEN FLUORIDE", "z", 1.8)],
)


def _records(text: str, group: str) -> list[dict[str, object]]:
    return [dict(record.params) for record in parse_text(text) if record.group == group]


def test_reference_curve_energy() -> None:
    # Trapezoids of the BRANZ SR 255 ramp: 1190.4 s at the peak, 9.52 GJ at 8 MW.
    assert vehicles.curve_integral_s() == pytest.approx(1190.4)
    assert vehicles.total_energy_mj(8000) == pytest.approx(9523.2)
    assert vehicles.curve_duration_s() == 4080
    assert vehicles.hf_mass_kg(50, 20) == pytest.approx(1.0)


def test_vehicle_hf_adds_body_and_battery() -> None:
    # INERIS 2012 Table 1: the defaults cover both electric cars (1.54 and 1.47 kg)
    # and both Diesel cars (0.62 and 0.81 kg).
    default = vehicles.DEFAULT_HF_MG_PER_WH
    body = vehicles.DEFAULT_BODY_HF_KG
    assert vehicles.vehicle_hf_kg(body, 16.5, default) == pytest.approx(1.79)
    assert vehicles.vehicle_hf_kg(body, 23.5, default) == pytest.approx(2.21)
    assert vehicles.vehicle_hf_kg(body, None, default) == pytest.approx(0.8)
    assert vehicles.vehicle_hf_kg(0.0, None, default) == 0.0


def test_vehicle_case_is_valid_and_burns_as_the_curve() -> None:
    built = build_room_case(CAR_PARK)
    records = parse_text(built.text)
    assert [i for i in validate_records(records) if i.level == "error"] == []
    first, second = built.vehicles
    assert first.box == (2.0, 6.0, 3.25, 4.75, 0.0, 1.0)
    assert first.hrrpua == pytest.approx(8000 / 6)
    # 0.8 kg from the body + 50 kWh x 60 mg/Wh from the battery.
    assert first.hf_kg == pytest.approx(3.8)
    # HF from the sides (2 x (4 + 1.5) x 1 m = 11 m2) over the curve integral.
    assert first.hf_mass_flux == pytest.approx(3.8 / (11 * 1190.4))
    assert second.hf_kg == pytest.approx(0.8)
    prescribed = prescribed_hrr(records)
    # At 1800 s: car 1 on its plateau, car 2 (ignited at 720 s) 1080 s into its
    # curve, a third of the way from 0.1625 to 0.675.
    assert prescribed.at(1800) == pytest.approx(8000 + 8000 / 3, rel=1e-3)
    assert prescribed.at(600) == pytest.approx(8000 * 0.1625, rel=1e-3)
    assert _records(built.text, "SPEC") == [{"ID": "HYDROGEN FLUORIDE"}]
    obstacles = _records(built.text, "OBST")
    assert obstacles[0]["SURF_IDS"] == ["VEHICLE_1", "VEHICLE_1_HF", "INERT"]
    assert obstacles[1]["SURF_IDS"] == ["VEHICLE_2", "VEHICLE_2_HF", "INERT"]
    ramps = [r for r in _records(built.text, "RAMP") if r["ID"] == "VEHICLE_2"]
    assert (ramps[0]["T"], ramps[-1]["T"]) == (720, 4800)
    devices = _records(built.text, "DEVC")
    assert devices[0]["QUANTITY"] == "VOLUME FRACTION"
    assert devices[0]["SPEC_ID"] == "HYDROGEN FLUORIDE"
    assert _records(built.text, "SLCF")[0]["SPEC_ID"] == "HYDROGEN FLUORIDE"
    assert built.burner is None and built.notes == []


def test_vehicles_along_y_snapped_with_a_fire_and_short_run() -> None:
    case = replace(
        CAR_PARK,
        cell_size=0.4,
        t_end=600.0,
        fire=Fire(x=10.0, y=1.0, side=0.8, hrr_kw=500.0),
        vehicles=[
            Vehicle(
                "car_ice", 3.0, 4.0, orientation="y", peak_hrr_kw=4000, body_hf_kg=0
            )
        ],
        devices=[],
        slices=[],
    )
    built = build_room_case(case)
    (vehicle,) = built.vehicles
    width_x, width_y = vehicle.box[1] - vehicle.box[0], vehicle.box[3] - vehicle.box[2]
    assert width_y > width_x
    assert vehicle.hrrpua == pytest.approx(4000 / (width_x * width_y))
    assert any("snapped to the grid" in note for note in built.notes)
    assert any("stops before the end of its fire curve" in note for note in built.notes)
    assert vehicle.hf_kg is None
    assert _records(built.text, "SPEC") == []
    assert _records(built.text, "OBST")[0]["SURF_IDS"] == [
        "VEHICLE_1",
        "INERT",
        "INERT",
    ]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"vehicles": []}, "give a fire, vehicles, or both"),
        ({"vehicles": [Vehicle("car_bev", 4.0, 4.0)]}, "needs battery_kwh"),
        (
            {"vehicles": [Vehicle("car_ice", 4.0, 4.0, battery_kwh=40.0)]},
            "battery_kwh is for kind car_bev",
        ),
        (
            {"vehicles": [Vehicle("car_bev", 4, 4, battery_kwh=50, hf_mg_per_wh=500)]},
            "hf_mg_per_wh must be between",
        ),
        (
            {"vehicles": [Vehicle("car_ice", 4.0, 4.0, body_hf_kg=-0.1)]},
            "body_hf_kg must be between",
        ),
        (
            {"vehicles": [Vehicle("car_ice", 4.0, 4.0, peak_hrr_kw=0)]},
            "peak_hrr_kw must be",
        ),
        (
            {"vehicles": [Vehicle("car_ice", 4.0, 4.0, ignition_time_s=-1)]},
            "ignition_time_s must be",
        ),
        ({"vehicles": [Vehicle("car_ice", 1.0, 4.0)]}, "does not fit in the room"),
        (
            {"vehicles": [Vehicle("car_ice", 4, 4), Vehicle("car_ice", 5, 4)]},
            "vehicle 2 overlaps vehicle 1",
        ),
        (
            {
                "fire": Fire(x=4.0, y=4.0, side=0.5, hrr_kw=100.0),
                "vehicles": [Vehicle("car_ice", 4.0, 4.0)],
            },
            "vehicle 1 overlaps the fire",
        ),
    ],
)
def test_inconsistent_vehicles_are_refused(
    change: dict[str, object], message: str
) -> None:
    with pytest.raises(CaseError, match=message):
        build_room_case(replace(CAR_PARK, **change))  # type: ignore[arg-type]
