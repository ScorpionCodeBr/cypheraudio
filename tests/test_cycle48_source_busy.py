"""A source that asked for a pause is not "nobody is on" (cycle 48).

Reproduced on the real node server by the cycle-47 hidden clients:
240 requests a minute per address, 256 KiB blocks, 4 MiB/s pacing,
so a work past ~60 MiB from one peer meets 429 on request 241 --
and the old client threw the source away and told the person no
device was serving the work, about a device that was on, healthy
and serving.  Retrying at once met the same 429 and the same false
sentence; a long audiobook needed about nine unexplained manual
tries.

The rule now: 429/503 (except a shelf switched off) means "busy,
wait", never absence.  The client waits cancellably -- the
server's Retry-After when it is a sane number, its own doubling
backoff otherwise -- then asks the same source again, only for
what is still missing.  Every wait is clamped, waits per block and
total waiting per block are capped, optional words never wait, and
the card says what is happening in the person's language.  The
anti-abuse cap itself never moves: the server only adds an honest
Retry-After to the refusal it already sent.

Only the wire is stubbed in the download tests (labelled synthetic
peers, no live network claimed); the server and HTTP-client tests
speak to real local servers.  Waits run at test scale through the
module constants, and request counts are observed, never formulas.
"""

import http.client
import http.server
import io
import tempfile
import threading
import time
import unittest
import urllib.error
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

from cypheraudio import network as net
from cypheraudio.network import NetworkError
from tests.test_attempt_sources_20261218 import (
    World, audio, make_service, make_work, serving, vtt, wired,
    words_of)

APP = ((Path(__file__).parent.parent / "site" / "app.js").read_text(
    encoding="utf-8") + "\n"
    + (Path(__file__).parent.parent / "site" / "net.js").read_text(
    encoding="utf-8"))  # cycle 81: app.js + net.js, in load order


@contextmanager
def test_scale(**overrides):
    """Waits in centiseconds, same shape and caps as production."""
    values = {"SOURCE_BUSY_MIN_WAIT_SECONDS": 0.05,
              "SOURCE_BUSY_BACKOFF_SECONDS": 0.05,
              "SOURCE_BUSY_MAX_WAIT_SECONDS": 0.2,
              "SOURCE_BUSY_TOTAL_SECONDS": 5.0,
              "SOURCE_BUSY_MAX_WAITS": 8}
    values.update(overrides)
    with mock.patch.multiple(net, create=True, **values):
        yield


def http_error(status, retry_after=None, body=b'{"error":"busy"}'):
    """What the real direct fetcher raises: HTTPError with headers."""
    headers = {}
    if retry_after is not None:
        headers["Retry-After"] = retry_after
    return urllib.error.HTTPError(
        "http://peer.test/chunks/x", status, "refused", headers,
        io.BytesIO(body))


def relay_error(status, retry_after=None, body=b'{"error":"relay busy"}'):
    kind = getattr(net, "_HttpStatusError", None)
    if kind is None:  # the old client lost everything but the words
        return OSError(f"HTTP {status}")
    return kind(status, retry_after, body)


def busy_then_serving(refusals, make_error):
    """Refuse the first ``refusals`` asks per block, then serve."""
    seen = {}

    def handler(world, chunk_hash):
        seen[chunk_hash] = seen.get(chunk_hash, 0) + 1
        if seen[chunk_hash] <= refusals:
            raise make_error()
        return world.blobs[chunk_hash]

    return handler


