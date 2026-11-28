"""Suggest names while a bot is written ("IntelliSense light").

The code is never run. After a dot, the expression in front of it is
followed through the types a bot works with, starting from ``state``
(a :class:`~arena.model.state.BotState`) and the names of ``arena.api``;
simple assignments such as ``me = state.me`` are followed one level.
Without a dot, keywords, built-ins, the names of ``arena.api`` and the
names already used in the file are suggested.
"""

import builtins
import dataclasses
import inspect
import keyword
import re
import types
import typing
from collections.abc import Callable, Iterable
from enum import Enum
from typing import Final

from arena import api
from arena.model.state import BotState
from arena.rules import Bounded

LIMIT: Final = 50
_WORD_BEFORE_CURSOR: Final = re.compile(r"[A-Za-z0-9_.]*$")
_IDENTIFIER: Final = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_ASSIGNMENT: Final = re.compile(
    r"^\s*([A-Za-z_]\w*)\s*=\s*([A-Za-z_][\w.]*)\s*$", re.MULTILINE
)
_MODULE_PATH: Final = re.compile(r"\b(?:[a-z_][a-z0-9_]*\.)+")
_API_NAMES: Final = tuple(api.__all__)
_ROOTS: Final[dict[str, type]] = {
    "state": BotState,
    **{
        name: value
        for name in _API_NAMES
        if isinstance(value := getattr(api, name), type)
    },
}


@dataclasses.dataclass(frozen=True)
class Completion:
    """One suggestion: the name, and a signature or a short description."""

    text: str
    detail: str


def completions(source: str, line: int, column: int) -> list[Completion]:
    """The names that fit the word in front of the cursor.

    Args:
        source: The whole code.
        line: The cursor's line (from 1).
        column: The cursor's column (from 0).

    Returns:
        At most :data:`LIMIT` suggestions, sorted ignoring case.

    >>> [c.text for c in completions("x = state.me.posi", 1, 17)]
    ['position']
    """
    lines = source.split("\n")
    if not 1 <= line <= len(lines):
        return []
    word = _WORD_BEFORE_CURSOR.search(lines[line - 1][:column])
    typed = word.group() if word is not None else ""
    if "." in typed:
        path, _, partial = typed.rpartition(".")
        owner = _resolve(path, _aliases(source))
        found = [] if owner is None else _members(owner)
    else:
        partial = typed
        found = _names(source)
    return _filter(found, partial)


def _filter(found: Iterable[Completion], partial: str) -> list[Completion]:
    """Keep the names that start with ``partial``; sort and limit them."""
    wanted = partial.casefold()
    unique: dict[str, Completion] = {}
    for completion in found:
        text = completion.text
        if text == partial or not text.casefold().startswith(wanted):
            continue
        unique.setdefault(text, completion)
    ordered = sorted(unique.values(), key=lambda c: c.text.casefold())
    return ordered[:LIMIT]


def _aliases(source: str) -> dict[str, str]:
    """Names assigned a plain expression, e.g. ``me = state.me``."""
    return {
        match.group(1): match.group(2)
        for match in _ASSIGNMENT.finditer(source)
    }


def _resolve(path: str, aliases: dict[str, str]) -> type | None:
    """The type of an expression such as ``state.me.position``."""
    parts = path.split(".")
    if not all(_IDENTIFIER.fullmatch(part) for part in parts):
        return None
    if parts[0] not in _ROOTS and parts[0] in aliases:
        parts = [*aliases[parts[0]].split("."), *parts[1:]]
    owner = _ROOTS.get(parts[0])
    for name in parts[1:]:
        if owner is None:
            return None
        owner = _attribute_type(owner, name)
    return owner


def _attribute_type(owner: type, name: str) -> type | None:
    """The type of ``owner.name`` if it is one of the game's own types."""
    attribute = inspect.getattr_static(owner, name, None)
    if isinstance(attribute, property) and attribute.fget is not None:
        hint = _hints(attribute.fget).get("return")
    else:
        hint = _hints(owner).get(name)
    return _game_type(hint)


def _hints(target: object) -> dict[str, object]:
    """Type hints of a class or function, or nothing if they fail."""
    try:
        return typing.get_type_hints(target)
    except (NameError, TypeError):
        return {}


def _game_type(hint: object) -> type | None:
    """A class from the ``arena`` package, also inside ``X | None``."""
    is_union = typing.get_origin(hint) in {typing.Union, types.UnionType}
    candidates = typing.get_args(hint) if is_union else (hint,)
    for candidate in candidates:
        if not isinstance(candidate, type):
            continue
        if candidate.__module__.startswith("arena."):
            return candidate
    return None


def _members(owner: type) -> list[Completion]:
    """The public fields, members, properties and methods of a type."""
    found: list[Completion] = []
    if dataclasses.is_dataclass(owner):
        hints = _hints(owner)
        found.extend(
            Completion(field.name, _type_text(hints.get(field.name)))
            for field in dataclasses.fields(owner)
        )
    if issubclass(owner, Enum):
        found.extend(
            Completion(member.name, f"{owner.__name__}.{member.name}")
            for member in owner
        )
    # Enum classes hide everything but their members from dir(), so the
    # names come from the classes of the game itself.
    own_names = {
        name
        for klass in owner.__mro__
        if klass.__module__.startswith("arena.")
        for name in vars(klass)
    }
    for name in sorted(own_names):
        if name.startswith("_"):
            continue
        detail = _describe(owner, name)
        if detail is not None:
            found.append(Completion(name, detail))
    return found


def _describe(owner: type, name: str) -> str | None:
    """A signature or short description of one member, if it has one."""
    attribute = inspect.getattr_static(owner, name)
    if isinstance(attribute, property):
        return _first_line(attribute.__doc__) or "property"
    if isinstance(attribute, Bounded):
        return f"int, default {attribute.default}"
    if isinstance(attribute, classmethod | staticmethod) or callable(
        attribute
    ):
        return _signature(name, getattr(owner, name))
    return None


def _signature(name: str, function: Callable[..., object]) -> str:
    """``name(parameters)`` without ``self`` and without module paths."""
    try:
        signature = inspect.signature(function)
    except (TypeError, ValueError):
        return f"{name}(...)"
    parameters = [
        str(parameter)
        for parameter in signature.parameters.values()
        if parameter.name != "self"
    ]
    return _MODULE_PATH.sub("", f"{name}({', '.join(parameters)})")


def _type_text(hint: object) -> str:
    """A short name for a type hint, without module paths."""
    if hint is None:
        return ""
    text = hint.__name__ if isinstance(hint, type) else str(hint)
    return _MODULE_PATH.sub("", text)


def _first_line(text: str | None) -> str:
    """The first line of a docstring."""
    return text.strip().splitlines()[0] if text and text.strip() else ""


def _names(source: str) -> list[Completion]:
    """Keywords, built-ins, ``arena.api`` names and names in the file."""
    found = [Completion(word, "keyword") for word in keyword.kwlist]
    found.extend(Completion(name, "from arena.api") for name in _API_NAMES)
    found.extend(
        Completion(name, "built-in")
        for name in dir(builtins)
        if not name.startswith("_")
    )
    found.extend(
        Completion(name, "in this file")
        for name in dict.fromkeys(_IDENTIFIER.findall(source))
    )
    return found
