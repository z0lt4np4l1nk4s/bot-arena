"""The Match Viewer page: watch a match live or step through a replay.

The scoreboard runs across the top, the map is in the middle with the
playback bar below it, and the turn log is a panel on the right that
opens on wide windows or with the Log button. Which turn is shown is
decided by a :class:`~arena.gui.playback.Playback`; this widget only
draws it.
"""

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk
from typing import Final

from arena.gui.animations import EffectAnimator, animation_duration_ms
from arena.gui.effects import turn_effects
from arena.gui.formatting import log_message, log_rows, match_info
from arena.gui.icons import IconButton, IconName
from arena.gui.map_canvas import MapCanvas
from arena.gui.pills import pill_image
from arena.gui.playback import (
    DEFAULT_SPEED,
    SPEED_RANGE,
    Playback,
    make_jump_to,
    tick_delay_ms,
)
from arena.gui.scoreboard import Scoreboard
from arena.gui.sounds import SilentSoundPlayer, SoundEffects
from arena.gui.theme import ACTION_COLOURS, MIDNIGHT, SIDE_LIGHT_COLOURS
from arena.gui.widgets import AutoScrollbar
from arena.model.side import Side
from arena.model.state import GameState, ModeKind
from arena.rules import Rules
from arena.storage.records import MatchSummary, RecordedMatch, TurnRecord

LOG_COLUMNS: Final = (
    ("bot", "Bot", 50),
    ("message", "Message", 200),
    ("thinking", "ms", 50),
)
# The log panel opens by itself when the viewer is at least this wide.
LOG_WIDTH_THRESHOLD: Final = 1400
ACTION_WIDTH: Final = 170
NO_MATCH: Final = "No match selected"
# Characters; enough for the longest button description.
HINT_WIDTH: Final = 24
PROBLEM_COLOUR: Final = MIDNIGHT.error
CURRENT_BACKGROUND: Final = MIDNIGHT.accent_background