class SourceBusyDownloadTest(unittest.TestCase):
    def test_429_mid_work_waits_and_finishes_the_same_source(self):
        # The central case at test scale: blocks arrive, the peer
        # asks for a pause, the download continues by itself and
        # never re-asks a verified block.
        with tempfile.TemporaryDirectory() as data, test_scale():
            service = make_service(data)
            manifest, blobs, labels = make_work(
                service, "Longa", [440, 550, 660], [None] * 3)
            state = {"asks": 0}

            def peer(world, chunk_hash):
                state["asks"] += 1
                if state["asks"] == 3:  # the cap, mid-work
                    raise http_error(429, "60",
                                     b'{"error":"too many requests"}')
                return world.blobs[chunk_hash]

            world = World(blobs, labels).add("peer", peer)
            started = time.monotonic()
            with wired(service, world, ["peer"]):
                result = service.download_work(manifest.work_id)
            elapsed = time.monotonic() - started
            self.assertTrue(service.work_complete(manifest.work_id))
            self.assertEqual(result["chunks"], 3)
            # 3 blocks + the one refused ask, nothing re-asked.
            self.assertEqual(len(world.calls), 4, world.described())
            # It really waited (60 s clamped to the 0.2 s test cap),
            # and it did not wait the minute the header named.
            self.assertGreaterEqual(elapsed, 0.2)
            self.assertLess(elapsed, 5)

    def test_429_forever_stops_at_the_cap_and_says_busy(self):
        with tempfile.TemporaryDirectory() as data, \
                test_scale(SOURCE_BUSY_MAX_WAITS=3):
            service = make_service(data)
            manifest, blobs, labels = make_work(
                service, "Ocupada", [440], [None])
            world = World(blobs, labels).add(
                "peer", lambda w, c: (_ for _ in ()).throw(
                    http_error(429, "60")))
            started = time.monotonic()
            with wired(service, world, ["peer"]):
                with self.assertRaises(NetworkError) as caught:
                    service.download_work(manifest.work_id)
            elapsed = time.monotonic() - started
            exc = caught.exception
            self.assertEqual(exc.code, "download_source_busy")
            self.assertNotIn("Nenhum aparelho", str(exc))
            self.assertIn("esperar", str(exc))
            # First ask + one per allowed wait: never a hammer.
            self.assertEqual(len(world.calls), 4, world.described())
            self.assertLess(elapsed, 5)
            state = service._downloads[manifest.work_id]
            self.assertEqual(state["error_code"],
                             "download_source_busy")
            self.assertFalse(state.get("source_waiting"))

    def test_total_wait_cap_refuses_a_wait_it_cannot_finish(self):
        with tempfile.TemporaryDirectory() as data, test_scale(
                SOURCE_BUSY_TOTAL_SECONDS=0.1,
                SOURCE_BUSY_MAX_WAIT_SECONDS=30.0):
            service = make_service(data)
            manifest, blobs, labels = make_work(
                service, "Sem tempo", [440], [None])
            world = World(blobs, labels).add(
                "peer", lambda w, c: (_ for _ in ()).throw(
                    http_error(429, "60")))
            started = time.monotonic()
            with wired(service, world, ["peer"]):
                with self.assertRaises(NetworkError) as caught:
                    service.download_work(manifest.work_id)
            # One ask, no doomed wait, honest busy ending.
            self.assertEqual(len(world.calls), 1)
            self.assertEqual(caught.exception.code,
                             "download_source_busy")
            self.assertLess(time.monotonic() - started, 3)

    def test_automatic_download_waits_once_per_block(self):
        # Inside a sync round: one pause, then the next round
        # resumes -- never eight minutes of hostage round.
        with tempfile.TemporaryDirectory() as data, test_scale():
            service = make_service(data)
            manifest, blobs, labels = make_work(
                service, "Automática", [440], [None])
            world = World(blobs, labels).add(
                "peer", lambda w, c: (_ for _ in ()).throw(
                    http_error(429, "60")))
            with wired(service, world, ["peer"]):
                with self.assertRaises(NetworkError) as caught:
                    service.download_work(manifest.work_id,
                                          _automatic=True)
            self.assertEqual(len(world.calls), 2, world.described())
            self.assertEqual(caught.exception.code,
                             "download_source_busy")

    def test_absence_still_says_nobody_and_never_waits(self):
        with tempfile.TemporaryDirectory() as data, test_scale():
            service = make_service(data)
            manifest, blobs, labels = make_work(
                service, "Ausente", [440], [None])
            world = World(blobs, labels)
            world.add("gone", lambda w, c: (_ for _ in ()).throw(
                http_error(404, body=b'{"error":"not found"}')))
            world.add("off", lambda w, c: (_ for _ in ()).throw(
                http_error(503, body=b'{"error":"network off"}')))
            with wired(service, world, ["gone", "off"]):
                with self.assertRaises(NetworkError) as caught:
                    service.download_work(manifest.work_id)
            self.assertIn("Nenhum aparelho", str(caught.exception))
            self.assertEqual(len(world.calls), 2, world.described())

    def test_503_busy_without_a_header_backs_off_and_recovers(self):
        with tempfile.TemporaryDirectory() as data, test_scale():
            service = make_service(data)
            manifest, blobs, labels = make_work(
                service, "Ocupado", [440], [None])
            world = World(blobs, labels).add(
                "peer", busy_then_serving(
                    2, lambda: http_error(503)))
            started = time.monotonic()
            with wired(service, world, ["peer"]):
                service.download_work(manifest.work_id)
            self.assertTrue(service.work_complete(manifest.work_id))
            self.assertEqual(len(world.calls), 3, world.described())
            # Doubling backoff at test scale: 0.05 + 0.10 at least.
            self.assertGreaterEqual(time.monotonic() - started, 0.15)

    def test_a_free_source_is_never_held_by_a_busy_one(self):
        with tempfile.TemporaryDirectory() as data, test_scale(
                SOURCE_BUSY_MAX_WAIT_SECONDS=30.0):
            service = make_service(data)
            manifest, blobs, labels = make_work(
                service, "Duas fontes", [440], [None])
            world = World(blobs, labels)
            world.add("busy", lambda w, c: (_ for _ in ()).throw(
                http_error(429, "60")))
            world.add("free", serving())
            started = time.monotonic()
            with wired(service, world, ["busy", "free"]):
                service.download_work(manifest.work_id)
            self.assertTrue(service.work_complete(manifest.work_id))
            self.assertLess(time.monotonic() - started, 3)

    def test_relay_429_waits_the_same_way(self):
        with tempfile.TemporaryDirectory() as data, test_scale():
            service = make_service(data)
            manifest, blobs, labels = make_work(
                service, "Via ponto", [440], [None])
            world = World(blobs, labels).add(
                "relay", busy_then_serving(
                    1, lambda: relay_error(429, "60")))
            with wired(service, world, [], ["relay"]):
                service.download_work(manifest.work_id)
            self.assertTrue(service.work_complete(manifest.work_id))
            self.assertEqual(len(world.calls), 2, world.described())

    def test_optional_words_never_wait_out_a_pause(self):
        with tempfile.TemporaryDirectory() as data, test_scale(
                SOURCE_BUSY_MAX_WAIT_SECONDS=30.0):
            service = make_service(data)
            manifest, blobs, labels = make_work(
                service, "Palavras", [440], [vtt("uma")])

            def peer(world, chunk_hash):
                if chunk_hash == words_of(manifest, 0):
                    raise http_error(429, "60")
                return world.blobs[chunk_hash]

            world = World(blobs, labels).add("peer", peer)
            started = time.monotonic()
            with wired(service, world, ["peer"]):
                service.download_work(manifest.work_id)
            self.assertTrue(service.work_complete(manifest.work_id))
            self.assertLess(time.monotonic() - started, 3)
            # Asked once when the chapter closed, once in the
            # closing sweep -- the sweeps that already existed.
            self.assertEqual(
                len(world.sources_for(words_of(manifest, 0))), 2)

    def test_cancel_during_the_wait_stops_at_once(self):
        with tempfile.TemporaryDirectory() as data, test_scale(
                SOURCE_BUSY_MAX_WAIT_SECONDS=60.0,
                SOURCE_BUSY_TOTAL_SECONDS=480.0):
            service = make_service(data)
            manifest, blobs, labels = make_work(
                service, "Cancelada", [440, 550], [None, None])
            state = {"asks": 0}

            def peer(world, chunk_hash):
                state["asks"] += 1
                if state["asks"] > 1:
                    raise http_error(429, "60")
                return world.blobs[chunk_hash]

            world = World(blobs, labels).add("peer", peer)
            outcome = {}

            def run():
                with wired(service, world, ["peer"]):
                    outcome["result"] = service.download_work(
                        manifest.work_id)

            thread = threading.Thread(target=run)
            thread.start()
            deadline = time.monotonic() + 10
            waiting = False
            while time.monotonic() < deadline:
                with service._lock:
                    dl = dict(service._downloads.get(
                        manifest.work_id) or {})
                if dl.get("source_waiting"):
                    waiting = True
                    break
                time.sleep(0.01)
            self.assertTrue(waiting, "the card never said it waits")
            started = time.monotonic()
            service.cancel_download(manifest.work_id)
            thread.join(10)
            self.assertFalse(thread.is_alive())
            self.assertLess(time.monotonic() - started, 3)
            self.assertTrue(outcome["result"]["cancelled"])
            # The verified first block stays; no error line.
            self.assertTrue(
                service.store.has_chunk(audio(manifest, 0)))
            dl = service._downloads[manifest.work_id]
            self.assertIsNone(dl["error"])
            self.assertFalse(dl.get("source_waiting"))

    def test_manifest_429_is_not_absence_either(self):
        with tempfile.TemporaryDirectory() as data, test_scale():
            service = make_service(data)
            manifest, blobs, labels = make_work(
                service, "Manifesto", [440], [None])
            # The manifest must travel: take the local copy away.
            (service.root / "node" / "manifests"
             / f"{manifest.work_id}.json").unlink()
            service.own_work_ids.discard(manifest.work_id)
            asks = {"n": 0}

            def fetch_manifest(address, work_id, timeout=None):
                asks["n"] += 1
                if asks["n"] == 1:
                    raise http_error(429, "60")
                return manifest.to_dict()

            world = World(blobs, labels).add("peer", serving())
            with wired(service, world, ["peer"]), mock.patch.object(
                    net, "fetch_manifest", fetch_manifest):
                service.download_work(manifest.work_id)
            self.assertTrue(service.work_complete(manifest.work_id))
            self.assertEqual(asks["n"], 2)


