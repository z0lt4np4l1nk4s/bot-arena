"""PEP 8 help for the editor: style warnings and a safe Tidy.

Only a few rules are checked, the ones a bot author meets most and can
fix at once. Tidy changes nothing but whitespace, and never inside a
string, so it can never change what the code does.
"""

import io
import tokenize
from dataclasses import dataclass
from typing import Final

LINE_LIMIT: Final = 79
LONG_LINE: Final = f"line is longer than {LINE_LIMIT} characters"
TAB: Final = "tab in the indentation"
TRAILING: Final = "whitespace at the end of the line"
BLANK_LINES: Final = "expected 2 blank lines before a top-level definition"
NO_FINAL_NEWLINE: Final = "no newline at the end of the file"
_DEFINITION_STARTS: Final = ("def ", "async def ", "class ", "@")
INDENT: Final = "    "


@dataclass(frozen=True)
class StyleWarning:
    """One style problem on one line (lines count from 1).

    >>> StyleWarning(3, TAB).message
    'tab in the indentation'
    """

    line: int
    message: str


@dataclass(frozen=True)
class _StringLines:
    """Lines whose start or end lies inside a multi-line string."""

    starts_inside: frozenset[int]
    ends_inside: frozenset[int]


def style_warnings(source: str) -> list[StyleWarning]:
    """The style problems of ``source``, sorted by line.

    >>> [w.message for w in style_warnings("x = 1   ")]
    ['whitespace at the end of the line', 'no newline at the end of the file']
    """
    try:
        strings = _string_lines(source)
    except ValueError:
        # Unfinished code: check it as if it had no long strings.
        strings = _StringLines(frozenset(), frozenset())
    lines = source.splitlines()
    warnings: list[StyleWarning] = []
    for number, line in enumerate(lines, start=1):
        if len(line) > LINE_LIMIT:
            warnings.append(StyleWarning(number, LONG_LINE))
        indentation = line[: len(line) - len(line.lstrip(" \t"))]
        if "\t" in indentation and number not in strings.starts_inside:
            warnings.append(StyleWarning(number, TAB))
        if line != line.rstrip() and number not in strings.ends_inside:
            warnings.append(StyleWarning(number, TRAILING))
        if _needs_blank_lines(lines, number):
            warnings.append(StyleWarning(number, BLANK_LINES))
    if source and not source.endswith("\n"):
        warnings.append(StyleWarning(len(lines), NO_FINAL_NEWLINE))
    return sorted(warnings, key=lambda warning: warning.line)


def tidy(source: str) -> str:
    r"""Fix whitespace only: trailing spaces, tabs, the final newline.

    >>> tidy("if x:  \n\ty = 1\n\n")
    'if x:\n    y = 1\n'

    Raises:
        ValueError: If the code cannot be read (for example a string that
            is never closed), so its strings cannot be kept safe.
    """
    strings = _string_lines(source)
    tidied = []
    for number, original in enumerate(source.split("\n"), start=1):
        line = original
        if number not in strings.ends_inside:
            line = line.rstrip()
        if number not in strings.starts_inside:
            line = _spaces_for_tabs(line)
        tidied.append(line)
    text = "\n".join(tidied).rstrip("\n")
    return text + "\n" if text else ""


def _spaces_for_tabs(line: str) -> str:
    r"""The line with the tabs at the start of its indentation as spaces.

    A tab after spaces is left alone: Python moves it to the next
    multiple of 8, so four spaces would change the code. The style
    warning still points at it.

    >>> _spaces_for_tabs("\t\tx"), _spaces_for_tabs("  \tx")
    ('        x', '  \tx')
    """
    rest = line.lstrip(" \t")
    indentation = line[: len(line) - len(rest)]
    tabs = len(indentation) - len(indentation.lstrip("\t"))
    if "\t" in indentation[tabs:]:
        return line
    return INDENT * tabs + indentation[tabs:] + rest


def _needs_blank_lines(lines: list[str], number: int) -> bool:
    """Whether the top-level definition on ``number`` lacks blank lines.

    A decorated definition is checked at its first decorator, and
    comments right above a definition belong to it.
    """
    line = lines[number - 1]
    if not line.startswith(_DEFINITION_STARTS):
        return False
    if number > 1 and lines[number - 2].startswith("@"):
        return False
    index = number - 2
    while index >= 0 and lines[index].startswith("#"):
        index -= 1
    blanks = 0
    while index >= 0 and not lines[index].strip():
        blanks += 1
        index -= 1
    return index >= 0 and blanks < 2


def _string_lines(source: str) -> _StringLines:
    """Find the lines that start or end inside a multi-line string.

    Raises:
        ValueError: If the code cannot be split into tokens.
    """
    starts: set[int] = set()
    ends: set[int] = set()
    try:
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            first, last = token.start[0], token.end[0]
            if token.type == tokenize.STRING and first != last:
                starts.update(range(first + 1, last + 1))
                ends.update(range(first, last))
    except (tokenize.TokenError, SyntaxError) as error:
        message = "code cannot be read"
        raise ValueError(message) from error
    return _StringLines(frozenset(starts), frozenset(ends))
