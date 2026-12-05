"""Study report (report module): content, thresholds, points to check, files."""

from __future__ import annotations

import math
import shutil
from pathlib import Path

import pytest

from fds_mcp.comparison import Run
from fds_mcp.report import (
    MAX_DEVICE_CHARTS,
    ReportError,
    ReportRun,
    StudyReport,
    Threshold,
    build_report,
    report_folder,
    safe_title,
    save_report,
)
from fds_mcp.tenability import Thresholds

from .conftest import DATA_DIR, OUT_DIR, SLICES_DIR

HRR = """\
s,kW
Time,HRR
0.0,0.0
0.5,60.0
1.0,64.0
"""
DEVC = """\
s,C,m
Time,TC,VIS
0.0,20.0,30.0
0.5,70.0,12.0
1.0,90.0,6.0
"""


def _case(tmp_path: Path, name: str = "slices", *, slices: bool = True) -> ReportRun:
    """The two-mesh burner (800 kW/m2 on 0.08 m2, 64 kW), with synthetic CSVs."""
    folder = tmp_path / name
    folder.mkdir()
    if slices:
        for path in SLICES_DIR.iterdir():
            shutil.copy(path, folder / path.name)
    text = (DATA_DIR / "fds_runs" / "slices.fds").read_text(encoding="utf-8")
    input_file = folder / f"{name}.fds"
    input_file.write_text(text.replace("CHID='slices'", f"CHID='{name}'"), "utf-8")
    (folder / f"{name}_hrr.csv").write_text(HRR, encoding="utf-8")
    (folder / f"{name}_devc.csv").write_text(DEVC, encoding="utf-8")
    shutil.copy(OUT_DIR / "completed.out", folder / f"{name}.out")
    return ReportRun(Run(f"{name}/{name}.fds", folder, name), input_file)


def test_report_of_one_run(tmp_path: Path) -> None:
    report = build_report([_case(tmp_path)], "2026-01-01 10:00", "1.2.3")
    text = report.markdown
    assert text.startswith("# FDS study: slices\n")
    assert "Generated on 2026-01-01 10:00 by fds-mcp-server 1.2.3" in text
    assert "| slices/slices.fds | slices | 1280 | 0.1 | 1 | 64 |" in text
    assert "completed" in text
    assert "## Input checks" in text
    assert "![HRR over time](hrr.png)" in text
    assert "### TC" in text and "### VIS" in text
    assert "### TEMPERATURE, y = 0.4 m" in text
    assert set(report.images) == {
        "hrr.png",
        "device_1.png",
        "device_2.png",
        "slice_1.png",
        "slice_2.png",
        "slice_3.png",
    }
    assert all(png.startswith(b"\x89PNG") for png in report.images.values())
    assert report.summary["charts"] == 6
    assert report.summary["threshold_crossings"] == []


def test_thresholds_and_several_runs(tmp_path: Path) -> None:
    runs = [_case(tmp_path), _case(tmp_path, "fine", slices=False)]
    report = build_report(
        runs,
        "today",
        "1.2.3",
        title="Office | mesh\nstudy",
        thresholds=[Threshold("VIS", 10.0, "below"), Threshold("HRR", 50.0)],
    )
    text = report.markdown
    assert text.startswith("# Office mesh study\n")
    assert (
        "| Run | Max (m) | Time of max (s) | Final (m) | First time <= 10 m (s) |"
        in text
    )
    crossings = report.summary["threshold_crossings"]
    assert {(item["run"], item["column"]) for item in crossings} == {  # type: ignore[union-attr]
        ("slices/slices.fds", "VIS"),
        ("fine/fine.fds", "VIS"),
        ("slices/slices.fds", "HRR"),
        ("fine/fine.fds", "HRR"),
    }
    # Slices come from the main case only.
    assert "Last output time of slices/slices.fds." in text


def test_points_to_check(tmp_path: Path) -> None:
    run = _case(tmp_path)
    (run.run.directory / "slices.out").unlink()
    (run.run.directory / "slices_hrr.csv").write_text(
        HRR.replace("64.0", "10.0").replace("60.0", "10.0"), encoding="utf-8"
    )
    notes = build_report([run], "today", "1.2.3").summary["points_to_check"]
    assert any("not run yet" in note for note in notes)  # type: ignore[union-attr]
    stopped = _case(tmp_path, "stopped")
    shutil.copy(OUT_DIR / "real_stopped.out", stopped.run.directory / "stopped.out")
    notes = build_report([stopped], "today", "1.2.3").summary["points_to_check"]
    assert any("stopped by user" in note for note in notes)  # type: ignore[union-attr]


def test_coarse_mesh_and_input_errors_are_points_to_check(tmp_path: Path) -> None:
    run = _case(tmp_path)
    text = run.input_file.read_text(encoding="utf-8")
    run.input_file.write_text(
        text.replace("IJK=10,8,8", "IJK=4,4,4").replace(
            "&TAIL", "&OBST XB=0,1,0,1,0,1, COLOUR_X=1 /\n&TAIL"
        ),
        encoding="utf-8",
    )
    report = build_report([run], "today", "1.2.3")
    notes = " ".join(report.summary["points_to_check"])  # type: ignore[arg-type]
    assert "below 4" in notes
    assert "the input file has errors" in notes