class BusyDelayTest(unittest.TestCase):
    """Hostile headers: the wait is always ours to bound."""

    def delay(self, exc, seen=0):
        return net._busy_delay(exc, seen)

    def test_retry_after_table(self):
        with test_scale(SOURCE_BUSY_MIN_WAIT_SECONDS=1.0,
                        SOURCE_BUSY_BACKOFF_SECONDS=5.0,
                        SOURCE_BUSY_MAX_WAIT_SECONDS=90.0):
            self.assertEqual(self.delay(http_error(429, "47")), 47)
            self.assertEqual(self.delay(http_error(429, "0")), 1.0)
            # Giant, negative, garbage, a date (whose clock we do
            # not trust), absurd digit counts: clamped or our own
            # backoff, never the stranger's number.
            self.assertEqual(
                self.delay(http_error(429, "9999999999")), 90.0)
            for raw in ("-5", "logo", "Fri, 18 Dec 2026 20:00:00 GMT",
                        "9" * 5000, "1.5", "", None):
                self.assertEqual(self.delay(http_error(429, raw)), 5.0,
                                 raw)
            self.assertEqual(self.delay(http_error(503), 1), 10.0)
            self.assertEqual(self.delay(http_error(503), 9), 90.0)
            self.assertIsNone(self.delay(http_error(404)))
            self.assertIsNone(self.delay(http_error(504)))
            self.assertIsNone(self.delay(http_error(
                503, body=b'{"error":"network off"}')))
            self.assertIsNone(self.delay(OSError("connection refused")))
            self.assertIsNone(self.delay(TimeoutError("slow")))


