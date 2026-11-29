"""Tests for the match viewer: map, playback controls and turn log."""

import unittest
from dataclasses import replace

from arena.gui.icons import IconName
from arena.gui.match_viewer import MatchViewer
from arena.gui.sounds import SoundEffects
from arena.model.side import Side
from arena.model.state import EventKind
from arena.rules import Rules
from gui_support import hidden_root
from recorded import record_match

RECORDED = record_match(turns=30)
TURNS = len(RECORDED.turns)
LONG = record_match()
FIRST_SHOT_TURN = next(
    record.turn
    for record in LONG.turns
    if any(event.kind is EventKind.SHOT for event in record.state.events)
)


class RecordingPlayer:
    """Remembers every sound it is asked to play."""

    def __init__(self) -> None:
        self.sounds: list[bytes] = []

    def play(self, sound: bytes) -> None:
        self.sounds.append(sound)


class MatchViewerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = hidden_root(self)
        self.player = RecordingPlayer()
        self.viewer = MatchViewer(
            self.root, Rules(), SoundEffects(self.player)
        )

    def label(self) -> str:
        """The turn counter text."""
        return str(self.viewer.turn_label.cget("text"))

    def test_recorded_match_starts_at_turn_zero_paused(self) -> None:
        self.viewer.show_recorded(RECORDED)
        self.assertEqual(self.label(), f"Turn 0 / {TURNS}")
        self.assertFalse(self.viewer.is_live)

    def test_log_has_two_rows_per_turn(self) -> None:
        self.viewer.show_recorded(RECORDED)
        self.assertEqual(len(self.viewer.action_rows()), 2 * TURNS)

    def test_log_groups_the_rows_under_their_turn(self) -> None:
        self.viewer.show_recorded(RECORDED)
        log = self.viewer.log
        turns = log.get_children()
        self.assertEqual(len(turns), TURNS)
        self.assertEqual(log.item(turns[4], "text"), "Turn 5")
        self.assertEqual(len(log.get_children(turns[4])), 2)
        self.assertTrue(log.item(turns[4], "open"))

    def test_turn_is_the_first_column(self) -> None:
        self.assertEqual(self.viewer.log.heading("#0", "text"), "Turn")
        self.assertNotIn("turn", self.viewer.log["columns"])

    def test_selecting_a_turn_row_jumps_to_it(self) -> None:
        self.viewer.show_recorded(RECORDED)
        self.viewer.log.selection_set(self.viewer.log.get_children()[6])
        self.root.update()
        self.assertEqual(self.label(), f"Turn 7 / {TURNS}")

    def test_next_button_moves_one_turn(self) -> None:
        self.viewer.show_recorded(RECORDED)
        self.viewer.next_button.invoke()
        self.assertEqual(self.label(), f"Turn 1 / {TURNS}")

    def test_selecting_a_log_row_jumps_to_its_turn(self) -> None:
        self.viewer.show_recorded(RECORDED)
        rows = self.viewer.action_rows()
        self.viewer.log.selection_set(rows[9])  # Red's row of turn 5
        self.root.update()
        self.assertEqual(self.label(), f"Turn 5 / {TURNS}")

    def test_current_turn_rows_are_highlighted(self) -> None:
        self.viewer.show_recorded(RECORDED)
        self.viewer.next_button.invoke()
        self.viewer.next_button.invoke()
        log = self.viewer.log
        highlighted = log.tag_has("current")
        self.assertEqual(len(highlighted), 3)  # the turn and its two rows
        self.assertIn(log.get_children()[1], highlighted)

    def test_live_turns_wait_for_playback(self) -> None:
        self.viewer.start_live(RECORDED.summary, RECORDED.initial_state)
        for record in RECORDED.turns[:3]:
            self.viewer.add_turn(record)
            self.root.update()
        self.assertTrue(self.viewer.is_live)
        # The tick timer may already have shown a turn, but never all three.
        playback = self.viewer.playback
        assert playback is not None
        self.assertEqual(playback.available, 3)
        self.assertLess(playback.current, 3)
        self.viewer.last_button.invoke()
        self.assertEqual(self.label(), "Turn 3 / 30")

    def test_live_log_shows_only_turns_already_shown(self) -> None:
        self.viewer.start_live(RECORDED.summary, RECORDED.initial_state)
        self.viewer.first_button.invoke()
        for record in RECORDED.turns[:5]:
            self.viewer.add_turn(record)
        self.root.update()
        self.assertEqual(self.viewer.log.get_children(), ())
        self.viewer.next_button.invoke()
        self.viewer.next_button.invoke()
        self.assertEqual(len(self.viewer.log.get_children()), 2)

    def test_finished_live_match_keeps_its_length_hidden(self) -> None:
        short = replace(RECORDED, turns=RECORDED.turns[:12])
        self.viewer.start_live(short.summary, short.initial_state)
        self.viewer.first_button.invoke()
        self.viewer.finish_live(short)
        self.assertEqual(self.label(), f"Turn 0 / {TURNS}")
        self.assertEqual(self.viewer.log.get_children(), ())
        self.viewer.last_button.invoke()
        self.assertEqual(self.label(), "Turn 12 / 12")
        self.assertEqual(len(self.viewer.log.get_children()), 12)

    def test_finishing_live_match_shows_played_turns(self) -> None:
        self.viewer.start_live(RECORDED.summary, RECORDED.initial_state)
        for record in RECORDED.turns:
            self.viewer.add_turn(record)
        self.viewer.finish_live(RECORDED, match_id=7)
        self.assertFalse(self.viewer.is_live)
        self.assertEqual(self.viewer.match_id, 7)
        self.viewer.last_button.invoke()
        self.assertEqual(self.label(), f"Turn {TURNS} / {TURNS}")

    def test_recorded_match_keeps_its_id(self) -> None:
        saved = replace(RECORDED, summary=RECORDED.summary.with_id(4))
        self.viewer.show_recorded(saved)
        self.assertEqual(self.viewer.match_id, 4)

    def test_step_forward_plays_effects(self) -> None:
        self.viewer.show_recorded(LONG)
        rows = self.viewer.action_rows()
        self.viewer.log.selection_set(rows[2 * (FIRST_SHOT_TURN - 2)])
        self.root.update()
        self.assertEqual(self.player.sounds, [])
        self.viewer.next_button.invoke()
        self.assertEqual(len(self.player.sounds), 1)
        effects = self.viewer.map_canvas.find_withtag("effect")
        self.assertNotEqual(effects, ())

    def test_jump_plays_no_effects(self) -> None:
        self.viewer.show_recorded(LONG)
        rows = self.viewer.action_rows()
        self.viewer.log.selection_set(rows[-1])
        self.root.update()
        self.assertEqual(self.player.sounds, [])
        self.assertEqual(self.viewer.map_canvas.find_withtag("effect"), ())

    def test_new_live_turns_keep_the_log_where_the_user_scrolled(
        self,
    ) -> None:
        self.viewer.start_live(LONG.summary, LONG.initial_state)
        for record in LONG.turns[:60]:
            self.viewer.add_turn(record)
        self.viewer.last_button.invoke()
        self.viewer.log.selection_set(self.viewer.action_rows()[0])
        self.root.update()
        self.viewer.log.yview_moveto(0.5)
        self.root.update()
        scrolled = self.viewer.log.yview()
        for record in LONG.turns[60:65]:
            self.viewer.add_turn(record)
            self.root.update()
        self.assertEqual(self.viewer.log.yview()[0], scrolled[0])

    def test_new_live_turns_do_not_interrupt_an_animation(self) -> None:
        self.viewer.start_live(LONG.summary, LONG.initial_state)
        for record in LONG.turns[:FIRST_SHOT_TURN]:
            self.viewer.add_turn(record)
        self.viewer.last_button.invoke()
        rows = self.viewer.action_rows()
        self.viewer.log.selection_set(rows[2 * (FIRST_SHOT_TURN - 2)])
        self.root.update()
        self.viewer.next_button.invoke()
        drawn = self.viewer.map_canvas.find_withtag("effect")
        self.assertNotEqual(drawn, ())
        self.viewer.add_turn(LONG.turns[FIRST_SHOT_TURN])
        self.root.update_idletasks()
        self.assertEqual(self.viewer.map_canvas.find_withtag("effect"), drawn)

    def test_buttons_explain_themselves_in_tooltips(self) -> None:
        # Hints are tooltips by the button, not a line in the bar (a hint
        # that changed the bar's layout made it flicker).
        self.assertFalse(hasattr(self.viewer, "hint_label"))
        self.assertEqual(
            self.viewer.log_button.tip.text, "Show or hide the log"
        )

    def test_sound_button_mutes(self) -> None:
        self.viewer.sound_button.invoke()
        self.assertFalse(self.viewer.sounds.enabled)
        self.assertIs(self.viewer.sound_button.icon, IconName.SOUND_OFF)
        self.viewer.sound_button.invoke()
        self.assertTrue(self.viewer.sounds.enabled)

    def test_log_follows_width_until_the_user_chooses(self) -> None:
        self.viewer.follow_width(1000)
        self.assertFalse(self.viewer.log_open)
        self.viewer.follow_width(1600)
        self.assertTrue(self.viewer.log_open)
        self.assertNotEqual(self.viewer.log_panel.winfo_manager(), "")
        self.viewer.toggle_log()
        self.assertFalse(self.viewer.log_open)
        self.assertEqual(self.viewer.log_panel.winfo_manager(), "")
        self.viewer.follow_width(1600)
        self.assertFalse(self.viewer.log_open)

    def test_log_button_toggles_the_log(self) -> None:
        self.viewer.follow_width(1600)
        self.viewer.log_button.invoke()
        self.assertFalse(self.viewer.log_open)

    def test_problem_row_shows_problem_text(self) -> None:
        self.viewer.show_recorded(RECORDED)
        problems = [
            item
            for item in self.viewer.action_rows()
            if "problem" in self.viewer.log.item(item, "tags")
        ]
        self.assertEqual(len(problems), 2)
        message = self.viewer.log.set(problems[0], "message")
        self.assertNotEqual(message, "")

    def test_problem_row_has_only_the_problem_colour(self) -> None:
        # Tk lets the tag created first win, so a side tag on the same
        # row would hide the error colour.
        self.viewer.show_recorded(RECORDED)
        for item in self.viewer.action_rows():
            tags = list(self.viewer.log.item(item, "tags"))
            if "problem" in tags:
                with self.subTest(item=item):
                    self.assertNotIn("blue", tags)
                    self.assertNotIn("red", tags)

    def test_log_rows_show_a_pill_per_action_kind(self) -> None:
        self.viewer.show_recorded(LONG)
        log = self.viewer.log
        for item in self.viewer.action_rows():
            tags = log.item(item, "tags")
            if "problem" in tags:
                continue
            action = str(log.item(item, "text"))
            kind = action.split(maxsplit=1)[0]
            with self.subTest(action=action):
                self.assertEqual(
                    str(log.item(item, "image")[0]),
                    str(self.viewer.pills[kind]),
                )

    def test_problem_row_uses_the_error_pill(self) -> None:
        self.viewer.show_recorded(RECORDED)
        log = self.viewer.log
        problems = [
            item
            for item in self.viewer.action_rows()
            if "problem" in log.item(item, "tags")
        ]
        self.assertEqual(
            str(log.item(problems[0], "image")[0]),
            str(self.viewer.pills["problem"]),
        )

    def test_action_rows_show_the_action_in_the_tree_column(self) -> None:
        self.viewer.show_recorded(RECORDED)
        first = self.viewer.action_rows()[0]
        self.assertTrue(str(self.viewer.log.item(first, "text")))
        self.assertNotIn("action", self.viewer.log["columns"])

    def test_scoreboard_shows_the_match(self) -> None:
        self.viewer.show_recorded(RECORDED)
        board = self.viewer.scoreboard
        self.assertEqual(
            board.cards[Side.BLUE].name_label.cget("text"), "Hard"
        )
        self.assertEqual(board.score_label.cget("text"), "0 : 0")
        self.assertIn("seed", board.info_label.cget("text"))

    def test_clear_shows_empty_viewer(self) -> None:
        self.viewer.show_recorded(RECORDED)
        self.viewer.clear()
        self.assertEqual(self.viewer.log.get_children(), ())
        self.assertIsNone(self.viewer.match_id)
        self.assertNotEqual(
            self.viewer.map_canvas.find_withtag("placeholder"), ()
        )
        self.assertEqual(
            self.viewer.scoreboard.info_label.cget("text"),
            "No match selected",
        )


if __name__ == "__main__":
    unittest.main()
