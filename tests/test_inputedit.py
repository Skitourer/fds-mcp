"""Editing one parameter of an FDS input file (pure)."""

from __future__ import annotations

import math

import pytest

from fds_mcp.inputedit import (
    InputEditError,
    edit_parameter,
    format_value,
    remove_parameter,
    set_parameter,
)
from fds_mcp.parser import parse_text

CASE = """\
&HEAD CHID='room', TITLE='A / B = C' /
&MESH IJK=10,10,10, XB=0,1,0,1,0,1 /
&TIME T_END=60. /  comment after the record
&MISC TMPA=25.,
      RESTART=.FALSE., HUMIDITY=40. /
&TAIL /
"""


def _params(text: str, group: str) -> dict[str, object]:
    record = next(record for record in parse_text(text) if record.group == group)
    return dict(record.params)


def test_existing_value_is_replaced_and_the_rest_kept() -> None:
    text = set_parameter(CASE, "TIME", "T_END", "130.")
    assert "&TIME T_END=130. /  comment after the record\n" in text
    assert text.replace("T_END=130.", "T_END=60.") == CASE


def test_value_inside_a_multiline_record() -> None:
    text = set_parameter(CASE, "MISC", "RESTART", ".TRUE.")
    assert _params(text, "MISC") == {"TMPA": 25.0, "RESTART": True, "HUMIDITY": 40.0}
    assert text.replace("RESTART=.TRUE.", "RESTART=.FALSE.") == CASE


def test_missing_parameter_is_added_after_the_group_name() -> None:
    text = set_parameter(CASE, "TIME", "T_BEGIN", "0.")
    assert "&TIME T_BEGIN=0., T_END=60. /" in text


def test_missing_record_is_added_before_tail() -> None:
    no_misc = CASE.replace(
        "&MISC TMPA=25.,\n      RESTART=.FALSE., HUMIDITY=40. /\n", ""
    )
    text = set_parameter(no_misc, "MISC", "RESTART", ".TRUE.")
    assert text.endswith("&MISC RESTART=.TRUE. /\n&TAIL /\n")
    without_tail = set_parameter("&HEAD CHID='a' /", "MISC", "RESTART", ".TRUE.")
    assert without_tail == "&HEAD CHID='a' /\n&MISC RESTART=.TRUE. /\n"


def test_names_and_quotes_are_handled() -> None:
    # Lower-case names, a value equal sign and a slash inside quotes.
    text = "&head chid='x', title='T_END=5 / no' /\n&time t_end = 5.0 /\n"
    edited = set_parameter(text, "TIME", "T_END", "9.")
    assert edited == "&head chid='x', title='T_END=5 / no' /\n&time t_end=9. /\n"


def test_remove_parameter() -> None:
    text = remove_parameter(CASE, "MISC", "RESTART")
    assert _params(text, "MISC") == {"TMPA": 25.0, "HUMIDITY": 40.0}
    assert "RESTART" not in text
    assert remove_parameter(CASE, "MISC", "RESTART_CHID") == CASE
    assert remove_parameter(CASE, "RADI", "NUMBER_RADIATION_ANGLES") == CASE
    last = remove_parameter("&MISC TMPA=25., RESTART=T /\n", "MISC", "RESTART")
    assert parse_text(last)[0].params == {"TMPA": 25.0}


def test_unterminated_record_is_refused() -> None:
    with pytest.raises(InputEditError, match="line 1: &TIME is not closed"):
        set_parameter("&TIME T_END=5.\n", "TIME", "T_END", "9.")


SURFACES = """\
&HEAD CHID='room' /
&SURF ID='BURNER', HRRPUA=500. /
&SURF ID="WALL", COLOR='GRAY' /
&OBST XB=0,1,0,1,0,1 /
&OBST XB=1,2,0,1,0,1 /
&TAIL /
"""


def _records(text: str, group: str) -> list[dict[str, object]]:
    return [dict(record.params) for record in parse_text(text) if record.group == group]


def test_values_are_written_as_fds_literals() -> None:
    assert format_value(True) == ".TRUE."
    assert format_value(False) == ".FALSE."
    assert format_value(10.0) == "10"
    assert format_value(0.25) == "0.25"
    assert format_value([0.0, 1.5, 2.0]) == "0,1.5,2"
    assert format_value("it's") == '"it\'s"'
    assert format_value("BURNER") == "'BURNER'"
    for bad in ("a\nb", "'\"", [], [math.nan]):
        with pytest.raises(InputEditError):
            format_value(bad)


def test_edit_a_record_chosen_by_id_or_line() -> None:
    text, line = edit_parameter(SURFACES, "surf", "HRRPUA", "1000", record_id="BURNER")
    assert line == 2
    assert _records(text, "SURF")[0]["HRRPUA"] == 1000
    text, line = edit_parameter(text, "SURF", "HRRPUA", "50", record_id="WALL")
    assert line == 3 and _records(text, "SURF")[1]["HRRPUA"] == 50
    text, line = edit_parameter(text, "OBST", "SURF_ID", "'WALL'", line=5)
    assert _records(text, "OBST")[1]["SURF_ID"] == "WALL"
    assert "SURF_ID" not in _records(text, "OBST")[0]
    text, _ = edit_parameter(text, "SURF", "COLOR", None, record_id="WALL")
    assert "COLOR" not in _records(text, "SURF")[1]


def test_edit_adds_a_missing_record_and_refuses_ambiguity() -> None:
    text, line = edit_parameter(SURFACES, "TIME", "T_END", "60")
    assert line == 0 and _records(text, "TIME") == [{"T_END": 60}]
    text, line = edit_parameter(text, "TIME", "T_END", "120")
    assert line == 6 and _records(text, "TIME") == [{"T_END": 120}]
    with pytest.raises(InputEditError, match=r"2 &OBST records \(line 4, line 5\)"):
        edit_parameter(SURFACES, "OBST", "COLOR", "'RED'")
    with pytest.raises(InputEditError, match=r"IDs: BURNER, WALL"):
        edit_parameter(SURFACES, "SURF", "HRRPUA", "1", record_id="FIRE")
    with pytest.raises(InputEditError, match="no &OBST record starts on line 2"):
        edit_parameter(SURFACES, "OBST", "COLOR", "'RED'", line=2)
    with pytest.raises(InputEditError, match="indexed parameters"):
        edit_parameter(SURFACES, "SURF", "MATL_ID(1,1)", "'A'", record_id="WALL")
    with pytest.raises(InputEditError, match="nothing to remove"):
        edit_parameter(SURFACES, "SURF", "TAU_Q", None, record_id="WALL")
    with pytest.raises(InputEditError, match="no &MISC record"):
        edit_parameter(SURFACES, "MISC", "TMPA", None)
