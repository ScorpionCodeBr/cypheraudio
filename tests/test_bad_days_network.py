"""Bad-days network/offline tests (v1.0 slice 15, emulated).

Everything runs on localhost ephemeral ports with real components wired
together -- a volunteer node (``cypheraudio.node``) serving verified
chunks, ``fetch_chunk`` as the client, ``ResumableDownloader`` driving a
real ``FileChunkStore`` -- because the failures that matter on a cheap
phone are integration failures: the origin disappears, the link drops
mid-chunk, a peer answers only sometimes, and playback must still start
from the chapter the listener is on.

No external network, no sleeps except one bounded hung-origin timeout.
"""

import hashlib
import http.server
import json
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path

from cypheraudio.chunks import FileChunkStore
from cypheraudio.node import NodeStore, fetch_chunk, make_server, node_health
from cypheraudio.scheduler import ResumableDownloader, priority_order


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def make_chunks(*labels: str) -> dict[str, bytes]:
    """Deterministic chunk payloads keyed by their real SHA-256 hash."""
    chunks = {}
    for label in labels:
        data = label.encode() * 64
        chunks[sha(data)] = data
    return chunks


class RunningNode:
    """A volunteer node on an ephemeral localhost port; restartable."""

    def __init__(self, store: NodeStore) -> None:
        self.store = store
        self.server = None
        self.thread = None
        self.base = None

    def start(self) -> str:
        self.server = make_server(self.store, "127.0.0.1", 0)
        self.thread = threading.Thread(
            target=lambda: self.server.serve_forever(poll_interval=0.05), daemon=True
        )
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        return self.base

    def stop(self) -> None:
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.thread.join(timeout=5)
            self.server = None
            self.thread = None


class CountingFetcher:
    """fetch_fn over a real node, with scripted transient failures.

    ``fail_first`` maps a chunk hash to how many initial attempts raise
    ``OSError`` (peer unreachable) before the real fetch is tried.
    ``corrupt_first`` hashes return wrong bytes on their first attempt.
    Every attempt is recorded in ``calls`` in order.
    """

    def __init__(self, node: RunningNode, fail_first=None, corrupt_first=()):
        self.node = node
        self.fail_first = dict(fail_first or {})
        self.corrupt_first = set(corrupt_first)
        self.calls: list[str] = []

    def __call__(self, chunk_hash: str) -> bytes:
        self.calls.append(chunk_hash)
        if self.fail_first.get(chunk_hash, 0) > 0:
            self.fail_first[chunk_hash] -= 1
            raise OSError("peer went offline (emulated)")
        if chunk_hash in self.corrupt_first:
            self.corrupt_first.discard(chunk_hash)
            return b"substituted bytes that do not hash to the chunk"
        return fetch_chunk(self.node.base, chunk_hash, timeout=2)


def drive(downloader: ResumableDownloader, max_steps: int = 100) -> list[str]:
    """Run download_next until the queue empties; return success order."""
    successes = []
    for _ in range(max_steps):
        if not downloader.pending():
            return successes
        result = downloader.download_next()
        if result is not None:
            successes.append(result)
    raise AssertionError(f"queue did not drain in {max_steps} steps")


class BadDaysBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.state_path = root / "download-state.json"
        self.store_root = root / "listener-store"
        self.origin_store = NodeStore(root / "origin-node")
        self.node = RunningNode(self.origin_store)
        self.addCleanup(self.node.stop)

    def seed_origin(self, chunks: dict[str, bytes]) -> None:
        for chunk_hash, data in chunks.items():
            self.origin_store.put_chunk(chunk_hash, data)

    def make_downloader(self, fetch_fn, store=None) -> ResumableDownloader:
        return ResumableDownloader(
            self.state_path, fetch_fn, store or FileChunkStore(self.store_root)
        )

    def assert_store_holds(self, chunks: dict[str, bytes]) -> None:
        store = FileChunkStore(self.store_root)
        for chunk_hash, data in chunks.items():
            self.assertTrue(store.has(chunk_hash), chunk_hash)
            self.assertEqual(store.get(chunk_hash), data)


