"""The Editor page: write, check and manage the user's bots.

The bots are listed on the left (built-ins first, read-only) with a
search and the actions of each bot in its row; the code is on the
right. Check runs in a background thread (it starts the bot in its own
process), so the window keeps working, and a toast shows how it went.
Unsaved changes are never dropped without asking.
"""

import tkinter as tk
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from tkinter import ttk
from typing import Final, TypeAlias

from arena.bots.library import (
    UserBotLibrary,
    builtin_source,
    copy_of_builtin,
    template_source,
    with_bot_name,
)
from arena.bots.registry import builtin_bots
from arena.errors import BotFileError
from arena.gui.bot_list import BotEntry, BotList
from arena.gui.code_editor import CodeEditor
from arena.gui.dialogs import (
    ask_name,
    ask_new_bot,
    ask_save_changes,
    ask_yes_no,
)
from arena.gui.icons import IconButton, IconName
from arena.gui.rounded import RoundedButton
from arena.gui.theme import HEADING_FONT, MIDNIGHT
from arena.gui.toast import Toast
from arena.runtime.bot_check import CheckResult

CheckFunction: TypeAlias = Callable[[str, str], CheckResult]

CHECK_POLL_MS: Final = 100
# The draft shown when no bot is chosen: it can be saved as a bot.
DRAFT_TITLE: Final = "New bot (not saved yet)"
DRAFT_NAME: Final = "my_bot"


