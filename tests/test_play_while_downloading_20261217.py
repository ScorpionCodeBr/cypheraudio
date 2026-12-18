"""Play while downloading, chapter by verified chapter.

Reproduced before the fix: a three-chapter work with chapter 1
complete and chapter 2 half here reported only ``local: False`` --
no ``playable_chapters`` in the status, nothing in ``site/app.js``
knew a chapter could play, and Listen polled until the whole work
was local. The serving side was already safe (``chapter_file``
materializes and re-verifies one chapter, and refused the partial
one); what was missing was an honest contract and a way to reach it.

Chapter granularity is the design, on purpose. A verified prefix of
blocks is not a chapter: a WAV header declares the whole file, an
MP3 prefix has no honest duration or ending, and seek would promise
bytes that are not here. So a chapter plays only when every chunk
the manifest names is present, proven against its hash, the proven
sizes add up to the declared size, and the first bytes are real
audio -- the gate a finished download passes. A single-chapter work
therefore waits for that chapter, said plainly in the README.
Downloads already ran in chapter order, so chapter 1 is normally
the first thing that can play.

The integrated proof is a real loopback app and a peer that delivers
chapter 1 and holds the rest open: chapter 1 answers exact bytes and
Range 206 mid-download, the incomplete chapter answers a Portuguese
404, and cancelling mid-flight keeps the verified chapter playable
without faking the work complete. The Node harness runs the real
``site/app.js`` (stub DOM, labelled emulation).
"""

import hashlib
import http.client
import io
import json
import math
import shutil
import struct
import subprocess
import tempfile
import threading
import time
import unittest
import wave
from contextlib import contextmanager
from pathlib import Path

from cypheraudio import network as net
from cypheraudio.catalog import CatalogEntry, SignedCatalog
from cypheraudio.manifest import Chapter, WorkManifest
from cypheraudio.network import NetworkService
from cypheraudio.signing import generate_keypair

ROOT = Path(__file__).resolve().parent.parent


def make_service(data_dir):
    service = NetworkService(
        data_dir, node_port=0, lan_port=0, sync_interval=3600,
        enable_dht=False, enable_upnp=False, enable_lan=False,
        seed_starter=False)
    service.config["enabled"] = True
    return service


def wav(freq, seconds=2):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(b"".join(
            struct.pack("<h", int(8000 * math.sin(i * freq / 8000)))
            for i in range(8000 * seconds)))
    return buf.getvalue()


def make_work(service, title, raws, *, chunk_size=8192, own=True,
              sizes=None):
    chapters, blobs = [], {}
    for index, raw in enumerate(raws):
        hashes = []
        for start in range(0, len(raw), chunk_size):
            blob = raw[start:start + chunk_size]
            digest = hashlib.sha256(blob).hexdigest()
            hashes.append(digest)
            blobs[digest] = blob
        chapters.append(Chapter(
            id=f"c{index + 1}", title=f"Capítulo {index + 1}",
            start_seconds=index * 60.0, duration_seconds=60.0,
            chunk_hashes=hashes,
            size_bytes=(sizes[index] if sizes else len(raw)),
            language="pt-BR"))
    manifest = WorkManifest(
        title=title, author="Autora", language="pt-BR",
        license="CC0", chapters=chapters, created_at="")
    service.store.put_manifest(manifest.work_id, manifest.to_dict())
    if own:
        service.own_work_ids.add(manifest.work_id)
    return manifest, blobs


def hold(service, manifest, blobs, indexes):
    for index in indexes:
        for chunk in manifest.chapters[index].chunk_hashes:
            service.store.put_chunk(chunk, blobs[chunk])


def entry_of(service, work_id):
    for work in service.status()["works"]:
        if work["work_id"] == work_id:
            return work
    raise AssertionError("work not in the status")


