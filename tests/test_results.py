from __future__ import annotations

import math
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from fds_mcp.results import ResultsError, read_fds_csv, read_results, result_files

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
