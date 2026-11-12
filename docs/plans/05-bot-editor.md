# Bot Editor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An Editor tab where the user writes, checks and manages their own bots: a code editor with line numbers and syntax highlighting, a Check button that loads the bot in a separate process and marks the error line, and New / Copy / Save / Rename / Delete for the files in `user_bots/`.

**Architecture:** Three parts without widgets: syntax highlighting as a pure function over `tokenize` (`arena.gui.syntax`), file management of user bots (`arena.bots.library.UserBotLibrary`), and checking a bot's text in its own process (`arena.runtime.bot_check`, built on `BotProcess`). Two thin widgets use them: `CodeEditor` (text, line numbers, highlighting, error line) and `EditorTab` (bot list, buttons, messages). The check runs in a background thread and the tab polls its future with `after`, so a slow or hanging bot never freezes the window. The window asks before unsaved changes are lost.

**Tech Stack:** Python 3.10 standard library (`tokenize`, `keyword`, `builtins`, `io`, `re`, `inspect`, `tempfile`, `concurrent.futures`, `tkinter`, `tkinter.simpledialog`, `tkinter.messagebox`); `unittest` + `doctest`.

**Spec:** `docs/specs/01-bot-arena-design.md` (sections 5.3, 6.1, 7.2, 7.6).

## Global Constraints

- Python 3.10, standard library only, everything in English (also every label and message), full names. Rules in `CLAUDE.md` and `.claude/rules/` apply to every task.
- Dependencies: `gui → application/runtime/storage/bots → engine → model`. Only `arena.gui` imports `tkinter`.
- **User code never runs in the window's process.** Highlighting only tokenizes; Check compiles (no execution) and then loads the bot in a separate process.
- GUI tests use `tests/gui_support.py` (`hidden_root`) and never open real dialogs: `simpledialog.askstring`, `messagebox.askyesno` and `messagebox.askyesnocancel` are patched. File tests work in a temporary folder.
- Commit points: run the `verify` skill, then commit with a lowercase plain-language message. The `reviewer` agent runs once at the end of the plan.
- Run one test file: `../venv/Scripts/python -m unittest discover -s tests -p "test_<name>.py" -v` (from `Projekt/`).

## Decisions this plan makes (spec is silent)

1. **Bot names:** a name is the file name without `.py`: a letter followed by up to 39 letters, digits or underscores (`^[A-Za-z][A-Za-z0-9_]{0,39}$`). It may not equal a built-in bot's name, ignoring case (`easy`, `HARD`), and may not already exist. So a name can never point outside `user_bots/`.
2. **Check uses the text in the editor**, saved or not: the text is compiled first (a syntax error is reported at once, without starting a process), then written to a temporary folder under the bot's name and started with `BotProcess` (the same loading, time limit and error lines as in a match). The saved file is not touched.
3. **Built-in bots** are listed first with `(built-in)` after the name, shown read-only with their real source, and cannot be saved, renamed, deleted or checked. **Copy** makes a user bot from any bot: for a built-in, the `register_builtin` import and decorator are removed and the class's `name = "..."` is set to the new name, so the copy loads like any user bot.
4. **New bot** starts from a template: a short, working bot that walks to the nearest crystal and back home, with comments pointing to `arena.api`.
5. **Unsaved changes:** the title shows `my_bot.py *` while there are unsaved changes. Selecting another bot, creating, copying or deleting while there are unsaved changes, and closing the window, ask "Save changes to my_bot?" with Yes / No / Cancel.
6. **Renaming or deleting** a user bot does not change the history: saved matches keep the name the bot had when it played. The Play tab reads the bot list again after every change.
7. **`user_bots/` is the user's data**, like `arena.db`: it is created on the first save and is listed in `.gitignore`.
8. **Highlighting** runs 150 ms after the last change (not on every key press), over the whole text. Tags: `keyword` (`keyword.kwlist`), `builtin` (public names of the `builtins` module), `string`, `comment`, `number`, `definition` (the name after `def` or `class`). Half-typed code (an open string or bracket) highlights everything up to the problem and never raises.
9. **Editing comfort:** Tab inserts four spaces, Enter keeps the indentation of the line above, the font is the system's fixed-width font (`TkFixedFont`).

