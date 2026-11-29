"""The game state: map, players, traps, events, and what a bot sees.

All classes are immutable. The engine never changes a state; it builds the
next one. Mappings stored in these objects are never mutated after
creation.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum

from arena.model.geometry import Position
from arena.model.side import Side
from arena.rules import Rules


class ModeKind(Enum):
    """The kind of match being played."""

    DUEL = "duel"
    SOLO = "solo"


@dataclass(frozen=True)
class GameMap:
    """The fixed part of a match: grid size, walls and bases.

    Attributes:
        size: The number of cells on each side of the square grid.
        walls: The cells nobody can enter or shoot through.
        bases: The base cell of each side, where crystals are delivered.
    """

    size: int
    walls: frozenset[Position]
    # A dict cannot be hashed; leaving it out of the hash keeps maps usable
    # as cache keys, while equality still compares the bases.
    bases: Mapping[Side, Position] = field(hash=False)

    def is_walkable(self, position: Position) -> bool:
        """Check whether a bot may stand on ``position``.

        Args:
            position: The cell to check.

        Returns:
            ``True`` if the cell is on the grid and not a wall.

        >>> game_map = GameMap(4, frozenset({Position(1, 1)}), {})
        >>> game_map.is_walkable(Position(1, 1))
        False
        >>> game_map.is_walkable(Position(0, 3))
        True
        """
        return position.is_inside(self.size) and position not in self.walls

    def base_of(self, side: Side) -> Position:
        """Return the base cell of ``side``."""
        return self.bases[side]


@dataclass(frozen=True)
class Trap:
    """A hidden trap placed by ``owner``.

    Attributes:
        owner: The side that placed the trap; it does not affect them.
        position: The cell of the trap.
        turns_left: Turns until the trap goes back to its owner.
    """

    owner: Side
    position: Position
    turns_left: int


@dataclass(frozen=True)
class PlayerState:
    """Everything the engine knows about one bot.

    Attributes:
        side: Blue or Red.
        position: The cell the bot stands on.
        carrying: Own crystals the bot carries (up to the carry capacity).
        delivered: Own crystals already brought to the base.
        shoot_cooldown: Turns until the bot may shoot again (0 = ready).
        stunned_turns: Turns the bot still skips after being hit.
        trapped_turns: Turns the bot is still stuck in a trap.
        free_traps: Traps the bot can still place.
        trap_cooldown: Turns until the bot may place another trap.
        last_delivery_turn: The turn of the last delivery, if any.
        carrying_golden: Whether the bot carries the golden crystal.
        delivered_golden: Whether the bot delivered the golden crystal.
    """

    side: Side
    position: Position
    carrying: int = 0
    delivered: int = 0
    shoot_cooldown: int = 0
    stunned_turns: int = 0
    trapped_turns: int = 0
    free_traps: int = 0
    trap_cooldown: int = 0
    # The turn of the latest delivery; breaks a tie in delivered crystals.
    last_delivery_turn: int | None = None
    carrying_golden: bool = False
    delivered_golden: bool = False

    @property
    def is_disabled(self) -> bool:
        """Whether the bot skips its action (stunned or trapped)."""
        return self.stunned_turns > 0 or self.trapped_turns > 0


@dataclass(frozen=True)
class OpponentView:
    """What a bot may know about its opponent: no trap information.

    Attributes:
        side: Blue or Red.
        position: The cell the opponent stands on.
        carrying: Crystals the opponent carries.
        delivered: Crystals the opponent has delivered.
        shoot_cooldown: Turns until the opponent may shoot again.
        stunned_turns: Turns the opponent still skips after being hit.
        trapped_turns: Turns the opponent is still stuck in a trap.
        carrying_golden: Whether the opponent carries the golden crystal.
    """

    side: Side
    position: Position
    carrying: int
    delivered: int
    shoot_cooldown: int
    stunned_turns: int
    trapped_turns: int
    carrying_golden: bool = False

    @classmethod
    def of(cls, player: PlayerState) -> "OpponentView":
        """Build the public view of ``player``."""
        return cls(
            side=player.side,
            position=player.position,
            carrying=player.carrying,
            delivered=player.delivered,
            shoot_cooldown=player.shoot_cooldown,
            stunned_turns=player.stunned_turns,
            trapped_turns=player.trapped_turns,
            carrying_golden=player.carrying_golden,
        )


class EventKind(Enum):
    """Something notable that happened during a turn."""

    SHOT = "shot"
    HIT = "hit"
    CRYSTALS_DROPPED = "crystals_dropped"
    TRAPPED = "trapped"
    DELIVERED = "delivered"
    ACTION_REFUSED = "action_refused"


@dataclass(frozen=True)
class Event:
    """One event of a turn; ``side`` is the bot it happened to.

    Attributes:
        kind: What happened (see ``EventKind``).
        side: The bot it happened to.
        position: Where it happened.
        amount: How many crystals it was about, when that matters.
        reason: Why an action was refused, for a refused action.
    """

    kind: EventKind
    side: Side
    position: Position
    amount: int = 0
    reason: str = ""


@dataclass(frozen=True)
class GameState:
    """The complete state of a match after a turn.

    Every bot has crystals of its own colour: ``crystals`` maps each side
    to its crystals on the ground. ``golden`` is the golden crystal on the
    ground, which appears only when both bots finish in the same turn.
    """

    mode: ModeKind
    turn: int
    max_turns: int
    map: GameMap
    crystals: Mapping[Side, Mapping[Position, int]]
    players: Mapping[Side, PlayerState]
    traps: tuple[Trap, ...] = ()
    spent_traps: tuple[Trap, ...] = ()
    events: tuple[Event, ...] = ()
    golden: Position | None = None

    def player(self, side: Side) -> PlayerState:
        """Return the state of the bot playing ``side``."""
        return self.players[side]

    def crystals_left(self, side: Side) -> int:
        """``side``'s crystals not yet delivered: on the ground or carried."""
        on_ground = sum(self.crystals.get(side, {}).values())
        player = self.players.get(side)
        return on_ground + (player.carrying if player is not None else 0)

    def has_completed(self, side: Side) -> bool:
        """Whether ``side`` has delivered all of its crystals."""
        return self.crystals_left(side) == 0

    @property
    def golden_round(self) -> bool:
        """Whether the golden crystal is on the ground or being carried."""
        carried = any(p.carrying_golden for p in self.players.values())
        return self.golden is not None or carried

    @property
    def is_finished(self) -> bool:
        """Whether the match is over.

        It is over at the turn limit, when a bot delivered the golden
        crystal, or when exactly one bot has delivered all its crystals
        (if both did in the same turn, the golden crystal decides).
        """
        if self.turn >= self.max_turns:
            return True
        if any(p.delivered_golden for p in self.players.values()):
            return True
        completed = [side for side in self.players if self.has_completed(side)]
        return len(completed) == 1


@dataclass(frozen=True)
class BotState:
    """What one bot sees when it decides its action.

    Attributes:
        turn: The number of the turn being decided (from 1).
        max_turns: The last turn of the match.
        mode: Duel or solo.
        map: The grid, its walls and both bases.
        crystals: The bot's own crystals on the ground, with their count.
        opponent_crystals: The opponent's crystals on the ground.
        golden: Where the golden crystal lies, or ``None``.
        me: The bot itself.
        my_traps: The bot's own traps that are still set.
        opponent: The opponent, or ``None`` in solo.
        events: What happened in the last turn.
        rules: Every number of the game (limits, ranges, cooldowns).
    """

    turn: int
    max_turns: int
    mode: ModeKind
    map: GameMap
    # The bot's own crystals; it can pick up only these.
    crystals: Mapping[Position, int]
    opponent_crystals: Mapping[Position, int]
    golden: Position | None
    me: PlayerState
    my_traps: tuple[Trap, ...]
    opponent: OpponentView | None
    events: tuple[Event, ...]
    rules: Rules
