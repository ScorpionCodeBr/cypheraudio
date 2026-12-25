"""Cancelling a network download, for real: backend, card, resume.

Reproduced before the fix against the real service and the real
script: an eight-chunk download slowed to 0.15s per chunk had no
``cancel_download`` at all, ``POST /api/rede/cancelar-download``
answered 404 "Pedido desconhecido.", ``site/app.js`` carried no
cancel button or endpoint, and the download the person wanted to
stop fetched 8 of 8 chunks and pinned the work. The only way out
was switching the whole network off.

The fix is cooperative, never a killed thread: one signal per
download in flight, checked between chunks, between peers, before
writing a chunk that just arrived, and before materializing. The
one request already in flight finishes or times out first -- the
state says "cancelling" until the download really stops, then
"cancelled": not an error, not stuck on "baixando", not a work
faked complete. Verified chunks stay, which is the resume
semantics an interrupted download always had; no tombstone is
written, a complete or pinned work is untouched, another work's
download never notices, and a followed curator's automatic sync
does not undo a manual cancel in the same session (removal and
blocking remain the lasting ways to say no; cancel is "not now").

Chunk counts below come from an instrumented fetcher the service
does not control, so "it stopped fetching" is counted from
outside, never read back from the state being tested. The Node
harness runs the real ``site/app.js`` and taps what a person taps.

360px geometry was measured in real headless Chromium when the fix
was made (window 360, content 345 with the scrollbar, the real
stylesheet and card markup): scrollWidth 345, no horizontal
overflow, the Cancel button 191x52 ending at 222, with the
cancelled line wrapping inside its card.
"""

import hashlib
import io
import json
import math
import shutil
import struct
import subprocess
import tempfile
import threading
import unittest
import wave
from pathlib import Path

from cypheraudio import network as net
from cypheraudio.catalog import CatalogEntry, SignedCatalog
from cypheraudio.manifest import Chapter, WorkManifest
from cypheraudio.network import NetworkError, NetworkService
from cypheraudio.signing import generate_keypair

ROOT = Path(__file__).resolve().parent.parent


def make_service(data_dir):
    service = NetworkService(
        data_dir, node_port=0, lan_port=0, sync_interval=3600,
        enable_dht=False, enable_upnp=False, enable_lan=False,
        seed_starter=False)
    # The switch as download_work reads it, without a live runtime:
    # no server, no sync thread racing the counts below.
    service.config["enabled"] = True
    return service


