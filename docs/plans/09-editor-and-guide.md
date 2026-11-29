# Editor, Guide and Finishing Touches Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A modern editor that makes writing a bot easy: a searchable bot list with row actions, dark dialogs and templates, a check toast, type colours and PEP 8 help. Also a generated Guide page, History row actions and a date filter, rounded corners on our widgets, and coloured action tags in the match log.

**Architecture:** New small, tested units:
- `rounded` (rounded panel and button)
- `dialogs`
- `toast`
- `bot_list`
- `code_style` (pure style checks and tidy)
- `guide` (pure content generated from `arena.api` with `inspect`/`typing`) and `guide_page`
- `pills` (action tag images drawn with `PhotoImage.put`)

`EditorTab`, `CodeEditor`, `HistoryTab`, `MatchViewer` and `MainWindow` are rewired to use them. Everything stays tkinter/ttk with colours from `theme.MIDNIGHT`.

**Tech Stack:** Python 3.10 standard library (`tkinter`/`ttk`, `tokenize`, `inspect`, `typing`, `dataclasses`); `unittest` + `doctest`.

**Spec:** `docs/specs/03-editor-and-guide.md` (wins over `02` and `01`), `docs/specs/02-ui-redesign.md`, `docs/specs/01-bot-arena-design.md` §5–6.

## Global Constraints

- **Rules:** Python 3.10, standard library only, everything in English, full names, the rules in `CLAUDE.md` and `.claude/rules/`. TDD: failing test first.
- **Colours:** every colour comes from `arena.gui.theme`. `test_no_colour_literals_outside_theme` must stay green.
- **Icons:** vector icons only (`icons.py`), no emoji. The only text symbols allowed are ▶ ✕ ● (Segoe UI and DejaVu Sans have them).
- **Tkinter** only on the main thread. Every `after` timer is cancelled in `destroy`.
- **Existing behaviour stays:**
  - completion;
  - unsaved-change questions;
  - Check in a separate process, with the late-result guard;
  - read-only built-ins;
  - copy of a built-in;
  - the name rules.
- **Commit points:** run the `verify` skill, commit only with the whole suite green, lowercase plain-language messages, no AI attribution.
- **Ledger:** `.superpowers/sdd/09-editor-and-guide/` while running.
- **Review:** the `reviewer` agent runs once at the end, then one fix pass with a failing test per fix.
- **No screenshots:** the user said they run the app themselves at the end.

## Decisions this plan makes (spec silent or impossible as written)

1. **Text on our button:** `RoundedButton` is a Canvas, so its text is read and set through a `text` property and `set_text(text)`, not through `cget`/`configure`. Overriding Canvas's typed `configure` would break mypy strict. Callers and tests change accordingly.
2. **Dialog windows:** the windows keep the system frame; a `Toplevel` cannot be rounded portably. Their content and buttons are rounded.
3. **The 79 ruler:** it is a 1 px frame **placed over** the text widget. A `tk.Text` cannot draw behind its text.
4. **Tidy on unfinished code:** `tidy` raises `ValueError` when the code cannot be split into tokens. The editor then shows "Tidy needs code without syntax errors". Lines inside multi-line strings are never touched.
5. **Templates:** Empty is a new minimal bot that waits. Easy, Medium and Hard are copies of the built-ins (`copy_of_builtin`). The old nearest-crystal `TEMPLATE` is removed.
6. **Row actions:** `EditorTab` gets public `copy_bot(name)`, `rename_bot(name)` and `delete_bot(name)`, which the bot list calls; renaming or deleting the open bot behaves as today.
7. **Guide descriptions:** they come from Google-style `Attributes:` sections, added to the docstrings of the public API dataclasses. A test fails if a field has no description.
8. **Log action column:** it becomes the tree column `#0` (heading "Action"). The `action` data column is removed.

## Review Focus

