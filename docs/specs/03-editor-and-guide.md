# Bot Arena: editor, bot guide and history actions

This document extends `01-bot-arena-design.md` and `02-ui-redesign.md`. Where they disagree, this one wins. Plan 09 updates section 5.3, section 5.4 and section 6 of `01` to match.

## 1. Intent

Plan 08 gave the window its dark look, but the Editor still looks like before, and writing a bot is hard. These are the user's own words from the hands-on rounds:
- the list and the buttons under it "are not okay";
- there is no search;
- Save is always there;
- the New bot dialog is white and asks only for a name;
- errors are hard to notice;
- types and classes are not coloured;
- the code feels cramped and does not follow the standards the project follows;
- "I literally know nothing" about how to write a bot.

The goal is an editor in which a user can find a bot, start a new one from a template, write it with help, check it and see clearly what is wrong. A built-in **guide** explains everything a bot can use. History gets the actions in its rows and a date filter.

## 2. Goals, non-goals, anti-goals

**Goals**
- The editor's bot list becomes a searchable table with actions in each row.
- One dark New bot dialog asks for the name and the template.
- Save is shown only when there are unsaved changes.
- Check shows a toast:
  - it spins while checking;
  - on success it turns green and disappears;
  - on failure it turns red and stays until it is closed, and the error line gets a red marker.
- Types and classes are coloured, lines have more space between them, and the editor helps with PEP 8: a ruler at 79, live style warnings, and a Tidy button for the safe fixes.
- A Guide page explains how to write a bot.
- History rows get Open and Delete actions, and there is a date filter.
- Every dialog the program opens itself is dark.

**Non-goals**
- A full code formatter (the standard library has none, and writing one is out of scope).
- Debugging or stepping through a bot.
- Undo across files.
- Changing the bot API or the game rules.

**Anti-goals** (the plan fails if any of these happens)
- Any dependency outside the standard library.
- Icons that need fonts which a minimal Linux may lack (emoji); icons are drawn as vectors as before.
- Losing existing editor behaviour:
  - completion;
  - unsaved-change questions;
  - Check in a separate process;
  - read-only built-in bots;
  - copy of a built-in bot;
  - rename and delete rules.
- A Tidy that changes what the code does.

## 3. Constraints
Same as `02` §3: Python 3.10, standard library only, every colour from the palette, tkinter only on the main thread, TDD, and the quality gates.

## 4. Approaches considered (the builder's calls, for the user to check while reading)

1. **Bot list:**
   - **Chosen:** a custom scrolling list of rows, each a frame with the name, a "built-in" tag and vector icon buttons. Few bots exist, so a custom list stays simple, and vector icons work everywhere.
   - Rejected: a Treeview with icon characters in extra columns. Those characters are fonts, which a minimal Linux may not have.
2. **Dialogs:**
   - **Chosen:** our own small dark dialogs (a `Toplevel` that is modal, centred over the window, closes with Esc and accepts with Enter).
   - Rejected: keeping the native `messagebox`/`simpledialog`. They cannot be made dark, and on Linux they look different again.
3. **Guide content:**
   - **Chosen:** a fixed introduction written by us, plus reference sections **generated from `arena.api`** by reading the dataclass fields, type hints and docstrings with `inspect`/`typing`. The reference can then never drift away from the code, and it uses the project's introspection, as completion already does.
   - Rejected: only hand-written text, which goes stale.
4. **Where the guide lives:**
   - **Chosen:** a sixth page, **Guide**, in the side menu, plus a "?" icon in the editor header that opens it.
   - Rejected:
     - a panel inside the editor, which takes room from the code;
     - only the README, which the user does not see while writing.

## 5. Editor

**Layout** (as in the approved mockup `editor-layout.html`):
- **Left column (220 px):**
  - an accent **+ New bot** button;
  - a **search** field: it filters by name as you type, ignoring case; Esc clears it;
  - the bot list.
- **Bot list rows:**
  - built-in bots first, with a small "built-in" tag and a **copy** icon;
  - user bots with **rename** and **delete** icons;
  - clicking a row opens it, and the open bot's row is highlighted in the accent colours;
  - icons show their action in the hint line on hover;
  - when the search finds nothing: "No bot matches".
- **Header:**
  - the file name, with a ● in the accent colour when there are unsaved changes;
  - the **Save** button (accent), only while there are unsaved changes;
  - **Check** (ghost);
  - **Tidy** (ghost);
  - the **?** icon (Guide).
  - Ctrl+S saves.
- **New bot dialog:**
  - the name field, with the same rules as today and the error shown inside the dialog;
  - four template cards: **Empty** (waits every turn; the shortest file that is still a valid bot), **Easy**, **Medium**, **Hard** (a copy of the built-in, renamed, as Copy does today);
  - Empty is selected by default;
  - Create / Cancel.
