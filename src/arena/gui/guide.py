"""The guide on writing a bot, as blocks of text with no widgets.

The introduction is written here by hand; the reference is generated
from ``arena.api`` itself (dataclass fields, type hints, signatures and
docstrings), so it can never drift away from the code.
"""

import dataclasses
import inspect
import types
import typing
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import Enum
from typing import Final, Literal

from arena import api
from arena.model.actions import Action
from arena.model.geometry import Direction, Position
from arena.model.state import (
    BotState,
    Event,
    EventKind,
    GameMap,
    OpponentView,
    PlayerState,
    Trap,
)
from arena.rules import DEFAULT_RULES, Bounded, Rules

BlockKind = Literal["heading", "text", "code", "item"]

DOCUMENTED_CLASSES: Final = (
    BotState,
    PlayerState,
    OpponentView,
    Position,
    GameMap,
    Trap,
    Event,
)
FIRST_BOT: Final = """from arena.api import Action, BotState, next_step


class MyBot:
    name = "my_bot"

    def decide(self, state: BotState) -> Action:
        home = state.map.base_of(state.me.side)
        step = next_step(state.map, state.me.position, home)
        if step is None:
            return Action.wait("already home")
        return Action.move(step, "going home")
"""


@dataclass(frozen=True)
class GuideBlock:
    """One piece of the guide.

    Attributes:
        kind: ``heading``, ``text``, ``code`` or ``item`` (a name with a
            description).
        text: The text, or the name of an item.
        detail: The description of an item.
    """

    kind: BlockKind
    text: str
    detail: str = ""


def type_text(hint: object) -> str:
    """A type as it is written in code, without module names.

    >>> type_text(int), type_text(tuple[int, ...]), type_text(int | None)
    ('int', 'tuple[int, ...]', 'int | None')
    """
    if hint is None or hint is type(None):
        return "None"
    if hint is Ellipsis:
        return "..."
    origin = typing.get_origin(hint)
    arguments = typing.get_args(hint)
    if origin in (typing.Union, types.UnionType):
        return " | ".join(type_text(argument) for argument in arguments)
    if origin is not None:
        name = getattr(origin, "__name__", str(origin))
        inside = ", ".join(type_text(argument) for argument in arguments)
        return f"{name}[{inside}]"
    if isinstance(hint, type):
        return hint.__name__
    return str(hint).replace("typing.", "")


def attribute_descriptions(cls: type) -> dict[str, str]:
    """The ``Attributes:`` section of a class docstring, by name.

    >>> attribute_descriptions(GuideBlock)["detail"]
    'The description of an item.'
    """
    lines = inspect.cleandoc(cls.__doc__ or "").splitlines()
    descriptions: dict[str, str] = {}
    inside, name = False, ""
    for line in lines:
        if line.strip() == "Attributes:":
            inside = True
            continue
        if not inside:
            continue
        if not line.strip() or not line.startswith(" "):
            break
        stripped = line.strip()
        if line.startswith("    ") and not line.startswith("     "):
            name, _, text = stripped.partition(":")
            descriptions[name] = text.strip()
        elif name:
            descriptions[name] += " " + stripped
    return descriptions


def guide_blocks() -> list[GuideBlock]:
    """The whole guide, in reading order."""
    return [
        *_first_bot(),
        *_rules_in_short(),
        *_bot_class(),
        *_what_decide_receives(),
        *_what_a_bot_can_do(),
        *_helpers(),
        *_tips(),
    ]


def _first_bot() -> list[GuideBlock]:
    return [
        GuideBlock("heading", "Your first bot"),
        GuideBlock(
            "text",
            "A bot is a Python class with a name and a decide method. In "
            "every turn the game calls decide with what the bot can see, "
            "and the bot answers with one action. This one walks home:",
        ),
        GuideBlock("code", FIRST_BOT),
        GuideBlock(
            "text",
            "Create a bot with + New bot in the Editor, change decide, "
            "press Check, then choose the bot on the Play page.",
        ),
    ]


def _rules_in_short() -> list[GuideBlock]:
    rules = DEFAULT_RULES
    size = rules.grid_size
    return [
        GuideBlock("heading", "The rules in short"),
        GuideBlock(
            "text",
            f"The map is {size} by {size} cells with walls; each bot has "
            f"a base in its corner and {rules.crystals_per_bot} crystals "
            f"of its own colour. A bot carries up to "
            f"{rules.carry_capacity} crystals and delivers them by "
            "stepping on its base. The first bot to deliver all of its "
            "crystals wins. If both deliver the last one in the same "
            "turn, a golden crystal appears, and whoever brings it home "
            f"wins. A duel ends after {rules.duel_max_turns} turns at "
            f"the latest; a solo run after {rules.solo_max_turns}.",
        ),
        GuideBlock(
            "text",
            f"A shot flies up to {rules.bullet_range} cells in a straight "
            f"line; a hit stuns the other bot for {rules.stun_turns} "
            "turns and drops what it carries. After a shot the bot waits "
            f"{rules.shoot_cooldown} turns. Each bot has "
            f"{rules.traps_per_bot} hidden traps: a trap catches the "
            f"opponent for {rules.trap_stuck_turns} turns.",
        ),
        GuideBlock(
            "text",
            f"decide has {rules.turn_time_limit_ms} ms per turn. A late "
            "answer or an exception counts as waiting, and the match log "
            "shows why.",
        ),
    ]


