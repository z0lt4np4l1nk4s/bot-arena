"""Rows, sorting and filters of the history tables, without any widgets."""

from collections.abc import Callable, Iterable, Mapping
from datetime import datetime, timedelta
from types import MappingProxyType
from typing import Final

from arena.gui.formatting import result_text
from arena.model.side import Side
from arena.model.state import ModeKind
from arena.storage.records import MatchSummary, SoloRecord

# The last two columns of each table are actions on the row.
ACTIONS: Final = ("open", "delete")
ACTION_SYMBOLS: Final = ("▶", "✕")
DUEL_COLUMNS: Final = (
    "date",
    "blue",
    "red",
    "result",
    "turns",
    "seed",
    *ACTIONS,
)
SOLO_COLUMNS: Final = ("date", "bot", "turns", "seed", "record", *ACTIONS)
PERIODS: Final = ("Any time", "Today", "Last 7 days", "Last 30 days")
_PERIOD_DAYS: Final = {"Last 7 days": 7, "Last 30 days": 30}
RECORD_MARK: Final = "★ record"
NO_BOT: Final = "-"

SortKey = Callable[[MatchSummary], "str | int | float"]


def _red_bot(summary: MatchSummary) -> str:
    """Red's name, or a dash in solo."""
    return summary.bots.get(Side.RED, NO_BOT)


# Dates, seeds and turns sort by value, everything else as text.
_SORT_KEYS: Final[Mapping[str, SortKey]] = MappingProxyType(
    {
        "date": lambda summary: summary.played_at.timestamp(),
        "mode": lambda summary: summary.mode.value,
        "blue": lambda summary: summary.bots[Side.BLUE].casefold(),
        "bot": lambda summary: summary.bots[Side.BLUE].casefold(),
        "red": lambda summary: _red_bot(summary).casefold(),
        "seed": lambda summary: summary.seed,
        "result": lambda summary: result_text(summary).casefold(),
        "turns": lambda summary: summary.turns,
    }
)


def short_date(played_at: datetime, now: datetime) -> str:
    """A short date: without the year when it is the current year.

    >>> short_date(datetime(2026, 11, 28, 22, 48), datetime(2026, 12, 1))
    '28.11. 22:48'
    >>> short_date(datetime(2025, 11, 28, 22, 48), datetime(2026, 12, 1))
    '28.11.2025 22:48'
    """
    if played_at.year == now.year:
        return played_at.strftime("%d.%m. %H:%M")
    return played_at.strftime("%d.%m.%Y %H:%M")


def duel_row(summary: MatchSummary, now: datetime) -> tuple[str, ...]:
    """The cells of one duel, in :data:`DUEL_COLUMNS`."""
    return (
        short_date(summary.played_at, now),
        summary.bots[Side.BLUE],
        _red_bot(summary),
        result_text(summary),
        str(summary.turns),
        str(summary.seed),
        *ACTION_SYMBOLS,
    )


def solo_row(
    summary: MatchSummary, is_record: bool, crystals: int, now: datetime
) -> tuple[str, ...]:
    """The cells of one solo run, in :data:`SOLO_COLUMNS`.

    Args:
        summary: The solo run.
        is_record: Whether this run holds the record of its seed.
        crystals: How many crystals a run must deliver.
        now: For the short date.
    """
    if summary.solo_turns_used is not None:
        turns = str(summary.solo_turns_used)
    else:
        delivered = summary.delivered[Side.BLUE]
        turns = f"did not finish, {delivered} / {crystals}"
    return (
        short_date(summary.played_at, now),
        summary.bots[Side.BLUE],
        turns,
        str(summary.seed),
        RECORD_MARK if is_record else "",
        *ACTION_SYMBOLS,
    )


def within_period(played_at: datetime, period: str, now: datetime) -> bool:
    """Whether a match played at ``played_at`` falls in ``period``.

    >>> now = datetime(2026, 11, 28, 12, 0)
    >>> within_period(datetime(2026, 11, 28, 8, 0), "Today", now)
    True
    >>> within_period(datetime(2026, 11, 20, 8, 0), "Last 7 days", now)
    False

    Raises:
        ValueError: If ``period`` is not one of :data:`PERIODS`.
    """
    if period == "Any time":
        return True
    if period == "Today":
        return played_at.date() == now.date()
    if period in _PERIOD_DAYS:
        return played_at >= now - timedelta(days=_PERIOD_DAYS[period])
    message = f"unknown period: {period}"
    raise ValueError(message)


def winner_tag(summary: MatchSummary) -> str:
    """The row colour of a duel: ``"blue"``, ``"red"`` or ``"draw"``."""
    return "draw" if summary.winner is None else summary.winner.value


def record_match_ids(
    summaries: Iterable[MatchSummary], records: Iterable[SoloRecord]
) -> set[int]:
    """The saved solo runs that hold a record, one per record.

    A record is held by the earliest saved run with its seed, its bot
    and its number of turns.
    """
    runs = [
        summary
        for summary in summaries
        if summary.mode is ModeKind.SOLO and summary.match_id is not None
    ]
    holders: set[int] = set()
    for record in records:
        matching = [
            run
            for run in runs
            if run.seed == record.seed
            and run.bots[Side.BLUE] == record.bot
            and run.solo_turns_used == record.turns_used
        ]
        if matching:
            earliest = min(matching, key=lambda run: run.played_at)
            if earliest.match_id is not None:
                holders.add(earliest.match_id)
    return holders


def sort_summaries(
    summaries: Iterable[MatchSummary], column: str, descending: bool
) -> list[MatchSummary]:
    """The matches ordered by one column.

    Args:
        summaries: The matches.
        column: A column of either table (``record`` is not sortable).
        descending: Largest first.

    Returns:
        A new, sorted list.

    Raises:
        KeyError: If ``column`` cannot be sorted by.
    """
    return sorted(summaries, key=_SORT_KEYS[column], reverse=descending)


def filter_summaries(
    summaries: Iterable[MatchSummary],
    mode: ModeKind | None,
    bot: str | None,
) -> list[MatchSummary]:
    """The matches of one mode and with one bot (on either side).

    ``None`` means "any" for both filters.
    """
    return [
        summary
        for summary in summaries
        if (mode is None or summary.mode is mode)
        and (bot is None or bot in summary.bots.values())
    ]


def bot_names(summaries: Iterable[MatchSummary]) -> list[str]:
    """Every bot that played, once, in alphabetical order.

    >>> summary = MatchSummary(
    ...     None, datetime(2026, 1, 1), ModeKind.DUEL, 1,
    ...     {Side.BLUE: "Hard", Side.RED: "Easy"}, None,
    ...     {Side.BLUE: 0, Side.RED: 0}, 0, None,
    ... )
    >>> bot_names([summary, summary])
    ['Easy', 'Hard']
    """
    names = {name for summary in summaries for name in summary.bots.values()}
    return sorted(names, key=str.casefold)
