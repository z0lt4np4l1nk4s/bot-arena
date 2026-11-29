"""The Play page: choose Duel or Solo, the bots and the map seed, then start.

The page knows nothing about matches: it calls the ``on_start`` and
``on_stop`` callbacks it was given, and the window tells it with
:meth:`PlayTab.set_running` whether a match is running.
"""

import random
import tkinter as tk
from collections.abc import Callable
from tkinter import ttk
from typing import Final

from arena.bots.source import BotSource
from arena.gui.formatting import (
    broken_bot_message,
    choice_label,
    solo_record_text,
)
from arena.gui.rounded import RoundedButton
from arena.gui.theme import MIDNIGHT
from arena.gui.widgets import Card, SegmentedSwitch, accept_only_digits
from arena.model.side import Side
from arena.model.state import ModeKind
from arena.rules import DEFAULT_RULES
from arena.storage.records import MatchSummary, SoloRecord

LARGEST_SEED: Final = 2**63 - 1
SEED_DIGITS: Final = len(str(LARGEST_SEED))
RANDOM_SEED_LIMIT: Final = 1_000_000
DEFAULT_BLUE: Final = "Medium (built-in)"
DEFAULT_RED: Final = "Easy (built-in)"
DUEL: Final = "Duel"
SOLO: Final = "Solo"
SOLO_GOAL: Final = (
    f"Collect all {DEFAULT_RULES.crystals_per_bot} crystals as fast as "
    "possible."
)
COMBO_WIDTH: Final = 28

StartCallback = Callable[[ModeKind, BotSource, BotSource | None, int], None]
FindRecord = Callable[[int], SoloRecord | None]


def parse_seed(text: str) -> int:
    """Read a map seed typed by the user.

    >>> parse_seed(" 17 ")
    17
    >>> parse_seed("-3")
    Traceback (most recent call last):
    ...
    ValueError: the seed must be a whole number from 0 to 9223372036854775807

    Raises:
        ValueError: If the text is not a whole number in the allowed range.
    """
    message = f"the seed must be a whole number from 0 to {LARGEST_SEED}"
    stripped = text.strip()
    if not (stripped.isascii() and stripped.isdigit()):
        raise ValueError(message)
    seed = int(stripped)
    if seed > LARGEST_SEED:
        raise ValueError(message)
    return seed


