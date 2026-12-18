"""A Brazilian .srt saved in Windows-1252 is a transcript, not an error.

The gap (VOX 1.6.14, 7b443e3, reproduced before the fix): subtitle
tools on Windows very often save Portuguese in Windows-1252/Latin-1,
and every way in refused it -- ingest and the app backend with
"not UTF-8", the command line search worse: ``errors="replace"``
turned every accent into U+FFFD and then answered "No matches" for
``coracao`` in a file plainly saying ``coração``.

The contract pinned down here, against literal expected text:

* Valid UTF-8 always wins and is identical, BOM included; a UTF-8
  .vtt stays byte for byte, so no existing identity changes.
* Only plausible Windows-1252 text is read as such (accents, curly
  quotes 0x93/0x94, em dash), normalized to UTF-8 BEFORE any hash:
  stored bytes are always UTF-8, and the same words in either
  encoding are the same bytes, the same hash, the same work.
* Binary, control bytes, undefined Windows-1252 bytes, UTF-16, a
  damaged file behind a UTF-8 BOM, and UTF-8 with a truncated
  character are refused plainly -- never silently mojibaked.
  Printable nonsense and plain text still fail the strict parsers.
* Caps hold as chosen and as stored: re-encoding accents cannot
  smuggle a transcript past the one-chunk ceiling.
* Hash-bound bytes after the gate (bundle, node, player) stay
  strict UTF-8 by design; normalization happens once, at birth.
"""

import contextlib
import hashlib
import io
import math
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

from cypheraudio import network as net
from cypheraudio.cli import main
from cypheraudio.network import NetworkError, NetworkService
from cypheraudio.transcript import (
    MAX_TRANSCRIPT_BYTES, WebVTTError, checked_transcript,
    decode_transcript, parse_vtt, search)

SRT_TEXT = ("1\r\n00:00:01,000 --> 00:00:03,500\r\n"
            "“O coração da ação” — lição, ônibus, você.\r\n\r\n"
            "2\r\n00:00:04,000 --> 00:00:06,000\r\n"
            "Açaí e pão de açúcar.\r\n")
# The literal oracle: what a person reads, not what the code emits.
WANTED = ("WEBVTT\n\n"
          "00:00:01.000 --> 00:00:03.500\n"
          "“O coração da ação” — lição, ônibus, você.\n\n"
          "00:00:04.000 --> 00:00:06.000\n"
          "Açaí e pão de açúcar.\n").encode("utf-8")
VTT_TEXT = ("WEBVTT\r\n\r\nNOTE coração do curador\r\n\r\n"
            "00:01.000 --> 00:03.000 align:start\r\n"
            "Coração e lição — “aspas”.\r\n")


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


