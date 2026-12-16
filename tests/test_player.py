"""Tests for cypheraudio.player (VOX player core).

The arithmetic oracles use values that are exact in binary floating point
(whole seconds, halves, quarters, speeds like 1.5 and 2.0), so positions
can be asserted with assertEqual instead of approximate comparisons: a
resume position that drifts is a real bug, not rounding noise.
"""

import json
import math
import tempfile
import unittest
from pathlib import Path

from cypheraudio.player import Bookmark, PlayerState


def make_state(**overrides):
    """A three-chapter work: 60 + 90 + 30 = 180 seconds total."""
    fields = {"work_id": "work-abc", "chapter_durations": [60.0, 90.0, 30.0]}
    fields.update(overrides)
    return PlayerState(**fields)


class TestConstructionAndValidation(unittest.TestCase):
    def test_defaults(self):
        state = make_state()
        self.assertEqual(state.chapter_index, 0)
        self.assertEqual(state.position_seconds, 0.0)
        self.assertEqual(state.speed, 1.0)
        self.assertEqual(state.bookmarks, [])
        self.assertIsNone(state.sleep_timer_seconds)
        self.assertTrue(state.playing)
        self.assertEqual(state.total_duration, 180.0)

    def test_int_durations_become_floats_and_list_is_copied(self):
        durations = [60, 90]
        state = PlayerState(work_id="w", chapter_durations=durations)
        self.assertEqual(state.chapter_durations, [60.0, 90.0])
        durations.append(30)
        self.assertEqual(state.chapter_durations, [60.0, 90.0])

    def test_empty_durations_rejected(self):
        with self.assertRaises(ValueError):
            PlayerState(work_id="w", chapter_durations=[])

    def test_non_positive_or_non_finite_durations_rejected(self):
        for durations in ([0.0], [60.0, -1.0], [math.inf], [math.nan], ["60"]):
            with self.subTest(durations=durations):
                with self.assertRaises(ValueError):
                    PlayerState(work_id="w", chapter_durations=durations)

    def test_empty_work_id_rejected(self):
        for work_id in ("", "   ", None, 42):
            with self.subTest(work_id=work_id):
                with self.assertRaises(ValueError):
                    PlayerState(work_id=work_id, chapter_durations=[60.0])

    def test_chapter_index_out_of_range_rejected(self):
        for index in (-1, 3, 1.5, True):
            with self.subTest(index=index):
                with self.assertRaises(ValueError):
                    make_state(chapter_index=index)

    def test_position_outside_chapter_rejected(self):
        with self.assertRaises(ValueError):
            make_state(position_seconds=-0.5)
        with self.assertRaises(ValueError):
            make_state(position_seconds=60.5)
        # Exactly at the chapter end is the boundary state, allowed.
        self.assertEqual(make_state(position_seconds=60.0).position_seconds, 60.0)

    def test_constructor_speed_snaps_but_rejects_out_of_range(self):
        self.assertEqual(make_state(speed=1.2).speed, 1.25)
        self.assertEqual(make_state(speed=0.5).speed, 0.5)
        self.assertEqual(make_state(speed=3.0).speed, 3.0)
        for speed in (0.49, 3.01, math.nan, math.inf):
            with self.subTest(speed=speed):
                with self.assertRaises(ValueError):
                    make_state(speed=speed)

    def test_bookmark_outside_work_rejected(self):
        with self.assertRaises(ValueError):
            make_state(bookmarks=[Bookmark(chapter_index=3, position_seconds=0.0)])
        with self.assertRaises(ValueError):
            make_state(bookmarks=[Bookmark(chapter_index=0, position_seconds=61.0)])

    def test_sleep_timer_must_be_positive(self):
        with self.assertRaises(ValueError):
            make_state(sleep_timer_seconds=0.0)
        with self.assertRaises(ValueError):
            make_state(sleep_timer_seconds=-5.0)


class TestSpeed(unittest.TestCase):
    def test_set_speed_snaps_to_nearest_step(self):
        state = make_state()
        cases = [
            (0.5, 0.5),
            (0.6, 0.5),
            (0.7, 0.75),
            (1.1, 1.0),
            (1.2, 1.25),
            (1.9, 2.0),
            (2.4, 2.5),
            (2.9, 3.0),
            (3.0, 3.0),
        ]
        for requested, expected in cases:
            with self.subTest(requested=requested):
                self.assertEqual(state.set_speed(requested), expected)
                self.assertEqual(state.speed, expected)

    def test_set_speed_tie_goes_to_lower_step(self):
        state = make_state()
        # 1.125 is exactly between 1.0 and 1.25 (both exact in binary).
        self.assertEqual(state.set_speed(1.125), 1.0)

    def test_set_speed_rejects_outside_range_and_keeps_old_speed(self):
        state = make_state(speed=1.5)
        for speed in (0.0, 0.49, 3.01, 10.0, math.nan, math.inf, "fast"):
            with self.subTest(speed=speed):
                with self.assertRaises(ValueError):
                    state.set_speed(speed)
                self.assertEqual(state.speed, 1.5)


