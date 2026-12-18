"""Tests for cypheraudio.audio_probe.

Every fixture is synthesized in code -- no binary files in the repo. The
WAV oracle is the standard library ``wave`` module writing real frames;
MP3, Ogg, and FLAC fixtures are hand-built headers whose field values are
known exactly, so expected durations are arithmetic, not snapshots of the
implementation's own output.
"""

import io
import struct
import tempfile
import unittest
import wave
from pathlib import Path

from cypheraudio.audio_probe import (
    RECOMMENDED_BITRATES,
    AudioInfo,
    estimate_bytes,
    probe_bytes,
    probe_file,
    seconds_for_bytes,
)


def make_wav(sample_rate=8000, channels=1, frames=8000, sampwidth=2):
    """Real WAV bytes written by the wave module (the duration oracle)."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(sampwidth)
        wav.setframerate(sample_rate)
        wav.writeframes(b"\x00" * frames * channels * sampwidth)
    return buffer.getvalue()


def make_mp3_frame_header():
    # MPEG-1 Layer III, 128 kbps, 44100 Hz, stereo.
    return bytes([0xFF, 0xFB, 0x90, 0x00])


def make_mp3_frames(header, frame_length, count):
    """A chain of whole frames: each header where the last frame ends.

    One header glued to zero padding is not an MP3 (the adversarial
    suite rejects it), so fixtures build real frame chains. Payload
    bytes are zero; probing reads headers, not decoded audio.
    """
    frame = header + b"\x00" * (frame_length - len(header))
    return frame * count


def make_ogg_page(payload, granule, sequence=0, header_type=0):
    """One Ogg page. CRC is left zero: probing does not verify page CRCs."""
    segments = []
    remaining = len(payload)
    while remaining >= 255:
        segments.append(255)
        remaining -= 255
    segments.append(remaining)
    header = (
        b"OggS"
        + bytes([0, header_type])
        + struct.pack("<q", granule)
        + struct.pack("<I", 0x1234)  # stream serial
        + struct.pack("<I", sequence)
        + struct.pack("<I", 0)  # CRC (not verified by the probe)
        + bytes([len(segments)])
        + bytes(segments)
    )
    return header + payload


def vorbis_id_header(channels=2, sample_rate=44100):
    return (
        b"\x01vorbis"
        + struct.pack("<I", 0)  # version
        + bytes([channels])
        + struct.pack("<I", sample_rate)
        + struct.pack("<iii", 0, 128000, 0)  # bitrate max / nominal / min
        + bytes([0xB8, 0x01])  # block sizes, framing bit
    )


def opus_id_header(channels=1, sample_rate=48000, pre_skip=0):
    return (
        b"OpusHead"
        + bytes([1, channels])
        + struct.pack("<H", pre_skip)
        + struct.pack("<I", sample_rate)
        + struct.pack("<h", 0)  # output gain
        + bytes([0])  # channel mapping family
    )


def make_flac(sample_rate=44100, channels=2, total_samples=44100, bps=16):
    packed = (
        (sample_rate << 44)
        | ((channels - 1) << 41)
        | ((bps - 1) << 36)
        | total_samples
    )
    streaminfo = (
        struct.pack(">HH", 4096, 4096)  # min / max block size
        + b"\x00\x00\x00\x00\x00\x00"  # min / max frame size
        + packed.to_bytes(8, "big")
        + b"\x00" * 16  # MD5 of the unencoded audio
    )
    assert len(streaminfo) == 34
    return b"fLaC" + bytes([0x80]) + (34).to_bytes(3, "big") + streaminfo


class WavTests(unittest.TestCase):
    def test_wave_module_oracle_exact_duration(self):
        data = make_wav(sample_rate=8000, channels=1, frames=8000)
        info = probe_bytes(data)
        self.assertEqual(info.format, "wav")
        self.assertEqual(info.duration_seconds, 1.0)
        self.assertEqual(info.sample_rate, 8000)
        self.assertEqual(info.channels, 1)
        # 8000 Hz * 1 channel * 16 bits = 128 kbps.
        self.assertEqual(info.bitrate_kbps, 128.0)
        self.assertEqual(info.size_bytes, len(data))
        self.assertFalse(info.estimated)

    def test_stereo_fractional_duration(self):
        data = make_wav(sample_rate=44100, channels=2, frames=22050)
        info = probe_bytes(data)
        self.assertEqual(info.format, "wav")
        self.assertAlmostEqual(info.duration_seconds, 0.5)
        self.assertEqual(info.channels, 2)
        self.assertEqual(info.sample_rate, 44100)

    def test_odd_sized_chunk_padding_is_skipped(self):
        # Hand-built WAV with an odd-sized JUNK chunk (plus its pad byte)
        # between fmt and data: misreading the pad would lose the data.
        fmt = struct.pack("<HHIIHH", 1, 1, 8000, 16000, 2, 16)
        junk = b"JUNK" + struct.pack("<I", 3) + b"abc" + b"\x00"  # + pad
        pcm = b"\x00" * 16000  # 1 second at byte rate 16000
        body = (
            b"WAVE"
            + b"fmt "
            + struct.pack("<I", len(fmt))
            + fmt
            + junk
            + b"data"
            + struct.pack("<I", len(pcm))
            + pcm
        )
        data = b"RIFF" + struct.pack("<I", len(body)) + body
        info = probe_bytes(data)
        self.assertEqual(info.format, "wav")
        self.assertEqual(info.duration_seconds, 1.0)
        self.assertEqual(info.sample_rate, 8000)

    def test_truncated_data_chunk_measures_present_bytes(self):
        data = make_wav(sample_rate=8000, channels=1, frames=8000)
        info = probe_bytes(data[: len(data) - 8000])  # Half the PCM gone.
        self.assertEqual(info.format, "wav")
        self.assertAlmostEqual(info.duration_seconds, 0.5)


class Mp3Tests(unittest.TestCase):
    def test_first_frame_header_and_estimated_duration(self):
        # MPEG-1 Layer III at 128 kbps / 44100 Hz: each frame is
        # 144*128000//44100 = 417 bytes and carries 1152 samples, so
        # 38 frames play 38*1152/44100 seconds.
        data = make_mp3_frames(make_mp3_frame_header(), 417, 38)
        info = probe_bytes(data)
        self.assertEqual(info.format, "mp3")
        self.assertEqual(info.bitrate_kbps, 128.0)
        self.assertEqual(info.sample_rate, 44100)
        self.assertEqual(info.channels, 2)
        self.assertAlmostEqual(info.duration_seconds, 38 * 1152 / 44100)
        self.assertTrue(info.estimated)

    def test_id3v2_tag_is_skipped(self):
        tag_payload = b"\xff\xfb\x00\x00" + b"x" * 16  # Fake sync inside.
        synchsafe = bytes(
            [
                (len(tag_payload) >> 21) & 0x7F,
                (len(tag_payload) >> 14) & 0x7F,
                (len(tag_payload) >> 7) & 0x7F,
                len(tag_payload) & 0x7F,
            ]
        )
        tag = b"ID3" + bytes([3, 0, 0]) + synchsafe + tag_payload
        audio = make_mp3_frames(make_mp3_frame_header(), 417, 38)
        info = probe_bytes(tag + audio)
        self.assertEqual(info.format, "mp3")
        self.assertEqual(info.bitrate_kbps, 128.0)
        # Tag bytes are not audio: duration counts frames only.
        self.assertAlmostEqual(info.duration_seconds, 38 * 1152 / 44100)
        self.assertEqual(info.size_bytes, len(tag) + len(audio))

    def test_mpeg2_mono_low_bitrate(self):
        # MPEG-2 Layer III, bitrate index 8 -> 64 kbps, 22050 Hz, mono.
        # Each frame is 72*64000//22050 = 208 bytes, 576 samples, so
        # 38 frames play 38*576/22050 seconds.
        header = bytes([0xFF, 0xF3, 0x80, 0xC0])
        data = make_mp3_frames(header, 208, 38)
        info = probe_bytes(data)
        self.assertEqual(info.format, "mp3")
        self.assertEqual(info.bitrate_kbps, 64.0)
        self.assertEqual(info.sample_rate, 22050)
        self.assertEqual(info.channels, 1)
        self.assertAlmostEqual(info.duration_seconds, 38 * 576 / 22050)
        self.assertTrue(info.estimated)

    def test_invalid_frame_headers_are_not_mp3(self):
        # Reserved version, reserved layer, bad bitrate index, reserved
        # sample-rate index: none may be accepted as a frame.
        for header in (
            bytes([0xFF, 0xEB, 0x90, 0x00]),  # reserved version
            bytes([0xFF, 0xF9, 0x90, 0x00]),  # reserved layer
            bytes([0xFF, 0xFB, 0xF0, 0x00]),  # bad bitrate index 15
            bytes([0xFF, 0xFB, 0x9C, 0x00]),  # reserved sample-rate index
        ):
            with self.subTest(header=header.hex()):
                info = probe_bytes(header + b"\x00" * 100)
                self.assertEqual(info.format, "unknown")


class OggTests(unittest.TestCase):
    def test_vorbis_duration_from_last_granule(self):
        data = make_ogg_page(
            vorbis_id_header(channels=2, sample_rate=44100),
            granule=0,
            sequence=0,
            header_type=0x02,
        ) + make_ogg_page(b"\x00" * 100, granule=44100, sequence=1,
                          header_type=0x04)
        info = probe_bytes(data)
        self.assertEqual(info.format, "ogg")
        self.assertEqual(info.channels, 2)
        self.assertEqual(info.sample_rate, 44100)
        self.assertAlmostEqual(info.duration_seconds, 1.0)
        self.assertFalse(info.estimated)
        self.assertIsNotNone(info.bitrate_kbps)

    def test_opus_granule_clock_is_always_48khz(self):
        # Input rate says 16000, but Opus granules count at 48000 Hz:
        # a final granule of 48000 is one second, not three.
        data = make_ogg_page(
            opus_id_header(channels=1, sample_rate=16000),
            granule=0,
            sequence=0,
            header_type=0x02,
        ) + make_ogg_page(b"\x00" * 50, granule=48000, sequence=1,
                          header_type=0x04)
        info = probe_bytes(data)
        self.assertEqual(info.format, "ogg")
        self.assertEqual(info.channels, 1)
        self.assertEqual(info.sample_rate, 16000)
        self.assertAlmostEqual(info.duration_seconds, 1.0)

    def test_no_granule_means_no_duration(self):
        data = make_ogg_page(
            vorbis_id_header(), granule=0, sequence=0, header_type=0x02
        ) + make_ogg_page(b"\x00" * 10, granule=-1, sequence=1)
        info = probe_bytes(data)
        self.assertEqual(info.format, "ogg")
        self.assertIsNone(info.duration_seconds)
        self.assertIsNone(info.bitrate_kbps)
        self.assertEqual(info.sample_rate, 44100)

    def test_large_payload_segment_table(self):
        payload = vorbis_id_header() + b"\x00" * 300  # Segments 255 + 75.
        data = make_ogg_page(payload, granule=0, sequence=0)
        info = probe_bytes(data)
        self.assertEqual(info.format, "ogg")
        self.assertEqual(info.channels, 2)


class FlacTests(unittest.TestCase):
    def test_streaminfo_fields_and_duration(self):
        info = probe_bytes(make_flac(sample_rate=44100, channels=2,
                                     total_samples=44100))
        self.assertEqual(info.format, "flac")
        self.assertEqual(info.sample_rate, 44100)
        self.assertEqual(info.channels, 2)
        self.assertAlmostEqual(info.duration_seconds, 1.0)
        self.assertFalse(info.estimated)

    def test_mono_and_unknown_total_samples(self):
        info = probe_bytes(make_flac(sample_rate=16000, channels=1,
                                     total_samples=0))
        self.assertEqual(info.format, "flac")
        self.assertEqual(info.sample_rate, 16000)
        self.assertEqual(info.channels, 1)
        self.assertIsNone(info.duration_seconds)
        self.assertIsNone(info.bitrate_kbps)


class UnknownAndRobustnessTests(unittest.TestCase):
    def test_garbage_and_empty_are_unknown(self):
        for data in (b"", b"not audio at all", bytes(range(256)) * 4):
            with self.subTest(size=len(data)):
                info = probe_bytes(data)
                self.assertEqual(info.format, "unknown")
                self.assertIsNone(info.duration_seconds)
                self.assertIsNone(info.sample_rate)
                self.assertIsNone(info.channels)
                self.assertIsNone(info.bitrate_kbps)
                self.assertEqual(info.size_bytes, len(data))
                self.assertFalse(info.estimated)

    def test_truncated_headers_are_unknown_and_never_raise(self):
        truncated = [
            b"RIFF",                       # WAV magic only
            b"RIFF\x24\x00\x00\x00WAVE",   # WAV with no chunks
            b"fLaC\x80\x00",               # FLAC cut inside STREAMINFO
            b"OggS\x00\x02",               # Ogg cut inside page header
            b"ID3\x03\x00\x00\x00\x00",    # ID3v2 header cut short
            b"\xff\xfb\x90",               # MP3 frame header cut short
        ]
        for data in truncated:
            with self.subTest(data=data):
                self.assertEqual(probe_bytes(data).format, "unknown")

    def test_magic_wins_over_filename(self):
        wav_data = make_wav()
        self.assertEqual(probe_bytes(wav_data, "song.mp3").format, "wav")
        self.assertEqual(probe_bytes(b"junk", "song.wav").format, "unknown")
        self.assertEqual(probe_bytes(make_flac(), "song.ogg").format, "flac")

    def test_to_dict_round_trip_fields(self):
        info = AudioInfo("mp3", 12.5, 44100, 2, 128.0, 200000, True)
        self.assertEqual(
            info.to_dict(),
            {
                "format": "mp3",
                "duration_seconds": 12.5,
                "sample_rate": 44100,
                "channels": 2,
                "bitrate_kbps": 128.0,
                "size_bytes": 200000,
                "estimated": True,
                "codec": None,
            },
        )

    def test_probe_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "chapter.bin"
            path.write_bytes(make_wav(frames=4000))
            info = probe_file(path)
            self.assertEqual(info.format, "wav")
            self.assertAlmostEqual(info.duration_seconds, 0.5)


class PlanningHelperTests(unittest.TestCase):
    def test_recommended_bitrates(self):
        self.assertEqual(
            RECOMMENDED_BITRATES,
            {"speech_low": 24, "speech": 32, "speech_clear": 48,
             "music": 96},
        )

    def test_estimate_bytes(self):
        # One hour of low-bitrate speech: 3600 s * 24 kbps = 10.8 MB.
        self.assertEqual(estimate_bytes(3600, 24), 10_800_000)
        self.assertEqual(estimate_bytes(1, 128), 16000)
        self.assertEqual(estimate_bytes(0, 32), 0)
        # Rounds up so a plan never under-promises the byte cost.
        self.assertEqual(estimate_bytes(0.001, 24), 3)

    def test_seconds_for_bytes(self):
        self.assertAlmostEqual(seconds_for_bytes(16000, 128), 1.0)
        self.assertAlmostEqual(seconds_for_bytes(10_800_000, 24), 3600.0)
        self.assertEqual(seconds_for_bytes(0, 32), 0.0)

    def test_helpers_round_trip(self):
        for kbps in RECOMMENDED_BITRATES.values():
            self.assertAlmostEqual(
                seconds_for_bytes(estimate_bytes(600, kbps), kbps), 600.0
            )

    def test_invalid_arguments_raise_value_error(self):
        for call in (
            lambda: estimate_bytes(-1, 32),
            lambda: estimate_bytes(10, 0),
            lambda: estimate_bytes(10, -32),
            lambda: seconds_for_bytes(-1, 32),
            lambda: seconds_for_bytes(100, 0),
        ):
            with self.assertRaises(ValueError):
                call()


if __name__ == "__main__":
    unittest.main()
