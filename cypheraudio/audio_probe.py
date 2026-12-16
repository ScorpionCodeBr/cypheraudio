"""Audio probing: identify a file and measure it from its own headers.

VOX replicates audio per chapter to cheap phones on weak links, so before
anything is catalogued or scheduled we need honest numbers: what format is
this really, how long does it play, and how many bytes will it cost someone
to fetch? This module answers from the bytes themselves -- magic numbers
and headers, never the file name, because a renamed file must not lie about
what it is.

Supported: WAV (RIFF), MP3 (MPEG audio frames, optional ID3v2 tag), Ogg
(Vorbis and Opus), and FLAC. Anything else, and anything too truncated to
read its essential header fields, reports format ``"unknown"`` with the
other fields ``None``. Probing never raises on garbage input: a corrupt or
foreign file is a fact to report, not an exception. (``probe_file`` still
raises ``OSError`` if the path itself cannot be read.)

``estimated`` is True when the duration was derived approximately (MP3,
where duration is inferred from file size and the first frame's bitrate --
exact for constant bitrate, approximate for variable bitrate). It is False
when the duration comes from sample counts stored in the file (WAV data
size over byte rate, Ogg granule position, FLAC total samples), and also
False when no duration could be determined at all.

This is probing, not decoding or integrity checking: Ogg page CRCs and
FLAC frame data are not verified here. Integrity in VOX comes from the
hash-identified chunk layer, which covers every byte regardless of format.

Standard library only.
"""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass
from pathlib import Path

__all__ = [
    "AudioInfo",
    "RECOMMENDED_BITRATES",
    "estimate_bytes",
    "probe_bytes",
    "probe_file",
    "seconds_for_bytes",
]

# Bitrate planning for speech-first content. Low bitrate means reach: at
# 24 kbps a one-hour chapter is about 10.8 MB, small enough to resume over
# a weak link and to share phone-to-phone, and spoken words stay clear far
# below music bitrates. Reach over fidelity -- a chapter someone can
# actually fetch beats a pristine one they cannot.
RECOMMENDED_BITRATES: dict[str, int] = {
    "speech_low": 24,
    "speech": 32,
    "speech_clear": 48,
    "music": 96,
}


@dataclass
class AudioInfo:
    """What probing learned about one audio file.

    ``format`` is one of ``"wav"``, ``"mp3"``, ``"ogg"``, ``"flac"``, or
    ``"unknown"``. Fields that could not be determined are ``None``.
    ``size_bytes`` is always the true size of the probed data.
    """

    format: str
    duration_seconds: float | None
    sample_rate: int | None
    channels: int | None
    bitrate_kbps: float | None
    size_bytes: int
    estimated: bool = False

    def to_dict(self) -> dict:
        """Return a plain JSON-ready dict of every field."""
        return {
            "format": self.format,
            "duration_seconds": self.duration_seconds,
            "sample_rate": self.sample_rate,
            "channels": self.channels,
            "bitrate_kbps": self.bitrate_kbps,
            "size_bytes": self.size_bytes,
            "estimated": self.estimated,
        }


def _unknown(size_bytes: int) -> AudioInfo:
    return AudioInfo(
        format="unknown",
        duration_seconds=None,
        sample_rate=None,
        channels=None,
        bitrate_kbps=None,
        size_bytes=size_bytes,
        estimated=False,
    )


def probe_bytes(data: bytes, filename: str = "") -> AudioInfo:
    """Probe audio from raw bytes, detecting the format by magic numbers.

    ``filename`` is accepted for call-site convenience and deliberately
    ignored: detection is by content, so a WAV named ``song.mp3`` still
    reports ``"wav"`` and garbage named ``song.wav`` reports ``"unknown"``.
    Never raises on malformed or truncated audio data.
    """
    del filename  # Detection is by magic, never by extension.
    data = bytes(data)
    size = len(data)
    try:
        if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
            return _probe_wav(data) or _unknown(size)
        if data[:4] == b"fLaC":
            return _probe_flac(data) or _unknown(size)
        if data[:4] == b"OggS":
            return _probe_ogg(data) or _unknown(size)
        # MP3 has no single magic: an optional ID3v2 tag, then MPEG audio
        # frame sync. Anything else falls through to unknown.
        return _probe_mp3(data) or _unknown(size)
    except (struct.error, IndexError, OverflowError, ValueError):
        # Defensive net: probing garbage must report, not raise. The
        # parsers below bounds-check, but a surprise here still becomes
        # an honest "unknown" instead of crashing an ingest run.
        return _unknown(size)


