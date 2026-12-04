from __future__ import annotations

import math
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from fds_mcp.results import (
    MAX_CROSSING_COLUMNS,
    Crossing,
    ResultsError,
    first_crossing,
    read_fds_csv,
    read_results,
    result_files,
)

from .conftest import RESULTS_DIR

FM_CHID = "FM_15cm_Burner_C3H8_2cm"


def _files(report: dict[str, object]) -> list[Any]:
    files: Any = report["files"]
    return files


def test_real_hrr_and_devc_files() -> None:
    report = read_results(RESULTS_DIR, FM_CHID)
    hrr, devc = _files(report)
    assert (hrr["kind"], devc["kind"]) == ("hrr", "devc")
    assert hrr["row_count"] == 66
    assert hrr["time_range_s"] == [0.0, 65.0]
    columns: Any = hrr["columns"]
    first = columns[0]
    assert first["name"] == "HRR"
    assert first["unit"] == "kW"
    assert first["max"] == pytest.approx(9.1679269)
    assert first["time_of_max"] == pytest.approx(6.0008502)
    preview: Any = hrr["preview"]
    assert preview["columns"][:2] == ["Time", "HRR"]
    assert len(preview["first_rows"]) == 5
    assert len(preview["first_rows"][0]) == 9


def test_column_series_on_time_window() -> None:
    report = read_results(
        RESULTS_DIR, FM_CHID, column="XO2", t_start=10, t_end=20, max_points=4
    )
    series: Any = report["series"]
    assert series["unit"] == "mol/mol"
    assert series["points_in_window"] == 10
    points: Any = series["points"]
    assert len(points) <= 5
    assert all(10 <= point[0] <= 20 for point in points)


def test_wide_devc_file_statistics_are_bounded() -> None:
    (devc,) = _files(read_results(RESULTS_DIR, "ATF_Corridors_050_kW"))
    assert devc["column_count"] == 108
    assert "note" in devc
    columns: Any = devc["columns"]
    assert len(columns) == 100


def test_unknown_column_and_missing_files(tmp_path: Path) -> None:
    with pytest.raises(ResultsError, match="case sensitive; available"):
        read_results(RESULTS_DIR, FM_CHID, column="NOPE")
    with pytest.raises(
        ResultsError,
        match=r"no missing_hrr\.csv or missing_devc\.csv in this directory",
    ):
        read_results(RESULTS_DIR, "missing")
    with pytest.raises(ResultsError, match="directory not found"):
        read_results(tmp_path / "absent", "x")


def test_split_devc_files_and_semicolon_format(tmp_path: Path) -> None:
    (tmp_path / "c_2_devc.csv").write_text("s;C\nTime;B\n0,0;1,5\n1,0;2,5\n")
    (tmp_path / "c_1_devc.csv").write_text("s;C\nTime;A\n0,0;20,0\n1,0;NaN\n")
    (tmp_path / "c_x_devc.csv").write_text("ignored")
    assert [path.name for path in result_files(tmp_path, "c")["devc"]] == [
        "c_1_devc.csv",
        "c_2_devc.csv",
    ]
    first, second = _files(read_results(tmp_path, "c"))
    assert first["columns"][0]["final"] == 20.0
    assert second["columns"][0]["max"] == 2.5


def test_truncated_last_line_and_empty_column(tmp_path: Path) -> None:
    path = tmp_path / "run_hrr.csv"
    path.write_text("s,kW,kW\nTime,HRR,Q\n0,1,nan\n1,2,nan\n2,3\n")
    table = read_fds_csv(path)
    assert len(table.rows) == 2
    assert math.isnan(table.column("Q")[0])
    hrr = _files(read_results(tmp_path, "run"))[0]
    assert hrr["columns"][1]["max"] is None


def test_malformed_files(tmp_path: Path) -> None:
    (tmp_path / "a_hrr.csv").write_text("s,kW\n")
    with pytest.raises(ResultsError, match="two header rows"):
        read_results(tmp_path, "a")
    (tmp_path / "b_hrr.csv").write_text("s,kW\nTime\n0,1\n")
    with pytest.raises(ResultsError, match="different lengths"):
        read_results(tmp_path, "b")
    (tmp_path / "c_hrr.csv").write_text("s,kW\nTime,HRR\n0\n1,2\n")
    with pytest.raises(ResultsError, match="line 3"):
        read_results(tmp_path, "c")


@pytest.mark.parametrize(("rows", "head", "tail"), [(0, 0, 0), (3, 3, 3), (100, 66, 0)])
def test_preview_rows_never_overlap(rows: int, head: int, tail: int) -> None:
    hrr = _files(read_results(RESULTS_DIR, FM_CHID, preview_rows=rows))[0]
    assert len(hrr["preview"]["first_rows"]) == head
    assert len(hrr["preview"]["last_rows"]) == tail


