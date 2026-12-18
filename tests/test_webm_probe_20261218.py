"""WebM/Opus is real audio here, judged by an EBML walk to its blocks.

Reproduced before the fix, with a real encoder: Opus and Vorbis WebM
made locally from a CC0 shelf track (2,989,831 and 127,832 bytes),
the same recording streamed with no stated duration, and an
audio+video file all probed "unknown", failed the 64 KiB app gate,
and sniffed as ".audio" -- so a voice note from a browser recorder
or an Opus download was refused at the door. After: the stated
durations match the encoder's own reading to the millisecond
(299.554 s, 20.003 s, 10.008 s), the streamed file answers from its
last block, said estimated, and video-only and Matroska stay out.

Fixtures are hand-built from the EBML/Matroska layouts, expected
numbers arithmetic on the declared fields. When a real encoder is
on the machine one test encodes fresh Opus and lets the encoder's
own probe be the oracle; nothing encoded is shipped.
"""

import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from cypheraudio.audio_probe import probe_bytes
from cypheraudio.cli import _audio_extension
from cypheraudio.network import _AUDIO_TYPES, NetworkService


def size(value, length=None):
    length = length or next(n for n in range(1, 9)
                            if value < (1 << (7 * n)) - 1)
    return ((1 << (7 * length)) | value).to_bytes(length, "big")


def el(eid, payload=b"", unknown=False):
    return eid + (b"\x01" + b"\xff" * 7 if unknown
                  else size(len(payload))) + payload


