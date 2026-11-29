"""The Midnight theme: every colour, font and ttk style of the window.

All colours of the GUI live here, so the look changes in one place.
The theme is built on ttk's ``clam`` theme, which exists on every
system and draws the same everywhere, and needs no images or extra
packages.
"""

import ctypes
import sys
import tkinter as tk
from collections.abc import Mapping
from dataclasses import dataclass
from tkinter import font, ttk
from types import MappingProxyType
from typing import Final

from arena.model.side import Side


@dataclass(frozen=True)
class Palette:
    """The named colours of a theme."""

    background: str
    surface: str
    sidebar: str
    sidebar_border: str
    input: str
    border: str
    hover: str
    text: str
    muted: str
    accent: str
    accent_text: str
    accent_background: str
    blue: str
    blue_light: str
    red: str
    red_light: str
    golden: str
    error: str
    success: str
    disabled: str
    floor: str
    grid: str
    wall: str
    blue_base: str
    red_base: str
    flash: str


MIDNIGHT: Final = Palette(
    background="#0f172a",
    surface="#1e293b",
    sidebar="#111c33",
    sidebar_border="#1e2a44",
    input="#0f172a",
    border="#334155",
    hover="#273449",
    text="#e2e8f0",
    muted="#94a3b8",
    accent="#14b8a6",
    accent_text="#5eead4",
    accent_background="#134e4a",
    blue="#3b82f6",
    blue_light="#93c5fd",
    red="#ef4444",
    red_light="#fca5a5",
    golden="#f2c230",
    error="#f87171",
    success="#4ade80",
    disabled="#475569",
    floor="#172036",
    grid="#1e293b",
    wall="#334155",
    blue_base="#1e3a8a",
    red_base="#7f1d1d",
    flash="#ffd34d",
)

SIDE_COLOURS: Final[Mapping[Side, str]] = MappingProxyType(
    {Side.BLUE: MIDNIGHT.blue, Side.RED: MIDNIGHT.red}
)
SIDE_LIGHT_COLOURS: Final[Mapping[Side, str]] = MappingProxyType(
    {Side.BLUE: MIDNIGHT.blue_light, Side.RED: MIDNIGHT.red_light}
)
BASE_COLOURS: Final[Mapping[Side, str]] = MappingProxyType(
    {Side.BLUE: MIDNIGHT.blue_base, Side.RED: MIDNIGHT.red_base}
)
CRYSTAL_COLOURS: Final[Mapping[Side, str]] = MappingProxyType(
    {Side.BLUE: "#5fa2ff", Side.RED: "#ff7b7b"}
)
CRYSTAL_OUTLINES: Final[Mapping[Side, str]] = MappingProxyType(
    {Side.BLUE: "#1f56b8", Side.RED: "#b02c2c"}
)
GOLDEN_OUTLINE: Final = "#9a7300"
# The marker of a stunned or trapped bot.
STUNNED_COLOUR: Final = "#f2b134"

# The code editor: token colours by highlight tag, and the editor itself.
EDITOR_COLOURS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "keyword": "#c084fc",
        "builtin": "#22d3ee",
        "string": "#fcd34d",
        "comment": "#64748b",
        "number": "#fb923c",
        "definition": "#60a5fa",
        "type": MIDNIGHT.accent_text,
    }
)
EDITOR_SELECTION: Final = MIDNIGHT.border
ERROR_LINE_BACKGROUND: Final = "#7f1d1d"
LINE_NUMBERS_COLOUR: Final = "#64748b"
LINE_NUMBERS_BACKGROUND: Final = MIDNIGHT.sidebar

# The colour of each kind of action in the match log.
ACTION_COLOURS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "move": MIDNIGHT.text,
        "shoot": "#fb923c",
        "trap": "#c084fc",
        "wait": MIDNIGHT.muted,
    }
)

TITLE_FONT: Final = "ArenaTitle"
HEADING_FONT: Final = "ArenaHeading"
BODY_FONT: Final = "ArenaBody"
SMALL_FONT: Final = "ArenaSmall"
SCORE_FONT: Final = "ArenaScore"
MENU_FONT: Final = "ArenaMenu"
CODE_FONT: Final = "ArenaCode"

# Name, size and weight of the fonts in the default family.
_TEXT_FONTS: Final = (
    (TITLE_FONT, 20, "bold"),
    (HEADING_FONT, 13, "bold"),
    (BODY_FONT, 11, "normal"),
    (SMALL_FONT, 10, "normal"),
    (SCORE_FONT, 18, "bold"),
    (MENU_FONT, 12, "normal"),
)
_DARK_MODE_ATTRIBUTE: Final = 20
# Space above and below the text of an input, before matching buttons.
INPUT_PADDING: Final = 4
# Space above and below a button's text.
BUTTON_VERTICAL_PADDING: Final = 8


