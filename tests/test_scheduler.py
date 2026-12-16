"""Tests for cypheraudio.scheduler (play-while-downloading, slice 7)."""

import json
import tempfile
import unittest
from pathlib import Path

from cypheraudio.scheduler import (
    BandwidthEstimator,
    ResumableDownloader,
    priority_order,
)


class PriorityOrderTests(unittest.TestCase):
    def test_current_from_position_then_following_then_earlier_then_head(self):
        chapters = [["a1", "a2"], ["b1", "b2", "b3", "b4"], ["c1", "c2"]]
        # Halfway through chapter 1 (4 chunks) -> start at index 2.
        self.assertEqual(
            priority_order(chapters, set(), current_chapter=1, position_fraction=0.5),
            ["b3", "b4", "c1", "c2", "a1", "a2", "b1", "b2"],
        )

    def test_from_start_of_first_chapter_is_plain_order(self):
        chapters = [["a1", "a2"], ["b1"]]
        self.assertEqual(priority_order(chapters, set()), ["a1", "a2", "b1"])

    def test_last_chapter_wraps_to_earlier_chapters(self):
        chapters = [["a1"], ["b1", "b2"]]
        self.assertEqual(
            priority_order(chapters, set(), current_chapter=1, position_fraction=0.5),
            ["b2", "a1", "b1"],
        )

    def test_finished_current_chapter_head_comes_last(self):
        chapters = [["a1", "a2"], ["b1"]]
        self.assertEqual(
            priority_order(chapters, set(), current_chapter=0, position_fraction=1.0),
            ["b1", "a1", "a2"],
        )

    def test_position_rounds_down_to_chunk_start(self):
        chapters = [["a1", "a2", "a3", "a4"]]
        # 0.26 * 4 = 1.04 -> start at index 1.
        self.assertEqual(
            priority_order(chapters, set(), position_fraction=0.26),
            ["a2", "a3", "a4", "a1"],
        )
        # Just before the end still starts at the last chunk.
        self.assertEqual(
            priority_order(chapters, set(), position_fraction=0.99),
            ["a4", "a1", "a2", "a3"],
        )

    def test_have_chunks_are_omitted(self):
        chapters = [["a1", "a2"], ["b1", "b2"]]
        self.assertEqual(
            priority_order(chapters, {"a2", "b1"}, current_chapter=1),
            ["b2", "a1"],
        )
        self.assertEqual(priority_order(chapters, {"a1", "a2", "b1", "b2"}), [])

    def test_duplicates_keep_first_highest_priority_position(self):
        # "x" is in the current chapter tail, a later chapter, and the head.
        chapters = [["x", "a2"], ["b1", "x"], ["x", "c2"]]
        self.assertEqual(
            priority_order(chapters, set(), current_chapter=1, position_fraction=0.5),
            ["x", "c2", "a2", "b1"],
        )

    def test_empty_chapters_and_empty_work(self):
        self.assertEqual(priority_order([], set()), [])
        self.assertEqual(priority_order([[], ["b1"], []], set(), current_chapter=1), ["b1"])
        self.assertEqual(priority_order([[]], set(), position_fraction=0.5), [])

    def test_validation(self):
        chapters = [["a1"], ["b1"]]
        for kwargs in (
            {"current_chapter": -1},
            {"current_chapter": 2},
            {"current_chapter": 1.5},
            {"current_chapter": True},
            {"position_fraction": -0.01},
            {"position_fraction": 1.01},
            {"position_fraction": float("nan")},
            {"position_fraction": float("inf")},
            {"position_fraction": "half"},
        ):
            with self.assertRaises(ValueError, msg=str(kwargs)):
                priority_order(chapters, set(), **kwargs)
        with self.assertRaises(ValueError):
            priority_order([], set(), current_chapter=1)
        with self.assertRaises(ValueError):
            priority_order([["a1", ""]], set())
        with self.assertRaises(ValueError):
            priority_order([["a1"]], {"a1", 7})


