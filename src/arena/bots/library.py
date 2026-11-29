"""The user's bots: ``.py`` files in one folder, managed by name.

A bot's name is its file name without ``.py``. New names are checked so
that they stay inside the folder, never replace another bot and never
look like a built-in bot.
"""

import ast
import inspect
import re
from pathlib import Path
from typing import Final

from arena.bots.registry import builtin_bots
from arena.bots.source import BotSource
from arena.errors import BotFileError

NAME_PATTERN: Final = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,39}")
# The class of a built-in bot, e.g. ``class MediumBot:``.
_BUILTIN_CLASS: Final = re.compile(r"^class (\w+)Bot:", re.MULTILINE)
_REGISTRY_LINES: Final = frozenset(
    {
        "from arena.bots.registry import register_builtin",
        "@register_builtin",
    }
)
_NAME_LINE: Final = re.compile(r"""^(\s+)name\s*=\s*(["']).*\2\s*$""")

TEMPLATE_NAMES: Final = ("Empty", "Easy", "Medium", "Hard")
EMPTY_TEMPLATE: Final = '''"""My bot: a starting point for your own bot.

decide() is called once per turn with everything the bot can see and
returns one action. The Guide page lists all of it: the state, the
actions and the helpers in arena.api.
"""

# Everything a bot can use; delete what you do not need.
from arena.api import (
    Action,
    BotState,
    Direction,
    Event,
    EventKind,
    GameMap,
    ModeKind,
    OpponentView,
    PlayerState,
    Position,
    Rules,
    Side,
    Trap,
    bullet_path,
    distance,
    distances_from,
    next_step,
    shortest_path,
)


class MyBot:
    name = "My bot"

    def decide(self, state: BotState) -> Action:
        return Action.wait("thinking")
'''


class UserBotLibrary:
    """Creates, reads, saves, renames and deletes the user's bot files."""

    def __init__(self, folder: Path) -> None:
        """Manage the bots in ``folder`` (created on the first save)."""
        self.folder = folder

    def names(self) -> list[str]:
        """Every bot in the folder, sorted ignoring case."""
        if not self.folder.is_dir():
            return []
        stems = (path.stem for path in self.folder.glob("*.py"))
        return sorted(stems, key=str.casefold)

    def path_of(self, name: str) -> Path:
        """The file of the bot called ``name``."""
        return self.folder / f"{name}.py"

    def check_name(self, name: str) -> str:
        """Check a name for a new bot.

        Args:
            name: The name the user typed.

        Returns:
            The name without surrounding spaces.

        Raises:
            BotFileError: If the name is not allowed or already taken.
        """
        stripped = name.strip()
        if not NAME_PATTERN.fullmatch(stripped):
            message = (
                "a bot name starts with a letter and has only letters, "
                "digits and _ (at most 40 characters)"
            )
            raise BotFileError(message)
        builtin_names = {builtin.casefold() for builtin in builtin_bots()}
        if stripped.casefold() in builtin_names:
            message = f"'{stripped}' is the name of a built-in bot"
            raise BotFileError(message)
        if self.path_of(stripped).exists():
            message = f"a bot named '{stripped}' already exists"
            raise BotFileError(message)
        return stripped

    def create(self, name: str, text: str) -> Path:
        """Create a new bot file.

        Raises:
            BotFileError: If the name is not allowed or already taken.
        """
        checked = self.check_name(name)
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise _file_error("create", checked, error) from error
        path = self.path_of(checked)
        _write(path, text)
        return path

    def read(self, name: str) -> str:
        """The text of a bot.

        Raises:
            BotFileError: If there is no such bot.
        """
        path = self._existing(name)
        try:
            return path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as error:
            raise _file_error("read", name, error) from error

    def save(self, name: str, text: str) -> None:
        """Replace the text of an existing bot.

        Raises:
            BotFileError: If there is no such bot.
        """
        _write(self._existing(name), text)

    def rename(self, old: str, new: str) -> None:
        """Give a bot a new name, keeping its text.

        Raises:
            BotFileError: If ``old`` does not exist or ``new`` is not
                allowed or already taken.
        """
        path = self._existing(old)
        checked = self.check_name(new)
        try:
            path.rename(self.path_of(checked))
        except OSError as error:
            raise _file_error("rename", old, error) from error

    def delete(self, name: str) -> None:
        """Delete a bot's file.

        Raises:
            BotFileError: If there is no such bot.
        """
        path = self._existing(name)
        try:
            path.unlink()
        except OSError as error:
            raise _file_error("delete", name, error) from error

    def _existing(self, name: str) -> Path:
        """The file of an existing bot."""
        path = self.path_of(name)
        if path.parent != self.folder or not path.is_file():
            message = f"there is no bot named '{name}'"
            raise BotFileError(message)
        return path


