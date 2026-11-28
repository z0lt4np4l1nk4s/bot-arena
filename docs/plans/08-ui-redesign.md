# UI Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A dark "Midnight" window with a side menu and redesigned Play, Match Viewer, History and Series pages, plus a duel turn limit of 500.

**Architecture:** One palette and theme module (`arena.gui.theme`) configures ttk's built-in `clam` theme, named fonts and the option database. Every colour in the GUI comes from that module. Small custom widgets (`arena.gui.widgets`) cover what ttk cannot draw well: the side menu, a segmented switch and cards. They are drawn with tk frames, labels and the existing vector icons. The main window replaces `ttk.Notebook` with the side menu and a stack of pages, and keeps its public behaviour (`show_tab`, `current_tab`, `tab_titles`), so the rest of the code barely notices.

**Tech Stack:** Python 3.10 standard library (`tkinter`/`ttk`, `tkinter.font`, `ctypes` on Windows only); `unittest` + `doctest`.

**Spec:** `docs/specs/02-ui-redesign.md` (wins over `01`), `docs/specs/01-bot-arena-design.md` (sections 4.6, 5). Approved mockups: `.superpowers/brainstorm/2032-1795903422/content/` (`visual-style.html` B, `viewer-layout.html` B, `pages.html`). Where the text and a mockup differ, the text wins.

## Global Constraints

- Python 3.10, standard library only: no theme packages, no image files. The look must be the same on Windows and Linux.
- Everything in English, full names, the rules in `CLAUDE.md` and `.claude/rules/`. TDD: failing test first.
- tkinter only on the main thread. Pages are hidden, never destroyed, when another page is shown.
- No colour literal (`"#rrggbb"`) in `src/arena/gui/` outside `theme.py`. A test enforces this.
- Existing behaviour stays: live play, Stop, rewinding, animations, sounds, sorting, filters, open/delete, unsaved-change questions, and closing during a match or series.
- Commit points: run the `verify` skill, commit only with the whole suite green, lowercase plain-language messages, no AI attribution. Ledger in `.superpowers/sdd/08/` while running. The `reviewer` agent runs once at the end, then one fix pass with a failing test per fix.

## Decisions this plan makes (the spec leaves them to the builder)

1. **Named fonts:**
   - `ArenaTitle` 18 bold, `ArenaHeading` 12 bold, `ArenaBody` 10, `ArenaSmall` 9, `ArenaScore` 16 bold;
   - `ArenaCode` from `TkFixedFont`, size 10.
   - The text fonts use the family of `TkDefaultFont`.
   - The fonts are created once by `apply_theme` and reused if they already exist.
2. **ttk style names:**
   - labels: `Title.TLabel`, `Heading.TLabel`, `Muted.TLabel`, `Small.TLabel`, `Score.TLabel`, `Error.TLabel`, `Success.TLabel`, `Blue.TLabel`, `Red.TLabel`;
   - cards: `Card.TFrame`, `Card.TLabel`, `CardMuted.TLabel`;
   - side menu: `Sidebar.TFrame`;
   - buttons: `Accent.TButton`, `Ghost.TButton`;
   - plus `Treeview` row height 26.
3. **Window size:** the minimum size becomes 1100 × 700. The side menu is 170 px wide.
4. **Log panel:** it follows the viewer's width until the user clicks the Log button. It is open when the width is at least `LOG_WIDTH_THRESHOLD = 1400` px.
5. **Solo record mark:** for every solo record, the earliest saved solo match with the same seed, the same bot and `solo_turns_used == turns_used` is marked.
6. **Short date:**
   - `"28.11. 22:48"` in the current year;
   - `"28.11.2025 22:48"` otherwise.
7. **Dark editor colours** (the editor only gets new colours in this plan):
   - text `#e2e8f0` on background `#0f172a`;
   - selection `#334155`;
   - keyword `#c084fc`, built-in `#22d3ee`, string `#fcd34d`, comment `#64748b`, number `#fb923c`, definition `#60a5fa`;
   - error line `#7f1d1d`;
   - line numbers `#64748b` on `#111c33`.
8. **Map on the dark theme:**
   - canvas background `#0f172a`, floor `#172036`, grid `#1e293b`, walls `#334155`;
   - bases `#1e3a8a` (Blue) and `#7f1d1d` (Red), outlined in the side colour;
   - bot outline in the text colour.
   - Crystals, golden, the flash and the disabled marker keep today's colours.
