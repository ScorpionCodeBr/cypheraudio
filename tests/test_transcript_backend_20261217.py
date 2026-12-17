"""Transcript contract for the installed app's interface.

Transcripts already replicated as hash-verified chunks, but nothing
local could reach them: the status never said which chapters had
one, and ``GET /api/rede/transcricao/<work>/<chapter>`` answered
405 with the verified WebVTT sitting in the store. The contract
these tests pin down:

* every work entry in the network status carries
  ``transcript_chapters``: the sorted 0-based indexes of chapters
  whose declared transcript is on this device and proven against
  the manifest hash (``[]`` when there are none);
* ``GET /api/rede/transcricao/<work_id>/<chapter_index>`` answers
  the exact WebVTT bytes as ``text/vtt; charset=utf-8``, only after
  hash verification, and an honest Portuguese 404 for anything
  absent, undeclared, blocked, corrupted or malformed -- never
  unverified bytes, never a local path.

Endpoint tests drive the real loopback player server, raw paths
included, so traversal spellings are tested as they arrive.
"""

import hashlib
import http.client
import json
import os
import tempfile
import threading
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

from cypheraudio import network as net
from cypheraudio.catalog import CatalogEntry, SignedCatalog
from cypheraudio.manifest import Chapter, WorkManifest
from cypheraudio.network import NetworkService
from cypheraudio.signing import generate_keypair


def make_service(data_dir):
    return NetworkService(
        data_dir, node_port=0, lan_port=0, sync_interval=3600,
        enable_dht=False, enable_upnp=False, enable_lan=False,
        seed_starter=False)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def vtt(text):
    return ("WEBVTT\n\n00:00.000 --> 00:04.000\n"
            f"{text}\n").encode("utf-8")


def add_work(service, title, transcripts, *, present=None,
             store_audio=True, own=True):
    """Store a real manifest; ``transcripts`` is bytes-or-None per
    chapter and ``present`` the indexes whose transcript chunk is
    actually on this device (default: every declared one)."""
    if present is None:
        present = {i for i, data in enumerate(transcripts) if data}
    chapters = []
    for index, data in enumerate(transcripts):
        audio = f"audio {title} {index}".encode() * 50
        if store_audio:
            service.store.put_chunk(digest(audio), audio)
        if data and index in present:
            service.store.put_chunk(digest(data), data)
        chapters.append(Chapter(
            id=f"cap-{index + 1}", title=f"Capítulo {index + 1}",
            start_seconds=index * 60.0, duration_seconds=60.0,
            chunk_hashes=[digest(audio)], size_bytes=len(audio),
            transcript_hash=digest(data) if data else None))
    manifest = WorkManifest(
        title=title, author="Autora", language="pt-BR",
        license="CC0", chapters=chapters)
    service.store.put_manifest(manifest.work_id, manifest.to_dict())
    if own:
        service.own_work_ids.add(manifest.work_id)
    return manifest


def entry_of(service, work_id):
    for work in service.status()["works"]:
        if work["work_id"] == work_id:
            return work
    raise AssertionError(f"work {work_id} not in the status")


def corrupt_chunk(service, chunk_hash, *, restore_mtime=False):
    path = service.root / "node" / "chunks" / chunk_hash
    original = path.read_bytes()
    info = path.stat()
    path.write_bytes(b"X" * len(original))  # same size, wrong bytes
    if restore_mtime:
        os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns))
    return original


