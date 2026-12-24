"""A long single file can be born in parts that each play alone.

Reproduced before the fix: every work the app created had exactly one
chapter, so play-while-downloading (verified chapter by chapter)
meant a ten-hour audiobook played only after its last byte -- on the
weak links VOX is for, "download today, listen tomorrow".  The order
of download was already right; the work had nowhere to cut.

Splitting is opt-in at creation, without re-encoding, and only where
the format allows a clean cut: MP3 and ADTS on frame boundaries, WAV
on sample frames (Ogg Vorbis/Opus joined in cycle 32, its own
tests beside these).  FLAC/M4A/WebM need a remuxer and stay whole,
said plainly; a broken chain past the head window or any other
doubt also stays whole, byte for byte.  A transcript riding along
is cut with the parts (its own tests beside these).  Parts are
ordinary chapters in the
current schema, so the unchanged download gate plays part one while
the rest arrives -- proven below by holding only part one.

Expected numbers are arithmetic on hand-built frames, the stdlib
``wave`` reader, and (when present) a locally encoded real file
decoded part by part by the encoder's own tools, never this code
grading itself.  Hand-checked before landing, on 95-second locally
encoded files cut at 20 s: VBR MP3 parts showed 18.37 s for a 20.01 s
part without a Xing header, which is why each part gets a fresh one
naming its own frames -- after that the external probe and a real
Chromium both read 20.036 s (the header frame included), CBR MP3,
ADTS AAC and WAV (16-bit and float) all decoded whole, WAV durations
summing to the original exactly, and Ogg answered unsupported.
"""

import hashlib
import io
import json
import shutil
import struct
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

from cypheraudio import network as net
from cypheraudio.audio_probe import probe_bytes, split_long_plan
from cypheraudio.manifest import Chapter, WorkManifest
from cypheraudio.network import NetworkError, NetworkService

SMALL = dict(min_seconds=10.0, min_bytes=1000, part_seconds=10.0,
             part_bytes=10 ** 9, tail_seconds=2.0)


def plan_of(data, **over):
    return split_long_plan(lambda o, c: data[o:o + c], len(data),
                           **{**SMALL, **over})


def realize(data, segments):
    return b"".join(s if isinstance(s, bytes) else data[s[0]:s[0] + s[1]]
                    for s in segments)


def mp3_frame(fill=0, header=b"\xff\xfb\x90\x00"):
    # MPEG-1 Layer III, 128 kbit/s, 44,100 Hz: 417 bytes, 1,152 samples.
    return header + bytes([fill % 251]) * 413


def mp3_book(frames=1600, xing=True, tag=True, tail_tag=True):
    audio = b"".join(mp3_frame(i) for i in range(frames))
    if xing:
        head = bytearray(mp3_frame(0))
        head[36:40] = b"Xing"
        struct.pack_into(">III", head, 40, 3, frames + 1, 10 ** 8)
        audio = bytes(head) + audio
    if tag:
        payload = b"TIT2" + bytes(40)
        audio = b"ID3\x03\0\0" + bytes((0, 0, 0, len(payload))) \
            + payload + audio
    return audio + (b"TAG" + bytes(125) if tail_tag else b"")


def adts_frame(length=200):
    header = bytes((0xFF, 0xF1, (1 << 6) | (4 << 2) | 0,
                    (2 << 6) | (length >> 11), (length >> 3) & 0xFF,
                    ((length & 7) << 5) | 0x1F, 0xFC))
    return header + bytes(length - 7)


def wav_bytes(seconds=35, rate=8000, extra=b""):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"".join(
            struct.pack("<h", (i * 37) % 20000 - 10000)
            for i in range(rate)) * seconds)
    data = buf.getvalue()
    if extra:  # a LIST chunk between fmt and data, RIFF size mended
        chunk = b"LIST" + struct.pack("<I", len(extra)) + extra
        data = data[:36] + chunk + data[36:]
        data = data[:4] + struct.pack("<I", len(data) - 8) + data[8:]
    return data


