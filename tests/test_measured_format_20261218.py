"""Cycle 38: the chapter's measured format, and "listen now".

Cycle 36 named the honest gap: the shelf knows each track's codec,
but a network, own or bundle chapter carried no format in the
status -- the manifest names none -- so a browser that cannot play
Ogg Opus got a dead src reported as an invalid file. Reproduced
before the fix with locally encoded files: no ``chapter_formats``
at all, an MPEG Layer II stream the probe called ``"mp3"``, and an
ALAC M4A indistinguishable from an AAC one.

Now the same bounded probe that measures a held chapter's duration
names what its bytes prove -- container and codec where the probe
really reads one, the container alone for M4A (AAC, ALAC or video
wear the same boxes), null until held and measured -- under the
same fingerprint cache and per-poll budget. The player asks
``canPlayType`` only about that, only "" is a no, and a refused
chapter keeps its title, its transcript and its file to download,
with no ghost place. A verified bundle import also offers "Ouvir
agora" beside the success word instead of a hunt through the list.

Oracles are independent: ffmpeg encodes the files and ffprobe --
never our probe -- says what codec is inside each one; the Node
harness runs the real ``site/app.js`` (emulation, labelled: no real
browser, no live volunteer network).
"""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cypheraudio import audio_probe
from cypheraudio.audio_probe import probe_bytes
from tests.test_measured_duration_20261218 import (
    entry_of, hold, make_service, make_work, wav)

ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81/84: app.js + net.js, in load order (rede* words live in net.js)

# name -> (ffmpeg args, file, ffprobe codec, probe format, probe
# codec, status word). The ffprobe column is the oracle: if an
# encoder ever writes something else, the test says so instead of
# quietly judging our probe against a file that is not what it claims.
CASES = {
    "ogg-vorbis": (["-c:a", "libvorbis"], "a.ogg", "vorbis",
                   "ogg", "vorbis", "ogg-vorbis"),
    "ogg-opus": (["-c:a", "libopus"], "a.opus", "opus",
                 "ogg", "opus", "ogg-opus"),
    "mp3": (["-c:a", "libmp3lame"], "a.mp3", "mp3",
            "mp3", "mp3", "mp3"),
    "mp2": (["-c:a", "mp2"], "a.mp2", "mp2",
            "mp3", "mp2", "mp2"),
    "wav": (["-c:a", "pcm_s16le"], "a.wav", "pcm_s16le",
            "wav", "pcm", "wav"),
    "wav-extensible": (["-ac", "4", "-c:a", "pcm_s16le"], "a.wav",
                       "pcm_s16le", "wav", None, "wav"),
    "flac": (["-c:a", "flac"], "a.flac", "flac",
             "flac", "flac", "flac"),
    "aac": (["-c:a", "aac", "-f", "adts"], "a.aac", "aac",
            "aac", "aac", "aac"),
    "m4a-aac": (["-c:a", "aac"], "a.m4a", "aac",
                "m4a", None, "m4a"),
    "m4a-alac": (["-c:a", "alac"], "a.m4a", "alac",
                 "m4a", None, "m4a"),
    "webm-opus": (["-c:a", "libopus"], "a.webm", "opus",
                  "webm", "opus", "webm-opus"),
    "webm-vorbis": (["-c:a", "libvorbis"], "a.webm", "vorbis",
                    "webm", "vorbis", "webm-vorbis"),
}