class BandwidthEstimatorTests(unittest.TestCase):
    def test_no_samples_no_estimate_and_never_sustainable(self):
        estimator = BandwidthEstimator()
        self.assertIsNone(estimator.kbps())
        self.assertFalse(estimator.can_sustain(64))
        self.assertFalse(estimator.can_sustain(64, buffer_seconds=3600))

    def test_first_sample_sets_estimate(self):
        estimator = BandwidthEstimator()
        estimator.add_sample(1000, 1.0)  # 1000*8/1/1000 = 8 kbps
        self.assertAlmostEqual(estimator.kbps(), 8.0)

    def test_ema_math_oracle(self):
        estimator = BandwidthEstimator()
        estimator.add_sample(1000, 1.0)  # 8 kbps
        estimator.add_sample(3000, 1.0)  # 24 kbps -> 0.3*24 + 0.7*8 = 12.8
        self.assertAlmostEqual(estimator.kbps(), 12.8)
        estimator.add_sample(500, 2.0)  # 2 kbps -> 0.3*2 + 0.7*12.8 = 9.56
        self.assertAlmostEqual(estimator.kbps(), 9.56)

    def test_zero_byte_sample_counts_as_stall(self):
        estimator = BandwidthEstimator()
        estimator.add_sample(1000, 1.0)  # 8 kbps
        estimator.add_sample(0, 1.0)  # 0 kbps -> 0.7*8 = 5.6
        self.assertAlmostEqual(estimator.kbps(), 5.6)

    def _estimator_at_kbps(self, kbps):
        # kbps over 2 seconds needs kbps*1000*2/8 bytes.
        estimator = BandwidthEstimator()
        estimator.add_sample(kbps * 250, 2.0)
        self.assertAlmostEqual(estimator.kbps(), kbps)
        return estimator

    def test_can_sustain_headroom_rule(self):
        # 12.5 kbps is exactly 1.25x a 10 kbps bitrate: sustainable bare.
        self.assertTrue(self._estimator_at_kbps(12.5).can_sustain(10))
        # Exactly matching the bitrate, with no buffer, is not enough.
        self.assertFalse(self._estimator_at_kbps(10).can_sustain(10))
        self.assertFalse(self._estimator_at_kbps(12).can_sustain(10))

    def test_can_sustain_buffer_covers_deficit_for_sixty_seconds(self):
        # Documented rule: buffer >= 60 * (1 - kbps / (1.25 * bitrate)).
        # kbps == bitrate == 10 -> needs 60 * (1 - 10/12.5) = 12 seconds.
        estimator = self._estimator_at_kbps(10)
        self.assertTrue(estimator.can_sustain(10, buffer_seconds=12))
        self.assertFalse(estimator.can_sustain(10, buffer_seconds=11.9))
        # Half the bitrate: 60 * (1 - 5/12.5) = 36 seconds of buffer.
        slow = self._estimator_at_kbps(5)
        self.assertTrue(slow.can_sustain(10, buffer_seconds=36))
        self.assertFalse(slow.can_sustain(10, buffer_seconds=35))
        # A stalled link needs the full 60-second horizon buffered.
        stalled = self._estimator_at_kbps(0)
        self.assertTrue(stalled.can_sustain(10, buffer_seconds=60))
        self.assertFalse(stalled.can_sustain(10, buffer_seconds=59))

    def test_validation(self):
        estimator = BandwidthEstimator()
        for args in ((-1, 1.0), (100, 0), (100, -1.0), (float("nan"), 1.0)):
            with self.assertRaises(ValueError, msg=str(args)):
                estimator.add_sample(*args)
        estimator.add_sample(1000, 1.0)
        for args in ((0,), (-10,), (10, -1), (float("inf"),)):
            with self.assertRaises(ValueError, msg=str(args)):
                estimator.can_sustain(*args)


class FakeStore:
    """Store double: put_verified rejects data that is not the real chunk."""

    def __init__(self, expected):
        self.expected = dict(expected)
        self.stored = {}

    def has(self, chunk_hash):
        return chunk_hash in self.stored

    def put_verified(self, chunk_hash, data):
        if self.expected.get(chunk_hash) != data:
            raise ValueError("chunk data does not match its hash")
        self.stored[chunk_hash] = data


class ResumableDownloaderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state_path = Path(self.tmp.name) / "nested" / "state.json"
        self.expected = {"a": b"aaa", "b": b"bbb", "c": b"ccc"}
        self.store = FakeStore(self.expected)

    def make(self, fetch_fn, store=None):
        return ResumableDownloader(self.state_path, fetch_fn, store or self.store)

    def good_fetch(self, chunk_hash):
        return self.expected[chunk_hash]

    def read_state(self):
        return json.loads(self.state_path.read_text(encoding="utf-8"))

    def test_enqueue_download_and_progress(self):
        downloader = self.make(self.good_fetch)
        downloader.enqueue(["a", "b", "a", "c"])
        self.assertEqual(downloader.pending(), ["a", "b", "c"])
        self.assertEqual(
            downloader.progress(),
            {"total": 3, "done": 0, "pending": 3, "failed": 0},
        )
        self.assertEqual(downloader.download_next(), "a")
        self.assertEqual(downloader.download_next(), "b")
        self.assertEqual(downloader.pending(), ["c"])
        self.assertEqual(
            downloader.progress(),
            {"total": 3, "done": 2, "pending": 1, "failed": 0},
        )
        self.assertEqual(downloader.download_next(), "c")
        self.assertIsNone(downloader.download_next())
        # Re-enqueueing finished work is a no-op.
        downloader.enqueue(["a", "b", "c"])
        self.assertEqual(downloader.progress()["total"], 3)

    def test_pending_returns_a_copy(self):
        downloader = self.make(self.good_fetch)
        downloader.enqueue(["a", "b"])
        downloader.pending().append("zzz")
        self.assertEqual(downloader.pending(), ["a", "b"])

    def test_already_in_store_counts_done_without_fetch(self):
        self.store.stored["a"] = b"aaa"
        fetched = []

        def fetch(chunk_hash):
            fetched.append(chunk_hash)
            return self.expected[chunk_hash]

        downloader = self.make(fetch)
        downloader.enqueue(["a", "b"])
        self.assertEqual(downloader.pending(), ["b"])
        self.assertEqual(downloader.progress()["done"], 1)
        self.assertEqual(downloader.download_next(), "b")
        self.assertEqual(fetched, ["b"])

    def test_resume_after_simulated_crash(self):
        attempts = {"b": 0}

        def flaky_fetch(chunk_hash):
            if chunk_hash == "b":
                attempts["b"] += 1
                if attempts["b"] == 1:
                    raise OSError("peer went offline")
            return self.expected[chunk_hash]

        downloader = self.make(flaky_fetch)
        downloader.enqueue(["a", "b", "c"])
        self.assertEqual(downloader.download_next(), "a")
        self.assertIsNone(downloader.download_next())  # b fails, rotates
        self.assertEqual(downloader.pending(), ["c", "b"])

        # Simulated crash: a brand-new instance on the same state path.
        resumed = self.make(flaky_fetch)
        self.assertEqual(resumed.pending(), ["c", "b"])
        self.assertEqual(
            resumed.progress(),
            {"total": 3, "done": 1, "pending": 2, "failed": 0},
        )
        self.assertEqual(self.read_state()["attempts"], {"b": 1})
        self.assertEqual(resumed.download_next(), "c")
        self.assertEqual(resumed.download_next(), "b")
        self.assertEqual(resumed.progress()["done"], 3)
        # State file is valid JSON and no temporary files are left behind.
        self.assertEqual(self.read_state()["pending"], [])
        self.assertEqual(list(self.state_path.parent.glob("*.tmp")), [])

    def test_corrupt_fetch_is_rejected_and_retried(self):
        served = {"a": 0}

        def corrupt_once(chunk_hash):
            if chunk_hash == "a":
                served["a"] += 1
                if served["a"] == 1:
                    return b"tampered bytes"
            return self.expected[chunk_hash]

        downloader = self.make(corrupt_once)
        downloader.enqueue(["a", "b"])
        self.assertIsNone(downloader.download_next())  # verification rejects
        self.assertFalse(self.store.has("a"))
        self.assertEqual(downloader.pending(), ["b", "a"])  # rotated, not stuck
        self.assertEqual(downloader.download_next(), "b")
        self.assertEqual(downloader.download_next(), "a")  # retry succeeds
        self.assertTrue(self.store.has("a"))
        self.assertEqual(
            downloader.progress(),
            {"total": 2, "done": 2, "pending": 0, "failed": 0},
        )

    def test_permanently_failing_hash_marked_failed_without_blocking(self):
        def fetch(chunk_hash):
            if chunk_hash == "a":
                raise OSError("no route to peer")
            return self.expected[chunk_hash]

        downloader = self.make(fetch)
        downloader.enqueue(["a", "b"])
        self.assertIsNone(downloader.download_next())  # a: attempt 1, rotates
        self.assertEqual(downloader.download_next(), "b")  # b not blocked
        self.assertIsNone(downloader.download_next())  # a: attempt 2
        self.assertEqual(downloader.pending(), ["a"])
        self.assertIsNone(downloader.download_next())  # a: attempt 3 -> failed
        self.assertEqual(downloader.pending(), [])
        self.assertEqual(
            downloader.progress(),
            {"total": 2, "done": 1, "pending": 0, "failed": 1},
        )
        self.assertIsNone(downloader.download_next())
        state = self.read_state()
        self.assertEqual(state["failed"], ["a"])
        self.assertEqual(state["attempts"], {"a": 3})

        # The failure survives a restart, and explicit re-enqueue retries it.
        resumed = self.make(self.good_fetch)
        self.assertEqual(resumed.progress()["failed"], 1)
        resumed.enqueue(["a"])
        self.assertEqual(resumed.pending(), ["a"])
        self.assertEqual(resumed.download_next(), "a")
        self.assertEqual(resumed.progress()["failed"], 0)

    def test_non_bytes_fetch_counts_as_failed_attempt(self):
        downloader = self.make(lambda chunk_hash: "not bytes")
        downloader.enqueue(["a"])
        self.assertIsNone(downloader.download_next())
        self.assertEqual(self.read_state()["attempts"], {"a": 1})

    def test_corrupt_state_file_is_not_silently_discarded(self):
        self.state_path.parent.mkdir(parents=True)
        self.state_path.write_text("{not json", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.make(self.good_fetch)

    def test_validation(self):
        downloader = self.make(self.good_fetch)
        with self.assertRaises(ValueError):
            downloader.enqueue("abc")  # one hash, not an iterable of hashes
        with self.assertRaises(ValueError):
            downloader.enqueue(["a", ""])
        with self.assertRaises(ValueError):
            ResumableDownloader(self.state_path, None, self.store)
        with self.assertRaises(ValueError):
            ResumableDownloader(self.state_path, self.good_fetch, object())


if __name__ == "__main__":
    unittest.main()