class StatusTranscriptChaptersTest(unittest.TestCase):
    def test_own_work_lists_only_present_declared_chapters(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest = add_work(
                service, "Obra própria",
                [vtt("um"), None, vtt("três"), vtt("quatro")],
                present={0, 2})  # chapter 3 declared, not downloaded
            entry = entry_of(service, manifest.work_id)
            self.assertEqual(entry["transcript_chapters"], [0, 2])
            plain = add_work(service, "Sem transcrição", [None, None])
            self.assertEqual(
                entry_of(service, plain.work_id)["transcript_chapters"],
                [])

    def test_catalog_only_is_empty_and_local_catalog_work_lists(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            local = add_work(service, "Baixada do catálogo",
                             [vtt("um"), vtt("dois")], own=False)
            far_id = digest(b"obra longe")
            private, public = generate_keypair()
            catalog = SignedCatalog(
                curator_name="Curadora", public_key=public,
                issued_at=net._iso_now(),
                entries=[
                    CatalogEntry(
                        work_id=local.work_id, title=local.title,
                        author="Autora", language="pt-BR",
                        license="CC0",
                        total_size_bytes=local.total_size_bytes,
                        chapter_count=2, manifest_hash=local.work_id),
                    CatalogEntry(
                        work_id=far_id, title="Só no catálogo",
                        author="Autora", language="pt-BR",
                        license="CC0", total_size_bytes=10,
                        chapter_count=3, manifest_hash=far_id),
                ])
            catalog.sign(private)
            service.ingest_catalog(catalog.to_dict(), source="test")
            self.assertEqual(
                entry_of(service, local.work_id)["transcript_chapters"],
                [0, 1])
            # No local manifest: the status cannot know, and says so
            # with an empty list instead of guessing from the catalog.
            self.assertEqual(
                entry_of(service, far_id)["transcript_chapters"], [])

    def test_downloaded_work_whose_catalog_aged_out_lists(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest = add_work(service, "Baixada antiga",
                                [None, vtt("dois")], own=False)
            service.downloaded_at[manifest.work_id] = net._now()
            self.assertEqual(
                entry_of(service, manifest.work_id)
                ["transcript_chapters"], [1])

    def test_transcript_without_the_audio_is_still_listed(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest = add_work(service, "Só o texto", [vtt("um")],
                                store_audio=False)
            entry = entry_of(service, manifest.work_id)
            self.assertFalse(entry["local"])
            self.assertEqual(entry["transcript_chapters"], [0])

    def test_corrupted_transcript_is_never_listed(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest = add_work(service, "Danificada",
                                [vtt("um"), vtt("dois")])
            corrupt_chunk(
                service, manifest.chapters[1].transcript_hash)
            self.assertEqual(
                entry_of(service, manifest.work_id)
                ["transcript_chapters"], [0])

    def test_same_size_swap_after_proof_is_caught(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest = add_work(service, "Trocada", [vtt("um")])
            self.assertEqual(
                entry_of(service, manifest.work_id)
                ["transcript_chapters"], [0])  # proven once, cached
            time.sleep(0.02)
            corrupt_chunk(service,
                          manifest.chapters[0].transcript_hash,
                          restore_mtime=True)
            # Size and mtime restored; the signature still moved, so
            # the poll re-hashes and drops it instead of trusting it.
            self.assertEqual(
                entry_of(service, manifest.work_id)
                ["transcript_chapters"], [])

    def test_status_poll_does_not_rehash_proven_transcripts(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest = add_work(service, "Provada",
                                [vtt("um"), vtt("dois")])
            self.assertEqual(
                entry_of(service, manifest.work_id)
                ["transcript_chapters"], [0, 1])
            with mock.patch.object(
                    service.store, "get_chunk",
                    wraps=service.store.get_chunk) as reads:
                self.assertEqual(
                    entry_of(service, manifest.work_id)
                    ["transcript_chapters"], [0, 1])
            self.assertEqual(reads.call_count, 0)

    def test_every_work_entry_carries_the_field(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            add_work(service, "Uma", [vtt("um")])
            add_work(service, "Outra", [None])
            works = service.status()["works"]
            self.assertEqual(len(works), 2)
            for work in works:
                self.assertIsInstance(work["transcript_chapters"], list)


@contextmanager
def running_app(service, root):
    from cypheraudio.winlauncher import make_player_server
    Path(root, "index.html").write_text("CypherAudio VOX")
    server = make_player_server(Path(root), "127.0.0.1", 0,
                                network_service=service)
    threading.Thread(target=server.serve_forever,
                     daemon=True).start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()


def raw_request(port, method, path, headers=None, body=None):
    connection = http.client.HTTPConnection("127.0.0.1", port,
                                            timeout=5)
    try:
        connection.request(method, path, body=body,
                           headers=headers or {})
        answer = connection.getresponse()
        return answer.status, dict(answer.getheaders()), answer.read()
    finally:
        connection.close()


class TranscriptEndpointTest(unittest.TestCase):
    def setUp(self):
        self._data = tempfile.TemporaryDirectory()
        self._root = tempfile.TemporaryDirectory()
        self.service = make_service(self._data.name)
        self.first = vtt("Olá, conhecimento que ninguém pode calar.")
        self.third = vtt("Terceiro capítulo, com acentuação.")
        self.manifest = add_work(
            self.service, "Obra ouvida",
            [self.first, None, self.third, vtt("não baixada")],
            present={0, 2})
        self.work_id = self.manifest.work_id
        self._app = running_app(self.service, self._root.name)
        self.port = self._app.__enter__()

    def tearDown(self):
        self._app.__exit__(None, None, None)
        self._root.cleanup()
        self._data.cleanup()

    def get(self, path, **kwargs):
        return raw_request(self.port, "GET", path, **kwargs)

    def test_serves_the_exact_verified_webvtt_bytes(self):
        for index, expected in ((0, self.first), (2, self.third)):
            status, headers, body = self.get(
                f"/api/rede/transcricao/{self.work_id}/{index}")
            self.assertEqual(status, 200)
            self.assertEqual(headers["Content-Type"],
                             "text/vtt; charset=utf-8")
            self.assertEqual(int(headers["Content-Length"]),
                             len(expected))
            self.assertEqual(headers["X-Content-Type-Options"],
                             "nosniff")
            self.assertEqual(headers["Cache-Control"], "no-store")
            self.assertEqual(body, expected)

    def test_absent_undeclared_and_out_of_range_are_honest_404s(self):
        for path in (
                f"/api/rede/transcricao/{self.work_id}/1",   # none
                f"/api/rede/transcricao/{self.work_id}/3",   # absent
                f"/api/rede/transcricao/{self.work_id}/4",   # past end
                f"/api/rede/transcricao/{self.work_id}/9999",
                f"/api/rede/transcricao/{digest(b'desconhecida')}/0",
        ):
            status, headers, body = self.get(path)
            self.assertEqual(status, 404, path)
            self.assertIn("application/json", headers["Content-Type"])
            error = json.loads(body)["erro"]
            self.assertIn("transcrição", error)
            self.assertNotIn(str(self.service.root), error)

    def test_corrupted_bytes_are_never_served(self):
        status, _headers, _body = self.get(
            f"/api/rede/transcricao/{self.work_id}/0")
        self.assertEqual(status, 200)  # proven and cached by status
        entry_of(self.service, self.work_id)
        corrupt_chunk(self.service,
                      self.manifest.chapters[0].transcript_hash,
                      restore_mtime=True)
        # Serving re-verifies every answer, cache or no cache.
        status, _headers, body = self.get(
            f"/api/rede/transcricao/{self.work_id}/0")
        self.assertEqual(status, 404)
        self.assertNotIn(b"XXXX", body)
        self.assertIn("conferência", json.loads(body)["erro"])

    def test_blocked_work_transcript_is_not_served(self):
        self.service.block_work(self.work_id)
        status, _headers, body = self.get(
            f"/api/rede/transcricao/{self.work_id}/0")
        self.assertEqual(status, 404)
        self.assertNotIn(b"WEBVTT", body)
        self.assertNotIn(
            self.work_id,
            [w["work_id"] for w in self.service.status()["works"]])

    def test_malformed_and_traversal_paths_are_clean_404s(self):
        wid = self.work_id
        for path in (
                "/api/rede/transcricao/../0",
                "/api/rede/transcricao/%2e%2e%2f%2e%2e/0",
                f"/api/rede/transcricao/{wid}/../0",
                f"/api/rede/transcricao/{wid.upper()}/0",
                f"/api/rede/transcricao/{wid[:63]}/0",
                f"/api/rede/transcricao/{wid}.json/0",
                f"/api/rede/transcricao/{wid}/-1",
                f"/api/rede/transcricao/{wid}/+0",
                f"/api/rede/transcricao/{wid}/0.0",
                f"/api/rede/transcricao/{wid}/000000",
                f"/api/rede/transcricao/{wid}/" + "9" * 5000,
                f"/api/rede/transcricao/{wid}/%30",
                f"/api/rede/transcricao/{wid}/0%20",
                f"/api/rede/transcricao/{wid}/0/extra",
                f"/api/rede/transcricao/{wid}/0/",
                f"/api/rede/transcricao/{wid}",
                f"/api/rede/transcricao//{wid}/0",
                "/api/rede/transcricao/",
                f"/api/rede/transcricao/{wid}%2f0/0",
        ):
            status, _headers, body = self.get(path)
            self.assertEqual(status, 404, path)
            self.assertNotIn(b"WEBVTT", body, path)
            self.assertIn("erro", json.loads(body), path)

    def test_only_get_on_loopback(self):
        path = f"/api/rede/transcricao/{self.work_id}/0"
        status, _headers, _body = raw_request(
            self.port, "POST", path, body=b"{}",
            headers={"X-VOX": "1",
                     "Content-Type": "application/json"})
        self.assertEqual(status, 404)  # no mutation hides here
        status, _headers, body = self.get(
            path, headers={"Host": "example.invalid"})
        self.assertEqual(status, 403)
        self.assertNotIn(b"WEBVTT", body)

    def test_query_string_does_not_change_the_answer(self):
        status, _headers, body = self.get(
            f"/api/rede/transcricao/{self.work_id}/2?v=1")
        self.assertEqual(status, 200)
        self.assertEqual(body, self.third)


if __name__ == "__main__":
    unittest.main()