class PlanTests(unittest.TestCase):
    def test_mp3_cuts_on_frames_xing_renewed_tags_at_the_ends(self):
        data = mp3_book()
        parts, reason = plan_of(data)
        self.assertEqual(reason, "split")
        self.assertGreaterEqual(len(parts), 3)
        self.assertAlmostEqual(sum(s for _x, s in parts),
                               1600 * 1152 / 44100)
        made = [realize(data, seg) for seg, _s in parts]
        self.assertTrue(made[0].startswith(b"ID3"))
        self.assertTrue(made[-1].endswith(b"TAG" + bytes(125)))
        for index, piece in enumerate(made):
            info = probe_bytes(piece)
            self.assertEqual(info.format, "mp3", index)
            # Its own Xing, never the whole book's byte count.
            at = piece.find(b"Xing")
            self.assertGreater(at, 0)
            _flags, frames, nbytes = struct.unpack_from(">III", piece,
                                                        at + 4)
            self.assertLess(nbytes, len(data))
            self.assertAlmostEqual(info.duration_seconds,
                                   frames * 1152 / 44100, places=6)
            if index:
                self.assertFalse(piece.startswith(b"ID3"))
        # The audio frames themselves, in order, are the original's:
        # strip each part's tag/header frame and the tail tag.
        stripped = b""
        for index, piece in enumerate(made):
            start = 54 if index == 0 else 0
            end = len(piece) - (128 if index == len(made) - 1 else 0)
            stripped += piece[start + 417:end]
        self.assertEqual(stripped, data[54 + 417:-128])

    def test_doubt_keeps_the_whole_file(self):
        good = mp3_book()
        at = 54 + 417 * 200  # a frame header, not its payload
        broken = good[:at] + b"junkjunk" + good[at + 8:]
        cases = {
            "broken chain": (broken, "unsafe"),
            "truncated": (good[:-200], "unsafe"),
            "ogg garbage": (b"OggS" + bytes(100000), "unsafe"),
            "flac": (b"fLaC" + bytes(100000), "unsupported_format"),
            "short": (mp3_book(frames=200), "too_short"),
        }
        for name, (data, reason) in cases.items():
            self.assertEqual(plan_of(data), (None, reason), name)
        self.assertEqual(plan_of(good, min_bytes=len(good)),
                         (None, "too_small"))
        # A heavy short song is not chapters, at the real thresholds.
        song = wav_bytes(200, 44100)
        self.assertEqual(split_long_plan(
            lambda o, c: song[o:o + c], len(song))[1], "too_short")

    def test_wav_parts_remake_the_exact_samples(self):
        data = wav_bytes(extra=b"INFO" + bytes(20))
        parts, reason = plan_of(data, part_bytes=100000)
        self.assertEqual(reason, "split")
        samples = b""
        for segments, _s in parts:
            piece = realize(data, segments)
            self.assertNotIn(b"LIST", piece[:60])  # declared loss
            with wave.open(io.BytesIO(piece), "rb") as handle:
                self.assertEqual(handle.getframerate(), 8000)
                samples += handle.readframes(handle.getnframes())
        with wave.open(io.BytesIO(wav_bytes()), "rb") as handle:
            self.assertEqual(samples,
                             handle.readframes(handle.getnframes()))
        self.assertAlmostEqual(sum(s for _x, s in parts), 35.0)

    def test_adts_cuts_on_frames(self):
        data = adts_frame() * 2000 + b"TAG" + bytes(125)
        parts, reason = plan_of(data)
        self.assertEqual(reason, "split")
        self.assertAlmostEqual(sum(s for _x, s in parts),
                               2000 * 1024 / 44100)
        for segments, _s in parts:
            self.assertEqual(probe_bytes(realize(data, segments)).format,
                             "aac")
        self.assertEqual(plan_of(data[:100000] + b"\0" + data[100001:])[1],
                         "unsafe")

    def test_tagless_part_is_recognized_as_mp3_not_adts(self):
        sniff = NetworkService._sniff_extension
        self.assertEqual(sniff(b"\xff\xfa\x90\x00" + bytes(20)), ".mp3")
        self.assertEqual(sniff(b"\xff\xf3\x90\x00" + bytes(20)), ".mp3")
        self.assertEqual(sniff(b"\xff\xfd\x90\x00" + bytes(20)), ".mp3")
        self.assertEqual(sniff(adts_frame()), ".aac")
        self.assertEqual(sniff(b"\xff\xfb\xf0\x00" + bytes(20)), ".audio")


def make_service(data_dir):
    return NetworkService(
        data_dir, node_port=0, lan_port=0, sync_interval=3600,
        enable_dht=False, enable_upnp=False, enable_lan=False,
        seed_starter=False)


def small_targets():
    return mock.patch.multiple(
        net, SPLIT_MIN_SECONDS=10.0, SPLIT_MIN_BYTES=1000,
        SPLIT_PART_SECONDS=10.0, SPLIT_PART_BYTES=10 ** 9,
        SPLIT_TAIL_SECONDS=2.0)