class TestAdvance(unittest.TestCase):
    def test_advance_within_chapter(self):
        state = make_state(position_seconds=10.0)
        self.assertFalse(state.advance(5.0))
        self.assertEqual((state.chapter_index, state.position_seconds), (0, 15.0))
        self.assertTrue(state.playing)

    def test_advance_crossing_chapters_at_one_and_a_half_speed(self):
        # Start 10 audio-seconds before the chapter 0/1 boundary.
        # 20 real seconds at 1.5x = 30 audio seconds: global 50 -> 80,
        # which is chapter 1 (starts at 60) plus 20.
        state = make_state(position_seconds=50.0, speed=1.5)
        self.assertFalse(state.advance(20.0))
        self.assertEqual(state.chapter_index, 1)
        self.assertEqual(state.position_seconds, 20.0)
        self.assertEqual(state.global_position(), 80.0)

    def test_advance_crossing_two_boundaries(self):
        # 100 real seconds at 1.5x = 150 audio seconds: global 50 -> 200,
        # past the 180 total, so it must stop at the end instead.
        state = make_state(position_seconds=50.0, speed=1.5)
        self.assertTrue(state.advance(100.0))
        self.assertEqual((state.chapter_index, state.position_seconds), (2, 30.0))
        self.assertEqual(state.global_position(), 180.0)

    def test_advance_landing_exactly_on_boundary_starts_next_chapter(self):
        state = make_state(position_seconds=50.0)
        self.assertFalse(state.advance(10.0))
        self.assertEqual((state.chapter_index, state.position_seconds), (1, 0.0))

    def test_advance_to_exact_end_finishes_and_pauses(self):
        # Global 170, 10 audio seconds left; 5 real seconds at 2.0x is exact.
        state = make_state(chapter_index=2, position_seconds=20.0, speed=2.0)
        self.assertTrue(state.advance(5.0))
        self.assertEqual((state.chapter_index, state.position_seconds), (2, 30.0))
        self.assertTrue(state.is_finished)
        self.assertFalse(state.playing)

    def test_advance_past_end_stops_at_end_and_stays(self):
        state = make_state(chapter_index=2, position_seconds=20.0, speed=2.0)
        self.assertTrue(state.advance(60.0))
        self.assertEqual(state.global_position(), 180.0)
        # Already finished: further advances report finished, move nothing.
        state.play()
        self.assertTrue(state.advance(60.0))
        self.assertEqual(state.global_position(), 180.0)

    def test_advance_zero_and_negative(self):
        state = make_state(position_seconds=10.0)
        self.assertFalse(state.advance(0.0))
        self.assertEqual(state.position_seconds, 10.0)
        with self.assertRaises(ValueError):
            state.advance(-1.0)
        with self.assertRaises(ValueError):
            state.advance(math.nan)

    def test_paused_advance_moves_nothing_until_play(self):
        state = make_state(position_seconds=10.0, sleep_timer_seconds=30.0)
        state.pause()
        self.assertFalse(state.advance(10.0))
        self.assertEqual(state.position_seconds, 10.0)
        self.assertEqual(state.sleep_timer_seconds, 30.0)
        state.play()
        self.assertFalse(state.advance(10.0))
        self.assertEqual(state.position_seconds, 20.0)
        self.assertEqual(state.sleep_timer_seconds, 20.0)


class TestSleepTimer(unittest.TestCase):
    def test_sleep_timer_counts_real_seconds_and_pauses(self):
        # Speed 2.0, timer 10 real seconds.
        state = make_state(speed=2.0, sleep_timer_seconds=10.0)
        # 4 real seconds: 8 audio seconds played, 6 real seconds left.
        self.assertFalse(state.advance(4.0))
        self.assertEqual(state.position_seconds, 8.0)
        self.assertEqual(state.sleep_timer_seconds, 6.0)
        self.assertTrue(state.playing)
        # 10 real seconds requested, but the timer cuts it to 6:
        # 12 more audio seconds, then pause with the timer cleared.
        self.assertFalse(state.advance(10.0))
        self.assertEqual(state.position_seconds, 20.0)
        self.assertIsNone(state.sleep_timer_seconds)
        self.assertFalse(state.playing)
        # Paused: no further movement until play() is called.
        self.assertFalse(state.advance(10.0))
        self.assertEqual(state.position_seconds, 20.0)
        state.play()
        self.assertFalse(state.advance(5.0))
        self.assertEqual(state.position_seconds, 30.0)

    def test_sleep_timer_expiring_exactly_pauses(self):
        state = make_state(sleep_timer_seconds=10.0)
        self.assertFalse(state.advance(10.0))
        self.assertEqual(state.position_seconds, 10.0)
        self.assertIsNone(state.sleep_timer_seconds)
        self.assertFalse(state.playing)

    def test_set_sleep_timer(self):
        state = make_state()
        state.set_sleep_timer(900.0)
        self.assertEqual(state.sleep_timer_seconds, 900.0)
        state.set_sleep_timer(None)
        self.assertIsNone(state.sleep_timer_seconds)
        with self.assertRaises(ValueError):
            state.set_sleep_timer(0.0)
        with self.assertRaises(ValueError):
            state.set_sleep_timer(-1.0)


