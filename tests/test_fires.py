from __future__ import annotations

import math

import pytest

from fds_mcp.fires import characteristic_diameter, find_fires, resolution_category
from fds_mcp.geometry import build_domain
from fds_mcp.parser import parse_text


def test_characteristic_diameter_of_one_megawatt() -> None:
    # rho cp T sqrt(g) = 1.204 x 1.005 x 293 x sqrt(9.81) = 1110.4 kW/m^(5/2)
    assert characteristic_diameter(1000.0) == pytest.approx(0.959, abs=1e-3)


@pytest.mark.parametrize(
    ("ratio", "label"),
    [(3.9, "below 4"), (4.0, "coarse"), (12.0, "moderate"), (16.0, "fine")],
)
def test_resolution_bands(ratio: float, label: str) -> None:
    assert label in resolution_category(ratio)


def _fires(text: str):
    records = parse_text(text)
    return find_fires(records, build_domain(records))


def test_vent_burner_with_mult_and_circle() -> None:
    (fire,) = _fires(
        "&MESH IJK=10,10,10, XB=0,1,0,1,0,1 /\n"
        "&MULT ID='row', DX=0.2, I_UPPER=1 /\n"
        "&SURF ID='F', HRRPUA=100. /\n"
        "&VENT XB=0,0.1,0,0.1,0,0, SURF_ID='F', MULT_ID='row' /\n"
        "&VENT XB=0.5,0.7,0.5,0.7,0,0, XYZ=0.6,0.6,0, RADIUS=0.1, SURF_ID='F' /\n"
    )
    assert fire.area == pytest.approx(2 * 0.01 + math.pi * 0.01)
    assert fire.hrr == pytest.approx(100 * fire.area)
    assert len(fire.objects) == 2


def test_obstruction_faces() -> None:
    fires = _fires(
        "&MESH IJK=10,10,10, XB=0,2,0,2,0,2 /\n"
        "&SURF ID='A', HRRPUA=100. /\n&SURF ID='B', HRRPUA=200. /\n&SURF ID='C', HRRPUA=300. /\n"
        "&OBST XB=0,1,0,1,0,1, SURF_ID='A' /\n"
        "&OBST XB=0,1,0,2,0,1, SURF_IDS='B','INERT','INERT' /\n"
        "&OBST XB=0,1,0,1,0,2, SURF_ID6='INERT','C','INERT','INERT','INERT','INERT' /\n"
    )
    areas = {fire.surf_id: fire.area for fire in fires}
    assert areas == {"A": 5.0, "B": 2.0, "C": 2.0}
    assert any("top and four sides" in note for note in fires[0].notes)


def test_mlrpua_with_and_without_heat_of_combustion() -> None:
    base = "&MESH IJK=10,10,10, XB=0,1,0,1,0,1 /\n&SURF ID='F', MLRPUA=0.02 /\n&VENT XB=0,0.5,0,0.5,0,0, SURF_ID='F' /\n"
    (unknown,) = _fires(base)
    assert unknown.hrr is None
    (known,) = _fires(base + "&REAC FUEL='X', HEAT_OF_COMBUSTION=40000. /\n")
    assert known.hrr == pytest.approx(0.02 * 40000 * 0.25)


def test_unused_surface_and_fire_outside() -> None:
    (unused,) = _fires(
        "&MESH IJK=10,10,10, XB=0,1,0,1,0,1 /\n&SURF ID='F', HRRPUA=100. /\n"
    )
    assert unused.hrr is None
    assert "not applied" in unused.notes[0]
    (outside,) = _fires(
        "&MESH IJK=10,10,10, XB=0,1,0,1,0,1 /\n&SURF ID='F', HRRPUA=100. /\n"
        "&VENT XB=5,6,5,6,5,5, SURF_ID='F' /\n&VENT SURF_ID='F', PBZ=0 /\n"
    )
    assert any("outside every mesh" in note for note in outside.notes)
    assert any("no XB" in note for note in outside.notes)
