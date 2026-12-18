"""The head is not the file: real-sized MP3s pass the audio gates.

Reproduced before the fix: a valid 1,668,000-byte MP3 chain probed as
``mp3`` whole and ``unknown`` by its 64 KiB and 1 MiB heads, because
the probe demanded the frame chain end exactly where the bytes it was
handed ended -- and every gate hands it a head. So a chapter MP3 over
1 MiB was refused at upload, and a network MP3 over 64 KiB downloaded,
proved its hash, and was refused or never promised as playable. An
ID3v2 cover-art tag larger than the head refused it a second way.

Fixtures are hand-built from the MPEG audio specification, with the
frame lengths declared here, not derived by calling the probe:
MPEG-1 Layer III at 44,100 Hz, 1,152 samples per frame --
128 kbit/s is 144*128000//44100 = 417 bytes (FF FB 90 00),
64 kbit/s is 208 bytes (FF FB 50 00), 32 kbit/s is 104 (FF FB 10 00).
Payload is zero; the probe reads headers, so this proves gate logic,
never decoding. Expected durations and bitrates are arithmetic on
those declared numbers.
"""

import hashlib
import io
import struct
import tempfile
import unittest
import wave
from pathlib import Path

from cypheraudio.audio_probe import id3v2_length, probe_bytes
from cypheraudio.manifest import Chapter
from cypheraudio.network import NetworkError, NetworkService

FRAME = bytes([0xFF, 0xFB, 0x90, 0x00]) + bytes(417 - 4)   # 128 kbit/s
FRAME_64 = bytes([0xFF, 0xFB, 0x50, 0x00]) + bytes(208 - 4)
FRAME_32 = bytes([0xFF, 0xFB, 0x10, 0x00]) + bytes(104 - 4)


def id3(payload_bytes):
    """An ID3v2.3 tag of ``payload_bytes`` (synchsafe size, by hand)."""
    size = bytes((payload_bytes >> shift) & 0x7F
                 for shift in (21, 14, 7, 0))
    return b"ID3\x03\x00\x00" + size + bytes(payload_bytes)


def ogg_page(payload, granule, sequence=0):
    segments = []
    remaining = len(payload)
    while remaining >= 255:
        segments.append(255)
        remaining -= 255
    segments.append(remaining)
    return (b"OggS" + bytes([0, 0]) + struct.pack("<q", granule)
            + struct.pack("<III", 0x1234, sequence, 0)
            + bytes([len(segments)]) + bytes(segments) + payload)


def ogg_bytes(audio_payload=4000, granule=44100):
    head = (b"\x01vorbis" + struct.pack("<I", 0) + bytes([2])
            + struct.pack("<I", 44100) + struct.pack("<iii", 0, 128000, 0)
            + bytes([0xB8, 0x01]))
    return (ogg_page(head, 0) + ogg_page(bytes(audio_payload), granule, 1))


def wav_bytes(frames=80000):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(bytes(frames * 2))
    return buffer.getvalue()


