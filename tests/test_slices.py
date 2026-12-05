from __future__ import annotations

import math
import shutil
import struct
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from fds_mcp.slices import (
    SliceError,
    list_slices,
    parse_smv,
    read_plane,
    read_slice,
    read_slice_point,
    slice_location,
)

from .conftest import SLICES_DIR

# Values checked against fdsreader 1.14.0 on the same files (minimum, maximum and mean
# of every output time, point counts and times).
TIMES = [0.0, 0.178511, 0.357022, 0.535533, 0.626352, 0.742121, 0.841053, 0.921207, 1.0]


def _copy_case(tmp_path: Path) -> Path:
    for path in SLICES_DIR.iterdir():
        shutil.copy(path, tmp_path / path.name)
    return tmp_path


def test_list_groups_meshes_and_locates_planes() -> None:
    slices: Any = list_slices(SLICES_DIR, "slices")["slices"]
    assert [
        (
            item["quantity"],
            item["location"],
            item["meshes"],
            item["id"],
            item["cell_centered"],
        )
        for item in slices
    ] == [
        ("TEMPERATURE", "y = 0.4 m", 2, None, False),
        # Cell-centred: PBZ=0.6 selects cell 7, whose centre is at z = 0.65 m
        # (Source/read.f90, READ_SLCF).
        ("TEMPERATURE", "z = 0.65 m", 2, None, True),
        ("W-VELOCITY", "x = 0.5 m", 1, "door", False),
    ]


def test_node_slice_over_two_meshes() -> None:
    report: Any = read_slice(SLICES_DIR, "slices", 1)
    assert report["points_per_time"] == 198
    assert [row[0] for row in report["series"]] == pytest.approx(TIMES)
    assert report["max"]["value"] == pytest.approx(515.51904296875)
    assert report["max"]["time"] == pytest.approx(0.742121)
    assert report["max"]["location"] == [1.0, 0.4, 0.0]
    last = report["last_time"]
    assert (last["min"], last["max"]) == pytest.approx(
        (20.000812530517578, 471.0810852050781)
    )
    assert last["mean"] == pytest.approx(71.5118408203125)


def test_cell_centred_slice_skips_the_first_layer() -> None:
    report: Any = read_slice(SLICES_DIR, "slices", 2)
    assert report["points_per_time"] == 160
    assert report["last_time"]["mean"] == pytest.approx(20.0203800201416)
    assert report["max"]["location"] == [0.85, 0.35, 0.65]


def test_time_window_and_downsampling() -> None:
    report: Any = read_slice(
        SLICES_DIR, "slices", 3, t_start=0.3, t_end=0.9, max_times=3
    )
    assert report["times_in_window"] == 5
    times = [row[0] for row in report["series"]]
    assert len(times) == 3
    assert times == pytest.approx([0.357022, 0.626352, 0.841053])
    empty: Any = read_slice(SLICES_DIR, "slices", 3, t_start=5)
    assert empty["series"] == []
    assert empty["max"] == {"value": None, "time": None, "location": None}
    assert empty["last_time"] is None


def test_partial_last_frame_is_ignored(tmp_path: Path) -> None:
    folder = _copy_case(tmp_path)
    path = folder / "slices_1_3.sf"
    path.write_bytes(path.read_bytes()[:-10])
    report: Any = read_slice(folder, "slices", 3)
    assert report["times_in_window"] == len(TIMES) - 1


def test_errors(tmp_path: Path) -> None:
    with pytest.raises(SliceError, match="directory not found"):
        list_slices(tmp_path / "absent", "slices")
    with pytest.raises(SliceError, match=r"no slices\.smv"):
        list_slices(tmp_path, "slices")
    with pytest.raises(SliceError, match="slice 0 does not exist"):
        read_slice(SLICES_DIR, "slices", 0)
    folder = _copy_case(tmp_path)
    (folder / "slices_2_1.sf").unlink()
    with pytest.raises(
        SliceError, match=r"slices_2_1\.sf listed in the \.smv file is missing"
    ):
        read_slice(folder, "slices", 1)