def make_work(service, title, freq=440, chunk_size=8192,
              transcript=None):
    """A real WAV, chunked honestly, known only by its manifest."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(b"".join(
            struct.pack("<h", int(8000 * math.sin(i * freq / 8000)))
            for i in range(8000 * 4)))
    raw = buf.getvalue()
    hashes, blobs = [], {}
    for start in range(0, len(raw), chunk_size):
        blob = raw[start:start + chunk_size]
        digest = hashlib.sha256(blob).hexdigest()
        hashes.append(digest)
        blobs[digest] = blob
    transcript_hash = None
    if transcript is not None:
        transcript_hash = hashlib.sha256(transcript).hexdigest()
        blobs[transcript_hash] = transcript
    manifest = WorkManifest(
        title=title, author="Autora", language="pt-BR", license="CC0",
        chapters=[Chapter(
            id="c1", title=title, start_seconds=0, duration_seconds=4,
            chunk_hashes=hashes, size_bytes=len(raw), language="pt-BR",
            transcript_hash=transcript_hash)],
        created_at="")
    service.store.put_manifest(manifest.work_id, manifest.to_dict())
    return manifest, blobs, raw


class Fetcher:
    """The peer side, instrumented: counts every chunk asked for.

    ``hook(chunk_hash, work_id, count)`` runs while a request is in
    flight, which is exactly when a person taps Cancel from
    another thread; ``gate`` holds one work's request open until
    the test lets it land.
    """

    def __init__(self, *blob_maps, hook=None):
        self.blobs = {}
        for blob_map in blob_maps:
            self.blobs.update(blob_map)
        self.hook = hook
        self.fetches = []
        self.gates = {}
        self.entered = {}
        self._lock = threading.Lock()

    def gate(self, work_id):
        self.gates[work_id] = threading.Event()
        self.entered[work_id] = threading.Event()
        return self.gates[work_id]

    def __call__(self, chunk_hash, work_id, records):
        with self._lock:
            self.fetches.append((work_id, chunk_hash))
            count = sum(1 for wid, _ in self.fetches if wid == work_id)
        if self.hook is not None:
            self.hook(chunk_hash, work_id, count)
        if work_id in self.gates:
            self.entered[work_id].set()
            self.gates[work_id].wait(timeout=10)
        return self.blobs[chunk_hash]

    def count(self, work_id):
        return sum(1 for wid, _ in self.fetches if wid == work_id)

    def chunks(self, work_id):
        return [chunk for wid, chunk in self.fetches if wid == work_id]


class CancelMidDownloadTest(unittest.TestCase):
    def test_cancel_stops_fetching_and_writes_nothing_more(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs, _raw = make_work(service, "Lenta")
            wanted = manifest.chapters[0].chunk_hashes
            self.assertEqual(len(wanted), 8)
            answers = []

            def tap_cancel(chunk_hash, work_id, count):
                if count == 3:
                    answers.append(service.cancel_download(work_id))

            fetcher = Fetcher(blobs, hook=tap_cancel)
            service._fetch_chunk_anywhere = fetcher
            result = service.download_work(manifest.work_id)

            self.assertEqual(answers, [{"work_id": manifest.work_id,
                                        "cancelling": True}])
            # Counted from outside: the chunk in flight was the last
            # one ever asked for, and even it was not written.
            self.assertEqual(fetcher.count(manifest.work_id), 3)
            self.assertEqual(
                [c for c in wanted if service.store.has_chunk(c)],
                wanted[:2])
            self.assertEqual(result, {"work_id": manifest.work_id,
                                      "cancelled": True,
                                      "chunks": 2, "total": 8})
            state = service._downloads[manifest.work_id]
            self.assertTrue(state["cancelled"])
            self.assertTrue(state["finished"])
            self.assertFalse(state["cancelling"])
            self.assertIsNone(state["error"])
            self.assertEqual((state["done"], state["total"]), (2, 8))
            # Never faked complete, never pinned, no tombstone, and
            # nothing left running or stuck on "baixando".
            self.assertFalse(service.work_complete(manifest.work_id))
            self.assertNotIn(manifest.work_id, service.config["pinned"])
            self.assertNotIn(manifest.work_id, service.downloaded_at)
            self.assertNotIn(manifest.work_id, service.removed_works)
            self.assertEqual(service._downloading, set())
            self.assertEqual(service._download_cancel, {})
            self.assertIsNone(service.last_error)

    def test_resume_after_cancel_asks_only_for_what_is_missing(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs, raw = make_work(service, "Retomada")
            wanted = manifest.chapters[0].chunk_hashes

            def tap_cancel(chunk_hash, work_id, count):
                if count == 3:
                    service.cancel_download(work_id)

            service._fetch_chunk_anywhere = Fetcher(blobs,
                                                    hook=tap_cancel)
            self.assertTrue(service.download_work(
                manifest.work_id)["cancelled"])

            again = Fetcher(blobs)
            service._fetch_chunk_anywhere = again
            result = service.download_work(manifest.work_id)
            # The two verified chunks stayed and were not asked for
            # again; the six missing ones were, in order.
            self.assertEqual(again.chunks(manifest.work_id), wanted[2:])
            self.assertEqual(result["chunks"], 8)
            self.assertTrue(service.work_complete(manifest.work_id))
            for chunk in wanted:
                self.assertEqual(
                    hashlib.sha256(
                        service.store.get_chunk(chunk)).hexdigest(),
                    chunk)
            path = service.chapter_file(manifest.work_id, 0)
            self.assertEqual(path.read_bytes(), raw)
            state = service._downloads[manifest.work_id]
            self.assertFalse(state["cancelled"])
            self.assertIsNone(state["error"])
            self.assertIn(manifest.work_id, service.config["pinned"])

    def test_request_in_flight_failing_after_cancel_is_no_error(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs, _raw = make_work(service, "Some")

            def cancel_then_vanish(chunk_hash, work_id, count):
                if count == 2:
                    service.cancel_download(work_id)
                    raise NetworkError(
                        "Nenhum aparelho ligado está servindo esta "
                        "obra agora.")

            service._fetch_chunk_anywhere = Fetcher(
                blobs, hook=cancel_then_vanish)
            result = service.download_work(manifest.work_id)
            self.assertTrue(result["cancelled"])
            state = service._downloads[manifest.work_id]
            self.assertTrue(state["cancelled"])
            self.assertIsNone(state["error"])

    def test_cancel_with_the_transcript_still_refuses_to_pin(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            transcript = b"WEBVTT\n\n00:00.000 --> 00:01.000\nOi.\n"
            manifest, blobs, _raw = make_work(
                service, "Com texto", transcript=transcript)
            transcript_hash = manifest.chapters[0].transcript_hash

            def tap_cancel(chunk_hash, work_id, count):
                if chunk_hash == transcript_hash:
                    service.cancel_download(work_id)

            service._fetch_chunk_anywhere = Fetcher(blobs,
                                                    hook=tap_cancel)
            result = service.download_work(manifest.work_id)
            self.assertTrue(result["cancelled"])
            self.assertFalse(service.store.has_chunk(transcript_hash))
            self.assertNotIn(manifest.work_id, service.config["pinned"])
            self.assertNotIn(manifest.work_id, service.downloaded_at)

    def test_switching_the_network_off_keeps_its_own_ending(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs, _raw = make_work(service, "Desliga")

            def switch_off(chunk_hash, work_id, count):
                if count == 1:
                    service.config["enabled"] = False

            service._fetch_chunk_anywhere = Fetcher(blobs,
                                                    hook=switch_off)
            with self.assertRaises(NetworkError) as caught:
                service.download_work(manifest.work_id)
            self.assertIn("rede foi desligada", str(caught.exception))
            state = service._downloads[manifest.work_id]
            self.assertTrue(state["error"])
            self.assertFalse(state["cancelled"])


class CancelNothingTest(unittest.TestCase):
    def test_unknown_or_idle_work_answers_cleanly(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            unknown = hashlib.sha256(b"ninguem").hexdigest()
            self.assertEqual(
                service.cancel_download(unknown),
                {"work_id": unknown, "cancelling": False})
            # No state invented, no tombstone, no decline recorded.
            self.assertNotIn(unknown, service._downloads)
            self.assertNotIn(unknown, service.removed_works)
            self.assertNotIn(unknown, service._auto_download_declined)
            manifest, _blobs, _raw = make_work(service, "Parada")
            self.assertFalse(service.cancel_download(
                manifest.work_id)["cancelling"])
            self.assertNotIn(manifest.work_id, service._downloads)

    def test_complete_pinned_work_is_untouched(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs, raw = make_work(service, "Pronta")
            service._fetch_chunk_anywhere = Fetcher(blobs)
            service.download_work(manifest.work_id)
            before = dict(service._downloads[manifest.work_id])
            self.assertFalse(service.cancel_download(
                manifest.work_id)["cancelling"])
            self.assertTrue(service.work_complete(manifest.work_id))
            self.assertIn(manifest.work_id, service.config["pinned"])
            self.assertEqual(service._downloads[manifest.work_id], before)
            self.assertEqual(
                service.chapter_file(manifest.work_id, 0).read_bytes(),
                raw)

    def test_invalid_work_id_is_refused_in_portuguese(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            for bad in ("", "xyz", "../" + "a" * 61, "A" * 64, None):
                with self.assertRaises(NetworkError) as caught:
                    service.cancel_download(bad)
                self.assertEqual(str(caught.exception), "Obra inválida.")


class CancelOneOfTwoTest(unittest.TestCase):
    def test_the_other_download_never_notices(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            slow, slow_blobs, _ = make_work(service, "Lenta", freq=330)
            fast, fast_blobs, fast_raw = make_work(service, "Rápida",
                                                   freq=550)
            fetcher = Fetcher(slow_blobs, fast_blobs)
            release = fetcher.gate(slow.work_id)
            service._fetch_chunk_anywhere = fetcher
            results = {}
            thread = threading.Thread(
                target=lambda: results.update(
                    slow=service.download_work(slow.work_id)),
                daemon=True)
            thread.start()
            self.assertTrue(fetcher.entered[slow.work_id].wait(10))
            # While one request hangs, the other work downloads whole.
            service.download_work(fast.work_id)
            self.assertTrue(service.cancel_download(
                slow.work_id)["cancelling"])
            release.set()
            thread.join(timeout=10)
            self.assertFalse(thread.is_alive())
            self.assertTrue(results["slow"]["cancelled"])
            self.assertEqual(fetcher.count(slow.work_id), 1)
            self.assertFalse(service.work_complete(slow.work_id))
            self.assertTrue(service.work_complete(fast.work_id))
            self.assertIn(fast.work_id, service.config["pinned"])
            self.assertEqual(
                service.chapter_file(fast.work_id, 0).read_bytes(),
                fast_raw)
            self.assertFalse(
                service._downloads[fast.work_id]["cancelled"])


class AutoDownloadCancelTest(unittest.TestCase):
    def test_sync_does_not_undo_a_manual_cancel_this_session(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            declined, declined_blobs, _ = make_work(service, "Agora não",
                                                    freq=330)
            kept, kept_blobs, _ = make_work(service, "Pode vir", freq=550)
            private, public = generate_keypair()
            catalog = SignedCatalog(
                curator_name="Curadora", public_key=public,
                entries=[CatalogEntry(
                    work_id=m.work_id, title=m.title, author="Autora",
                    language="pt-BR", license="CC0",
                    total_size_bytes=m.total_size_bytes,
                    chapter_count=1, manifest_hash=m.work_id)
                    for m in (declined, kept)],
                issued_at=net._iso_now())
            catalog.sign(private)
            service.ingest_catalog(catalog.to_dict(), source="peer")
            service.set_curator_trust(public, "seguir")

            def tap_cancel(chunk_hash, work_id, count):
                if work_id == declined.work_id and count == 2:
                    service.cancel_download(work_id)

            service._fetch_chunk_anywhere = Fetcher(
                declined_blobs, kept_blobs, hook=tap_cancel)
            self.assertTrue(service.download_work(
                declined.work_id)["cancelled"])

            sync_fetcher = Fetcher(declined_blobs, kept_blobs)
            service._fetch_chunk_anywhere = sync_fetcher
            # Positive control in the same round: the followed work
            # nobody cancelled really arrives, so the skip is the
            # person's choice, not a dead automatic path.
            self.assertEqual(service._auto_download_followed(), 1)
            self.assertEqual(sync_fetcher.count(declined.work_id), 0)
            self.assertTrue(service.work_complete(kept.work_id))
            self.assertFalse(service.work_complete(declined.work_id))

            # Asking by name always outranks the earlier cancel.
            service.download_work(declined.work_id)
            self.assertTrue(service.work_complete(declined.work_id))
            self.assertNotIn(declined.work_id,
                             service._auto_download_declined)


def api_call(service, path, payload, headers=None):
    body = json.dumps(payload).encode()

    class Handler:
        command = "POST"

        def __init__(self):
            self.path = path
            self.headers = {"Host": "127.0.0.1", "X-VOX": "1",
                            "Content-Length": str(len(body))}
            self.headers.update(headers or {})
            self.rfile = io.BytesIO(body)
            self.wfile = io.BytesIO()
            self.code = None

        def send_response(self, code):
            self.code = code

        def send_header(self, *args):
            pass

        def end_headers(self):
            pass

    handler = Handler()
    assert net.handle_local_api(service, handler)
    return handler.code, json.loads(handler.wfile.getvalue())


class CancelEndpointTest(unittest.TestCase):
    def test_endpoint_cancels_in_flight_and_reports_cancelling(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs, _raw = make_work(service, "Pelo botão")
            fetcher = Fetcher(blobs)
            release = fetcher.gate(manifest.work_id)
            service._fetch_chunk_anywhere = fetcher
            results = {}
            thread = threading.Thread(
                target=lambda: results.update(
                    done=service.download_work(manifest.work_id)),
                daemon=True)
            thread.start()
            self.assertTrue(fetcher.entered[manifest.work_id].wait(10))
            code, payload = api_call(
                service, "/api/rede/cancelar-download",
                {"work_id": manifest.work_id})
            self.assertEqual(code, 200)
            self.assertTrue(payload["result"]["cancelling"])
            # The status the card re-renders from already answers,
            # before the request in flight has landed.
            state = payload["status"]["downloads"][manifest.work_id]
            self.assertTrue(state["cancelling"])
            self.assertFalse(state["finished"])
            release.set()
            thread.join(timeout=10)
            self.assertTrue(results["done"]["cancelled"])
            self.assertEqual(fetcher.count(manifest.work_id), 1)
            state = service.status()["downloads"][manifest.work_id]
            self.assertTrue(state["cancelled"])
            self.assertIsNone(state["error"])

    def test_endpoint_validates_like_every_mutation(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            code, payload = api_call(
                service, "/api/rede/cancelar-download",
                {"work_id": "não-é-obra"})
            self.assertEqual(code, 400)
            self.assertEqual(payload["erro"], "Obra inválida.")
            code, _payload = api_call(
                service, "/api/rede/cancelar-download",
                {"work_id": "a" * 64}, headers={"X-VOX": "0"})
            self.assertEqual(code, 403)
            code, _payload = api_call(
                service, "/api/rede/cancelar-download",
                {"work_id": "a" * 64}, headers={"Host": "exemplo.com"})
            self.assertEqual(code, 403)
            # Not downloading: a clean answer, never a crash or a 404.
            code, payload = api_call(
                service, "/api/rede/cancelar-download",
                {"work_id": "a" * 64})
            self.assertEqual(code, 200)
            self.assertFalse(payload["result"]["cancelling"])


@unittest.skipUnless(shutil.which("node"), "node not available")
class CancelCardBehaviourTest(unittest.TestCase):
    def test_scenarios(self):
        for scenario in ("cancel_card", "cancel_card_en"):
            with self.subTest(scenario=scenario):
                proc = subprocess.run(
                    ["node", "tests/ui_cancel_download_harness.mjs",
                     scenario],
                    cwd=ROOT, capture_output=True, text=True, timeout=60)
                self.assertEqual(proc.returncode, 0,
                                 proc.stdout + proc.stderr)
                self.assertIn(f"PASS {scenario} ", proc.stdout)


class CancelCardShapeTest(unittest.TestCase):
    def test_button_reuses_the_wrapping_card_actions(self):
        # No new layout to break at 360px: Cancel is a real .btn-dl
        # button in the same wrapping flex row Download already
        # lived in, and it replaces Download instead of joining it.
        js = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
              + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81 split
        css = (ROOT / "site/style.css").read_text(encoding="utf-8")
        self.assertIn(
            '\'<button type="button" class="btn-dl" data-net-cancel="\'',
            js)
        self.assertIn(".card-actions{display:flex;flex-wrap:wrap", css)
        self.assertIn("min-height:52px", css.split(".btn-dl{")[1])


if __name__ == "__main__":
    unittest.main()
