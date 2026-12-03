from __future__ import annotations

from fds_mcp.reference import load_reference


def test_reference_lists_main_groups() -> None:
    reference = load_reference()
    for group in (
        "HEAD",
        "MESH",
        "TIME",
        "SURF",
        "OBST",
        "VENT",
        "DEVC",
        "REAC",
        "MATL",
        "SLCF",
        "TAIL",
    ):
        assert reference.is_known_group(group), group
    assert not reference.is_known_group("OBTS")


def test_reference_parameters() -> None:
    reference = load_reference()
    assert reference.is_known_parameter("TIME", "T_END")
    assert reference.is_known_parameter("SURF", "HRRPUA")
    assert not reference.is_known_parameter("TIME", "HRRPUA")
    assert reference.fds_version.startswith("FDS-6")