def test_unsupported_or_inconsistent_files(tmp_path: Path) -> None:
    folder = _copy_case(tmp_path)
    path = folder / "slices_1_3.sf"
    data = bytearray(path.read_bytes())
    data[0:4] = struct.pack(">i", 30)
    path.write_bytes(bytes(data))
    with pytest.raises(SliceError, match="only little-endian"):
        read_slice(folder, "slices", 3)
    path.write_bytes((SLICES_DIR / "slices_1_1.sf").read_bytes())
    with pytest.raises(SliceError, match="index bounds differ"):
        read_slice(folder, "slices", 3)


def test_smv_entries_and_mesh_references(tmp_path: Path) -> None:
    index = parse_smv(SLICES_DIR / "slices.smv")
    assert len(index.coordinates) == 2
    assert index.coordinates[1][0][0] == 1.0
    folder = _copy_case(tmp_path)
    smv = folder / "slices.smv"
    smv.write_text(smv.read_text().replace("SLCF     2 #", "SLCF     5 #"))
    with pytest.raises(SliceError, match="refers to mesh 5"):
        list_slices(folder, "slices")
    smv.write_text("SLCF     1 # STRUCTURED &  0  1\n")
    with pytest.raises(SliceError, match="unreadable slice entry"):
        list_slices(folder, "slices")


def test_case_without_slices(tmp_path: Path) -> None:
    (tmp_path / "plain.smv").write_text("CHID\n plain\n")
    report: Any = list_slices(tmp_path, "plain")
    assert report["slices"] == []
    assert "No structured slice" in report["note"]


def test_slice_files_outside_the_folder_are_refused(
    tmp_path: Path, symlink: Callable[[Path, Path], None]
) -> None:
    folder = (
        _copy_case(tmp_path / "case")
        if (tmp_path / "case").mkdir() is None
        else tmp_path
    )
    outside = tmp_path / "outside.sf"
    shutil.copy(SLICES_DIR / "slices_1_3.sf", outside)
    smv = folder / "slices.smv"
    smv.write_text(smv.read_text().replace(" slices_1_3.sf", " ../outside.sf"))
    with pytest.raises(SliceError, match="missing from the results folder"):
        read_slice(folder, "slices", 3)
    (folder / "slices_1_3.sf").unlink()
    symlink(folder / "slices_1_3.sf", outside)
    smv.write_text(smv.read_text().replace(" ../outside.sf", " slices_1_3.sf"))
    with pytest.raises(SliceError, match="missing from the results folder"):
        read_slice(folder, "slices", 3)


def test_three_dimensional_slice_location() -> None:
    index = parse_smv(SLICES_DIR / "slices.smv")
    volume = replace(index.slices[0], bounds=(0, 10, 0, 8, 0, 8))
    assert slice_location(volume, index) == "volume"


def test_value_at_a_point_matches_the_plane_extreme() -> None:
    plane: Any = read_slice(SLICES_DIR, "slices", 2)
    report: Any = read_slice_point(SLICES_DIR, "slices", 2, [0.85, 0.35, 0.65])
    assert report["used_point"] == [0.85, 0.35, 0.65]
    assert report["distance_m"] == pytest.approx(0.0)
    assert report["mesh"] == 1
    assert report["statistics"]["max"] == pytest.approx(plane["max"]["value"])
    assert report["statistics"]["time_of_max"] == pytest.approx(plane["max"]["time"])
    assert [row[0] for row in report["points"]] == pytest.approx(TIMES)
    assert "note" not in report


def test_point_snaps_to_the_nearest_slice_point_and_onto_the_plane() -> None:
    report: Any = read_slice_point(
        SLICES_DIR, "slices", 2, [1.32, 0.31, 0.2], max_times=3
    )
    # Second mesh (x from 1 to 2), cell centres every 0.1 m; z projected onto 0.65.
    assert report["mesh"] == 2
    assert report["used_point"] == [1.35, 0.35, 0.65]
    assert report["distance_m"] == pytest.approx(math.hypot(0.03, 0.04))
    assert "projected onto the plane z = 0.65 m" in report["note"]
    assert len(report["points"]) == 3
    assert report["points"][-1][0] == pytest.approx(1.0)