def probe_file(path: str | Path) -> AudioInfo:
    """Probe an audio file on disk. Raises ``OSError`` if unreadable."""
    data = Path(path).read_bytes()
    return probe_bytes(data, filename=str(path))


# ---------------------------------------------------------------------------
# WAV (RIFF)
# ---------------------------------------------------------------------------


def _probe_wav(data: bytes) -> AudioInfo | None:
    """Parse RIFF/WAVE chunks; exact duration is data bytes / byte rate."""
    size = len(data)
    if size < 12:
        return None
    channels = sample_rate = byte_rate = block_align = bits_per_sample = None
    data_bytes = 0
    saw_data = False

    offset = 12  # Past "RIFF", the RIFF size (often wrong; ignored), "WAVE".
    while offset + 8 <= size:
        chunk_id = data[offset : offset + 4]
        chunk_size = struct.unpack_from("<I", data, offset + 4)[0]
        body_start = offset + 8
        available = size - body_start
        # A declared size past the end of the file means truncation (or a
        # streaming placeholder such as 0xFFFFFFFF): only the bytes that
        # are really present can play, so measure those.
        body_size = min(chunk_size, available)

        if chunk_id == b"fmt ":
            if body_size < 16:
                return None  # Truncated essential header.
            (
                _audio_format,
                channels,
                sample_rate,
                byte_rate,
                block_align,
                bits_per_sample,
            ) = struct.unpack_from("<HHIIHH", data, body_start)
        elif chunk_id == b"data":
            saw_data = True
            data_bytes += body_size

        if chunk_size > available:
            break  # Truncated final chunk; nothing valid can follow it.
        # Chunks are word-aligned: an odd-sized chunk is followed by one
        # padding byte that is not part of its declared size.
        offset = body_start + chunk_size + (chunk_size & 1)

    if not channels or not sample_rate or not saw_data:
        return None
    if not byte_rate:
        # Some writers leave byte_rate zero; derive it from the frame size.
        if block_align:
            byte_rate = sample_rate * block_align
        elif bits_per_sample:
            byte_rate = sample_rate * channels * ((bits_per_sample + 7) // 8)
        else:
            return None
    return AudioInfo(
        format="wav",
        duration_seconds=data_bytes / byte_rate,
        sample_rate=sample_rate,
        channels=channels,
        bitrate_kbps=byte_rate * 8 / 1000,
        size_bytes=size,
        estimated=False,
    )


# ---------------------------------------------------------------------------
# MP3 (MPEG audio frames, optional ID3v2 tag)
# ---------------------------------------------------------------------------

# Bitrate tables in kbps, indexed by bitrate index 1..14 (0 = free format
# and 15 = bad, both rejected). Key: (version group, layer).
_MP3_BITRATES: dict[tuple[str, int], tuple[int, ...]] = {
    ("1", 1): (32, 64, 96, 128, 160, 192, 224, 256, 288, 320, 352, 384, 416, 448),
    ("1", 2): (32, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384),
    ("1", 3): (32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320),
    ("2", 1): (32, 48, 56, 64, 80, 96, 112, 128, 144, 160, 176, 192, 224, 256),
    ("2", 2): (8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160),
    ("2", 3): (8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160),
}

# Sample rates in Hz by version bits and sample-rate index 0..2 (3 reserved).
_MP3_SAMPLE_RATES: dict[int, tuple[int, int, int]] = {
    0b11: (44100, 48000, 32000),  # MPEG-1
    0b10: (22050, 24000, 16000),  # MPEG-2
    0b00: (11025, 12000, 8000),  # MPEG-2.5
}


def _id3v2_length(data: bytes) -> int | None:
    """Return the byte length of a leading ID3v2 tag, or None if absent.

    Returns -1 when a tag header is present but truncated or malformed,
    meaning no audio can be trusted to follow.
    """
    if data[:3] != b"ID3":
        return None
    if len(data) < 10:
        return -1
    flags = data[5]
    size_bytes = data[6:10]
    if any(b & 0x80 for b in size_bytes):
        return -1  # Tag size is synchsafe: 7 bits per byte.
    tag_size = (
        (size_bytes[0] << 21)
        | (size_bytes[1] << 14)
        | (size_bytes[2] << 7)
        | size_bytes[3]
    )
    total = 10 + tag_size + (10 if flags & 0x10 else 0)  # Optional footer.
    if total > len(data):
        return -1
    return total


def _parse_mp3_frame_header(data: bytes, offset: int) -> tuple[int, int, int] | None:
    """Parse one MPEG audio frame header at ``offset``.

    Returns ``(bitrate_kbps, sample_rate, channels)`` or None when the four
    bytes are not a valid frame header.
    """
    if offset + 4 > len(data):
        return None
    b0, b1, b2, b3 = data[offset : offset + 4]
    if b0 != 0xFF or (b1 & 0xE0) != 0xE0:
        return None  # Frame sync: eleven set bits.
    version_bits = (b1 >> 3) & 0x03
    layer_bits = (b1 >> 1) & 0x03
    if version_bits == 0b01 or layer_bits == 0b00:
        return None  # Reserved version / layer.
    layer = 4 - layer_bits  # 0b11 -> I, 0b10 -> II, 0b01 -> III.
    bitrate_index = (b2 >> 4) & 0x0F
    sample_index = (b2 >> 2) & 0x03
    if bitrate_index in (0, 15) or sample_index == 3:
        return None  # Free format / bad bitrate / reserved sample rate.
    group = "1" if version_bits == 0b11 else "2"  # MPEG-2 and 2.5 share tables.
    bitrate_kbps = _MP3_BITRATES[(group, layer)][bitrate_index - 1]
    sample_rate = _MP3_SAMPLE_RATES[version_bits][sample_index]
    channel_mode = (b3 >> 6) & 0x03
    channels = 1 if channel_mode == 0b11 else 2  # Stereo/joint/dual vs mono.
    return bitrate_kbps, sample_rate, channels


def _probe_mp3(data: bytes) -> AudioInfo | None:
    size = len(data)
    start = 0
    tag_length = _id3v2_length(data)
    if tag_length is not None:
        if tag_length < 0:
            return None
        start = tag_length

    # Find the first valid frame header. Scanning (rather than demanding a
    # frame at the very first byte) tolerates small junk prefixes some
    # encoders leave; strict header validation keeps garbage out.
    for offset in range(start, size - 3):
        if data[offset] != 0xFF:
            continue
        parsed = _parse_mp3_frame_header(data, offset)
        if parsed is None:
            continue
        bitrate_kbps, sample_rate, channels = parsed
        audio_bytes = size - offset
        # An ID3v1 tag (128 bytes starting "TAG") is metadata, not audio.
        if audio_bytes > 128 and data[size - 128 : size - 125] == b"TAG":
            audio_bytes -= 128
        duration = audio_bytes * 8 / (bitrate_kbps * 1000)
        return AudioInfo(
            format="mp3",
            duration_seconds=duration,
            sample_rate=sample_rate,
            channels=channels,
            bitrate_kbps=float(bitrate_kbps),
            size_bytes=size,
            estimated=True,
        )
    return None


# ---------------------------------------------------------------------------
# Ogg (Vorbis / Opus)
# ---------------------------------------------------------------------------

# Opus granule positions always count samples at 48 kHz, whatever the
# input sample rate recorded in OpusHead says (RFC 7845, section 4).
_OPUS_GRANULE_RATE = 48000


def _probe_ogg(data: bytes) -> AudioInfo | None:
    size = len(data)
    offset = 0
    channels: int | None = None
    sample_rate: int | None = None
    granule_rate: int | None = None  # Rate the granule clock counts at.
    last_granule: int | None = None
    pages = 0

    while offset + 27 <= size and data[offset : offset + 4] == b"OggS":
        if data[offset + 4] != 0:
            break  # Unknown Ogg version; stop trusting the stream here.
        granule = struct.unpack_from("<q", data, offset + 6)[0]
        segment_count = data[offset + 26]
        table_start = offset + 27
        if table_start + segment_count > size:
            break  # Truncated segment table.
        payload_size = sum(data[table_start : table_start + segment_count])
        payload_start = table_start + segment_count
        if payload_start + payload_size > size:
            break  # Truncated page; earlier pages still count.
        payload = data[payload_start : payload_start + payload_size]
        pages += 1
        if granule >= 0:
            last_granule = granule

        if pages == 1:
            parsed = _parse_ogg_id_header(payload)
            if parsed is None:
                return None  # Ogg container, but not Vorbis or Opus audio.
            channels, sample_rate, granule_rate = parsed

        offset = payload_start + payload_size

    if pages == 0 or channels is None or sample_rate is None:
        return None

    duration: float | None = None
    bitrate_kbps: float | None = None
    # A granule of 0 on the header page alone says nothing about length;
    # only a positive final granule yields a duration.
    if last_granule and granule_rate:
        duration = last_granule / granule_rate
        bitrate_kbps = size * 8 / duration / 1000  # Whole-file average.
    return AudioInfo(
        format="ogg",
        duration_seconds=duration,
        sample_rate=sample_rate,
        channels=channels,
        bitrate_kbps=bitrate_kbps,
        size_bytes=size,
        estimated=False,
    )


def _parse_ogg_id_header(payload: bytes) -> tuple[int, int, int] | None:
    """Parse a Vorbis or Opus identification header.

    Returns ``(channels, sample_rate, granule_rate)``. For Vorbis the
    granule clock is the stream sample rate; for Opus it is always 48 kHz
    even though OpusHead records the original input sample rate.
    """
    if payload[:7] == b"\x01vorbis":
        # \x01vorbis, version u32, channels u8, sample rate u32, ...
        if len(payload) < 16:
            return None
        channels = payload[11]
        sample_rate = struct.unpack_from("<I", payload, 12)[0]
        if not channels or not sample_rate:
            return None
        return channels, sample_rate, sample_rate
    if payload[:8] == b"OpusHead":
        # OpusHead, version u8, channels u8, pre-skip u16, input rate u32.
        if len(payload) < 16:
            return None
        channels = payload[9]
        sample_rate = struct.unpack_from("<I", payload, 12)[0]
        if not channels or not sample_rate:
            return None
        return channels, sample_rate, _OPUS_GRANULE_RATE
    return None


# ---------------------------------------------------------------------------
# FLAC
# ---------------------------------------------------------------------------


def _probe_flac(data: bytes) -> AudioInfo | None:
    size = len(data)
    # "fLaC", then the first metadata block must be STREAMINFO (type 0),
    # 34 bytes: block/frame sizes, a packed 64-bit field, then an MD5.
    if size < 4 + 4 + 34:
        return None
    block_type = data[4] & 0x7F
    block_length = int.from_bytes(data[5:8], "big")
    if block_type != 0 or block_length < 34:
        return None
    packed = int.from_bytes(data[8 + 10 : 8 + 18], "big")
    sample_rate = packed >> 44  # 20 bits
    channels = ((packed >> 41) & 0x07) + 1  # 3 bits, stored minus one.
    total_samples = packed & ((1 << 36) - 1)  # 36 bits; 0 means unknown.
    if not sample_rate:
        return None
    duration: float | None = None
    bitrate_kbps: float | None = None
    if total_samples:
        duration = total_samples / sample_rate
        bitrate_kbps = size * 8 / duration / 1000  # Whole-file average.
    return AudioInfo(
        format="flac",
        duration_seconds=duration,
        sample_rate=sample_rate,
        channels=channels,
        bitrate_kbps=bitrate_kbps,
        size_bytes=size,
        estimated=False,
    )


# ---------------------------------------------------------------------------
# Bitrate planning helpers
# ---------------------------------------------------------------------------


def estimate_bytes(duration_seconds: float, bitrate_kbps: float) -> int:
    """Bytes needed to hold ``duration_seconds`` at ``bitrate_kbps``.

    Rounds up: a planning number must never promise a chapter fits in
    fewer bytes than it will really take. Raises ``ValueError`` for a
    negative duration or a non-positive bitrate.
    """
    if duration_seconds < 0:
        raise ValueError("duration_seconds must not be negative")
    if bitrate_kbps <= 0:
        raise ValueError("bitrate_kbps must be positive")
    return math.ceil(duration_seconds * bitrate_kbps * 1000 / 8)


def seconds_for_bytes(nbytes: int, bitrate_kbps: float) -> float:
    """Seconds of audio that ``nbytes`` holds at ``bitrate_kbps``.

    Raises ``ValueError`` for a negative byte count or a non-positive
    bitrate.
    """
    if nbytes < 0:
        raise ValueError("nbytes must not be negative")
    if bitrate_kbps <= 0:
        raise ValueError("bitrate_kbps must be positive")
    return nbytes * 8 / (bitrate_kbps * 1000)
