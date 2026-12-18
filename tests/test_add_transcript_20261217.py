"""A transcript can be born with a local work, honestly.

The gap these tests were written against (VOX 1.6.6, 88f28df): the
installed app could show a verified transcript only for a work that
was born with one somewhere else. ``add_audio`` took no transcript,
the add-audio form had no .vtt field, the HTTP route had no way to
carry one, and the CLI ``ingest`` had no flag -- so a person adding
their own recording could never give it a transcript at all.

The contract pinned down here:

* A transcript enters only when the work is created. Its SHA-256
  goes into the signed-by-hash manifest (``transcript_hash``) and
  its exact bytes are stored as an ordinary chunk, so the status,
  the transcript endpoint and replication prove it exactly as they
  prove a downloaded work's transcript. An existing work never
  changes identity: adding the same audio with a transcript is a
  new work, and the old one stays as it was.
* The hash proves the bytes are the ones chosen at creation -- not
  that the text matches the audio, which no hash can know. The
  interface and the docs say so; nothing here pretends otherwise.
* A .vtt that is empty, oversize, not UTF-8, not WebVTT, malformed
  or without a single spoken line is refused in plain words before
  anything is stored: no manifest, no chunks, no half-added work.
* The transcript counts against the same shelf disk cap as the
  audio, and the old raw-audio upload (no transcript declared)
  keeps working byte for byte.
"""

import hashlib
import http.client
import json
import math
import struct
import tempfile
import threading
import unittest
import urllib.parse
import wave
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

from cypheraudio import network as net
from cypheraudio.network import NetworkError, NetworkService

VTT = ("WEBVTT\n\n"
       "00:00.000 --> 00:02.000\n"
       "Olá, conhecimento que ninguém pode calar.\n\n"
       "00:02.000 --> 00:04.000\n"
       "Segunda fala, com acentuação.\n").encode("utf-8")


def make_service(data_dir):
    return NetworkService(
        data_dir, node_port=0, lan_port=0, sync_interval=3600,
        enable_dht=False, enable_upnp=False, enable_lan=False,
        seed_starter=False)


def write_tone(path, seconds=3, freq=440):
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(b"".join(
            struct.pack("<h", int(8000 * math.sin(i * freq / 8000)))
            for i in range(8000 * seconds)))
    return path


def entry_of(service, work_id):
    for work in service.status()["works"]:
        if work["work_id"] == work_id:
            return work
    raise AssertionError(f"work {work_id} not in the status")


