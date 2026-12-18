"""AAC and M4A are probed for real: a frame chain, a walk of boxes.

Reproduced before the fix: the app gate accepted ``ftyp`` plus zeros, a
HEIC brand, and two ADTS sync bytes plus zeros, while the probe knew
neither format -- so a photo, a DRM file or plain junk was born a
catalogued work that never plays, and real M4A/AAC got no measured
duration. The probe now judges both, windows included; the gate must
simply ask it (its two shortcuts go away in the same release).

Fixtures are hand-built from the ADTS and ISO-BMFF layouts, expected
numbers arithmetic on the declared fields, never the probe's own
output. Real files were also checked by hand before landing: locally
encoded AAC (1.47 MB), M4A with moov at the end (4.87 MB) and
faststart M4A all passed whole and by 64 KiB / 1 MiB heads, with the
mvhd and frame durations matching the encoder's.
"""

import struct
import unittest

from cypheraudio.audio_probe import probe_bytes


def adts_frame(length=200, rate_index=4, channels=2, crc=False, blocks=1):
    """One ADTS frame: AAC LC, rate index 4 = 44,100 Hz, by hand."""
    header = bytes((
        0xFF, 0xF0 if crc else 0xF1,
        (1 << 6) | (rate_index << 2) | (channels >> 2),
        ((channels & 3) << 6) | (length >> 11),
        (length >> 3) & 0xFF,
        ((length & 7) << 5) | 0x1F,
        0xFC | (blocks - 1),
    ))
    return header + bytes(length - 7)


def box(kind, payload=b""):
    return struct.pack(">I", 8 + len(payload)) + kind + payload


def mvhd(seconds=90, timescale=1000, version=0):
    if version == 1:
        body = (b"\x01\0\0\0" + bytes(16)
                + struct.pack(">IQ", timescale, seconds * timescale))
    else:
        body = (b"\x00\0\0\0" + bytes(8)
                + struct.pack(">II", timescale, seconds * timescale))
    return box(b"mvhd", body + bytes(80))


FTYP = box(b"ftyp", b"M4A " + struct.pack(">I", 512) + b"M4A isom")
MOOV = box(b"moov", mvhd() + box(b"free", bytes(16)))


def m4a(mdat_bytes=4000, ftyp=FTYP, moov_first=False):
    parts = [box(b"mdat", bytes(mdat_bytes)), MOOV]
    if moov_first:
        parts.reverse()
    return ftyp + box(b"free", b"") + b"".join(parts)


class AdtsTests(unittest.TestCase):
    def test_whole_chain_measured(self):
        info = probe_bytes(adts_frame() * 100)
        self.assertEqual(info.format, "aac")
        self.assertEqual((info.sample_rate, info.channels), (44100, 2))
        self.assertAlmostEqual(info.duration_seconds, 100 * 1024 / 44100)
        self.assertAlmostEqual(info.bitrate_kbps,
                               20000 * 8 / (100 * 1024 / 44100) / 1000)
        self.assertTrue(info.estimated)

    def test_windows_cut_mid_frame_and_in_header(self):
        data = adts_frame(417) * 400  # 166,800 bytes
        for window in (65536, 417 * 10 + 3, 417 * 10 + 6, 417 * 10):
            info = probe_bytes(data[:window], total_size=len(data))
            self.assertEqual(info.format, "aac", window)
            self.assertIsNone(info.duration_seconds)
            self.assertGreater(info.bitrate_kbps, 100)

    def test_crc_frames_and_id3v1_tail(self):
        data = adts_frame(crc=True) * 20 + b"TAG" + bytes(125)
        self.assertEqual(probe_bytes(data).format, "aac")

    def test_forged_and_broken_refused(self):
        good = adts_frame() * 20
        cases = {
            "sync+zeros": b"\xff\xf1" + bytes(2000),
            "reserved rate": adts_frame(rate_index=13) * 20,
            "shifted frame": adts_frame() + b"\x00" + adts_frame() * 19,
            "rate changes": adts_frame() * 10 + adts_frame(rate_index=3) * 10,
            "truncated": good[:-50],
            "trailing junk": good + b"junk",
            "length past file": adts_frame(8000)[:100],
            "behind ID3v2": b"ID3\x03\0\0\0\0\0\0" + good,
        }
        for name, data in cases.items():
            self.assertEqual(probe_bytes(data).format, "unknown", name)
        # A window whose cut frame overruns the real file is truncation.
        self.assertEqual(
            probe_bytes(good[:1050], total_size=1100).format, "unknown")
        # Junk where the next header must start, inside a window.
        bad = adts_frame() * 10 + b"\x00\x01\x02"
        self.assertEqual(
            probe_bytes(bad, total_size=99999).format, "unknown")


