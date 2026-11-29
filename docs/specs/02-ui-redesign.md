# Bot Arena: UI redesign (look and pages)

This document extends `01-bot-arena-design.md`. Where the two disagree, this one wins, and plan 08 updates section 4.6 and section 5 of `01` to match.

## 1. Intent

A hands-on round showed that the window works but looks like it was made only to work: it is too plain and too cluttered. The default Windows theme, small notebook tabs, and the match log takes two thirds of the viewer. The goal is a **modern, dark, calm** application in which the **game is the centre of attention**.

The work is split into two plans:
- **Plan 08 (this document):** dark theme, side menu, the Play, Match Viewer, History and Series pages, and a turn limit of 500.
- **Plan 09 (a separate document later):** the Editor (bot search, templates, highlighting of types and classes, readable selection, a "checking" toast, more line spacing and PEP 8 help) and in-app documentation on how to write a bot.

## 2. Goals, non-goals, anti-goals

**Goals**
- One dark theme, "Midnight", across every page.
- A side menu replaces the notebook tabs.
- On the Match Viewer the map is big and in the middle, and the score is easy to read at a glance.
- The Play, History and Series pages look like the approved mockups (section 6).
- A duel can reach its end in normal play: the turn limit becomes 500.

**Non-goals**
- No light theme and no switching between themes. The colours live in one module, so a second theme stays possible later.
- No change to how matches, series or storage work (except the turn limit).
- No change to the Editor page beyond the new colours (that is plan 09).

**Anti-goals** (the redesign fails if any of these happens, even if it looks good)
- **Any dependency outside the standard library.** This includes theme packages and image files: the application must run on a minimal Linux with only Python, Tk and X11.
- Something that only works or only looks right on Windows.
- A page that becomes slower or freezes. Live matches must still play smoothly.
- Existing behaviour that is lost: everything the spec describes keeps working, including Stop, rewinding, sounds, sorting, filters, deleting, opening from history and unsaved-change questions.

## 3. Constraints

- Python 3.10, standard library only, tkinter/ttk. The rules in `Projekt/CLAUDE.md` and `.claude/rules/` apply: TDD, the quality gates, full names, everything in English.
- The window code still touches tkinter only on the main thread.
- Windows (where development happens) and Linux must give the same look.
- Fonts: the default Tk font family, so it works without installed fonts. Only sizes and weights are set, and code uses the Tk monospace font family.

## 4. Approaches considered

1. **Own ttk theme based on "clam" plus a few custom widgets** (**chosen**). The colours live in one palette module. The built-in `clam` theme is configured with the Midnight colours: frames, labels, buttons, Treeview, scrollbars, Combobox (including its drop-down list via the option database), Spinbox, Entry, Progressbar and Scale. The pieces ttk cannot draw well are small custom widgets drawn with Canvas/Frame, like the existing vector icons: side menu, segmented switch, card, primary button, and (in plan 09) the toast. Standard library only, the same on Windows and Linux, and Treeview stays.
2. *A ready-made Tcl theme with images (Sun Valley, Azure).* Smoothest look, but it is foreign code with PNG assets in the repository, does not look like our own work and is harder to recolour. Rejected.
3. *No ttk, only tk widgets and Canvas.* Full control, but tables would have to be written from scratch: much work and many places for bugs. Rejected.

## 5. Theme "Midnight"