class IngestTests(unittest.TestCase):
    def add(self, service, root, data, **over):
        source = Path(root) / "livro.mp3"
        source.write_bytes(data)
        outcome = {}
        with small_targets():
            work_id = service.add_audio(
                source, title="Livro longo", author="Autora",
                license_text="CC0", split_outcome=outcome, **over)
        return work_id, outcome

    def test_split_work_parts_status_and_playable_first_part(self):
        with tempfile.TemporaryDirectory() as data_dir:
            service = make_service(Path(data_dir) / "a")
            work_id, outcome = self.add(service, data_dir, mp3_book(),
                                        split_long=True)
            manifest = service._manifest_of(work_id)
            self.assertEqual(outcome["reason"], "split")
            self.assertEqual(outcome["parts"], len(manifest.chapters))
            self.assertEqual([c.id for c in manifest.chapters],
                             [f"parte-{i}" for i in range(
                                 1, len(manifest.chapters) + 1)])
            for before, after in zip(manifest.chapters,
                                     manifest.chapters[1:]):
                self.assertEqual(before.start_seconds
                                 + before.duration_seconds,
                                 after.start_seconds)
            for index in range(len(manifest.chapters)):
                played = service.chapter_file(work_id, index)
                self.assertIsNotNone(played)
                self.assertEqual(played.suffix, ".mp3")
            entry = next(w for w in service.status()["works"]
                         if w["work_id"] == work_id)
            self.assertTrue(entry["split_parts"])

            # A second device holding only part one, judged by the
            # unchanged verified-chapter gate: part one plays, the
            # rest honestly does not, nothing fakes the work local.
            other = make_service(Path(data_dir) / "b")
            other.store.put_manifest(work_id, manifest.to_dict())
            other.own_work_ids.add(work_id)
            for chunk in manifest.chapters[0].chunk_hashes:
                other.store.put_chunk(chunk, service.store.get_chunk(chunk))
            entry = next(w for w in other.status()["works"]
                         if w["work_id"] == work_id)
            self.assertEqual(entry["playable_chapters"], [0])
            self.assertFalse(entry["local"])
            self.assertIsNotNone(other.chapter_file(work_id, 0))
            self.assertIsNone(other.chapter_file(work_id, 1))

    def test_whole_by_choice_transcript_and_broken_stay_exact(self):
        with tempfile.TemporaryDirectory() as data_dir:
            service = make_service(Path(data_dir) / "a")
            data = mp3_book()
            work_id, outcome = self.add(service, data_dir, data)
            self.assertEqual(outcome["reason"], "whole_by_choice")
            manifest = service._manifest_of(work_id)
            self.assertEqual(len(manifest.chapters), 1)
            held = b"".join(service.store.get_chunk(c) for c in
                            manifest.chapters[0].chunk_hashes)
            self.assertEqual(held, data)  # byte for byte
            entry = next(w for w in service.status()["works"]
                         if w["work_id"] == work_id)
            self.assertFalse(entry["split_parts"])

            # A transcript no longer keeps the file whole: its one
            # cue is born in part one, the rest declare no words.
            vtt = (b"WEBVTT\n\n00:00.000 --> 00:02.000\n"
                   b"Era uma vez.\n")
            work_id, outcome = self.add(service, data_dir, data,
                                        split_long=True, transcript=vtt)
            self.assertEqual((outcome["reason"],
                              outcome["transcript_parts"]),
                             ("split", 1))
            manifest = service._manifest_of(work_id)
            self.assertGreater(len(manifest.chapters), 1)
            self.assertEqual(
                manifest.chapters[0].transcript_hash,
                hashlib.sha256(
                    b"WEBVTT\n\n00:00:00.000 --> 00:00:02.000\n"
                    b"Era uma vez.\n").hexdigest())
            self.assertTrue(all(c.transcript_hash is None
                                for c in manifest.chapters[1:]))

            # Broken past the head window the gate can see: accepted
            # today, so it stays whole instead of being refused.
            long = mp3_book(frames=4000)
            at = 54 + 417 * 3000
            broken = long[:at] + b"junkjunk" + long[at + 8:]
            work_id, outcome = self.add(service, data_dir, broken,
                                        split_long=True)
            self.assertEqual(outcome["reason"], "unsafe")
            self.assertEqual(
                len(service._manifest_of(work_id).chapters), 1)

    def test_unsplit_identity_is_the_old_manifest_exactly(self):
        # Starter seeding and old works keep their ids: the whole
        # path must build the manifest it always built.
        with tempfile.TemporaryDirectory() as data_dir:
            service = make_service(Path(data_dir) / "a")
            data = wav_bytes(3)
            source = Path(data_dir) / "faixa.wav"
            source.write_bytes(data)
            work_id, room = service._ingest_audio_file(
                source, title="Faixa", author="Autora",
                license_text="CC0", language="pt-BR", duration=3.0,
                created_at="")
            room.release()
            hashes = [hashlib.sha256(data[i:i + 262144]).hexdigest()
                      for i in range(0, len(data), 262144)]
            expected = WorkManifest(
                title="Faixa", author="Autora", language="pt-BR",
                license="CC0",
                chapters=[Chapter(
                    id="capitulo-1", title="Faixa", start_seconds=0,
                    duration_seconds=3.0, chunk_hashes=hashes,
                    size_bytes=len(data), language="pt-BR")],
                created_at="")
            self.assertEqual(work_id, expected.work_id)

    def test_disk_cap_refuses_a_split_and_stores_nothing(self):
        with tempfile.TemporaryDirectory() as data_dir:
            service = make_service(Path(data_dir) / "a")
            with mock.patch.object(net, "MAX_STORE_BYTES", 100000):
                with self.assertRaises(NetworkError):
                    self.add(service, data_dir, mp3_book(),
                             split_long=True)
            self.assertEqual(list(service.store.chunk_hashes()), [])
            self.assertEqual(list(service.store.manifest_ids()), [])


    def test_upload_route_opt_in_is_exactly_one(self):
        with tempfile.TemporaryDirectory() as data_dir:
            service = make_service(Path(data_dir) / "a")
            body = mp3_book()

            def call(extra):
                class Handler:
                    command = "POST"
                    path = ("/api/rede/adicionar-audio?titulo=Livro"
                            "&autor=Autora&licenca=CC0" + extra)

                    def __init__(self):
                        self.headers = {
                            "Host": "127.0.0.1", "X-VOX": "1",
                            "Content-Length": str(len(body))}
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
                with small_targets():
                    self.assertTrue(net.handle_local_api(service, handler))
                self.assertEqual(handler.code, 200)
                return json.loads(handler.wfile.getvalue())

            self.assertEqual(call("&dividir=1")["split"]["reason"],
                             "split")
            self.assertGreater(call("&dividir=1")["split"]["parts"], 1)
            for extra in ("", "&dividir=0", "&dividir=sim"):
                answer = call(extra)
                self.assertEqual(answer["split"]["reason"],
                                 "whole_by_choice", extra)
                self.assertEqual(answer["split"]["parts"], 1)


    def test_split_wav_ingests_and_materializes(self):
        with tempfile.TemporaryDirectory() as data_dir:
            service = make_service(Path(data_dir) / "a")
            work_id, outcome = self.add(service, data_dir, wav_bytes(),
                                        split_long=True)
            self.assertEqual(outcome["reason"], "split")
            manifest = service._manifest_of(work_id)
            self.assertGreater(len(manifest.chapters), 1)
            for index in range(len(manifest.chapters)):
                played = service.chapter_file(work_id, index)
                self.assertEqual(played.suffix, ".wav")
                with wave.open(str(played), "rb") as handle:
                    self.assertGreater(handle.getnframes(), 0)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                     "no local encoder to judge the parts")
