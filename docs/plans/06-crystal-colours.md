# Crystal Colours Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** New crystal rules chosen by the user: every bot has 8 crystals of its own colour spread over the whole map and can pick up only those; the first bot to deliver all of its crystals wins at once; if both deliver their last one in the same turn, a golden crystal appears halfway between the bases and whoever brings it home wins.

**Architecture:** The model keeps crystals per owner (`GameState.crystals: Mapping[Side, Mapping[Position, int]]`) plus one optional golden crystal (`GameState.golden`, `PlayerState.carrying_golden`, `PlayerState.delivered_golden`). The map generator places each Blue crystal together with a Red one on the cell rotated by 180°, half of them on each half of the map. Turn resolution picks up and scatters crystals by owner and spawns the golden crystal; the game modes decide the end and the winner. Bots see their own crystals in `state.crystals` (so simple bots keep working), the opponent's in `state.opponent_crystals` and the golden one in `state.golden`. Storage gets an owner column (schema version 2), the viewer draws the colours.

**Tech Stack:** Python 3.10 standard library; `unittest` + `doctest`.

**Spec:** `docs/specs/01-bot-arena-design.md` (sections 4.1, 4.2, 4.4, 4.6, 6.2, 7.9 are rewritten by this plan; the rules below are the user's decision of 2026-11-12).

## Global Constraints

- Python 3.10, standard library only, everything in English, full names. Rules in `CLAUDE.md` and `.claude/rules/` apply to every task.
- The engine stays pure: no GUI, storage or runtime imports.
- Existing tests whose meaning changes with the new rules (e.g. "the opponent can take scattered crystals") are **rewritten to the new rule**, never deleted silently; each such change is listed in the ledger.
- Commit points: run the `verify` skill, then commit with a lowercase plain-language message; commit only when the whole suite is green. The `reviewer` agent runs once at the end of the plan.
- Run one test file: `../venv/Scripts/python -m unittest discover -s tests -p "test_<name>.py" -v` (from `Projekt/`).

## The rules (user's decision, details proposed here)

1. **Own colour.** Each bot has `crystals_per_bot` crystals (default 8; the rule `crystal_pairs` is renamed). A bot picks up only crystals of its own colour, by standing on them, as before (carry at most 3). Crystals of both colours may lie on the same cell.
2. **Placement.** Every Blue crystal at cell P has a Red partner at P rotated by 180°. Half of each bot's crystals (rounded up) lie on its own half of the map (closer to its own base by walking distance), the rest on the opponent's half. No crystal lies on a base or on a cell at equal walking distance from both bases.
3. **Shooting and traps** work as before. A hit scatters the carried crystals one per cell around the hit bot; they keep their colour, so only their owner can pick them up again.
4. **Winning.** The first bot to deliver all its crystals wins at once.
5. **Golden crystal.** If both bots deliver their last crystal in the same turn, a golden crystal appears at the end of that turn on a free cell (not a wall, a base or a bot) at the same walking distance from both bases; of those, the one nearest the centre of the map, then the top-most, then the left-most. Either bot may pick it up (it does not count towards the carry limit); a hit drops it on the nearest free cell; whoever delivers it to its own base wins.
6. **Turn limit.** If nobody has won when the turn limit is reached, the bot with more delivered crystals wins; with equal numbers the one that delivered its last crystal earlier; otherwise a draw.
7. **Solo:** Blue's 8 crystals spread over the whole map exactly as in a duel (half on each half); delivering all of them ends the run.

## Decisions this plan makes (spec is silent)

1. **Bot view:** `BotState.crystals` = the bot's **own** crystals on the ground (so existing simple bots and the template keep working), new `BotState.opponent_crystals` and `BotState.golden: Position | None`; `OpponentView` gains `carrying_golden`.
2. **Events:** delivering the golden crystal is a `DELIVERED` event with `amount=1, reason="golden"`; dropping it is `CRYSTALS_DROPPED` with `reason="golden"`. The golden crystal's appearance is seen in the state (`golden` set), not as an event.
3. **Old history (user: not needed):** a database written by schema version 1 cannot be shown with the new rules. On opening, its tables are dropped and created again for version 2, so the old matches are gone and nothing crashes. A newer version still raises `SchemaVersionError`. The user's current `arena.db` was deleted when this plan started.
4. **Test pictures** (`tests/builders.py`): `*` or a digit = Blue crystals, `+` = one Red crystal, `G` = the golden crystal.
5. **Viewer:** Blue crystals light blue, Red crystals light red, the golden crystal a larger gold diamond; the score shows `Blue 3/8 : 5/8 Red`; a golden crystal appearing gets an animation (a gold ring) and a chime.

## Review Focus

1. Both bots deliver their last crystal in the same turn: the match goes on, the golden crystal appears on a fair cell, and if nobody delivers it before the limit the result follows rule 6. → Task 3 `test_golden_appears_when_both_finish_together`, Task 4 `test_golden_round_ending_at_the_limit_is_a_draw`.
2. A bot carrying the golden crystal is hit: it drops on the nearest free cell and the other bot can take it. → Task 3 `test_hit_drops_the_golden_crystal`.
3. A bot never picks up the opponent's crystals, also when both colours lie on its cell or the opponent's crystals were just scattered there. → Task 3 `test_only_own_crystals_are_picked_up`, `test_scattered_crystals_keep_their_owner`.
4. Every generated map is fair for many seeds: mirrored colours, the half split, everything reachable, no equal-distance crystal. → Task 2 `test_maps_are_fair_for_many_seeds` (seeds 0..199).
5. Opening an old (version 1) history file does not crash; it starts empty with the new tables. → Task 6 `test_old_database_starts_again_empty`.

---

### Task 1: Model and rules

**Files:**
- Modify: `src/arena/model/state.py`, `src/arena/rules.py` (`crystal_pairs` → `crystals_per_bot`, same bounds), `src/arena/api.py` (docs only), `tests/builders.py` (decision 4), and every caller of the renamed rule
- Test: `tests/test_state.py`, `tests/test_rules.py`

**Interfaces:**
- Produces:
  - `GameState.crystals: Mapping[Side, Mapping[Position, int]]` (a side with no crystals has an empty mapping), `GameState.golden: Position | None = None`.
  - `PlayerState.carrying_golden: bool = False`, `PlayerState.delivered_golden: bool = False`; `OpponentView.carrying_golden: bool`.
  - `GameState.crystals_left(self, side: Side) -> int` (on the ground plus carried, for that side), `GameState.has_completed(self, side: Side) -> bool` (`crystals_left(side) == 0`), property `GameState.golden_round: bool` (the golden crystal is on the ground or carried), property `GameState.is_finished: bool`: the turn limit is reached, or a bot delivered the golden crystal, or exactly one bot has completed (in solo: Blue has completed).
  - `BotState.crystals` (own), `BotState.opponent_crystals: Mapping[Position, int]` (empty in solo), `BotState.golden: Position | None`.

- [ ] **Step 1: Write the failing tests**: `test_crystals_left_counts_ground_and_carried_per_side`, `test_one_completed_bot_finishes_a_duel`, `test_both_completed_is_not_finished`, `test_delivered_golden_finishes`, `test_turn_limit_finishes`, `test_golden_round`, `test_solo_finishes_when_blue_completes`, `test_renamed_rule_keeps_its_bounds`; builders: `test_picture_reads_both_colours_and_golden`.
- [ ] **Step 2: Run**; expected: failures.
- [ ] **Step 3: Implement**; update callers so the suite imports again (engine and tests may still fail until Tasks 2–4).
- [ ] **Step 4: Run** `test_state.py`, `test_rules.py`; expected: pass.

---

### Task 2: Fair maps with coloured crystals

**Files:**
- Modify: `src/arena/map_generator/generator.py`
- Test: `tests/test_generator.py` (rewritten where the old rule is assumed)

**Interfaces:**
- Produces:
  - `generate(seed: int, rules: Rules) -> tuple[GameMap, dict[Side, dict[Position, int]]]`: walls first (as now, checked for reachability), then the walking distances from both bases, then `crystals_per_bot` pairs: a Blue cell P and its Red partner P rotated, both walkable, reachable, not a base, not already used, `distance_blue(P) != distance_red(P)`; `crystals_per_bot - crystals_per_bot // 2` pairs with P on Blue's half, the rest on Red's half.
  - `golden_cell(game_map: GameMap, occupied: Collection[Position]) -> Position`: rule 5; raises `MapGenerationError` if there is no such cell (cannot happen on a connected even map; the test proves a cell exists for 200 seeds).
  - `solo_crystals` is removed (Solo uses the Blue crystals of `generate`).

- [ ] **Step 1: Write the failing tests**: `test_same_seed_same_crystals`, `test_red_crystals_mirror_blue_ones`, `test_half_of_each_colour_on_each_half`, `test_no_crystal_at_equal_distance_or_on_a_base`, `test_every_crystal_is_reachable`, `test_odd_count_puts_more_on_the_own_half` (`crystals_per_bot=5` → 3 and 2), `test_golden_cell_is_fair_free_and_central`, `test_golden_cell_avoids_bots`, `test_maps_are_fair_for_many_seeds` (seeds 0..199: all of the above plus a golden cell exists).
- [ ] **Step 2: Run**; expected: failures.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run**; expected: pass.

---

### Task 3: Turn resolution

**Files:**
- Modify: `src/arena/engine/turn.py`
- Test: `tests/test_turn_moves.py`, `tests/test_turn_shooting.py`, `tests/test_turn_traps.py` (rewritten to the new rules where needed), new `tests/test_turn_golden.py`

**Interfaces:**
- Consumes: `golden_cell` from Task 2.
- Produces (inside `resolve_turn`, same steps and order as now):
  - Collecting: a bot that is not disabled picks up its own crystals on its cell (carry limit) and the golden crystal if it lies there; at its own base it delivers its own crystals (`DELIVERED`, `last_delivery_turn`) and the golden crystal (`delivered_golden = True`, `DELIVERED` with `reason="golden"`).
  - Hit: carried own crystals scatter into the owner's crystals; a carried golden crystal drops on the first of the same nearest free cells (`CRYSTALS_DROPPED`, `reason="golden"`).
  - After collecting: if every bot has completed, nobody carries or delivered the golden crystal and it is not on the ground, it appears at `golden_cell(map, bot positions)`.

- [ ] **Step 1: Write the failing tests**: `test_only_own_crystals_are_picked_up` (both colours on one cell), `test_carry_limit_counts_own_crystals_only`, `test_delivering_own_crystals`, `test_scattered_crystals_keep_their_owner` (Red hit next to Blue: Blue walks over them and takes nothing), `test_golden_appears_when_both_finish_together`, `test_golden_does_not_appear_when_one_finishes_first`, `test_golden_is_picked_up_by_either_bot`, `test_golden_does_not_count_towards_the_carry_limit`, `test_delivering_golden`, `test_hit_drops_the_golden_crystal`, `test_disabled_bot_does_not_pick_up_golden`; rewrite the old tests about the opponent taking scattered crystals to the new rule.
- [ ] **Step 2: Run**; expected: failures.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the turn tests; expected: pass.

---

### Task 4: Game modes

**Files:**
- Modify: `src/arena/engine/modes.py`
- Test: `tests/test_modes.py`

**Interfaces:**
- Produces: `Duel.setup_map` and `Solo.setup_map` (Solo keeps only Blue's crystals); `Duel.winner`: the side that delivered the golden crystal; else the only completed side; else rule 6. `Solo.winner` / `Solo.turns_used`: Blue completed. `state_for_bot` fills `crystals`, `opponent_crystals`, `golden` (decision 1).

- [ ] **Step 1: Write the failing tests**: `test_first_to_complete_wins_at_once`, `test_golden_delivery_wins`, `test_golden_round_ending_at_the_limit_is_a_draw`, `test_limit_more_delivered_wins`, `test_limit_tie_earlier_last_delivery_wins`, `test_bot_sees_own_and_opponent_crystals_and_golden`, `test_solo_has_only_blue_crystals_on_both_halves`, `test_solo_turns_used`.
- [ ] **Step 2: Run**; expected: failures.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the whole engine (`test_state`, `test_generator`, `test_turn_*`, `test_modes`, `test_api`, doctests); expected: pass.
- [ ] **Step 5: Commit point A** (only if the whole suite is green; Tasks 5–7 may be needed first, then commit A with B): `give every bot crystals of its own colour and a golden crystal for ties`

---

### Task 5: Built-in bots and the template

**Files:**
- Modify: `src/arena/bots/builtin/medium.py`, `src/arena/bots/builtin/hard.py`, `src/arena/bots/library.py` (`TEMPLATE` also fetches the golden crystal)
- Test: `tests/test_builtin_bots.py`, `tests/test_bot_library.py`

**Interfaces:**
- Medium: nearest own crystal; home when full or when nothing is left to carry; the golden crystal when it is on the ground, home while carrying it.
- Hard: as now on its own crystals; guesses the opponent's goal from `opponent_crystals`; prefers to shoot an opponent that carries crystals or the golden crystal; races for the golden crystal.
- Strength stays as the spec requires: in the existing series tests Medium beats Easy and Hard beats Medium.

- [ ] **Step 1: Write the failing tests**: `test_medium_ignores_opponent_crystals`, `test_medium_goes_for_golden`, `test_medium_brings_golden_home`, `test_hard_guesses_opponent_goal_from_its_crystals`, `test_hard_goes_for_golden`, `test_template_goes_for_golden`; keep `test_medium_beats_easy`, `test_hard_beats_medium`.
- [ ] **Step 2: Run**; expected: failures.
- [ ] **Step 3: Implement**; tune Hard until both strength tests pass.
- [ ] **Step 4: Run**; expected: pass.
- [ ] **Step 5: Commit point B**: `teach the built-in bots the new crystal rules`

---

### Task 6: Storage, schema version 2

**Files:**
- Modify: `src/arena/storage/sqlite_schema.py` (`SCHEMA_VERSION: Final = 2`; `turn_crystals` gets `owner TEXT` (`blue`, `red`, `golden`); `turn_players` gets `carrying_golden INTEGER`, `delivered_golden INTEGER`), `src/arena/storage/sqlite_repository.py` (save and load the new fields; decision 3), `tests/recorded.py` if needed
- Test: `tests/test_repository.py`

- [ ] **Step 1: Write the failing tests**: contract `test_crystal_owners_and_golden_survive_saving` (a recorded state with both colours, golden on the ground and a bot carrying golden); SQLite: `test_old_database_starts_again_empty` (a file with `schema_version` 1 and an old match → after opening, no matches, `schema_version` is 2 and saving a new match works), `test_newer_schema_is_rejected` stays.
- [ ] **Step 2: Run**; expected: failures.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run**; expected: pass.

---

### Task 7: Viewer

**Files:**
- Modify: `src/arena/gui/map_canvas.py` (colours per owner, golden), `src/arena/gui/formatting.py` (`score_text`, `player_status` shows `+ golden`), `src/arena/gui/effects.py` (`EffectKind.GOLDEN_APPEARED`), `src/arena/gui/animations.py`, `src/arena/gui/sounds.py`
- Test: `tests/test_map_canvas.py`, `tests/test_formatting.py`, `tests/test_effects.py`, `tests/test_sounds.py`, `tests/test_animations.py`

- [ ] **Step 1: Write the failing tests**: `test_crystals_have_their_owners_colour`, `test_golden_crystal_is_drawn`, `test_duel_score_shows_progress` (`"Blue 3/8 : 5/8 Red"`), `test_status_shows_golden`, `test_golden_appearing_is_an_effect`, `test_every_effect_has_a_valid_wav` (now includes the new kind), `test_golden_animation_draws_and_clears`.
- [ ] **Step 2: Run**; expected: failures.
- [ ] **Step 3: Implement**; update the spec (4.1, 4.2, 4.4, 4.6, 5.2, 6.2, 7.9) to the new rules.
- [ ] **Step 4: Run** the whole suite; expected: pass. By hand: watch Hard vs Medium and Hard vs Hard; look at a golden round (find a seed where both finish together, or set one up with a short test script).
- [ ] **Step 5: Commit point C**: `show crystal colours and the golden crystal in the viewer`
- [ ] **Step 6:** Final review (reviewer agent on the whole plan), fix pass with a failing test per fix, ledger to `../docs/notes/plan-06-ledger.md`, update `../docs/notes/status.md` and `../docs/ai-contributions.md`, ask the user before pushing.