class PlayTab(ttk.Frame):
    """The form that starts a match."""

    def __init__(
        self,
        master: tk.Misc,
        list_bots: Callable[[], list[BotSource]],
        on_start: StartCallback,
        on_stop: Callable[[], None],
        solo_record: FindRecord,
    ) -> None:
        """Create the form.

        Args:
            master: The parent widget.
            list_bots: Returns every bot that can play, built-ins first.
            on_start: Called with the mode, both bots and the seed.
            on_stop: Called when the user stops the match.
            solo_record: Returns the best solo result for a seed, if any.
        """
        super().__init__(master, padding=32)
        self.list_bots = list_bots
        self.on_start = on_start
        self.on_stop = on_stop
        self.solo_record = solo_record
        self._sources: dict[str, BotSource] = {}
        self.seed_variable = tk.StringVar(self)
        self._build()
        self.seed_variable.trace_add("write", self._on_seed_changed)
        self.refresh_bots()
        self._new_random_seed()
        self.set_running(False)

    @property
    def mode(self) -> ModeKind:
        """The chosen mode."""
        solo = self.mode_switch.selected == SOLO
        return ModeKind.SOLO if solo else ModeKind.DUEL

    def refresh_bots(self) -> None:
        """Read the list of bots again, keeping the current choices."""
        self._sources = {
            choice_label(source): source for source in self.list_bots()
        }
        labels = list(self._sources)
        for combo, default in (
            (self.blue_combo, DEFAULT_BLUE),
            (self.red_combo, DEFAULT_RED),
            (self.solo_combo, DEFAULT_BLUE),
        ):
            combo.configure(values=labels)
            if combo.get() not in self._sources:
                combo.set(default if default in self._sources else "")
        # A solo run since the last visit may have set a new record.
        self._on_seed_changed()

    def play_again(self, summary: MatchSummary) -> None:
        """Choose the mode, bots and seed of a saved match and start it.

        Only one match runs at a time; while one does, nothing changes.
        """
        if self.start_button.instate(["disabled"]):
            self.show_error(
                "A match is already running; wait for it or stop it."
            )
            return
        labels = {
            source.name: label for label, source in self._sources.items()
        }
        missing = [
            name for name in summary.bots.values() if name not in labels
        ]
        if missing:
            self.show_error(
                f"{missing[0]} no longer exists, so the match cannot be "
                "played again."
            )
            return
        solo = summary.mode is ModeKind.SOLO
        self.mode_switch.select(SOLO if solo else DUEL)
        if solo:
            self.solo_combo.set(labels[summary.bots[Side.BLUE]])
        else:
            self.blue_combo.set(labels[summary.bots[Side.BLUE]])
            self.red_combo.set(labels[summary.bots[Side.RED]])
        self.seed_variable.set(str(summary.seed))
        self._on_start()

    def set_running(self, running: bool) -> None:
        """Allow starting a match only when none is running."""
        self.start_button.state(["disabled" if running else "!disabled"])
        if running:
            self.stop_button.grid()
        else:
            self.stop_button.grid_remove()

    def show_error(self, message: str) -> None:
        """Show a problem under the buttons."""
        self.message_label.configure(text=message, style="Error.TLabel")

    def show_info(self, message: str) -> None:
        """Show a note (e.g. the last result) under the buttons."""
        self.message_label.configure(text=message, style="Success.TLabel")

    def _build(self) -> None:
        """Title, mode switch, bot cards, seed, buttons and message."""
        ttk.Label(self, text="Start a match", style="Title.TLabel").grid(
            row=0, column=0, sticky="w", pady=(0, 16)
        )
        self.mode_switch = SegmentedSwitch(self, [DUEL, SOLO], self._on_mode)
        self.mode_switch.grid(row=1, column=0, sticky="w", pady=(0, 16))
        self._build_duel_cards()
        self._build_solo_card()
        self._build_seed_row()
        buttons = ttk.Frame(self)
        buttons.grid(row=4, column=0, sticky="w", pady=(20, 8))
        self.start_button = RoundedButton(
            buttons, "Start match", self._on_start, kind="accent"
        )
        self.start_button.grid(row=0, column=0, padx=(0, 8))
        self.stop_button = RoundedButton(
            buttons, "Stop", self.on_stop, kind="ghost"
        )
        self.stop_button.grid(row=0, column=1)
        self.message_label = ttk.Label(self, wraplength=640)
        self.message_label.grid(row=5, column=0, sticky="w")

    def _build_duel_cards(self) -> None:
        """The Blue and the Red bot side by side."""
        self.duel_cards = ttk.Frame(self)
        self.duel_cards.grid(row=2, column=0, sticky="w")
        blue = Card(self.duel_cards, "Blue bot", stripe=MIDNIGHT.blue)
        blue.grid(row=0, column=0, sticky="nsew")
        ttk.Label(self.duel_cards, text="vs", style="Muted.TLabel").grid(
            row=0, column=1, padx=14
        )
        red = Card(self.duel_cards, "Red bot", stripe=MIDNIGHT.red)
        red.grid(row=0, column=2, sticky="nsew")
        self.blue_combo = _bot_combo(blue.body)
        self.red_combo = _bot_combo(red.body)

    def _build_solo_card(self) -> None:
        """One bot, the goal and the record on the seed."""
        self.solo_card = Card(self, "Bot", stripe=MIDNIGHT.accent)
        self.solo_card.grid(row=2, column=0, sticky="w")
        self.solo_combo = _bot_combo(self.solo_card.body)
        self.goal_label = ttk.Label(
            self.solo_card.body, text=SOLO_GOAL, style="CardMuted.TLabel"
        )
        self.goal_label.pack(anchor="w", pady=(8, 0))
        self.record_label = ttk.Label(
            self.solo_card.body, style="CardMuted.TLabel"
        )
        self.record_label.pack(anchor="w")
        self.solo_card.grid_remove()

    def _build_seed_row(self) -> None:
        """The seed field and the Random button."""
        row = ttk.Frame(self)
        row.grid(row=3, column=0, sticky="w", pady=(16, 0))
        ttk.Label(row, text="Seed", style="Muted.TLabel").pack(
            side="left", padx=(0, 8)
        )
        self.seed_entry = ttk.Entry(
            row, width=22, textvariable=self.seed_variable
        )
        accept_only_digits(self.seed_entry, SEED_DIGITS)
        self.seed_entry.pack(side="left")
        self.random_button = RoundedButton(
            row, "Random", self._new_random_seed, kind="ghost"
        )
        self.random_button.pack(side="left", padx=8)

    def _on_mode(self, option: str) -> None:
        """Show one bot card in Solo and two in Duel, keeping the choice."""
        if option == SOLO:
            self.solo_combo.set(self.blue_combo.get())
            self.duel_cards.grid_remove()
            self.solo_card.grid()
            self.start_button.set_text("Start run")
        else:
            self.blue_combo.set(self.solo_combo.get())
            self.solo_card.grid_remove()
            self.duel_cards.grid()
            self.start_button.set_text("Start match")

    def _on_seed_changed(self, *_arguments: object) -> None:
        """Show the record of the typed seed, if it has one."""
        try:
            record = self.solo_record(parse_seed(self.seed_variable.get()))
        except ValueError:
            record = None
        self.record_label.configure(text=solo_record_text(record))

    def _new_random_seed(self) -> None:
        """Fill the seed field with a random seed."""
        self.seed_variable.set(str(random.randrange(RANDOM_SEED_LIMIT)))

    def _on_start(self) -> None:
        """Check the choices and ask for the match to start."""
        try:
            seed = parse_seed(self.seed_entry.get())
        except ValueError as error:
            self.show_error(f"Invalid seed: {error}")
            return
        red: BotSource | None = None
        if self.mode is ModeKind.SOLO:
            blue = self._sources.get(self.solo_combo.get())
        else:
            blue = self._sources.get(self.blue_combo.get())
            red = self._sources.get(self.red_combo.get())
            if red is None:
                blue = None
        if blue is None:
            self.show_error("Choose a bot for every side.")
            return
        broken = broken_bot_message([blue] if red is None else [blue, red])
        if broken is not None:
            self.show_error(broken)
            return
        self.message_label.configure(text="")
        self.on_start(self.mode, blue, red, seed)


def _bot_combo(parent: tk.Misc) -> ttk.Combobox:
    """A read-only drop-down list of bots inside a card."""
    combo = ttk.Combobox(parent, state="readonly", width=COMBO_WIDTH)
    combo.pack(anchor="w")
    return combo