def uint(eid, value):
    return el(eid, value.to_bytes(max(1, (value.bit_length() + 7) // 8),
                                  "big"))


OPUS_HEAD = (b"OpusHead" + bytes((1, 2)) + struct.pack("<HIh", 312,
             48000, 0) + b"\x00")
_ID = (b"\x01vorbis" + struct.pack("<I", 0) + b"\x02"
       + struct.pack("<I", 44100) + bytes(14))
_COMMENT, _SETUP = b"\x03vorbis" + bytes(16), b"\x05vorbis" + bytes(40)
VORBIS_PRIVATE = (bytes((2, len(_ID), len(_COMMENT)))
                  + _ID + _COMMENT + _SETUP)


def track(number=1, kind=2, codec=b"A_OPUS", private=OPUS_HEAD,
          enabled=True, rate=48000.0, channels=2):
    parts = [uint(b"\xd7", number), uint(b"\x83", kind),
             el(b"\x86", codec)]
    if not enabled:
        parts.append(uint(b"\xb9", 0))
    if private is not None:
        parts.append(el(b"\x63\xa2", private))
    if kind == 2:
        parts.append(el(b"\xe1", el(b"\xb5", struct.pack(">d", rate))
                        + uint(b"\x9f", channels)))
    return el(b"\xae", b"".join(parts))


def block(number=1, offset=0, payload=bytes(200), flags=0x80):
    return el(b"\xa3", bytes((0x80 | number,))
              + struct.pack(">h", offset) + bytes((flags,)) + payload)


def cluster(timestamp=0, blocks=None, unknown=False):
    blocks = blocks if blocks is not None else [block()]
    return el(b"\x1f\x43\xb6\x75",
              uint(b"\xe7", timestamp) + b"".join(blocks),
              unknown=unknown)


def long_clusters(seconds=30, unknown=False):
    """One cluster a second, fifty 20 ms blocks each: ~82 kbit/s."""
    return [cluster(s * 1000, [block(1, i * 20) for i in range(50)],
                    unknown=unknown) for s in range(seconds)]


def webm(duration=30000.0, scale=1_000_000, tracks=None, clusters=None,
         doctype=b"webm", segment_unknown=False, before=b"", info=True):
    header = el(b"\x1a\x45\xdf\xa3",
                uint(b"\x42\x86", 1) + el(b"\x42\x82", doctype)
                + uint(b"\x42\x87", 4) + uint(b"\x42\x85", 2))
    body = b""
    if info:
        fields = uint(b"\x2a\xd7\xb1", scale)
        if duration is not None:
            fields += el(b"\x44\x89", struct.pack(">d", duration))
        body += el(b"\x15\x49\xa9\x66", fields)
    body += before
    body += el(b"\x16\x54\xae\x6b",
               b"".join(tracks if tracks is not None else [track()]))
    body += b"".join(clusters if clusters is not None else long_clusters())
    return header + el(b"\x18\x53\x80\x67", body,
                       unknown=segment_unknown)


GOOD = webm()


class WebmProbeTests(unittest.TestCase):
    def test_whole_opus_measured_from_the_info_clock(self):
        info = probe_bytes(GOOD)
        self.assertEqual(info.format, "webm")
        self.assertEqual((info.sample_rate, info.channels), (48000, 2))
        self.assertEqual(info.duration_seconds, 30.0)
        self.assertFalse(info.estimated)
        self.assertAlmostEqual(info.bitrate_kbps,
                               len(GOOD) * 8 / 30 / 1000)

    def test_vorbis_and_another_clock_scale(self):
        data = webm(tracks=[track(codec=b"A_VORBIS",
                                  private=VORBIS_PRIVATE, rate=44100.0)])
        info = probe_bytes(data)
        self.assertEqual((info.format, info.sample_rate), ("webm", 44100))
        # TimestampScale in nanoseconds: 3,000,000 units of 1,000 ns.
        scaled = webm(duration=3_000_000.0, scale=1000,
                      clusters=[cluster(0, [block(1, 0)])])
        self.assertEqual(probe_bytes(scaled).duration_seconds, 3.0)

    def test_recorder_shape_no_duration_unknown_sizes(self):
        # A live recorder states no duration and sizes nothing: the
        # unknown Cluster ends where the next Cluster begins.
        data = webm(duration=None, segment_unknown=True,
                    clusters=long_clusters(30, unknown=True))
        whole = probe_bytes(data)
        self.assertEqual(whole.format, "webm")
        self.assertTrue(whole.estimated)
        self.assertAlmostEqual(whole.duration_seconds, 29.98, delta=0.01)
        head = probe_bytes(data[:65536], total_size=len(data))
        self.assertEqual(head.format, "webm")
        self.assertIsNone(head.duration_seconds)  # never a partial time
        self.assertTrue(head.estimated)
        guessed = len(data) * 8 / (head.bitrate_kbps * 1000)
        self.assertAlmostEqual(guessed, 30.0, delta=1.0)

    def test_windows_cut_anywhere_past_the_headers(self):
        for window in (65536, 1024 * 1024):
            if window < len(GOOD):
                head = probe_bytes(GOOD[:window], total_size=len(GOOD))
                self.assertEqual((head.format, head.duration_seconds),
                                 ("webm", 30.0), window)
        # Mid-block, mid-header, on boundaries: a cut disproves nothing.
        for window in range(3000, len(GOOD), 997):
            self.assertEqual(
                probe_bytes(GOOD[:window], total_size=len(GOOD)).format,
                "webm", window)
        # But a window whose block overruns the real file is truncation.
        streamed = webm(duration=None, segment_unknown=True,
                        clusters=long_clusters(30, unknown=True))
        self.assertEqual(
            probe_bytes(streamed[:-100], total_size=len(streamed) - 50
                        ).format, "unknown")

    def test_video_beside_audio_plays_video_alone_does_not(self):
        video = track(1, kind=1, codec=b"V_VP9", private=None)
        both = webm(tracks=[video, track(2)],
                    clusters=[cluster(0, [block(1, 0, bytes(4000)),
                                          block(2, 0), block(2, 20)])])
        self.assertEqual(probe_bytes(both).format, "webm")
        alone = webm(tracks=[video],
                     clusters=[cluster(0, [block(1, 0, bytes(4000))])])
        self.assertEqual(probe_bytes(alone).format, "unknown")
        muted = webm(tracks=[track(enabled=False)])
        self.assertEqual(probe_bytes(muted).format, "unknown")

    def test_block_group_and_lacing(self):
        group = el(b"\xa0", el(b"\xa1", b"\x81" + struct.pack(">h", 0)
                               + b"\x80" + bytes(200))
                   + uint(b"\x9b", 20))
        laced = block(1, 20, b"\x01" + bytes(200), flags=0x86)
        data = webm(clusters=[cluster(0, [group, laced])])
        self.assertEqual(probe_bytes(data).format, "webm")

    def test_lying_duration_loses_to_the_blocks(self):
        huge = probe_bytes(webm(duration=10.0 ** 12))
        self.assertTrue(huge.estimated)
        self.assertAlmostEqual(huge.duration_seconds, 29.98, delta=0.01)
        # One stated second, blocks playing to thirty: contradicted.
        small = probe_bytes(webm(duration=1000.0))
        self.assertTrue(small.estimated)
        self.assertAlmostEqual(small.duration_seconds, 29.98, delta=0.01)

    def test_forged_and_broken_refused(self):
        cases = {
            "magic+zeros": b"\x1a\x45\xdf\xa3" + bytes(4000),
            "matroska": webm(doctype=b"matroska"),
            "no doctype": webm(doctype=b""),
            "junk codec header": webm(tracks=[track(private=bytes(19))]),
            "no codec header": webm(tracks=[track(private=None)]),
            "aac in webm": webm(tracks=[track(codec=b"A_AAC")]),
            "no cluster": webm(clusters=[]),
            "cluster, no blocks": webm(clusters=[cluster(0, [])]),
            "undeclared track": webm(
                clusters=[cluster(0, [block(7, 0)])]),
            "block before the clock": webm(clusters=[
                el(b"\x1f\x43\xb6\x75", block())]),
            "trailing junk": GOOD + b"junk",
            "truncated": GOOD[:-10],
            "duplicate track": webm(tracks=[track(1), track(1)]),
            "absurd channels": webm(tracks=[track(channels=900)]),
            "zero scale": webm(scale=0),
            "unknown-size info": webm(info=False, before=el(
                b"\x15\x49\xa9\x66", uint(b"\x2a\xd7\xb1", 1000000),
                unknown=True)),
            "void flood": webm(before=el(b"\xec") * 30000,
                               clusters=[cluster(0, [block()])]),
            # Reserved index space a real muxer can write: past the
            # 64 KiB gate, so refused at the door, never born dead.
            "audio past the gate": webm(before=el(b"\xec", bytes(200000))),
        }
        for name, data in cases.items():
            self.assertEqual(probe_bytes(data).format, "unknown", name)
        self.assertEqual(probe_bytes(webm(tracks=[])).format, "unknown")

    def test_malformed_vints_and_giant_sizes(self):
        head = GOOD[:GOOD.index(b"\x18\x53\x80\x67")]
        segment = b"\x18\x53\x80\x67"
        cases = {
            # A zero first byte is no vint; five bytes is no id.
            "zero size": head + segment + b"\x00" + bytes(100),
            "long id": head + segment + size(60) + b"\x08" + bytes(60),
            # Eight-byte sizes claiming far past the file, at the
            # segment and at a child: bounds, never an allocation.
            "giant segment": head + segment
                             + size(1 << 50, 8) + bytes(100),
            "giant child": webm(before=b"\xec" + size(1 << 50, 8)),
            "size past parent": webm(before=el(b"\xec", bytes(10))
                                     [:3] + size(10 ** 6)),
        }
        for name, data in cases.items():
            self.assertEqual(probe_bytes(data).format, "unknown", name)
        # Deep nesting is skipped flat, never recursed into.
        nested = b""
        for _ in range(400):
            nested = el(b"\xec", nested)
        self.assertEqual(probe_bytes(webm(before=nested)).format, "webm")

    def test_gate_extension_and_mime_wiring(self):
        self.assertTrue(NetworkService._audio_head_ok(
            GOOD[:65536], len(GOOD)))
        self.assertFalse(NetworkService._audio_head_ok(
            webm(doctype=b"matroska")[:65536], len(GOOD)))
        self.assertEqual(NetworkService._sniff_extension(GOOD[:16]),
                         ".webm")
        self.assertIn(".webm", NetworkService._AUDIO_EXTENSIONS)
        self.assertEqual(_AUDIO_TYPES[".webm"], "audio/webm")
        self.assertEqual(_audio_extension(GOOD), ".webm")
        # The CLI export name for the formats cycle 16 added, too.
        self.assertEqual(_audio_extension(bytes(4) + b"ftypM4A "),
                         ".m4a")
        self.assertEqual(_audio_extension(b"\xff\xf1" + bytes(20)), ".aac")

    def test_added_webm_materializes_and_the_status_measures_it(self):
        with tempfile.TemporaryDirectory() as data:
            service = NetworkService(
                Path(data) / "app", node_port=0, lan_port=0,
                sync_interval=3600, enable_dht=False, enable_upnp=False,
                enable_lan=False, seed_starter=False)
            source = Path(data) / "aula.webm"
            source.write_bytes(GOOD)
            work_id = service.add_audio(
                source, title="Aula", author="Autora",
                license_text="CC0")
            playable = [p for p in (Path(data) / "app").rglob("0.webm")]
            self.assertEqual(len(playable), 1)
            self.assertEqual(playable[0].read_bytes(), GOOD)
            row = next(w for w in service.status()["works"]
                       if w["work_id"] == work_id)
            self.assertEqual(row["duration_seconds"], 30.0)
            self.assertFalse(row["duration_estimated"])


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                     "no real encoder here")
class RealEncoderOracle(unittest.TestCase):
    def test_fresh_opus_against_the_encoders_own_reading(self):
        with tempfile.TemporaryDirectory() as data:
            out = Path(data) / "tom.webm"
            made = subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                 "sine=frequency=440:sample_rate=48000", "-t", "12",
                 "-c:a", "libopus", "-b:a", "48k", str(out)],
                capture_output=True, timeout=120)
            if made.returncode:
                self.skipTest("encoder without Opus here")
            oracle = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries",
                 "format=duration", "-of", "csv=p=0", str(out)],
                capture_output=True, text=True, timeout=60)
            seconds = float(oracle.stdout.strip())
            raw = out.read_bytes()
            for window in (None, 65536):
                info = probe_bytes(
                    raw if window is None else raw[:window],
                    total_size=None if window is None else len(raw))
                self.assertEqual(info.format, "webm", window)
                self.assertAlmostEqual(info.duration_seconds, seconds,
                                       delta=0.01)