def _bot_class() -> list[GuideBlock]:
    return [
        GuideBlock("heading", "The bot class"),
        GuideBlock("item", "name", "The name shown in the game and logs."),
        GuideBlock(
            "item",
            "decide(self, state: BotState) -> Action",
            "Called once per turn; returns what the bot does.",
        ),
        GuideBlock(
            "text",
            "The class may keep its own fields between turns. If it takes "
            "too long several times, its process is restarted and those "
            "fields start fresh.",
        ),
    ]


def _what_decide_receives() -> list[GuideBlock]:
    blocks = [GuideBlock("heading", "What decide receives")]
    for cls in DOCUMENTED_CLASSES:
        blocks.append(GuideBlock("heading", cls.__name__))
        summary = inspect.cleandoc(cls.__doc__ or "").splitlines()[0]
        blocks.append(GuideBlock("text", summary))
        blocks.extend(_field_items(cls))
        blocks.extend(_method_items(cls))
    blocks.extend(_rule_items())
    return blocks


def _rule_items() -> list[GuideBlock]:
    """Every number in ``state.rules``, with its default value."""
    rules = [
        (name, rule)
        for name, rule in vars(Rules).items()
        if isinstance(rule, Bounded)
    ]
    return [
        GuideBlock("heading", "Rules"),
        GuideBlock(
            "text",
            "state.rules holds every number of the game; read them instead "
            "of writing the numbers into the bot.",
        ),
        *(
            GuideBlock(
                "item",
                f"rules.{name}: int",
                f"{rule.default} by default "
                f"({rule.minimum} to {rule.maximum})",
            )
            for name, rule in rules
        ),
    ]


def _field_items(cls: type) -> list[GuideBlock]:
    """One item per field: its name and type, and its description."""
    hints = typing.get_type_hints(cls)
    descriptions = attribute_descriptions(cls)
    return [
        GuideBlock(
            "item",
            f"{field.name}: {type_text(hints[field.name])}",
            descriptions.get(field.name, ""),
        )
        for field in dataclasses.fields(cls)
    ]


def _method_items(cls: type) -> list[GuideBlock]:
    """The public methods a bot may call."""
    return [
        GuideBlock("item", f"{name}{_parameters(method)}", _summary(method))
        for name, method in vars(cls).items()
        if not name.startswith("_") and inspect.isfunction(method)
    ]


def _what_a_bot_can_do() -> list[GuideBlock]:
    blocks = [
        GuideBlock("heading", "What a bot can do"),
        GuideBlock(
            "text",
            "decide returns one Action. Each takes an optional message "
            "that the match log shows next to the action.",
        ),
    ]
    for name, member in vars(Action).items():
        if isinstance(member, classmethod):
            function = member.__func__
            blocks.append(
                GuideBlock(
                    "item",
                    f"Action.{name}{_parameters(function, skip=1)}",
                    _summary(function),
                )
            )
    blocks.extend(_enum_items(Direction))
    blocks.extend(_enum_items(EventKind))
    return blocks


def _enum_items(enum: type[Enum]) -> list[GuideBlock]:
    """A heading and one item per member of an enum."""
    summary = inspect.cleandoc(enum.__doc__ or "").splitlines()[0]
    return [
        GuideBlock("heading", enum.__name__),
        GuideBlock("text", summary),
        *(
            GuideBlock("item", f"{enum.__name__}.{member.name}")
            for member in enum
        ),
    ]


def _helpers() -> list[GuideBlock]:
    functions = [
        (name, getattr(api, name))
        for name in api.__all__
        if inspect.isfunction(getattr(api, name))
    ]
    return [
        GuideBlock("heading", "Helpers in arena.api"),
        GuideBlock(
            "text",
            "Import them with: from arena.api import next_step, distance",
        ),
        *(
            GuideBlock(
                "item", f"{name}{_parameters(function)}", _summary(function)
            )
            for name, function in functions
        ),
    ]


def _tips() -> list[GuideBlock]:
    return [
        GuideBlock("heading", "Tips"),
        GuideBlock(
            "text",
            "Give every action a message: the match log shows it, so you "
            "can see why the bot did what it did.",
        ),
        GuideBlock(
            "text",
            "distances_from remembers its results, so asking it again for "
            "the same cell costs nothing; use it instead of searching the "
            "map in every turn.",
        ),
        GuideBlock(
            "text",
            "Check often: it catches syntax errors and a missing bot class "
            "before a match starts.",
        ),
    ]


def _parameters(function: Callable[..., object], skip: int = 0) -> str:
    """The parameter list as written in a call, e.g. ``(a, b=1)``."""
    parameters: Iterable[inspect.Parameter] = list(
        inspect.signature(function).parameters.values()
    )[skip:]
    names = [
        parameter.name
        if parameter.default is inspect.Parameter.empty
        else f"{parameter.name}={parameter.default!r}"
        for parameter in parameters
        if parameter.name != "self"
    ]
    return f"({', '.join(names)})"


def _summary(function: Callable[..., object]) -> str:
    """The first line of a docstring."""
    lines = inspect.cleandoc(function.__doc__ or "").splitlines()
    return lines[0] if lines else ""