def apply_theme(root: tk.Misc) -> None:
    """Make the window dark: fonts, ttk styles and drop-down lists.

    Safe to call more than once on the same root.
    """
    _create_fonts(root)
    style = ttk.Style(root)
    style.theme_use("clam")
    _configure_base_styles(style)
    _configure_buttons(style)
    _configure_inputs(style)
    _configure_tables(style)
    _configure_named_styles(style)
    _configure_option_database(root)
    _match_input_height(root, style)
    if isinstance(root, (tk.Tk, tk.Toplevel)):
        root.configure(background=MIDNIGHT.background)


def use_dark_title_bar(window: tk.Tk | tk.Toplevel) -> bool:
    """Ask Windows for a dark title bar; other systems decide themselves.

    Returns:
        Whether the title bar was made dark.
    """
    if sys.platform != "win32":
        return False
    try:
        window.update_idletasks()
        handle = ctypes.windll.user32.GetParent(window.winfo_id())
        value = ctypes.c_int(1)
        result = ctypes.windll.dwmapi.DwmSetWindowAttribute(
            handle,
            _DARK_MODE_ATTRIBUTE,
            ctypes.byref(value),
            ctypes.sizeof(value),
        )
    except (AttributeError, OSError):
        # Older Windows versions lack the call or the attribute.
        return False
    return int(result) == 0


def _create_fonts(root: tk.Misc) -> None:
    """Create the named fonts once, in the system's default family.

    They are created through Tcl, not as ``Font`` objects, so no Python
    object can delete them when it is collected.
    """
    existing = set(font.names(root))
    family = font.nametofont("TkDefaultFont", root=root).actual("family")
    fixed = font.nametofont("TkFixedFont", root=root).actual("family")
    fonts = [*_TEXT_FONTS, (CODE_FONT, 11, "normal")]
    # Entries and drop-down lists use Tk's text font: same size as body.
    root.tk.call(
        "font", "configure", "TkTextFont", "-family", family, "-size", 11
    )
    for name, size, weight in fonts:
        chosen = fixed if name == CODE_FONT else family
        command = "configure" if name in existing else "create"
        root.tk.call(
            "font",
            command,
            name,
            "-family",
            chosen,
            "-size",
            size,
            "-weight",
            weight,
        )


def _configure_base_styles(style: ttk.Style) -> None:
    """Colours every ttk widget starts from."""
    palette = MIDNIGHT
    style.configure(
        ".",
        background=palette.background,
        foreground=palette.text,
        fieldbackground=palette.input,
        bordercolor=palette.border,
        lightcolor=palette.surface,
        darkcolor=palette.surface,
        troughcolor=palette.border,
        selectbackground=palette.accent_background,
        selectforeground=palette.text,
        insertcolor=palette.text,
        focuscolor=palette.accent,
        font=BODY_FONT,
    )
    style.map(".", foreground=[("disabled", palette.disabled)])
    for name in ("TFrame", "TLabel", "TPanedwindow"):
        style.configure(name, background=palette.background)
    style.configure("TLabel", foreground=palette.text)
    for name in ("TRadiobutton", "TCheckbutton"):
        style.configure(
            name,
            background=palette.background,
            foreground=palette.text,
            indicatorbackground=palette.input,
        )
        style.map(name, background=[("active", palette.background)])
    style.configure(
        "TScrollbar",
        background=palette.surface,
        troughcolor=palette.background,
        bordercolor=palette.background,
        arrowcolor=palette.muted,
    )
    style.map("TScrollbar", background=[("active", palette.hover)])
    style.configure(
        "TProgressbar",
        background=palette.accent,
        troughcolor=palette.border,
        bordercolor=palette.border,
        lightcolor=palette.accent,
        darkcolor=palette.accent,
    )
    style.configure(
        "Horizontal.TScale",
        background=palette.accent,
        troughcolor=palette.border,
        bordercolor=palette.background,
        lightcolor=palette.accent,
        darkcolor=palette.accent,
    )


def _configure_buttons(style: ttk.Style) -> None:
    """Normal, accent (main action) and ghost (outline) buttons."""
    palette = MIDNIGHT
    style.configure(
        "TButton",
        background=palette.surface,
        foreground=palette.text,
        bordercolor=palette.border,
        lightcolor=palette.surface,
        darkcolor=palette.surface,
        padding=(12, 6),
    )
    style.map(
        "TButton",
        background=[
            ("disabled", palette.background),
            ("pressed", palette.accent_background),
            ("active", palette.hover),
        ],
    )
    style.configure(
        "Accent.TButton",
        background=palette.accent,
        foreground=palette.background,
        bordercolor=palette.accent,
        lightcolor=palette.accent,
        darkcolor=palette.accent,
        padding=(18, 6),
    )
    style.map(
        "Accent.TButton",
        background=[
            ("disabled", palette.border),
            ("pressed", palette.accent_background),
            ("active", palette.accent_text),
        ],
        foreground=[("disabled", palette.muted)],
        bordercolor=[("disabled", palette.border)],
    )
    style.configure(
        "Ghost.TButton",
        background=palette.background,
        foreground=palette.muted,
        bordercolor=palette.border,
        lightcolor=palette.background,
        darkcolor=palette.background,
    )
    style.map(
        "Ghost.TButton",
        background=[("active", palette.surface)],
        foreground=[("disabled", palette.disabled), ("active", palette.text)],
    )