class OriginOffTests(BadDaysBase):
    def test_fetch_from_stopped_origin_fails_fast_with_oserror(self):
        chunks = make_chunks("chapter one")
        self.seed_origin(chunks)
        base = self.node.start()
        (chunk_hash, data), = chunks.items()
        self.assertEqual(fetch_chunk(base, chunk_hash, timeout=2), data)

        self.node.stop()  # the origin goes away entirely
        started = time.monotonic()
        with self.assertRaises(OSError):
            fetch_chunk(base, chunk_hash, timeout=2)
        with self.assertRaises(OSError):
            node_health(base, timeout=2)
        self.assertLess(time.monotonic() - started, 2.0)

    def test_unreachable_port_fails_fast_not_hangs(self):
        # Reserve then release a port so nothing listens on it.
        probe = socket.socket()
        probe.bind(("127.0.0.1", 0))
        dead_port = probe.getsockname()[1]
        probe.close()

        chunk_hash = sha(b"never served")
        started = time.monotonic()
        with self.assertRaises(OSError):
            fetch_chunk(f"http://127.0.0.1:{dead_port}", chunk_hash, timeout=5)
        # Connection refused is immediate; the 5s timeout is only a bound.
        self.assertLess(time.monotonic() - started, 2.0)

    def test_hung_origin_times_out_within_bound(self):
        # A peer that accepts the connection and then says nothing:
        # the fetch must give up at the timeout, not wait forever.
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        held = []

        def accept_and_hold():
            try:
                conn, _ = listener.accept()
                held.append(conn)
                time.sleep(2)
            except OSError:
                pass

        thread = threading.Thread(target=accept_and_hold, daemon=True)
        thread.start()
        self.addCleanup(listener.close)
        self.addCleanup(lambda: [conn.close() for conn in held])

        started = time.monotonic()
        with self.assertRaises(OSError):
            fetch_chunk(
                f"http://127.0.0.1:{listener.getsockname()[1]}",
                sha(b"hung"),
                timeout=0.3,
            )
        elapsed = time.monotonic() - started
        self.assertGreaterEqual(elapsed, 0.25)
        self.assertLess(elapsed, 2.0)

    def test_origin_off_marks_failed_then_recovers_when_it_returns(self):
        chunks = make_chunks("a", "b", "c")
        self.seed_origin(chunks)
        self.node.start()
        fetcher = CountingFetcher(self.node)
        downloader = self.make_downloader(fetcher)
        downloader.enqueue(chunks)

        self.node.stop()  # offline for the whole first phase
        self.assertEqual(drive(downloader), [])
        self.assertEqual(
            downloader.progress(),
            {"total": 3, "done": 0, "pending": 0, "failed": 3},
        )
        self.assertEqual(FileChunkStore(self.store_root).hashes(), [])

        # The origin returns (new port, same store). Explicitly
        # re-enqueueing failed chunks resets their attempt counts.
        self.node.start()
        resumed = self.make_downloader(CountingFetcher(self.node))
        resumed.enqueue(chunks)
        self.assertEqual(sorted(drive(resumed)), sorted(chunks))
        self.assertEqual(resumed.progress()["failed"], 0)
        self.assert_store_holds(chunks)

    def test_truncated_chunk_body_is_rejected_and_never_stored(self):
        # Connection drops mid-chunk: headers promise the full body,
        # only part of it arrives, then the socket closes.
        chunks = make_chunks("dropped mid-chunk")
        (chunk_hash, data), = chunks.items()

        class TruncatingHandler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data[:10])
                self.connection.close()

        server = http.server.ThreadingHTTPServer(
            ("127.0.0.1", 0), TruncatingHandler
        )
        server.daemon_threads = True
        thread = threading.Thread(
            target=lambda: server.serve_forever(poll_interval=0.05), daemon=True
        )
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_address[1]}"

        with self.assertRaises(ValueError):
            fetch_chunk(base, chunk_hash, timeout=2)

        # Through the downloader this is a clean failed attempt:
        # nothing stored, chunk still queued for another peer/try.
        downloader = self.make_downloader(
            lambda h: fetch_chunk(base, h, timeout=2)
        )
        downloader.enqueue([chunk_hash])
        self.assertIsNone(downloader.download_next())
        self.assertEqual(downloader.pending(), [chunk_hash])
        self.assertFalse(FileChunkStore(self.store_root).has(chunk_hash))