9. **Icon buttons:**
   - background: surface;
   - hover: border colour;
   - pressed: accent background;
   - icon: text colour; disabled icon `#475569`.

## Review Focus

1. **A narrow window** (the minimum size): nothing overlaps, the map stays square and the log panel closes on its own until the user chooses. → Task 6 `test_log_follows_width_until_the_user_chooses`.
2. **A live match while the user is on another page:** returning to the viewer still shows it live, because pages are hidden, not destroyed. → Task 4 `test_switching_pages_keeps_a_live_match_live`.
3. **Duel ↔ Solo on Play:** the choices are kept, and Start stays disabled while a match runs. → Task 5 `test_mode_switch_keeps_choices`, `test_switching_mode_while_running_keeps_start_disabled`.
4. **A bot that disappears** (a user bot deleted in the Editor) while it is chosen on Play, Series or the History filter: it falls back to the default or "All bots", without errors. → Task 5 `test_removed_bot_falls_back_to_default`, Task 7 `test_filter_falls_back_when_bot_disappears`.
5. **Two solo runs with the same record turns:** only one is marked; an empty history shows empty tables in both views. → Task 7 `test_only_one_run_holds_the_record`, `test_empty_history_in_both_views`.

---

### Task 1: Duel turn limit 500

**Files:**
- Modify: `src/arena/rules.py` (`duel_max_turns` default 200 → 500)
- Modify: `docs/specs/01-bot-arena-design.md` (4.6 "after **500 turns**", the numbers line in section 4 "…, 500, 300, 100 ms", 5.2 "Turn 47 / 500")
- Test: `tests/test_rules.py`, `tests/test_modes.py`

- [ ] **Step 1: Change the tests.**
  - `tests/test_rules.py`: the defaults tuple expects `500` where it had `200`.
  - `tests/test_modes.py`:
    - `test_duel_ends_at_turn_200` becomes `test_duel_ends_at_turn_500` (`turn=500` is over, `turn=499` is not);
    - the two `max_turns` assertions expect `(0, 500)`.
- [ ] **Step 2: Run** `../venv/Scripts/python -m unittest tests.test_rules tests.test_modes`. Expected: FAIL on 200 ≠ 500.
- [ ] **Step 3: Change the default and the spec lines.**
- [ ] **Step 4: Run the whole suite.**
  - Any other test that silently relied on the default 200 gets explicit `Rules(duel_max_turns=...)` (keep tests fast). It must not get a changed expectation.
  - Record each such change in the ledger.
- [ ] **Step 5: Verify and commit:** `raise the duel turn limit to 500`.

### Task 2: Midnight theme and one palette

**Files:**
- Create: `src/arena/gui/theme.py`, `tests/test_theme.py`
- Modify (colours only, imported from the theme): `map_canvas.py`, `animations.py`, `icons.py`, `code_editor.py`, `completion_popup.py`, `editor_tab.py`, `play_tab.py`, `series_tab.py`, `match_viewer.py`, `history_tab.py`
- Modify: `tests/gui_support.py` (`hidden_root` calls `apply_theme` once on the shared root)