class MatchViewer(ttk.Frame):
    """Shows one match at a time, live or recorded."""

    def __init__(
        self,
        master: tk.Misc,
        rules: Rules,
        sounds: SoundEffects | None = None,
    ) -> None:
        """Create an empty viewer.

        Args:
            master: The parent widget.
            rules: The rules of the matches that will be shown.
            sounds: Plays the sounds of a turn; silent if not given.
        """
        super().__init__(master, padding=8)
        self.rules = rules
        self.sounds = (
            sounds if sounds is not None else SoundEffects(SilentSoundPlayer())
        )
        self.is_live = False
        self.match_id: int | None = None
        self.playback: Playback | None = None
        self._initial: GameState | None = None
        self._records: list[TurnRecord] = []
        self._jumps: dict[str, Callable[[], None]] = {}
        self._rows_of_turn: dict[int, list[str]] = {}
        self._speed = DEFAULT_SPEED
        self._moving_slider = False
        self._timer: str | None = None
        self._refresh_pending: str | None = None
        self._shown_turn: int | None = None
        self._names: dict[Side, str] = {}
        self._mode = ModeKind.DUEL
        self._seed = 0
        self._log_open = False
        self._log_chosen = False
        self.scoreboard = Scoreboard(self, rules)
        self.scoreboard.grid(
            row=0, column=0, columnspan=2, sticky="ew", pady=(0, 10)
        )
        self._build_map()
        self._build_log()
        self._build_controls()
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.bind("<Configure>", self._on_resize)
        self.clear()
        self._schedule_tick()

    def start_live(
        self, summary: MatchSummary, initial_state: GameState
    ) -> None:
        """Begin showing a match that is being played right now."""
        self._reset(summary, initial_state)
        self.is_live = True
        self.playback = Playback(initial_state.max_turns, playing=True)
        self._refresh()

    def add_turn(self, record: TurnRecord) -> None:
        """Add a turn of the live match."""
        if self.playback is None:
            return
        self._append(record)
        self.playback.add_turn()
        # New turns only change the controls (the shown turn stays until
        # the next tick), so turns that arrive together update them once.
        if self._refresh_pending is None:
            self._refresh_pending = self.after_idle(self._refresh_live)

    def finish_live(
        self, match: RecordedMatch, match_id: int | None = None
    ) -> None:
        """The live match ended; ``match_id`` is its id in the history."""
        if self.playback is None:
            return
        missing = len(self._records)
        for record in match.turns[missing:]:
            self._append(record)
            self.playback.add_turn()
        self.playback.finish()
        self.is_live = False
        self.match_id = match_id
        self._refresh()

    def show_recorded(self, match: RecordedMatch) -> None:
        """Show a finished match from the start, paused."""
        self._reset(match.summary, match.initial_state)
        for record in match.turns:
            self._append(record)
        self.playback = Playback(
            match.initial_state.max_turns,
            available=len(match.turns),
            finished=True,
        )
        self.match_id = match.summary.match_id
        self._refresh()

    def clear(self) -> None:
        """Show no match at all."""
        self._reset(None, None)
        self.playback = None
        self.map_canvas.draw(None)
        self.scoreboard.show(None, {}, NO_MATCH)
        self.turn_label.configure(text="Turn 0 / 0")
        self._set_controls_enabled(False)

    def destroy(self) -> None:
        """Stop the timers and animations before the widget goes away."""
        for timer in (self._timer, self._refresh_pending):
            if timer is not None:
                self.after_cancel(timer)
        self._timer = self._refresh_pending = None
        self.animator.cancel()
        super().destroy()

    def current_state(self) -> GameState | None:
        """The state of the turn being shown."""
        if self.playback is None:
            return None
        return self._state_at(self.playback.current)

    def _state_at(self, turn: int) -> GameState | None:
        """The state after ``turn`` (0 is the start of the match)."""
        if self._initial is None or turn < 0:
            return None
        return self._initial if turn == 0 else self._records[turn - 1].state

    @property
    def log_open(self) -> bool:
        """Whether the log panel is shown."""
        return self._log_open

    def toggle_log(self) -> None:
        """Open or close the log; from now on the width no longer decides."""
        self._log_chosen = True
        self._set_log_open(not self._log_open)

    def follow_width(self, width: int) -> None:
        """Open the log on wide viewers, close it on narrow ones.

        Only until the user opens or closes it with the button.
        """
        if not self._log_chosen:
            self._set_log_open(width >= LOG_WIDTH_THRESHOLD)

    def _set_log_open(self, open_log: bool) -> None:
        """Show or hide the log panel."""
        self._log_open = open_log
        if open_log:
            self.log_panel.grid()
        else:
            self.log_panel.grid_remove()

    def _on_resize(self, event: "tk.Event[tk.Misc]") -> None:
        """The viewer changed size."""
        self.follow_width(event.width)

    def _build_map(self) -> None:
        """The map in the middle; it stays square and centred."""
        self.map_canvas = MapCanvas(self, self.rules)
        self.map_canvas.grid(row=1, column=0, sticky="nsew")
        self.animator = EffectAnimator(self.map_canvas)

    def _build_controls(self) -> None:
        """The playback bar: buttons, turn, sliders, sound and the log."""
        controls = tk.Frame(self, background=MIDNIGHT.surface)
        controls.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        self.buttons: list[IconButton] = []
        self.first_button = self._button(
            controls, IconName.FIRST, "First turn", self._on_first
        )
        self.previous_button = self._button(
            controls, IconName.PREVIOUS, "Previous turn", self._on_previous
        )
        self.play_button = self._button(
            controls, IconName.PLAY, "Play or pause", self._on_toggle
        )
        self.next_button = self._button(
            controls, IconName.NEXT, "Next turn", self._on_next
        )
        self.last_button = self._button(
            controls, IconName.LAST, "Newest turn", self._on_last
        )
        self.turn_label = ttk.Label(
            controls, width=16, anchor="center", style="Card.TLabel"
        )
        self.turn_label.pack(side="left", padx=8)
        self.turn_slider = ttk.Scale(
            controls, from_=0, to=1, command=self._on_turn_slider
        )
        self.turn_slider.pack(side="left", fill="x", expand=True)
        ttk.Label(controls, text="Speed", style="CardMuted.TLabel").pack(
            side="left", padx=(12, 4)
        )
        lowest, highest = SPEED_RANGE
        self.speed_slider = ttk.Scale(
            controls,
            from_=lowest,
            to=highest,
            length=110,
            command=self._on_speed_slider,
        )
        self.speed_slider.set(DEFAULT_SPEED)
        self.speed_slider.pack(side="left")
        self.sound_button = self._button(
            controls, IconName.SOUND_ON, "Sound on or off", self._on_sound
        )
        self.log_button = self._button(
            controls, IconName.LOG, "Show or hide the log", self.toggle_log
        )
        # Sound and the log can be switched even when no match is shown.
        self.buttons.remove(self.sound_button)
        self.buttons.remove(self.log_button)

    def _button(
        self,
        parent: tk.Misc,
        icon: IconName,
        tooltip: str,
        command: Callable[[], None],
    ) -> IconButton:
        """An icon button; its tooltip says what it does."""
        button = IconButton(parent, icon, command, tooltip)
        button.pack(side="left", padx=2)
        self.buttons.append(button)
        return button

    def _build_log(self) -> None:
        """The turn log panel: a row per turn, its bots' actions below."""
        frame = ttk.Frame(self, padding=(10, 0, 0, 0))
        frame.grid(row=1, column=1, sticky="nsew")
        self.log_panel = frame
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        self.log = ttk.Treeview(
            frame,
            columns=[name for name, _, _ in LOG_COLUMNS],
            show="tree headings",
            selectmode="browse",
        )
        # The tree column comes first: it holds the turn, and below it
        # (indented) each bot's action with its coloured pill; only the
        # tree column can show an image.
        self.log.heading("#0", text="Turn", anchor="w")
        self.log.column("#0", width=ACTION_WIDTH, stretch=False)
        self.pills = {
            kind: pill_image(self, colour)
            for kind, colour in ACTION_COLOURS.items()
        }
        self.pills["problem"] = pill_image(self, PROBLEM_COLOUR)
        for name, heading, width in LOG_COLUMNS:
            self.log.heading(name, text=heading)
            self.log.column(name, width=width, stretch=name == "message")
        for side in Side:
            self.log.tag_configure(
                side.value, foreground=SIDE_LIGHT_COLOURS[side]
            )
        self.log.tag_configure("problem", foreground=PROBLEM_COLOUR)
        self.log.tag_configure("current", background=CURRENT_BACKGROUND)
        self.log.tag_configure("turn", foreground=MIDNIGHT.muted)
        scrollbar = AutoScrollbar(
            frame, orient="vertical", command=self.log.yview
        )
        self.log.configure(yscrollcommand=scrollbar.set)
        self.log.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.log.bind("<<TreeviewSelect>>", self._on_log_select)
        frame.grid_remove()

    def _reset(
        self, summary: MatchSummary | None, initial: GameState | None
    ) -> None:
        """Forget the shown match and empty the log."""
        self.is_live = False
        self.match_id = None
        self._shown_turn = None
        self.animator.cancel()
        self._initial = initial
        self._records = []
        self._jumps = {}
        self._rows_of_turn = {}
        self.log.delete(*self.log.get_children())
        if summary is not None:
            self._names = dict(summary.bots)
            self._mode, self._seed = summary.mode, summary.seed
            self.scoreboard.show(
                initial,
                self._names,
                match_info(self._mode, self._seed, initial),
            )

    def _append(self, record: TurnRecord) -> None:
        """Remember a turn; its log rows wait until it has been shown."""
        self._records.append(record)

    def _reveal_log(self, furthest: int) -> None:
        """Add the log rows of the turns shown so far, and no further."""
        logged = len(self._rows_of_turn)
        for record in self._records[logged:furthest]:
            self._log_turn(record)

    def _log_turn(self, record: TurnRecord) -> None:
        """Add a turn row and, below it, a row per bot."""
        parent = self.log.insert(
            "", "end", text=f"Turn {record.turn}", open=True, tags=["turn"]
        )
        self._rows_of_turn[record.turn] = [parent]
        self._jumps[parent] = self._jump_callback(record.turn)
        for row in log_rows(record):
            # Only one colour tag per row: Tk lets the tag created first
            # win, so a side tag would hide the problem colour.
            tags = ["problem"] if row.problem else [row.side.value]
            pill = self.pills["problem" if row.problem else row.kind]
            item = self.log.insert(
                parent,
                "end",
                text=f" {row.action}",
                image=pill,
                values=(
                    row.side.name.capitalize(),
                    log_message(row),
                    row.thinking_ms,
                ),
                tags=tags,
            )
            self._rows_of_turn[record.turn].append(item)
            self._jumps[item] = self._jump_callback(row.turn)

    def action_rows(self) -> list[str]:
        """The log rows of the bots' actions, turn after turn."""
        return [
            item
            for turn in self.log.get_children()
            for item in self.log.get_children(turn)
        ]

    def _jump_callback(self, turn: int) -> Callable[[], None]:
        """Show ``turn`` when its log row is selected."""

        def jump() -> None:
            if self.playback is not None:
                make_jump_to(self.playback, turn)()
                self._refresh()

        return jump

    def _refresh_live(self) -> None:
        """Update the controls for the live turns that arrived together."""
        self._refresh_pending = None
        self._refresh()

    def _refresh(self, animate: bool = False) -> None:
        """Update the controls, and draw the shown turn if it changed.

        The map and the log are left alone while the shown turn stays the
        same, so a running animation and the user's place in the log are
        not disturbed by new live turns.

        Args:
            animate: Play the turn's effects if the view moved exactly one
                turn forward (playing, live or the next button).
        """
        state = self.current_state()
        playback = self.playback
        if state is None or playback is None:
            return
        self._reveal_log(playback.furthest)
        if playback.current != self._shown_turn:
            self._show_turn(state, playback.current, animate)
        self.turn_label.configure(text=playback.label)
        self.play_button.set_icon(
            IconName.PAUSE if playback.playing else IconName.PLAY
        )
        self._set_controls_enabled(True)
        self._moving_slider = True
        try:
            # Only as far as already shown: the slider's length would
            # otherwise tell how long a live match runs.
            self.turn_slider.configure(to=max(1, playback.furthest))
            self.turn_slider.set(playback.current)
        finally:
            self._moving_slider = False

    def _show_turn(self, state: GameState, turn: int, animate: bool) -> None:
        """Draw a newly shown turn: map, effects, score and log row."""
        self.map_canvas.draw(state)
        self._play_effects(state, turn, animate)
        self.scoreboard.show(
            state, self._names, match_info(self._mode, self._seed, state)
        )
        self._highlight_turn(turn)

    def _play_effects(
        self, state: GameState, turn: int, animate: bool
    ) -> None:
        """Animate and sound a one-turn step; stop animations otherwise."""
        previous_turn, self._shown_turn = self._shown_turn, turn
        previous = self._state_at(turn - 1)
        duration = animation_duration_ms(tick_delay_ms(self._speed))
        one_step = previous_turn == turn - 1 and previous is not None
        if not animate or not one_step or previous is None or not duration:
            self.animator.cancel()
            return
        effects = turn_effects(previous, state)
        self.animator.play(effects, duration)
        self.sounds.play(effects)

    def _highlight_turn(self, turn: int) -> None:
        """Mark the log rows of ``turn`` and scroll them into view."""
        for item in self.log.tag_has("current"):
            tags = self.log.item(item, "tags")
            self.log.item(item, tags=[tag for tag in tags if tag != "current"])
        rows = self._rows_of_turn.get(turn, [])
        for item in rows:
            tags = self.log.item(item, "tags")
            self.log.item(item, tags=[*tags, "current"])
        if rows:
            self.log.see(rows[0])

    def _set_controls_enabled(self, enabled: bool) -> None:
        """Enable or disable the playback buttons and the turn slider."""
        for button in self.buttons:
            button.set_enabled(enabled)
        self.turn_slider.state(["!disabled"] if enabled else ["disabled"])

    def _navigate(
        self, move: Callable[[Playback], None], animate: bool = False
    ) -> None:
        """Apply a playback move and redraw."""
        if self.playback is not None:
            move(self.playback)
            self._refresh(animate)

    def _on_first(self) -> None:
        self._navigate(Playback.first)

    def _on_previous(self) -> None:
        self._navigate(Playback.previous)

    def _on_toggle(self) -> None:
        self._navigate(Playback.toggle)

    def _on_next(self) -> None:
        self._navigate(Playback.next, animate=True)

    def _on_last(self) -> None:
        self._navigate(Playback.last)

    def _on_turn_slider(self, value: str) -> None:
        """The user moved the turn slider."""
        if self._moving_slider or self.playback is None:
            return
        turn = round(float(value))
        if turn != self.playback.current:
            self._navigate(lambda playback: playback.jump(turn))

    def _on_speed_slider(self, value: str) -> None:
        """The user changed the playback speed."""
        self._speed = round(float(value))

    def _on_sound(self) -> None:
        """Switch the sound on or off."""
        self.sounds.enabled = not self.sounds.enabled
        self.sound_button.set_icon(
            IconName.SOUND_ON if self.sounds.enabled else IconName.SOUND_OFF
        )

    def _on_log_select(self, _event: object) -> None:
        """Jump to the turn of the selected log row."""
        for item in self.log.selection():
            jump = self._jumps.get(item)
            if jump is not None:
                jump()

    def _schedule_tick(self) -> None:
        """Call :meth:`_on_tick` after one turn's time at the speed."""
        self._timer = self.after(tick_delay_ms(self._speed), self._on_tick)

    def _on_tick(self) -> None:
        """Move forward while playing, then wait for the next tick."""
        if self.playback is not None and self.playback.tick():
            self._refresh(animate=True)
        elif self.playback is not None and not self.playback.playing:
            self.play_button.set_icon(IconName.PLAY)
        self._schedule_tick()
