"""Set or remove one parameter of an FDS input file, keeping the rest of the text.

Used to restart a run: FDS has no command-line option for it, ``&MISC RESTART=.TRUE.``
must be in the input file (FDS User Guide, "Stopping and Restarting Calculations").
Edits are textual so that comments, layout and every other record stay as written.
"""

from __future__ import annotations

import re

from .parser import PARAM_NAME, RECORD_START

QUOTES = "'\""
SEPARATORS = " \t\r\n,"


class InputEditError(ValueError):
    """Raised when the input file cannot be edited safely."""


def set_parameter(text: str, group: str, name: str, value: str) -> str:
    """Give ``name`` the literal ``value`` in the first ``&group`` record.

    The parameter is added after the group name when absent, and the record is
    added before ``&TAIL`` (or at the end) when the file has none.
    """
    masked = _mask_strings(text)
    record = _find_record(text, masked, group)
    if record is None:
        return _add_record(text, f"&{group} {name}={value} /")
    name_end, slash = record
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
    record = _find_record(text, masked, group)
    if record is None:
        return text
    name_end, slash = record
    found = _find_parameter(masked, name_end, slash, name)
    if found is None:
        return text
    start, _, _, next_start = found
    return text[:start] + text[next_start:]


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


def _find_record(text: str, masked: str, group: str) -> tuple[int, int] | None:
    """End of the group name and position of the closing slash of the first record."""
    offset = 0
    for number, line in enumerate(masked.splitlines(keepends=True), start=1):
        match = RECORD_START.match(line)
        if match is not None and match.group(1).upper() == group.upper():
            name_end = offset + match.end()
            slash = masked.find("/", name_end)
            if slash < 0:
                raise InputEditError(f"line {number}: &{group} is not closed by '/'.")
            return name_end, slash
        offset += len(line)
    return None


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
