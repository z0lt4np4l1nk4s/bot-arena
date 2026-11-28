# Series Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Series tab that plays many duels between two bots in parallel processes (every seed twice, with sides swapped), shows progress and the statistics per bot, can be stopped, and saves the summary. (The final README was moved out of this plan at the user's request: it is written after the user's hands-on round and the UI redesign, so it describes the finished program once.)

**Architecture:** `arena.runtime.series` (no widgets) turns a series into jobs, plays one job per call in a worker of a `concurrent.futures.ProcessPoolExecutor` and adds the results up into a `SeriesSummary`. Inside a worker, built-in bots are called directly (`InProcessBotClient`, fast) and user bots run in their own `BotProcess` (time limit, a hanging bot cannot block the worker). A `SeriesRun` owns the executor, collects finished results in a queue that the window polls with `after`, and stops by cancelling the jobs that have not started. Summaries are stored in a new `series` table (schema version 3, added without dropping version 2 matches).

**Tech Stack:** Python 3.10 standard library (`concurrent.futures`, `multiprocessing` spawn, `queue`, `sqlite3`, `tkinter`/`ttk`); `unittest` + `doctest`.

**Spec:** `docs/specs/01-bot-arena-design.md` (sections 5.5, 7.2, 7.9, 8; README requirements in `NTP/CLAUDE.md`: the README must state the Python version).

## Global Constraints

- Python 3.10, standard library only, everything in English, full names. Rules in `CLAUDE.md` and `.claude/rules/` apply.
- The window never waits on the series: no blocking `join`, `result()` or `shutdown(wait=True)` on the main thread.
- Tests use short rules (`duel_max_turns` 20–40) and 2–4 matches, so a test series takes seconds; a test that starts worker processes stops them in `addCleanup`.
- Commit points: run the `verify` skill, commit only with the whole suite green, lowercase plain-language messages. The `reviewer` agent runs once at the end.

## Decisions this plan makes (spec is silent)

1. **Match count:** 10 to 200, even (a Spinbox with step 2); every seed is played twice with the sides swapped. Seeds are `start, start + 1, ...`.
2. **Workers:** `max(1, min(os.cpu_count() - 1, 8))` processes, spawn context. Built-in bots run inside the worker; user bots in their own process with the normal time limits (spec 8 leaves this to the implementer; this keeps series fast and safe).
3. **Memory:** the shortest-path cache (`distances_from`) is cleared after every match in a worker, so long series do not grow the cache (deferred item from plan 3).
4. **Statistics per bot** (not per side): wins, losses, draws (count and %), average delivered crystals, average thinking time per answered turn (ms), errors, timeouts.
5. **Stop:** jobs not yet started are cancelled at once; running matches finish (a few seconds at most). A stopped series shows the statistics of its finished matches but is **not saved**, like a stopped match.
6. **Storage:** table `series` (one row per finished series: date, both bot names, matches, start seed and every statistic in its own column). Schema version 3; a version 2 file only gets the new table, older files are emptied as before.
7. **Window close during a series** stops it and waits with `after` polling, like a running match (at most 10 s).

## Review Focus

1. Stop during a series returns at once, the window keeps working, no worker or bot process stays behind, nothing is saved. → Task 2 `test_stop_cancels_waiting_jobs_and_ends`, Task 4 `test_stop_from_the_tab_saves_nothing`.
2. A user bot that crashes or hangs in a series does not stop the series: its turns count as errors or timeouts. → Task 1 `test_user_bot_errors_are_counted`, `test_hanging_user_bot_times_out_in_a_worker`.
3. Fairness: every seed is played twice with swapped sides, and the counts add up (wins + losses + draws = matches for each bot, and one bot's wins are the other's losses). → Task 1 `test_jobs_swap_sides_per_seed`, `test_summary_counts_add_up`.
4. Opening a version 2 history keeps its matches and adds the series table. → Task 3 `test_version_two_keeps_matches_and_adds_series`.
5. Closing the window while a series runs neither freezes nor leaves processes. → Task 4 `test_closing_during_a_series_stops_it`.