class WebmAdversarialTests(unittest.TestCase):
    """Independent attacks on the walk, each reproduced before its fix.

    A declared audio track whose blocks were all video (or all on a
    disabled track) passed the 64 KiB and 1 MiB gates and was born
    silent; a whole file stating 3,600 s over 30 s of blocks, or a
    second Info rescaling it to 3,000 s, was believed exactly; a
    block a year in, a Matroska-then-webm DocType, an OpusHead whose
    channel mapping was truncated, and an Audio element contradicting
    the codec header all passed. Real encoder files (audio+video,
    44.1 kHz-input Opus, Vorbis, 720p) still match their own probe.
    """

    def test_a_window_must_reach_an_audio_block(self):
        video = track(1, kind=1, codec=b"V_VP9", private=None)
        silent = webm(tracks=[video, track(2)], duration=None,
                      clusters=[cluster(s * 1000,
                                        [block(1, 0, bytes(50000))])
                                for s in range(10)])
        disabled = webm(tracks=[track(1, enabled=False), track(2)],
                        duration=None,
                        clusters=[cluster(s * 1000,
                                          [block(1, 0, bytes(50000))])
                                  for s in range(10)])
        late = webm(tracks=[video, track(2)], duration=None, clusters=[
            cluster(0, [block(1, 0, bytes(70000)), block(2, 0)])])
        for data in (silent, disabled, late):
            for window in (65536, 1024 * 1024, len(data)):
                self.assertEqual(probe_bytes(
                    data[:window], total_size=len(data)).format,
                    "unknown", window)

    def test_a_whole_file_duration_is_contradicted_both_ways(self):
        for stated in (60000.0, 3600000.0):
            info = probe_bytes(webm(duration=stated))
            self.assertTrue(info.estimated, stated)
            self.assertAlmostEqual(info.duration_seconds, 29.98,
                                   delta=0.01)
        # Audio ending before the video is not a lie: the last block
        # of any track is the clock a stated duration answers to.
        video = track(1, kind=1, codec=b"V_VP9", private=None)
        both = webm(tracks=[video, track(2)], clusters=[
            cluster(s * 1000, [block(1, 0, bytes(4000))]
                    + ([block(2, 0)] if s < 10 else []))
            for s in range(30)])
        self.assertEqual(probe_bytes(both).duration_seconds, 30.0)
        # A second Info after the clusters cannot rescale them.
        header = el(b"\x1a\x45\xdf\xa3", uint(b"\x42\x86", 1)
                    + el(b"\x42\x82", b"webm") + uint(b"\x42\x85", 2))
        body = (el(b"\x15\x49\xa9\x66", uint(b"\x2a\xd7\xb1", 1000000))
                + el(b"\x16\x54\xae\x6b", track())
                + b"".join(long_clusters(30))
                + el(b"\x15\x49\xa9\x66", uint(b"\x2a\xd7\xb1", 1000)
                     + el(b"\x44\x89", struct.pack(">d", 3e9))))
        info = probe_bytes(header + el(b"\x18\x53\x80\x67", body))
        self.assertTrue(info.estimated)
        self.assertAlmostEqual(info.duration_seconds, 29.98, delta=0.01)

    def test_absurd_clocks_and_duplicate_answers_refused(self):
        dup = el(b"\x1a\x45\xdf\xa3", uint(b"\x42\x86", 1)
                 + el(b"\x42\x82", b"matroska")
                 + el(b"\x42\x82", b"webm") + uint(b"\x42\x85", 2))
        two_codecs = el(b"\xae", uint(b"\xd7", 1) + uint(b"\x83", 2)
                        + el(b"\x86", b"A_AAC") + el(b"\x86", b"A_OPUS")
                        + el(b"\x63\xa2", OPUS_HEAD))
        family = b"OpusHead" + bytes((1, 2)) \
            + struct.pack("<HIh", 312, 48000, 0) + b"\x01"
        cases = {
            "a year in": webm(duration=None, clusters=[
                cluster(365 * 24 * 3600 * 1000, [block()])]),
            "max uint clock": webm(duration=None, clusters=[
                el(b"\x1f\x43\xb6\x75",
                   el(b"\xe7", ((1 << 64) - 1).to_bytes(8, "big"))
                   + block())]),
            "two doctypes": dup + GOOD[GOOD.index(b"\x18\x53\x80\x67"):],
            "two codecs": webm(tracks=[two_codecs]),
            "mapping truncated": webm(tracks=[track(private=family)]),
            "eight channels, family 0": webm(tracks=[track(
                private=b"OpusHead" + bytes((1, 8))
                + struct.pack("<HIh", 312, 48000, 0) + b"\x00")]),
        }
        for name, data in cases.items():
            self.assertEqual(probe_bytes(data).format, "unknown", name)
        for lying in (float("nan"), float("inf"), -5.0):
            info = probe_bytes(webm(duration=lying))
            self.assertTrue(info.estimated)
            self.assertAlmostEqual(info.duration_seconds, 29.98,
                                   delta=0.01)

    def test_the_codec_header_outranks_the_audio_element(self):
        info = probe_bytes(webm(tracks=[track(rate=8000.0, channels=1)]))
        self.assertEqual((info.sample_rate, info.channels), (48000, 2))

    def test_a_fast_window_still_measures_its_bitrate(self):
        # Under a second inside 1 MiB (video beside the audio) used
        # to measure nothing and fall to a display-only 128 kbit/s.
        video = track(1, kind=1, codec=b"V_VP9", private=None)
        data = webm(duration=None, tracks=[video, track(2)], clusters=[
            cluster(0, [block(2, 0), block(1, 0, bytes(900000)),
                        block(2, 500)])]
            + [cluster(s * 1000, [block(1, 0, bytes(900000)),
                                  block(2, 0)]) for s in range(1, 6)])
        head = probe_bytes(data[:1024 * 1024], total_size=len(data))
        self.assertEqual(head.format, "webm")
        self.assertGreater(head.bitrate_kbps, 1000)

if __name__ == "__main__":
    unittest.main()