class ResumeTests(BadDaysBase):
    def test_partial_download_resumes_without_refetching_verified(self):
        chunks = make_chunks("c1", "c2", "c3", "c4", "c5")
        self.seed_origin(chunks)
        self.node.start()
        hashes = list(chunks)

        first = self.make_downloader(CountingFetcher(self.node))
        first.enqueue(hashes)
        self.assertEqual(first.download_next(), hashes[0])
        self.assertEqual(first.download_next(), hashes[1])
        # Simulated crash / dead battery: brand-new downloader and
        # store objects over the same on-disk state.
        fetcher = CountingFetcher(self.node)
        resumed = self.make_downloader(fetcher)
        resumed.enqueue(hashes)  # caller re-asks for the whole work
        self.assertEqual(drive(resumed), hashes[2:])
        self.assertEqual(fetcher.calls, hashes[2:])  # verified not refetched
        self.assertEqual(
            resumed.progress(),
            {"total": 5, "done": 5, "pending": 0, "failed": 0},
        )
        self.assert_store_holds(chunks)

    def test_resume_after_origin_dies_mid_queue_and_returns(self):
        chunks = make_chunks("c1", "c2", "c3", "c4")
        self.seed_origin(chunks)
        self.node.start()
        hashes = list(chunks)

        first = self.make_downloader(CountingFetcher(self.node))
        first.enqueue(hashes)
        self.assertEqual(first.download_next(), hashes[0])
        self.assertEqual(first.download_next(), hashes[1])

        self.node.stop()  # link dies with half the work still queued
        self.assertIsNone(first.download_next())
        self.assertEqual(sorted(first.pending()), sorted(hashes[2:]))

        self.node.start()  # a node (maybe another volunteer) is back
        fetcher = CountingFetcher(self.node)
        resumed = self.make_downloader(fetcher)
        self.assertEqual(sorted(drive(resumed)), sorted(hashes[2:]))
        self.assertEqual(sorted(fetcher.calls), sorted(hashes[2:]))
        self.assert_store_holds(chunks)

    def test_chunk_arriving_device_to_device_while_offline_not_refetched(self):
        chunks = make_chunks("shared by a friend", "still missing")
        self.seed_origin(chunks)
        self.node.start()
        hashes = list(chunks)
        fetcher = CountingFetcher(self.node)
        store = FileChunkStore(self.store_root)
        downloader = self.make_downloader(fetcher, store=store)
        downloader.enqueue(hashes)

        # The first chunk arrives device-to-device while queued.
        store.put_verified(hashes[0], chunks[hashes[0]])
        self.node.stop()  # and then the network goes away entirely
        self.assertEqual(downloader.download_next(), hashes[0])
        self.assertEqual(fetcher.calls, [])  # no fetch was needed
        # The genuinely missing chunk fails cleanly, stays queued.
        self.assertIsNone(downloader.download_next())
        self.assertEqual(downloader.pending(), [hashes[1]])


