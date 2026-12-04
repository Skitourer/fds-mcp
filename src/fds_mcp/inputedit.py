"""Set or remove one parameter of an FDS input file, keeping the rest of the text.

Used to restart a run: FDS has no command-line option for it, ``&MISC RESTART=.TRUE.``
must be in the input file (FDS User Guide, "Stopping and Restarting Calculations"),
and by fds_edit_input. Edits are textual so that comments, layout and every other
record stay as written.
"""

from __future__ import annotations

import math
import re

from .parser import PARAM_NAME, RECORD_START

QUOTES = "'\""
SEPARATORS = " \t\r\n,"
NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]*")

Value = float | bool | str | list[float]

# One record: line number, end of the group name, position of the closing slash.
Record = tuple[int, int, int]


class InputEditError(ValueError):
    """Raised when the input file cannot be edited safely."""


def set_parameter(text: str, group: str, name: str, value: str) -> str:
    """Give ``name`` the literal ``value`` in the first ``&group`` record.

    The parameter is added after the group name when absent, and the record is
    added before ``&TAIL`` (or at the end) when the file has none.
    """
    masked = _mask_strings(text)
    records = _records(masked, group)
    if not records:
        return _add_record(text, f"&{group} {name}={value} /")
    return _set_in_record(text, masked, records[0], name, value)


def _set_in_record(
    text: str, masked: str, record: Record, name: str, value: str
) -> str:
    _, name_end, slash = record
    found = _find_parameter(masked, name_end, slash, name)
    if found is None:
        body_is_empty = not masked[name_end:slash].strip(SEPARATORS)
        insert = f" {name}={value}" + ("" if body_is_empty else ",")
        return text[:name_end] + insert + text[name_end:]
    start, name_text, value_end, _ = found
    return text[:start] + f"{name_text}={value}" + text[value_end:]


def remove_parameter(text: str, group: str, name: str) -> str:
    """Remove ``name`` from the first ``&group`` record; unchanged when absent."""
    masked = _mask_strings(text)
    records = _records(masked, group)
    if not records:
        return text
    return _remove_from_record(text, masked, records[0], name) or text


def _remove_from_record(
    text: str, masked: str, record: Record, name: str
) -> str | None:
    """Text without ``name`` in that record, or None when the record lacks it."""
    _, name_end, slash = record
    found = _find_parameter(masked, name_end, slash, name)
    if found is None:
        return None
    start, _, _, next_start = found
    return text[:start] + text[next_start:]


def format_value(value: Value) -> str:
    """FDS literal of a value: .TRUE./.FALSE., quoted string, number or list."""
    if isinstance(value, bool):
        return ".TRUE." if value else ".FALSE."
    if isinstance(value, str):
        return _quoted(value)
    numbers = value if isinstance(value, list) else [value]
    if not numbers or not all(math.isfinite(number) for number in numbers):
        raise InputEditError("numbers must be finite; a list needs at least one.")
    return ",".join(_number(number) for number in numbers)


def _number(number: float) -> str:
    # Whole numbers without a decimal point: Fortran reads "10" into an integer
    # parameter (IJK) as well as into a real one, but not "10." into an integer.
    return str(int(number)) if number == int(number) else repr(float(number))


def _quoted(text: str) -> str:
    if "\n" in text or "\r" in text:
        raise InputEditError("a string value must fit on one line.")
    for quote in QUOTES:
        if quote not in text:
            return f"{quote}{text}{quote}"
    raise InputEditError("a string value cannot contain both ' and \".")