def code_problem(source: str) -> str | None:
    r"""What keeps ``source`` from being a bot, found without running it.

    >>> code_problem("class A:\n    def decide(self, state):\n        pass\n")
    >>> code_problem("x = (")
    "line 1: '(' was never closed"

    Returns:
        ``None`` for code that looks like a bot, else a short reason.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError as error:
        return f"line {error.lineno}: {error.msg}"
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and any(
            isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
            and item.name == "decide"
            for item in node.body
        ):
            return None
    return "no class with a decide() method"


def file_problem(source: BotSource) -> str | None:
    """What is wrong with a user bot's file; ``None`` if nothing is.

    Built-in bots and files that cannot be read are not judged here (a
    match reports those itself).
    """
    if source.path is None:
        return None
    try:
        text = source.path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    return code_problem(text)


def template_source(template: str, name: str) -> str:
    """The code a new bot starts from, named ``name``.

    ``Empty`` is a bot that only waits; the others are copies of the
    built-in bots of the same name.

    >>> 'name = "mine"' in template_source("Empty", "mine")
    True

    Raises:
        ValueError: If ``template`` is not one of :data:`TEMPLATE_NAMES`.
    """
    if template not in TEMPLATE_NAMES:
        message = f"unknown template: {template}"
        raise ValueError(message)
    if template == "Empty":
        return with_bot_name(EMPTY_TEMPLATE, name)
    return copy_of_builtin(builtin_source(template), name)


def builtin_source(name: str) -> str:
    """The source code of a built-in bot's module.

    Raises:
        KeyError: If there is no built-in bot called ``name``.
        BotFileError: If its source file cannot be found.
    """
    source_file = inspect.getsourcefile(builtin_bots()[name])
    if source_file is None:
        message = f"the source of {name} is not available"
        raise BotFileError(message)
    return Path(source_file).read_text(encoding="utf-8")


def copy_of_builtin(source: str, new_name: str) -> str:
    r"""Turn a built-in bot's source into a user bot called ``new_name``.

    The lines that register a built-in bot are removed, the bot class is
    called ``MyBot`` like in the empty template, its ``name`` is changed,
    and the first docstring line says which template it came from.

    >>> quotes = '"' * 3
    >>> source = (
    ...     f"{quotes}Easy: waits.{quotes}\n@register_builtin\n"
    ...     'class EasyBot:\n    name = "Easy"\n'
    ... )
    >>> print(copy_of_builtin(source, "mine").replace(quotes, "~"), end="")
    ~My bot, made from the Easy template.
    <BLANKLINE>
    Waits.~
    class MyBot:
        name = "mine"
    """
    kept = [
        line
        for line in source.splitlines(keepends=True)
        if line.strip() not in _REGISTRY_LINES
    ]
    text = "".join(kept)
    found = _BUILTIN_CLASS.search(text)
    if found is not None:
        builtin = found.group(1)
        text = _BUILTIN_CLASS.sub("class MyBot:", text, count=1)
        # A line of its own, so no line grows past the length limit.
        text = re.sub(
            rf'^"""{builtin}: (\w)',
            lambda start: (
                f'"""My bot, made from the {builtin} template.\n\n'
                + start.group(1).upper()
            ),
            text,
            count=1,
        )
    return with_bot_name(text, new_name)


def with_bot_name(source: str, name: str) -> str:
    r"""Set the first class-level ``name = "..."`` line to ``name``.

    >>> print(with_bot_name("class A:\n    name = 'x'\n", "y"), end="")
    class A:
        name = "y"
    """
    lines = source.splitlines(keepends=True)
    for index, line in enumerate(lines):
        content = line.rstrip("\r\n")
        match = _NAME_LINE.match(content)
        if match is not None:
            ending = line.removeprefix(content)
            lines[index] = f'{match.group(1)}name = "{name}"{ending}'
            break
    return "".join(lines)


def _write(path: Path, text: str) -> None:
    """Write UTF-8 text with Unix line endings.

    Raises:
        BotFileError: If the file cannot be written.
    """
    normalised = text.replace("\r\n", "\n")
    try:
        path.write_bytes(normalised.encode("utf-8"))
    except (OSError, UnicodeError) as error:
        raise _file_error("save", path.stem, error) from error


def _file_error(action: str, name: str, error: Exception) -> BotFileError:
    """A message for the user about a file that could not be used."""
    if isinstance(error, UnicodeError):
        reason = "the file is not saved as UTF-8 text"
    elif isinstance(error, OSError) and error.strerror:
        reason = error.strerror
    else:
        reason = str(error)
    return BotFileError(f"cannot {action} the bot '{name}': {reason}")