class FlakyFetcherTests(BadDaysBase):
    def test_flaky_fetcher_fails_then_succeeds_for_every_chunk(self):
        chunks = make_chunks("c1", "c2", "c3")
        self.seed_origin(chunks)
        self.node.start()
        fetcher = CountingFetcher(
            self.node, fail_first={h: 1 for h in chunks}
        )
        downloader = self.make_downloader(fetcher)
        downloader.enqueue(chunks)

        self.assertEqual(sorted(drive(downloader)), sorted(chunks))
        for chunk_hash in chunks:
            self.assertEqual(fetcher.calls.count(chunk_hash), 2)
        self.assertEqual(downloader.progress()["failed"], 0)
        self.assert_store_holds(chunks)

    def test_corrupt_bytes_then_good_bytes_stores_only_the_good(self):
        chunks = make_chunks("c1", "c2")
        self.seed_origin(chunks)
        self.node.start()
        fetcher = CountingFetcher(self.node, corrupt_first=set(chunks))
        downloader = self.make_downloader(fetcher)
        downloader.enqueue(chunks)

        self.assertEqual(sorted(drive(downloader)), sorted(chunks))
        self.assert_store_holds(chunks)

    def test_intermittent_failures_lose_and_duplicate_nothing(self):
        chunks = make_chunks("c1", "c2", "c3", "c4", "c5", "c6")
        self.seed_origin(chunks)
        self.node.start()
        # Uneven link: some chunks need two retries, some none. Counts
        # stay below the downloader's give-up ceiling, as a merely bad
        # (not dead) link behaves.
        pattern = [2, 0, 1, 2, 0, 1]
        fetcher = CountingFetcher(
            self.node,
            fail_first=dict(zip(chunks, pattern)),
        )
        downloader = self.make_downloader(fetcher)
        downloader.enqueue(chunks)
        successes = drive(downloader)
        self.assertEqual(sorted(successes), sorted(chunks))
        self.assertEqual(len(successes), len(set(successes)))

        state = json.loads(self.state_path.read_text(encoding="utf-8"))
        tracked = state["pending"] + state["done"] + state["failed"]
        self.assertEqual(sorted(tracked), sorted(chunks))
        self.assertEqual(len(tracked), len(set(tracked)))
        self.assert_store_holds(chunks)


class PriorityUnderFailureTests(BadDaysBase):
    def chapters(self):
        """Three chapters of two chunks each: earlier, current, next."""
        chunks = make_chunks("e1", "e2", "now1", "now2", "n1", "n2")
        hashes = list(chunks)
        return chunks, [hashes[0:2], hashes[2:4], hashes[4:6]]

    def test_current_chapter_completes_first_despite_later_failure(self):
        chunks, chapters = self.chapters()
        self.seed_origin(chunks)
        self.node.start()
        order = priority_order(chapters, have=set(), current_chapter=1)
        self.assertEqual(order[:2], chapters[1])  # current chapter first

        # A following-chapter chunk fails its first attempt.
        fetcher = CountingFetcher(
            self.node, fail_first={chapters[2][0]: 1}
        )
        downloader = self.make_downloader(fetcher)
        downloader.enqueue(order)
        successes = drive(downloader)

        # Playback can start: the current chapter lands before any
        # earlier (already heard) or following chapter chunk succeeds.
        self.assertEqual(successes[:2], chapters[1])
        self.assertEqual(sorted(successes), sorted(chunks))
        self.assert_store_holds(chunks)

    def test_playhead_chunk_failure_keeps_rest_of_current_chapter_next(self):
        chunks, chapters = self.chapters()
        self.seed_origin(chunks)
        self.node.start()
        order = priority_order(chapters, have=set(), current_chapter=1)

        # The very chunk at the playhead fails once (transient drop).
        fetcher = CountingFetcher(
            self.node, fail_first={chapters[1][0]: 1}
        )
        downloader = self.make_downloader(fetcher)
        downloader.enqueue(order)
        successes = drive(downloader)

        # The next attempts stay inside the current chapter instead of
        # wandering off to earlier/following chapters.
        self.assertEqual(fetcher.calls[0], chapters[1][0])
        self.assertEqual(fetcher.calls[1], chapters[1][1])
        self.assertEqual(sorted(successes), sorted(chunks))
        self.assert_store_holds(chunks)

    def test_recomputed_priority_after_partial_failure_stays_on_current(self):
        chunks, chapters = self.chapters()
        self.seed_origin(chunks)
        self.node.start()
        order = priority_order(chapters, have=set(), current_chapter=1)
        fetcher = CountingFetcher(
            self.node, fail_first={chapters[1][0]: 1}
        )
        downloader = self.make_downloader(fetcher)
        downloader.enqueue(order)
        downloader.download_next()  # playhead chunk fails
        downloader.download_next()  # second current chunk lands

        have = set(FileChunkStore(self.store_root).hashes())
        recomputed = priority_order(chapters, have=have, current_chapter=1)
        # A caller re-planning after the failure is told to fetch the
        # missing current-chapter chunk before anything else.
        self.assertEqual(recomputed[0], chapters[1][0])
        self.assertNotIn(chapters[1][1], recomputed)


if __name__ == "__main__":
    unittest.main()
