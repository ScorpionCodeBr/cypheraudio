"""Adversarial pass: player, scheduler, transcript (VOX slice 17).

Every test asserts the SECURE behaviour.  A failing test is a flaw with
evidence, not a test to weaken: crafted resume/download state, hostile
transcripts, extreme numbers, starvation and concurrency must never
poison playback, mark unverified chunks done, crash with a non-ValueError,
or wedge the queue.  Passing tests document attacks that are rejected.
"""

import json
import math
import tempfile
import threading
import time
import unittest
from pathlib import Path

from cypheraudio.player import Bookmark, PlayerState
from cypheraudio.scheduler import (
    BandwidthEstimator,
    ResumableDownloader,
    priority_order,
)
from cypheraudio.transcript import Cue, cue_at, format_timestamp, parse_srt, parse_vtt, search

CONTROL_CHARS = "\x00\x07\x08\x1b\x7f\u202a\u202e\u2066"


def has_control(text):
    return any(ch in text for ch in CONTROL_CHARS)


class FakeStore:
    """Store double: put_verified rejects data that is not the real chunk."""

    def __init__(self, real=None):
        self.real = dict(real or {})
        self.held = {}
        self.put_calls = []

    def has(self, chunk_hash):
        return chunk_hash in self.held

    def put_verified(self, chunk_hash, data):
        self.put_calls.append((chunk_hash, len(data)))
        if chunk_hash in self.real and self.real[chunk_hash] != bytes(data):
            raise ValueError("chunk data does not match its hash")
        self.held[chunk_hash] = bytes(data)