## Review Focus

1. Half-typed or broken code (an unterminated string, an open bracket, bad indentation, a stray tab) must never raise from highlighting or line numbers. → Task 1, `test_unterminated_string_highlights_up_to_it`, `test_open_bracket_does_not_raise`, `test_bad_indentation_does_not_raise`.
2. A bot that hangs or crashes while being loaded must not freeze or crash the window during Check; the buttons stay usable and the result arrives later. → Task 4, `test_check_runs_in_the_background`; Task 3, `test_crash_at_import_reports_line`.
3. Unsaved changes are never lost without asking: switching bots, New, Copy, Delete and closing the window. → Task 4, `test_switching_with_unsaved_changes_asks`, `test_cancel_keeps_the_current_bot`; Task 5, `test_closing_with_unsaved_changes_asks`.
4. Names must never reach outside `user_bots/` or overwrite anything: `../x`, `a/b`, empty, spaces, a built-in name, an existing name. → Task 2, `test_invalid_names_are_rejected`, `test_existing_name_is_rejected`.
5. Built-in bots must stay untouched, and a copy of each must load as a user bot. → Task 2, `test_copy_of_every_builtin_loads`; Task 4, `test_builtin_bot_is_read_only`.

---

### Task 1: Syntax highlighting

**Files:**
- Create: `src/arena/gui/syntax.py`
- Test: `tests/test_syntax.py`