class PlayableChaptersTest(unittest.TestCase):
    def test_partial_work_names_only_the_verified_chapters(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            raws = [wav(440), wav(550), wav(660)]
            manifest, blobs = make_work(service, "Livro", raws)
            hold(service, manifest, blobs, [0, 2])  # not contiguous
            # Half of chapter 2 is here too, and still not playable.
            first = manifest.chapters[1].chunk_hashes[0]
            service.store.put_chunk(first, blobs[first])
            entry = entry_of(service, manifest.work_id)
            self.assertFalse(entry["local"])
            self.assertEqual(entry["playable_chapters"], [0, 2])
            self.assertEqual(
                service.chapter_file(manifest.work_id, 0).read_bytes(),
                raws[0])
            self.assertIsNone(service.chapter_file(manifest.work_id, 1))

    def test_corrupted_same_size_chunk_is_never_promised(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs = make_work(
                service, "Livro", [wav(440), wav(550)])
            hold(service, manifest, blobs, [0])
            self.assertEqual(entry_of(service, manifest.work_id)
                             ["playable_chapters"], [0])
            chunk = manifest.chapters[0].chunk_hashes[1]
            path = service.root / "node" / "chunks" / chunk
            path.write_bytes(b"X" * len(blobs[chunk]))  # same size
            self.assertEqual(entry_of(service, manifest.work_id)
                             ["playable_chapters"], [])

    def test_verified_text_and_wrong_size_are_never_promised(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            text = b"not audio at all, just words. " * 400
            manifest, blobs = make_work(
                service, "Texto", [text, wav(550)])
            hold(service, manifest, blobs, [0])
            self.assertEqual(entry_of(service, manifest.work_id)
                             ["playable_chapters"], [])
            raw = wav(440)
            lying, lying_blobs = make_work(
                service, "Mente", [raw, wav(660)],
                sizes=[len(raw) + 10, len(wav(660))])
            hold(service, lying, lying_blobs, [0])
            self.assertEqual(entry_of(service, lying.work_id)
                             ["playable_chapters"], [])

    def test_catalog_only_empty_and_complete_all(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            whole, blobs = make_work(service, "Inteira",
                                     [wav(440), wav(550)])
            hold(service, whole, blobs, [0, 1])
            far = hashlib.sha256(b"longe").hexdigest()
            private, public = generate_keypair()
            catalog = SignedCatalog(
                curator_name="Curadora", public_key=public,
                issued_at=net._iso_now(),
                entries=[CatalogEntry(
                    work_id=far, title="Só no catálogo", author="Autora",
                    language="pt-BR", license="CC0",
                    total_size_bytes=10, chapter_count=3,
                    manifest_hash=far)])
            catalog.sign(private)
            service.ingest_catalog(catalog.to_dict(), source="test")
            self.assertEqual(entry_of(service, whole.work_id)
                             ["playable_chapters"], [0, 1])
            self.assertEqual(entry_of(service, far)
                             ["playable_chapters"], [])

    def test_single_chapter_waits_for_the_whole_chapter(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs = make_work(service, "Uma só", [wav(440, 4)])
            chunks = manifest.chapters[0].chunk_hashes
            for chunk in chunks[:-1]:
                service.store.put_chunk(chunk, blobs[chunk])
            self.assertEqual(entry_of(service, manifest.work_id)
                             ["playable_chapters"], [])


@contextmanager
def running_app(service, root):
    from cypheraudio.winlauncher import make_player_server
    Path(root, "index.html").write_text("CypherAudio VOX")
    server = make_player_server(Path(root), "127.0.0.1", 0,
                                network_service=service)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()


def request(port, path, headers=None):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        connection.request("GET", path, headers=headers or {})
        answer = connection.getresponse()
        return answer.status, dict(answer.getheaders()), answer.read()
    finally:
        connection.close()


class SlowPeer:
    """Delivers freely until a named chunk, then holds it open."""

    def __init__(self, blobs, hold_chunk):
        self.blobs = blobs
        self.hold_chunk = hold_chunk
        self.entered = threading.Event()
        self.release = threading.Event()
        self.fetches = []

    def __call__(self, chunk_hash, work_id, records):
        self.fetches.append(chunk_hash)
        if chunk_hash == self.hold_chunk and not self.release.is_set():
            self.entered.set()
            self.release.wait(timeout=30)
        return self.blobs[chunk_hash]


class IntegratedLoopbackTest(unittest.TestCase):
    def _held_download(self, service, manifest, blobs):
        peer = SlowPeer(blobs, manifest.chapters[1].chunk_hashes[0])
        service._fetch_chunk_anywhere = peer
        results = []
        thread = threading.Thread(
            target=lambda: results.append(
                service.download_work(manifest.work_id)), daemon=True)
        thread.start()
        self.assertTrue(peer.entered.wait(timeout=15),
                        "peer never reached chapter 2")
        return peer, thread, results

    def test_chapter_one_plays_exact_while_the_rest_downloads(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as root:
            service = make_service(data)
            raws = [wav(440), wav(550), wav(660)]
            manifest, blobs = make_work(service, "Livro lento", raws)
            peer, thread, results = self._held_download(
                service, manifest, blobs)
            try:
                entry = entry_of(service, manifest.work_id)
                self.assertFalse(entry["local"])
                self.assertEqual(entry["playable_chapters"], [0])
                self.assertTrue(thread.is_alive())  # still downloading
                with running_app(service, root) as port:
                    status, _h, body = request(
                        port, f"/api/rede/audio/{manifest.work_id}/0")
                    self.assertEqual(status, 200)
                    self.assertEqual(body, raws[0])  # exact bytes
                    status, headers, body = request(
                        port, f"/api/rede/audio/{manifest.work_id}/0",
                        {"Range": "bytes=1000-1999"})
                    self.assertEqual(status, 206)
                    self.assertEqual(body, raws[0][1000:2000])
                    status, _h, body = request(
                        port, f"/api/rede/audio/{manifest.work_id}/1")
                    self.assertEqual(status, 404)
                    self.assertIn("ainda não está completo e verificado",
                                  json.loads(body)["erro"])
            finally:
                peer.release.set()
            thread.join(timeout=30)
            self.assertFalse(thread.is_alive())
            self.assertEqual(len(results), 1)
            entry = entry_of(service, manifest.work_id)
            self.assertTrue(entry["local"])
            self.assertEqual(entry["playable_chapters"], [0, 1, 2])
            self.assertEqual(
                service.chapter_file(manifest.work_id, 2).read_bytes(),
                raws[2])

    def test_cancel_mid_flight_keeps_the_verified_chapter(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            raws = [wav(440), wav(550), wav(660)]
            manifest, blobs = make_work(service, "Livro parado", raws)
            peer, thread, results = self._held_download(
                service, manifest, blobs)
            self.assertEqual(entry_of(service, manifest.work_id)
                             ["playable_chapters"], [0])
            service.cancel_download(manifest.work_id)
            peer.release.set()
            thread.join(timeout=30)
            self.assertTrue(results[0]["cancelled"])
            entry = entry_of(service, manifest.work_id)
            self.assertFalse(entry["local"])  # never faked complete
            self.assertEqual(entry["playable_chapters"], [0])
            self.assertEqual(
                service.chapter_file(manifest.work_id, 0).read_bytes(),
                raws[0])
            # The session decline of the automatic path still stands.
            self.assertIn(manifest.work_id,
                          service._auto_download_declined)


@unittest.skipUnless(shutil.which("node"), "node not available")
class UiHarnessTest(unittest.TestCase):
    def _run(self, scenario):
        done = subprocess.run(
            ["node", "tests/ui_play_while_downloading_harness.mjs",
             scenario], cwd=ROOT, capture_output=True, text=True,
            timeout=120)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn(f"PASS {scenario}", done.stdout)

    def test_card_player_and_cancel(self):
        self._run("play_while")

    def test_listen_starts_at_one_verified_chapter(self):
        self._run("listen_starts_early")

    def test_english_and_old_backend(self):
        self._run("play_while_en_old")


if __name__ == "__main__":
    unittest.main()