class AddAudioTranscriptTest(unittest.TestCase):
    def setUp(self):
        self._data = tempfile.TemporaryDirectory()
        self.service = make_service(self._data.name)
        self.audio = write_tone(Path(self._data.name) / "aula.wav")

    def tearDown(self):
        self._data.cleanup()

    def add(self, **extra):
        return self.service.add_audio(
            self.audio, title="Aula", author="Autora",
            license_text="CC0", **extra)

    def test_transcript_is_born_in_the_manifest_and_proven(self):
        work_id = self.add(transcript=VTT)
        manifest = self.service._manifest_of(work_id)
        self.assertEqual(
            manifest.chapters[0].transcript_hash,
            hashlib.sha256(VTT).hexdigest())
        self.assertEqual(
            entry_of(self.service, work_id)["transcript_chapters"], [0])
        self.assertEqual(self.service.transcript_bytes(work_id, 0), VTT)
        # The work really plays too: the transcript did not displace
        # the audio on the way in.
        self.assertTrue(self.service.work_complete(work_id))
        self.assertIsNotNone(self.service.chapter_file(work_id, 0))

    def test_exact_bytes_survive_bom_and_crlf(self):
        raw = b"\xef\xbb\xbf" + VTT.replace(b"\n", b"\r\n")
        work_id = self.add(transcript=raw)
        self.assertEqual(self.service.transcript_bytes(work_id, 0), raw)

    def test_without_a_transcript_nothing_changes(self):
        work_id = self.add()
        manifest = self.service._manifest_of(work_id)
        self.assertIsNone(manifest.chapters[0].transcript_hash)
        self.assertEqual(
            entry_of(self.service, work_id)["transcript_chapters"], [])
        self.assertIsNone(self.service.transcript_bytes(work_id, 0))

    def test_an_existing_work_never_changes_identity(self):
        plain = self.add()
        before = self.service._manifest_of(plain).to_dict()
        spoken = self.add(transcript=VTT)
        self.assertNotEqual(plain, spoken)
        # The old work is untouched, the new one carries the text,
        # and both stand on the shelf under their own ids.
        self.assertEqual(self.service._manifest_of(plain).to_dict(),
                         before)
        self.assertIsNone(
            self.service._manifest_of(plain).chapters[0].transcript_hash)
        self.assertEqual(
            entry_of(self.service, spoken)["transcript_chapters"], [0])
        self.assertEqual(
            entry_of(self.service, plain)["transcript_chapters"], [])

    def test_a_bad_vtt_stores_nothing_and_says_what_to_do(self):
        cases = [
            (b"", "vazia"),
            # A backwards .srt (a good one is welcome now; see
            # test_srt_transcript_20261217.py).
            ("1\n00:00:05,000 --> 00:00:02,000\nLegenda SRT.\n"
             .encode(), "SRT"),
            (b"isto e um texto comum, sem tempos\n", "WebVTT"),
            (b"WEBVTT\n", "nenhuma fala"),
            (b"WEBVTT\n\n00:00.000 --> 00:01.000\n", "nenhuma fala"),
            (b"WEBVTT\n\nquando --> depois\nFala.\n", "WebVTT"),
            (b"WEBVTT\n\n00:05.000 --> 00:01.000\nFala ao contrario.\n",
             "WebVTT"),
            (b"WEBVTT\n\n00:00.000 --> 00:01.000\nFala \x00\xff quebrada.\n",
             "UTF-8"),
            (b"WEBVTT\n" + b"x" * (4 * 1024 * 1024), "4 MB"),
        ]
        for raw, word in cases:
            with self.subTest(word=word, head=raw[:24]):
                with self.assertRaises(NetworkError) as caught:
                    self.add(transcript=raw)
                message = str(caught.exception)
                self.assertIn("transcrição", message)
                self.assertIn(word, message)
                self.assertIn("Nada foi guardado", message)
                # Nothing half-added: no manifest, no chunk, no own
                # work, no playable copy.
                self.assertEqual(self.service.store.manifest_ids(), [])
                self.assertEqual(self.service.store.chunk_hashes(), [])
                self.assertEqual(self.service.own_work_ids, set())
        # And the same audio still goes in once the text is fixed.
        work_id = self.add(transcript=VTT)
        self.assertEqual(self.service.transcript_bytes(work_id, 0), VTT)

    def test_the_transcript_counts_against_the_disk_cap(self):
        # A transcript big enough that no manifest spelling can hide
        # it: a cap with room for the audio chunk, the playable copy
        # and the manifest, but not the text, must refuse; the same
        # cap plus the text's own bytes must accept.
        big = ("WEBVTT\n\n" + "\n\n".join(
            f"00:{i // 60:02d}:{i % 60:02d}.000 --> "
            f"00:{i // 60:02d}:{i % 60:02d}.500\nFala numero {i}."
            for i in range(300)) + "\n").encode()
        first = self.add(transcript=big)
        manifest = self.service._manifest_of(first)
        size = self.audio.stat().st_size
        without_text = (2 * size + 1000
                        + len(json.dumps(manifest.to_dict()).encode()))
        self.assertGreater(len(big), 5000)
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            self.assertEqual(service._disk_used_bytes(), 0)
            with mock.patch.object(net, "MAX_STORE_BYTES",
                                   without_text):
                with self.assertRaises(NetworkError) as caught:
                    service.add_audio(
                        self.audio, title="Aula", author="Autora",
                        license_text="CC0", transcript=big)
            self.assertIn("espaço", str(caught.exception))
            self.assertEqual(service.store.manifest_ids(), [])
            self.assertEqual(service.store.chunk_hashes(), [])
            with mock.patch.object(net, "MAX_STORE_BYTES",
                                   without_text + len(big)):
                work_id = service.add_audio(
                    self.audio, title="Aula", author="Autora",
                    license_text="CC0", transcript=big)
            self.assertEqual(service.transcript_bytes(work_id, 0), big)

    def test_a_corrupted_held_chunk_is_healed_by_the_exact_bytes(self):
        work_id = self.add(transcript=VTT)
        digest = hashlib.sha256(VTT).hexdigest()
        path = self.service.root / "node" / "chunks" / digest
        path.write_bytes(b"X" * len(VTT))
        self.assertIsNone(self.service.transcript_bytes(work_id, 0))
        # The person still has the file: adding the audio again with
        # the same transcript stores the proven bytes, never trusts
        # the corrupted chunk just because a file sits there.
        again = self.add(transcript=VTT)
        self.assertEqual(self.service.transcript_bytes(again, 0), VTT)
        self.assertEqual(self.service.transcript_bytes(work_id, 0), VTT)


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


