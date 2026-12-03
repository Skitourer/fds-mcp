from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from fds_mcp.summary import summarize_file

from .conftest import DATA_DIR, MINIMAL_CASE


def test_minimal_case_summary(write_fds: Callable[[str], Path]) -> None:
    summary = summarize_file(write_fds(MINIMAL_CASE))
    assert summary["chid"] == "mini"
    assert summary["time"] == {
        "t_begin_s": 0.0,
        "t_end_s": 10.0,
        "t_end_is_default": False,
    }
    meshes: Any = summary["meshes"]
    assert meshes["count"] == 1
    assert meshes["total_cells"] == 64000
    fires: Any = summary["fires"]
    assert fires[0]["hrr_kw"] == 20.0
    assert "Fire 'FIRE': 20.0 kW" in str(summary["text"])


def test_default_t_end(write_fds: Callable[[str], Path]) -> None:
    summary = summarize_file(write_fds("&MESH IJK=1,1,1, XB=0,1,0,1,0,1 /\n"))
    assert summary["time"] == {
        "t_begin_s": 0.0,
        "t_end_s": 1.0,
        "t_end_is_default": True,
    }
    assert "default" in str(summary["text"])
    assert "no SURF with HRRPUA" in str(summary["text"])


def test_validation_case_summary() -> None:
    summary = summarize_file(DATA_DIR / "inputs/Validation/ATF_Corridors_050_kW.fds")
    assert summary["chid"] == "ATF_Corridors_050_kW"
    devices: Any = summary["devices"]
    assert devices["count"] == 108
    assert devices["by_quantity"]["THERMOCOUPLE"] == 84
    outputs: Any = summary["outputs"]
    assert outputs["slices"] == {"TEMPERATURE": 1}


def test_mult_meshes_are_counted_and_listing_is_bounded() -> None:
    summary = summarize_file(DATA_DIR / "inputs/Validation/FM_15cm_Burner_C3H8_2cm.fds")
    meshes: Any = summary["meshes"]
    assert meshes["count"] == 12
    assert meshes["total_cells"] == 12 * 27000
    assert "... 7 more" in str(summary["text"])