**Interfaces:**
- Produces (pure, doctests):
  - `@dataclass(frozen=True) class Span`: `tag: str`, `start: tuple[int, int]`, `end: tuple[int, int]` (tokenize's (line, column), lines from 1).
  - `TAGS: Final = ("keyword", "builtin", "string", "comment", "number", "definition")`.
  - `highlight_spans(source: str) -> list[Span]`: in text order; uses `tokenize.generate_tokens(io.StringIO(source).readline)`; stops quietly at `tokenize.TokenError`, `IndentationError` or `SyntaxError` and returns what it found. `NAME` tokens are `keyword`, `definition` (right after `def`/`class`) or `builtin`; `STRING`, `COMMENT`, `NUMBER` map to their tags.

- [ ] **Step 1: Write the failing tests**: `test_keywords_and_builtins` (`"if len(x): pass"` → `keyword` at (1,0)-(1,2), `builtin` at (1,3)-(1,6), `keyword` `pass`), `test_strings_comments_and_numbers`, `test_triple_quoted_string_spans_lines`, `test_definition_names` (`def go():` and `class MyBot:` mark `go` and `MyBot`), `test_true_false_none_are_keywords`, `test_plain_names_are_not_marked`, `test_unterminated_string_highlights_up_to_it`, `test_open_bracket_does_not_raise`, `test_bad_indentation_does_not_raise`, `test_empty_text`.
- [ ] **Step 2: Run**; expected: import error.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run**; expected: pass.

---

### Task 2: User bot library

**Files:**
- Create: `src/arena/bots/library.py`
- Modify: `src/arena/errors.py` (add `BotFileError(ArenaError)`), `src/arena/application.py` (`Application.library: UserBotLibrary`, built from `settings.user_bots_folder`; `bot_sources` uses it), `.gitignore` (`user_bots/`)
- Test: `tests/test_bot_library.py`, `tests/test_application.py` (existing tests keep passing)

**Interfaces:**
- Produces in `library.py`:
  - `NAME_PATTERN: Final = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,39}")` (used with `fullmatch`); `TEMPLATE: Final[str]` (decision 4).
  - `class UserBotLibrary`: `__init__(self, folder: Path)`; `names(self) -> list[str]` (the stem of every `.py` file, also one whose name breaks the rules, sorted ignoring case; empty if the folder is missing; `Application.bot_sources` lists the same files); `path_of(self, name: str) -> Path`; `read(self, name: str) -> str`; `create(self, name: str, text: str) -> Path` (checks the name, creates the folder if needed, refuses an existing file); `save(self, name: str, text: str) -> None` (UTF-8, `\n` line endings); `rename(self, old: str, new: str) -> None`; `delete(self, name: str) -> None`; `check_name(self, name: str) -> str` (returns the stripped name or raises).
  - All failures raise `BotFileError(message)` with a sentence for the user (e.g. `"a bot named 'my_bot' already exists"`, `"'hard' is the name of a built-in bot"`, `"a bot name starts with a letter and has only letters, digits and _"`).
  - `builtin_source(name: str) -> str`: the source of the built-in bot's module (`inspect.getsourcefile` of the class from `builtin_bots()`).
  - `copy_of_builtin(source: str, new_name: str) -> str`: pure, doctest; drops every line that is `from arena.bots.registry import register_builtin` or `@register_builtin`, and replaces the first class-level `name = "..."` with `name = "<new_name>"`.

- [ ] **Step 1: Write the failing tests** (temporary folder): `test_names_are_sorted_and_missing_folder_is_empty`, `test_create_read_save_rename_delete`, `test_create_makes_the_folder`, `test_invalid_names_are_rejected` (`""`, `" "`, `"../x"`, `"a/b"`, `"my bot"`, `"1bot"`, `"x" * 41`, `"bot.py"`), `test_builtin_names_are_rejected_ignoring_case`, `test_existing_name_is_rejected` (create and rename), `test_missing_bot_is_an_error` (read, rename, delete), `test_template_is_a_working_bot` (save the template, `load_bot_class`, create it and call `decide` on a real `Duel` start view: returns an `Action`), `test_copy_of_every_builtin_loads` (for each built-in: `copy_of_builtin(builtin_source(name), "copy")` saved and loaded with `load_bot_class`; the class's `name` is `"copy"`; the text has no `register_builtin`), `test_saved_text_uses_unix_line_endings`.
- [ ] **Step 2: Run**; expected: import error.
- [ ] **Step 3: Implement**; wire `Application.library`.
- [ ] **Step 4: Run** the whole suite; expected: pass.
- [ ] **Step 5: Commit point A**: `highlight python code and manage user bot files`

---

### Task 3: Checking a bot in its own process

**Files:**
- Create: `src/arena/runtime/bot_check.py`
- Test: `tests/test_bot_check.py`

**Interfaces:**
- Consumes: `BotProcess`, `BotSource.from_file`, `BotLoadError`, `Rules`.
- Produces:
  - `@dataclass(frozen=True) class CheckResult`: `ok: bool`, `message: str`, `line: int | None = None`. Success message: `"Bot 'my_bot' is ready to play."`
  - `check_bot_text(name: str, text: str, rules: Rules) -> CheckResult`: blocking; `compile(text, f"{name}.py", "exec")` first (a `SyntaxError` gives its `lineno` and `msg`, no process); then writes `text` to `<temporary folder>/<name>.py`, starts a `BotProcess` with `rules`, stops it, removes the folder. A `BotLoadError` becomes a failed result with its `reason` and `line`.

- [ ] **Step 1: Write the failing tests**: `test_good_bot_is_ready` (the library template), `test_syntax_error_reports_line_without_a_process` (line 3; patch `BotProcess` to fail if used), `test_crash_at_import_reports_line` (`x = 1\nraise ValueError("boom")\n` → line 2, message contains `ValueError`), `test_missing_bot_class_is_reported`, `test_two_bot_classes_are_reported`, `test_temporary_files_are_removed` (patch `tempfile.mkdtemp` to a known folder; it does not exist afterwards).
- [ ] **Step 2: Run**; expected: import error.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run**; expected: pass.

---

### Task 4: Code editor widget and Editor tab

**Files:**
- Create: `src/arena/gui/code_editor.py`, `src/arena/gui/editor_tab.py`
- Test: `tests/test_code_editor.py`, `tests/test_editor_tab.py`

**Interfaces:**
- Consumes: `highlight_spans`, `TAGS`, `UserBotLibrary`, `builtin_source`, `copy_of_builtin`, `TEMPLATE`, `CheckResult`, `BotFileError`.
- Produces:
  - `class CodeEditor(ttk.Frame)`: `__init__(self, master: tk.Misc, on_change: Callable[[], None] = lambda: None)`; property `text: str` (get without the final newline Tk adds; set replaces everything, clears the modified flag and the error line, highlights at once); property `modified: bool`; `mark_saved() -> None`; `set_read_only(read_only: bool) -> None`; `show_error_line(line: int | None) -> None` (tag `error_line`, red background `#f8d0d0`, scrolls to it); `highlight_now() -> None`; widgets `text_widget: tk.Text` and `line_numbers: tk.Canvas` (one text item per visible line, redrawn on scroll, change and resize). Colours: keyword `#7c3aed`, builtin `#0e7490`, string `#a16207`, comment `#6b7280` italic, number `#b45309`, definition `#1d4ed8` bold.
  - `CheckFunction: TypeAlias = Callable[[str, str], CheckResult]` (name, text).
  - `class EditorTab(ttk.Frame)`: `__init__(self, master: tk.Misc, library: UserBotLibrary, check: CheckFunction, on_bots_changed: Callable[[], None])` (all injected; `MainWindow` passes `lambda name, text: check_bot_text(name, text, rules)`); `refresh()`; `select_bot(name: str) -> None`; `confirm_discard() -> bool` (decision 5: Yes saves, No discards, Cancel returns `False`); property `current_name: str | None`; property `has_unsaved_changes: bool`.
  - Widgets the tests use: `bot_list: ttk.Treeview` (item id = bot name; built-ins tagged `builtin`), `editor: CodeEditor`, `title_label`, `message_label`, `new_button`, `copy_button`, `save_button`, `rename_button`, `delete_button`, `check_button`. Buttons that do not apply are disabled (Save/Rename/Delete/Check for built-ins).
  - Check: submits `check(name, text)` to a `ThreadPoolExecutor(max_workers=1)` owned by the tab, disables Check, shows `"Checking..."`, polls the future every 100 ms with `after`; the result shows in `message_label` (green or red) and marks the error line. The executor is shut down in `destroy()` without waiting.
  - Names are asked with `simpledialog.askstring(title, prompt, parent=self)`; a `BotFileError` is shown in `message_label` and nothing changes.

- [ ] **Step 1: Write the failing tests**.
  - Code editor (hidden root): `test_text_round_trip`, `test_line_numbers_follow_the_text` (5 lines → 5 numbers after `update`), `test_highlighting_tags_keywords` (`tag_ranges("keyword")` covers `def`), `test_error_line_is_marked_and_cleared`, `test_read_only_ignores_typing` (an `<Key>` event or `insert` through the widget's bound handler does not change the text), `test_tab_inserts_four_spaces`, `test_modified_flag`.
  - Editor tab (hidden root, temporary library, a fake check function): `test_lists_builtins_first_then_user_bots`, `test_builtin_bot_is_read_only` (its source is shown, Save/Rename/Delete/Check disabled), `test_new_bot_from_template` (patched `askstring` → `"my_bot"`: file exists with the template, it is selected, `on_bots_changed` called), `test_invalid_new_name_shows_error`, `test_save_writes_the_file`, `test_copy_builtin_creates_user_copy`, `test_rename_keeps_the_text`, `test_delete_asks_and_removes`, `test_check_shows_error_line` (fake check returns `CheckResult(False, "NameError: x", 3)`), `test_check_runs_in_the_background` (a fake check that waits on a `threading.Event`: right after pressing Check the tab still answers (`select_bot` works) and Check is disabled; after setting the event and pumping, the result is shown and Check is enabled), `test_switching_with_unsaved_changes_asks` (patched `askyesnocancel` → `True` saves, `False` discards), `test_cancel_keeps_the_current_bot`.
- [ ] **Step 2: Run**; expected: import errors.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the whole suite; expected: pass.
- [ ] **Step 5: Commit point B**: `edit and check bots in the window`

---

### Task 5: Editor in the main window

**Files:**
- Modify: `src/arena/gui/main_window.py` (Editor tab between Match Viewer and History, as in the spec; `on_bots_changed` → `play_tab.refresh_bots()`; `close()` first calls `editor_tab.confirm_discard()` and stays open on Cancel), `docs/specs/01-bot-arena-design.md` (5.3: name rules, Check uses the editor's text, unsaved-changes question, `user_bots/` ignored by git)
- Test: `tests/test_main_window.py`

**Interfaces:**
- Consumes: `EditorTab`, `check_bot_text`, `Application.library`.

- [ ] **Step 1: Write the failing tests**: `test_tabs_are_in_spec_order` (Play, Match Viewer, Editor, History), `test_new_bot_appears_in_play_tab` (create a bot through the Editor tab with patched `askstring`; the Play tab's Blue list contains it), `test_closing_with_unsaved_changes_asks` (Cancel → window stays open; No → it closes and the file is unchanged), `test_check_from_the_window_uses_a_real_process` (template text: the message says ready, within 15 s).
- [ ] **Step 2: Run**; expected: failures.
- [ ] **Step 3: Implement**; update the spec.
- [ ] **Step 4: Run** the whole suite; expected: pass. By hand: write a bot from the template, break it (syntax error, then an error at import), check, fix, save, play it against Easy, copy Hard, rename and delete.
- [ ] **Step 5: Commit point C**: `add the bot editor to the window`

---

### Task 6: Code completion (added at the user's request)

**Files:**
- Create: `src/arena/gui/completion.py`, `src/arena/gui/completion_popup.py`
- Modify: `src/arena/gui/code_editor.py` (open the popup after `.` and on Ctrl+Space)
- Test: `tests/test_completion.py`, `tests/test_completion_popup.py`

**Interfaces:**
- Produces (pure, no tkinter, in `completion.py`):
  - `@dataclass(frozen=True) class Completion`: `text: str`, `detail: str` (a signature or the first line of the docstring).
  - `completions(source: str, line: int, column: int) -> list[Completion]`: looks at the word before the cursor. After a dot, the expression before it is resolved through a fixed table of what a bot sees: `state` → `BotState`, `state.me` → `PlayerState`, `state.opponent` → `OpponentView`, `state.map` → `GameMap`, `state.rules` → `Rules`, `Action` → its constructors, `Direction` → its members, `Position` → its fields; simple assignments in the file (`me = state.me`) are followed one level. Members come from the dataclass fields and public methods and properties (introspection). Without a dot: keywords, built-ins, the names `arena.api` exports and the names already used in the file. Only names that start with the typed part (ignoring case) are listed, sorted, at most 50.
- Produces in `completion_popup.py`: `class CompletionPopup`: a borderless `tk.Toplevel` with a `Listbox` and a detail line under the cursor; Up/Down choose, Enter or Tab insert the rest of the word, Escape or clicking elsewhere closes it, typing filters it again.

- [ ] **Step 1: Write the failing tests**: `test_members_of_state`, `test_members_of_state_me`, `test_action_constructors_with_signatures`, `test_direction_members`, `test_assignment_is_followed` (`me = state.me` then `me.`), `test_prefix_filters_ignoring_case`, `test_names_without_a_dot` (keywords, `len`, `next_step`, and a name defined in the file), `test_unknown_object_gives_nothing`, `test_broken_code_does_not_raise`; popup (hidden root): `test_dot_opens_the_popup`, `test_enter_inserts_the_choice`, `test_escape_closes`, `test_typing_filters`, `test_read_only_editor_has_no_popup`.
- [ ] **Step 2: Run**; expected: import errors.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the whole suite; expected: pass. By hand: type `state.me.` and `Action.` in a new bot.
- [ ] **Step 5: Commit point D**: `suggest names while writing a bot`
- [ ] **Step 6:** Final review (reviewer agent on the whole plan), fix pass with a failing test per fix, ledger to `../docs/notes/plan-05-ledger.md`, update `../docs/notes/status.md` and `../docs/ai-contributions.md`, ask the user before pushing.