def edit_parameter(
    text: str,
    group: str,
    name: str,
    value: str | None,
    record_id: str | None = None,
    line: int | None = None,
) -> tuple[str, int]:
    """Set (or remove, when ``value`` is None) ``name`` in one ``&group`` record.

    The record is the one whose ID is ``record_id``, the one starting on ``line``,
    or the only record of the group. Returns the new text and the record's line;
    a missing record is added (line 0) only when no ID or line is given.
    """
    for label, word in (("group", group), ("parameter", name)):
        if not NAME.fullmatch(word):
            raise InputEditError(
                f"{label} '{word}' must be a plain name such as SURF or HRRPUA; "
                "indexed parameters like MATL_ID(1,1) cannot be edited one by one: "
                "rewrite the record with the whole file."
            )
    masked = _mask_strings(text)
    record = _select_record(text, masked, group.upper(), record_id, line)
    if record is None:
        if value is None:
            raise InputEditError(f"no &{group.upper()} record: nothing to remove.")
        return _add_record(text, f"&{group.upper()} {name}={value} /"), 0
    if value is not None:
        return _set_in_record(text, masked, record, name, value), record[0]
    removed = _remove_from_record(text, masked, record, name)
    if removed is None:
        raise InputEditError(
            f"{name} is not set in the &{group.upper()} record of line {record[0]}: "
            "nothing to remove."
        )
    return removed, record[0]


def _select_record(
    text: str, masked: str, group: str, record_id: str | None, line: int | None
) -> Record | None:
    records = _records(masked, group)
    if line is not None:
        chosen = [record for record in records if record[0] == line]
        if not chosen:
            raise InputEditError(f"no &{group} record starts on line {line}.")
        return chosen[0]
    identified = [(_record_id(text, masked, record), record) for record in records]
    if record_id is not None:
        chosen = [record for found, record in identified if found == record_id]
        if not chosen:
            known = ", ".join(found for found, _ in identified if found) or "none"
            raise InputEditError(
                f"no &{group} record with ID '{record_id}' (IDs: {known})."
            )
        return chosen[0]
    if len(records) > 1:
        described = ", ".join(
            f"line {record[0]}" + (f" ID '{found}'" if found else "")
            for found, record in identified[:10]
        )
        raise InputEditError(
            f"{len(records)} &{group} records ({described}): give record_id or line."
        )
    return records[0] if records else None


def _record_id(text: str, masked: str, record: Record) -> str | None:
    _, name_end, slash = record
    found = _find_parameter(masked, name_end, slash, "ID")
    if found is None:
        return None
    start, name_text, value_end, _ = found
    raw = text[start + len(name_text) : value_end].lstrip(" \t=").strip()
    return raw.strip(QUOTES) or None


def _mask_strings(text: str) -> str:
    """Same text with quoted characters replaced, so ``/`` and ``=`` in strings are inert."""
    characters = list(text)
    quote: str | None = None
    for index, character in enumerate(characters):
        if quote is not None:
            if character == quote:
                quote = None
            elif character != "\n":
                characters[index] = "x"
        elif character in QUOTES:
            quote = character
    return "".join(characters)


def _records(masked: str, group: str) -> list[Record]:
    """Every ``&group`` record, in file order."""
    found: list[Record] = []
    offset = 0
    for number, line in enumerate(masked.splitlines(keepends=True), start=1):
        match = RECORD_START.match(line)
        if match is not None and match.group(1).upper() == group.upper():
            name_end = offset + match.end()
            slash = masked.find("/", name_end)
            if slash < 0:
                raise InputEditError(f"line {number}: &{group} is not closed by '/'.")
            found.append((number, name_end, slash))
        offset += len(line)
    return found


def _find_parameter(
    masked: str, name_end: int, slash: int, name: str
) -> tuple[int, str, int, int] | None:
    """Start, name as written, end of value and start of the next parameter."""
    matches = list(PARAM_NAME.finditer(masked, name_end, slash))
    for position, match in enumerate(matches):
        if match.group(1).upper() == name.upper() and match.group(2) is None:
            next_start = (
                matches[position + 1].start() if position + 1 < len(matches) else slash
            )
            value_end = match.end() + len(
                masked[match.end() : next_start].rstrip(SEPARATORS)
            )
            return match.start(), match.group(1), value_end, next_start
    return None


def _add_record(text: str, record: str) -> str:
    """Insert a record line before &TAIL, or append it."""
    tail = re.search(r"^[ \t]*&TAIL\b", text, re.IGNORECASE | re.MULTILINE)
    if tail is not None:
        return text[: tail.start()] + record + "\n" + text[tail.start() :]
    separator = "" if not text or text.endswith("\n") else "\n"
    return text + separator + record + "\n"