class TestSeek(unittest.TestCase):
    def test_seek_within_chapter_clamps(self):
        state = make_state(chapter_index=1, position_seconds=10.0)
        self.assertEqual(state.seek(45.5), 45.5)
        self.assertEqual(state.seek(-5.0), 0.0)
        self.assertEqual(state.seek(500.0), 90.0)
        self.assertEqual(state.chapter_index, 1)

    def test_seek_global_is_inverse_of_global_position(self):
        state = make_state()
        for target in (0.0, 0.25, 59.5, 60.0, 61.25, 149.75, 150.0, 179.75, 180.0):
            with self.subTest(target=target):
                self.assertEqual(state.seek_global(target), target)
                self.assertEqual(state.global_position(), target)

    def test_seek_global_boundary_lands_in_next_chapter(self):
        state = make_state()
        state.seek_global(60.0)
        self.assertEqual((state.chapter_index, state.position_seconds), (1, 0.0))
        state.seek_global(150.0)
        self.assertEqual((state.chapter_index, state.position_seconds), (2, 0.0))
        # The very end is the end of the last chapter, not a phantom chapter.
        state.seek_global(180.0)
        self.assertEqual((state.chapter_index, state.position_seconds), (2, 30.0))
        self.assertTrue(state.is_finished)

    def test_seek_global_clamps_to_work(self):
        state = make_state()
        self.assertEqual(state.seek_global(-10.0), 0.0)
        self.assertEqual((state.chapter_index, state.position_seconds), (0, 0.0))
        self.assertEqual(state.seek_global(10_000.0), 180.0)
        self.assertEqual((state.chapter_index, state.position_seconds), (2, 30.0))

    def test_global_position_from_chapter_and_offset(self):
        state = make_state(chapter_index=1, position_seconds=20.0)
        self.assertEqual(state.global_position(), 80.0)
        state = make_state(chapter_index=2, position_seconds=0.0)
        self.assertEqual(state.global_position(), 150.0)

    def test_remaining_seconds_is_real_time_at_current_speed(self):
        # Global 60 of 180: 120 audio seconds left.
        state = make_state(chapter_index=1, position_seconds=0.0, speed=1.5)
        self.assertEqual(state.remaining_seconds(), 80.0)
        state.set_speed(0.5)
        self.assertEqual(state.remaining_seconds(), 240.0)
        state.seek_global(180.0)
        self.assertEqual(state.remaining_seconds(), 0.0)


class TestChapterNavigation(unittest.TestCase):
    def test_next_chapter(self):
        state = make_state(position_seconds=59.0)
        self.assertTrue(state.next_chapter())
        self.assertEqual((state.chapter_index, state.position_seconds), (1, 0.0))
        self.assertTrue(state.next_chapter())
        self.assertEqual((state.chapter_index, state.position_seconds), (2, 0.0))

    def test_next_chapter_on_last_goes_to_end(self):
        state = make_state(chapter_index=2, position_seconds=10.0)
        self.assertFalse(state.next_chapter())
        self.assertEqual((state.chapter_index, state.position_seconds), (2, 30.0))
        self.assertTrue(state.is_finished)
        self.assertFalse(state.playing)

    def test_previous_restarts_chapter_when_deep_into_it(self):
        state = make_state(chapter_index=1, position_seconds=10.0)
        self.assertFalse(state.previous_chapter())
        self.assertEqual((state.chapter_index, state.position_seconds), (1, 0.0))

    def test_previous_goes_back_when_near_chapter_start(self):
        for position in (0.0, 2.0, 3.0):
            with self.subTest(position=position):
                state = make_state(chapter_index=1, position_seconds=position)
                self.assertTrue(state.previous_chapter())
                self.assertEqual((state.chapter_index, state.position_seconds), (0, 0.0))

    def test_previous_in_first_chapter_goes_to_start(self):
        state = make_state(position_seconds=2.0)
        self.assertFalse(state.previous_chapter())
        self.assertEqual((state.chapter_index, state.position_seconds), (0, 0.0))
        state = make_state(position_seconds=30.0)
        self.assertFalse(state.previous_chapter())
        self.assertEqual((state.chapter_index, state.position_seconds), (0, 0.0))


