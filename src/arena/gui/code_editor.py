"""A small code editor: line numbers, colours, suggestions, error line.

Colours and line numbers are refreshed shortly after the user stops
typing, so long files stay responsive. The code is only tokenized for
colouring, never run.
"""

import tkinter as tk
from collections.abc import Callable, Mapping
from tkinter import font as tkfont
from tkinter import ttk
from typing import Final

from arena.gui.code_style import StyleWarning, style_warnings
from arena.gui.code_style import tidy as tidy_source
from arena.gui.completion import completions
from arena.gui.completion_popup import CompletionPopup
from arena.gui.syntax import TAGS, highlight_spans
from arena.gui.theme import (
    EDITOR_COLOURS,
    EDITOR_SELECTION,
    ERROR_LINE_BACKGROUND,
    LINE_NUMBERS_BACKGROUND,
    LINE_NUMBERS_COLOUR,
    MIDNIGHT,
    SMALL_FONT,
)
from arena.gui.widgets import AutoScrollbar

REFRESH_DELAY_MS: Final = 150
INDENT: Final = "    "
LINE_LIMIT: Final = 79
LINE_SPACING: Final = 3
GUTTER_WIDTH: Final = 6
MARK: Final = "●"
CURRENT_LINE_BACKGROUND: Final = MIDNIGHT.floor
MARK_COLOURS: Final = {"error": MIDNIGHT.error, "warning": MIDNIGHT.golden}
_WORD_CHARACTERS: Final = (
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_"
)
# The Control key's bit in a Tk event's state.
CONTROL_MASK: Final = 0x4
# Keys that move the cursor away from the word being completed.
NAVIGATION_KEYS: Final = frozenset(
    {"Left", "Right", "Home", "End", "Prior", "Next"}
)
CHANGE_EVENTS: Final = (
    "<KeyRelease>",
    "<<Paste>>",
    "<<Cut>>",
    "<<Undo>>",
    "<<Redo>>",
)