1. **Renaming or deleting the open bot while it has unsaved changes:** asks first; Cancel changes nothing. → Task 8 `test_deleting_the_open_bot_with_changes_asks_first`.
2. **A search that hides the open bot:** the bot stays open and its row shows again when the search is cleared. "No bot matches" appears for an empty result. → Task 7 `test_search_hides_rows_and_shows_empty_message`, Task 8 `test_search_keeps_the_open_bot`.
3. **Tidy on code with whitespace inside a triple-quoted string, or on unfinished code:** the meaning never changes. → Task 5 `test_tidy_keeps_whitespace_inside_strings`, `test_tidy_refuses_untokenizable_code`.
4. **A check result arriving after switching to another bot:** no toast or marker on the wrong bot (today's guard, now for the toast). → Task 8 `test_late_check_result_shows_no_toast_on_another_bot`.
5. **Closing a dialog with the window's ×:** counts as Cancel. → Task 3 `test_closing_the_window_cancels`.

---

### Task 1: Rounded panel and rounded button

**Files:**
- Create: `src/arena/gui/rounded.py`, `tests/test_rounded.py`
- Modify: `src/arena/gui/icons.py` — new `IconName.COPY`, `RENAME`, `DELETE`, `CLOSE`, `SEARCH`, `GUIDE` (used by Tasks 6–9; `test_every_icon_fits_the_box` covers them)

**Interfaces:**
- Produces:
  - `RADIUS: Final = 8`.
  - `rounded_rectangle_points(left: float, top: float, right: float, bottom: float, radius: float) -> list[float]`: a flat point list for `create_polygon(..., smooth=True)`. The radius is clamped to half the shorter side. Doctest.
  - `class RoundedPanel(tk.Canvas)`:
    - `__init__(master, fill: str, background: str | None = None, padding: int = 10, radius: int = RADIUS)`. `background` is the colour around the corners; the default is `MIDNIGHT.background`.
    - `inner: tk.Frame`, placed with `create_window` and coloured `fill`. The canvas size follows the inner frame's requested size plus padding, and it redraws on `<Configure>`.
    - `fill: str` (property) and `set_fill(colour: str) -> None`, which also recolours `inner`.
  - `class RoundedButton(tk.Canvas)`:
    - `__init__(master, text: str, command: Callable[[], None], kind: Literal["accent", "ghost", "plain"] = "plain")`.
    - Colours:
      - accent: fill `accent`, text `background`;
      - ghost: fill `background`, outline `border`, text `muted`;
      - plain: fill `surface`, text `text`;
      - hover and pressed as in `theme._configure_buttons`;
      - disabled: fill `border` (accent) or unchanged with `disabled` text.
    - `text: str` (property), `set_text(text: str) -> None`.
    - `invoke() -> None` (does nothing when disabled).
    - `state(flags: Sequence[str]) -> None` (`"disabled"` / `"!disabled"`), `instate(flags: Sequence[str]) -> bool`.
    - `takefocus=1`. `<space>` and `<Return>` invoke; an accent outline shows while focused.
    - The size follows the text: font `BODY_FONT`; padding 16 × 7 (ghost and plain), 20 × 8 (accent).

- [ ] **Step 1: Write the failing tests:**
  - `test_points_form_a_closed_shape_inside_the_box` (every point lies within the box)
  - `test_radius_is_clamped_for_small_boxes`
  - `test_panel_follows_inner_size`: put a label in `inner`, `update_idletasks`; the canvas reqwidth is at least the label width + 2 × padding
  - `test_panel_set_fill_recolours_inner`
  - `test_button_invoke_calls_command`
  - `test_disabled_button_ignores_invoke_and_reports_state`
  - `test_button_text_can_change`
  - `test_space_key_invokes`: use `run_binding(button, "<space>")` from `gui_support`
  - `test_accent_button_uses_accent_fill`: `button.fill == MIDNIGHT.accent`
- [ ] **Step 2: Run** `cd tests && ../../venv/Scripts/python -m unittest test_rounded`. Expected: import error.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: pass. (Committed with Task 2.)

### Task 2: Round our widgets and use the rounded button everywhere

**Files:**
- Modify:
  - `src/arena/gui/widgets.py`:
    - `Card` becomes a `RoundedPanel` (fill `surface`). The stripe is drawn as a rounded shape in the stripe colour under a second rounded shape inset by 3 px on the stripe side. `body` and `title_label` are kept, `stripe` is removed, and `stripe_colour` is kept.
    - `SegmentedSwitch`: a rounded track (`surface`) holding one `RoundedPanel` per option; the selected one has fill `accent`. `labels` is kept.
    - `SideMenu` items become `RoundedPanel`s. `items: dict[str, RoundedPanel]`; check colours with `items[key].fill`.
  - `play_tab.py`, `series_tab.py`, `history_tab.py`: every `ttk.Button` becomes a `RoundedButton`. Accent stays accent and Ghost stays ghost.
  - The tests that used `cget("text")`, `.stripe` or `items[key].cget("background")`: `test_widgets.py`, `test_play_tab.py`, `test_series_tab.py`.

- [ ] **Step 1: Change the tests to the new interfaces and add:**
  - `test_card_is_rounded`: the card is a `RoundedPanel` and `fill == MIDNIGHT.surface`
  - `test_selected_segment_uses_accent`: the selected option's panel fill is `MIDNIGHT.accent`
  - `test_selected_item_uses_accent_background`: uses `.fill`
  - `test_no_ttk_buttons_left_on_pages`: walk the widget tree of a `MainWindow`; no `ttk.Button` remains (in `test_main_window.py`)
- [ ] **Step 2: Run** the four test modules. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the whole suite.** Expected: pass.
- [ ] **Step 5: Verify and commit:** `round the corners of cards, switches, menu items and buttons`.

### Task 3: Dark dialogs and bot templates

**Files:**
- Create: `src/arena/gui/dialogs.py`, `tests/test_dialogs.py`
- Modify:
  - `src/arena/bots/library.py`: templates; `TEMPLATE` removed;
  - `src/arena/gui/history_tab.py`, `src/arena/gui/main_window.py`: use the dialogs;
  - the tests that patch `messagebox` / `simpledialog` or import `TEMPLATE`.
- Test: `tests/test_library.py`, `tests/test_dialogs.py`

**Interfaces:**
- Produces (in `library.py`):
  - `TEMPLATE_NAMES: Final = ("Empty", "Easy", "Medium", "Hard")`
  - `EMPTY_TEMPLATE: Final[str]`: a docstring, an import of `Action, BotState`, and a class with `name` whose `decide` returns `Action.wait("thinking")`
  - `template_source(template: str, name: str) -> str`: raises `ValueError` for an unknown template
- Produces (in `dialogs.py`):
  - `@dataclass(frozen=True) class NewBot`: `name: str`, `template: str`
  - `class NameDialog(tk.Toplevel)`:
    - `__init__(parent, title: str, initial: str, validate: Callable[[str], str])`. `validate` returns the cleaned name or raises `ValueError`/`BotFileError`, whose text is shown in `error_label`.
    - `name_entry`, `accept()`, `cancel()`, `result: str | None`.
  - `class NewBotDialog(tk.Toplevel)`:
    - `__init__(parent, validate)`; `name_entry`; `template_switch` (a `SegmentedSwitch` over `TEMPLATE_NAMES`, Empty selected) with a muted one-line description per template;
    - `accept()`, `cancel()`, `result: NewBot | None`.
  - `class ConfirmDialog(tk.Toplevel)`: `__init__(parent, title: str, message: str, choices: Sequence[tuple[str, object]])`; buttons in order, the first one accent; `choose(index: int)`, `cancel()`, `result: object | None`.
  - All dialogs:
    - transient to the parent's toplevel and centred over it;
    - `grab_set()`;
    - Esc → `cancel()`, Return → `accept()` or the first choice;
    - `WM_DELETE_WINDOW` → `cancel()`;
    - the dark background and fonts of the theme.
  - The blocking helpers, which are what callers use and tests patch:
    - `ask_name(parent, title, initial, validate) -> str | None`
    - `ask_new_bot(parent, validate) -> NewBot | None`
    - `ask_yes_no(parent, title, message) -> bool`
    - `ask_save_changes(parent, name: str) -> bool | None`: choices Save → `True`, Don't save → `False`; Cancel → `None`
    - `show_error(parent, title, message) -> None`
    - Each builds the dialog, calls `parent.wait_window(dialog)` and returns `result`.

- [ ] **Step 1: Write the failing tests:**
  - `test_template_names`
  - `test_every_template_compiles_and_names_the_bot`: `compile(template_source(t, "my_bot"), ...)`, and `'name = "my_bot"'` is in the text
  - `test_unknown_template_is_rejected`
  - `test_name_dialog_returns_cleaned_name`
  - `test_name_dialog_shows_validation_error_and_stays_open`
  - `test_new_bot_dialog_defaults_to_empty`
  - `test_new_bot_dialog_returns_name_and_template`
  - `test_confirm_dialog_returns_chosen_value`
  - `test_escape_cancels`
  - `test_closing_the_window_cancels`: invoke the `WM_DELETE_WINDOW` protocol command
  - `test_dialog_is_dark`: background `MIDNIGHT.background`
  - History: patch `arena.gui.history_tab.ask_yes_no` instead of `messagebox`
- [ ] **Step 2: Run** `test_library test_dialogs test_history_tab test_main_window`. Expected: FAIL.
- [ ] **Step 3: Implement.**
  - History delete uses `ask_yes_no`.
  - `MainWindow._on_failed` uses `show_error`.
  - The editor keeps its old dialogs until Task 8.
- [ ] **Step 4: Run the whole suite.** Expected: pass.
- [ ] **Step 5: Verify and commit:** `add dark dialogs and bot templates`.

### Task 4: Type colours, readable selection, line spacing, gutter marks, ruler

**Files:**
- Modify: `src/arena/gui/syntax.py`, `src/arena/gui/theme.py` (`EDITOR_COLOURS["type"] = MIDNIGHT.accent_text`), `src/arena/gui/code_editor.py`
- Test: `tests/test_syntax.py`, `tests/test_code_editor.py`

**Interfaces:**
- Produces:
  - In `syntax.py`:
    - a new tag `"type"` (appended to `TAGS`);
    - `BUILTIN_TYPES: Final = frozenset({"int", "float", "str", "bool", "list", "dict", "tuple", "set", "frozenset", "bytes", "object", "type"})`, tagged `"type"` instead of `"builtin"`;
    - a name tagged `"type"` when it starts with an upper-case letter and contains a lower-case letter (so `ALL_CAPS` is untagged), and it is not after a dot and not right after `def`/`class` (that stays `"definition"`).
  - In `CodeEditor`:
    - `spacing1=3`, `spacing3=3` on both the text and the line numbers (they stay aligned);
    - `text_widget.tag_raise("sel")` after configuring the tags;
    - `set_line_marks(marks: Mapping[int, str]) -> None`: the value is `"error"` or `"warning"`. The gutter shows `● ` before the number of a marked line, red (`MIDNIGHT.error`) or yellow (`MIDNIGHT.golden`); the gutter width is 6.
    - `ruler: tk.Frame` (1 px, `MIDNIGHT.border`), placed at x = `padx + 79 × width of "0"` minus the horizontal scroll offset, and moved on every x scroll.
    - `go_to_line(line: int) -> None`: moves the cursor, shows the line and gives the text focus.

- [ ] **Step 1: Write the failing tests:**
  - `test_class_names_are_types`: `"x: BotState"` gives a `type` span on `BotState`
  - `test_builtin_types_are_types`
  - `test_all_caps_is_not_a_type`
  - `test_attribute_after_dot_is_not_a_type`
  - `test_class_definition_name_stays_definition`
  - `test_selection_is_above_token_colours`: `"sel"` is the last of `text_widget.tag_names()` order (Tk returns the priority order)
  - `test_lines_have_extra_spacing`
  - `test_line_marks_show_in_gutter`: after `set_line_marks({2: "error"})` the gutter line 2 starts with `●`
  - `test_ruler_sits_at_column_79`
  - `test_go_to_line_moves_the_cursor`
- [ ] **Step 2: Run** `test_syntax test_code_editor`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: pass. (Committed with Task 5.)

### Task 5: Style warnings and Tidy

**Files:**
- Create: `src/arena/gui/code_style.py`, `tests/test_code_style.py`
- Modify: `src/arena/gui/code_editor.py`
- Test: `tests/test_code_editor.py`

**Interfaces:**
- Produces (`code_style.py`, pure, with doctests):
  - `LINE_LIMIT: Final = 79`
  - `@dataclass(frozen=True) class StyleWarning`: `line: int`, `message: str`
  - `style_warnings(source: str) -> list[StyleWarning]`, sorted by line, with exactly these messages:
    - `"line is longer than 79 characters"`
    - `"tab in the indentation"`
    - `"whitespace at the end of the line"`
    - `"expected 2 blank lines before a top-level definition"`: a line starting at column 0 with `def `, `async def `, `class ` or `@`, unless the line above is a decorator. Comment lines directly above are skipped, then the blank lines are counted. No warning when only blank lines or nothing come before.
    - `"no newline at the end of the file"`: on the last line, for non-empty text.
    - Lines inside multi-line strings get no whitespace or tab warning. Their lines are found with `tokenize`; untokenizable code just skips this exclusion.
  - `tidy(source: str) -> str`:
    - removes trailing whitespace;
    - turns each leading tab into 4 spaces;
    - ends the text with exactly one `"\n"` (`""` stays `""`);
    - never touches lines inside multi-line strings;
    - raises `ValueError("code cannot be read")` when `tokenize` fails.
- Produces (`CodeEditor`):
  - `warnings: list[StyleWarning]`, worked out with the highlighting;
  - the gutter marks are the warnings plus the error line set by the owner;
  - `style_label` under the text: `""`, or `"2 style warnings · line 14: line is longer than 79 characters"` (`"1 style warning · …"`). A click calls `next_warning()`, which goes to the next warning after the cursor and wraps around;
  - `tidy() -> str | None`: replaces the text between edit separators, with `autoseparators` off, so one Ctrl+Z restores it. It returns an error message when `tidy` raises, else `None`.

- [ ] **Step 1: Write the failing tests:**
  - `test_long_line`
  - `test_tab_in_indentation`
  - `test_trailing_whitespace`
  - `test_two_blank_lines_before_top_level_def`
  - `test_decorated_def_is_checked_at_the_decorator`
  - `test_comment_above_def_is_skipped`
  - `test_missing_final_newline`
  - `test_clean_code_has_no_warnings`: the template sources from Task 3 are clean
  - `test_tidy_fixes_whitespace_tabs_and_final_newline`
  - `test_tidy_keeps_whitespace_inside_strings`
  - `test_tidy_refuses_untokenizable_code`
  - `test_tidy_twice_changes_nothing`
  - Editor:
    - `test_status_line_counts_warnings`
    - `test_next_warning_moves_and_wraps`
    - `test_tidy_is_undone_in_one_step`
    - `test_warning_marks_in_gutter`
- [ ] **Step 2: Run** `test_code_style test_code_editor`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the whole suite.** Expected: pass.
- [ ] **Step 5: Verify and commit** (Tasks 4 + 5): `colour types, space out lines and help with pep 8 in the editor`.

### Task 6: Check toast

**Files:**
- Create: `src/arena/gui/toast.py`, `tests/test_toast.py`

**Interfaces:**
- Produces: `class Toast(RoundedPanel)`
  - `__init__(master, on_line: Callable[[int], None])`. Not shown until used. The owner places it top-right: `place(relx=1.0, x=-16, y=12, anchor="ne")`.
  - `state: Literal["hidden", "checking", "success", "error"]`.
  - `show_checking() -> None`: "Checking…" with a spinner arc on a small canvas, advanced every `SPIN_MS = 80`.
  - `show_success(message: str) -> None`: green stripe and text. It hides after `SUCCESS_MS = 2500`.
  - `show_error(message: str, line: int | None) -> None`: red. It shows `line_label` "line N" (clicking it calls `on_line(N)`) and a `close_button` (✕ `IconButton`, new `IconName.CLOSE`). It stays.
  - `hide() -> None`. Every timer is cancelled on `hide`, on a new `show_*` and in `destroy`.

- [ ] **Step 1: Write the failing tests:**
  - `test_starts_hidden`
  - `test_checking_spins_until_replaced`: the spinner angle changes after `SPIN_MS`
  - `test_success_hides_by_itself`: use `wait_for` with `root.update`
  - `test_error_stays_and_closes_with_the_button`
  - `test_line_link_calls_back`: `click(toast.line_label)`
  - `test_new_check_replaces_an_error`
  - `test_destroy_cancels_timers`: no `after` info left for the toast
- [ ] **Step 2: Run** `test_toast`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: pass. (Committed with Task 8.)

### Task 7: Searchable bot list with row actions

**Files:**
- Create: `src/arena/gui/bot_list.py`, `tests/test_bot_list.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class BotEntry`: `name: str`, `builtin: bool`
  - `matching_bots(entries: Sequence[BotEntry], query: str) -> list[BotEntry]`: case-insensitive substring after `strip()`; an empty query matches all. Doctest.
  - `class BotList(ttk.Frame)`:
    - `__init__(master, on_open, on_copy, on_rename, on_delete)`. `on_open` takes a `BotEntry`; the other three take the name.
    - `search_entry` (Esc clears it); a scrolling area (Canvas + `ttk.Scrollbar`) of rows; `empty_label` "No bot matches"; `hint_label`.
    - `set_bots(entries: Sequence[BotEntry]) -> None`, `select(entry: BotEntry | None) -> None` (highlights it), `shown: list[BotEntry]`, `rows: dict[BotEntry, BotRow]`.
  - `class BotRow(RoundedPanel)`:
    - `name_label`; a built-in tag label "built-in";
    - `buttons: dict[str, IconButton]`, keys `"copy"` for built-ins and `"rename"`, `"delete"` for user bots;
    - a click on the row opens it;
    - a hover on a button writes its action into the list's `hint_label`.

- [ ] **Step 1: Write the failing tests:**
  - `test_matching_ignores_case_and_spaces`
  - `test_rows_show_builtins_first_with_tag`
  - `test_builtin_rows_offer_copy_user_rows_rename_and_delete`
  - `test_click_opens`: `click(row)`
  - `test_icon_buttons_call_back_with_the_name`
  - `test_search_hides_rows_and_shows_empty_message`
  - `test_escape_clears_the_search`
  - `test_selected_row_is_highlighted`
- [ ] **Step 2: Run** `test_bot_list`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: pass. (Committed with Task 8.)

### Task 8: The new Editor page

**Files:**
- Modify: `src/arena/gui/editor_tab.py`, `src/arena/gui/main_window.py` (passes `on_help`)
- Test: `tests/test_editor_tab.py`, `tests/test_main_window.py`

**Interfaces:**
- Consumes: Tasks 1, 3, 4, 5, 6, 7.
- Produces: `EditorTab(master, library, check, on_bots_changed, on_help: Callable[[], None])`.
  - **Left:** `new_button` (accent "+ New bot") over `bot_list: BotList`.
  - **Header:**
    - `title_label` (name and ● when changed);
    - `save_button` (accent, gridded only while `has_unsaved_changes`);
    - `check_button` (ghost), `tidy_button` (ghost);
    - `help_button` (`IconButton` GUIDE, calls `on_help`).
  - **Code:** `editor: CodeEditor`; `toast: Toast` over it.
  - **Messages:** `message_label` stays for file messages.
  - **Ctrl+S** saves.
  - **New bot:** `ask_new_bot` → `template_source`.
  - **Row actions:**
    - `copy_bot(name)` uses `ask_name` with initial `f"my_{name.lower()}"`;
    - `rename_bot(name)` uses `ask_name`;
    - `delete_bot(name)` uses `ask_yes_no`;
    - when the target is the open bot with unsaved changes, `confirm_discard` is asked first.
  - **Unsaved changes:** `confirm_discard` uses `ask_save_changes`.
  - **Check:**
    - `toast.show_checking()` while checking;
    - on success, `show_success(result.message)`;
    - on failure, `show_error(result.message, result.line)` plus the error mark and line;
    - the late-result guard also covers the toast.
  - **Tidy:** `editor.tidy()`; an error is shown in `message_label`.
  - The old `copy_button`, `rename_button`, `delete_button` and `simpledialog`/`messagebox` uses are removed.

- [ ] **Step 1: Rewrite `tests/test_editor_tab.py` to the new interfaces.**
  - Patch targets: `arena.gui.editor_tab.ask_new_bot`, `ask_name`, `ask_yes_no`, `ask_save_changes`.
  - `listed()` reads `[entry.name for entry in tab.bot_list.shown]`.
  - Keep every existing behaviour test, and add:
    - `test_save_button_only_with_changes`
    - `test_ctrl_s_saves`
    - `test_new_bot_from_each_template`
    - `test_copy_bot_from_its_row`
    - `test_deleting_the_open_bot_with_changes_asks_first`
    - `test_search_keeps_the_open_bot`
    - `test_check_shows_toast_and_marks_error_line`
    - `test_successful_check_shows_success_toast`
    - `test_late_check_result_shows_no_toast_on_another_bot`
    - `test_tidy_button_tidies`
    - `test_help_button_calls_on_help`
- [ ] **Step 2: Run** `test_editor_tab`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the whole suite.** Expected: pass.
- [ ] **Step 5: Verify and commit** (Tasks 6–8): `rebuild the editor around a searchable bot list and a check toast`.

### Task 9: Guide page

**Files:**
- Modify (docstrings only):
  - `src/arena/model/state.py`: add Google-style `Attributes:` sections to `BotState`, `PlayerState`, `OpponentView`, `Trap`, `Event`, `GameMap`;
  - `src/arena/model/geometry.py`: the same for `Position`.
- Create: `src/arena/gui/guide.py`, `src/arena/gui/guide_page.py`, `tests/test_guide.py`, `tests/test_guide_page.py`
- Modify: `src/arena/gui/main_window.py` (page `"guide"`, title "Guide", `IconName.GUIDE`, Ctrl+6; `editor_tab` `on_help` shows it)

**Interfaces:**
- Produces (`guide.py`, no widgets):
  - `@dataclass(frozen=True) class GuideBlock`: `kind: Literal["heading", "text", "code", "item"]`, `text: str`, `detail: str = ""`
  - `type_text(hint: object) -> str`: doctests for `int`, `Mapping[Position, int]`, `Position | None`, `tuple[Trap, ...]`; class names without the module
  - `attribute_descriptions(cls: type) -> dict[str, str]`: parses the `Attributes:` section
  - `guide_blocks() -> list[GuideBlock]`, in the order of spec §6:
    1. hand-written introduction (sections 1–3), with the rules' numbers read from `DEFAULT_RULES`;
    2. one heading per documented class, then an `item` per field, with `text` = `"name: type"` and `detail` = the description;
    3. `Action`'s class methods (signature and first docstring line);
    4. `Direction` and `EventKind` members;
    5. the functions in `arena.api.__all__` (signature and first line);
    6. tips.
- Produces (`guide_page.py`):
  - `class GuidePage(ttk.Frame)`:
    - `search_entry`;
    - `text: tk.Text`, read-only, with tags `heading` (`HEADING_FONT`), `code` (`CODE_FONT`, `accent_text`), `item`, `match` (background `accent_background`);
    - `search(query: str) -> int`: marks every match, shows the first and returns the count;
    - Return in the search runs it.

- [ ] **Step 1: Write the failing tests:**
  - `test_every_field_is_described`: every dataclass field of the documented classes has a non-empty description
  - `test_type_text`
  - `test_guide_lists_every_api_helper`: every function name in `arena.api.__all__` appears
  - `test_guide_lists_every_action`: `move`, `shoot`, `trap`, `wait`
  - `test_guide_uses_rules_numbers`: `str(DEFAULT_RULES.turn_time_limit_ms)` appears
  - `test_page_shows_headings_and_code`
  - `test_search_counts_and_marks_matches`
  - `test_empty_search_clears_marks`
  - Main window:
    - `test_guide_is_the_sixth_page`
    - `test_editor_help_opens_the_guide`
- [ ] **Step 2: Run** `test_guide test_guide_page test_main_window`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the whole suite.** Expected: pass.
- [ ] **Step 5: Verify and commit:** `add a guide page that explains how to write a bot`.

### Task 10: History row actions and date filter

**Files:**
- Modify: `src/arena/gui/history_table.py`, `src/arena/gui/history_tab.py`
- Test: `tests/test_history_table.py`, `tests/test_history_tab.py`

**Interfaces:**
- Produces:
  - `history_table.py`:
    - `PERIODS: Final = ("Any time", "Today", "Last 7 days", "Last 30 days")`;
    - `within_period(played_at: datetime, period: str, now: datetime) -> bool`. Today means the same date; the others mean `played_at >= now - timedelta(days=7 or 30)`. Raises `ValueError` for an unknown period. Doctest.
    - `ACTIONS: Final = ("open", "delete")` are appended to both column tuples; the row tuples end with `"▶"`, `"✕"`.
  - `HistoryTab`:
    - `date_combo` (default "Any time"), applied with the bot filter;
    - `act_on_cell(item: str, column: str) -> None`: `"open"` opens and `"delete"` deletes that row (with the confirm); the `<ButtonRelease-1>` handler maps the event with `identify_row`/`identify_column` onto it;
    - `open_button` and `delete_button` are removed.

- [ ] **Step 1: Write the failing tests:**
  - `test_within_period`: boundaries at exactly 7 days, and yesterday versus today
  - `test_unknown_period_is_rejected`
  - `test_rows_end_with_action_symbols`
  - `test_date_filter_limits_rows`
  - `test_open_cell_opens_that_row`
  - `test_delete_cell_asks_and_deletes_that_row`
  - Existing tests change from the buttons to `act_on_cell`.
- [ ] **Step 2: Run** `test_history_table test_history_tab`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the whole suite.** Expected: pass.
- [ ] **Step 5: Verify and commit:** `add row actions and a date filter to history`.

### Task 11: Coloured action tags in the match log

**Files:**
- Create: `src/arena/gui/pills.py`, `tests/test_pills.py`
- Modify:
  - `src/arena/gui/theme.py`: `ACTION_COLOURS: Final[Mapping[str, str]]` = move `MIDNIGHT.text`, shoot `"#fb923c"`, trap `"#c084fc"`, wait `MIDNIGHT.muted`;
  - `src/arena/gui/formatting.py`: `LogRow` gains `kind: str = "wait"`, set from the action's kind;
  - `src/arena/gui/match_viewer.py`.
- Test: `tests/test_formatting.py`, `tests/test_match_viewer.py`

**Interfaces:**
- Produces:
  - `pill_spans(width: int, height: int) -> list[tuple[int, int]]`: per pixel row, the first and last column inside a rounded pill. Doctest.
  - `pill_image(master: tk.Misc, colour: str, width: int = 18, height: int = 10) -> tk.PhotoImage`: transparent outside the pill.
  - `MatchViewer` log:
    - `show="tree headings"`; `#0` heading "Action", width 170, with `text` = the action and `image` = the pill of `row.kind`, or the error pill for a problem row;
    - data columns turn, bot, message, thinking;
    - the images are kept in `self._pills` so they are not collected.

- [ ] **Step 1: Write the failing tests:**
  - `test_pill_spans_are_symmetric_and_rounded`: the first and last rows are narrower than the middle
  - `test_pill_image_size`
  - `test_log_rows_carry_the_action_kind`
  - `test_log_rows_show_a_pill_per_action_kind`: the item image name equals that kind's pill
  - `test_problem_row_uses_the_error_pill`
  - Existing log tests change from the `action` column to `item(..., "text")`.
- [ ] **Step 2: Run** `test_pills test_formatting test_match_viewer`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the whole suite.** Expected: pass.
- [ ] **Step 5: Verify and commit:** `show a coloured tag for each action in the match log`.

### Task 12: Spec and review

- [ ] **Step 1: Update `docs/specs/01-bot-arena-design.md`:**
  - §5: the Guide page and rounded widgets;
  - §5.2: the log's action tags;
  - §5.3: the new editor (bot list, dialogs, templates, toast, type colours, PEP 8 help, Tidy);
  - §5.4: the History row actions and date filter;
  - §6: a pointer to the Guide;
  - §7.1: the new modules.
- [ ] **Step 2: Run the `reviewer` agent** on the plan's range. Give it the Review Focus and the ledger's rulings. Fix each Critical or Important finding with a failing test first; ledger the minors.
- [ ] **Step 3: Verify and commit:** `describe the new editor and guide in the spec` (plus fix commits).
  - Copy the ledger to `NTP/docs/notes/plan-09-ledger.md` and update `NTP/docs/notes/status.md`.
  - Ask the user before pushing.