class RealWireTest(unittest.TestCase):
    def test_node_429_names_the_pause_and_keeps_the_cap(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            server = service.make_node_server()
            thread = threading.Thread(target=server.serve_forever,
                                      daemon=True)
            thread.start()
            try:
                # A minute already spent ten seconds ago.
                service._rate["127.0.0.1"] = (
                    [time.monotonic() - 10]
                    * net.SERVE_RATE_PER_MINUTE)
                for _ in range(2):  # the cap never softens
                    conn = http.client.HTTPConnection(
                        "127.0.0.1", server.server_address[1],
                        timeout=5)
                    conn.request("GET", "/health")
                    response = conn.getresponse()
                    response.read()
                    self.assertEqual(response.status, 429)
                    pause = int(response.getheader("Retry-After"))
                    self.assertTrue(45 <= pause <= 52, pause)
                    conn.close()
            finally:
                server.shutdown()
                server.server_close()

    def test_http_client_keeps_status_pause_and_words(self):
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                body = b'{"error":"relay busy"}'
                self.send_response(503)
                self.send_header("Retry-After", "7")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever,
                         daemon=True).start()
        try:
            with self.assertRaises(OSError) as caught:
                net._http_get(
                    f"http://127.0.0.1:{server.server_address[1]}",
                    "/relay/fetch/x/chunks/y", cap=1024, timeout=5)
            exc = caught.exception
            self.assertEqual(str(exc), "HTTP 503")  # old words kept
            self.assertEqual(exc.status, 503)
            self.assertEqual(exc.retry_after, "7")
            self.assertIn(b"relay busy", exc.body)
        finally:
            server.shutdown()
            server.server_close()


class CardWordsTest(unittest.TestCase):
    def test_waiting_and_busy_are_said_in_both_languages(self):
        self.assertEqual(APP.count("redeSourceWaiting:"), 2)
        self.assertEqual(APP.count("redeDownloadErrBusy:"), 2)
        self.assertIn(
            'download_source_busy: "redeDownloadErrBusy"', APP)
        self.assertIn("pediu uma pausa", APP)
        self.assertIn("continuo sozinho", APP)
        self.assertIn("asked for a short pause", APP)
        # The progress line and its repaint key both know the state.
        self.assertGreaterEqual(APP.count("source_waiting"), 3)


if __name__ == "__main__":
    unittest.main()