class ProbeWindowTests(unittest.TestCase):
    def test_window_cut_inside_a_validated_frame(self):
        whole = FRAME * 4000                      # 1,668,000 bytes
        info = probe_bytes(whole[:65536], total_size=len(whole))
        self.assertEqual(info.format, "mp3")
        self.assertIsNone(info.duration_seconds)  # never a partial lie
        self.assertEqual(info.size_bytes, 1_668_000)
        self.assertEqual(info.bitrate_kbps, 128.0)
        self.assertTrue(info.estimated)
        self.assertEqual(probe_bytes(whole[:1024 * 1024],
                                     total_size=len(whole)).format, "mp3")

    def test_window_ending_on_a_frame_boundary(self):
        whole = FRAME * 4000
        self.assertEqual(probe_bytes(whole[:417 * 157],
                                     total_size=len(whole)).format, "mp3")

    def test_window_cut_inside_the_next_header(self):
        whole = FRAME * 100
        for count in (1, 2, 3):
            with self.subTest(count=count):
                window = FRAME * 10 + FRAME[:count]
                self.assertEqual(probe_bytes(window, total_size=len(whole))
                                 .format, "mp3")
                for junk in (b"\x00", b"\xff\xf3", b"\xff\xfb\xf0",
                             b"\xff\xfb\x94"):
                    bad = FRAME * 10 + junk[:count] if count <= len(junk) \
                        else None
                    if bad is not None and junk[:count] != FRAME[:count]:
                        self.assertEqual(
                            probe_bytes(bad, total_size=len(whole)).format,
                            "unknown", junk)

    def test_frame_overrunning_the_real_file_is_truncation(self):
        window = FRAME * 10 + FRAME[:100]
        # The cut frame would end at 4,587; a 4,500-byte file is broken.
        self.assertEqual(probe_bytes(window, total_size=4500).format,
                         "unknown")
        self.assertEqual(probe_bytes(window, total_size=4587).format, "mp3")

    def test_unseen_remainder_too_small_for_a_header_refuses(self):
        # Boundary or header cut, 1-3 unseen bytes cannot hold the
        # next frame header: provably truncated, not merely unseen.
        self.assertEqual(probe_bytes(FRAME * 10, total_size=4170 + 3)
                         .format, "unknown")
        self.assertEqual(probe_bytes(FRAME * 10 + FRAME[:1],
                                     total_size=4170 + 3).format, "unknown")
        self.assertEqual(probe_bytes(FRAME * 10, total_size=4170 + 128)
                         .format, "mp3")   # room for an ID3v1 tag

    def test_vbr_window_reports_the_measured_average(self):
        window = FRAME * 10 + FRAME_64 * 10 + FRAME[:100]
        info = probe_bytes(window, total_size=1_000_000)
        self.assertEqual(info.format, "mp3")
        seconds = 20 * 1152 / 44100
        self.assertAlmostEqual(info.bitrate_kbps,
                               (4170 + 2080) * 8 / seconds / 1000)

    def test_stream_change_or_junk_inside_the_window_refuses(self):
        at_48k = bytes([0xFF, 0xFB, 0x94, 0x00]) + bytes(384 - 4)
        for window in (FRAME * 5 + at_48k + FRAME * 5,
                       FRAME * 5 + b"junk" * 500):
            self.assertEqual(probe_bytes(window, total_size=1_000_000)
                             .format, "unknown")

    def test_lone_sync_planted_frame_and_one_frame_refuse(self):
        for window in (b"\xff\xfb" + bytes(4000),
                       FRAME + bytes(4000),
                       b"plain text " * 10 + FRAME * 3,
                       FRAME + FRAME[:100]):       # under two frames
            self.assertEqual(probe_bytes(window, total_size=1_000_000)
                             .format, "unknown")

    def test_tag_bytes_by_coincidence_are_not_trimmed_in_a_window(self):
        window = bytearray(FRAME * 10 + FRAME[:200])
        window[-128:-125] = b"TAG"    # inside a real frame's payload
        self.assertEqual(probe_bytes(bytes(window), total_size=1_000_000)
                         .format, "mp3")

    def test_id3_fitting_the_window_and_id3_outgrowing_it(self):
        small = id3(32)
        self.assertEqual(probe_bytes(small + FRAME * 10 + FRAME[:9],
                                     total_size=1_000_000).format, "mp3")
        # This layer saw no audio; skipping the tag is the caller's job.
        big = id3(300_000)
        self.assertEqual(id3v2_length(big[:10]), 300_010)
        self.assertEqual(probe_bytes(big[:65536], total_size=1_000_000)
                         .format, "unknown")

    def test_total_size_contract(self):
        with self.assertRaises(ValueError):
            probe_bytes(FRAME * 3, total_size=100)
        whole = FRAME * 38
        self.assertEqual(probe_bytes(whole, total_size=len(whole)),
                         probe_bytes(whole))

    def test_strict_whole_file_did_not_loosen(self):
        whole = FRAME * 100
        self.assertEqual(probe_bytes(whole[:-100]).format, "unknown")
        self.assertEqual(probe_bytes(whole + b"TAG" + bytes(125)).format,
                         "mp3")
        self.assertEqual(probe_bytes(whole + b"junk").format, "unknown")
        self.assertAlmostEqual(probe_bytes(whole).duration_seconds,
                               100 * 1152 / 44100)

    def test_wav_flac_ogg_durations_by_the_real_total(self):
        wav = wav_bytes()                          # 80,000 frames, 10 s
        info = probe_bytes(wav[:1000], total_size=len(wav))
        self.assertEqual((info.format, info.duration_seconds), ("wav", 10.0))
        self.assertEqual(info.size_bytes, len(wav))

        packed = (44100 << 44) | (1 << 41) | (15 << 36) | (44100 * 100000)
        flac = (b"fLaC" + bytes([0x80]) + (34).to_bytes(3, "big")
                + struct.pack(">HH", 4096, 4096) + bytes(6)
                + packed.to_bytes(8, "big") + bytes(16))
        info = probe_bytes(flac, total_size=2_000_000_000)
        self.assertEqual((info.format, info.duration_seconds),
                         ("flac", 100000.0))

        ogg = ogg_bytes()                          # one granule second
        info = probe_bytes(ogg, total_size=len(ogg) * 50)
        self.assertEqual(info.format, "ogg")
        self.assertIsNone(info.duration_seconds)
        self.assertAlmostEqual(info.bitrate_kbps, len(ogg) * 8 / 1000)


class GateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.service = NetworkService(
            root / "data", node_port=0, lan_port=0, sync_interval=3600,
            enable_dht=False, enable_upnp=False, enable_lan=False,
            seed_starter=False)
        self.root = root
        self.count = 0

    def add(self, data, name="audio.mp3"):
        self.count += 1
        path = self.root / f"{self.count}-{name}"
        path.write_bytes(data)
        return self.service.add_audio(
            path, title=f"Obra {self.count}", author="Autora",
            license_text="CC0")

    def playable(self, data, chunk_size=262144):
        hashes = []
        for start in range(0, len(data), chunk_size):
            blob = data[start:start + chunk_size]
            digest = hashlib.sha256(blob).hexdigest()
            self.service.store.put_chunk(digest, blob)
            hashes.append(digest)
        chapter = Chapter(id="c1", title="Capítulo", start_seconds=0,
                          duration_seconds=60.0, chunk_hashes=hashes,
                          size_bytes=len(data), language="pt-BR")
        return self.service._chapter_playable(chapter, set(hashes))

    def download_gate(self, data):
        # The exact window + verdict the finished-download gate runs
        # on the materialized file (transport is covered elsewhere).
        self.count += 1
        path = self.root / f"dl-{self.count}.bin"
        path.write_bytes(data)
        head, total, _, id3_tag = self.service._file_audio_window(
            path, len(data), 65536)
        return self.service._audio_head_ok(head, total, mp3_only=id3_tag)

    def test_upload_mp3_over_one_mib_with_measured_duration(self):
        data = FRAME_32 * 12000                    # 1,248,000 bytes
        work_id = self.add(data)
        manifest = self.service._manifest_of(work_id)
        # 32 kbit/s measured: 312 s, not the old fixed-128 guess of 78.
        self.assertAlmostEqual(manifest.chapters[0].duration_seconds, 312.0)

    def test_network_mp3_over_64_kib_downloads_and_plays(self):
        data = FRAME * 4000
        self.assertTrue(self.download_gate(data))
        self.assertTrue(self.playable(data))

    def test_cover_art_tag_past_every_window(self):
        data = id3(300 * 1024) + FRAME * 1000
        self.assertTrue(self.add(data))
        self.assertTrue(self.download_gate(data))
        self.assertTrue(self.playable(data))
        self.assertTrue(self.add(id3(1200 * 1024) + FRAME * 1000))
        with self.assertRaises(NetworkError):
            self.add(id3(5000)[:5000])             # tag, no audio at all

    def test_tag_crossing_chunk_boundaries_and_tiny_chunks(self):
        # Tag ends just before 256 KiB; the audio window crosses chunks.
        self.assertTrue(self.playable(id3(261_990) + FRAME * 1000))
        # A third party's tiny chunks: the tag is skipped by offset.
        self.assertTrue(self.playable(id3(300 * 1024) + FRAME * 500,
                                      chunk_size=1024))

    def test_truncated_and_renamed_text_refuse_tail_is_a_named_limit(self):
        self.assertFalse(self.download_gate((FRAME * 158)[:65800]))
        with self.assertRaises(NetworkError):
            self.add(b"isto e um texto comum\n" * 100000)
        # Documented limit, named instead of faked: a sanity window
        # cannot see a broken tail. The hash proves the bytes; the
        # broken tail shows at play.
        data = FRAME * 200
        self.assertTrue(self.download_gate(data[:66000] + b"x" * 17400))

    def test_only_mp3_may_hide_behind_a_cover_art_tag(self):
        # The file is served as MP3, and a small tag never allowed
        # another format either: skipping a big tag must not start
        # cataloguing WAV or a container into an MP3 player.
        for hidden in (wav_bytes(400000),
                       b"\x00\x00\x00\x18ftypM4A " + bytes(100000),
                       ogg_bytes(60000)):
            data = id3(300 * 1024) + hidden
            self.assertFalse(self.download_gate(data))
            self.assertFalse(self.playable(data))
            with self.assertRaises(NetworkError):
                self.add(data)

    def test_other_formats_keep_their_verdicts(self):
        # Sane containers, not the forged heads the old shortcuts
        # waved through (see test_aac_m4a_probe_20261218).
        from tests.test_aac_m4a_probe_20261218 import adts_frame
        from tests.test_aac_m4a_probe_20261218 import m4a as m4a_bytes
        m4a = m4a_bytes(mdat_bytes=100000)
        aac = adts_frame(417) * 300
        for data in (m4a, aac, wav_bytes(400000), ogg_bytes(60000)):
            self.assertTrue(self.download_gate(data))
            self.assertTrue(self.playable(data))
        self.assertFalse(self.download_gate(b"not audio" * 10000))


if __name__ == "__main__":
    unittest.main()
