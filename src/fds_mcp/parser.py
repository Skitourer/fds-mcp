"""Parser for FDS input files (Fortran namelist records such as ``&MESH ... /``).

FDS reads only the records whose first non-blank character is ``&``; every other line
is free text (FDS User Guide, "Namelist Formatting"). A record runs from ``&GROUP`` to
the first ``/`` outside a quoted string, and may span several lines. Values follow
Fortran list-directed rules: quoted strings, ``.TRUE.``/``T`` logicals, numbers with
``E`` or ``D`` exponents, repeat counts (``3*0.``) and indexed names such as
``XB(1:6)`` or ``MATL_ID(1,1)``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import TypeAlias

Scalar: TypeAlias = "str | float | int | bool"
ParamValue: TypeAlias = "Scalar | list[Scalar]"

RECORD_START = re.compile(r"^[ \t]*&([A-Za-z][A-Za-z0-9_]*)")
PARAM_NAME = re.compile(r"([A-Za-z][A-Za-z0-9_]*)\s*(\([^)=]*\))?\s*=")
INTEGER = re.compile(r"[+-]?\d+")
REAL = re.compile(r"[+-]?(\d+\.?\d*|\.\d+)([EeDd][+-]?\d+)?")
LOGICAL = re.compile(r"\.?(TRUE|FALSE|T|F)\.?", re.IGNORECASE)
REPEAT = re.compile(r"(\d+)\*")
SEPARATORS = " \t\r\n,"


class FDSParseError(ValueError):
    """Raised when a namelist record cannot be read; carries the 1-based line number."""

    def __init__(self, message: str, line: int) -> None:
        """Store the reason and the line number."""
        super().__init__(f"line {line}: {message}")
        self.line = line
        self.reason = message


@dataclass
class NamelistRecord:
    """One namelist record: its group, its parameters and the line where it starts."""

    group: str
    params: dict[str, ParamValue] = field(default_factory=lambda: {})
    line: int = 0
    param_lines: dict[str, int] = field(default_factory=lambda: {})

    def to_dict(self) -> dict[str, object]:
        """Return the public ``{group, params, line}`` form."""
        return {"group": self.group, "params": self.params, "line": self.line}

    def text(self, name: str) -> str | None:
        """Return a string parameter, or None when absent or not a string."""
        value = self.params.get(name)
        return value if isinstance(value, str) else None

    def number(self, name: str) -> float | None:
        """Return a numeric scalar parameter, or None."""
        value = self.params.get(name)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        return float(value)

    def numbers(self, name: str, count: int) -> list[float] | None:
        """Return exactly ``count`` numbers for an array parameter such as ``XB``."""
        value = self.params.get(name)
        if not isinstance(value, list):
            return None
        numbers = [float(item) for item in value if _is_number(item)]
        if len(numbers) != count or len(numbers) != len(value):
            return None
        return numbers

    def strings(self, name: str) -> list[str]:
        """Return the string values of a parameter, all indices included.

        ``SPEC_ID(1)='A', SPEC_ID(2)='B'`` and ``SPEC_ID='A','B'`` both give
        ``['A', 'B']``.
        """
        found: list[str] = []
        for key, value in self.params.items():
            if base_name(key) != name:
                continue
            items = value if isinstance(value, list) else [value]
            found.extend(item for item in items if isinstance(item, str))
        return found


def base_name(key: str) -> str:
    """Return a parameter name without its index: ``MATL_ID(1,2)`` -> ``MATL_ID``."""
    return key.split("(", 1)[0]


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def parse_file(path: str | Path) -> list[NamelistRecord]:
    """Parse an FDS input file from disk."""
    # FDS input files are ASCII in practice; replace undecodable bytes in comments.
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    return parse_text(text)


def parse_text(text: str) -> list[NamelistRecord]:
    """Parse the content of an FDS input file into namelist records."""
    lines = text.splitlines()
    records: list[NamelistRecord] = []
    index = 0
    while index < len(lines):
        match = RECORD_START.match(lines[index])
        if match is None:
            index += 1
            continue
        start_line = index + 1
        body, end_index = _collect_record(lines, index, match.end(), start_line)
        group = match.group(1).upper()
        records.append(_parse_record(group, body, start_line))
        index = end_index + 1
    return records


def _collect_record(
    lines: list[str], index: int, offset: int, start_line: int
) -> tuple[list[tuple[int, str]], int]:
    """Gather the record body up to its closing ``/`` as ``(line number, text)`` pairs."""
    body: list[tuple[int, str]] = []
    quote: str | None = None
    current = index
    column = offset
    while current < len(lines):
        line = lines[current]
        chunk_start = column
        while column < len(line):
            char = line[column]
            if quote is not None:
                if char == quote:
                    quote = None
            elif char in "'\"":
                quote = char
            elif char == "!":
                break
            elif char == "/":
                body.append((current + 1, line[chunk_start:column]))
                return body, current
            column += 1
        body.append((current + 1, line[chunk_start:column]))
        if quote is not None:
            raise FDSParseError("unterminated string", current + 1)
        current += 1
        column = 0
    raise FDSParseError("record is not closed by '/'", start_line)


def _parse_record(group: str, body: list[tuple[int, str]], line: int) -> NamelistRecord:
    """Split a record body into parameters and their values."""
    record = NamelistRecord(group=group, line=line)
    tokens = _tokenize(body)
    position = 0
    if tokens and tokens[0].kind != "name":
        raise FDSParseError(
            f"value without a parameter name in &{group}", tokens[0].line
        )
    while position < len(tokens):
        name_token = tokens[position]
        position += 1
        values: list[Scalar] = []
        while position < len(tokens) and tokens[position].kind != "name":
            values.extend(tokens[position].values)
            position += 1
        if not values:
            raise FDSParseError(
                f"parameter {name_token.text} has no value", name_token.line
            )
        key = _normalise_name(name_token.text)
        # A repeated parameter overrides the earlier one, as in Fortran namelist input.
        record.params[key] = values[0] if len(values) == 1 else values
        record.param_lines[key] = name_token.line
    return record


def _normalise_name(raw: str) -> str:
    """Upper-case a name; ``XB(1:6)``-style full slices collapse to the base name."""
    compact = re.sub(r"\s+", "", raw).upper()
    match = re.fullmatch(r"([A-Z0-9_]+)\((.*)\)", compact)
    if match is None:
        return compact
    base, index = match.groups()
    if re.fullmatch(r"1(:\d+)?", index):
        return base
    return f"{base}({index})"


@dataclass
class _Token:
    kind: str  # "name" or "values"
    text: str
    line: int
    values: list[Scalar] = field(default_factory=lambda: [])


def _tokenize(body: list[tuple[int, str]]) -> list[_Token]:
    """Turn the record body into parameter-name and value tokens."""
    tokens: list[_Token] = []
    for line_number, text in body:
        column = 0
        while column < len(text):
            char = text[column]
            if char in SEPARATORS:
                column += 1
                continue
            name = PARAM_NAME.match(text, column)
            if name is not None:
                tokens.append(
                    _Token("name", text[column : name.end() - 1], line_number)
                )
                column = name.end()
                continue
            values, column = _read_value(text, column, line_number)
            tokens.append(_Token("values", "", line_number, values))
    return tokens


def _read_value(text: str, column: int, line: int) -> tuple[list[Scalar], int]:
    """Read one value (with an optional ``n*`` repeat count) starting at ``column``."""
    repeat = 1
    repeat_match = REPEAT.match(text, column)
    if repeat_match is not None:
        repeat = int(repeat_match.group(1))
        column = repeat_match.end()
    if column < len(text) and text[column] in "'\"":
        value, column = _read_string(text, column, line)
        return [value] * repeat, column
    end = column
    while end < len(text) and text[end] not in SEPARATORS:
        end += 1
    word = text[column:end]
    return [_convert_word(word, line)] * repeat, end


def _read_string(text: str, column: int, line: int) -> tuple[str, int]:
    """Read a quoted string; a doubled quote stands for one quote character."""
    quote = text[column]
    pieces: list[str] = []
    position = column + 1
    while position < len(text):
        char = text[position]
        if char == quote:
            if position + 1 < len(text) and text[position + 1] == quote:
                pieces.append(quote)
                position += 2
                continue
            return "".join(pieces), position + 1
        pieces.append(char)
        position += 1
    raise FDSParseError("unterminated string", line)


def _convert_word(word: str, line: int) -> Scalar:
    """Convert an unquoted word to an int, float or bool."""
    if INTEGER.fullmatch(word):
        return int(word)
    if REAL.fullmatch(word):
        return float(word.replace("D", "E").replace("d", "e"))
    if LOGICAL.fullmatch(word):
        return word.lstrip(".").upper().startswith("T")
    raise FDSParseError(f"cannot read value {word!r} (strings must be quoted)", line)