def test_runs_without_outputs(tmp_path: Path) -> None:
    folder = tmp_path / "bare"
    folder.mkdir()
    input_file = folder / "bare.fds"
    input_file.write_text("&HEAD CHID='bare' /\n&TAIL /\n", encoding="utf-8")
    report = build_report(
        [ReportRun(Run("bare/bare.fds", folder, "bare"), input_file)], "today", "1"
    )
    assert "No HRR output" in report.markdown
    assert "No device output" in report.markdown
    assert "No slice output" in report.markdown
    assert report.images == {}


def test_many_devices_are_bounded(tmp_path: Path) -> None:
    run = _case(tmp_path, slices=False)
    names = [f"D{number}" for number in range(MAX_DEVICE_CHARTS + 2)]
    rows = "\n".join(f"{t},{','.join(['1.0'] * len(names))}" for t in (0.0, 1.0))
    (run.run.directory / "slices_devc.csv").write_text(
        f"s,{','.join(['C'] * len(names))}\nTime,{','.join(names)}\n{rows}\n",
        encoding="utf-8",
    )
    report = build_report([run], "today", "1")
    assert "2 more devices are not drawn: D8, D9." in report.markdown


def test_report_errors(tmp_path: Path) -> None:
    run = _case(tmp_path)
    with pytest.raises(ReportError, match="1 to 4 runs"):
        build_report([], "today", "1")
    with pytest.raises(ReportError, match="not a device"):
        build_report([run], "today", "1", thresholds=[Threshold("NOPE", 1.0)])
    with pytest.raises(ReportError, match="two thresholds"):
        build_report(
            [run], "today", "1", thresholds=[Threshold("TC", 1.0), Threshold("TC", 2.0)]
        )
    with pytest.raises(ReportError, match="finite"):
        build_report([run], "today", "1", thresholds=[Threshold("TC", math.nan)])
    run.input_file.write_text("&HEAD CHID='x' \n", encoding="utf-8")
    with pytest.raises(ReportError, match="fds_validate_input"):
        build_report([run], "today", "1")


def test_save_replaces_an_earlier_report(tmp_path: Path) -> None:
    run = Run("case/case.fds", tmp_path, "case")
    folder = report_folder(run)
    assert folder == tmp_path / "case_report"
    first = StudyReport("# One\n", {"a.png": b"1", "b.png": b"2"}, {})
    save_report(first, folder)
    written = save_report(StudyReport("# Two\n", {"a.png": b"3"}, {}), folder)
    assert [path.name for path in written] == ["report.md", "a.png"]
    assert sorted(path.name for path in folder.iterdir()) == ["a.png", "report.md"]
    assert (folder / "report.md").read_text(encoding="utf-8") == "# Two\n"


def test_save_refuses_a_folder_with_other_files(tmp_path: Path) -> None:
    folder = tmp_path / "case_report"
    folder.mkdir()
    (folder / "notes.txt").write_text("mine", encoding="utf-8")
    with pytest.raises(ReportError, match=r"other files \(notes\.txt\)"):
        save_report(StudyReport("# x\n"), folder)
    assert (folder / "notes.txt").exists()
    plain = tmp_path / "plain_report"
    plain.write_text("x", encoding="utf-8")
    with pytest.raises(ReportError, match="not a folder"):
        save_report(StudyReport("# x\n"), plain)


def test_safe_title() -> None:
    assert safe_title("  A # b | c\r\nd ") == "A b c d"


TENABILITY_DEVICES = """\
&DEVC ID='VIS', QUANTITY='VISIBILITY', XYZ=0.5,0.5,0.8 /
&DEVC ID='TC', QUANTITY='TEMPERATURE', XYZ=0.5,0.5,0.8 /
&TAIL /"""


def _tenability_case(tmp_path: Path, name: str) -> ReportRun:
    item = _case(tmp_path, name, slices=False)
    text = item.input_file.read_text(encoding="utf-8")
    item.input_file.write_text(text.replace("&TAIL /", TENABILITY_DEVICES), "utf-8")
    return item


def test_report_tenability_section(tmp_path: Path) -> None:
    main = _tenability_case(tmp_path, "main")
    report = build_report([main], "2026-01-01 10:00", "1.2.3")
    text = report.markdown
    assert "## Tenability (ASET)" in text
    assert "visibility below 10 m, gas temperature above 60 °C" in text
    # TC reaches 60 C at 0.4 s (20 -> 70 C in 0.5 s), before VIS falls to 10 m.
    assert "| main/main.fds | 0.667 (VIS) | 0.4 (TC) | no device |" in text
    assert "| **0.4** |" in text
    assert "Assumptions (reviewed by the engineer):" in text
    assert report.summary["aset_s"] == {"main/main.fds": pytest.approx(0.4)}
    assert not any(
        "tenability" in note
        for note in report.summary["points_to_check"]  # type: ignore[union-attr]
    )


def test_report_tenability_limits_can_be_changed(tmp_path: Path) -> None:
    main = _tenability_case(tmp_path, "main")
    report = build_report(
        [main], "2026-01-01 10:00", "1.2.3", tenability=Thresholds(temperature_c=100.0)
    )
    assert "gas temperature above 100 °C" in report.markdown
    assert (
        "| main/main.fds | 0.667 (VIS) | not reached | no device |" in report.markdown
    )
    assert report.summary["aset_s"] == {"main/main.fds": pytest.approx(2 / 3)}
    with pytest.raises(ReportError, match="fed threshold must be a positive"):
        build_report([main], "2026", "1", tenability=Thresholds(fed=0.0))
