"""Find the parts of Python code to colour, with ``tokenize``.

The code is only split into tokens, never run. Code that is still being
typed (an open string or bracket, bad indentation) is coloured up to the
point where it stops making sense.
"""

import builtins
import io
import keyword
import tokenize
from dataclasses import dataclass
from typing import Final

TAGS: Final = (
    "keyword",
    "builtin",
    "string",
    "comment",
    "number",
    "definition",
    "type",
)
_KEYWORDS: Final = frozenset(keyword.kwlist)
_BUILTINS: Final = frozenset(
    name for name in dir(builtins) if not name.startswith("_")
)
_DEFINERS: Final = frozenset({"def", "class"})
BUILTIN_TYPES: Final = frozenset(
    {
        "int",
        "float",
        "str",
        "bool",
        "list",
        "dict",
        "tuple",
        "set",
        "frozenset",
        "bytes",
        "object",
        "type",
    }
)
_TOKEN_TAGS: Final = {
    tokenize.STRING: "string",
    tokenize.COMMENT: "comment",
    tokenize.NUMBER: "number",
}


@dataclass(frozen=True)
class Span:
    """A piece of code to colour; positions are (line, column), lines from 1.

    >>> Span("keyword", (1, 0), (1, 2)).tag
    'keyword'
    """

    tag: str
    start: tuple[int, int]
    end: tuple[int, int]


def highlight_spans(source: str) -> list[Span]:
    """The parts of ``source`` to colour, in text order.

    Args:
        source: Python code, possibly unfinished.

    Returns:
        One span per keyword, built-in name, string, comment, number and
        name after ``def`` or ``class``.

    >>> [span.tag for span in highlight_spans("def go(): return 1")]
    ['keyword', 'definition', 'keyword', 'number']
    """
    spans: list[Span] = []
    previous_name = ""
    after_dot = False
    tokens = tokenize.generate_tokens(io.StringIO(source).readline)
    try:
        for token in tokens:
            tag = None if after_dot else _tag_of(token, previous_name)
            if tag is not None:
                spans.append(Span(tag, token.start, token.end))
            if token.type == tokenize.NAME:
                previous_name = token.string
            elif token.type not in {tokenize.NL, tokenize.COMMENT}:
                previous_name = ""
            # An attribute (``state.map``) is never a keyword or built-in.
            after_dot = token.type == tokenize.OP and token.string == "."
    except (tokenize.TokenError, SyntaxError):
        # Unfinished code: keep what was found before the problem. An
        # IndentationError is a SyntaxError too.
        pass
    return spans


def is_type_name(name: str) -> bool:
    """Whether a name looks like a class: ``BotState``, not ``LIMIT``.

    >>> is_type_name("BotState"), is_type_name("LIMIT"), is_type_name("x")
    (True, False, False)
    """
    return name[:1].isupper() and any(letter.islower() for letter in name)


def _tag_of(token: tokenize.TokenInfo, previous_name: str) -> str | None:
    """The colour tag of one token, if it gets one."""
    if token.type == tokenize.NAME:
        if token.string in _KEYWORDS:
            return "keyword"
        if previous_name in _DEFINERS:
            return "definition"
        if token.string in BUILTIN_TYPES or is_type_name(token.string):
            return "type"
        if token.string in _BUILTINS:
            return "builtin"
        return None
    return _TOKEN_TAGS.get(token.type)