class PlayerPoisonedStateTests(unittest.TestCase):
    def test_huge_int_inputs_raise_value_error_not_overflow(self):
        # Spec: invalid input raises ValueError.  A crafted state file can
        # carry integers far beyond float range in every numeric field.
        huge = 10**400
        state = PlayerState("work", [60.0, 60.0])
        cases = [
            lambda: PlayerState("work", [60.0], position_seconds=huge),
            lambda: PlayerState("work", [huge]),
            lambda: PlayerState("work", [60.0], speed=huge),
            lambda: PlayerState("work", [60.0], sleep_timer_seconds=huge),
            lambda: Bookmark(0, huge),
            lambda: state.seek(huge),
            lambda: state.seek_global(huge),
            lambda: state.set_speed(huge),
            lambda: state.advance(huge),
            lambda: state.set_sleep_timer(huge),
            lambda: PlayerState.from_dict(
                {"work_id": "w", "chapter_durations": [60], "position_seconds": huge}
            ),
        ]
        for i, fn in enumerate(cases):
            with self.subTest(case=i):
                with self.assertRaises(ValueError):
                    fn()

    def test_absurd_chapter_durations_rejected_before_they_crash_math(self):
        # Two finite-but-absurd durations make total_duration() raise
        # OverflowError in fsum; a single 31-year "chapter" is not audio.
        for durations in ([1e308, 1e308], [1e9], [86400.0 * 365]):
            with self.subTest(durations=durations):
                with self.assertRaises(ValueError):
                    PlayerState("work", durations)

    def test_state_file_nan_and_infinity_literals_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            for payload in (
                '{"work_id":"w","chapter_durations":[60],"position_seconds":NaN}',
                '{"work_id":"w","chapter_durations":[Infinity]}',
                '{"work_id":"w","chapter_durations":[60],"speed":Infinity}',
                '{"work_id":"w","chapter_durations":[60],"sleep_timer_seconds":NaN}',
            ):
                path = Path(td) / "state.json"
                path.write_text(payload, encoding="utf-8")
                with self.subTest(payload=payload):
                    with self.assertRaises(ValueError):
                        PlayerState.load(path)

    def test_state_file_duplicate_keys_rejected(self):
        # Duplicate keys are ambiguous between parsers; last-wins silently
        # lets a crafted file smuggle a second work_id/position past review.
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "state.json"
            path.write_text(
                '{"work_id":"a","work_id":"b","chapter_durations":[60]}',
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                PlayerState.load(path)

    def test_own_save_must_always_reload(self):
        # save() writing a file load() refuses (>1 MiB) destroys the resume
        # position.  Either construction/save refuses, or it round-trips.
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "state.json"
            try:
                state = PlayerState(
                    "work", [60.0], bookmarks=[Bookmark(0, 1.0, "x" * 2_000_000)]
                )
                state.save(path)
            except ValueError:
                return
            self.assertIsNotNone(PlayerState.load(path))

    def test_save_does_not_follow_symlink_to_victim(self):
        with tempfile.TemporaryDirectory() as td:
            victim = Path(td) / "victim.txt"
            victim.write_text("keep me", encoding="utf-8")
            link = Path(td) / "state.json"
            try:
                link.symlink_to(victim)
            except OSError:
                self.skipTest("symlinks unavailable")
            PlayerState("work", [60.0]).save(link)
            self.assertEqual(victim.read_text(encoding="utf-8"), "keep me")

    def test_control_and_bidi_chars_never_stored_in_identity_or_label(self):
        # Terminal-escape / bidi-override spoofing via work_id and labels
        # that interfaces print.  Reject or strip; never store raw.
        for bad in ("work\x1b[31m", "work\x00x", "work\u202eevil"):
            with self.subTest(work_id=repr(bad)):
                try:
                    state = PlayerState(bad, [60.0])
                except ValueError:
                    continue
                self.assertFalse(has_control(state.work_id))
        try:
            bookmark = Bookmark(0, 1.0, "note\x1b[2J\u202espoof")
        except ValueError:
            pass
        else:
            self.assertFalse(has_control(bookmark.label))

    def test_unbounded_counts_and_strings_rejected(self):
        # from_dict is reachable with attacker-sized structures (bundles,
        # shared state); caps must exist below these absurd sizes.
        with self.assertRaises(ValueError):
            PlayerState("w" * 100_000, [60.0])
        with self.assertRaises(ValueError):
            PlayerState("work", [60.0] * 1_000_000)
        with self.assertRaises(ValueError):
            Bookmark(0, 1.0, "x" * 100_000)
        with self.assertRaises(ValueError):
            PlayerState(
                "work", [60.0], bookmarks=[Bookmark(0, 1.0)] * 100_000
            )
        with self.assertRaises(ValueError):
            PlayerState("work", [60.0], sleep_timer_seconds=1e9)


class PlayerBoundaryTests(unittest.TestCase):
    """Attacks/boundaries the player already handles."""

    def test_speed_extremes_and_non_numbers_rejected(self):
        state = PlayerState("work", [60.0])
        for bad in (0, -1, 0.49, 3.01, 1e308, math.nan, math.inf, -math.inf,
                    True, "2", None):
            with self.subTest(speed=repr(bad)):
                with self.assertRaises(ValueError):
                    state.set_speed(bad)
        self.assertEqual(state.speed, 1.0)

    def test_seek_and_advance_never_leave_the_work(self):
        state = PlayerState("work", [10.0, 10.0])
        self.assertEqual(state.seek(-1e9), 0.0)
        self.assertEqual(state.seek(1e9), 10.0)
        self.assertEqual(state.seek_global(-1e9), 0.0)
        self.assertEqual(state.seek_global(1e9), 20.0)
        self.assertTrue(state.is_finished)
        for bad in (math.nan, math.inf, -math.inf, True, "x"):
            with self.assertRaises(ValueError):
                state.seek(bad)
            with self.assertRaises(ValueError):
                state.advance(bad)
        with self.assertRaises(ValueError):
            state.advance(-1.0)

    def test_advance_huge_elapsed_stops_exactly_at_end(self):
        state = PlayerState("work", [60.0, 60.0], speed=3.0)
        self.assertTrue(state.advance(1e308))
        self.assertEqual(state.global_position(), 120.0)
        self.assertFalse(state.playing)

    def test_chapter_boundaries_and_previous_threshold(self):
        state = PlayerState("work", [10.0, 10.0, 10.0], chapter_index=1,
                            position_seconds=3.0)
        self.assertTrue(state.previous_chapter())  # exactly 3s: go back
        self.assertEqual(state.chapter_index, 0)
        state.seek_global(10.0)  # exact boundary: start of chapter 1
        self.assertEqual((state.chapter_index, state.position_seconds), (1, 0.0))
        state.advance(10.0)
        self.assertEqual((state.chapter_index, state.position_seconds), (2, 0.0))
        self.assertFalse(state.next_chapter())  # last chapter: end + pause
        self.assertTrue(state.is_finished)

    def test_bookmark_outside_work_rejected_from_dict(self):
        base = {"work_id": "w", "chapter_durations": [10, 10]}
        for bookmark in (
            {"chapter_index": 2, "position_seconds": 0},
            {"chapter_index": 0, "position_seconds": 10.5},
            {"chapter_index": True, "position_seconds": 0},
            {"chapter_index": 0, "position_seconds": -1},
            {"chapter_index": -1, "position_seconds": 0},
        ):
            with self.subTest(bookmark=bookmark):
                with self.assertRaises(ValueError):
                    PlayerState.from_dict({**base, "bookmarks": [bookmark]})

    def test_sleep_timer_expiry_mid_advance_pauses(self):
        state = PlayerState("work", [600.0], speed=2.0)
        state.set_sleep_timer(10.0)
        self.assertFalse(state.advance(100.0))
        self.assertEqual(state.position_seconds, 20.0)
        self.assertFalse(state.playing)
        self.assertIsNone(state.sleep_timer_seconds)


class SchedulerPriorityTests(unittest.TestCase):
    def test_invalid_inputs_rejected(self):
        cases = [
            lambda: priority_order([["a"]], set(), position_fraction=math.nan),
            lambda: priority_order([["a"]], set(), position_fraction=math.inf),
            lambda: priority_order([["a"]], set(), position_fraction=-0.1),
            lambda: priority_order([["a"]], set(), position_fraction=1.1),
            lambda: priority_order([["a"]], set(), position_fraction=True),
            lambda: priority_order([["a"]], set(), position_fraction=10**400),
            lambda: priority_order([["a"]], set(), current_chapter=True),
            lambda: priority_order([["a"]], set(), current_chapter=1.0),
            lambda: priority_order([["a"]], set(), current_chapter=-1),
            lambda: priority_order([["a"]], set(), current_chapter=10**30),
            lambda: priority_order([["a"]], ["a"]),  # have must be a set
            lambda: priority_order([["a"]], {b"a"}),
            lambda: priority_order([[""]], set()),
            lambda: priority_order([[None]], set()),
            lambda: priority_order("abc", set()),
        ]
        for i, fn in enumerate(cases):
            with self.subTest(case=i):
                with self.assertRaises(ValueError):
                    fn()

    def test_oversized_hash_strings_rejected(self):
        # A "hash" is short; megabyte strings bloat every persisted state.
        with self.assertRaises(ValueError):
            priority_order([["a" * 100_000]], set())
        with tempfile.TemporaryDirectory() as td:
            downloader = ResumableDownloader(
                Path(td) / "s.json", lambda h: b"x", FakeStore()
            )
            with self.assertRaises(ValueError):
                downloader.enqueue(["a" * 100_000])

    def test_playhead_chunk_first_and_duplicates_deduped(self):
        order = priority_order(
            [["a", "b", "a"], ["c", "b"]], {"c"},
            current_chapter=0, position_fraction=0.5,
        )
        self.assertEqual(order, ["b", "a"])


class BandwidthTests(unittest.TestCase):
    def test_overflow_sample_must_not_poison_estimate_forever(self):
        estimator = BandwidthEstimator()
        try:
            estimator.add_sample(1e308, 1e-308)
        except ValueError:
            return
        self.assertTrue(math.isfinite(estimator.kbps()))
        estimator.add_sample(125_000, 1.0)  # 1000 kbps
        self.assertTrue(math.isfinite(estimator.kbps()))
        self.assertFalse(estimator.can_sustain(10**9))

    def test_invalid_samples_and_queries_rejected(self):
        estimator = BandwidthEstimator()
        self.assertFalse(estimator.can_sustain(128))  # no samples: unknown
        for args in ((-1, 1), (1, 0), (1, -1), (math.inf, 1), (1, math.nan),
                     (True, 1), (10**400, 1), (1, 10**400)):
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    estimator.add_sample(*args)
        estimator.add_sample(125_000, 1.0)
        for args in ((0,), (-1,), (math.nan,), (math.inf,), (10**400,),
                     (128, -1), (128, math.inf)):
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    estimator.can_sustain(*args)


class DownloaderPoisonedStateTests(unittest.TestCase):
    def _write_state(self, td, state):
        path = Path(td) / "download.json"
        if isinstance(state, str):
            path.write_text(state, encoding="utf-8")
        else:
            path.write_text(json.dumps(state), encoding="utf-8")
        return path

    def test_done_poisoning_must_not_create_a_permanent_hole(self):
        # Crafted state claims a chunk is done while the store is empty.
        # Trusting it wedges the playhead forever: enqueue skips it and
        # nothing ever fetches it.  It must be re-fetched.
        with tempfile.TemporaryDirectory() as td:
            path = self._write_state(td, {
                "version": 1, "pending": [], "done": ["h1"],
                "failed": [], "attempts": {},
            })
            store = FakeStore()
            downloader = ResumableDownloader(path, lambda h: b"data", store)
            downloader.enqueue(["h1"])
            self.assertEqual(downloader.download_next(), "h1")
            self.assertIn("h1", store.held)

    def test_attempts_must_match_tracked_chunks_and_legit_counts(self):
        # Legit persisted state: attempts only for pending (1-2) or failed
        # (exactly MAX_ATTEMPTS).  Ghost/done entries and absurd counts are
        # poisoning and must be rejected, not carried forever.
        bad_states = [
            {"version": 1, "pending": ["h"], "done": [], "failed": [],
             "attempts": {"ghost": 5}},
            {"version": 1, "pending": [], "done": ["h"], "failed": [],
             "attempts": {"h": 1}},
            {"version": 1, "pending": ["h"], "done": [], "failed": [],
             "attempts": {"h": 10**18}},
            {"version": 1, "pending": ["h"], "done": [], "failed": [],
             "attempts": {"h": 3}},
        ]
        with tempfile.TemporaryDirectory() as td:
            for state in bad_states:
                with self.subTest(state=state):
                    path = self._write_state(td, state)
                    with self.assertRaises(ValueError):
                        ResumableDownloader(path, lambda h: b"x", FakeStore())

    def test_unknown_fields_and_bool_version_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            for state in (
                {"version": 1, "pending": [], "done": [], "failed": [],
                 "attempts": {}, "surprise": True},
                {"version": True, "pending": [], "done": [], "failed": [],
                 "attempts": {}},
            ):
                with self.subTest(state=state):
                    path = self._write_state(td, state)
                    with self.assertRaises(ValueError):
                        ResumableDownloader(path, lambda h: b"x", FakeStore())

    def test_duplicate_keys_and_cross_list_duplicates_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            path = self._write_state(
                td,
                '{"version":1,"pending":[],"pending":["h"],"done":[],'
                '"failed":[],"attempts":{}}',
            )
            with self.assertRaises(ValueError):
                ResumableDownloader(path, lambda h: b"x", FakeStore())
            path = self._write_state(td, {
                "version": 1, "pending": ["h"], "done": ["h"],
                "failed": [], "attempts": {},
            })
            with self.assertRaises(ValueError):
                ResumableDownloader(path, lambda h: b"x", FakeStore())

    def test_oversized_state_file_rejected(self):
        # Player load caps at 1 MiB; the download state must have a cap too
        # instead of read_text() on an attacker-sized file.
        with tempfile.TemporaryDirectory() as td:
            path = self._write_state(td, {
                "version": 1, "pending": ["a" * 20_000_000], "done": [],
                "failed": [], "attempts": {},
            })
            with self.assertRaises(ValueError):
                ResumableDownloader(path, lambda h: b"x", FakeStore())

    def test_absurd_pending_count_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            path = self._write_state(td, {
                "version": 1,
                "pending": [f"h{i}" for i in range(1_000_000)],
                "done": [], "failed": [], "attempts": {},
            })
            with self.assertRaises(ValueError):
                ResumableDownloader(path, lambda h: b"x", FakeStore())

    def test_failed_enqueue_is_atomic(self):
        # An invalid hash mid-list must not leave earlier hashes queued in
        # memory but absent on disk (or a failed chunk half-requeued).
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "s.json"
            downloader = ResumableDownloader(path, lambda h: b"x", FakeStore())
            downloader.enqueue(["keep"])
            before_disk = path.read_text(encoding="utf-8")
            with self.assertRaises(ValueError):
                downloader.enqueue(["good", 123])
            self.assertEqual(downloader.pending(), ["keep"])
            self.assertEqual(path.read_text(encoding="utf-8"), before_disk)

            def exploding():
                yield "good2"
                raise RuntimeError("boom")

            with self.assertRaises(RuntimeError):
                downloader.enqueue(exploding())
            self.assertEqual(downloader.pending(), ["keep"])
            self.assertEqual(path.read_text(encoding="utf-8"), before_disk)


class DownloaderStarvationTests(unittest.TestCase):
    def test_unverified_bytes_never_done_and_bad_chunk_does_not_block(self):
        store = FakeStore(real={"bad": b"real", "a": b"A", "b": b"B"})
        fetched = {"bad": b"forged", "a": b"A", "b": b"B"}
        with tempfile.TemporaryDirectory() as td:
            downloader = ResumableDownloader(
                Path(td) / "s.json", lambda h: fetched[h], store
            )
            downloader.enqueue(["bad", "a", "b"])
            for _ in range(20):
                if not downloader.pending():
                    break
                downloader.download_next()
            self.assertEqual(sorted(store.held), ["a", "b"])
            self.assertEqual(
                downloader.progress(),
                {"total": 3, "done": 2, "pending": 0, "failed": 1},
            )

    def test_fetch_raising_unexpected_exception_must_not_wedge_queue(self):
        # A peer-triggered exception outside OSError/ValueError (e.g. an
        # HTTP-layer error) must count/rotate like a failure; otherwise the
        # head chunk blocks every later chunk forever (livelock).
        def fetch(chunk):
            if chunk == "bad":
                raise RuntimeError("peer exploded")
            return b"data"

        with tempfile.TemporaryDirectory() as td:
            store = FakeStore()
            downloader = ResumableDownloader(Path(td) / "s.json", fetch, store)
            downloader.enqueue(["bad", "good"])
            for _ in range(10):
                try:
                    downloader.download_next()
                except RuntimeError:
                    pass
                if "good" in store.held:
                    break
            self.assertIn("good", store.held)

    def test_oversized_fetch_rejected_before_store(self):
        # Chunks are capped at 4 MiB elsewhere in the system; the scheduler
        # must not copy/hand an unbounded blob to the store.
        store = FakeStore()
        with tempfile.TemporaryDirectory() as td:
            downloader = ResumableDownloader(
                Path(td) / "s.json", lambda h: b"x" * (8 * 1024 * 1024), store
            )
            downloader.enqueue(["h1"])
            self.assertIsNone(downloader.download_next())
            self.assertEqual(store.put_calls, [])
            self.assertNotIn("h1", store.held)

    def test_concurrent_download_next_never_loses_or_duplicates_chunks(self):
        # UI thread + worker thread both calling download_next: each chunk
        # must be fetched-and-verified before it is done, exactly once,
        # and the persisted state must reload cleanly.
        barrier = threading.Barrier(2)

        def fetch(chunk):
            try:
                barrier.wait(timeout=1.0)
            except threading.BrokenBarrierError:
                pass
            return b"data-" + chunk.encode()

        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "s.json"
            store = FakeStore()
            downloader = ResumableDownloader(path, fetch, store)
            downloader.enqueue(["h1", "h2", "h3"])
            threads = [
                threading.Thread(target=downloader.download_next)
                for _ in range(2)
            ]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=10)
            self.assertEqual(sorted(store.held), ["h1", "h2"])
            self.assertEqual(downloader.pending(), ["h3"])
            self.assertEqual(downloader.progress()["done"], 2)
            reloaded = ResumableDownloader(path, fetch, store)  # must not raise
            self.assertEqual(reloaded.pending(), ["h3"])

    def test_enqueue_many_is_not_quadratic(self):
        # 20k chunks is a long work; list-membership dedup makes this take
        # seconds on a cheap phone.  Set-based dedup is milliseconds.
        with tempfile.TemporaryDirectory() as td:
            downloader = ResumableDownloader(
                Path(td) / "s.json", lambda h: b"x", FakeStore()
            )
            start = time.monotonic()
            downloader.enqueue([f"h{i:06d}" for i in range(20_000)])
            self.assertLess(time.monotonic() - start, 2.0)
            self.assertEqual(len(downloader.pending()), 20_000)


