"""The Editor tab: write, check and manage the user's bots.

Built-in bots are listed first and shown read-only; the user's bots are
the files in ``user_bots/``. Check runs in a background thread (it starts
the bot in its own process), so the window keeps working meanwhile.
Unsaved changes are never dropped without asking.
"""

import tkinter as tk
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from tkinter import messagebox, simpledialog, ttk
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
from arena.gui.code_editor import CodeEditor
from arena.gui.theme import HEADING_FONT, MIDNIGHT
from arena.runtime.bot_check import CheckResult

CheckFunction: TypeAlias = Callable[[str, str], CheckResult]

CHECK_POLL_MS: Final = 100
BUILTIN_PREFIX: Final = "builtin/"
USER_PREFIX: Final = "user/"
ERROR_COLOUR: Final = MIDNIGHT.error
INFO_COLOUR: Final = MIDNIGHT.success


class EditorTab(ttk.Frame):
    """The bots on the left, the code of the chosen one on the right."""

    def __init__(
        self,
        master: tk.Misc,
        library: UserBotLibrary,
        check: CheckFunction,
        on_bots_changed: Callable[[], None],
    ) -> None:
        """Create the tab.

        Args:
            master: The parent widget.
            library: The user's bot files.
            check: Checks a bot's name and text (runs in a background
                thread).
            on_bots_changed: Called after a bot was created, renamed or
                deleted.
        """
        super().__init__(master, padding=8)
        self.library = library
        self.check = check
        self.on_bots_changed = on_bots_changed
        self.current_name: str | None = None
        self._current_is_builtin = False
        self._executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="bot-check"
        )
        self._check_future: Future[CheckResult] | None = None
        self._checked_name: str | None = None
        self._check_timer: str | None = None
        self._selecting = False
        self._build()
        self.refresh()
        self._show_nothing()

    @property
    def has_unsaved_changes(self) -> bool:
        """Whether the shown user bot has changes that are not saved."""
        return (
            self.current_name is not None
            and not self._current_is_builtin
            and self.editor.modified
        )

    def refresh(self) -> None:
        """List the bots again, keeping the selection."""
        self.bot_list.delete(*self.bot_list.get_children())
        for name in sorted(builtin_bots()):
            self.bot_list.insert(
                "",
                "end",
                iid=BUILTIN_PREFIX + name,
                text=f"{name} (built-in)",
                tags=("builtin",),
            )
        for name in self.library.names():
            self.bot_list.insert("", "end", iid=USER_PREFIX + name, text=name)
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
        answer = messagebox.askyesnocancel(
            "Unsaved changes",
            f"Save changes to {self.current_name}?",
            parent=self,
        )
        if answer is None:
            return False
        if answer:
            return self._save()
        self._reload()
        return True

    def destroy(self) -> None:
        """Stop polling a check and let its thread end on its own."""
        if self._check_timer is not None:
            self.after_cancel(self._check_timer)
            self._check_timer = None
        self._executor.shutdown(wait=False, cancel_futures=True)
        super().destroy()

    def _build(self) -> None:
        """The bot list with its buttons, and the editor with its buttons."""
        left = ttk.Frame(self)
        left.grid(row=0, column=0, sticky="ns", padx=(0, 8))
        left.rowconfigure(0, weight=1)
        self.bot_list = ttk.Treeview(
            left, show="tree", selectmode="browse", height=20
        )
        self.bot_list.column("#0", width=200)
        self.bot_list.tag_configure("builtin", foreground=MIDNIGHT.muted)
        self.bot_list.grid(row=0, column=0, columnspan=2, sticky="ns")
        self.bot_list.bind("<<TreeviewSelect>>", self._on_list_select)
        self.new_button = ttk.Button(left, text="New bot", command=self._new)
        self.copy_button = ttk.Button(left, text="Copy", command=self._copy)
        self.rename_button = ttk.Button(
            left, text="Rename", command=self._rename
        )
        self.delete_button = ttk.Button(
            left, text="Delete", command=self._delete
        )
        for index, button in enumerate(
            (
                self.new_button,
                self.copy_button,
                self.rename_button,
                self.delete_button,
            )
        ):
            button.grid(
                row=1 + index // 2, column=index % 2, sticky="ew", pady=2
            )
        right = ttk.Frame(self)
        right.grid(row=0, column=1, sticky="nsew")
        right.rowconfigure(1, weight=1)
        right.columnconfigure(0, weight=1)
        top = ttk.Frame(right)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        self.title_label = ttk.Label(top, font=HEADING_FONT)
        self.title_label.pack(side="left")
        self.check_button = ttk.Button(top, text="Check", command=self._check)
        self.check_button.pack(side="right")
        self.save_button = ttk.Button(top, text="Save", command=self._save)
        self.save_button.pack(side="right", padx=6)
        self.editor = CodeEditor(right, self._update_title)
        self.editor.grid(row=1, column=0, sticky="nsew")
        self.message_label = ttk.Label(right, wraplength=700)
        self.message_label.grid(row=2, column=0, sticky="w", pady=(6, 0))
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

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
        self.editor.set_read_only(builtin)
        self.editor.text = text
        self._select_in_list()
        self._update_buttons()
        self._update_title()
        self._show_message("", INFO_COLOUR)

    def _reload(self) -> None:
        """Show the saved text of the current bot again (changes dropped)."""
        if self.current_name is None or self._current_is_builtin:
            return
        try:
            self.editor.text = self.library.read(self.current_name)
        except BotFileError as error:
            self.editor.mark_saved()
            self._show_error(str(error))
        self._update_title()

    def _show_nothing(self) -> None:
        """No bot is chosen."""
        self.current_name = None
        self._current_is_builtin = False
        self.editor.set_read_only(True)
        self.editor.text = ""
        self.bot_list.selection_set(())
        self._update_buttons()
        self.title_label.configure(text="Choose a bot or create a new one")

    def _select_in_list(self) -> None:
        """Select the shown bot in the list without reacting to it."""
        if self.current_name is None:
            return
        prefix = BUILTIN_PREFIX if self._current_is_builtin else USER_PREFIX
        item = prefix + self.current_name
        if self.bot_list.exists(item):
            self._selecting = True
            try:
                self.bot_list.selection_set(item)
                self.bot_list.see(item)
                self.update_idletasks()
            finally:
                self._selecting = False

    def _on_list_select(self, _event: object) -> None:
        """The user clicked a bot in the list."""
        if self._selecting:
            return
        for item in self.bot_list.selection():
            name = item.split("/", 1)[1]
            builtin = item.startswith(BUILTIN_PREFIX)
            same = (
                name == self.current_name
                and builtin == self._current_is_builtin
            )
            if not same:
                if self.confirm_discard():
                    self._load(name, builtin)
                else:
                    self._select_in_list()

    def _update_buttons(self) -> None:
        """Enable only the buttons that apply to the shown bot."""
        user_bot = (
            self.current_name is not None and not self._current_is_builtin
        )
        for button in (
            self.save_button,
            self.rename_button,
            self.delete_button,
            self.check_button,
        ):
            button.state(["!disabled" if user_bot else "disabled"])
        if self._check_future is not None:
            self.check_button.state(["disabled"])
        self.copy_button.state(
            ["!disabled" if self.current_name is not None else "disabled"]
        )

    def _update_title(self) -> None:
        """The file name, with a star while there are unsaved changes."""
        if self.current_name is None:
            return
        if self._current_is_builtin:
            title = f"{self.current_name} (built-in, read-only)"
        else:
            star = " *" if self.editor.modified else ""
            title = f"{self.current_name}.py{star}"
        self.title_label.configure(text=title)

    def _ask_name(self, title: str, initial: str = "") -> str | None:
        """Ask the user for a bot name; ``None`` if they cancel."""
        return simpledialog.askstring(
            title, "Name of the bot:", initialvalue=initial, parent=self
        )

    def _new(self) -> None:
        """Create a bot from the template."""
        if not self.confirm_discard():
            return
        typed = self._ask_name("New bot")
        if typed is None:
            return
        self._create(typed, lambda name: template_source("Empty", name))

    def _copy(self) -> None:
        """Create a user bot from the shown bot."""
        if self.current_name is None or not self.confirm_discard():
            return
        source_name, builtin = self.current_name, self._current_is_builtin
        typed = self._ask_name("Copy bot", f"{source_name.lower()}_copy")
        if typed is None:
            return
        if builtin:
            text = builtin_source(source_name)
            self._create(typed, lambda name: copy_of_builtin(text, name))
        else:
            text = self.library.read(source_name)
            self._create(typed, lambda name: with_bot_name(text, name))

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
        self._show_message(f"Created {name}.", INFO_COLOUR)

    def _save(self) -> bool:
        """Save the shown user bot; returns whether it worked."""
        if self.current_name is None or self._current_is_builtin:
            return False
        try:
            self.library.save(self.current_name, self.editor.text)
        except BotFileError as error:
            self._show_error(str(error))
            return False
        self.editor.mark_saved()
        self._update_title()
        self._show_message(f"Saved {self.current_name}.", INFO_COLOUR)
        return True

    def _rename(self) -> None:
        """Give the shown user bot a new name."""
        if self.current_name is None or self._current_is_builtin:
            return
        typed = self._ask_name("Rename bot", self.current_name)
        if typed is None or typed.strip() == self.current_name:
            return
        try:
            new_name = self.library.check_name(typed)
            self.library.rename(self.current_name, new_name)
        except BotFileError as error:
            self._show_error(str(error))
            return
        self.current_name = new_name
        self._bots_changed()
        self._update_title()
        self._show_message(f"Renamed to {new_name}.", INFO_COLOUR)

    def _delete(self) -> None:
        """Delete the shown user bot after asking."""
        if self.current_name is None or self._current_is_builtin:
            return
        name = self.current_name
        if not messagebox.askyesno(
            "Delete bot", f"Delete the bot {name}?", parent=self
        ):
            return
        try:
            self.library.delete(name)
        except BotFileError as error:
            self._show_error(str(error))
            return
        self._show_nothing()
        self._bots_changed()
        self._show_message(f"Deleted {name}.", INFO_COLOUR)

    def _bots_changed(self) -> None:
        """List the bots again and tell the window."""
        self.refresh()
        self.on_bots_changed()

    def _check(self) -> None:
        """Check the shown text in the background."""
        if (
            self.current_name is None
            or self._current_is_builtin
            or self._check_future is not None
        ):
            return
        self.editor.show_error_line(None)
        self._checked_name = self.current_name
        self._check_future = self._executor.submit(
            self.check, self.current_name, self.editor.text
        )
        self.check_button.state(["disabled"])
        self._show_message("Checking...", INFO_COLOUR)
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
            self._show_error(f"The check failed: {error}")
            return
        result = future.result()
        # The user may have chosen another bot while the check ran.
        same_bot = (
            self._checked_name == self.current_name
            and not self._current_is_builtin
        )
        prefix = "" if same_bot else f"Check of {self._checked_name}: "
        if result.ok:
            self._show_message(prefix + result.message, INFO_COLOUR)
            return
        where = f" (line {result.line})" if result.line is not None else ""
        self._show_error(f"{prefix}{result.message}{where}")
        if same_bot:
            self.editor.show_error_line(result.line)

    def _show_error(self, message: str) -> None:
        """Show a problem under the editor."""
        self._show_message(message, ERROR_COLOUR)

    def _show_message(self, message: str, colour: str) -> None:
        """Show a note under the editor."""
        self.message_label.configure(text=message, foreground=colour)