def test_kinds_select_files() -> None:
    report = read_results(RESULTS_DIR, FM_CHID, kinds=("devc",))
    assert [file["kind"] for file in _files(report)] == ["devc"]
    with pytest.raises(ResultsError, match=r"no ATF_Corridors_050_kW_hrr\.csv in"):
        read_results(RESULTS_DIR, "ATF_Corridors_050_kW", kinds=("hrr",))


def test_long_column_list_is_shortened() -> None:
    with pytest.raises(ResultsError, match=r"and 58 more"):
        read_results(RESULTS_DIR, "ATF_Corridors_050_kW", column="NOPE")


def test_symbolic_links_leaving_the_folder_are_ignored(
    tmp_path: Path, symlink: Callable[[Path, Path], None]
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret_hrr.csv").write_text("s,kW\nTime,HRR\n0,1\n")
    case = tmp_path / "case"
    case.mkdir()
    symlink(case / "secret_hrr.csv", outside / "secret_hrr.csv")
    with pytest.raises(ResultsError, match="no secret_hrr"):
        read_results(case, "secret")


TENABILITY_CSV = """\
s,C,m,kW
Time,TC,VIS,HRR
0.0,20.0,30.0,0.0
10.0,40.0,20.0,NaN
20.0,80.0,5.0,100.0
30.0,70.0,4.0,90.0
"""


def _tenability_case(tmp_path: Path) -> Path:
    (tmp_path / "room_devc.csv").write_text(TENABILITY_CSV, encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize(
    ("values", "threshold", "crossing", "expected"),
    [
        ([20.0, 40.0, 80.0, 70.0], 60.0, "above", 15.0),
        ([30.0, 20.0, 5.0, 4.0], 10.0, "below", 10.0 + 10.0 * 10.0 / 15.0),
        ([20.0, 40.0, 80.0, 70.0], 10.0, "above", 0.0),
        ([20.0, 40.0, 80.0, 70.0], 80.0, "above", 20.0),
        ([20.0, 40.0, 80.0, 70.0], 100.0, "above", None),
        ([0.0, math.nan, 100.0, 90.0], 50.0, "above", 10.0),
        ([math.nan, math.nan, math.nan, math.nan], 1.0, "above", None),
    ],
)
def test_first_crossing_is_interpolated(
    values: list[float], threshold: float, crossing: Crossing, expected: float | None
) -> None:
    times = [0.0, 10.0, 20.0, 30.0]
    result = first_crossing(times, values, threshold, crossing)
    assert result == (None if expected is None else pytest.approx(expected))


def test_threshold_on_one_column(tmp_path: Path) -> None:
    folder = _tenability_case(tmp_path)
    report = read_results(
        folder, "room", column="VIS", threshold=10.0, crossing="below"
    )
    series: Any = report["series"]
    assert series["threshold"] == {
        "value": 10.0,
        "crossing": "below",
        "first_crossing_s": pytest.approx(10.0 + 10.0 * 10.0 / 15.0),
    }
    # The crossing comes from every row of the window, not from the downsampled points.
    late = read_results(
        folder, "room", column="TC", threshold=60.0, t_start=12.0, max_points=2
    )
    assert late["series"]["threshold"]["first_crossing_s"] == 20.0  # type: ignore[index]


def test_threshold_on_every_column(tmp_path: Path) -> None:
    folder = _tenability_case(tmp_path)
    report = read_results(folder, "room", threshold=60.0)
    assert "files" not in report
    crossings: Any = report["crossings"]
    assert crossings["threshold"] == 60.0 and crossings["crossing"] == "above"
    assert crossings["column_count"] == 3 and crossings["reached_count"] == 2
    assert [
        (column["name"], column["unit"], column["first_crossing_s"])
        for column in crossings["columns"]
    ] == [
        ("HRR", "kW", pytest.approx(12.0)),
        ("TC", "C", pytest.approx(15.0)),
        ("VIS", "m", None),
    ]
    assert crossings["columns"][0]["file"] == "room_devc.csv"


def test_threshold_list_is_bounded() -> None:
    report = read_results(RESULTS_DIR, "ATF_Corridors_050_kW", threshold=60.0)
    crossings: Any = report["crossings"]
    assert crossings["column_count"] > MAX_CROSSING_COLUMNS
    assert len(crossings["columns"]) == MAX_CROSSING_COLUMNS
    assert "note" in crossings
    times = [
        column["first_crossing_s"]
        for column in crossings["columns"]
        if column["first_crossing_s"] is not None
    ]
    assert times == sorted(times)


def test_threshold_must_be_finite(tmp_path: Path) -> None:
    with pytest.raises(ResultsError, match="finite number"):
        read_results(_tenability_case(tmp_path), "room", threshold=math.inf)