class TestBookmarks(unittest.TestCase):
    def test_add_bookmark_marks_current_position(self):
        state = make_state(chapter_index=1, position_seconds=42.5)
        bookmark = state.add_bookmark("the good part")
        self.assertEqual(bookmark.chapter_index, 1)
        self.assertEqual(bookmark.position_seconds, 42.5)
        self.assertEqual(bookmark.label, "the good part")
        self.assertEqual(state.bookmarks, [bookmark])
        second = state.add_bookmark()
        self.assertEqual(second.label, "")
        self.assertEqual(len(state.bookmarks), 2)

    def test_bookmark_dict_round_trip(self):
        bookmark = Bookmark(
            chapter_index=2,
            position_seconds=12.25,
            label="note",
            created_at="2026-12-16T18:00:00Z",
        )
        self.assertEqual(Bookmark.from_dict(bookmark.to_dict()), bookmark)
        minimal = Bookmark.from_dict({"chapter_index": 0, "position_seconds": 5})
        self.assertEqual(minimal, Bookmark(chapter_index=0, position_seconds=5.0))

    def test_bookmark_from_dict_rejects_corrupt_data(self):
        for data in (
            None,
            [],
            {"position_seconds": 5.0},
            {"chapter_index": 0},
            {"chapter_index": -1, "position_seconds": 0.0},
            {"chapter_index": 0, "position_seconds": -1.0},
            {"chapter_index": 0, "position_seconds": 0.0, "surprise": True},
            {"chapter_index": 0, "position_seconds": "5"},
        ):
            with self.subTest(data=data):
                with self.assertRaises(ValueError):
                    Bookmark.from_dict(data)


class TestPersistence(unittest.TestCase):
    def test_save_load_round_trip(self):
        state = make_state(
            chapter_index=1,
            position_seconds=42.5,
            speed=1.75,
            bookmarks=[Bookmark(0, 10.0, "start"), Bookmark(1, 42.5, "here")],
            sleep_timer_seconds=600.0,
            updated_at="2026-12-16T18:00:00Z",
        )
        state.pause()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nested" / "state.json"
            state.save(path)
            loaded = PlayerState.load(path)
            self.assertEqual(loaded, state)
            self.assertFalse(loaded.playing)
            self.assertEqual(loaded.sleep_timer_seconds, 600.0)
            # Atomic save leaves no temporary files behind.
            self.assertEqual([entry.name for entry in path.parent.iterdir()], ["state.json"])

    def test_save_overwrites_previous_state(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "state.json"
            make_state(position_seconds=10.0).save(path)
            make_state(position_seconds=20.0).save(path)
            self.assertEqual(PlayerState.load(path).position_seconds, 20.0)
            self.assertEqual([entry.name for entry in Path(directory).iterdir()], ["state.json"])

    def test_load_missing_file_returns_none(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertIsNone(PlayerState.load(Path(directory) / "missing.json"))

    def test_load_corrupt_file_raises_value_error(self):
        corrupt_texts = [
            "this is not json {",
            "",
            "[1, 2, 3]",
            '"just a string"',
            json.dumps({"chapter_durations": [60.0]}),  # missing work_id
            json.dumps({"work_id": "w", "chapter_durations": []}),
            json.dumps({"work_id": "w", "chapter_durations": [0.0]}),
            json.dumps({"work_id": "w", "chapter_durations": [60.0], "chapter_index": 9}),
            json.dumps({"work_id": "w", "chapter_durations": [60.0], "position_seconds": 61.0}),
            json.dumps({"work_id": "w", "chapter_durations": [60.0], "surprise": 1}),
            json.dumps({"work_id": "w", "chapter_durations": [60.0], "bookmarks": "many"}),
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "state.json"
            for text in corrupt_texts:
                with self.subTest(text=text):
                    path.write_text(text, encoding="utf-8")
                    with self.assertRaises(ValueError):
                        PlayerState.load(path)

    def test_load_clamps_out_of_range_speed(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "state.json"
            for saved_speed, expected in ((99.0, 3.0), (0.01, 0.5), (1.2, 1.25)):
                with self.subTest(saved_speed=saved_speed):
                    path.write_text(
                        json.dumps(
                            {
                                "work_id": "w",
                                "chapter_durations": [60.0],
                                "speed": saved_speed,
                            }
                        ),
                        encoding="utf-8",
                    )
                    self.assertEqual(PlayerState.load(path).speed, expected)

    def test_from_dict_minimal_and_to_dict_round_trip(self):
        state = PlayerState.from_dict({"work_id": "w", "chapter_durations": [60, 30]})
        self.assertEqual(state.chapter_durations, [60.0, 30.0])
        self.assertEqual(state.speed, 1.0)
        self.assertEqual(PlayerState.from_dict(state.to_dict()), state)


if __name__ == "__main__":
    unittest.main()