- **Rename** and **copy** use the same dark name dialog (one field).
- **Delete** and the **unsaved-changes question** (Save / Don't save / Cancel) use a dark confirm dialog.

**Check toast**:
- **Where:** top-right over the code.
- **While checking:** "Checking…" with a spinner drawn on a Canvas, about 12 frames a second.
- **Success:** a green "Check passed", which fades away after about 2.5 s.
- **Error:**
  - the toast turns red ("Check failed"), shows the error text and "line N", and has a close ×;
  - it stays until it is closed, or until the text changes and a new check starts;
  - clicking "line N" moves the cursor to that line;
  - the line number gets a red ● in the gutter, and the line keeps a faint red background (lighter than today).
- **Only one toast:** starting another check replaces it.

**Highlighting**:
- A new token kind, **type**, in the accent text colour (`#5eead4`). It covers:
  - names that start with an upper-case letter and are not constants (`ALL_CAPS` stays normal);
  - the built-in types: `int`, `float`, `str`, `bool`, `list`, `dict`, `tuple`, `set`, `frozenset`, `bytes`, `object`, `type`.
- A selection stays readable: the selection colour sits above the token colours.

**Spacing and PEP 8** (option A, chosen by the user):
- **Spacing:** 3 px of extra space above and below each line.
- **Ruler:** a thin line at column 79, drawn behind the text, that moves with horizontal scrolling.
- **Live style warnings**, worked out after typing like the highlighting:
  - a line longer than 79 characters;
  - a tab in the indentation;
  - trailing whitespace;
  - fewer than two blank lines before a top-level `def` or `class`;
  - a missing newline at the end of the file.
- **How warnings show:**
  - a yellow ● in the gutter;
  - a status line under the code: "2 style warnings · line 14: line is longer than 79 characters". Clicking it goes to the next warning.
- **Tidy:** removes trailing whitespace, turns tabs in indentation into 4 spaces, and ends the file with exactly one newline. That is all. It can be undone with Ctrl+Z as one step.
- The checks and Tidy are pure functions on text, with doctests.

## 6. Guide page

A read-only, scrollable page in the theme, with headings and code in the code font. Its sections:
1. **Your first bot:** the smallest bot, and how to create, check and play it.
2. **The rules in short:** map, turns, actions, shooting, traps, crystals, golden crystal, time limit. Taken from spec 01 §4.
3. **The bot class:** `name` and `decide(self, state) -> Action`; what happens when it is slow or crashes.
4. **What `decide` receives:** every field of `BotState` and the objects inside it (`me`, `opponent`, `map`, `rules`, crystals, golden, events), with type and description, **generated** from the dataclasses.
5. **What a bot can do:** every `Action` constructor, generated.
6. **Helpers in `arena.api`:** signature and first docstring line of each, generated.
7. **Tips:** the message is shown in the log; use `distances_from` to avoid recomputing paths.

A search field at the top of the page highlights matches in the text and jumps to the first one.

## 7. History actions and date filter

- **Actions in each row:** two narrow columns at the end, with the symbols ▶ (open) and ✕ (delete). Both are in the basic Unicode shapes that DejaVu Sans and Segoe UI have, so no emoji is needed.
  - A click in one of them acts on that row.
  - Double-click to open still works.
  - The **Open** and **Delete** buttons above the table go away.
- **Date filter:** a drop-down next to the bot filter with **Any time**, **Today**, **Last 7 days** and **Last 30 days**. It is applied together with the bot filter, by a pure function.

## 8. Rounded corners (asked for by the user, 2026-11-29)

Our own widgets get rounded corners (radius about 8 px). Each one draws its background as a rounded rectangle on a Canvas (a smoothed polygon) and holds its content in a frame placed inside. It redraws when resized and needs no images:
- **cards**: the stripe follows the rounded edge;
- **the segmented switch**: a rounded track, with the selected segment as a rounded pill;
- **side menu items**;
- **the toast**;
- **the new dialogs**.

**Buttons**: the accent and ghost ttk buttons are replaced by our own **rounded button**. Outside it behaves like a ttk button, so the rest of the code and the tests do not change:
- `invoke()`;
- `state([...])` / `instate([...])` with `disabled`;
- `configure(text=...)` / `cget("text")`;
- hover and pressed colours;
- keyboard focus, with Space and Enter to press it.

Inputs, drop-down lists and tables stay square. They are drawn by ttk and cannot be rounded without images.

## 9. Match log: a colour per action (asked for by the user, 2026-11-29)

The user asked for a coloured tag in the Action column; a whole coloured row is fine too.

**Chosen:**
- **The row:** keeps its bot's colour (blue or red), as today.
- **The Action column:** becomes the table's first (tree) column. A Treeview can show an image only in that column; no other cell can have its own colour.
- **The tag:** in front of the action text sits a small rounded **pill** in the action's colour. The pill is drawn in code with `PhotoImage.put`, so no image files are needed.
- **Column order:** Action · Turn · Bot · Message · ms.
- **Problems:** a row with a timeout or an error turns red, and its pill is red too.

**Action colours:**

| Action | Colour |
|---|---|
| move | text `#e2e8f0` |
| shoot | orange `#fb923c` |
| place a trap | purple `#c084fc` |
| wait | muted `#94a3b8` |
| a timeout or an error | error `#f87171` (wins over the action) |

The colours come from the palette.

## 10. Left to the builder
- Module split, as long as the dialogs, toast, bot list, guide and style checks are separate, tested units.
- Exact sizes, timings and wording of hints.
- How the generated guide formats types (for example `Mapping[Position, int]` shown as written in the code).