def raw_request(port, method, path, headers=None, body=None):
    connection = http.client.HTTPConnection("127.0.0.1", port,
                                            timeout=10)
    try:
        connection.request(method, path, body=body,
                           headers=headers or {})
        answer = connection.getresponse()
        return answer.status, dict(answer.getheaders()), answer.read()
    finally:
        connection.close()


class AddAudioHttpTest(unittest.TestCase):
    """The real loopback app: transcript first in the body, its byte
    count declared, then the audio -- one request, so the browser's
    real sent percentage still covers the whole thing."""

    def setUp(self):
        self._data = tempfile.TemporaryDirectory()
        self._root = tempfile.TemporaryDirectory()
        self.service = make_service(self._data.name)
        self.audio = write_tone(
            Path(self._data.name) / "aula.wav").read_bytes()
        self._app = running_app(self.service, self._root.name)
        self.port = self._app.__enter__()

    def tearDown(self):
        self._app.__exit__(None, None, None)
        self._root.cleanup()
        self._data.cleanup()

    def post(self, body, extra=""):
        query = urllib.parse.urlencode(
            {"titulo": "Aula", "autor": "Autora", "licenca": "CC0"})
        return raw_request(
            self.port, "POST",
            f"/api/rede/adicionar-audio?{query}{extra}",
            headers={"X-VOX": "1"}, body=body)

    def test_loopback_round_trip_and_tamper_refusal(self):
        status, _headers, body = self.post(
            VTT + self.audio, f"&transcricao_bytes={len(VTT)}")
        self.assertEqual(status, 200, body)
        answer = json.loads(body)
        work_id = answer["work_id"]
        entry = [w for w in answer["status"]["works"]
                 if w["work_id"] == work_id][0]
        self.assertEqual(entry["transcript_chapters"], [0])
        status, headers, body = raw_request(
            self.port, "GET", f"/api/rede/transcricao/{work_id}/0")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"],
                         "text/vtt; charset=utf-8")
        self.assertEqual(body, VTT)  # byte for byte
        # The audio that followed the transcript is the real audio.
        status, _headers, body = raw_request(
            self.port, "GET", f"/api/rede/audio/{work_id}/0")
        self.assertEqual(status, 200)
        self.assertEqual(body, self.audio)
        # Tamper with the stored bytes: the endpoint refuses them.
        digest = hashlib.sha256(VTT).hexdigest()
        (self.service.root / "node" / "chunks" / digest).write_bytes(
            b"WEBVTT\n\n00:00.000 --> 00:01.000\nTexto trocado.\n")
        status, _headers, body = raw_request(
            self.port, "GET", f"/api/rede/transcricao/{work_id}/0")
        self.assertEqual(status, 404)
        self.assertNotIn("trocado".encode(), body)

    def test_the_old_raw_audio_upload_still_works(self):
        status, _headers, body = self.post(self.audio)
        self.assertEqual(status, 200, body)
        work_id = json.loads(body)["work_id"]
        self.assertEqual(
            entry_of(self.service, work_id)["transcript_chapters"], [])
        status, _headers, body = raw_request(
            self.port, "GET", f"/api/rede/audio/{work_id}/0")
        self.assertEqual((status, body), (200, self.audio))

    def test_a_bad_vtt_over_http_is_a_plain_400_and_stores_nothing(self):
        bad = b"1\n00:00:05,000 --> 00:00:02,000\nLegenda SRT.\n"
        status, _headers, body = self.post(
            bad + self.audio, f"&transcricao_bytes={len(bad)}")
        self.assertEqual(status, 400)
        error = json.loads(body)["erro"]
        self.assertIn("WebVTT", error)
        self.assertIn("Nada foi guardado", error)
        self.assertEqual(self.service.store.manifest_ids(), [])
        self.assertEqual(self.service.store.chunk_hashes(), [])
        # No upload temporary left behind either.
        self.assertEqual(
            list(self.service.root.glob(".upload-*.tmp")), [])

    def test_a_lying_byte_count_is_refused_cleanly(self):
        total = len(VTT) + len(self.audio)
        for declared in ("abc", "-1", "+5", "1.5", "99999999",
                         str(total), str(total + 1),
                         str(4 * 1024 * 1024 + 1), "9" * 500):
            with self.subTest(declared=declared[:20]):
                status, _headers, body = self.post(
                    VTT + self.audio,
                    f"&transcricao_bytes={declared}")
                self.assertEqual(status, 400, body)
                # The refusal names the transcript, not some later
                # accident of the shifted audio bytes.
                self.assertIn("transcrição", json.loads(body)["erro"])
                self.assertEqual(self.service.store.manifest_ids(), [])


