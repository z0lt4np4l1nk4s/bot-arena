"""Tests for the Midnight theme: ttk styles, fonts and the palette."""

import re
import tkinter as tk
import unittest
from pathlib import Path
from tkinter import font, ttk

from arena.gui.theme import (
    BODY_FONT,
    CODE_FONT,
    HEADING_FONT,
    MIDNIGHT,
    SCORE_FONT,
    SMALL_FONT,
    TITLE_FONT,
    apply_theme,
    use_dark_title_bar,
)
from gui_support import hidden_root

GUI_FOLDER = Path(__file__).parent.parent / "src" / "arena" / "gui"
COLOUR_LITERAL = re.compile(r"[\"']#[0-9a-fA-F]{6}[\"']")


class ThemeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = hidden_root(self)
        apply_theme(self.root)
        self.style = ttk.Style(self.root)

    def test_apply_theme_uses_clam(self) -> None:
        self.assertEqual(self.style.theme_use(), "clam")

    def test_accent_button_uses_the_accent(self) -> None:
        self.assertEqual(
            self.style.lookup("Accent.TButton", "background"),
            MIDNIGHT.accent,
        )

    def test_treeview_is_dark(self) -> None:
        self.assertEqual(
            self.style.lookup("Treeview", "fieldbackground"),
            MIDNIGHT.surface,
        )

    def test_named_fonts_exist(self) -> None:
        names = font.names(self.root)
        for name in (
            TITLE_FONT,
            HEADING_FONT,
            BODY_FONT,
            SMALL_FONT,
            SCORE_FONT,
            CODE_FONT,
        ):
            with self.subTest(name=name):
                self.assertIn(name, names)
        title = font.nametofont(TITLE_FONT, root=self.root)
        self.assertEqual(title.cget("size"), 20)
        self.assertEqual(title.cget("weight"), "bold")

    def test_text_is_not_too_small(self) -> None:
        # 9 and 10 point text was hard to read on a large screen.
        for name, smallest in ((BODY_FONT, 11), (SMALL_FONT, 10)):
            with self.subTest(font=name):
                size = font.nametofont(name, root=self.root).cget("size")
                self.assertGreaterEqual(size, smallest)

    def test_input_text_matches_body_text(self) -> None:
        text = font.nametofont("TkTextFont", root=self.root)
        body = font.nametofont(BODY_FONT, root=self.root)
        self.assertEqual(text.cget("size"), body.cget("size"))

    def test_title_style_makes_text_larger(self) -> None:
        # A font from the option database would override the styles'
        # fonts and leave every title as small as body text.
        title = ttk.Label(self.root, text="Title", style="Title.TLabel")
        body = ttk.Label(self.root, text="Title")
        self.assertGreater(title.winfo_reqheight(), body.winfo_reqheight())

    def test_apply_theme_twice_is_harmless(self) -> None:
        apply_theme(self.root)
        self.assertEqual(self.style.theme_use(), "clam")
        self.assertIn(TITLE_FONT, font.names(self.root))

    def test_dark_title_bar_never_raises(self) -> None:
        window = tk.Toplevel(self.root)
        window.withdraw()
        self.assertIsInstance(use_dark_title_bar(window), bool)


class PaletteTest(unittest.TestCase):
    def test_no_colour_literals_outside_theme(self) -> None:
        for path in sorted(GUI_FOLDER.glob("*.py")):
            if path.name == "theme.py":
                continue
            with self.subTest(module=path.name):
                text = path.read_text(encoding="utf-8")
                self.assertEqual(COLOUR_LITERAL.findall(text), [])


if __name__ == "__main__":
    unittest.main()