---

### Task 1: Series jobs, one match per job, statistics

**Files:**
- Create: `src/arena/runtime/series.py`
- Test: `tests/test_series.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class SeriesJob`: `seed: int`, `blue: BotSource`, `red: BotSource`, `first_is_blue: bool`, `rules: Rules`.
  - `series_jobs(first: BotSource, second: BotSource, matches: int, start_seed: int, rules: Rules) -> list[SeriesJob]` (raises `ValueError` unless `matches` is even and ≥ 2); for each seed first the job with `first` as Blue, then swapped.
  - `@dataclass(frozen=True) class BotTally`: `delivered: int`, `thinking_ms: float`, `answers: int`, `errors: int`, `timeouts: int`.
  - `@dataclass(frozen=True) class SeriesMatchResult`: `seed: int`, `first_is_blue: bool`, `winner: Side | None`, `tallies: Mapping[Side, BotTally]`, `turns: int`.
  - `play_series_match(job: SeriesJob) -> SeriesMatchResult`: top-level (picklable) function; clients as in decision 2; `MatchRunner(Duel(job.rules), clients).run(job.seed)`; tallies from the turn records; clears `distances_from`'s cache afterwards (decision 3).
  - `@dataclass(frozen=True) class BotSummary`: `name: str`, `wins: int`, `losses: int`, `draws: int`, `average_delivered: float`, `average_thinking_ms: float`, `errors: int`, `timeouts: int`; property `win_percent: float`.
  - `@dataclass(frozen=True) class SeriesSummary`: `series_id: int | None`, `played_at: datetime`, `matches: int`, `start_seed: int`, `first: BotSummary`, `second: BotSummary`, `stopped: bool`.
  - `summarize(results: Sequence[SeriesMatchResult], first_name: str, second_name: str, start_seed: int, played_at: datetime, stopped: bool) -> SeriesSummary` (pure, doctest for an empty series).

- [ ] **Step 1: Write the failing tests**: `test_jobs_swap_sides_per_seed`, `test_odd_or_too_small_count_is_rejected`, `test_play_series_match_reports_winner_and_tallies` (Medium vs Easy, `duel_max_turns=30`), `test_user_bot_errors_are_counted` (a user file that raises in `decide`), `test_hanging_user_bot_times_out_in_a_worker` (the `hanging` test bot inside a real `ProcessPoolExecutor` worker: the job finishes and counts timeouts; this also proves a worker may start a bot process), `test_path_cache_is_cleared_after_a_match`, `test_summary_counts_add_up`, `test_summary_per_bot_not_per_side`, `test_win_percent`.
- [ ] **Step 2: Run**; expected: import error.
- [ ] **Step 3: Implement.** If a worker cannot start child processes on this Python, rule on it in the ledger (fallback: user bots run in the worker itself with a thread watchdog) — the test above decides.
- [ ] **Step 4: Run**; expected: pass.

---

### Task 2: Running a series in parallel

**Files:**
- Modify: `src/arena/runtime/series.py`
- Test: `tests/test_series_run.py`

**Interfaces:**
- Produces: `class SeriesRun`: `__init__(self, jobs: Sequence[SeriesJob], workers: int = default_workers(), executor_factory: Callable[[int], Executor] | None = None)` (tests may inject a thread pool for speed); `start(self) -> None`; `poll(self) -> list[SeriesMatchResult]` (non-blocking); `stop(self) -> None` (cancels jobs not started; never waits); properties `total: int`, `finished: int`, `is_running: bool`, `failures: list[str]` (a job that raised is reported as text and counted as finished). `default_workers() -> int` (decision 2).

- [ ] **Step 1: Write the failing tests**: `test_series_runs_every_job` (4 jobs, real process pool, short rules), `test_results_arrive_while_it_runs` (poll more than once), `test_stop_cancels_waiting_jobs_and_ends` (8 jobs, 1 worker, stop after the first result: ends within a few seconds with fewer than 8 results), `test_failing_job_is_reported` (a job with an unknown built-in name), `test_default_workers_is_between_one_and_eight`.
- [ ] **Step 2: Run**; expected: failures.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run**; expected: pass.

