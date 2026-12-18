"""Each chapter's words arrive when that chapter closes.

Reproduced before the fix: a three-chapter work whose peer delivered
chapter 1 and held chapter 2 open reported ``playable_chapters:
[0]`` and ``transcript_chapters: []`` -- the person could already
listen to chapter 1, but its verified transcript was only asked for
after the last audio byte of the whole work, so search and
jump-to-the-minute waited on chapters nobody was hearing yet.  A
corrupted transcript chunk was never healed either: presence by
name skipped the fetch forever, while a corrupted audio chunk was
refetched.

The rule now: the moment every audio chunk a chapter names is here
and hash-proven (downloaded just now, or already held on a resume),
that chapter's declared transcript is fetched and verified by hash
before the next audio chunk.  It never steals the room the audio
reserved in the shared shelf account (no room, or nobody serving
the words yet, simply leaves them for the closing sweep, which asks
again -- a peer that came online during a long download still
counts), a cancel in flight writes nothing after the person's
choice, and the status only ever names transcripts proven against
the manifest hash.  The interface already repaints
``transcript_chapters`` from the status poll, so the control appears
by itself mid-download.
"""

import hashlib
import http.client
import io
import json
import math
import struct
import tempfile
import threading
import unittest
import wave
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

from cypheraudio import network as net
from cypheraudio.manifest import Chapter, WorkManifest
from cypheraudio.network import NetworkError, NetworkService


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


def vtt(word, pad=0):
    body = (f"WEBVTT\n\n00:00:01.000 --> 00:00:02.000\n{word}\n"
            .encode("utf-8"))
    return body + b"NOTE " + b"x" * pad + b"\n" if pad else body


def make_work(service, title, raws, words, *, chunk_size=8192):
    chapters, blobs = [], {}
    for index, (raw, text) in enumerate(zip(raws, words)):
        hashes = []
        for start in range(0, len(raw), chunk_size):
            blob = raw[start:start + chunk_size]
            digest = hashlib.sha256(blob).hexdigest()
            hashes.append(digest)
            blobs[digest] = blob
        text_hash = None
        if text is not None:
            text_hash = hashlib.sha256(text).hexdigest()
            blobs[text_hash] = text
        chapters.append(Chapter(
            id=f"c{index + 1}", title=f"Capítulo {index + 1}",
            start_seconds=index * 60.0, duration_seconds=60.0,
            chunk_hashes=hashes, size_bytes=len(raw),
            language="pt-BR", transcript_hash=text_hash))
    manifest = WorkManifest(
        title=title, author="Autora", language="pt-BR",
        license="CC0", chapters=chapters, created_at="")
    service.store.put_manifest(manifest.work_id, manifest.to_dict())
    service.own_work_ids.add(manifest.work_id)
    return manifest, blobs


def entry_of(service, work_id):
    for work in service.status()["works"]:
        if work["work_id"] == work_id:
            return work
    raise AssertionError("work not in the status")


class Peer:
    """Delivers freely until a named chunk, then holds it open."""

    def __init__(self, blobs, hold=None, fail_until=None):
        self.blobs = blobs
        self.hold = hold
        # hash -> audio hash that must have been delivered first
        self.fail_until = fail_until or {}
        self.entered = threading.Event()
        self.release = threading.Event()
        self.fetches = []

    def __call__(self, chunk_hash, work_id, records):
        self.fetches.append(chunk_hash)
        if chunk_hash == self.hold and not self.release.is_set():
            self.entered.set()
            self.release.wait(timeout=30)
        gate = self.fail_until.get(chunk_hash)
        if gate is not None and gate not in self.fetches:
            raise NetworkError("ninguém serve estas palavras ainda")
        return self.blobs[chunk_hash]


def downloading(service, manifest, peer):
    service._fetch_chunk_anywhere = peer
    results, errors = [], []

    def run():
        try:
            results.append(service.download_work(manifest.work_id))
        except Exception as exc:  # surfaced by the assertions below
            errors.append(exc)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread, results, errors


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


def request(port, path):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        connection.request("GET", path)
        answer = connection.getresponse()
        return answer.status, answer.read()
    finally:
        connection.close()


