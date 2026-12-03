from __future__ import annotations

from pathlib import Path

import pytest

from fds_mcp.parser import FDSParseError, parse_file, parse_text

from .conftest import INPUT_FILES


@pytest.mark.parametrize("path", INPUT_FILES, ids=lambda path: path.name)
def test_every_reference_file_parses(path: Path) -> None:
    records = parse_file(path)
    assert records, "at least one namelist record"
    assert all(record.group.isupper() for record in records)


def test_reference_corpus_is_present() -> None:
    assert len(INPUT_FILES) >= 50


def test_record_shape_and_line_numbers() -> None:
    records = parse_text("Free text\n\n&HEAD CHID='a' /\n&TIME T_END=5. /\n")
    assert [record.to_dict() for record in records] == [
        {"group": "HEAD", "params": {"CHID": "a"}, "line": 3},
        {"group": "TIME", "params": {"T_END": 5.0}, "line": 4},
    ]


def test_text_outside_records_is_ignored() -> None:
    text = (
        "Comment with &OBST in the middle and a / slash\n"
        "! &REAC FUEL='X' / commented out\n"
        "  &MISC TMPA=25. / trailing comment with 'quote\n"
        "https://example.org/page\n"
    )
    records = parse_text(text)
    assert [(record.group, record.params) for record in records] == [
        ("MISC", {"TMPA": 25.0})
    ]


def test_multiline_record_without_commas() -> None:
    text = "&REAC FUEL='PROPANE', CO_YIELD=0.006\n      SOOT_YIELD=0.026\n      RADIATIVE_FRACTION=0 /\n"
    (record,) = parse_text(text)
    assert record.params == {
        "FUEL": "PROPANE",
        "CO_YIELD": 0.006,
        "SOOT_YIELD": 0.026,
        "RADIATIVE_FRACTION": 0,
    }
    assert record.param_lines["RADIATIVE_FRACTION"] == 3


def test_strings_with_slashes_quotes_and_spaces() -> None:
    (record,) = parse_text("&HEAD TITLE='a/b \"c\" it''s', CHID=\"x/y\" /")
    assert record.params == {"TITLE": 'a/b "c" it\'s', "CHID": "x/y"}


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (".TRUE.", True),
        (".FALSE.", False),
        ("T", True),
        ("F", False),
        (".t.", True),
        ("true", True),
    ],
)
def test_logical_values(raw: str, expected: bool) -> None:
    (record,) = parse_text(f"&DUMP FLAG={raw} /")
    assert record.params["FLAG"] is expected


def test_numbers_arrays_and_exponents() -> None:
    (record,) = parse_text("&MESH IJK=10,20,30, XB=-1.0,1.,0,.5,1.E-3,2.5D0 /")
    assert record.params["IJK"] == [10, 20, 30]
    assert record.numbers("XB", 6) == [-1.0, 1.0, 0.0, 0.5, 0.001, 2.5]
    assert record.numbers("XB", 3) is None


def test_repeat_counts() -> None:
    (record,) = parse_text("&SURF ID='S', MATL_MASS_FRACTION=3*0.5, COLOR='RED' /")
    assert record.params["MATL_MASS_FRACTION"] == [0.5, 0.5, 0.5]


def test_indexed_names() -> None:
    text = (
        "&SURF ID='S', XB(1:6)=0,1,0,1,0,1, MATL_ID(1,1)='A', MATL_ID(1, 2)='B',\n"
        "      SPEC_ID(1)='X', SPEC_ID(2)='Y', MASS_FLUX(2)=0.1 /"
    )
    (record,) = parse_text(text)
    assert record.params["XB"] == [0, 1, 0, 1, 0, 1]
    assert record.params["MATL_ID(1,1)"] == "A"
    assert record.params["MATL_ID(1,2)"] == "B"
    assert record.strings("MATL_ID") == ["A", "B"]
    assert record.strings("SPEC_ID") == ["X", "Y"]
    assert record.params["MASS_FLUX(2)"] == 0.1


def test_exclamation_comment_inside_record() -> None:
    (record,) = parse_text("&OBST XB=0,1,0,1,0,1 ! the box\n      SURF_ID='INERT' /")
    assert record.params == {"XB": [0, 1, 0, 1, 0, 1], "SURF_ID": "INERT"}


def test_empty_record_and_lowercase_group() -> None:
    records = parse_text("&tail /")
    assert records[0].group == "TAIL"
    assert records[0].params == {}


def test_repeated_parameter_keeps_last_value() -> None:
    (record,) = parse_text("&TIME T_END=1., T_END=2. /")
    assert record.params["T_END"] == 2.0


def test_accessors_reject_wrong_types() -> None:
    (record,) = parse_text("&HEAD CHID='a', FYI=.TRUE. /")
    assert record.number("CHID") is None
    assert record.number("FYI") is None
    assert record.text("FYI") is None
    assert record.numbers("CHID", 1) is None


@pytest.mark.parametrize(
    ("text", "line", "reason"),
    [
        ("&HEAD CHID='a'\n&TIME T_END=1.\n", 1, "not closed"),
        ("\n&SURF ID=FIRE /", 2, "must be quoted"),
        ("&HEAD CHID='abc /", 1, "unterminated string"),
        ("&MESH 10,10,10 /", 1, "without a parameter name"),
        ("&TIME T_END= /", 1, "has no value"),
    ],
)
def test_parse_errors_report_line(text: str, line: int, reason: str) -> None:
    with pytest.raises(FDSParseError) as caught:
        parse_text(text)
    assert caught.value.line == line
    assert reason in caught.value.reason