def test_threshold_at_a_point() -> None:
    report: Any = read_slice_point(
        SLICES_DIR, "slices", 2, [0.85, 0.35, 0.65], threshold=20.5
    )
    crossing = report["threshold"]
    assert crossing["crossing"] == "above"
    assert 0.0 < crossing["first_crossing_s"] <= 1.0
    never: Any = read_slice_point(
        SLICES_DIR, "slices", 2, [0.85, 0.35, 0.65], threshold=1e6
    )
    assert never["threshold"]["first_crossing_s"] is None


def test_point_outside_the_slice() -> None:
    with pytest.raises(SliceError, match=r"outside slice 2 .*y from 0\.05 to 0\.75"):
        read_slice_point(SLICES_DIR, "slices", 2, [0.5, 3.0, 0.65])
    with pytest.raises(SliceError, match="three finite numbers"):
        read_slice_point(SLICES_DIR, "slices", 2, [0.5, 0.3])
    with pytest.raises(SliceError, match="slice 9 does not exist"):
        read_slice_point(SLICES_DIR, "slices", 9, [0.5, 0.3, 0.65])


def test_point_with_an_empty_window_or_an_invalid_threshold() -> None:
    empty: Any = read_slice_point(
        SLICES_DIR, "slices", 2, [0.85, 0.35, 0.65], t_start=50.0
    )
    assert empty["statistics"] is None and empty["points"] == []
    with pytest.raises(SliceError, match="threshold must be a finite number"):
        read_slice_point(
            SLICES_DIR, "slices", 2, [0.85, 0.35, 0.65], threshold=math.nan
        )


def _plane_values(plane: Any) -> list[tuple[float, float, float]]:
    return [
        (column, row, value)
        for grid in plane.grids
        for row, line in zip(grid.rows, grid.values, strict=True)
        for column, value in zip(grid.columns, line, strict=True)
    ]


def test_plane_at_the_nearest_output_time() -> None:
    plane = read_plane(SLICES_DIR, "slices", 1, time=0.75)
    assert plane.time == pytest.approx(0.742121)
    assert plane.axes == ("x", "z")
    values = _plane_values(plane)
    assert len(values) == 198
    # The overall maximum of fds_read_slice: 515.5 at x = 1.0, z = 0.0.
    column, row, value = max(values, key=lambda item: item[2])
    assert (column, row, value) == pytest.approx((1.0, 0.0, 515.51904296875))


def test_cell_centred_plane_at_the_last_time() -> None:
    plane = read_plane(SLICES_DIR, "slices", 2)
    assert plane.time == pytest.approx(1.0)
    assert plane.axes == ("x", "y")
    first = plane.grids[0]
    assert first.columns[0] == pytest.approx(0.05)
    assert first.rows == pytest.approx([0.05 + 0.1 * row for row in range(8)])
    values = [value for _, _, value in _plane_values(plane)]
    assert len(values) == 160
    assert math.fsum(values) / len(values) == pytest.approx(20.0203800201416)


def test_plane_errors(tmp_path: Path) -> None:
    with pytest.raises(SliceError, match="slice 9 does not exist"):
        read_plane(SLICES_DIR, "slices", 9)
    folder = _copy_case(tmp_path)
    smv = folder / "slices.smv"
    smv.write_text(
        smv.read_text(encoding="utf-8").replace(
            "     0    10     4     4     0     8 !",
            "     0    10     0     8     0     8 !",
        ),
        encoding="utf-8",
    )
    with pytest.raises(SliceError, match="volume"):
        read_plane(folder, "slices", 1)
    for path in folder.glob("slices_2_*.sf"):
        with path.open("r+b") as stream:
            stream.truncate(3 * (30 + 8) + 24 + 8)
    with pytest.raises(SliceError, match="no output time yet"):
        read_plane(folder, "slices", 2)
