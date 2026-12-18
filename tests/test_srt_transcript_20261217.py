"""A real .srt transcript can be born with a local work.

The gap (VOX 1.6.7, 6967d0b, reproduced before the fix): a work
could be born with a WebVTT transcript, but the file a person
usually actually has -- an .srt -- was refused by the app, the
form and the command line with instructions to convert it
somewhere else.

The contract pinned down here:

* SRT is converted to WebVTT deterministically BEFORE any hash or
  manifest exists, so the manifest proves the converted transcript
  that is stored and replicated. A .vtt stays byte for byte, so no
  existing identity changes. Neither hash ever claims the text
  matches the audio.
* The spellings real tools produce are read (BOM, CRLF, missing or
  wrong indexes, one-digit or omitted hours, short fractions,
  several lines, formatting tags, positioning, empty cues, a
  missing blank line); what would have to be guessed is refused
  plainly and stores nothing (backwards or malformed timings,
  plain text, binary bytes, no spoken line, over the
  caps as chosen or as stored).
* Spoken markup stays words: ``<script>`` said aloud can never
  become markup or a forged timing line in the stored WebVTT.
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
from cypheraudio.transcript import (
    MAX_TRANSCRIPT_BYTES, WebVTTError, checked_transcript, parse_srt,
    parse_vtt, search, srt_to_webvtt)

SRT = ("1\n00:00:01,000 --> 00:00:03,500\n"
       "O coração aprende ouvindo.\n\n"
       "2\n00:00:04,000 --> 00:00:06,000\n"
       "Segunda fala.\n").encode("utf-8")
WANTED = ("WEBVTT\n\n"
          "00:00:01.000 --> 00:00:03.500\n"
          "O coração aprende ouvindo.\n\n"
          "00:00:04.000 --> 00:00:06.000\n"
          "Segunda fala.\n").encode("utf-8")
VTT = ("WEBVTT\r\n\r\n00:00.000 --> 00:02.000 align:start\r\n"
       "Fala exata.\r\n").encode("utf-8")


def make_service(data_dir):
    return NetworkService(
        data_dir, node_port=0, lan_port=0, sync_interval=3600,
        enable_dht=False, enable_upnp=False, enable_lan=False,
        seed_starter=False)


def write_tone(path, seconds=3):
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(b"".join(
            struct.pack("<h", int(8000 * math.sin(i * 440 / 8000)))
            for i in range(8000 * seconds)))
    return path


class ConverterTest(unittest.TestCase):
    def test_plain_srt_converts_to_the_exact_webvtt(self):
        self.assertEqual(checked_transcript(SRT), (WANTED, "srt"))
        # Deterministic: the same file, the same bytes, every time.
        self.assertEqual(checked_transcript(SRT)[0], WANTED)

    def test_a_vtt_is_kept_byte_for_byte(self):
        raw = b"\xef\xbb\xbf" + VTT
        self.assertEqual(checked_transcript(raw), (raw, "webvtt"))

    def test_the_spellings_real_tools_produce(self):
        raw = ("﻿7\r\n"                      # BOM, CRLF, wrong index
               "0:00:01,5 --> 0:00:03,500 X1:10 X2:600 Y1:20 Y2:50\r\n"
               "{\\an8}<i>O <b>coração</b></i> <u>aprende</u>\r\n"
               "<font color=\"#fff\">segunda linha</font><br>terceira\r\n"
               "\r\n"
               "00:04,05 --> 00:05,000\r\n"     # no index, no hours
               "Sem número.\r\n"
               "3\r\n"                          # no blank line
               "00:00:06,000 --> 00:00:07,000\r\n"
               "Colada na anterior.\r\n"
               "\r\n"
               "4\r\n00:00:08,000 --> 00:00:09,000\r\n\r\n"  # no words
               "5\r\n01:02:03,250 --> 01:02:04,000\r\n"
               "Uma hora depois.\r\n").encode("utf-8")
        stored, kind = checked_transcript(raw)
        self.assertEqual(kind, "srt")
        cues = parse_vtt(stored.decode("utf-8"))
        self.assertEqual(
            [(c.start, c.end, c.text) for c in cues],
            [(1.5, 3.5, "O coração aprende segunda linha terceira"),
             (4.05, 5.0, "Sem número."),
             (6.0, 7.0, "Colada na anterior."),
             (3723.25, 3724.0, "Uma hora depois.")])
        # No drawing instruction survived into the stored text.
        for junk in (b"<i>", b"<font", b"X1:", b"an8"):
            self.assertNotIn(junk, stored)

    def test_cues_out_of_order_are_sorted_and_voice_kept(self):
        stored = srt_to_webvtt(
            "1\n00:00:09,000 --> 00:00:10,000\nDepois.\n\n"
            "2\n00:00:01,000 --> 00:00:02,000\n<v Maria>Antes.\n")
        cues = parse_vtt(stored)
        self.assertEqual([c.text for c in cues], ["Antes.", "Depois."])
        self.assertEqual(cues[0].speaker, "Maria")

    def test_spoken_markup_stays_words_never_markup(self):
        stored, _ = checked_transcript(
            ("1\n00:00:01,000 --> 00:00:02,000\n"
             "Ele disse &lt;script&gt;alert(1)&lt;/script&gt; "
             "e --&gt; e a &amp; b.\n\n"
             "2\n00:00:03,000 --> 00:00:04,000\n"
             "<script>alert(2)</script>Fala.\n").encode("utf-8"))
        text = stored.decode("utf-8")
        self.assertNotIn("<script>", text)
        self.assertEqual(text.count("-->"), 2)  # only the timings
        cues = parse_vtt(text)
        self.assertEqual(
            cues[0].text,
            "Ele disse <script>alert(1)</script> e --> e a & b.")
        self.assertEqual(cues[1].text, "alert(2)Fala.")

    def test_search_without_accents_finds_the_moment(self):
        stored, _ = checked_transcript(SRT)
        found = search(parse_vtt(stored.decode("utf-8")), "CORACAO")
        self.assertEqual([(f["start"], f["timestamp"]) for f in found],
                         [(1.0, "0:01")])

    def test_what_would_be_guessed_is_refused_by_reason(self):
        cases = [
            (b"", "empty"),
            (b"texto comum, sem tempos\n", "malformed"),
            ("1\n00:00:05,000 --> 00:00:01,000\nAo contrário.\n"
             .encode(), "malformed"),
            (b"1\n00:00:75,000 --> 00:01:20,000\nSegundos.\n",
             "malformed"),
            (b"1\n00:00:01.000 --> 00:00:02,000\nPonto.\n", "malformed"),
            (b"1\nquando --> depois\nFala.\n", "malformed"),
            (b"WEBVTT\n\n00:05.000 --> 00:01.000\nFala.\n", "malformed"),
            # Latin-1/Windows-1252 is welcome now (see
            # test_transcript_encoding_20261218.py); binary is not.
            (b"1\n00:00:01,000 --> 00:00:02,000\nFala \x00\xff.\n",
             "not_utf8"),
            (b"1\n00:00:01,000 --> 00:00:02,000\n\n", "no_cues"),
            (b"1\n00:00:01,000 --> 00:00:02,000\n<i></i>\n", "no_cues"),
            (b"x" * (MAX_TRANSCRIPT_BYTES + 1), "too_large"),
            # One cue past the spoken-words cap of the strict parser.
            (("1\n00:00:01,000 --> 00:00:02,000\n" + "a" * 10001 + "\n")
             .encode(), "malformed"),
        ]
        for raw, reason in cases:
            with self.subTest(reason=reason, head=raw[:30]):
                with self.assertRaises(WebVTTError) as caught:
                    checked_transcript(raw)
                self.assertEqual(caught.exception.reason, reason)

    def test_escaping_cannot_smuggle_past_the_stored_cap(self):
        # Under the cap as chosen, over it once every spoken & is
        # escaped: the stored chunk ceiling is the one that counts.
        raw = "".join(
            f"{i}\n{i // 3600:02d}:{i // 60 % 60:02d}:{i % 60:02d},000"
            f" --> {i // 3600:02d}:{i // 60 % 60:02d}:{i % 60:02d},500\n"
            + "& " * 900 + "\n\n"
            for i in range(1, 900)).encode("utf-8")
        self.assertLess(len(raw), MAX_TRANSCRIPT_BYTES)
        with self.assertRaises(WebVTTError) as caught:
            checked_transcript(raw)
        self.assertEqual(caught.exception.reason, "too_large")

    def test_parse_srt_strictness_kept(self):
        # The old parser contract: comma only, never a guessed time.
        for bad in ("1\n00:00:04.500 --> 00:00:09.000\nTexto.\n",
                    "1\nIsto não é uma legenda.\n",
                    "1\n00:00:10,000 --> 00:00:05,000\nTexto.\n"):
            with self.subTest(bad=bad[:30]):
                with self.assertRaises(ValueError):
                    parse_srt(bad)
        self.assertEqual(parse_srt(""), [])


class AddAudioSrtTest(unittest.TestCase):
    def setUp(self):
        self._data = tempfile.TemporaryDirectory()
        self.service = make_service(self._data.name)
        self.audio = write_tone(Path(self._data.name) / "aula.wav")
        # Identity carries created_at to the second: without a
        # frozen clock, two adds straddling a second boundary on a
        # loaded machine are different works and the determinism
        # check below fails on the clock, not on the conversion.
        clock = mock.patch.object(
            net, "_iso_now", lambda: "2026-12-17T00:00:00Z")
        clock.start()
        self.addCleanup(clock.stop)

    def tearDown(self):
        self._data.cleanup()

    def add(self, **extra):
        return self.service.add_audio(
            self.audio, title="Aula", author="Autora",
            license_text="CC0", **extra)

    def test_the_manifest_proves_the_converted_transcript(self):
        plain = self.add()
        before = self.service._manifest_of(plain).to_dict()
        work_id = self.add(transcript=SRT)
        self.assertNotEqual(plain, work_id)
        self.assertEqual(self.service._manifest_of(plain).to_dict(),
                         before)  # the existing work never changed
        manifest = self.service._manifest_of(work_id)
        self.assertEqual(manifest.chapters[0].transcript_hash,
                         hashlib.sha256(WANTED).hexdigest())
        entry = [w for w in self.service.status()["works"]
                 if w["work_id"] == work_id][0]
        self.assertEqual(entry["transcript_chapters"], [0])
        self.assertEqual(self.service.transcript_bytes(work_id, 0),
                         WANTED)
        self.assertTrue(self.service.work_complete(work_id))
        # The same words chosen as that exact .vtt are the same work:
        # conversion is deterministic, identity included.
        self.assertEqual(self.add(transcript=WANTED), work_id)

    def test_a_bad_srt_stores_nothing_and_says_it_plainly(self):
        for raw, word in [
                ("1\n00:00:05,000 --> 00:00:01,000\nAo contrário.\n"
                 .encode(), "fim nunca antes do começo"),
                (b"1\n00:00:01,000 --> 00:00:02,000\nFala \x00\xff.\n",
                 "UTF-8"),
                (b"texto sem tempos\n", "SRT")]:
            with self.subTest(word=word):
                with self.assertRaises(NetworkError) as caught:
                    self.add(transcript=raw)
                self.assertIn(word, str(caught.exception))
                self.assertIn("Nada foi guardado", str(caught.exception))
                self.assertEqual(self.service.store.manifest_ids(), [])
                self.assertEqual(self.service.store.chunk_hashes(), [])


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


class LoopbackSrtTest(unittest.TestCase):
    """The real loopback app, the way the form sends it: the .srt
    first in the body, its byte count declared, then the audio."""

    def test_srt_round_trip_search_and_audio(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as root:
            service = make_service(data)
            audio = write_tone(Path(data) / "aula.wav").read_bytes()
            with running_app(service, root) as port:
                query = urllib.parse.urlencode(
                    {"titulo": "Aula", "autor": "Autora",
                     "licenca": "CC0"})
                status, _h, body = raw_request(
                    port, "POST",
                    f"/api/rede/adicionar-audio?{query}"
                    f"&transcricao_bytes={len(SRT)}",
                    headers={"X-VOX": "1"}, body=SRT + audio)
                self.assertEqual(status, 200, body)
                answer = json.loads(body)
                work_id = answer["work_id"]
                entry = [w for w in answer["status"]["works"]
                         if w["work_id"] == work_id][0]
                self.assertEqual(entry["transcript_chapters"], [0])
                status, headers, body = raw_request(
                    port, "GET", f"/api/rede/transcricao/{work_id}/0")
                self.assertEqual(status, 200)
                self.assertEqual(headers["Content-Type"],
                                 "text/vtt; charset=utf-8")
                self.assertEqual(body, WANTED)  # converted, proven
                found = search(parse_vtt(body.decode("utf-8")),
                               "coracao")
                self.assertEqual([f["start"] for f in found], [1.0])
                status, _h, body = raw_request(
                    port, "GET", f"/api/rede/audio/{work_id}/0")
                self.assertEqual((status, body), (200, audio))
                # A backwards .srt over the same route: plain 400,
                # nothing new stored.
                bad = ("1\n00:00:05,000 --> 00:00:01,000\nNão.\n"
                       .encode("utf-8"))
                held = service.store.manifest_ids()
                status, _h, body = raw_request(
                    port, "POST",
                    f"/api/rede/adicionar-audio?{query}"
                    f"&transcricao_bytes={len(bad)}",
                    headers={"X-VOX": "1"}, body=bad + audio)
                self.assertEqual(status, 400)
                self.assertIn("Nada foi guardado",
                              json.loads(body)["erro"])
                self.assertEqual(service.store.manifest_ids(), held)


class CliSrtTest(unittest.TestCase):
    def run_cli(self, argv):
        from cypheraudio.cli import main
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_ingest_an_srt_verifies_whole(self):
        with tempfile.TemporaryDirectory() as data:
            root = Path(data)
            audio = write_tone(root / "aula.wav")
            srt = root / "aula.srt"
            srt.write_bytes(SRT)
            node = root / "node"
            code, out, err = self.run_cli([
                "ingest", str(audio), "--title", "Aula",
                "--author", "Autora", "--license", "CC0",
                "--out", str(node), "--transcript", str(srt)])
            self.assertEqual(code, 0, err)
            self.assertIn("SRT converted to WebVTT", out)
            self.assertIn("never that the text matches", out)
            manifest = json.loads(
                (node / "manifest.json").read_text(encoding="utf-8"))
            digest = hashlib.sha256(WANTED).hexdigest()
            self.assertEqual(
                manifest["chapters"][0]["transcript_hash"], digest)
            self.assertEqual(
                (node / "transcripts" / "chapter-1.vtt").read_bytes(),
                WANTED)
            self.assertEqual((node / "chunks" / digest).read_bytes(),
                             WANTED)
            code, out, err = self.run_cli([
                "verify", str(node / "manifest.json"),
                "--root", str(node)])
            self.assertEqual(code, 0, err)
            self.assertIn("transcripts: 1", out)


if __name__ == "__main__":
    unittest.main()
