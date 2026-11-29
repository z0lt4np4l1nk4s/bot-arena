"""The Guide page: how to write a bot, with a search field.

The content comes from :mod:`arena.gui.guide`; this page only shows it
in a read-only text with headings, code and descriptions, and marks the
places that match a search.
"""

import tkinter as tk
from tkinter import ttk
from typing import Final

from arena.gui.guide import GuideBlock, guide_blocks
from arena.gui.icons import IconName, draw_icon
from arena.gui.rounded import RoundedPanel
from arena.gui.theme import (
    BODY_FONT,
    CODE_FONT,
    HEADING_FONT,
    MIDNIGHT,
    SMALL_FONT,
)
from arena.gui.widgets import AutoScrollbar, add_placeholder

SEARCH_ICON_SIZE: Final = 16
SEARCH_PLACEHOLDER: Final = "Search the guide"


class GuidePage(ttk.Frame):
    """The guide in a scrolling, searchable text."""

    def __init__(self, master: tk.Misc) -> None:
        """Create the page and fill it with the guide."""
        super().__init__(master, padding=24)
        ttk.Label(self, text="How to write a bot", style="Title.TLabel").pack(
            anchor="w", pady=(0, 12)
        )
        self._build_search()
        self._build_text()
        self._show(guide_blocks())

    def search(self, query: str) -> int:
        """Mark every place that contains ``query`` and show the first.

        Returns:
            How many places match; an empty query clears the marks.
        """
        self.text.tag_remove("match", "1.0", "end")
        wanted = query.strip()
        if not wanted:
            self.count_label.configure(text="")
            return 0
        found = 0
        length = tk.IntVar(self)
        index = "1.0"
        while True:
            start = self.text.search(
                wanted, index, stopindex="end", nocase=True, count=length
            )
            if not start:
                break
            end = f"{start}+{length.get()}c"
            self.text.tag_add("match", start, end)
            if found == 0:
                self.text.see(start)
            found += 1
            index = end
        self.count_label.configure(
            text=f"{found} found" if found else "Nothing found"
        )
        return found

    def _build_search(self) -> None:
        """The search field and how many places it found."""
        row = ttk.Frame(self)
        row.pack(fill="x", pady=(0, 12))
        field = RoundedPanel(row, fill=MIDNIGHT.surface, padding=8)
        field.pack(side="left")
        icon = tk.Canvas(
            field.inner,
            width=SEARCH_ICON_SIZE,
            height=SEARCH_ICON_SIZE,
            background=MIDNIGHT.surface,
            highlightthickness=0,
        )
        draw_icon(icon, IconName.SEARCH, SEARCH_ICON_SIZE, MIDNIGHT.muted)
        icon.pack(side="left", padx=(2, 6))
        self.search_variable = tk.StringVar(self)
        self.search_entry = tk.Entry(
            field.inner,
            textvariable=self.search_variable,
            width=32,
            font=BODY_FONT,
            background=MIDNIGHT.surface,
            foreground=MIDNIGHT.text,
            insertbackground=MIDNIGHT.text,
            relief="flat",
            highlightthickness=0,
        )
        self.search_entry.pack(side="left")
        self.placeholder_label = add_placeholder(
            self.search_entry, self.search_variable, SEARCH_PLACEHOLDER
        )
        self.search_entry.bind(
            "<Return>", lambda _event: self.search(self.search_entry.get())
        )
        self.count_label = ttk.Label(row, style="Muted.TLabel")
        self.count_label.pack(side="left", padx=12)

    def _build_text(self) -> None:
        """The read-only text with a scrollbar."""
        area = ttk.Frame(self)
        area.pack(fill="both", expand=True)
        self.text = tk.Text(
            area,
            wrap="word",
            font=BODY_FONT,
            background=MIDNIGHT.background,
            foreground=MIDNIGHT.text,
            borderwidth=0,
            highlightthickness=0,
            padx=4,
            spacing1=2,
            spacing3=2,
            cursor="arrow",
        )
        scrollbar = AutoScrollbar(
            area, orient="vertical", command=self.text.yview
        )
        self.text.configure(yscrollcommand=scrollbar.set)
        self.text.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.text.tag_configure(
            "heading",
            font=HEADING_FONT,
            foreground=MIDNIGHT.accent_text,
            spacing1=14,
            spacing3=6,
        )
        self.text.tag_configure(
            "code",
            font=CODE_FONT,
            foreground=MIDNIGHT.accent_text,
            background=MIDNIGHT.surface,
        )
        self.text.tag_configure(
            "item", font=SMALL_FONT, foreground=MIDNIGHT.muted, lmargin1=24
        )
        self.text.tag_configure("match", background=MIDNIGHT.accent_background)
        self.text.tag_raise("match")

    def _show(self, blocks: list[GuideBlock]) -> None:
        """Put the guide into the text and make it read-only."""
        for block in blocks:
            if block.kind == "heading":
                self.text.insert("end", block.text + "\n", ("heading",))
            elif block.kind == "code":
                self.text.insert("end", block.text, ("code",))
                self.text.insert("end", "\n")
            elif block.kind == "item":
                self.text.insert("end", block.text, ("code",))
                if block.detail:
                    self.text.insert("end", "\n" + block.detail, ("item",))
                self.text.insert("end", "\n")
            else:
                self.text.insert("end", block.text + "\n\n")
        self.text.configure(state="disabled")