class M4aTests(unittest.TestCase):
    def test_whole_file_duration_from_mvhd(self):
        info = probe_bytes(m4a())
        self.assertEqual(info.format, "m4a")
        self.assertEqual(info.duration_seconds, 90.0)
        self.assertAlmostEqual(info.bitrate_kbps,
                               info.size_bytes * 8 / 90 / 1000)
        v1 = box(b"moov", mvhd(61, version=1))
        data = FTYP + box(b"mdat", bytes(2000)) + v1
        self.assertEqual(probe_bytes(data).duration_seconds, 61.0)

    def test_moov_at_end_survives_heads_without_invented_time(self):
        data = m4a(mdat_bytes=2_000_000)
        for window in (65536, 1024 * 1024):
            info = probe_bytes(data[:window], total_size=len(data))
            self.assertEqual(info.format, "m4a", window)
            self.assertIsNone(info.duration_seconds)

    def test_faststart_head_knows_duration(self):
        data = m4a(mdat_bytes=2_000_000, moov_first=True)
        info = probe_bytes(data[:65536], total_size=len(data))
        self.assertEqual((info.format, info.duration_seconds), ("m4a", 90.0))

    def test_size_zero_and_64_bit_boxes(self):
        to_end = FTYP + MOOV + struct.pack(">I", 0) + b"mdat" + bytes(3000)
        self.assertEqual(probe_bytes(to_end).format, "m4a")
        big = (struct.pack(">I", 1) + b"mdat"
               + struct.pack(">Q", 16 + 3000) + bytes(3000))
        self.assertEqual(probe_bytes(FTYP + big + MOOV).format, "m4a")

    def test_forged_and_non_audio_refused(self):
        def brand(major):
            return m4a(ftyp=box(b"ftyp", major + bytes(4) + major))
        cases = {
            "ftyp+zeros": b"\x00\x00\x00\x18ftypM4A " + bytes(2000),
            "heic": brand(b"heic"), "avif": brand(b"avif"),
            "drm": brand(b"M4P "),
            "incoherent ftyp": m4a(ftyp=box(b"ftyp", b"M4A " + bytes(6))),
            "unknown second box": FTYP + box(b"zzzz", bytes(9)) + MOOV,
            "box past eof": FTYP + struct.pack(">I", 10**7) + b"mdat"
                            + bytes(100),
            "no moov": FTYP + box(b"mdat", bytes(3000)),
            "no mdat": FTYP + MOOV,
            "trailing junk": m4a() + b"junk",
            "ftyp alone": FTYP,
        }
        for name, data in cases.items():
            self.assertEqual(probe_bytes(data).format, "unknown", name)
        # A head that sees only ftyp and a giant free box proves nothing.
        head = FTYP + struct.pack(">I", 500000) + b"free" + bytes(65000)
        self.assertEqual(
            probe_bytes(head, total_size=900000).format, "unknown")

    def test_lying_mvhd_loses_duration_not_the_file(self):
        moov = box(b"moov", mvhd(seconds=10**7, timescale=1))
        info = probe_bytes(FTYP + box(b"mdat", bytes(3000)) + moov)
        self.assertEqual(info.format, "m4a")
        self.assertIsNone(info.duration_seconds)

    def test_video_brand_is_an_honest_head_level_limit(self):
        # "isom" may be video; only the moov's tracks could say, and
        # they sit at the end. Documented, not promised away.
        data = m4a(ftyp=box(b"ftyp", b"isom" + bytes(4) + b"isom"))
        self.assertEqual(probe_bytes(data).format, "m4a")


if __name__ == "__main__":
    unittest.main()
