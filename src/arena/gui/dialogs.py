"""Small dark dialogs: a name, a new bot, a question.

The system's dialogs cannot be made dark, so the window opens its own.
Each dialog is modal, closes with Esc (cancel) or the window's close
button, and accepts with Return. The ``ask_*`` functions open one, wait
until it is closed and return its result; tests replace them.
"""

import tkinter as tk
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from tkinter import ttk
from typing import Final

from arena.bots.library import TEMPLATE_NAMES
from arena.errors import ArenaError
from arena.gui.rounded import ButtonKind, RoundedButton
from arena.gui.theme import (
    BODY_FONT,
    HEADING_FONT,
    MIDNIGHT,
    SMALL_FONT,
    use_dark_title_bar,
)
from arena.gui.widgets import SegmentedSwitch

Validate = Callable[[str], str]
GRAB_TRIES: Final = 50
DIALOG_MIN_WIDTH: Final = 460
DIALOG_MIN_HEIGHT: Final = 200
# Characters and pixels of the template description.
DESCRIPTION_WIDTH: Final = 46
DESCRIPTION_WRAP: Final = 380
GRAB_RETRY_MS: Final = 20
TEMPLATE_DESCRIPTIONS: Final = {
    "Empty": "Waits every turn: the shortest bot that plays.",
    "Easy": "Walks to the nearest crystal and brings it home.",
    "Medium": "Fills up with crystals, then goes home.",
    "Hard": "Plans its route, shoots and places traps.",
}


@dataclass(frozen=True)
class NewBot:
    """What the New bot dialog asked for."""

    name: str
    template: str


class Dialog(tk.Toplevel):
    """A modal dark window over its parent's window."""

    def __init__(self, parent: tk.Misc, title: str) -> None:
        """Create the window; subclasses fill :attr:`content`.

        Args:
            parent: A widget of the window the dialog belongs to.
            title: The window title.
        """
        owner = parent.winfo_toplevel()
        super().__init__(owner, background=MIDNIGHT.background)
        self.title(title)
        self.resizable(False, False)
        # One size for every dialog, however short its text.
        self.minsize(DIALOG_MIN_WIDTH, DIALOG_MIN_HEIGHT)
        self.transient(owner)
        self.content = tk.Frame(self, background=MIDNIGHT.background)
        self.content.pack(fill="both", expand=True, padx=20, pady=16)
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.bind("<Escape>", lambda _event: self.cancel())
        self.bind("<Return>", lambda _event: self.accept())
        use_dark_title_bar(self)
        self.after_idle(self._take_focus)

    def accept(self) -> None:
        """Return was pressed; subclasses decide what that means."""

    def cancel(self) -> None:
        """Close without a result."""
        self.destroy()

    def heading(self, text: str) -> None:
        """A bold line at the top of the dialog."""
        tk.Label(
            self.content,
            text=text,
            font=HEADING_FONT,
            background=MIDNIGHT.background,
            foreground=MIDNIGHT.text,
            anchor="w",
        ).pack(fill="x", pady=(0, 10))

    def small_label(self, text: str = "") -> tk.Label:
        """A small muted label, packed in order."""
        label = tk.Label(
            self.content,
            text=text,
            font=SMALL_FONT,
            background=MIDNIGHT.background,
            foreground=MIDNIGHT.muted,
            anchor="w",
            justify="left",
        )
        label.pack(fill="x")
        return label

    def button_row(
        self, buttons: Sequence[tuple[str, Callable[[], None], ButtonKind]]
    ) -> list[RoundedButton]:
        """Buttons at the bottom right, in the given order.

        Each is (text, command, kind); the main action comes first.
        """
        row = tk.Frame(self.content, background=MIDNIGHT.background)
        # At the bottom of the dialog, whatever its height.
        row.pack(side="bottom", fill="x", pady=(16, 0))
        made = [
            RoundedButton(row, text, command, kind=kind)
            for text, command, kind in buttons
        ]
        for button in reversed(made):
            button.pack(side="right", padx=(8, 0))
        return made

    def _take_focus(self) -> None:
        """Centre over the owner, take the focus and keep it (modal)."""
        if not self.winfo_exists():
            return
        self.update_idletasks()
        owner = self.master
        if isinstance(owner, tk.Misc):
            left = (
                owner.winfo_rootx()
                + (owner.winfo_width() - self.winfo_reqwidth()) // 2
            )
            top = (
                owner.winfo_rooty()
                + (owner.winfo_height() - self.winfo_reqheight()) // 2
            )
            self.geometry(f"+{max(0, left)}+{max(0, top)}")
        self._grab(GRAB_TRIES)

    def _grab(self, tries_left: int) -> None:
        """Keep all input in the dialog (modal) once it is shown.

        Some systems refuse a grab until the window is on screen, so it
        is tried again a few times.
        """
        if not self.winfo_exists():
            return
        try:
            self.grab_set()
        except tk.TclError:
            if tries_left > 0:
                self.after(GRAB_RETRY_MS, self._grab, tries_left - 1)
            return
        self.focus_set()