class CodeEditor(ttk.Frame):
    """A text box for Python code with line numbers and colours."""

    def __init__(
        self,
        master: tk.Misc,
        on_change: Callable[[], None] = lambda: None,
    ) -> None:
        """Create an empty editor.

        Args:
            master: The parent widget.
            on_change: Called after the text was changed by the user.
        """
        super().__init__(master)
        self.on_change = on_change
        self._saved_text = ""
        self._read_only = False
        self._timer: str | None = None
        self._focus_timer: str | None = None
        self._marks: dict[int, str] = {}
        self._extra_marks: dict[int, str] = {}
        self._error_line: int | None = None
        self.warnings: list[StyleWarning] = []
        self._shown_numbers: list[tuple[int, str | None]] = []
        self._fonts = _editor_fonts()
        self._build()

    @property
    def text(self) -> str:
        """The code in the editor."""
        return self.text_widget.get("1.0", "end-1c")

    @text.setter
    def text(self, value: str) -> None:
        # Suggestions for the old text make no sense in the new one.
        self.completion_popup.close()
        self.text_widget.configure(state="normal")
        self.text_widget.delete("1.0", "end")
        self.text_widget.insert("1.0", value)
        self.text_widget.edit_reset()
        self.text_widget.mark_set("insert", "1.0")
        self.text_widget.see("1.0")
        self._apply_read_only()
        self._saved_text = value
        self.show_error_line(None)
        self.refresh_now()

    @property
    def modified(self) -> bool:
        """Whether the text differs from the last saved or loaded text."""
        return self.text != self._saved_text

    def mark_saved(self) -> None:
        """Remember the current text as saved."""
        self._saved_text = self.text

    def set_read_only(self, read_only: bool) -> None:
        """Allow or forbid editing the text."""
        self._read_only = read_only
        self._apply_read_only()

    def show_error_line(self, line: int | None) -> None:
        """Mark one line with a red background and gutter mark, or clear."""
        self._error_line = line
        self.text_widget.tag_remove("error_line", "1.0", "end")
        if line is not None:
            self.text_widget.tag_add(
                "error_line", f"{line}.0", f"{line + 1}.0"
            )
            self.text_widget.see(f"{line}.0")
        self._update_marks()

    def refresh_now(self) -> None:
        """Update colours and line numbers at once and report the change."""
        if self._timer is not None:
            self.after_cancel(self._timer)
            self._timer = None
        self._highlight()
        self.warnings = style_warnings(self.text)
        self._show_style_status()
        self._update_marks()
        self.on_change()

    def insert_indent(self) -> None:
        """Insert four spaces at the cursor (the Tab key)."""
        if not self._read_only:
            self.text_widget.insert("insert", INDENT)
            self._schedule_refresh()

    def new_line_with_indent(self) -> None:
        """Start a new line indented like the current one (the Enter key).

        After a line ending with ``:`` the new line is indented once more.
        """
        if self._read_only:
            return
        line = self.text_widget.get("insert linestart", "insert")
        indent = line[: len(line) - len(line.lstrip(" \t"))]
        if line.rstrip().endswith(":"):
            indent += INDENT
        self.text_widget.insert("insert", "\n" + indent)
        self.text_widget.see("insert")
        self._schedule_refresh()

    def destroy(self) -> None:
        """Cancel a pending refresh before the widget goes away."""
        for timer in (self._timer, self._focus_timer):
            if timer is not None:
                self.after_cancel(timer)
        self._timer = self._focus_timer = None
        self.completion_popup.close()
        super().destroy()
        self._delete_fonts()

    def _delete_fonts(self) -> None:
        """Delete the editor's fonts now, on the thread that owns Tk.

        Left to the garbage collector, a font would be deleted on whatever
        thread collects it, and Tk waits for the main thread there.
        """
        for font in self._fonts.values():
            if font.delete_font:
                font.delete_font = False
                self.tk.call("font", "delete", font.name)
        self._fonts = {}

    def _build(self) -> None:
        """The line numbers, the text and a scrollbar side by side."""
        normal = self._fonts["normal"]
        self.line_numbers = tk.Text(
            self,
            width=GUTTER_WIDTH,
            padx=6,
            spacing1=LINE_SPACING,
            spacing3=LINE_SPACING,
            takefocus=0,
            borderwidth=0,
            highlightthickness=0,
            font=normal,
            foreground=LINE_NUMBERS_COLOUR,
            background=LINE_NUMBERS_BACKGROUND,
            state="disabled",
            cursor="arrow",
        )
        self.line_numbers.tag_configure("right", justify="right")
        for kind, colour in MARK_COLOURS.items():
            self.line_numbers.tag_configure(kind, foreground=colour)
        self.text_widget = tk.Text(
            self,
            undo=True,
            wrap="none",
            font=normal,
            tabs=(normal.measure(INDENT),),
            borderwidth=0,
            highlightthickness=0,
            padx=6,
            spacing1=LINE_SPACING,
            spacing3=LINE_SPACING,
            background=MIDNIGHT.background,
            foreground=MIDNIGHT.text,
            insertbackground=MIDNIGHT.accent_text,
            insertwidth=2,
            insertontime=600,
            insertofftime=400,
            selectbackground=EDITOR_SELECTION,
            selectforeground=MIDNIGHT.text,
            inactiveselectbackground=EDITOR_SELECTION,
        )
        scrollbar = AutoScrollbar(self, orient="vertical")
        horizontal = AutoScrollbar(
            self, orient="horizontal", command=self.text_widget.xview
        )
        scrollbar.configure(command=self._scroll_both)
        self.text_widget.configure(
            yscrollcommand=lambda first, last: self._on_text_scrolled(
                scrollbar, first, last
            ),
            xscrollcommand=lambda first, last: self._on_text_scrolled_across(
                horizontal, first, last
            ),
        )
        # A thin line at the PEP 8 line limit; a Text cannot draw behind
        # its text, so it is placed over it.
        self.ruler = tk.Frame(
            self.text_widget, width=1, background=MIDNIGHT.border
        )
        self.ruler.place(x=self._ruler_x(0.0), y=0, relheight=1.0)
        self.line_numbers.grid(row=0, column=0, sticky="ns")
        self.text_widget.grid(row=0, column=1, sticky="nsew")
        scrollbar.grid(row=0, column=2, sticky="ns")
        horizontal.grid(row=1, column=1, sticky="ew")
        self.style_label = tk.Label(
            self,
            anchor="w",
            font=SMALL_FONT,
            background=MIDNIGHT.background,
            foreground=MIDNIGHT.golden,
            cursor="hand2",
        )
        self.style_label.grid(row=2, column=0, columnspan=3, sticky="ew")
        self.style_label.bind("<Button-1>", lambda _event: self.next_warning())
        self.rowconfigure(0, weight=1)
        self.columnconfigure(1, weight=1)
        for tag in TAGS:
            self.text_widget.tag_configure(
                tag,
                foreground=EDITOR_COLOURS[tag],
                font=self._fonts.get(tag, normal),
            )
        self.text_widget.tag_configure(
            "error_line", background=ERROR_LINE_BACKGROUND
        )
        self.text_widget.tag_configure(
            "current_line", background=CURRENT_LINE_BACKGROUND
        )
        self.text_widget.tag_lower("current_line")
        self.text_widget.tag_lower("error_line")
        for event in ("<KeyRelease>", "<ButtonRelease-1>"):
            self.text_widget.bind(
                event, lambda _event: self._mark_cursor_line(), add="+"
            )
        # A selection stays readable over coloured code.
        self.text_widget.tag_raise("sel")
        self.completion_popup = CompletionPopup(self.text_widget)
        self.text_widget.bind("<Tab>", self._on_tab)
        self.text_widget.bind("<Return>", self._on_return)
        self.text_widget.bind("<Control-space>", self._on_control_space)
        self.text_widget.bind("<Up>", lambda _event: self._on_arrow(-1))
        self.text_widget.bind("<Down>", lambda _event: self._on_arrow(1))
        self.text_widget.bind("<Escape>", lambda _event: self._close_popup())
        self.text_widget.bind(
            "<FocusOut>", lambda _event: self._on_focus_out()
        )
        self.text_widget.bind("<Button-1>", lambda _event: self._close_popup())
        self.text_widget.bind("<KeyRelease>", self._on_key_release)
        for event in CHANGE_EVENTS:
            self.text_widget.bind(
                event, lambda _event: self._schedule_refresh(), add="+"
            )
        for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.line_numbers.bind(event, lambda _event: "break")

    def _apply_read_only(self) -> None:
        """Set the text widget's state from the read-only flag."""
        self.text_widget.configure(
            state="disabled" if self._read_only else "normal"
        )

    @property
    def text_font(self) -> tkfont.Font:
        """The editor's fixed-width font."""
        return self._fonts["normal"]

    def set_line_marks(self, marks: Mapping[int, str]) -> None:
        """Mark lines in the gutter: ``"error"`` red, ``"warning"`` yellow.

        These come on top of the style warnings and the error line.
        """
        self._extra_marks = dict(marks)
        self._update_marks()

    def next_warning(self) -> None:
        """Go to the next style warning after the cursor, wrapping round."""
        if not self.warnings:
            return
        current = int(self.text_widget.index("insert").split(".")[0])
        later = [w.line for w in self.warnings if w.line > current]
        self.go_to_line(later[0] if later else self.warnings[0].line)

    def tidy(self) -> str | None:
        """Tidy the whitespace; one Ctrl+Z undoes it.

        Returns:
            Why nothing was done, or ``None`` when it worked.
        """
        if self._read_only:
            return "A built-in bot cannot be changed."
        try:
            tidied = tidy_source(self.text)
        except ValueError:
            return "Tidy needs code without syntax errors."
        if tidied == self.text:
            return None
        widget = self.text_widget
        cursor = widget.index("insert")
        widget.configure(autoseparators=False)
        widget.edit_separator()
        widget.delete("1.0", "end")
        widget.insert("1.0", tidied)
        widget.edit_separator()
        widget.configure(autoseparators=True)
        widget.mark_set("insert", cursor)
        # The lines may have moved; an old error mark would point wrongly.
        self.show_error_line(None)
        self.refresh_now()
        return None

    def _update_marks(self) -> None:
        """Gutter marks: warnings, the owner's marks, then the error line."""
        marks = {warning.line: "warning" for warning in self.warnings}
        marks.update(self._extra_marks)
        if self._error_line is not None:
            marks[self._error_line] = "error"
        self._marks = marks
        self._update_line_numbers()

    def _show_style_status(self) -> None:
        """The line under the code that counts and shows the warnings."""
        if not self.warnings:
            # Hidden, so the code reaches the bottom.
            self.style_label.configure(text="")
            self.style_label.grid_remove()
            return
        self.style_label.grid()
        count = len(self.warnings)
        noun = "warning" if count == 1 else "warnings"
        first = self.warnings[0]
        self.style_label.configure(
            text=f"{count} style {noun} · line {first.line}: {first.message}"
        )

    def go_to_line(self, line: int) -> None:
        """Put the cursor at the start of ``line`` and show it."""
        self.text_widget.mark_set("insert", f"{line}.0")
        self.text_widget.see(f"{line}.0")
        self.text_widget.focus_set()
        self._mark_cursor_line()

    def _mark_cursor_line(self) -> None:
        """Light up the line the cursor is on."""
        widget = self.text_widget
        widget.tag_remove("current_line", "1.0", "end")
        widget.tag_add("current_line", "insert linestart", "insert lineend+1c")

    def _ruler_x(self, first: float) -> int:
        """Where the ruler goes when the text is scrolled to ``first``."""
        padding = int(self.text_widget.cget("padx"))
        limit = padding + LINE_LIMIT * self.text_font.measure("0")
        if first <= 0:
            return limit
        _, last = self.text_widget.xview()
        visible = self.text_widget.winfo_width() - 2 * padding
        total = visible / max(last - first, 1e-9)
        return limit - round(first * total)

    def _on_text_scrolled_across(
        self, scrollbar: ttk.Scrollbar, first: float, last: float
    ) -> None:
        """Move the horizontal scrollbar and the ruler with the text."""
        scrollbar.set(first, last)
        self.ruler.place_configure(x=self._ruler_x(float(first)))

    def _scroll_both(self, *arguments: str) -> None:
        """Scroll the text from the scrollbar; the numbers follow."""
        self.text_widget.yview(*arguments)

    def _on_text_scrolled(
        self, scrollbar: ttk.Scrollbar, first: float, last: float
    ) -> None:
        """Move the scrollbar and keep the line numbers aligned."""
        scrollbar.set(first, last)
        self.line_numbers.yview_moveto(first)

    def show_completions(self) -> None:
        """Suggest names for the word in front of the cursor (Ctrl+Space)."""
        if self._read_only:
            self.completion_popup.close()
            return
        line_text, column_text = self.text_widget.index("insert").split(".")
        line, column = int(line_text), int(column_text)
        found = completions(self.text, line, column)
        self.completion_popup.show(found, self._typed_word_length())

    def after_typing(self, character: str) -> None:
        """Open or update the suggestions after a key was typed.

        A dot opens them; while they are open, letters, digits and ``_``
        filter them and anything else closes them.
        """
        if character == ".":
            self.show_completions()
        elif self.completion_popup.is_open:
            if character and character in _WORD_CHARACTERS:
                self.show_completions()
            else:
                self._close_popup()

    def _close_popup(self) -> None:
        """Hide the suggestions (Escape, a click, leaving the editor)."""
        self.completion_popup.close()

    def _on_focus_out(self) -> None:
        """Close the suggestions unless the focus went into them."""
        if self._focus_timer is not None:
            self.after_cancel(self._focus_timer)
        self._focus_timer = self.after(100, self._close_unless_popup_has_focus)

    def _close_unless_popup_has_focus(self) -> None:
        """Close the suggestions if neither the text nor they have focus."""
        self._focus_timer = None
        focused = self.focus_get()
        if focused not in {self.text_widget, self.completion_popup.listbox}:
            self._close_popup()

    def _typed_word_length(self) -> int:
        """How much of the word in front of the cursor is already typed."""
        before = self.text_widget.get("insert linestart", "insert")
        return len(before) - len(before.rstrip(_WORD_CHARACTERS))

    def _accept_suggestion(self) -> None:
        """Replace the word in front of the cursor with the chosen name."""
        self.completion_popup.accept(self._typed_word_length())
        self._schedule_refresh()

    def _on_key_release(self, event: "tk.Event[tk.Text]") -> None:
        """React to typed characters, Backspace and cursor movement.

        Keys held with Control (such as Ctrl+Space) are shortcuts, not
        typing, so their release changes nothing.
        """
        if isinstance(event.state, int) and event.state & CONTROL_MASK:
            return
        if self.completion_popup.is_open and event.keysym in NAVIGATION_KEYS:
            self._close_popup()
        elif event.keysym == "BackSpace" and self.completion_popup.is_open:
            self.show_completions()
        elif event.char:
            self.after_typing(event.char)

    def _on_control_space(self, _event: object) -> str:
        """Open the suggestions on request."""
        self.show_completions()
        return "break"

    def _on_arrow(self, step: int) -> str | None:
        """Move through the suggestions instead of the text when open."""
        if not self.completion_popup.is_open:
            return None
        self.completion_popup.move(step)
        return "break"

    def _on_tab(self, _event: object) -> str:
        """Take a suggestion, or indent with spaces."""
        if self.completion_popup.is_open:
            self._accept_suggestion()
        else:
            self.insert_indent()
        return "break"

    def _on_return(self, _event: object) -> str:
        """Take a suggestion, or keep the indentation on the new line."""
        if self.completion_popup.is_open:
            self._accept_suggestion()
        else:
            self.new_line_with_indent()
        return "break"

    def _schedule_refresh(self) -> None:
        """Refresh a moment after the last change."""
        if self._timer is not None:
            self.after_cancel(self._timer)
        self._timer = self.after(REFRESH_DELAY_MS, self.refresh_now)

    def _update_line_numbers(self) -> None:
        """Show one number per line of text, with the line marks."""
        count = int(self.text_widget.index("end-1c").split(".")[0])
        shown = [
            (number, self._marks.get(number)) for number in range(1, count + 1)
        ]
        if shown == self._shown_numbers:
            return
        self._shown_numbers = shown
        self.line_numbers.configure(state="normal")
        self.line_numbers.delete("1.0", "end")
        for index, (number, mark) in enumerate(shown):
            ending = "" if index == len(shown) - 1 else "\n"
            text = f"{MARK} {number}" if mark else str(number)
            tags = ("right", mark) if mark else ("right",)
            self.line_numbers.insert("end", text + ending, tags)
        self.line_numbers.configure(state="disabled")
        self.line_numbers.yview_moveto(self.text_widget.yview()[0])

    def _highlight(self) -> None:
        """Colour the whole text again."""
        for tag in TAGS:
            self.text_widget.tag_remove(tag, "1.0", "end")
        for span in highlight_spans(self.text):
            self.text_widget.tag_add(
                span.tag,
                f"{span.start[0]}.{span.start[1]}",
                f"{span.end[0]}.{span.end[1]}",
            )


def _editor_fonts() -> dict[str, tkfont.Font]:
    """The fixed-width font, and its italic and bold variants."""
    normal = tkfont.nametofont("TkFixedFont").copy()
    italic = normal.copy()
    italic.configure(slant="italic")
    bold = normal.copy()
    bold.configure(weight="bold")
    return {"normal": normal, "comment": italic, "definition": bold}