---

### Task 3: Storing series summaries

**Files:**
- Modify: `src/arena/storage/repository.py` (`save_series(self, summary: SeriesSummary) -> int`, `list_series(self) -> list[SeriesSummary]` newest first, `delete_series(self, series_id: int) -> None`; in-memory implementation), `src/arena/storage/sqlite_schema.py` (`SCHEMA_VERSION = 3`, table `series`), `src/arena/storage/sqlite_repository.py` (decision 6 migration), `src/arena/application.py` (`Application.create_series(first, second, matches, start_seed) -> SeriesRun` using the settings' rules)
- Test: `tests/test_repository.py`, `tests/test_application.py`

- [ ] **Step 1: Write the failing tests**: contract `test_series_can_be_saved_and_listed`, `test_series_list_is_newest_first`, `test_delete_series`; SQLite `test_version_two_keeps_matches_and_adds_series`, `test_series_values_are_queryable_with_sql`; application `test_create_series_uses_the_rules`.
- [ ] **Step 2: Run**; expected: failures.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the whole suite; expected: pass.
- [ ] **Step 5: Commit point A**: `play series of matches in parallel and keep their summaries`

---

### Task 4: Series tab

**Files:**
- Create: `src/arena/gui/series_tab.py`
- Modify: `src/arena/gui/main_window.py` (tab after History; polling; close waits for a series too)
- Test: `tests/test_series_tab.py`, `tests/test_main_window.py`

**Interfaces:**
- Produces: `class SeriesTab(ttk.Frame)`: `__init__(self, master: tk.Misc, list_bots: Callable[[], list[BotSource]], create_series: Callable[[BotSource, BotSource, int, int], SeriesRun], repository: MatchRepository)`; widgets `first_combo`, `second_combo`, `matches_spinbox` (10–200, step 2, default 20), `seed_entry` + `random_button`, `start_button`, `stop_button`, `progress` (`ttk.Progressbar`), `progress_label` (`"12 / 20 matches"`), `results_table` (one row per bot: Bot, Wins, Losses, Draws, Win %, Avg delivered, Avg ms, Errors, Timeouts), `history_table` (saved series: Date, Bots, Matches, Start seed, Result); `refresh_bots()`; `poll()` (called by the window every 100 ms); `stop()`; property `is_running`.
- On finish (not stopped) the summary is saved and appears in `history_table`; `parse_seed` is reused from the Play tab.

- [ ] **Step 1: Write the failing tests** (hidden root, a fake `create_series` returning a `SeriesRun` on a thread pool with tiny rules): `test_start_runs_and_shows_results`, `test_progress_counts_finished_matches`, `test_odd_count_is_rejected_with_a_message`, `test_same_bot_on_both_sides_is_allowed`, `test_finished_series_is_saved_and_listed`, `test_stop_from_the_tab_saves_nothing`; window: `test_tabs_are_in_spec_order` (now with Series last), `test_closing_during_a_series_stops_it`.
- [ ] **Step 2: Run**; expected: failures.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the whole suite; expected: pass. By hand: a 20-match series Hard vs Medium, then Stop in the middle of another one.
- [ ] **Step 5: Commit point B**: `add a series tab with progress and saved results`

---

### Task 5: Spec

**Files:**
- Modify: `docs/specs/01-bot-arena-design.md` (5.5 and 7.9 to the decisions above; 7.1 layout; section 8 records decision 2)

- [ ] **Step 1:** Update the spec.
- [ ] **Step 2:** Run the whole suite and the gates.
- [ ] **Step 3: Commit point C** (may be folded into B if the spec is updated with Task 4): `describe series in the design`
- [ ] **Step 4:** Final review (reviewer agent on the whole plan), fix pass with a failing test per fix, ledger to `../docs/notes/plan-07-ledger.md`, update `../docs/notes/status.md` and `../docs/ai-contributions.md`, ask the user before pushing; then stop for the user's hands-on round.