class TranscriptWithChapterTest(unittest.TestCase):
    def test_words_of_the_ready_chapter_while_the_rest_downloads(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as root:
            service = make_service(data)
            raws = [wav(440), wav(550), wav(660)]
            words = [vtt("primeira"), vtt("segunda"), vtt("terceira")]
            manifest, blobs = make_work(service, "Livro lento",
                                        raws, words)
            peer = Peer(blobs, hold=manifest.chapters[1].chunk_hashes[0])
            thread, results, errors = downloading(service, manifest, peer)
            try:
                self.assertTrue(peer.entered.wait(timeout=15),
                                "peer never reached chapter 2")
                entry = entry_of(service, manifest.work_id)
                self.assertFalse(entry["local"])
                self.assertEqual(entry["playable_chapters"], [0])
                # The whole point: the ready chapter's words are
                # here too, and only those -- no false promise for
                # chapters whose audio has not closed.
                self.assertEqual(entry["transcript_chapters"], [0])
                self.assertTrue(thread.is_alive())
                with running_app(service, root) as port:
                    status, body = request(
                        port, "/api/rede/transcricao/"
                              f"{manifest.work_id}/0")
                    self.assertEqual(status, 200)
                    self.assertEqual(body, words[0])  # byte for byte
                    status, body = request(
                        port, "/api/rede/transcricao/"
                              f"{manifest.work_id}/1")
                    self.assertEqual(status, 404)
                    self.assertIn("erro", json.loads(body))
            finally:
                peer.release.set()
            thread.join(timeout=30)
            self.assertEqual(errors, [])
            self.assertEqual(len(results), 1)
            entry = entry_of(service, manifest.work_id)
            self.assertTrue(entry["local"])
            self.assertEqual(entry["transcript_chapters"], [0, 1, 2])
            for index, text in enumerate(words):
                self.assertEqual(
                    service.transcript_bytes(manifest.work_id, index),
                    text)

    def test_resume_asks_the_held_chapters_words_before_more_audio(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            raws = [wav(440), wav(550)]
            words = [vtt("já estava aqui"), vtt("depois")]
            manifest, blobs = make_work(service, "Retomado", raws, words)
            for chunk in manifest.chapters[0].chunk_hashes:
                service.store.put_chunk(chunk, blobs[chunk])
            peer = Peer(blobs)
            service._fetch_chunk_anywhere = peer
            service.download_work(manifest.work_id)
            text_hash = manifest.chapters[0].transcript_hash
            self.assertEqual(peer.fetches[0], text_hash,
                             "held chapter's words must come first")
            self.assertEqual(
                entry_of(service, manifest.work_id)["transcript_chapters"],
                [0, 1])

    def test_shared_audio_closes_both_chapters_and_both_texts(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            same = wav(440)
            raws = [same, same, wav(660)]
            words = [vtt("uma"), vtt("outra"), vtt("última")]
            manifest, blobs = make_work(service, "Gêmeos", raws, words)
            peer = Peer(blobs, hold=manifest.chapters[2].chunk_hashes[0])
            thread, _results, errors = downloading(service, manifest, peer)
            try:
                self.assertTrue(peer.entered.wait(timeout=15))
                entry = entry_of(service, manifest.work_id)
                self.assertEqual(entry["playable_chapters"], [0, 1])
                self.assertEqual(entry["transcript_chapters"], [0, 1])
            finally:
                peer.release.set()
            thread.join(timeout=30)
            self.assertEqual(errors, [])

    def test_cancel_keeps_the_ready_words_and_never_fakes_complete(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs = make_work(
                service, "Parado", [wav(440), wav(550), wav(660)],
                [vtt("fica"), vtt("não"), vtt("vem")])
            peer = Peer(blobs, hold=manifest.chapters[1].chunk_hashes[0])
            thread, results, errors = downloading(service, manifest, peer)
            self.assertTrue(peer.entered.wait(timeout=15))
            self.assertEqual(entry_of(service, manifest.work_id)
                             ["transcript_chapters"], [0])
            service.cancel_download(manifest.work_id)
            peer.release.set()
            thread.join(timeout=30)
            self.assertEqual(errors, [])
            self.assertTrue(results[0]["cancelled"])
            entry = entry_of(service, manifest.work_id)
            self.assertFalse(entry["local"])
            self.assertEqual(entry["transcript_chapters"], [0])
            self.assertEqual(
                service.transcript_bytes(manifest.work_id, 0), vtt("fica"))

    def test_cancel_during_the_words_writes_nothing_after_the_choice(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs = make_work(
                service, "Cancelado nas palavras",
                [wav(440), wav(550)], [vtt("segurada"), vtt("depois")])
            peer = Peer(blobs,
                        hold=manifest.chapters[0].transcript_hash)
            thread, results, errors = downloading(service, manifest, peer)
            self.assertTrue(peer.entered.wait(timeout=15))
            # The words are asked when chapter 1 closes, before a
            # single chunk of chapter 2 -- the old order asked only
            # after every audio byte.
            self.assertFalse(
                set(manifest.chapters[1].chunk_hashes) & set(peer.fetches))
            service.cancel_download(manifest.work_id)
            peer.release.set()
            thread.join(timeout=30)
            self.assertEqual(errors, [])
            self.assertTrue(results[0]["cancelled"])
            self.assertFalse(service.store.has_chunk(
                manifest.chapters[0].transcript_hash))
            self.assertEqual(entry_of(service, manifest.work_id)
                             ["transcript_chapters"], [])

    def test_words_nobody_served_yet_are_asked_again_at_the_close(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs = make_work(
                service, "Tardia", [wav(440), wav(550)],
                [vtt("chegou depois"), vtt("normal")])
            last_audio = manifest.chapters[1].chunk_hashes[-1]
            peer = Peer(blobs, fail_until={
                manifest.chapters[0].transcript_hash: last_audio})
            service._fetch_chunk_anywhere = peer
            service.download_work(manifest.work_id)
            self.assertEqual(entry_of(service, manifest.work_id)
                             ["transcript_chapters"], [0, 1])

    def test_a_corrupted_transcript_is_healed_not_trusted_by_name(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs = make_work(
                service, "Estragada", [wav(440), wav(550)],
                [vtt("limpa"), vtt("normal")])
            text_hash = manifest.chapters[0].transcript_hash
            path = service.root / "node" / "chunks" / text_hash
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"X" * len(blobs[text_hash]))  # same size
            peer = Peer(blobs, hold=manifest.chapters[1].chunk_hashes[0])
            thread, _results, errors = downloading(service, manifest, peer)
            try:
                self.assertTrue(peer.entered.wait(timeout=15))
                self.assertEqual(entry_of(service, manifest.work_id)
                                 ["transcript_chapters"], [0])
                self.assertEqual(
                    service.transcript_bytes(manifest.work_id, 0),
                    vtt("limpa"))
            finally:
                peer.release.set()
            thread.join(timeout=30)
            self.assertEqual(errors, [])

    def test_the_words_never_steal_the_audios_reserved_room(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            raws = [wav(440, 1), wav(550, 1)]
            total = sum(len(raw) for raw in raws)
            # Words bigger than everything spare beyond the audio
            # chunks plus their playable copies: they must be left,
            # and the audio must still arrive and play.
            words = [vtt("enorme", pad=total + 10000), None]
            manifest, blobs = make_work(service, "Apertada", raws, words)
            baseline = service._disk_used_bytes()
            peer = Peer(blobs)
            service._fetch_chunk_anywhere = peer
            with mock.patch.object(net, "MAX_STORE_BYTES",
                                   baseline + 2 * total + 1024):
                result = service.download_work(manifest.work_id)
            self.assertEqual(result["title"], "Apertada")
            entry = entry_of(service, manifest.work_id)
            self.assertTrue(entry["local"])
            self.assertEqual(entry["transcript_chapters"], [])
            self.assertEqual(
                service.chapter_file(manifest.work_id, 1).read_bytes(),
                raws[1])


if __name__ == "__main__":
    unittest.main()