class NameDialog(Dialog):
    """Asks for a bot's name and checks it before closing."""

    def __init__(
        self, parent: tk.Misc, title: str, initial: str, validate: Validate
    ) -> None:
        """Create the dialog.

        Args:
            parent: A widget of the owning window.
            title: The window title and heading.
            initial: The name shown at the start.
            validate: Returns the cleaned name or raises an error whose
                text is shown in the dialog.
        """
        super().__init__(parent, title)
        self.validate = validate
        self.result: str | None = None
        self.heading(title)
        self.small_label("NAME")
        self.name_entry = ttk.Entry(self.content, width=36)
        self.name_entry.insert(0, initial)
        self.name_entry.pack(fill="x", pady=(4, 0))
        self.error_label = _error_label(self.content)
        self.button_row(
            [("OK", self.accept, "accent"), ("Cancel", self.cancel, "ghost")]
        )
        self.name_entry.focus_set()

    def accept(self) -> None:
        """Close with the name if it is allowed; else show why not."""
        try:
            name = self.validate(self.name_entry.get())
        except (ArenaError, ValueError) as error:
            self.error_label.configure(text=str(error))
            return
        self.result = name
        self.destroy()


class NewBotDialog(Dialog):
    """Asks for a new bot's name and the template it starts from."""

    def __init__(self, parent: tk.Misc, validate: Validate) -> None:
        """Create the dialog.

        Args:
            parent: A widget of the owning window.
            validate: Checks the name, as in :class:`NameDialog`.
        """
        super().__init__(parent, "New bot")
        self.validate = validate
        self.result: NewBot | None = None
        self.heading("New bot")
        self.small_label("NAME")
        self.name_entry = ttk.Entry(self.content, width=36)
        self.name_entry.pack(fill="x", pady=(4, 12))
        self.small_label("START FROM")
        self.template_switch = SegmentedSwitch(
            self.content, list(TEMPLATE_NAMES), self._on_template
        )
        self.template_switch.pack(anchor="w", pady=(4, 4))
        # A fixed width, so the dialog does not grow with the text.
        self.description_label = tk.Label(
            self.content,
            font=BODY_FONT,
            background=MIDNIGHT.background,
            foreground=MIDNIGHT.muted,
            anchor="w",
            justify="left",
            width=DESCRIPTION_WIDTH,
            height=2,
            wraplength=DESCRIPTION_WRAP,
        )
        self.description_label.pack(fill="x")
        self.error_label = _error_label(self.content)
        self.button_row(
            [
                ("Create", self.accept, "accent"),
                ("Cancel", self.cancel, "ghost"),
            ]
        )
        self._on_template(self.template_switch.selected)
        self.name_entry.focus_set()

    def accept(self) -> None:
        """Close with the name and template if the name is allowed."""
        try:
            name = self.validate(self.name_entry.get())
        except (ArenaError, ValueError) as error:
            self.error_label.configure(text=str(error))
            return
        self.result = NewBot(name, self.template_switch.selected)
        self.destroy()

    def _on_template(self, template: str) -> None:
        """Describe the chosen template."""
        self.description_label.configure(text=TEMPLATE_DESCRIPTIONS[template])