def _configure_inputs(style: ttk.Style) -> None:
    """Entries, drop-down lists and spin boxes."""
    palette = MIDNIGHT
    for name in ("TEntry", "TCombobox", "TSpinbox"):
        style.configure(
            name,
            fieldbackground=palette.input,
            background=palette.surface,
            foreground=palette.text,
            bordercolor=palette.border,
            lightcolor=palette.input,
            darkcolor=palette.input,
            arrowcolor=palette.muted,
            insertcolor=palette.text,
            padding=(6, INPUT_PADDING),
        )
        style.map(
            name,
            fieldbackground=[
                ("readonly", palette.input),
                ("disabled", palette.background),
            ],
            foreground=[("disabled", palette.disabled)],
            bordercolor=[("focus", palette.accent)],
            selectbackground=[("readonly", palette.input)],
            selectforeground=[("readonly", palette.text)],
        )


def _configure_tables(style: ttk.Style) -> None:
    """Tables (Treeview) and their headings."""
    palette = MIDNIGHT
    style.configure(
        "Treeview",
        background=palette.surface,
        fieldbackground=palette.surface,
        foreground=palette.text,
        bordercolor=palette.surface,
        lightcolor=palette.surface,
        darkcolor=palette.surface,
        rowheight=30,
    )
    style.map(
        "Treeview",
        background=[("selected", palette.accent_background)],
        foreground=[("selected", palette.text)],
    )
    style.configure(
        "Treeview.Heading",
        background=palette.surface,
        foreground=palette.muted,
        bordercolor=palette.border,
        lightcolor=palette.surface,
        darkcolor=palette.surface,
        relief="flat",
        font=SMALL_FONT,
        padding=(6, 4),
    )
    style.map("Treeview.Heading", background=[("active", palette.hover)])


def _configure_named_styles(style: ttk.Style) -> None:
    """Styles the pages ask for by name."""
    palette = MIDNIGHT
    labels = {
        "Title.TLabel": {"font": TITLE_FONT},
        "Heading.TLabel": {"font": HEADING_FONT},
        "Muted.TLabel": {"foreground": palette.muted},
        "Small.TLabel": {"foreground": palette.muted, "font": SMALL_FONT},
        "Score.TLabel": {
            "foreground": palette.accent_text,
            "font": SCORE_FONT,
        },
        "Error.TLabel": {"foreground": palette.error},
        "Success.TLabel": {"foreground": palette.success},
        "Blue.TLabel": {"foreground": palette.blue_light},
        "Red.TLabel": {"foreground": palette.red_light},
        "Card.TLabel": {"background": palette.surface},
        "CardMuted.TLabel": {
            "background": palette.surface,
            "foreground": palette.muted,
            "font": SMALL_FONT,
        },
    }
    for name, options in labels.items():
        style.configure(name, **options)
    style.configure("Card.TFrame", background=palette.surface)
    style.configure("Sidebar.TFrame", background=palette.sidebar)


def button_height(root: tk.Misc) -> int:
    """The height of every button: one line of body text and padding."""
    linespace = font.nametofont(BODY_FONT, root=root).metrics("linespace")
    return int(linespace) + 2 * BUTTON_VERTICAL_PADDING


def _match_input_height(root: tk.Misc, style: ttk.Style) -> None:
    """Make entries, drop-downs and spin boxes as tall as buttons.

    A row of inputs and buttons then lines up. The heights depend on the
    font and the screen scaling, so they are measured, not guessed.
    """
    entry = ttk.Entry(root)
    missing = button_height(root) - entry.winfo_reqheight()
    entry.destroy()
    top = INPUT_PADDING + missing // 2
    bottom = INPUT_PADDING + missing - missing // 2
    for name in ("TEntry", "TCombobox", "TSpinbox"):
        style.configure(name, padding=(6, top, 6, bottom))


def _configure_option_database(root: tk.Misc) -> None:
    """Colours of the plain tk parts: the list a drop-down opens."""
    palette = MIDNIGHT
    options = {
        "*TCombobox*Listbox.background": palette.surface,
        "*TCombobox*Listbox.foreground": palette.text,
        "*TCombobox*Listbox.selectBackground": palette.accent_background,
        "*TCombobox*Listbox.selectForeground": palette.text,
        "*TCombobox*Listbox.font": BODY_FONT,
    }
    for pattern, value in options.items():
        root.option_add(pattern, value)