class TranscriptReplicationTest(unittest.TestCase):
    def test_a_locally_born_transcript_downloads_verified(self):
        dirs = [tempfile.TemporaryDirectory() for _ in range(2)]
        services = [make_service(d.name) for d in dirs]
        try:
            a, b = services
            for service in services:
                service.set_enabled(True)
            audio = write_tone(Path(dirs[0].name) / "aula.wav")
            work_id = a.add_audio(
                audio, title="Aula", author="Autora",
                license_text="CC0", transcript=VTT)
            b.add_manual_peer(f"http://127.0.0.1:{a.actual_node_port()}")
            b.sync_now()
            b.download_work(work_id)
            self.assertEqual(
                entry_of(b, work_id)["transcript_chapters"], [0])
            self.assertEqual(b.transcript_bytes(work_id, 0), VTT)
        finally:
            for service in services:
                service.set_enabled(False)
            for directory in dirs:
                directory.cleanup()


class CliIngestTranscriptTest(unittest.TestCase):
    def run_cli(self, argv):
        from cypheraudio.cli import main
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_ingest_with_a_transcript_verifies_whole(self):
        with tempfile.TemporaryDirectory() as data:
            root = Path(data)
            audio = write_tone(root / "aula.wav")
            vtt = root / "aula.vtt"
            vtt.write_bytes(VTT)
            node = root / "node"
            code, out, err = self.run_cli([
                "ingest", str(audio), "--title", "Aula",
                "--author", "Autora", "--license", "CC0",
                "--out", str(node), "--transcript", str(vtt)])
            self.assertEqual(code, 0, err)
            self.assertIn("transcript", out)
            manifest = json.loads(
                (node / "manifest.json").read_text(encoding="utf-8"))
            digest = hashlib.sha256(VTT).hexdigest()
            self.assertEqual(
                manifest["chapters"][0]["transcript_hash"], digest)
            # Both copies, exact bytes: the loose file a person opens
            # and the chunk that replicates.
            self.assertEqual(
                (node / "transcripts" / "chapter-1.vtt").read_bytes(),
                VTT)
            self.assertEqual((node / "chunks" / digest).read_bytes(),
                             VTT)
            code, out, err = self.run_cli([
                "verify", str(node / "manifest.json"),
                "--root", str(node)])
            self.assertEqual(code, 0, err)
            self.assertIn("transcripts: 1", out)

    def test_ingest_refuses_a_bad_transcript_before_storing(self):
        with tempfile.TemporaryDirectory() as data:
            root = Path(data)
            audio = write_tone(root / "aula.wav")
            bad = root / "aula.srt"
            bad.write_text(
                "1\n00:00:05,000 --> 00:00:02,000\nLegenda SRT.\n",
                encoding="utf-8")
            node = root / "node"
            code, _out, err = self.run_cli([
                "ingest", str(audio), "--title", "Aula",
                "--author", "Autora", "--license", "CC0",
                "--out", str(node), "--transcript", str(bad)])
            self.assertEqual(code, 1)
            self.assertIn("WebVTT", err)
            self.assertFalse((node / "manifest.json").exists())
            code, _out, err = self.run_cli([
                "ingest", str(audio), "--title", "Aula",
                "--author", "Autora", "--license", "CC0",
                "--out", str(node),
                "--transcript", str(root / "sumiu.vtt")])
            self.assertEqual(code, 1)
            self.assertIn("not found", err)
            self.assertFalse((node / "manifest.json").exists())


if __name__ == "__main__":
    unittest.main()