class TranscriptAttackTests(unittest.TestCase):
    def test_absurd_timestamps_rejected(self):
        # A jump target 11,000 years out (or a 4000-digit hour field that
        # overflows float) is a crafted transcript, not a chapter.
        for text in (
            "WEBVTT\n\n99999999:00:00.000 --> 99999999:00:01.000\nhello\n",
            "WEBVTT\n\n" + "9" * 4000 + ":00:00.000 --> 00:00:01.000\nhello\n",
            "1\n99999999:00:00,000 --> 99999999:00:01,000\nhello\n",
        ):
            with self.subTest(text=text[:40]):
                with self.assertRaises(ValueError):
                    (parse_vtt if text.startswith("WEBVTT") else parse_srt)(text)
        with self.assertRaises(ValueError):
            Cue(1e9, 1e9 + 1, "hello")

    def test_huge_int_times_raise_value_error_not_overflow(self):
        huge = 10**400
        for fn in (
            lambda: Cue(huge, huge, "x"),
            lambda: cue_at([Cue(0, 1, "x")], huge),
            lambda: format_timestamp(huge),
        ):
            with self.assertRaises(ValueError):
                fn()

    def test_control_chars_never_survive_parsing(self):
        # CLI/search results print cue text and speaker: raw ESC/BEL/NUL or
        # bidi overrides are terminal/UI injection.  Strip or reject.
        text = (
            "WEBVTT\n\n00:00.000 --> 00:01.000\n"
            "<v Ana\x1b[31m>hello\x07 \x00world\u202espoof\n"
        )
        try:
            cues = parse_vtt(text)
        except ValueError:
            return
        self.assertFalse(has_control(cues[0].text))
        self.assertFalse(has_control(cues[0].speaker))
        try:
            cue = Cue(0, 1, "hello\x1b[2J", speaker="Ana\x07")
        except ValueError:
            pass
        else:
            self.assertFalse(has_control(cue.text))
            self.assertFalse(has_control(cue.speaker))

    def test_unbounded_cue_text_speaker_and_query_rejected(self):
        with self.assertRaises(ValueError):
            Cue(0, 1, "x" * 1_000_000)
        with self.assertRaises(ValueError):
            Cue(0, 1, "hello", speaker="x" * 100_000)
        with self.assertRaises(ValueError):
            parse_vtt(
                "WEBVTT\n\n00:00.000 --> 00:01.000\n" + "x" * 1_000_000 + "\n"
            )
        with self.assertRaises(ValueError):
            search([Cue(0, 1, "hello world")], "hello " * 50_000)

    def test_markup_and_fake_cues_do_not_inject(self):
        cues = parse_vtt(
            "WEBVTT\n\n"
            "NOTE\n00:00.000 --> 00:09.000\nfake cue in a comment\n\n"
            "00:00.000 --> 00:01.000\n"
            "<v Ana><script>alert(1)</script>real words\n"
        )
        self.assertEqual(len(cues), 1)
        self.assertNotIn("<", cues[0].text)
        self.assertEqual(cues[0].speaker, "Ana")
        self.assertIn("real words", cues[0].text)

    def test_search_injection_is_literal_words_only(self):
        cues = [Cue(0, 1, "hello world"), Cue(2, 3, "coracao aberto")]
        self.assertEqual(search(cues, ".*"), [])
        self.assertEqual(search(cues, "(zz+)+$"), [])
        self.assertEqual(search(cues, "'; DROP TABLE cues; --"), [])
        self.assertEqual(search(cues, ""), [])
        self.assertEqual(search(cues, "!!!"), [])
        self.assertEqual(len(search(cues, "CORACAO")), 1)  # accent fold
        with self.assertRaises(ValueError):
            search(cues, None)

    def test_malformed_timestamps_never_guessed(self):
        for text in (
            "WEBVTT\n\n00:00:60.000 --> 00:01:00.000\nx\n",   # seconds 60
            "WEBVTT\n\n00:60:00.000 --> 01:00:00.000\nx\n",   # minutes 60
            "WEBVTT\n\n00:02.000 --> 00:01.000\nx\n",          # end < start
            "WEBVTT\n\n-00:01.000 --> 00:02.000\nx\n",
            "WEBVTTX\n\n00:00.000 --> 00:01.000\nx\n",
            "1\n00:00:01.000 --> 00:00:02.000\nx\n",           # SRT needs comma
        ):
            with self.subTest(text=text[:40]):
                with self.assertRaises(ValueError):
                    (parse_vtt if text.startswith("WEBVTT") else parse_srt)(text)

    def test_cue_at_overlap_and_boundary_rules(self):
        cues = [Cue(0, 100, "long"), Cue(10, 11, "short"), Cue(20, 21, "s2")]
        self.assertEqual(cue_at(cues, 10.5).text, "short")
        self.assertEqual(cue_at(cues, 11).text, "long")   # earlier still covers
        self.assertEqual(cue_at(cues, 50).text, "long")
        self.assertIsNone(cue_at(cues, 100))
        self.assertIsNone(cue_at(cues, math.inf))
        self.assertIsNone(cue_at(cues, math.nan))
        self.assertIsNone(cue_at(cues, -1))
        with self.assertRaises(ValueError):
            cue_at(cues, True)

    def test_format_timestamp_rejects_bad_and_never_rounds_up(self):
        self.assertEqual(format_timestamp(65.9), "1:05")
        self.assertEqual(format_timestamp(3661), "1:01:01")
        for bad in (-1, math.nan, math.inf, True, "60"):
            with self.assertRaises(ValueError):
                format_timestamp(bad)

    def test_no_redos_on_crafted_markup_floods(self):
        floods = [
            "<v." + "a" * 200_000,
            "<" + "a" * 200_000,
            "{\\" + "a" * 200_000,
            "&amp;" * 50_000,
            "<v " + "a " * 100_000,
        ]
        for flood in floods:
            with self.subTest(flood=flood[:10]):
                start = time.monotonic()
                try:
                    parse_vtt(f"WEBVTT\n\n00:00.000 --> 00:01.000\n{flood}\n")
                except ValueError:
                    pass  # a size cap rejecting the flood is also secure
                self.assertLess(time.monotonic() - start, 2.0)

    def test_huge_transcript_parses_and_searches_linearly(self):
        lines = ["WEBVTT", ""]
        for i in range(20_000):
            start_s, end_s = i * 3, i * 3 + 2
            fmt = lambda s: f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}.000"
            lines += [f"{fmt(start_s)} --> {fmt(end_s)}",
                      f"palavra numero {i} do capitulo", ""]
        start = time.monotonic()
        cues = parse_vtt("\n".join(lines))
        self.assertEqual(len(cues), 20_000)
        self.assertEqual(len(search(cues, "palavra capitulo")), 20_000)
        self.assertEqual(search(cues, "inexistente"), [])
        self.assertLess(time.monotonic() - start, 10.0)

    def test_combining_mark_flood_search_stays_fast(self):
        try:
            cues = [Cue(0, 1, "a" + "\u0301" * 200_000 + " coracao")]
        except ValueError:
            return  # a cue-size cap rejecting the flood is also secure
        start = time.monotonic()
        self.assertEqual(len(search(cues, "coracao")), 1)
        self.assertLess(time.monotonic() - start, 2.0)


if __name__ == "__main__":
    unittest.main()