def encode(root, name, args, filename, extra_inputs=()):
    out = root / name / filename
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
         "sine=frequency=440:duration=2:sample_rate=48000",
         *extra_inputs, *args, str(out)], check=True)
    shown = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_name",
         "-of", "json", str(out)], capture_output=True, text=True,
        check=True).stdout)
    return out.read_bytes(), [s["codec_name"] for s in shown["streams"]]


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                     "no local encoder to judge the formats")
class MeasuredFormatTests(unittest.TestCase):
    def test_real_files_measured_never_declared(self):
        with tempfile.TemporaryDirectory() as data:
            root = Path(data)
            raws, words = [], []
            for name, (args, filename, oracle, fmt, codec,
                       word) in CASES.items():
                raw, streams = encode(root, name, args, filename)
                self.assertEqual(streams, [oracle], name)
                info = probe_bytes(raw)
                self.assertEqual((info.format, info.codec),
                                 (fmt, codec), name)
                raws.append(raw)
                words.append(word)
            # Two audio tracks that disagree prove the container,
            # not which codec a player would pick.
            raw, streams = encode(
                root, "webm-two",
                ["-map", "0", "-map", "1", "-c:a:0", "libopus",
                 "-c:a:1", "libvorbis"], "a.webm",
                extra_inputs=["-f", "lavfi", "-i",
                              "sine=frequency=550:duration=2"
                              ":sample_rate=48000"])
            self.assertEqual(streams, ["opus", "vorbis"])
            self.assertEqual((probe_bytes(raw).format,
                              probe_bytes(raw).codec), ("webm", None))
            raws.append(raw)
            words.append("webm")
            # A FLAC that states no sample count has no measured
            # length, and still names its format.
            flac = bytearray(raws[list(CASES).index("flac")])
            packed = int.from_bytes(flac[18:26], "big")
            flac[18:26] = (packed & ~((1 << 36) - 1)).to_bytes(8, "big")
            raws.append(bytes(flac))
            words.append("flac")

            service = make_service(root / "data")
            # The manifest declares 60 s a chapter and no codec at
            # all; every word below came from the local bytes.
            manifest, blobs = make_work(service, "Formatos", raws)
            hold(service, manifest, blobs, range(len(raws)))
            first = entry_of(service, manifest.work_id)
            known = [f for f in first["chapter_formats"] if f]
            self.assertEqual(len(known), 8,
                             "the per-poll probe budget stands")
            row = entry_of(service, manifest.work_id)
            self.assertEqual(row["chapter_formats"], words)
            self.assertIsNone(row["chapter_durations"][-1])
            self.assertEqual(row["chapter_formats"][-1], "flac")


class HonestUnknownTests(unittest.TestCase):
    def test_missing_garbage_and_a_lying_name(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs = make_work(
                service, "Aulas.mp3",
                [wav(440, 2), b"not audio at all" * 64, wav(550, 2)])
            hold(service, manifest, blobs, [0, 1])  # third travelling
            row = entry_of(service, manifest.work_id)
            self.assertEqual(row["chapter_formats"],
                             ["wav", None, None])

    def test_a_poll_never_reprobes_a_measured_chapter(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs = make_work(
                service, "Aulas", [wav(440, 2), wav(550, 3)])
            hold(service, manifest, blobs, [0, 1])
            real = audio_probe.probe_bytes
            with mock.patch.object(audio_probe, "probe_bytes",
                                   wraps=real) as counted:
                first = entry_of(service, manifest.work_id)
                probes = counted.call_count
                again = entry_of(service, manifest.work_id)
                self.assertEqual(counted.call_count, probes,
                                 "cached by fingerprint, like the length")
            self.assertEqual(first["chapter_formats"], ["wav", "wav"])
            self.assertEqual(again["chapter_formats"],
                             first["chapter_formats"])

    def test_every_status_word_can_be_asked_about(self):
        block = re.search(r"const AUDIO_FORMATS = \{(.*?)\n\};",
                          APP, re.S)
        self.assertIsNotNone(block, "no format table in the player")
        for word in {c[5] for c in CASES.values()} | {"webm", "mp1"}:
            self.assertIn(f'"{word}":', block.group(1), word)
        # M4A carries no codec word: the probe never proved one.
        self.assertIn('"m4a": ["audio/mp4",', block.group(1))
        for key in ("redeBundleListen", "redeBundleGone"):
            self.assertEqual(APP.count(key + ":"), 2,
                             f"{key} must speak PT and EN")


@unittest.skipUnless(shutil.which("node"), "node not available")
class PlayerFormatTests(unittest.TestCase):
    def _run(self, scenario):
        done = subprocess.run(
            ["node", "tests/ui_play_while_downloading_harness.mjs",
             scenario], cwd=ROOT, capture_output=True, text=True,
            timeout=120)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn(f"PASS {scenario}", done.stdout)

    def test_a_refused_chapter_names_the_browser_and_keeps_the_place(self):
        self._run("net_format_refused")

    def test_unknown_absent_and_hostile_are_tried_as_before(self):
        self._run("net_format_unknown_and_containers")

    def test_a_verified_import_offers_listen_now(self):
        self._run("bundle_listen_now")


if __name__ == "__main__":
    unittest.main()