class RealAudioOracleTests(unittest.TestCase):
    def test_locally_encoded_mp3_and_aac_decode_part_by_part(self):
        with tempfile.TemporaryDirectory() as data_dir:
            root = Path(data_dir)
            for name, extra in (
                    ("book.mp3", ["-ac", "2", "-q:a", "5"]),
                    ("book.aac", ["-ac", "2", "-b:a", "64k",
                                  "-f", "adts"]),
                    ("mono.mp3", ["-ac", "1", "-ar", "22050",
                                  "-q:a", "5"])):
                source = root / name
                subprocess.run(
                    ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                     "sine=frequency=330:sample_rate=44100:duration=65",
                     *extra, str(source)], check=True)
                data = source.read_bytes()
                parts, reason = plan_of(data, part_seconds=20.0)
                self.assertEqual(reason, "split", name)
                self.assertGreaterEqual(len(parts), 3)
                for index, (segments, seconds) in enumerate(parts):
                    piece = root / f"{index}-{name}"
                    piece.write_bytes(realize(data, segments))
                    done = subprocess.run(
                        ["ffmpeg", "-v", "error", "-i", str(piece),
                         "-f", "null", "-"], capture_output=True)
                    self.assertEqual(done.returncode, 0,
                                     (name, index, done.stderr))
                    wav = root / f"{index}-{name}.wav"
                    subprocess.run(
                        ["ffmpeg", "-v", "error", "-y", "-i", str(piece),
                         "-f", "wav", str(wav)], check=True)
                    with wave.open(str(wav), "rb") as handle:
                        shown = (handle.getnframes()
                                 / handle.getframerate())
                    # A player's clock, not ours: the decoded sample
                    # count, within a second of the counted samples
                    # (a Xing-less VBR part was out by more than that).
                    # ffprobe's format=duration is NOT used: for raw
                    # ADTS it is a bitrate estimate, and ffprobe 9.x
                    # derives that bitrate from the first frame, so a
                    # 65 s file reports 123 s while decoding proves
                    # 65.04 s (measured 2026-12-24, cycle 64).
                    self.assertAlmostEqual(shown, seconds, delta=1.0,
                                           msg=(name, index))


if __name__ == "__main__":
    unittest.main()
