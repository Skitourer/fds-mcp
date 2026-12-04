"""Variants of an input file: CHID, parameter changes, mesh refinement (pure)."""

from __future__ import annotations

import pytest

from fds_mcp.parser import parse_text
from fds_mcp.variants import Change, VariantError, make_variant

SOURCE = """\
&HEAD CHID='room', TITLE='Room fire' /
! two meshes side by side
&MESH IJK=10,10,10, XB=0,1,0,1,0,1 /
&MESH IJK=10,10,10,
      XB=1,2,0,1,0,1 /
&TIME T_END=10. /
&REAC FUEL='PROPANE' /
&SURF ID='BURNER', HRRPUA=500. /
&VENT XB=0.4,0.6,0.4,0.6,0,0, SURF_ID='BURNER' /
&VENT MB='XMAX', SURF_ID='OPEN' /
&TAIL /
"""


def _params(text: str, group: str) -> list[dict[str, object]]:
    return [dict(record.params) for record in parse_text(text) if record.group == group]


def test_new_chid_changes_and_refinement() -> None:
    variant = make_variant(
        SOURCE,
        "room_fine",
        [
            Change("SURF", "HRRPUA", 1000.0, record_id="BURNER"),
            Change("TIME", "T_END", 30.0),
            Change("VENT", "SURF_ID", "MIRROR", line=10),
        ],
        cell_size_factor=0.5,
    )
    assert _params(variant.text, "HEAD")[0]["CHID"] == "room_fine"
    assert _params(variant.text, "SURF")[0]["HRRPUA"] == 1000
    assert _params(variant.text, "VENT")[1]["SURF_ID"] == "MIRROR"
    assert [mesh["IJK"] for mesh in _params(variant.text, "MESH")] == [
        [20, 20, 20],
        [20, 20, 20],
    ]
    assert "! two meshes side by side" in variant.text
    assert variant.changes == [
        "set CHID='room_fine' in &HEAD",
        "set HRRPUA=1000 in &SURF ID 'BURNER' (line 8)",
        "set T_END=30 in &TIME (line 6)",
        "set SURF_ID='MIRROR' in &VENT (line 10)",
        "set IJK=20,20,20 in &MESH (line 3)",
        "set IJK=20,20,20 in &MESH (line 4)",
    ]
    assert (variant.cells_before, variant.cells_after) == (2000, 16000)
    assert "8 times the cells" in variant.notes[-1]
    assert "about 16 times as long" in variant.notes[-1]


def test_plain_copy_and_coarsening_with_unusual_counts() -> None:
    copy = make_variant(SOURCE, "room_copy", [], None)
    assert copy.text == SOURCE.replace("'room'", "'room_copy'")
    assert copy.notes == []
    coarse = make_variant(SOURCE.replace("10,10,10", "14,14,14"), "c", [], 2)
    assert coarse.cells_after == 2 * 7**3
    assert "7, 7, 7 cells has factors other than 2, 3 and 5" in coarse.notes[0]


def test_head_is_added_when_missing() -> None:
    text = SOURCE.replace("&HEAD CHID='room', TITLE='Room fire' /\n", "")
    variant = make_variant(text, "room_b", [], None)
    assert _params(variant.text, "HEAD") == [{"CHID": "room_b"}]


@pytest.mark.parametrize(
    ("changes", "refine", "message"),
    [
        ([Change("HEAD", "CHID", "other")], None, "comes from the variant's file"),
        ([Change("VENT", "SURF_ID", "OPEN")], None, "change 1: 2 &VENT records"),
        ([Change("SURF", "HRRPUA", 1.0, record_id="FIRE")], None, "IDs: BURNER"),
        ([Change("TIME", "T_END")] * 51, None, "at most 50"),
        ([], 0.8, "10 cells / 0.8 is 12.5"),
        ([], 3, r"work for every mesh: 0\.5, 0\.333, 0\.25, 2, 5;"),
        ([], 20, "between 0.125 and 10"),
    ],
)
def test_refused_variants(
    changes: list[Change], refine: float | None, message: str
) -> None:
    with pytest.raises(VariantError, match=message):
        make_variant(SOURCE, "variant", changes, refine)


def test_refinement_needs_meshes_with_ijk() -> None:
    with pytest.raises(VariantError, match="no &MESH record"):
        make_variant("&HEAD CHID='a' /\n&TAIL /\n", "b", [], 0.5)
    with pytest.raises(VariantError, match="no IJK of three numbers"):
        make_variant("&MESH XB=0,1,0,1,0,1 /\n", "b", [], 0.5)


def test_objects_off_the_new_grid_are_reported() -> None:
    # 4 cells per metre: 0.4 and 0.6 fall between grid lines.
    coarse = make_variant(SOURCE, "room_coarse", [], 2.5)
    assert "off the new grid: &VENT line 9;" in coarse.notes[-1]
    many = SOURCE.replace(
        "&TAIL /", "".join(f"&OBST XB=0.1,0.3,0,1,0,{i / 10} /\n" for i in range(1, 13))
    )
    assert "and 3 more" in make_variant(many, "b", [], 2.5).notes[-1]
    assert not any(
        "off the new grid" in note for note in make_variant(SOURCE, "c", [], 0.5).notes
    )


def test_objects_already_off_the_grid_are_not_reported() -> None:
    # 0.25 m cells in the source: the burner at 0.4-0.6 m is already off the grid.
    already = make_variant(SOURCE.replace("10,10,10", "4,4,4"), "d", [], 0.5)
    assert not any("off the new grid" in note for note in already.notes)


def test_a_third_and_common_divisors() -> None:
    third = make_variant(SOURCE, "third", [], 0.333)
    assert third.cells_after == 2000 * 27
    with pytest.raises(VariantError, match=r"0\.25 \(none coarser"):
        make_variant(SOURCE.replace("10,10,10", "15,15,7"), "b", [], 2)
