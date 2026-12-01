# Bot Arena

A desktop application where you write your own bots in Python and watch them compete on a 20×20 grid.

**Python 3.10 or newer** (tested on 3.10 and 3.15) · **standard library only** (tkinter, sqlite3, asyncio, threading, multiprocessing) · works offline

![A live match: Hard (blue) against Medium (red), with the turn log on the right](docs/images/live-match.gif)

Each bot is a small Python class. Every turn the game shows it what it can see and the bot answers with one action: move, shoot, place a hidden trap or wait. Bots collect crystals of their own colour and carry them home; the first to deliver all of them wins. Every match is saved and can be replayed turn by turn, with each bot's own explanation of why it did what it did.

## Contents

- [Features](#features)
- [Requirements and installation](#requirements-and-installation)
- [Running](#running)
- [The game](#the-game)
- [Writing a bot](#writing-a-bot)
- [Screens](#screens)
- [Project structure](#project-structure)
- [Tests and quality checks](#tests-and-quality-checks)
- [Where each course topic is used](#where-each-course-topic-is-used)
- [AI usage](#ai-usage)

## Features

- **Duel**: two bots on a random map: your bot against a built-in one (Easy, Medium, Hard) or against another of your bots.
- **Solo**: one bot collects all its crystals as fast as it can; the best result on every map is kept as a record.
- **Viewer**: watch a match live or replay a saved one. Play, pause, step, jump to any turn and change the speed. Shots, traps, hits and deliveries are animated, with sound. The log groups both bots' actions under each turn, with a coloured tag per action and the bot's message.
- **No spoilers**: while a match is played live, the viewer does not reveal how long it will last or what happens next.
- **Editor**: write bots in the app. It has syntax highlighting, code completion, a line ruler, style warnings, **Tidy** (fixes indentation and spacing) and **Check** (runs the bot in a separate process and points at the line with the error). New bots start from a template: empty, or a copy of a built-in bot. A bot with an error is marked and cannot be chosen for a match.
- **History**: every match is saved in a SQLite database. Filter by bot and by day (calendar), sort by any column, then open ▶, play again ↻ or delete ✕.
- **Series**: the same two bots play many matches on different maps, in parallel. The result shows wins, draws, average delivered crystals, thinking time, errors and timeouts. Every series is saved and can be run again.
- **Guide**: a built-in, searchable guide to writing bots. It is generated from the bot API itself, so it is always up to date.
- **Command line**: play a match in the terminal without opening the window.

## Requirements and installation

- **Python 3.10 or newer** with tkinter. Tested on Python 3.10 (Tk 8.6) and Python 3.15 (Tk 9.0).
  - Windows and macOS installers from python.org include tkinter.
  - On Debian or Ubuntu, install it with `sudo apt install python3.10 python3-tk`.
- Nothing else is needed to run the program: it uses only the standard library and needs no internet connection.
- Sound plays on Windows out of the box, and on Linux when `aplay` or `paplay` is available. Without either, the app runs silently.

```bash
git clone https://github.com/z0lt4np4l1nk4s/bot-arena.git
cd bot-arena
```

`requirements.txt` lists only the development tools: linting, formatting and type checking. You need them only to run the quality checks:

```bash
python -m venv venv
venv\Scripts\activate            # Windows
source venv/bin/activate         # Linux / macOS
pip install -r requirements.txt
```

## Running

```bash
python src/main.py                                  # open the window
python src/main.py play Hard Medium --seed 3        # one duel in the terminal
python src/main.py play user_bots/my_bot.py Hard    # your bot against Hard
python src/main.py play Medium --solo               # a solo run
python src/main.py --help                           # all options
```

`gui` (the default) opens the window and `play` plays in the terminal. Options: `--database PATH` (default `arena.db`), `--log-file PATH` (default `arena.log`), `--log-level debug|info|warning|error`.

The history is kept in `arena.db`, your bots in the folder `user_bots/` (one `.py` file per bot) and the log in `arena.log`. All of them are next to `src/`.

**Keyboard:** `Ctrl+1` … `Ctrl+6` switch pages. In the editor, `Ctrl+S` saves, `Ctrl+Space` shows suggestions, and `Tab` or `Enter` accepts a suggestion.

## The game

| Rule | Value |
|---|---|
| Map | 20×20 cells with walls, generated from a seed and rotationally symmetric, so neither side has an advantage |
| Crystals | 9 per bot in its own colour, 5 on its own half and 4 on the other |
| Carrying | at most 3 at a time; a crystal is picked up by stepping on it and delivered by stepping on the own base |
| Winning | the first bot to deliver all of its crystals wins |
| Golden crystal | if both deliver their last crystal in the same turn, a golden crystal appears at the same distance from both bases, and whoever brings it home wins |
| Shooting | a straight line up to 5 cells, stopped by walls; a hit stuns the other bot for 2 turns and drops what it carries; then 5 turns of cooldown |
| Traps | 3 per bot, placed anywhere at least 2 cells from the opponent and hidden from it; a trap holds the opponent for 3 turns, lasts 25 turns, then returns to its owner; 8 turns between two traps |
| Time | 100 ms per turn; a late answer or an exception counts as waiting, and the log shows why |
| Length | a duel ends after 500 turns at the latest, a solo run after 300 |

The same seed always gives the same map, so a match can be replayed or used to compare two versions of a bot.

## Writing a bot

A bot is a class with a `name` and a `decide` method. It does not inherit from anything. This one walks home:

```python
from arena.api import Action, BotState, next_step


class MyBot:
    name = "my_bot"

    def decide(self, state: BotState) -> Action:
        home = state.map.base_of(state.me.side)
        step = next_step(state.map, state.me.position, home)
        if step is None:
            return Action.wait("already home")
        return Action.move(step, "going home")
```

- **Actions:**
  - `Action.move(direction)`
  - `Action.shoot(direction)`
  - `Action.trap(position)`
  - `Action.wait()`

  Each one takes an optional message that shows up in the match log.
- **What the bot sees** (`BotState`):
  - its own state: position, carried crystals, cooldowns, traps;
  - the opponent's position and state;
  - the map and the crystals;
  - its own traps;
  - the golden crystal;
  - the rules;
  - the events of the last turn.
- **Helpers** in `arena.api`: `next_step`, `shortest_path`, `distances_from`, `distance`, `bullet_path`.

In the app, open **Editor → + New bot** and choose a template. Write `decide`, press **Check**, and the bot appears on the Play and Series pages. The **Guide** page describes every field and helper. The three built-in bots in `src/arena/bots/builtin/` are documented examples to learn from.

## Screens

### Viewer

The map, the score of both bots, the playback controls and the turn log, with each bot's action and message under every turn.

![Viewer](docs/images/viewer.png)

### Editor

The bot list with search, the code editor with highlighting, Check and Tidy.

![Editor](docs/images/editor.png)

### Play

Choose duel or solo, the bots and the map seed.

![Play page](docs/images/play.png)

### History

Every saved match, with filters by bot and day, and actions to open ▶, play again ↻ or delete ✕.

![History](docs/images/history.png)

### Series

Many matches between the same two bots, played in parallel, with the statistics of both bots.

![Series](docs/images/series.png)

### Guide

How to write a bot, generated from the bot API, with search.

![Guide](docs/images/guide.png)

## Project structure

```
src/
  main.py                 entry point: window or terminal match (argparse)
  arena/
    api.py                everything a bot may import
    application.py        composition root: wires storage, bots and rules together
    rules.py              game rules (validated descriptors)
    model/                immutable game state: positions, actions, events
    map_generator/        symmetric random maps
    engine/               turn resolution, game modes (Duel, Solo)
    bots/                 Bot protocol, loader, built-in bots, user bot library
    runtime/              bot processes, async match runner, background match, series
    storage/              repository interface, SQLite and in-memory storage
    gui/                  tkinter window, pages, editor, viewer, widgets, theme
    utilities/            decorators and logging
tests/                    unittest tests (test_<module>.py); doctests run from test_doctests.py
docs/specs/, docs/plans/  design specification and implementation plans
```

Dependencies point one way: `gui → runtime/storage → engine → model`. The game engine knows nothing about the window, so matches also run in the terminal and in worker processes.

## Tests and quality checks

The tests import the `arena` package from `src/`, so put `src` on the import path first:

```bash
set PYTHONPATH=src                       # Windows (cmd)
$env:PYTHONPATH = "src"                  # Windows (PowerShell)
export PYTHONPATH=src                    # Linux / macOS
```

```bash
python -m unittest discover -s tests     # 914 unit tests + 68 doctests (982 in total)
ruff check .                             # lint (PEP 8, naming, docstrings, bugs)
ruff format --check .                    # formatting
pycodestyle src tests                    # PEP 8
mypy                                     # strict type checking
```

All checks pass with no errors. The VS Code type checker (Pylance, level `standard`, set in `[tool.pyright]`) reports no errors either; the same check runs on the command line with `npx pyright --pythonpath <venv python> src tests`. Settings are in `pyproject.toml` and `setup.cfg`.

## Where each course topic is used

| Topic | Where (file: name) |
|---|---|
| **PEP 8** | Every file is formatted by ruff and checked by ruff and pycodestyle (line length 79; settings in `pyproject.toml`, `setup.cfg`). Names are full words. |
| **PEP 484 / 526** | Every function and variable is annotated, and `mypy --strict` reports no errors. Uses `Final`, `ClassVar`, `Literal`, `TypeVar`, `ParamSpec`, generic `Protocol` (`utilities/decorators.py`), `@overload` on a descriptor (`rules.py: Bounded.__get__`), `TypeGuard` (`bots/loader.py: _looks_like_bot`). |
| **Decorators** | `utilities/decorators.py`: `memoize` (path search cache, `api.py`), `measure_time` (bot thinking time, `runtime/clients.py`, `runtime/bot_process.py`), parameterized `log_exceptions` (`runtime/bot_process.py`, `runtime/series.py: play_series_match`, `runtime/bot_check.py: check_bot_text`; series workers set up logging so their errors reach the log). Class decorator `register_builtin` (`bots/registry.py`). `@contextmanager` (`storage/sqlite_repository.py`). Plus `@property`, `@classmethod` and `@abstractmethod`. |
| **Closures** | The `memoize` cache and the `log_exceptions` logger (`utilities/decorators.py`). Callback factories: `make_jump_to` (`gui/playback.py`), `_make_shortcut` (`gui/main_window.py`), `_make_sorter` (`gui/history_tab.py`), `_turn_reporter` (`runtime/match_runner.py`). The weak-reference click handler (`gui/completion_popup.py`). |
| **Interfaces / Protocols / ABC** | Protocols: `Bot` (`bots/protocol.py`, structural, no inheritance needed), `BotClient` (`runtime/clients.py`), `MatchObserver` (`runtime/observers.py`), `SoundPlayer` (`gui/sounds.py`), `Pipe` (`runtime/bot_process.py`), `StopSignal` (`runtime/match_runner.py`). ABCs: `GameMode` with `Duel` and `Solo` (`engine/modes.py`), `MatchRepository` with `SqliteMatchRepository` and `InMemoryMatchRepository` (`storage/`). |
| **Concurrency** | **multiprocessing**: every user bot runs in its own process with a pipe and a time limit (`runtime/bot_process.py: BotProcess`). **asyncio**: both bots are asked at the same time each turn with `gather` and `wait_for` (`runtime/match_runner.py: MatchRunner`). **threading**: the match runs in a background thread so the window stays responsive (`runtime/match_runner.py: MatchHandle`), with `Event` to stop it. **concurrent.futures**: series matches in a `ProcessPoolExecutor` (`runtime/series.py: SeriesRun`), and the editor's Check in a `ThreadPoolExecutor` (`gui/editor_tab.py`). Locks guard shared state (`runtime/series.py`, `storage/sqlite_repository.py`). |
| **doctest + unittest** | Doctests in the docstrings of pure functions (map generation, geometry, rules, formatting, paths…), all collected by `tests/test_doctests.py` with the `load_tests` protocol. 914 unit tests use `setUp`, `subTest`, `addCleanup`, `unittest.mock` and real processes and windows. Development was test-first (TDD). |
| **Design patterns** (bonus) | **Strategy**: bots and game modes. **Observer**: the GUI and the storage listen to match events (`runtime/observers.py`, `storage/storage_observer.py`). **Command**: bot actions are objects (`model/actions.py`). **Factory**: `GameMode.create`, the map generator, the bot loader. **Repository**: match storage (`storage/repository.py`). **Composition root**: `application.py`. |
| **Metaprogramming** (bonus) | **Descriptor**: `Bounded` validates every rule value (`rules.py`, with `__set_name__`, `__get__`, `__set__`). **Metaclass**: `ModeRegistry` registers every game mode when its class is created (`engine/modes.py`). **property** throughout the model and the GUI. **Dynamic loading and inspection**: user bot files are imported and their class is found with `inspect` (`bots/loader.py`). The Guide page is generated from the API with `inspect` and `typing` (`gui/guide.py`). |

## AI usage

This project was made with the help of an AI coding assistant. As required, this section says which parts the AI made and which I did.

**My part (the author):**
- **The idea and the game design.** I chose the topic and the core concept:
  - bots written in Python competing on a grid;
  - duel and solo modes;
  - built-in bots as examples to copy;
  - random fair maps;
  - saving every match and replaying it turn by turn to see why a bot acted.

  Many of the rules came from me too: crystals picked up by stepping on them, crystals in each bot's own colour, the golden crystal for a tie, hidden traps placed by the bots, the 500-turn limit and 9 crystals per bot.
- **All feature decisions.** I decided on:
  - the built-in code editor with code completion;
  - animations and sound;
  - the series;
  - the dark theme, the side menu and rounded corners;
  - coloured action tags;
  - grouping the log by turn;
  - hiding the end of a live match;
  - the calendar filter, Play again and the bot order.

  When the AI proposed options, I chose between them.
- **Requirements and standards.** I set the rules: everything in English, full names without abbreviations, test-driven development, strict linting and type checking, standard library only, and commits in meaningful chunks.
- **Testing and review.** I tested the application by hand in several rounds and reported problems and improvements with screenshots. I reviewed and approved every specification and plan before implementation.

**The AI assistant's part:**
- The detailed specification (rule numbers, screens, bot API, architecture) and the implementation plans, drafted from my decisions. I reviewed them.
- Nearly all of the code and tests, written test-first according to the approved plans, with my feedback driving the changes.
- An independent code review after each plan, and the fixes for its findings.
- The bot guide text, this README (reviewed by me), and the screenshots and GIF, captured from the running app.

A detailed log of who did what, step by step, was kept throughout the project.