**Interfaces:**
- Produces (`arena.gui.theme`):
  - `@dataclass(frozen=True) class Palette` with `str` fields:
    - spec tokens: `background`, `surface`, `sidebar`, `sidebar_border`, `input`, `border`, `text`, `muted`, `accent`, `accent_text`, `accent_background`, `blue`, `blue_light`, `red`, `red_light`, `golden`, `error`, `success`, `disabled`;
    - map colours: `floor`, `grid`, `wall`, `blue_base`, `red_base`, `flash`.
  - `MIDNIGHT: Final[Palette]` with the values from spec section 5 and decisions 8–9.
  - `SIDE_COLOURS`, `SIDE_LIGHT_COLOURS`, `BASE_COLOURS: Final[Mapping[Side, str]]`.
  - `EDITOR_COLOURS: Final[Mapping[str, str]]` (decision 7, keys = today's `TAG_COLOURS` keys).
  - Font name constants `TITLE_FONT`, `HEADING_FONT`, `BODY_FONT`, `SMALL_FONT`, `SCORE_FONT`, `CODE_FONT: Final[str]` (decision 1).
  - `apply_theme(root: tk.Misc) -> None`:
    - selects `clam`;
    - creates or reuses the named fonts;
    - configures every style in decision 2 and the base styles (`TFrame`, `TLabel`, `TButton`, `TEntry`, `TCombobox`, `TSpinbox`, `Treeview`, `Treeview.Heading`, `TScrollbar`, `TProgressbar`, `Horizontal.TScale`);
    - sets the option database (`*TCombobox*Listbox.background/foreground/selectBackground/selectForeground`, `*Font`);
    - sets the root's background. Idempotent.
  - `use_dark_title_bar(window: tk.Tk | tk.Toplevel) -> bool`:
    - on Windows, sets DWM attribute 20 (immersive dark mode) on `GetParent(window.winfo_id())` through `ctypes`;
    - returns whether it worked. It returns `False` on other systems or on any `OSError`/`AttributeError`.
  - Existing names `SIDE_COLOURS`, `GOLDEN_COLOUR`, `CRYSTAL_COLOURS`, `CRYSTAL_OUTLINES`, `DISABLED_COLOUR` stay importable from `map_canvas` (animations and tests use them), now defined from the palette.

- [ ] **Step 1: Write the failing tests** in `tests/test_theme.py`:
  - `test_apply_theme_uses_clam`: `ttk.Style(root).theme_use() == "clam"`.
  - `test_accent_button_uses_the_accent`: `style.lookup("Accent.TButton", "background") == MIDNIGHT.accent`.
  - `test_treeview_is_dark`: `style.lookup("Treeview", "fieldbackground") == MIDNIGHT.surface`.
  - `test_named_fonts_exist`: every font constant is in `tkinter.font.names(root)`, and `TITLE_FONT` has size 18 and weight `"bold"`.
  - `test_apply_theme_twice_is_harmless`.
  - `test_dark_title_bar_never_raises`: it returns a `bool` for a `Toplevel`.
  - `test_no_colour_literals_outside_theme`: the regex `"#[0-9a-fA-F]{6}"` finds nothing in any `src/arena/gui/*.py` except `theme.py`.
- [ ] **Step 2: Run** `../venv/Scripts/python -m unittest tests.test_theme`. Expected: import error.
- [ ] **Step 3: Implement `theme.py`.** Then move every colour literal into it. `ERROR_COLOUR`/`INFO_COLOUR` in the pages become `MIDNIGHT.error`/`MIDNIGHT.success`, and `IconButton` takes its colours from the palette. Fonts given as tuples become the named fonts.
- [ ] **Step 4: Run the whole suite.** Expected: pass. Existing GUI tests only change if they asserted an old colour; update those to the palette value.
- [ ] **Step 5: Look at it.** Run the app (`..\venv\Scripts\python src\main.py`), take a screenshot of each tab as in the plan 7 screenshot script, and check it by eye. The dark map must stay readable, and the Combobox drop-down list must be dark. Fix what is unreadable.
- [ ] **Step 6: Verify and commit:** `switch the window to a dark theme with one palette`.

### Task 3: Side menu, segmented switch, card and menu icons

**Files:**
- Create: `src/arena/gui/widgets.py`, `tests/test_widgets.py`
- Modify: `src/arena/gui/icons.py`, `tests/test_icons.py`

**Interfaces:**
- Consumes: `MIDNIGHT`, font names (Task 2).
- Produces:
  - `IconName.VIEWER`, `IconName.EDITOR`, `IconName.HISTORY`, `IconName.SERIES`, `IconName.LOG` (new polygons in the 24-box).
  - `draw_icon(canvas: tk.Canvas, icon: IconName, size: int, colour: str, tag: str = "icon") -> None`: the drawing that `IconButton._draw` uses today, now shared.
  - `IconButton(..., background: str | None = None)`: the default is `MIDNIGHT.surface`.
  - `class SegmentedSwitch(tk.Frame)`:
    - `__init__(master, options: Sequence[str], on_change: Callable[[str], None], selected: str | None = None)` (the default is the first option);
    - `selected: str` (property);
    - `select(option: str) -> None`: highlights the option and calls `on_change` only when the choice changes; raises `ValueError` for an unknown option;
    - `labels: dict[str, tk.Label]`: a click on a label selects it.
  - `class Card(tk.Frame)`:
    - `__init__(master, title: str = "", stripe: str | None = None, stripe_side: Literal["top", "left"] = "top")`;
    - `title_label: tk.Label` (small upper-case muted text);
    - `body: tk.Frame` (where the caller puts content).
  - `class SideMenu(tk.Frame)`:
    - `__init__(master, on_select: Callable[[str], None])`;
    - `add_item(key: str, title: str, icon: IconName) -> None`;
    - `select(key: str) -> None` highlights the item without calling back; `invoke(key: str) -> None` selects it and calls `on_select(key)`;
    - `selected: str | None`, `titles: list[str]`;
    - `items: dict[str, tk.Frame]`;
    - a hover highlight on items that are not selected.

- [ ] **Step 1: Write the failing tests:**
  - `test_switch_calls_back_only_on_change`
  - `test_switch_click_selects`: generate `<Button-1>` on a label
  - `test_switch_rejects_unknown_option`
  - `test_selected_segment_uses_accent`: the label background is `MIDNIGHT.accent`
  - `test_card_has_title_and_body`
  - `test_card_stripe_colour`
  - `test_menu_lists_titles_in_order`
  - `test_menu_invoke_selects_and_calls_back`
  - `test_menu_select_does_not_call_back`
  - `test_selected_item_uses_accent_background`
  - in `test_icons.py`, `test_every_icon_fits_the_box` already covers the new icons, and `test_icon_button_uses_given_background` is new
- [ ] **Step 2: Run** `../venv/Scripts/python -m unittest tests.test_widgets tests.test_icons`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: pass. (Committed together with Task 4.)

### Task 4: Main window with the side menu

**Files:**
- Modify: `src/arena/gui/main_window.py`, `src/main.py` (`run_window` calls `use_dark_title_bar(root)` after `apply_theme(root)` and `root.update_idletasks()`)
- Test: `tests/test_main_window.py`

**Interfaces:**
- Consumes: `SideMenu`, `apply_theme`, `use_dark_title_bar`.
- Produces: `MainWindow` attributes and properties that stay the same:
  - `play_tab`, `viewer`, `editor_tab`, `history_tab`, `series_tab`;
  - `show_tab(tab: tk.Widget) -> None`, `current_tab: str` (`str(widget)` of the shown page);
  - `tab_titles: list[str]` (now `["Play", "Viewer", "Editor", "History", "Series"]`).

  New: `menu: SideMenu` (keys `"play"`, `"viewer"`, `"editor"`, `"history"`, `"series"`). Ctrl+1 … Ctrl+5 call `menu.invoke` for the pages in order. `MINIMUM_SIZE = (1100, 700)`.
  - The pages are gridded in one content cell and raised with `tkraise`.
  - `show_tab` raises the page, selects its menu item and runs today's `_on_tab_changed` refresh (Play and Series read the bots again; History reads the history again).

- [ ] **Step 1: Change and add the tests:**
  - `test_tabs_are_in_spec_order` expects the new titles.
  - `test_menu_click_shows_page`: `menu.invoke("history")`, then `current_tab == str(history_tab)`.
  - `test_ctrl_number_switches_page`: `event_generate("<Control-Key-3>")` on the window, then the editor is shown.
  - `test_switching_pages_keeps_a_live_match_live`: start a match (short rules), show History, show Viewer, then `viewer.is_live` is still true until it finishes.
  - The existing tests keep passing unchanged.
- [ ] **Step 2: Run** `../venv/Scripts/python -m unittest tests.test_main_window`. Expected: FAIL.
- [ ] **Step 3: Implement.** The `notebook` attribute is removed.
- [ ] **Step 4: Run the whole suite.** Expected: pass.
- [ ] **Step 5: Verify and commit** (Tasks 3 + 4): `replace the tabs with a side menu`.

### Task 5: Play page

**Files:**
- Modify: `src/arena/gui/play_tab.py`, `src/arena/gui/formatting.py`, `src/arena/gui/main_window.py` (passes `application.repository.solo_record`)
- Test: `tests/test_play_tab.py`, `tests/test_formatting.py`

**Interfaces:**
- Consumes: `SegmentedSwitch`, `Card`, the styles.
- Produces:
  - `solo_record_text(record: SoloRecord | None) -> str` in `formatting.py`: `""` for `None`, otherwise `"Best on this seed: 166 turns (Hard)."` (doctest).
  - `PlayTab(master, list_bots, on_start, on_stop, solo_record: Callable[[int], SoloRecord | None])`.
  - Widgets:
    - `mode_switch` (`"Duel"`, `"Solo"`), `blue_combo`, `red_combo`, `solo_combo`, `duel_cards: tk.Frame`, `solo_card: Card`;
    - `goal_label` ("Collect all 8 crystals as fast as possible."), `record_label`;
    - `seed_entry` (bound to a `StringVar` whose changes refresh `record_label`), `random_button` (Ghost);
    - `start_button` (Accent: "Start match" in Duel, "Start run" in Solo), `stop_button` (Ghost, gridded only while running: `winfo_manager() == ""` otherwise), `message_label`.
  - `mode: ModeKind` stays.
  - `show_error`/`show_info` use the `Error.TLabel`/`Success.TLabel` styles.
  - The radio buttons (`duel_button`, `solo_button`) are removed. Tests use `mode_switch.select("Solo")`.

- [ ] **Step 1: Write the failing tests:**
  - `test_solo_shows_one_bot_card`: after `select("Solo")`, `duel_cards.winfo_manager() == ""` and `solo_card.winfo_manager() != ""`.
  - `test_mode_switch_keeps_choices`:
    1. set Blue to Hard and Red to Easy;
    2. switch to Solo: `solo_combo.get() == "Hard (built-in)"`;
    3. change Solo to Medium and switch back to Duel: Blue is Medium and Red is still Easy.
  - `test_solo_start_passes_no_red_bot`.
  - `test_start_text_follows_mode`.
  - `test_record_line_shows_the_seed_record`: a stub `solo_record` returns a record for seed 5. Typing 5 shows the text; typing 6 or "abc" empties it.
  - `test_stop_is_shown_only_while_running`.
  - `test_switching_mode_while_running_keeps_start_disabled`.
  - `test_removed_bot_falls_back_to_default`: the bot list loses the chosen user bot, then `refresh_bots` gives the defaults.
  - In `test_formatting.py`: `test_solo_record_text`.
- [ ] **Step 2: Run** `../venv/Scripts/python -m unittest tests.test_play_tab tests.test_formatting`. Expected: FAIL.
- [ ] **Step 3: Implement** the layout as in `pages.html`:
  - title, switch, cards with "vs" between them, seed row, Start/Stop, message;
  - stripes: Blue `MIDNIGHT.blue`, Red `MIDNIGHT.red`, Solo `MIDNIGHT.accent`.
- [ ] **Step 4: Run the whole suite.** Expected: pass.
- [ ] **Step 5: Verify and commit:** `redesign the play page with a duel and solo switch`.

### Task 6: Match Viewer, layout B

**Files:**
- Create: `src/arena/gui/scoreboard.py`, `tests/test_scoreboard.py`
- Modify: `src/arena/gui/match_viewer.py`, `src/arena/gui/formatting.py`
- Test: `tests/test_match_viewer.py`, `tests/test_formatting.py`

**Interfaces:**
- Consumes: `Card`, `IconName.LOG`, `player_status`, `score_text`.
- Produces:
  - In `formatting.py`, with doctests:
    - `centre_score(state: GameState) -> str`: `"6 : 5"` in a duel, `""` in solo;
    - `delivered_text(state: GameState, side: Side) -> str`: `"6 / 8"`;
    - `match_info(mode: ModeKind, seed: int, state: GameState | None) -> str`: `"Duel · seed 972464"`, plus `" · golden crystal in play"` while it is;
    - `log_message(row: LogRow) -> str`: the problem text if there is one, otherwise the message.
  - `class Scoreboard(tk.Frame)` in `scoreboard.py`:
    - `__init__(master, rules: Rules)`;
    - `show(state: GameState | None, names: Mapping[Side, str], info: str) -> None`;
    - `cards: dict[Side, PlayerCard]`, `score_label`, `info_label`;
    - in solo the Red card is not gridded.
  - `class PlayerCard(Card)`: `name_label`, `delivered_label`, `status_label`; the stripe is on the left for Blue and on the right for Red.
  - `MatchViewer`:
    - New: `scoreboard`, `log_button: IconButton`, `log_open: bool` (property), `toggle_log() -> None` (the user's choice; from then on the width is ignored), `follow_width(width: int) -> None` (called from `<Configure>`; opens or closes by `LOG_WIDTH_THRESHOLD = 1400` until the user has chosen).
    - Unchanged: `start_live`, `add_turn`, `finish_live`, `show_recorded`, `clear`, `current_state`, the playback buttons, `turn_label`, `turn_slider`, `speed_slider`, `sound_button`, `map_canvas`, `log`, `is_live`, `match_id`, `playback`.
    - Removed: `title_label`, `score_label`, `status_labels` (now in the scoreboard).
  - `LOG_COLUMNS`: Turn 50, Bot 50, Action 110, Message (stretch), ms 50.
    - A row with a problem gets the `problem` tag (foreground `MIDNIGHT.error`), configured after the side tags so it wins.
    - `current` uses the `MIDNIGHT.accent_background` background.

- [ ] **Step 1: Write the failing tests:**
  - `test_centre_score`, `test_delivered_text`, `test_match_info_mentions_golden`, `test_log_message_prefers_problem` (formatting)
  - `test_duel_shows_two_cards_and_score`
  - `test_solo_hides_red_card`
  - `test_clear_empties_the_scoreboard`
  - `test_log_follows_width_until_the_user_chooses`: `follow_width(1000)` closes the log, `follow_width(1600)` opens it, `toggle_log()` closes it, and `follow_width(1600)` keeps it closed
  - `test_problem_row_shows_problem_text`: use a recorded match with a timeout, as the existing log tests do
  - every existing viewer test keeps passing; only references to removed labels are updated to the scoreboard
- [ ] **Step 2: Run** `../venv/Scripts/python -m unittest tests.test_scoreboard tests.test_match_viewer tests.test_formatting`. Expected: FAIL.
- [ ] **Step 3: Implement** the layout as in `viewer-layout.html` B:
  - row 0: the scoreboard (Blue card · score · Red card, with the info line under the score);
  - row 1: the map, centred and square, plus the log panel in column 1, gridded only while open;
  - row 2: the playback bar, with the hint label merged into the bar's right end.
- [ ] **Step 4: Run the whole suite.** Expected: pass.
- [ ] **Step 5: Verify and commit:** `put the map in the centre of the match viewer`.

### Task 7: History with Duel and Solo views

**Files:**
- Modify: `src/arena/gui/history_table.py`, `src/arena/gui/history_tab.py`
- Test: `tests/test_history_table.py`, `tests/test_history_tab.py`

**Interfaces:**
- Produces (`history_table.py`, pure, with doctests where the input is simple):
  - Columns:
    - `DUEL_COLUMNS = ("date", "blue", "red", "result", "turns", "seed")`;
    - `SOLO_COLUMNS = ("date", "bot", "turns", "seed", "record")`.
  - `short_date(played_at: datetime, now: datetime) -> str` (decision 6).
  - `duel_row(summary: MatchSummary, now: datetime) -> tuple[str, ...]`.
  - `solo_row(summary: MatchSummary, is_record: bool, crystals: int, now: datetime) -> tuple[str, ...]`:
    - turns: `"166"`, or `"did not finish, 5 / 8"`;
    - record: `"★ record"` or `""`.
  - `winner_tag(summary: MatchSummary) -> str`: `"blue"`, `"red"` or `"draw"`.
  - `record_match_ids(summaries: Iterable[MatchSummary], records: Iterable[SoloRecord]) -> set[int]` (decision 5).
  - `sort_summaries` gains the key `"bot"` (Blue's name).
  - `history_row`, `solo_record_row` and `COLUMNS` are removed.
- `HistoryTab`, with the same constructor:
  - `mode_switch` (`"Duel"`, `"Solo"`), `bot_combo`, `open_button`, `delete_button`;
  - `duel_table`, `solo_table`, `table` (property: the shown one);
  - `refresh`, `sort_by`, `open_selected`, `delete_selected` keep their behaviour for the shown view.
  - Tags: `blue` → `MIDNIGHT.blue_light`, `red` → `MIDNIGHT.red_light`, `draw` → `MIDNIGHT.muted`.
  - `mode_combo` and `records_table` are removed.

- [ ] **Step 1: Write the failing tests:**
  - `test_short_date_this_year_and_other_year`
  - `test_duel_row`
  - `test_solo_row_finished_and_not`
  - `test_winner_tag`
  - `test_record_match_ids_marks_earliest_matching_run`
  - `test_only_one_run_holds_the_record`
  - `test_switch_shows_solo_view`: solo matches only, the star on the record
  - `test_duel_rows_coloured_by_winner`: the item tags
  - `test_open_and_delete_work_in_solo_view`
  - `test_filter_falls_back_when_bot_disappears`
  - `test_empty_history_in_both_views`
  - Existing sorting, filter and open tests are updated to the new columns. Tests of the removed functions are deleted.
- [ ] **Step 2: Run** `../venv/Scripts/python -m unittest tests.test_history_table tests.test_history_tab`. Expected: FAIL.
- [ ] **Step 3: Implement** as in `pages.html`:
  - the switch on the left;
  - the filter, Open (Ghost) and Delete (Ghost) on the right;
  - one table per view in the same cell, the hidden one `grid_remove`d.
- [ ] **Step 4: Run the whole suite.** Expected: pass.
- [ ] **Step 5: Verify and commit:** `split history into duel and solo views`.

### Task 8: Series page

**Files:**
- Modify: `src/arena/gui/series_tab.py`, `src/arena/gui/formatting.py`
- Test: `tests/test_series_tab.py`, `tests/test_formatting.py`

**Interfaces:**
- Produces:
  - In `formatting.py`, with doctests:
    - `bot_result_detail(bot: BotSummary) -> str`: `"2 draws · 1 loss · 75% wins · 7.4 delivered · 3.1 ms · 0 errors · 0 timeouts"` (singular for 1);
    - `series_result_text(summary: SeriesSummary) -> str`: `"8 : 9, 3 draws"`;
    - `series_leader(summary: SeriesSummary) -> str | None`: the name with more wins, or `None` if equal.
  - `class SeriesResultCard(Card)`: `show(bot: BotSummary | None, leading: bool) -> None`, with `name_label`, `wins_label` ("9 W", accent when leading) and `detail_label`.
  - `SeriesTab`, with the same constructor:
    - settings row of Cards: `first_combo`, `second_combo`, `matches_spinbox`, `seed_entry` + `random_button`; then `start_button` (Accent, "Run series");
    - progress row: `progress`, `progress_label`, `stop_button` (Ghost, gridded only while running);
    - `message_label`, `result_cards: tuple[SeriesResultCard, SeriesResultCard]`;
    - a "Series history" heading and `history_table` (columns Date, First, Second, Matches, Start seed, Result);
    - selecting a history row shows that saved series in the cards (`show_saved(summary: SeriesSummary) -> None`).
  - `results_table` is removed.

- [ ] **Step 1: Write the failing tests:**
  - `test_bot_result_detail`, `test_series_result_text`, `test_series_leader` (formatting)
  - `test_cards_show_both_bots_after_a_run`: replaces the `results_table` assertions in the existing tests
  - `test_leader_wins_in_accent`
  - `test_history_heading_says_series_history`
  - `test_history_shows_start_seed`
  - `test_selecting_history_row_shows_its_result`
  - `test_stop_is_shown_only_while_running`
  - existing tests are kept, adjusted to the cards
- [ ] **Step 2: Run** `../venv/Scripts/python -m unittest tests.test_series_tab tests.test_formatting`. Expected: FAIL.
- [ ] **Step 3: Implement** as in `pages.html`.
- [ ] **Step 4: Run the whole suite.** Expected: pass.
- [ ] **Step 5: Verify and commit:** `redesign the series page with result cards and series history`.

### Task 9: Spec, screenshots, review

**Files:**
- Modify: `docs/specs/01-bot-arena-design.md`:
  - section 5 intro: side menu instead of `ttk.Notebook`, dark theme, see `02`;
  - 5.1 to 5.5: the redesigned pages, in short;
  - 7.1: the `theme`, `widgets` and `scoreboard` modules.

- [ ] **Step 1: Update the spec.**
- [ ] **Step 2: Take screenshots for the user.** Use a scratchpad script like plan 7's `show_series.py`:
  - Play Duel and Play Solo;
  - the Viewer during a live duel at 1300 px (log closed) and at 1600 px (log open);
  - the Viewer in solo;
  - History Duel and History Solo;
  - Series after a 10-match run;
  - the Editor.

  Show them to the user and note their remarks in the ledger.
- [ ] **Step 3: Run the `reviewer` agent** on the whole plan's changes. Fix each finding with a failing test first.
- [ ] **Step 4: Verify and commit:** `describe the redesigned window in the spec` (plus the fix commits). Copy the ledger to `NTP/docs/notes/plan-08-ledger.md` and update `NTP/docs/notes/status.md`.