class EditorTab(ttk.Frame):
    """The bots on the left, the code of the chosen one on the right."""

    def __init__(
        self,
        master: tk.Misc,
        library: UserBotLibrary,
        check: CheckFunction,
        on_bots_changed: Callable[[], None],
        on_help: Callable[[], None],
    ) -> None:
        """Create the page.

        Args:
            master: The parent widget.
            library: The user's bot files.
            check: Checks a bot's name and text (runs in a background
                thread).
            on_bots_changed: Called after a bot was created, renamed or
                deleted.
            on_help: Called to open the guide on writing bots.
        """
        super().__init__(master, padding=16)
        self.library = library
        self.check = check
        self.on_bots_changed = on_bots_changed
        self.on_help = on_help
        self.current_name: str | None = None
        self._current_is_builtin = False
        self._executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="bot-check"
        )
        self._check_future: Future[CheckResult] | None = None
        self._checked_name: str | None = None
        self._check_timer: str | None = None
        self._build()
        self.refresh()
        self._show_nothing()

    @property
    def has_unsaved_changes(self) -> bool:
        """Whether the shown user bot or the draft has unsaved changes."""
        return not self._current_is_builtin and self.editor.modified

    def refresh(self) -> None:
        """List the bots again, keeping the search and the open bot."""
        entries = [BotEntry(name, True) for name in sorted(builtin_bots())]
        entries += [BotEntry(name, False) for name in self.library.names()]
        self.bot_list.set_bots(entries)
        self._select_in_list()

    def select_bot(self, name: str) -> None:
        """Show the bot called ``name`` (built-in names come first).

        If the shown bot has unsaved changes the user is asked first; on
        Cancel nothing changes.
        """
        builtin = name in builtin_bots()
        if name == self.current_name and builtin == self._current_is_builtin:
            return
        if not self.confirm_discard():
            self._select_in_list()
            return
        self._load(name, builtin)

    def confirm_discard(self) -> bool:
        """Ask what to do with unsaved changes.

        Returns:
            ``True`` if it is fine to go on (saved or discarded), ``False``
            if the user cancelled.
        """
        if not self.has_unsaved_changes:
            return True
        answer = ask_save_changes(self, self.current_name or DRAFT_TITLE)
        if answer is None:
            return False
        if answer:
            return self._save()
        self._reload()
        return True

    def copy_bot(self, name: str) -> None:
        """Make a user bot from the bot called ``name``."""
        if not self.confirm_discard():
            return
        typed = ask_name(
            self, "Copy bot", f"my_{name.lower()}", self.library.check_name
        )
        if typed is None:
            return
        try:
            if name in builtin_bots():
                text = builtin_source(name)
                self._create(typed, lambda new: copy_of_builtin(text, new))
            else:
                text = self.library.read(name)
                self._create(typed, lambda new: with_bot_name(text, new))
        except BotFileError as error:
            self._show_error(str(error))

    def rename_bot(self, name: str) -> None:
        """Give the user bot ``name`` a new name."""
        if name == self.current_name and not self.confirm_discard():
            return

        def allowed(typed: str) -> str:
            # The bot's own name is not "taken".
            if typed.strip() == name:
                return name
            return self.library.check_name(typed)

        typed = ask_name(self, "Rename bot", name, allowed)
        if typed is None or typed.strip() == name:
            return
        try:
            new_name = self.library.check_name(typed)
            self.library.rename(name, new_name)
        except BotFileError as error:
            self._show_error(str(error))
            return
        if name == self.current_name and not self._current_is_builtin:
            self.current_name = new_name
        self._bots_changed()
        self._update_title()
        self._show_message(f"Renamed to {new_name}.")

    def delete_bot(self, name: str) -> None:
        """Delete the user bot ``name`` after asking."""
        question = f"Delete the bot {name}?"
        if name == self.current_name and self.has_unsaved_changes:
            question += " Its unsaved changes are lost too."
        if not ask_yes_no(self, "Delete bot", question):
            return
        try:
            self.library.delete(name)
        except BotFileError as error:
            self._show_error(str(error))
            return
        if name == self.current_name and not self._current_is_builtin:
            self._show_nothing()
        self._bots_changed()
        self._show_message(f"Deleted {name}.")

    def destroy(self) -> None:
        """Stop polling a check and let its thread end on its own."""
        if self._check_timer is not None:
            self.after_cancel(self._check_timer)
            self._check_timer = None
        self._executor.shutdown(wait=False, cancel_futures=True)
        super().destroy()

    def _build(self) -> None:
        """The bot list on the left, the code and its header on the right."""
        left = ttk.Frame(self)
        left.grid(row=0, column=0, sticky="ns", padx=(0, 16))
        self.new_button = RoundedButton(
            left, "+ New bot", self._new, kind="accent"
        )
        self.new_button.pack(fill="x", pady=(0, 10))
        self.bot_list = BotList(
            left,
            lambda entry: self.select_bot(entry.name),
            self.copy_bot,
            self.rename_bot,
            self.delete_bot,
        )
        self.bot_list.pack(fill="both", expand=True)
        right = ttk.Frame(self)
        right.grid(row=0, column=1, sticky="nsew")
        right.rowconfigure(1, weight=1)
        right.columnconfigure(0, weight=1)
        self._build_header(right)
        self.editor = CodeEditor(right, self._update_title)
        self.editor.grid(row=1, column=0, sticky="nsew")
        self.editor.text_widget.bind("<Control-s>", self._on_control_s)
        # Over the code, so it never hides Save, Check or Tidy.
        self.toast = Toast(right, self.editor.go_to_line, over=self.editor)
        self.message_label = ttk.Label(right, wraplength=700)
        self.message_label.grid(row=2, column=0, sticky="w", pady=(6, 0))
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

    def _build_header(self, parent: tk.Misc) -> None:
        """The file name, then Save, Check, Tidy and the guide."""
        top = ttk.Frame(parent)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        top.columnconfigure(0, weight=1)
        self.title_label = ttk.Label(top, font=HEADING_FONT)
        self.title_label.grid(row=0, column=0, sticky="w")
        self.save_button = RoundedButton(top, "Save", self._on_save, "accent")
        self.save_button.grid(row=0, column=1, padx=(8, 0))
        self.check_button = RoundedButton(top, "Check", self._check, "ghost")
        self.check_button.grid(row=0, column=2, padx=(8, 0))
        self.tidy_button = RoundedButton(top, "Tidy", self._tidy, "ghost")
        self.tidy_button.grid(row=0, column=3, padx=(8, 0))
        self.help_button = IconButton(
            top,
            IconName.GUIDE,
            self.on_help,
            "How to write a bot",
            background=MIDNIGHT.background,
        )
        self.help_button.grid(row=0, column=4, padx=(8, 0))

    def _load(self, name: str, builtin: bool) -> None:
        """Show a bot's code."""
        try:
            text = builtin_source(name) if builtin else self.library.read(name)
        except BotFileError as error:
            self._show_error(str(error))
            self._select_in_list()
            return
        self.current_name = name
        self._current_is_builtin = builtin
        self.toast.hide()
        self.editor.set_read_only(builtin)
        self.editor.text = text
        self._select_in_list()
        self._update_buttons()
        self._update_title()
        self._show_message("")

    def _reload(self) -> None:
        """Show the saved text of the current bot again (changes dropped)."""
        if self._current_is_builtin:
            return
        if self.current_name is None:
            self._show_nothing()
            return
        try:
            self.editor.text = self.library.read(self.current_name)
        except BotFileError as error:
            self.editor.mark_saved()
            self._show_error(str(error))
        self._update_title()

    def _show_nothing(self) -> None:
        """No bot is chosen: an editable draft that can become a bot."""
        self.current_name = None
        self._current_is_builtin = False
        self.toast.hide()
        self.editor.set_read_only(False)
        self.editor.text = template_source("Empty", DRAFT_NAME)
        self.bot_list.select(None)
        self._update_buttons()
        self._update_title()

    def _select_in_list(self) -> None:
        """Highlight the shown bot's row."""
        if self.current_name is None:
            self.bot_list.select(None)
            return
        self.bot_list.select(
            BotEntry(self.current_name, self._current_is_builtin)
        )

    def _update_buttons(self) -> None:
        """Check and Tidy work on a user bot or the draft, one at a time."""
        user_bot = not self._current_is_builtin
        checking = self._check_future is not None
        self.check_button.state(
            ["!disabled" if user_bot and not checking else "disabled"]
        )
        self.tidy_button.state(["!disabled" if user_bot else "disabled"])

    def _update_title(self) -> None:
        """The file name with a dot, and Save, while there are changes.

        The draft always offers "Save as bot".
        """
        draft = self.current_name is None and not self._current_is_builtin
        self.save_button.set_text("Save as bot" if draft else "Save")
        if draft or self.has_unsaved_changes:
            self.save_button.grid()
        else:
            self.save_button.grid_remove()
        if self.current_name is None:
            dot = "  ●" if self.editor.modified else ""
            self.title_label.configure(text=f"{DRAFT_TITLE}{dot}")
        elif self._current_is_builtin:
            self.title_label.configure(
                text=f"{self.current_name} (built-in, read-only)"
            )
        else:
            dot = "  ●" if self.editor.modified else ""
            self.title_label.configure(text=f"{self.current_name}.py{dot}")

    def _new(self) -> None:
        """Create a bot from the chosen template."""
        if not self.confirm_discard():
            return
        new_bot = ask_new_bot(self, self.library.check_name)
        if new_bot is None:
            return
        template = new_bot.template
        self._create(
            new_bot.name, lambda name: template_source(template, name)
        )

    def _create(self, typed: str, make_text: Callable[[str], str]) -> None:
        """Create a bot called ``typed`` with the text made for its name."""
        try:
            name = self.library.check_name(typed)
            self.library.create(name, make_text(name))
        except BotFileError as error:
            self._show_error(str(error))
            return
        self.editor.mark_saved()
        self._bots_changed()
        self._load(name, builtin=False)
        self._show_message(f"Created {name}.")

    def _save(self) -> bool:
        """Save the shown bot, then check it; returns whether it saved.

        Saving always works (no work is lost); the check that follows
        tells at once whether the bot can play.
        """
        if self._current_is_builtin:
            return False
        if self.current_name is None:
            return self._save_draft()
        try:
            self.library.save(self.current_name, self.editor.text)
        except BotFileError as error:
            self._show_error(str(error))
            return False
        self.editor.mark_saved()
        self._update_title()
        self._show_message(f"Saved {self.current_name}.")
        self._check()
        return True

    def _save_draft(self) -> bool:
        """Turn the draft into a new bot, asking for its name."""
        typed = ask_name(
            self, "Save as bot", DRAFT_NAME, self.library.check_name
        )
        if typed is None:
            return False
        text = self.editor.text
        self._create(typed, lambda name: with_bot_name(text, name))
        if self.current_name is None:
            return False
        self._check()
        return True

    def _on_save(self) -> None:
        """The Save button was pressed."""
        self._save()

    def _on_control_s(self, _event: object) -> str:
        """Ctrl+S saves the shown bot."""
        if self.has_unsaved_changes:
            self._save()
        return "break"

    def _tidy(self) -> None:
        """Tidy the whitespace of the code."""
        problem = self.editor.tidy()
        if problem is not None:
            self._show_error(problem)

    def _bots_changed(self) -> None:
        """List the bots again and tell the window."""
        self.refresh()
        self.on_bots_changed()

    def _check(self) -> None:
        """Check the shown text (a user bot or the draft) in the background."""
        if self._current_is_builtin or self._check_future is not None:
            return
        self.editor.show_error_line(None)
        self._checked_name = self.current_name
        self._check_future = self._executor.submit(
            self.check, self.current_name or DRAFT_NAME, self.editor.text
        )
        self._update_buttons()
        self._show_message("")
        self.toast.show_checking()
        self._check_timer = self.after(CHECK_POLL_MS, self._poll_check)

    def _poll_check(self) -> None:
        """Show the check's result once it is ready."""
        self._check_timer = None
        future = self._check_future
        if future is None:
            return
        if not future.done():
            self._check_timer = self.after(CHECK_POLL_MS, self._poll_check)
            return
        self._check_future = None
        self._update_buttons()
        error = future.exception()
        if error is not None:
            message = f"The check failed: {error}"
            self._show_result(CheckResult(False, message))
            return
        self._show_result(future.result())

    def _show_result(self, result: CheckResult) -> None:
        """A toast for the shown bot; a note if the user moved on."""
        same_bot = (
            self._checked_name == self.current_name
            and not self._current_is_builtin
        )
        if not same_bot:
            # The user chose another bot while the check ran.
            self.toast.hide()
            where = f" (line {result.line})" if result.line else ""
            text = f"Check of {self._checked_name}: {result.message}{where}"
            if result.ok:
                self._show_message(text)
            else:
                self._show_error(text)
            return
        if result.ok:
            self.toast.show_success(result.message)
            return
        self.toast.show_error(result.message, result.line)
        self.editor.show_error_line(result.line)

    def _show_error(self, message: str) -> None:
        """Show a problem under the editor."""
        self.message_label.configure(text=message, style="Error.TLabel")

    def _show_message(self, message: str) -> None:
        """Show a note under the editor."""
        self.message_label.configure(text=message, style="Success.TLabel")