class ConfirmDialog(Dialog):
    """A question with a few answers and Cancel."""

    def __init__(
        self,
        parent: tk.Misc,
        title: str,
        message: str,
        choices: Sequence[tuple[str, object]],
        cancel_text: str | None = "Cancel",
    ) -> None:
        """Create the dialog.

        Args:
            parent: A widget of the owning window.
            title: The window title and heading.
            message: The question.
            choices: The answers in order, each a text and the value it
                returns; the first one is the main answer.
            cancel_text: The text of the button that closes without an
                answer; no such button when ``None``.
        """
        super().__init__(parent, title)
        self.result: object | None = None
        self._values = [value for _, value in choices]
        self.heading(title)
        tk.Label(
            self.content,
            text=message,
            font=BODY_FONT,
            background=MIDNIGHT.background,
            foreground=MIDNIGHT.text,
            anchor="w",
            justify="left",
            wraplength=420,
        ).pack(fill="x")
        buttons: list[tuple[str, Callable[[], None], ButtonKind]] = [
            (
                text,
                self._make_choice(index),
                "accent" if index == 0 else "plain",
            )
            for index, (text, _) in enumerate(choices)
        ]
        if cancel_text is not None:
            buttons.append((cancel_text, self.cancel, "ghost"))
        self.buttons = self.button_row(buttons)

    def accept(self) -> None:
        """Return picks the first (main) answer."""
        self.choose(0)

    def choose(self, index: int) -> None:
        """Close with the value of answer ``index``."""
        self.result = self._values[index]
        self.destroy()

    def _make_choice(self, index: int) -> Callable[[], None]:
        """A button command that picks answer ``index`` (a closure)."""

        def choose() -> None:
            self.choose(index)

        return choose


def ask_name(
    parent: tk.Misc, title: str, initial: str, validate: Validate
) -> str | None:
    """Ask for a bot's name; ``None`` when cancelled."""
    dialog = NameDialog(parent, title, initial, validate)
    parent.wait_window(dialog)
    return dialog.result


def ask_new_bot(parent: tk.Misc, validate: Validate) -> NewBot | None:
    """Ask for a new bot's name and template; ``None`` when cancelled."""
    dialog = NewBotDialog(parent, validate)
    parent.wait_window(dialog)
    return dialog.result


def ask_yes_no(parent: tk.Misc, title: str, message: str) -> bool:
    """Ask a yes/no question; Cancel counts as no."""
    dialog = ConfirmDialog(
        parent, title, message, [("Yes", True)], cancel_text="No"
    )
    parent.wait_window(dialog)
    return dialog.result is True


def ask_save_changes(parent: tk.Misc, name: str) -> bool | None:
    """Save (``True``), don't save (``False``) or cancel (``None``)."""
    dialog = ConfirmDialog(
        parent,
        "Unsaved changes",
        f"Save changes to {name}?",
        [("Save", True), ("Don't save", False)],
    )
    parent.wait_window(dialog)
    return None if dialog.result is None else bool(dialog.result)


def show_error(parent: tk.Misc, title: str, message: str) -> None:
    """Tell the user about a problem and wait until they close it."""
    dialog = ConfirmDialog(
        parent, title, message, [("OK", True)], cancel_text=None
    )
    parent.wait_window(dialog)


def _error_label(parent: tk.Misc) -> tk.Label:
    """The red line under a field that says what is wrong."""
    label = tk.Label(
        parent,
        font=SMALL_FONT,
        background=MIDNIGHT.background,
        foreground=MIDNIGHT.error,
        anchor="w",
        justify="left",
        wraplength=360,
    )
    label.pack(fill="x", pady=(4, 0))
    return label