**Palette** (one module, named colour tokens; no colour literals elsewhere in the GUI except the map's game colours, which also move into the palette):

| Token | Colour | Used for |
|---|---|---|
| background | `#0f172a` | window, page background |
| surface | `#1e293b` | cards, panels, table background, inputs on pages |
| sidebar | `#111c33` | side menu background (with a `#1e2a44` border line) |
| input | `#0f172a` | the field inside a card (combobox, entry) |
| border | `#334155` | lines, outline buttons, slider tracks, walls |
| text | `#e2e8f0` | normal text |
| muted | `#94a3b8` | labels, secondary text, inactive menu items |
| accent | `#14b8a6` | primary buttons, selected segment, progress, slider fill |
| accent text | `#5eead4` | accent text on dark (the "Bot Arena" title, the selected menu item) |
| accent background | `#134e4a` | selected menu item, selected table row, current log row |
| blue / blue light | `#3b82f6` / `#93c5fd` | Blue bot: strong (borders, bot) and light (text) |
| red / red light | `#ef4444` / `#fca5a5` | Red bot |
| golden | `#f2c230` | golden crystal (unchanged) |
| error / success | `#f87171` / `#4ade80` | error and success messages |

**Map on the dark theme:** floor `#172036`, grid lines `#1e293b`, walls `#334155`. Bases are tinted cells in the bot's colour. Crystals, bots, traps, shots and effects keep their meaning and owner colour, adjusted only where they would disappear on the dark floor. The map in the viewer must stay readable at a glance. This is checked by eye with a screenshot in the plan.

**Fonts** (named fonts created once): title 18 bold, section heading 12 bold, body 10, small 9 (labels, upper case, a little letter spacing where Tk allows), score 16 bold, monospace for code and seeds.

**Widgets** (custom, small, each with its own tests):
- **Side menu:** the "Bot Arena" title in accent text, then one item per page (Play, Viewer, Editor, History, Series). Each item has a vector icon (new icons in the existing icon set) and a label. The selected item has the accent background and accent text; the others are muted, with a hover highlight. Keyboard: Ctrl+1 … Ctrl+5 switch pages (builder's call, kept small).
- **Segmented switch:** two or more options side by side, one selected (accent background, dark text), and a callback when the choice changes. Used for Duel/Solo on Play and History.
- **Card:** a surface frame with a small upper-case label, optionally with a coloured top or left stripe (blue, red or accent).
- **Primary button:** the accent background, dark bold text and a disabled look. Ghost button: border only, muted text. These can be ttk styles (`Accent.TButton`, `Ghost.TButton`) if clam allows it, which is the builder's call.

**Window title bar:** on Windows, ask the system for a dark title bar (DWM attribute through `ctypes`, like the existing DPI call), and ignore it silently where that is not possible. On Linux the window manager decides.

**Dialogs** (`messagebox`, `simpledialog`) stay native. That is accepted.

## 6. Pages (approved mockups)

The mockups the user approved are in the brainstorm folder (`.superpowers/brainstorm/…/content/`: `visual-style.html` option B, `viewer-layout.html` option B, `pages.html`). They show the layout and the look; **where the text below differs from a mockup, the text wins**. For example, the mockup's "12 hits" on the series cards is illustrative only: hits are not recorded, and the redesign does not change the series runner or storage.

**Navigation.** The main window is a side menu on the left and a content area on the right that shows one page at a time. It replaces `ttk.Notebook`. The window's public behaviour stays the same for the rest of the code and the tests:
- show a page;
- which page is shown;
- the titles in order;
- reading the bots or history again when a page is shown;
- the viewer opening when a match starts or is opened from history.

The menu title for the Match Viewer is "Viewer".

**Play.**
- Title "Start a match", then a Duel/Solo segmented switch.
- **Duel:** two cards side by side with "vs" between them: "Blue bot" (blue stripe) and "Red bot" (red stripe), each with a bot drop-down.
- **Solo:** one card "Bot" (accent stripe) with one drop-down and a muted line under it: "Collect all 9 crystals as fast as possible." (the number comes from the rules) and, if the seed has a record, "Best on this seed: N turns (Bot)." It updates when the seed changes.
- Below the cards: Seed field and a "Random" ghost button.
- Then the primary button: "Start match" in Duel, "Start run" in Solo. A Stop ghost button is visible only while a match runs.
- A message line for info and errors.
- Which bot was chosen in Duel is kept when switching to Solo and back (the Solo bot = the Blue choice).

**Match Viewer (layout B).**
- **Scoreboard across the top:** a Blue card on the left (name, delivered x/9, carrying, + golden, shot ready/cooldown, traps), the score in the middle in large accent text (`6 : 5`), and the Red card on the right, mirrored. Below or beside it: mode, seed, and "golden crystal in play" when it is.
  - **Solo:** one card with the bot and "Delivered x of 9", and the turn counter.
- **Map:** in the middle, as large as the space allows, square, centred.
- **Playback bar** along the bottom:
  - icons first, previous, play/pause, next and last;
  - the turn label "Turn 185 / 500";
  - the turn slider and the speed slider;
  - the sound button;
  - a "Log" toggle button.
- **Log panel** on the right of the map, toggled by the Log button.
  - It is open by default when the window is wide enough and closed when it is narrow. While the user has not touched the button, it follows the window width (threshold: the builder's call, about 1400 px). After a click, the user's choice stays for the session.
  - Columns: Turn, Bot, Action, Message, ms (thinking time). A row with a problem (timeout, error) is shown in the error colour, with the problem text in the message column.
  - Clicking a row jumps to that turn. The current turn is highlighted with the accent background and kept in view.
- Everything else stays the same: live play at the chosen speed, animations, sounds, results, and what a stopped or finished match shows.

**History.**
- At the top: a Duel/Solo segmented switch on the left. On the right: a bot filter drop-down ("All bots" and every bot), "Open" and "Delete".
- **Duel view:** columns Date, Blue, Red, Result, Turns, Seed.
  - Treeview can colour only whole rows, not cells or pills, so the **whole row takes the winner's light colour**: Blue win in blue light, Red win in red light, draw in muted. The result text itself stays as today ("Blue wins 8:3", "Draw 6:6"). (Design call; the mockup's pills and per-cell colours are not possible in Treeview.)
- **Solo view:** columns Date, Bot, Turns (or "did not finish, 5 / 9"), Seed, and a "★ record" mark on the run that holds the record for its seed.
  - The separate "Solo records" table is removed. Its information is the star.
- Sorting by clicking a header, double-click to open, and deleting the selected match keep working in both views (Open and Delete are in both). There is no new "delete all".
- The date is shown shorter ("28.11. 22:48"; the year only when it is not the current year). That is the builder's call.

**Series.**
- **Settings in one row:** cards "First bot", "Second bot", "Matches" (spinbox) and the primary button "Run series". The starting seed stays available in the same row; where exactly is the builder's call.
- **Progress row:** progress bar (accent) and "13 / 20 matches", with a Stop ghost button while running.
- **Result:** two cards, one per bot.
  - Each card shows the name, wins in large text (the leader's in accent), and a muted line: draws · losses · win % · average delivered · average thinking time · errors and timeouts.
  - "(second)" marks the second copy of the same bot, as today.
- **"Series history"** (renamed from "Saved series"): a table with Date, First, Second, Matches, Start seed, Result ("8 : 9, 3 draws"). Selecting a row shows its result in the two cards. (There is no delete for a saved series, as today.)

**Editor:** only the theme colours in plan 08 (dark background, light text, highlight colours adjusted so all token kinds stay readable on dark). Everything else is in plan 09.

## 7. Rules change

- **Duel turn limit: 200 → 500** (the rules configuration default and spec 4.6).
- The solo limit stays 300.
- Old saved matches keep their own turn count, so nothing in storage changes.

## 8. Left to the builder

- Module names and split, as long as there is one palette module, and the custom widgets are small and tested.
- Exact paddings, sizes, the log-panel width threshold, icon shapes for the menu items, and hover colours.
- How to test the look. Behaviour gets unit tests (switch callbacks, menu selection, log panel opening by width, Solo hides the second bot, the record line, history views, the series history name). The look is checked with screenshots in the plan's final task, which the user reviews.
- Keeping the existing GUI tests working by keeping the window's public behaviour, adjusting only what really changed: tab titles, the removed solo records table, and the renamed series list.