class DecoderTest(unittest.TestCase):
    def test_cp1252_srt_reads_as_its_words(self):
        raw = SRT_TEXT.encode("cp1252")
        self.assertTrue(all(b in raw for b in (0x93, 0x94, 0x97, 0xE7)))
        self.assertEqual(decode_transcript(raw), (SRT_TEXT, "cp1252"))
        self.assertEqual(checked_transcript(raw), (WANTED, "srt"))

    def test_search_without_accents_finds_the_moment(self):
        stored, _ = checked_transcript(SRT_TEXT.encode("cp1252"))
        cues = parse_vtt(stored.decode("utf-8"))
        for query, start in (("CORACAO", 1.0), ("onibus", 1.0),
                             ("acai", 4.0), ("açúcar", 4.0)):
            with self.subTest(query=query):
                found = search(cues, query)
                self.assertEqual([f["start"] for f in found], [start])

    def test_identity_follows_the_words_not_the_encoding(self):
        # Same SRT either way: same stored bytes, same hash, so a
        # re-save in another encoding never births a duplicate work.
        utf8 = checked_transcript(SRT_TEXT.encode("utf-8"))[0]
        cp1252 = checked_transcript(SRT_TEXT.encode("cp1252"))[0]
        self.assertEqual(utf8, WANTED)
        self.assertEqual(cp1252, WANTED)
        self.assertEqual(hashlib.sha256(cp1252).hexdigest(),
                         hashlib.sha256(utf8).hexdigest())
        # Strict Latin-1 (no smart punctuation) lands in the same place.
        plain = SRT_TEXT.replace("“", '"').replace("”", '"') \
                        .replace("—", "-")
        self.assertEqual(checked_transcript(plain.encode("latin-1"))[0],
                         checked_transcript(plain.encode("utf-8"))[0])
        # Same .vtt text either way, comments/settings/CRLF untouched.
        self.assertEqual(checked_transcript(VTT_TEXT.encode("cp1252")),
                         (VTT_TEXT.encode("utf-8"), "webvtt"))
        # The kept exception: a UTF-8 BOM stays byte for byte, as it
        # always did, so that identity differs while the cues agree.
        bom = b"\xef\xbb\xbf" + VTT_TEXT.encode("utf-8")
        self.assertEqual(checked_transcript(bom), (bom, "webvtt"))
        self.assertEqual(parse_vtt(bom.decode("utf-8")),
                         parse_vtt(VTT_TEXT))

    def test_valid_utf8_always_wins(self):
        # Even UTF-8 that spells mojibake on purpose is UTF-8.
        text = "WEBVTT\n\n00:01.000 --> 00:02.000\ncoraÃ§Ã£o citado.\n"
        raw = text.encode("utf-8")
        self.assertEqual(decode_transcript(raw), (text, "utf-8"))
        self.assertEqual(checked_transcript(raw), (raw, "webvtt"))
        self.assertEqual(decode_transcript(b"plain ascii\n"),
                         ("plain ascii\n", "utf-8"))

    def test_an_accidental_utf8_pair_does_not_sink_real_cp1252(self):
        # "É—" in cp1252 is C9 97, one valid UTF-8 sequence by
        # accident; the stray accents around it tell the truth.
        text = ("1\n00:00:01,000 --> 00:00:02,000\n"
                "É— coração, lição, ação, ônibus.\n")
        stored, _ = checked_transcript(text.encode("cp1252"))
        self.assertIn("É— coração, lição, ação, ônibus.",
                      stored.decode("utf-8"))

    def test_what_is_not_text_is_refused_never_mojibaked(self):
        srt = SRT_TEXT.encode("cp1252")
        utf8 = SRT_TEXT.encode("utf-8")
        cases = [
            # Binary wearing a transcript's clothes, and bare binary.
            (b"1\n00:00:01,000 --> 00:00:02,000\nFala \x00\xff.\n",
             "not_utf8"),
            (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + bytes(range(256)),
             "not_utf8"),
            (srt.replace(b"voc", b"vo\x07c"), "not_utf8"),   # bell
            (srt.replace(b"voc", b"vo\x1bc"), "not_utf8"),   # escape
            (srt.replace(b"voc", b"vo\x81c"), "not_utf8"),   # undefined
            (SRT_TEXT.encode("utf-16"), "not_utf8"),
            (b"\xef\xbb\xbf" + srt, "not_utf8"),  # BOM declared UTF-8
            # UTF-8 with the last accent truncated: many valid
            # sequences, one stray byte. Refused, not coraÃ§Ã£o.
            ((SRT_TEXT.rstrip() + " ç").encode("utf-8")[:-1], "not_utf8"),
            # UTF-8 with one Latin-1 byte mixed in is damaged, not cp1252.
            (utf8 + b"\xe7", "not_utf8"),
            (b"", "empty"),
            # Printable, accented, and still not a transcript.
            ("coração sem tempos, lição comum.\n".encode("cp1252"),
             "malformed"),
            (bytes(range(0xA1, 0xFF)) + b"\n", "malformed"),
            ("WEBVTT\n\nNOTE só coração, nenhuma fala\n".encode("cp1252"),
             "no_cues"),
            (("1\n00:00:05,000 --> 00:00:01,000\nAo contrário.\n")
             .encode("cp1252"), "malformed"),
            (b"x" * (MAX_TRANSCRIPT_BYTES + 1), "too_large"),
        ]
        for raw, reason in cases:
            with self.subTest(reason=reason, head=raw[:24]):
                with self.assertRaises(WebVTTError) as caught:
                    checked_transcript(raw)
                self.assertEqual(caught.exception.reason, reason)

    def test_reencoding_cannot_smuggle_past_the_stored_cap(self):
        # Under the cap as chosen in cp1252, over it as UTF-8: every
        # ç grows a byte, and the stored chunk ceiling counts.
        cues = "".join(
            f"{i // 3600:02d}:{i // 60 % 60:02d}:{i % 60:02d}.000"
            f" --> {i // 3600:02d}:{i // 60 % 60:02d}:{i % 60:02d}.500\n"
            + "ç " * 4500 + "\n\n" for i in range(1, 331))
        raw = ("WEBVTT\n\n" + cues).encode("cp1252")
        self.assertLess(len(raw), MAX_TRANSCRIPT_BYTES)
        with self.assertRaises(WebVTTError) as caught:
            checked_transcript(raw)
        self.assertEqual(caught.exception.reason, "too_large")


class CliSearchTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def test_the_word_in_the_file_is_found(self):
        path = self.root / "aula.srt"
        path.write_bytes(SRT_TEXT.encode("cp1252"))
        code, out, _ = run_cli("transcript-search", str(path), "coracao")
        self.assertEqual(code, 0)
        self.assertIn("“O coração da ação” — lição, ônibus, você.", out)
        self.assertNotIn("�", out)
        vtt = self.root / "aula.vtt"
        vtt.write_bytes(VTT_TEXT.encode("cp1252"))
        code, out, _ = run_cli("transcript-search", str(vtt), "licao")
        self.assertEqual(code, 0)
        self.assertIn("Coração e lição", out)

    def test_binary_is_a_plain_refusal_not_no_matches(self):
        path = self.root / "aula.srt"
        path.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\xff\xfe")
        code, out, err = run_cli("transcript-search", str(path), "fala")
        self.assertNotEqual(code, 0)
        self.assertIn("Windows-1252", out + err)
        self.assertNotIn("No matches", out)


class BackendAddTest(unittest.TestCase):
    def setUp(self):
        self._data = tempfile.TemporaryDirectory()
        self.addCleanup(self._data.cleanup)
        self.service = NetworkService(
            self._data.name, node_port=0, lan_port=0,
            sync_interval=3600, enable_dht=False, enable_upnp=False,
            enable_lan=False, seed_starter=False)
        self.audio = Path(self._data.name) / "aula.wav"
        with wave.open(str(self.audio), "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(8000)
            handle.writeframes(b"".join(
                struct.pack("<h", int(8000 * math.sin(i * 440 / 8000)))
                for i in range(24000)))
        clock = mock.patch.object(
            net, "_iso_now", lambda: "2026-12-18T00:00:00Z")
        clock.start()
        self.addCleanup(clock.stop)

    def add(self, **extra):
        return self.service.add_audio(
            self.audio, title="Aula", author="Autora",
            license_text="CC0", **extra)

    def test_cp1252_is_born_as_utf8_and_the_same_work(self):
        with self.assertRaises(NetworkError) as caught:
            self.add(transcript=b"1\n00:00:01,000 --> 00:00:02,000\n"
                                b"Fala \x00\xff.\n")
        # The person is told, in Portuguese, what is accepted now.
        self.assertIn("Windows-1252", str(caught.exception))
        self.assertIn("Nada foi guardado", str(caught.exception))
        self.assertEqual(self.service.store.manifest_ids(), [])

        work_id = self.add(transcript=SRT_TEXT.encode("cp1252"))
        manifest = self.service._manifest_of(work_id)
        self.assertEqual(manifest.chapters[0].transcript_hash,
                         hashlib.sha256(WANTED).hexdigest())
        self.assertEqual(self.service.transcript_bytes(work_id, 0),
                         WANTED)
        # Chosen again in UTF-8, it is the same work, not a twin.
        self.assertEqual(self.add(transcript=SRT_TEXT.encode("utf-8")),
                         work_id)


if __name__ == "__main__":
    unittest.main()
