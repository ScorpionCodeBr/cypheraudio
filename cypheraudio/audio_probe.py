"""Audio probing: identify a file and measure it from its own headers.

VOX replicates audio per chapter to cheap phones on weak links, so before
anything is catalogued or scheduled we need honest numbers: what format is
this really, how long does it play, and how many bytes will it cost someone
to fetch? This module answers from the bytes themselves -- magic numbers
and headers, never the file name, because a renamed file must not lie about
what it is.

Supported: WAV (RIFF), MP3 (MPEG audio frames, optional ID3v2 tag), Ogg
(Vorbis and Opus), FLAC, AAC (an ADTS frame chain), M4A (an ISO-BMFF
box walk -- sane boxes, never a bare ``ftyp``), and WebM (an EBML walk
that must name a real Opus or Vorbis track and reach its blocks).
Anything else, and anything too truncated to read its
essential header fields, reports format ``"unknown"`` with the other
fields ``None``. Probing never raises on garbage input: a corrupt or
foreign file is a fact to report, not an exception. (``probe_file`` still
raises ``OSError`` if the path itself cannot be read.)

``estimated`` is True when the duration was derived approximately (MP3,
where duration is summed from frame headers and an encoder delay
recorded in a Xing/Info header is not subtracted). It is False when
the duration comes from sample counts stored in the file (WAV frame
geometry, Ogg granule position, FLAC total samples), and also False
when no duration could be determined at all. Header claims that
contradict the bytes -- a lying WAV byte_rate, an Ogg granule or FLAC
sample count implying an impossibly low average bitrate, a lone MP3
sync pattern with no second frame where the first frame's length
requires one -- are rejected or reported without a duration, never
catalogued at face value.

Probing is not decoding or integrity checking: FLAC frame data is not
verified here, and an Ogg CRC is checked only where an exact clock or a
split depends on it. Integrity in VOX comes from the
hash-identified chunk layer, which covers every byte regardless of format.

Standard library only.
"""

from __future__ import annotations

import binascii
import math
import struct
from dataclasses import dataclass
from pathlib import Path

__all__ = [
    "AudioInfo",
    "RECOMMENDED_BITRATES",
    "estimate_bytes",
    "id3v2_length",
    "probe_bytes",
    "duration_from_tail",
    "split_long_plan",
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

    ``format`` is one of ``"wav"``, ``"mp3"``, ``"ogg"``, ``"flac"``,
    ``"aac"``, ``"m4a"``, ``"webm"``, or ``"unknown"``. ``codec``
    names only what the bytes prove (``"vorbis"``/``"opus"`` in Ogg
    and WebM, the MPEG layer behind ``"mp3"`` -- Layer II is not
    MP3 -- ``"pcm"``/``"float"``, ``"flac"``, ``"aac"``); it stays
    ``None`` where the probe reads the container only (M4A may hold
    AAC, ALAC or video, and no header read here tells them apart),
    for a WAVE_FORMAT_EXTENSIBLE subformat it never opened, and for
    a WebM whose audio tracks disagree. Undetermined fields are
    ``None``.
    ``size_bytes`` is always the true size of the probed data.
    """

    format: str
    duration_seconds: float | None
    sample_rate: int | None
    channels: int | None
    bitrate_kbps: float | None
    size_bytes: int
    estimated: bool = False
    codec: str | None = None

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
            "codec": self.codec,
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


def probe_bytes(data: bytes, filename: str = "", *,
                total_size: int | None = None) -> AudioInfo:
    """Probe audio from raw bytes, detecting the format by magic numbers.

    ``filename`` is accepted for call-site convenience and deliberately
    ignored: detection is by content, so a WAV named ``song.mp3`` still
    reports ``"wav"`` and garbage named ``song.wav`` reports ``"unknown"``.
    Never raises on malformed or truncated audio data.

    The head is not the file: with ``total_size`` larger than ``data``,
    ``data`` is an initial window of a file that size and the same strict
    checks run inside the window -- an MP3 chain must consume it whole,
    ending on a frame boundary, inside a validated frame, or inside a
    possible header of the same stream. A window proves format sanity,
    never the tail; byte integrity stays with the hash layer, and a
    duration the window cannot know is ``None``, with the bitrate it
    measured, instead of a partial number pretending to be the whole.
    Without ``total_size`` (or equal to the data) the whole file is
    judged, exactly as before.
    """
    del filename  # Detection is by magic, never by extension.
    if not isinstance(data, (bytes, bytearray, memoryview)):
        # bytes(100) would silently invent 100 zero bytes; that is not
        # probing, it is fabrication. Non-bytes input is a caller bug.
        raise TypeError(
            f"probe_bytes needs bytes, got {type(data).__name__}"
        )
    data = bytes(data)
    size = len(data)
    if total_size is None:
        total_size = size
    if isinstance(total_size, bool) or not isinstance(total_size, int) \
            or total_size < size:
        raise ValueError("total_size must be an int at least len(data)")
    try:
        if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
            return _probe_wav(data, total_size) or _unknown(total_size)
        if data[:4] == b"fLaC":
            return _probe_flac(data, total_size) or _unknown(total_size)
        if data[:4] == b"OggS":
            return _probe_ogg(data, total_size) or _unknown(total_size)
        if data[4:8] == b"ftyp":
            return _probe_m4a(data, total_size) or _unknown(total_size)
        if data[:4] == b"\x1a\x45\xdf\xa3":
            return _probe_webm(data, total_size) or _unknown(total_size)
        if size >= 2 and data[0] == 0xFF and (data[1] & 0xF6) == 0xF0:
            # ADTS (zero layer bits), never MP3. No ID3v2: the app
            # serves a tagged file as MP3, so AAC behind one stays out.
            return _probe_adts(data, total_size) or _unknown(total_size)
        # MP3 has no single magic: an optional ID3v2 tag, then MPEG audio
        # frame sync. Anything else falls through to unknown.
        return _probe_mp3(data, total_size) or _unknown(total_size)
    except (struct.error, IndexError, OverflowError, ValueError):
        # Defensive net: probing garbage must report, not raise. The
        # parsers below bounds-check, but a surprise here still becomes
        # an honest "unknown" instead of crashing an ingest run.
        return _unknown(total_size)


# The one-chapter cap the CLI already refuses past: a whole-file
# probe holds the file in memory, so past this it refuses by name
# instead of freezing a cheap machine. Larger works are probed by
# window (``probe_bytes`` with ``total_size``), as the app does.
MAX_PROBE_FILE_BYTES = 512_000_000


def probe_file(path: str | Path) -> AudioInfo:
    """Probe an audio file on disk, whole. Raises ``OSError`` if
    unreadable, ``ValueError`` past ``MAX_PROBE_FILE_BYTES``."""
    with Path(path).open("rb") as handle:
        data = handle.read(MAX_PROBE_FILE_BYTES + 1)
    if len(data) > MAX_PROBE_FILE_BYTES:
        raise ValueError(
            "audio file too large to probe whole (over "
            f"{MAX_PROBE_FILE_BYTES // 1_000_000} MB); probe a window "
            "with probe_bytes(total_size=...) or split it into chapters")
    return probe_bytes(data, filename=str(path))


# ---------------------------------------------------------------------------
# WAV (RIFF)
# ---------------------------------------------------------------------------


# Plausible field ranges for a speech chapter. A header outside these
# bounds is not a recording VOX can catalogue; it is a lie or corruption,
# and reporting its numbers would poison the catalog and scheduler.
_MAX_CHANNELS = 64
_MIN_SAMPLE_RATE = 1000
_MAX_SAMPLE_RATE = 768000


def _probe_wav(data: bytes, total_size: int) -> AudioInfo | None:
    """Parse RIFF/WAVE chunks; duration comes from frame geometry.

    The frame geometry (channels x bytes per sample, at the sample
    rate) is the ground truth: ``byte_rate`` in the header is only a
    claim, and a lying byte_rate must not inflate or shrink the
    duration the catalog trusts. The fmt chunk must come before the
    single data chunk, exactly as the RIFF spec lays the file out;
    a data chunk before fmt, or a second data chunk, is rejected
    rather than reinterpreted after the fact.
    """
    size = len(data)
    if size < 12:
        return None
    fmt: tuple[int, int, int, int, int, int] | None = None
    data_bytes: int | None = None

    offset = 12  # Past "RIFF", the RIFF size (often wrong; ignored), "WAVE".
    # Real files carry a handful of top-level chunks; half a million
    # empty ones measured 320 ms in 4 MB and scale with the file.
    for _ in range(4096):
        if offset + 8 > size:
            break
        chunk_id = data[offset : offset + 4]
        chunk_size = struct.unpack_from("<I", data, offset + 4)[0]
        body_start = offset + 8
        available = size - body_start
        # A declared size past the end of the file means truncation (or a
        # streaming placeholder such as 0xFFFFFFFF): only the bytes that
        # are really present can play, so measure those.
        body_size = min(chunk_size, available)

        if chunk_id == b"fmt ":
            if fmt is not None or data_bytes is not None:
                return None  # Duplicate fmt, or fmt after data.
            if body_size < 16:
                return None  # Truncated essential header.
            fmt = struct.unpack_from("<HHIIHH", data, body_start)
        elif chunk_id == b"data":
            if fmt is None or data_bytes is not None:
                return None  # Data before fmt, or a second data chunk.
            # In a window the declared body may run past what was
            # read; the real total bounds it, so the duration is
            # the file's, not the window's. (A data chunk hiding
            # behind huge LIST/bext chunks past the window is still
            # refused: rare, and the window saw no audio.)
            data_bytes = min(chunk_size, total_size - body_start)

        if chunk_size > available:
            break  # Truncated final chunk; nothing valid can follow it.
        # Chunks are word-aligned: an odd-sized chunk is followed by one
        # padding byte that is not part of its declared size.
        offset = body_start + chunk_size + (chunk_size & 1)
    else:
        if offset + 8 <= size:
            return None  # Past the chunk cap: unseen is not trusted.

    if fmt is None or data_bytes is None:
        return None
    audio_format, channels, sample_rate, _byte_rate, block_align, bits = fmt
    # PCM (1), IEEE float (3), and WAVE_FORMAT_EXTENSIBLE (0xFFFE) are
    # the uncompressed layouts whose frame geometry is channels x
    # sample width. Anything else is not measured by guessing.
    if audio_format not in (1, 3, 0xFFFE):
        return None
    if not 1 <= channels <= _MAX_CHANNELS:
        return None
    if not _MIN_SAMPLE_RATE <= sample_rate <= _MAX_SAMPLE_RATE:
        return None
    if bits not in (8, 16, 24, 32, 64):
        return None
    frame_bytes = channels * (bits // 8)
    if block_align != frame_bytes:
        return None  # Geometry contradicts itself; trust neither number.
    frames = data_bytes // frame_bytes
    if frames == 0:
        return None
    return AudioInfo(
        format="wav",
        duration_seconds=frames / sample_rate,
        sample_rate=sample_rate,
        channels=channels,
        bitrate_kbps=sample_rate * frame_bytes * 8 / 1000,
        size_bytes=total_size,
        estimated=False,
        # Extensible names its real subformat in a GUID this probe
        # never read, so it proves the container and nothing more.
        codec={1: "pcm", 3: "float"}.get(audio_format),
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


def id3v2_length(data: bytes) -> int | None:
    """Return the declared byte length of a leading ID3v2 tag, or None.

    The tag need not fit in ``data`` -- embedded cover art routinely
    outgrows any head window -- so only its ten-byte header is read and
    each caller decides what a tag larger than its window means.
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
    return 10 + tag_size + (10 if flags & 0x10 else 0)  # Optional footer.


def _parse_mp3_frame_header(data: bytes, offset: int):
    """Parse one MPEG audio frame header at ``offset``.

    Returns ``(bitrate_kbps, sample_rate, channels, frame_length,
    samples_per_frame, stream_key)`` or None when the four bytes are
    not a valid frame header. ``frame_length`` is where the next
    frame must start if this header is telling the truth, which is
    what lets the probe demand a second frame instead of trusting a
    lone sync pattern buried in foreign bytes.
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
    padding = (b2 >> 1) & 0x01
    if layer == 1:
        frame_length = (12 * bitrate_kbps * 1000 // sample_rate + padding) * 4
        samples = 384
    elif layer == 2:
        frame_length = 144 * bitrate_kbps * 1000 // sample_rate + padding
        samples = 1152
    else:
        coefficient = 144 if version_bits == 0b11 else 72
        frame_length = coefficient * bitrate_kbps * 1000 // sample_rate + padding
        samples = 1152 if version_bits == 0b11 else 576
    if frame_length < 4:
        return None
    return (
        bitrate_kbps,
        sample_rate,
        channels,
        frame_length,
        samples,
        (version_bits, layer, sample_rate),
    )


def _mp3_header_prefix_ok(rest: bytes, first: bytes) -> bool:
    """True when 1-3 trailing bytes could start the next frame header
    of the same stream: sync, same version/layer, a real bitrate
    index, same sample rate. Anything looser would accept up to three
    bytes of junk by omission."""
    if not rest or rest[0] != 0xFF:
        return False
    if len(rest) >= 2 and ((rest[1] & 0xE0) != 0xE0
                           or (rest[1] & 0x1E) != (first[1] & 0x1E)):
        return False
    return len(rest) < 3 or ((rest[2] >> 4) not in (0, 15)
                             and (rest[2] & 0x0C) == (first[2] & 0x0C))


def _probe_mp3(data: bytes, total_size: int) -> AudioInfo | None:
    """Accept MP3 only as a chain of frames that reaches the end.

    A single frame-sync pattern proves nothing: it occurs by chance
    in foreign bytes and in polyglot files. The first frame must sit
    right after the optional ID3v2 tag, every following frame must
    start exactly where the previous frame's length says, with the
    same version, layer, and sample rate (bitrate may vary: VBR),
    and the chain must end at the end of the file or at an ID3v1
    tag. Duration is summed from frame sample counts, so padding
    glued to a header cannot inflate it.

    In a window (``total_size`` past the data) the chain must still
    consume the whole window, with at least two complete frames,
    ending only on a frame boundary, inside a validated frame that
    fits the real file, or inside a possible header of the same
    stream. No ID3v1 is trimmed -- the window's last bytes are the
    end of nothing -- a tag that does not fit the window is refused
    here (the probe saw no audio; callers skip the tag first), and
    the duration is ``None`` with the window's measured bitrate.
    """
    size = len(data)
    prefix = total_size > size
    start = 0
    tag_length = id3v2_length(data)
    if tag_length is not None:
        if tag_length < 0 or tag_length > size:
            return None
        start = tag_length

    end = size
    # An ID3v1 tag (128 bytes starting "TAG") is metadata, not audio.
    if not prefix and end - start > 128 \
            and data[end - 128 : end - 125] == b"TAG":
        end -= 128

    offset = start
    frames = 0
    total_samples = 0
    first = None
    total_frame_bytes = 0
    bitrates = set()
    while offset < end:
        if prefix and end - offset < 4:
            if first is None or not _mp3_header_prefix_ok(
                    data[offset:end], data[start:start + 4]):
                return None
            break
        parsed = _parse_mp3_frame_header(data, offset)
        if parsed is None:
            return None
        bitrate_kbps, sample_rate, channels, frame_length, samples, key = parsed
        if first is None:
            first = parsed
        elif key != first[5]:
            return None  # Version/layer/rate changed mid-stream.
        if offset + frame_length > end:
            # A window may cut a validated frame, never one that
            # overruns the real file: that is true truncation.
            if prefix and offset + frame_length <= total_size:
                break
            return None
        frames += 1
        total_samples += samples
        total_frame_bytes += frame_length
        bitrates.add(bitrate_kbps)
        offset += frame_length
    if first is None or frames < (2 if prefix else 1) \
            or (not prefix and offset != end):
        return None
    if prefix and total_size - offset < 4:
        # What the window did not show cannot hold even the next
        # frame header (an ID3v1 tag is 128 bytes): the real file
        # is provably truncated, not merely unseen past the window.
        return None
    sample_rate, channels = first[1], first[2]
    window_seconds = total_samples / sample_rate
    return AudioInfo(
        format="mp3",
        duration_seconds=None if prefix else window_seconds,
        sample_rate=sample_rate,
        channels=channels,
        # Constant bitrate reports its nominal rate; variable bitrate
        # reports the average the frames actually used -- the whole
        # stream, or in a window the window measured, said plainly.
        bitrate_kbps=(
            float(first[0])
            if len(bitrates) == 1
            else total_frame_bytes * 8 / window_seconds / 1000
        ),
        size_bytes=total_size,
        estimated=True,
        # The chain held one layer throughout; name that layer,
        # never MP3 for the Layer I/II stream the format word covers.
        codec={1: "mp1", 2: "mp2", 3: "mp3"}[first[5][1]],
    )

# Lowest average bitrate a measured duration may imply. Lossless or
# near-silent audio compresses hard, so the floor is low; below it a
# claimed sample count cannot have come from these bytes at all.
_MIN_PLAUSIBLE_BITRATE_BPS = 100


def _plausible_duration(duration: float, size_bytes: int) -> bool:
    return (
        math.isfinite(duration)
        and duration > 0
        and duration <= size_bytes * 8 / _MIN_PLAUSIBLE_BITRATE_BPS
    )


# ---------------------------------------------------------------------------
# Ogg (Vorbis / Opus)
# ---------------------------------------------------------------------------

# Opus granule positions always count samples at 48 kHz, whatever the
# input sample rate recorded in OpusHead says (RFC 7845, section 4).
_OPUS_GRANULE_RATE = 48000


def _probe_ogg(data: bytes, total_size: int) -> AudioInfo | None:
    size = len(data)
    offset = 0
    channels: int | None = None
    sample_rate: int | None = None
    granule_rate: int | None = None  # Rate the granule clock counts at.
    last_granule: int | None = None
    stream_serial: int | None = None
    codec: str | None = None
    pre_skip = 0
    pages = 0

    while offset + 27 <= size and data[offset : offset + 4] == b"OggS":
        if data[offset + 4] != 0:
            break  # Unknown Ogg version; stop trusting the stream here.
        granule = struct.unpack_from("<q", data, offset + 6)[0]
        serial = struct.unpack_from("<I", data, offset + 14)[0]
        if stream_serial is None:
            stream_serial = serial
        elif serial != stream_serial:
            # A chained stream restarts the granule clock. Summing or
            # replacing durations across chains is guessing, so the
            # file is not catalogued as one measured chapter.
            return None
        if granule < -1:
            return None  # Only -1 ("no packet ends here") is defined.
        if pages == 0 and granule != 0:
            return None  # The identification page carries granule 0.
        if (
            granule >= 0
            and last_granule is not None
            and granule < last_granule
        ):
            return None  # The clock went backwards within one stream.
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
            channels, sample_rate, granule_rate, pre_skip, codec = parsed

        offset = payload_start + payload_size

    if pages == 0 or channels is None or sample_rate is None:
        return None

    duration: float | None = None
    bitrate_kbps: float | None = None
    # A granule of 0 on the header page alone says nothing about length;
    # only a positive final granule yields a duration, and only when
    # the implied average bitrate is physically plausible. Even
    # near-silence does not compress a speech chapter below the floor
    # in _plausible_duration; a granule claiming more is not reported.
    if last_granule and granule_rate:
        # Opus granules count the pre-skip samples a player discards
        # (RFC 7845); playable time starts after them.
        candidate = (last_granule - pre_skip) / granule_rate
        if total_size > size:
            # The last granule inside a window is not the file's
            # duration; it only measures the window's own bitrate
            # (whole pages read, headers included), for the caller
            # to estimate from the real total if it must.
            if offset and _plausible_duration(candidate, offset):
                bitrate_kbps = offset * 8 / candidate / 1000
        elif _plausible_duration(candidate, size):
            duration = candidate
            bitrate_kbps = size * 8 / duration / 1000  # Whole-file average.
    return AudioInfo(
        format="ogg",
        duration_seconds=duration,
        sample_rate=sample_rate,
        channels=channels,
        bitrate_kbps=bitrate_kbps,
        size_bytes=total_size,
        estimated=total_size > size and bitrate_kbps is not None,
        codec=codec,
    )


def _parse_ogg_id_header(payload: bytes):
    """Parse a Vorbis or Opus identification header.

    Returns ``(channels, sample_rate, granule_rate, pre_skip, codec)``. For
    Vorbis the granule clock is the stream sample rate and nothing is
    skipped; for Opus it is always 48 kHz even though OpusHead records
    the original input sample rate, and the pre-skip is the encoder
    delay counted in every granule but never played.
    """
    if payload[:7] == b"\x01vorbis":
        # \x01vorbis, version u32, channels u8, sample rate u32, ...
        # The identification header is a fixed 30 bytes, version 0.
        if len(payload) < 30:
            return None
        if struct.unpack_from("<I", payload, 7)[0] != 0:
            return None
        channels = payload[11]
        sample_rate = struct.unpack_from("<I", payload, 12)[0]
        if not 1 <= channels <= _MAX_CHANNELS:
            return None
        if not _MIN_SAMPLE_RATE <= sample_rate <= _MAX_SAMPLE_RATE:
            return None
        return channels, sample_rate, sample_rate, 0, "vorbis"
    if payload[:8] == b"OpusHead":
        # OpusHead, version u8, channels u8, pre-skip u16, input rate u32.
        if len(payload) < 16:
            return None
        if not 1 <= payload[8] <= 15:
            return None  # OpusHead version; 0 and 16+ are not Opus.
        channels = payload[9]
        sample_rate = struct.unpack_from("<I", payload, 12)[0]
        if not 1 <= channels <= _MAX_CHANNELS:
            return None
        if not _MIN_SAMPLE_RATE <= sample_rate <= _MAX_SAMPLE_RATE:
            return None
        return (channels, sample_rate, _OPUS_GRANULE_RATE,
                struct.unpack_from("<H", payload, 10)[0], "opus")
    return None


# ---------------------------------------------------------------------------
# FLAC
# ---------------------------------------------------------------------------




def _probe_flac(data: bytes, total_size: int) -> AudioInfo | None:
    size = len(data)
    # "fLaC", then the first metadata block must be STREAMINFO (type 0),
    # 34 bytes: block/frame sizes, a packed 64-bit field, then an MD5.
    if size < 4 + 4 + 34:
        return None
    block_type = data[4] & 0x7F
    block_length = int.from_bytes(data[5:8], "big")
    # STREAMINFO is exactly 34 bytes; a different declared length, or
    # one running past the end of the file, means truncation or a lie.
    if block_type != 0 or block_length != 34:
        return None
    if 4 + 4 + block_length > size:
        return None
    packed = int.from_bytes(data[8 + 10 : 8 + 18], "big")
    sample_rate = packed >> 44  # 20 bits
    channels = ((packed >> 41) & 0x07) + 1  # 3 bits, stored minus one.
    bits_per_sample = ((packed >> 36) & 0x1F) + 1  # 5 bits, minus one.
    total_samples = packed & ((1 << 36) - 1)  # 36 bits; 0 means unknown.
    if not _MIN_SAMPLE_RATE <= sample_rate <= _MAX_SAMPLE_RATE:
        return None
    if not 4 <= bits_per_sample <= 32:
        return None
    duration: float | None = None
    bitrate_kbps: float | None = None
    if total_samples:
        candidate = total_samples / sample_rate
        # Against the real total, not the window: a long FLAC must
        # not lose its STREAMINFO duration for looking implausible
        # next to one megabyte of itself.
        if _plausible_duration(candidate, total_size):
            duration = candidate
            bitrate_kbps = total_size * 8 / duration / 1000
    return AudioInfo(
        format="flac",
        duration_seconds=duration,
        sample_rate=sample_rate,
        channels=channels,
        bitrate_kbps=bitrate_kbps,
        size_bytes=total_size,
        estimated=False,
        codec="flac",
    )


# ---------------------------------------------------------------------------
# AAC (ADTS) and M4A (ISO-BMFF)
# ---------------------------------------------------------------------------

# ADTS sample rates by index 0..12; 13/14 reserved, 15 forbidden.
_ADTS_RATES = (96000, 88200, 64000, 48000, 44100, 32000, 24000, 22050,
               16000, 12000, 11025, 8000, 7350)


def _adts_prefix_ok(rest: bytes, first: bytes, room: int) -> bool:
    """True when 1-6 trailing bytes could start the same stream's
    next ADTS header, length fitting the file once enough bits show."""
    if not rest or rest[0] != 0xFF:
        return False
    if len(rest) >= 2 and ((rest[1] & 0xF6) != 0xF0
                           or (rest[1] & 9) != (first[1] & 9)):
        return False
    if len(rest) >= 3 and (rest[2] & 0xFD) != (first[2] & 0xFD):
        return False
    if len(rest) >= 4 and (rest[3] & 0xC0) != (first[3] & 0xC0):
        return False
    if len(rest) >= 6:
        length = ((rest[3] & 3) << 11) | (rest[4] << 3) | (rest[5] >> 5)
        return 7 < length <= room
    return True


def _probe_adts(data: bytes, total_size: int) -> AudioInfo | None:
    """Accept AAC only as a chain of ADTS frames, like MP3: two sync
    bytes prove nothing, and zeros behind them used to be born a work
    that never plays. Each frame starts where the previous length
    says, same profile/rate/channels, ending at the file's end (or an
    ID3v1 tag); a window is consumed whole, cut only inside a validated
    frame or its possible header, and reports bitrate, not time.
    Duration is 1,024 samples per raw block, encoder delay included."""
    size = len(data)
    prefix = total_size > size
    end = size
    if not prefix and end > 128 and data[end - 128:end - 125] == b"TAG":
        end -= 128
    offset = frames = blocks = frame_bytes = 0
    first = None  # (stream key, header bytes, rate, channels)
    while offset < end:
        if end - offset < 7:
            if prefix and first and _adts_prefix_ok(
                    data[offset:end], first[1], total_size - offset):
                break
            return None
        h = data[offset:offset + 7]
        rate_index = (h[2] >> 2) & 0x0F
        if h[0] != 0xFF or (h[1] & 0xF6) != 0xF0 \
                or rate_index >= len(_ADTS_RATES):
            return None
        header = 7 if h[1] & 1 else 9  # CRC present or not.
        length = ((h[3] & 3) << 11) | (h[4] << 3) | (h[5] >> 5)
        key = (h[1] & 9, h[2] & 0xFD, h[3] & 0xC0)
        if length <= header:
            return None
        if first is None:
            chan = ((h[2] & 1) << 2) | (h[3] >> 6)
            first = (key, h, _ADTS_RATES[rate_index],
                     None if chan == 0 else 8 if chan == 7 else chan)
        elif key != first[0]:
            return None  # Profile/rate/channels changed mid-stream.
        if offset + length > end:
            if prefix and offset + length <= total_size:
                break  # Window cut a validated frame, not truncation.
            return None
        frames += 1
        blocks += (h[6] & 3) + 1
        frame_bytes += length
        offset += length
    if first is None or frames < (2 if prefix else 1) \
            or (not prefix and offset != end) \
            or (prefix and offset == end and total_size - offset < 7):
        return None  # The last: what follows cannot hold a frame.
    seconds = blocks * 1024 / first[2]
    return AudioInfo(
        format="aac",
        duration_seconds=None if prefix else seconds,
        sample_rate=first[2], channels=first[3],
        bitrate_kbps=frame_bytes * 8 / seconds / 1000,
        size_bytes=total_size, estimated=True, codec="aac")


# Plainly non-audio major brands (images, DRM): a deny list, so exotic
# legitimate brands keep working. Video "isom" still passes at head
# level -- telling it apart needs the moov, usually at the end.
_NON_AUDIO_BRANDS = frozenset((
    b"heic", b"heix", b"heim", b"heis", b"hevc", b"hevx", b"mif1",
    b"mif2", b"avif", b"avis", b"avci", b"crx ", b"jp2 ", b"jpx ",
    b"M4P "))
# What a real recorder or encoder puts right after ftyp.
_SECOND_BOXES = frozenset((b"free", b"skip", b"mdat", b"moov", b"wide",
                           b"styp", b"pnot", b"uuid", b"meta", b"sidx",
                           b"moof", b"junk"))


def _mvhd_duration(data: bytes, start: int, end: int) -> float | None:
    """Seconds from moov/mvhd by walking child boxes, never a string
    search cover text could forge; None when not stated."""
    offset = start
    while offset + 8 <= end:
        raw = struct.unpack_from(">I", data, offset)[0]
        header = 16 if raw == 1 else 8
        box = (int.from_bytes(data[offset + 8:offset + 16], "big")
               if raw == 1 else raw or end - offset)
        if box < header or offset + box > end:
            return None
        if data[offset + 4:offset + 8] == b"mvhd":
            room = box - header
            return _mvhd_seconds(data[offset + header:
                                       offset + header + room], room)
        offset += box
    return None


def _probe_m4a(data: bytes, total_size: int) -> AudioInfo | None:
    """Accept ISO-BMFF only as a sane walk of boxes: a bare ``ftyp``
    used to catalogue zeros, HEIC photos and DRM as audio. The ftyp
    must be whole and coherent, brand not known non-audio, next box a
    kind real encoders write, every visible box fitting the real file
    (0 = to the end, 1 = 64-bit). The head is not the file: a recorder's
    moov sits at the end, so a window needs mdat or moov in sight and
    may end inside a box; a whole file walks exactly to its end holding
    both. Duration from mvhd when in hand, else None. Container sanity
    only -- not proof the codec inside decodes here."""
    size = len(data)
    prefix = total_size > size
    offset = boxes = 0
    seen = set()
    moov = None
    while offset < size:
        if size - offset < 8:
            if not prefix:
                return None
            break
        raw = struct.unpack_from(">I", data, offset)[0]
        kind = data[offset + 4:offset + 8]
        header = 16 if raw == 1 else 8
        if raw == 1 and size - offset < 16:
            if not prefix:
                return None
            break
        box = (int.from_bytes(data[offset + 8:offset + 16], "big")
               if raw == 1 else raw or total_size - offset)
        if box < header or offset + box > total_size \
                or any(b < 0x20 or b == 0x7F for b in kind):
            return None
        if boxes == 0:
            major = data[header:header + 4]
            if raw == 0 or box > size or box < header + 8 \
                    or (box - header - 8) % 4 \
                    or any(not 0x20 <= b <= 0x7E for b in major) \
                    or major in _NON_AUDIO_BRANDS:
                return None
        elif boxes == 1 and kind not in _SECOND_BOXES:
            return None
        if kind == b"moov" and offset + box <= size:
            moov = (offset + header, offset + box)
        seen.add(kind)
        boxes += 1
        if offset + box > size:
            break  # Window ends inside this box; it fits the file.
        offset += box
    if b"mdat" not in seen and not (prefix and b"moov" in seen):
        return None
    if not prefix and b"moov" not in seen:
        return None
    duration = _mvhd_duration(data, *moov) if moov else None
    if duration and not _plausible_duration(duration, total_size):
        duration = None
    return AudioInfo(
        format="m4a", duration_seconds=duration, sample_rate=None,
        channels=None,
        bitrate_kbps=total_size * 8 / duration / 1000 if duration else None,
        size_bytes=total_size, estimated=False)


# ---------------------------------------------------------------------------
# WebM (EBML: Opus / Vorbis)
# ---------------------------------------------------------------------------

# Segment-level ids. One of these at a child boundary is also what ends
# a Cluster of unknown size, the shape a live recorder writes.
_EBML_SEGMENT_IDS = frozenset((0x114D9B74, 0x1549A966, 0x1654AE6B,
                               0x1F43B675, 0x1C53BB6B, 0x1941A469,
                               0x1043A770, 0x1254C367))
_EBML_CUT = object()  # The window ended here; nothing was disproved.


def _ebml_header(data: bytes, pos: int, end: int):
    """``(id, body, body_end)``, ``body_end`` None for an unknown
    size; None when malformed, ``_EBML_CUT`` when a window ends in the
    header. Ids at most four bytes, sizes eight, a zero first byte is
    no vint, and a known size must fit its parent -- a declared size
    is never allocated or trusted past the real file."""
    if pos >= len(data):
        return _EBML_CUT
    if not data[pos]:
        return None
    id_bytes = 9 - data[pos].bit_length()
    if id_bytes > 4 or pos + id_bytes > end:
        return None
    if pos + id_bytes > len(data):
        return _EBML_CUT
    eid = int.from_bytes(data[pos:pos + id_bytes], "big")
    at = pos + id_bytes
    if at >= end:
        return None
    if at >= len(data):
        return _EBML_CUT
    if not data[at]:
        return None
    size_bytes = 9 - data[at].bit_length()
    if at + size_bytes > end:
        return None
    if at + size_bytes > len(data):
        return _EBML_CUT
    value = int.from_bytes(data[at:at + size_bytes], "big") \
        & ((1 << (7 * size_bytes)) - 1)
    body = at + size_bytes
    if value == (1 << (7 * size_bytes)) - 1:
        return eid, body, None  # Unknown size; the caller judges where.
    return (eid, body, body + value) if body + value <= end else None


def _ebml_children(data: bytes, start: int, end: int):
    """Children of a fully visible element, known sizes only, or
    None. Flat: every level read is named in code, so a hostile file
    gets no recursion and no unbounded list."""
    children, pos = [], start
    while pos < end:
        head = _ebml_header(data, pos, end)
        if head is None or head is _EBML_CUT or head[2] is None \
                or len(children) >= 1024:
            return None
        children.append(head)
        pos = head[2]
    return children


def _ebml_uint(data: bytes, start: int, end: int) -> int | None:
    return int.from_bytes(data[start:end], "big") \
        if end - start <= 8 else None


def _ebml_float(data: bytes, start: int, end: int) -> float | None:
    if end - start not in (4, 8):
        return None
    value = struct.unpack_from(">f" if end - start == 4 else ">d",
                               data, start)[0]
    return value if math.isfinite(value) else None


def _webm_codec(codec: bytes, private: bytes):
    """``(channels, rate, codec)`` its own header proves, or None:
    an OpusHead, or the Vorbis identification header among its three
    Xiph-laced headers. Merely spelling a codec decodes nothing."""
    if codec == b"A_OPUS":
        if len(private) < 19 or private[:8] != b"OpusHead" \
                or not 1 <= private[8] <= 15 \
                or not 1 <= private[9] <= 8 \
                or (private[18] == 0 and private[9] > 2) \
                or (private[18] in (1, 255)
                    and len(private) < 21 + private[9]) \
                or private[18] not in (0, 1, 255):
            return None  # A channel mapping no decoder could use.
        return private[9], _OPUS_GRANULE_RATE, "opus"
    if codec == b"A_VORBIS" and private[:1] == b"\x02":
        pos, sizes = 1, []
        for _ in range(2):
            size = 0
            while pos < len(private):
                size += private[pos]
                pos += 1
                if private[pos - 1] < 255:
                    break
            else:
                return None
            sizes.append(size)
        if sizes[0] != 30 or pos + sum(sizes) >= len(private):
            return None
        parsed = _parse_ogg_id_header(private[pos:pos + 30])
        return parsed[:2] + ("vorbis",) if parsed else None
    return None


def _webm_tracks(data: bytes, start: int, end: int):
    """``({track numbers}, {audio: (channels, rate)})`` or None."""
    children = _ebml_children(data, start, end)
    if children is None:
        return None
    numbers, audio = set(), {}
    for eid, body, stop in children:
        if eid != 0xAE:  # TrackEntry; anything else here is skipped.
            continue
        fields = _ebml_children(data, body, stop)
        if fields is None:
            return None
        number = kind = codec = private = None
        enabled, rate, channels, seen = 1, None, None, set()
        for fid, b, e in fields:
            if fid in (0xD7, 0x83, 0xB9, 0x86, 0x63A2, 0xE1):
                if fid in seen:
                    return None  # Two answers; players pick differently.
                seen.add(fid)
            if fid == 0xD7:
                number = _ebml_uint(data, b, e)
            elif fid == 0x83:
                kind = _ebml_uint(data, b, e)
            elif fid == 0xB9:
                enabled = _ebml_uint(data, b, e)
            elif fid == 0x86:
                codec = data[b:e]
            elif fid == 0x63A2:
                private = data[b:e]
            elif fid == 0xE1:  # Audio: sampling frequency, channels.
                for aid, ab, ae in _ebml_children(data, b, e) or ():
                    if aid == 0xB5:
                        rate = _ebml_float(data, ab, ae)
                    elif aid == 0x9F:
                        channels = _ebml_uint(data, ab, ae)
        if not number or number in numbers:
            return None  # No number, or two tracks answering to one.
        numbers.add(number)
        proven = _webm_codec(codec, private or b"") \
            if kind == 2 and enabled else None
        if proven:
            # The Audio element must be sane when stated, but the
            # codec header is what a decoder obeys: report its
            # channels and rate, never a contradicting claim.
            if (channels is None or 1 <= channels <= _MAX_CHANNELS) \
                    and (not rate or _MIN_SAMPLE_RATE <= round(rate)
                         <= _MAX_SAMPLE_RATE):
                audio[number] = proven
    return (numbers, audio) if numbers else None


def _webm_block(data: bytes, body: int, end: int):
    """``(track, timecode)`` of a block, None, or ``_EBML_CUT``: a
    track vint, a signed offset from the cluster clock, flags, and
    at least one byte that could be a frame (more when laced)."""
    if body >= len(data):
        return _EBML_CUT
    if not data[body]:
        return None
    track_bytes = 9 - data[body].bit_length()
    if body + track_bytes + 4 > end:
        return None
    if body + track_bytes + 3 > len(data):
        return _EBML_CUT
    track = int.from_bytes(data[body:body + track_bytes], "big") \
        & ((1 << (7 * track_bytes)) - 1)
    flags = data[body + track_bytes + 2]
    if not track or (flags & 0x06 and body + track_bytes + 5 > end):
        return None
    return (track, struct.unpack_from(">h", data, body + track_bytes)[0],
            body + track_bytes + 3)


def _webm_group_block(data: bytes, start: int, end: int):
    """The Block inside a BlockGroup, as ``(body, end)``."""
    pos = start
    while pos < end:
        if pos >= len(data):
            return _EBML_CUT
        head = _ebml_header(data, pos, end)
        if head is None or head is _EBML_CUT or head[2] is None:
            return head if head is _EBML_CUT else None
        if head[0] == 0xA1:
            return head[1], head[2]
        if head[2] > len(data):
            return _EBML_CUT
        pos = head[2]
    return None


def _webm_cluster(data: bytes, body: int, end: int | None, seg_end: int,
                  tracks, scale: int, state: dict):
    """Walk one Cluster's blocks; the next position, None, or cut.
    Every block answers to a declared track, on a stated clock that
    never runs before zero. An unknown size ends at the next segment
    element; a window may end inside a block already judged, never
    one overrunning the real file -- the header check saw to that."""
    limit = seg_end if end is None else end
    pos, timestamp = body, None
    while pos < limit:
        if pos >= len(data):
            return _EBML_CUT
        head = _ebml_header(data, pos, limit)
        if head is None or head is _EBML_CUT:
            return head
        eid, b, e = head
        if end is None and eid in _EBML_SEGMENT_IDS:
            return pos
        state["elements"] += 1
        if e is None or state["elements"] > state["cap"]:
            return None  # Unknown size here, or elements past any muxer.
        if eid == 0xE7:  # Timestamp, in TimestampScale units.
            if e > len(data):
                return _EBML_CUT
            timestamp = _ebml_uint(data, b, e)
            if timestamp is None:
                return None
        elif eid in (0xA3, 0xA0):  # SimpleBlock / BlockGroup.
            if timestamp is None:
                return None
            block = (b, e) if eid == 0xA3 \
                else _webm_group_block(data, b, e)
            parsed = block if block is None or block is _EBML_CUT \
                else _webm_block(data, *block)
            if parsed is None or parsed is _EBML_CUT:
                return parsed
            track, offset, header_end = parsed
            when = (timestamp + offset) * scale / 1e9
            if track not in tracks[0] or when < 0 \
                    or when > state["total"] * 8 \
                    / _MIN_PLAUSIBLE_BITRATE_BPS + 5:
                return None  # A clock these bytes cannot have played.
            state["blocks"] += 1
            if e <= len(data):
                state["end"] = max(state["end"], when)
            if track in tracks[1]:
                state.setdefault("first", header_end)
                state["audio"] += 1
                if e <= len(data) and when >= state["last"]:
                    state["last"], state["last_end"] = when, e
            if e > len(data):
                return _EBML_CUT
        elif e > len(data):
            return _EBML_CUT
        pos = e
    return pos


def _probe_webm(data: bytes, total_size: int) -> AudioInfo | None:
    """Accept WebM only as a sane EBML walk to real audio blocks.

    DocType ``webm`` itself -- Matroska is the same skeleton, but no
    browser player promises it, so a ``.mka`` is refused rather than
    catalogued into a window that may not open it. Tracks must hold
    an enabled Opus or Vorbis track with a usable codec header (video
    alone is not audio); a Cluster's blocks must answer to declared
    tracks. Unknown Segment and Cluster sizes are the live recorder's
    shape and are walked, not feared. A whole file walks exactly to
    its end holding audio blocks; a window must reach a judged block
    and may end inside an element that fits the real file -- the head
    is not the file, the hash proves the bytes. Duration is the Info
    clock when stated, plausible, and uncontradicted by the blocks; a
    recorder states none, so a whole file answers from its last audio
    block, a window from its measured bitrate, both estimated. The
    frames themselves are not decoded here."""
    size, prefix = len(data), total_size > len(data)
    head = _ebml_header(data, 0, total_size)
    if head is None or head is _EBML_CUT or head[0] != 0x1A45DFA3 \
            or head[2] is None or head[2] > size:
        return None
    doctype = None
    for eid, b, e in _ebml_children(data, head[1], head[2]) or ():
        if eid == 0x4282:
            if doctype is not None:
                return None  # Matroska, then webm, is neither.
            doctype = data[b:e]
        elif eid == 0x4285 and (_ebml_uint(data, b, e) or 0) > 2:
            return None  # A read version this probe does not speak.
    if doctype != b"webm":
        return None
    pos, segment = head[2], None
    while pos < total_size:  # Void or CRC may sit before the Segment.
        head = _ebml_header(data, pos, total_size) if pos < size else None
        if head is None or head is _EBML_CUT:
            return None
        if head[0] == 0x18538067:
            segment = head
            break
        if head[0] not in (0xEC, 0xBF) or head[2] is None \
                or head[2] > size:
            return None
        pos = head[2]
    if segment is None or (segment[2] is not None
                           and segment[2] != total_size):
        return None  # Trailing junk is not a recording.
    seg_end = total_size
    scale, claim, tracks = 1_000_000, None, None
    state = {"elements": 0, "cap": size // 4 + 1024, "blocks": 0,
             "audio": 0, "last": 0.0, "last_end": 0, "end": 0.0,
             "total": total_size}
    info_seen = False
    pos, cut = segment[1], False
    while pos < seg_end:
        if pos >= size:
            cut = True
            break
        head = _ebml_header(data, pos, seg_end)
        if head is _EBML_CUT:
            cut = True
            break
        if head is None:
            return None
        eid, b, e = head
        state["elements"] += 1
        if state["elements"] > state["cap"]:
            return None
        if eid == 0x1F43B675:  # Cluster; tracks must already be known.
            if tracks is None:
                return None
            walked = _webm_cluster(data, b, e, seg_end, tracks,
                                   scale, state)
            if walked is None:
                return None
            if walked is _EBML_CUT:
                cut = True
                break
            pos = walked
            continue
        if e is None:
            return None  # Unknown size belongs to Segment and Cluster.
        if e > size:
            cut = True  # SeekHead, cover art, cues: past this window.
            break
        if eid == 0x1549A966 and not info_seen:  # Info, the first one.
            info_seen = True  # A later Info cannot rescale the blocks.
            for fid, fb, fe in _ebml_children(data, b, e) or ():
                if fid == 0x2AD7B1:
                    scale = _ebml_uint(data, fb, fe) or 0
                elif fid == 0x4489:
                    claim = _ebml_float(data, fb, fe)
            if not 1 <= scale <= 1_000_000_000:
                return None
        elif eid == 0x1654AE6B and tracks is None:
            tracks = _webm_tracks(data, b, e)
            if tracks is None or not tracks[1]:
                return None  # No tracks, or none of them playable audio.
        pos = e
    # The first judged AUDIO block must show inside 64 KiB, the
    # smallest gate window: a declared track whose blocks are all
    # video or disabled is not a recording, and one pushed past the
    # window by a giant video block cannot be promised either;
    # reserved index space or cover art pushing the
    # audio past it would pass a 1 MiB ingest and be born a work the
    # player gate can never promise. Refused visibly instead.
    if tracks is None or not state["audio"] \
            or state.get("first", 65537) > 65536 \
            or (not prefix and (cut or pos != seg_end)):
        return None
    channels, rate, _first = next(iter(tracks[1].values()))
    codecs = {value[2] for value in tracks[1].values()}
    duration = bitrate = None
    estimated = False
    stated = claim * scale / 1e9 if claim and claim > 0 else None
    if stated and _plausible_duration(stated, total_size) \
            and state["last"] <= stated + 2 \
            and (prefix or stated <= state["end"] + 5):
        duration = stated
    elif state["last"] > 0 and not prefix \
            and _plausible_duration(state["last"], total_size):
        duration, estimated = state["last"], True
    elif state["last"] >= 0.2 and state["last_end"] \
            and _plausible_duration(state["last"], state["last_end"]):
        # The window's own average, headers included, for the caller
        # to estimate from the real total -- never a partial time
        # pretending to be the whole recording.
        bitrate = state["last_end"] * 8 / state["last"] / 1000
        estimated = True
    return AudioInfo(
        format="webm", duration_seconds=duration, sample_rate=rate,
        channels=channels,
        bitrate_kbps=total_size * 8 / duration / 1000 if duration
        else bitrate,
        size_bytes=total_size, estimated=estimated,
        # Tracks that disagree prove the container, not which codec
        # a player would pick.
        codec=codecs.pop() if len(codecs) == 1 else None)


# ---------------------------------------------------------------------------
# The exact clock at the end of the file (Ogg granule, M4A moov)
# ---------------------------------------------------------------------------

# One bounded tail read: an Ogg page is at most 65,307 bytes, so this
# always holds the last two pages whole, whatever the chapter weighs.
_OGG_TAIL_BYTES = 132 * 1024
# Top-level (or moov child) boxes a walk by offset will step over. A
# recorder writes a handful; a hostile file gets no unbounded reads.
_MAX_BOX_WALK = 128
_OGG_REVERSED_BYTES = bytes(
    int(f"{value:08b}"[::-1], 2) for value in range(256))


def _ogg_crc(data: bytes) -> int:
    """The Ogg CRC (polynomial 0x04C11DB7, not reflected), in C.

    That is binascii.crc32's polynomial without the reflection, so
    mirror every byte's bits (bytes.translate, in C), let crc32 run,
    then mirror the result back.  Measured about 150 times faster
    than a Python table loop, which is what makes checking every
    page of a long book, and rewriting each one, cheap; a test ties
    it to the table definition and to real pages.
    """
    crc = binascii.crc32(data.translate(_OGG_REVERSED_BYTES),
                         0xFFFFFFFF) & 0xFFFFFFFF
    return int(f"{crc:032b}"[::-1], 2) ^ 0xFFFFFFFF


def _ogg_crc_ok(page: bytes) -> bool:
    """A page's CRC, with the checksum field itself read as zero,
    as the format defines."""
    return _ogg_crc(page[:22] + bytes(4) + page[26:]) == \
        struct.unpack_from("<I", page, 22)[0]


def _ogg_tail_duration(read_at, total: int, head: bytes) -> float | None:
    """Exact seconds from the final Ogg page, or None.

    The head names the stream (serial, granule clock, pre-skip); the
    tail must then be a chain of that same stream's pages -- valid
    CRCs, consecutive sequence numbers, granules never going
    backwards -- ending exactly at the end of the file on an
    end-of-stream page with a positive granule. Anything less (a
    chained second stream, a truncated tail, junk glued on, a page
    whose granule says no packet ends there) is not an exact clock,
    and the caller keeps its honest estimate."""
    if len(head) < 27 or head[:4] != b"OggS" or head[4] != 0:
        return None
    serial = struct.unpack_from("<I", head, 14)[0]
    segments = head[26]
    if 27 + segments > len(head):
        return None
    payload = head[27 + segments:
                   27 + segments + sum(head[27:27 + segments])]
    parsed = _parse_ogg_id_header(payload)
    if parsed is None:
        return None
    _channels, _rate, granule_rate, pre_skip, _codec = parsed
    start = max(0, total - _OGG_TAIL_BYTES)
    tail = read_at(start, total - start)
    if len(tail) != total - start:
        return None
    candidate = tail.find(b"OggS")
    while candidate != -1:
        offset, sequence, granule, last = candidate, None, None, None
        pages = 0
        while offset < len(tail):
            page = tail[offset:]
            if len(page) < 27 or page[:4] != b"OggS" or page[4] != 0 \
                    or struct.unpack_from("<I", page, 14)[0] != serial:
                break
            segments = page[26]
            if 27 + segments > len(page):
                break
            size = 27 + segments + sum(page[27:27 + segments])
            seq = struct.unpack_from("<I", page, 18)[0]
            here = struct.unpack_from("<q", page, 6)[0]
            if size > len(page) or here < -1 \
                    or (sequence is not None and seq != sequence + 1) \
                    or (here >= 0 and granule is not None
                        and here < granule) \
                    or not _ogg_crc_ok(page[:size]):
                break
            sequence, last = seq, (page[5], here)
            pages += 1
            if here >= 0:
                granule = here
            offset += size
            if page[5] & 0x04:  # End of stream: only the end may follow.
                break
        # Two pages at least: the tail always holds them whole, and a
        # lone final page would vouch for itself -- a clock that went
        # backwards, or one glued onto another stream's end.
        if offset == len(tail) and pages >= 2 and last[0] & 0x04 \
                and not last[0] & 0x02 and last[1] > pre_skip:
            seconds = (last[1] - pre_skip) / granule_rate
            return seconds if _plausible_duration(seconds, total) else None
        candidate = tail.find(b"OggS", candidate + 1)
    return None


def _box_header_at(read_at, offset: int, end: int):
    """``(kind, box_bytes, header_bytes)`` at ``offset``, reading at
    most sixteen bytes, or None when no sane box starts there."""
    if end - offset < 8:
        return None
    raw = read_at(offset, min(16, end - offset))
    if len(raw) < 8:
        return None
    declared = struct.unpack_from(">I", raw, 0)[0]
    kind = raw[4:8]
    header = 16 if declared == 1 else 8
    if declared == 1 and len(raw) < 16:
        return None
    box = (int.from_bytes(raw[8:16], "big") if declared == 1
           else declared or end - offset)
    if box < header or offset + box > end \
            or any(b < 0x20 or b == 0x7F for b in kind):
        return None
    return kind, box, header


def _mvhd_seconds(body: bytes, room: int) -> float | None:
    if room < 4 or len(body) < min(room, 32):
        return None
    if body[0] == 1 and room >= 32:
        scale = struct.unpack_from(">I", body, 20)[0]
        ticks = struct.unpack_from(">Q", body, 24)[0]
    elif body[0] == 0 and room >= 20:
        scale, ticks = struct.unpack_from(">II", body, 12)
    else:
        return None
    return ticks / scale if scale and ticks and ticks != 0xFFFFFFFF \
        else None


def _m4a_tail_duration(read_at, total: int) -> float | None:
    """Exact seconds from moov/mvhd wherever the moov sits, or None.

    A recorder writes the moov last, past any head window, so the
    boxes are walked by offset -- sixteen bytes a box, the media
    itself never read, a huge moov never loaded: its children are
    walked the same way and only the mvhd body is read. The walk
    must end exactly at the end of the file holding both mdat and
    moov, the whole-file standard; a box count past any real
    encoder's, or one insane box, means no clock, never a guess."""
    offset, seen, moov = 0, set(), None
    for _ in range(_MAX_BOX_WALK):
        if offset == total:
            break
        found = _box_header_at(read_at, offset, total)
        if found is None:
            return None
        kind, box, header = found
        if kind == b"moov":
            moov = (offset + header, offset + box)
        seen.add(kind)
        offset += box
    if offset != total or moov is None or b"mdat" not in seen:
        return None
    offset, end = moov
    for _ in range(_MAX_BOX_WALK):
        if offset == end:
            return None
        found = _box_header_at(read_at, offset, end)
        if found is None:
            return None
        kind, box, header = found
        if kind == b"mvhd":
            room = box - header
            seconds = _mvhd_seconds(
                read_at(offset + header, min(room, 64)), room)
            return seconds if seconds and _plausible_duration(
                seconds, total) else None
        offset += box
    return None


def duration_from_tail(read_at, total_size: int,
                       head: bytes) -> float | None:
    """The exact duration a head window could not see, or None.

    ``read_at(offset, count)`` reads the real file (a seek, a slice
    of hash-proven chunks); ``head`` is the window already probed as
    Ogg or M4A, starting at byte zero. Ogg answers from the final
    page's granule, M4A from the moov a recorder left at the end --
    bounded reads either way, never the whole file in memory. Every
    doubt returns None: an honest estimate beats a false exact."""
    try:
        if total_size <= 0:
            return None
        if head[:4] == b"OggS":
            return _ogg_tail_duration(read_at, total_size, head)
        if head[4:8] == b"ftyp":
            return _m4a_tail_duration(read_at, total_size)
    except (struct.error, IndexError, OverflowError, ValueError, OSError):
        return None
    return None


# ---------------------------------------------------------------------------
# Splitting a long single file into playable parts, without re-encoding
# ---------------------------------------------------------------------------
#
# Play-while-downloading works per verified chapter, so a ten-hour
# audiobook added as one file can only play after the last byte.  The
# fix belongs at creation: cut the stream where the format itself
# allows a clean cut, so each part is an ordinary chapter every node
# already understands.  No codec is bundled and none is needed --
# MP3 and ADTS cut on frame boundaries, WAV on sample frames behind a
# synthesized header, Ogg Vorbis/Opus on page boundaries with its
# page headers rewritten (below).  FLAC, M4A and WebM would need a
# remuxer (seek tables, sample tables, clusters), so they are
# honestly not split here.  Any doubt -- a broken frame
# chain past the head window the ingest gate saw, geometry that
# contradicts itself, a tag bigger than a part -- returns no plan and
# the caller stores the file whole, exactly as before: nothing that
# is accepted today is refused for this, and nothing is ever split
# in the dark.  A plan is segments per part (literal header bytes, or
# ``(offset, length)`` into the original), so the caller streams it
# by offsets and never holds the file in memory.
#
# What splitting costs, said plainly wherever it is offered: the work
# holds the parts, not the one original file.  An MP3 Xing/Info/VBRI
# header frame is dropped (kept, it would promise the whole book's
# duration and seek table inside part one) and each Layer III part
# gets a fresh Xing header naming its own frames and bytes -- without
# one, a VBR part's duration is a player's bitrate guess (measured:
# 18.37 s shown for a 20.01 s part).  The ID3v2 tag rides only
# on part one and an ID3v1 tag only on the last, WAV extra chunks
# (LIST, bext, cue) are lost, Ogg parts carry a minimal comment (no
# embedded tags or cover; the manifest already names the work), and
# no seam is gapless -- a fraction of a second can blur where a part
# begins (measured: Opus exact in sample count, its decoder warming
# up over a fraction of a second; Vorbis about 21 ms of half block
# missing per seam, bit-identical after).


class _PartBuilder:
    """Greedy parts from a frame stream: close at the first frame
    boundary past the time or byte target, whichever comes first."""

    def __init__(self, prefix, rate, part_seconds, part_bytes):
        self.parts = []          # [segments, samples, bytes]
        self.rate, self.part_seconds = rate, part_seconds
        self.part_bytes = part_bytes
        self.current = [list(prefix), 0, sum(
            len(s) if isinstance(s, bytes) else s[1] for s in prefix)]

    def add(self, offset, length, samples):
        segments = self.current[0]
        if segments and not isinstance(segments[-1], bytes) \
                and segments[-1][0] + segments[-1][1] == offset:
            segments[-1] = (segments[-1][0], segments[-1][1] + length)
        else:
            segments.append((offset, length))
        self.current[1] += samples
        self.current[2] += length
        if self.current[1] / self.rate >= self.part_seconds \
                or self.current[2] >= self.part_bytes:
            self.parts.append(self.current)
            self.current = [[], 0, 0]

    def finish(self, suffix, tail_seconds):
        if self.current[1]:
            self.parts.append(self.current)
        if suffix and self.parts:
            self.parts[-1][0].append(suffix)
            self.parts[-1][2] += suffix[1]
        # A short tail folds into the part before it, but never so
        # far that the byte target stops meaning anything (a WAV
        # part closed by bytes is itself under two minutes).
        if len(self.parts) >= 2 \
                and self.parts[-1][1] / self.rate < tail_seconds \
                and self.parts[-1][2] + self.parts[-2][2] \
                <= self.part_bytes * 5 // 4:
            tail = self.parts.pop()
            self.parts[-1][0] += tail[0]
            self.parts[-1][1] += tail[1]
            self.parts[-1][2] += tail[2]
        total = sum(p[1] for p in self.parts) / self.rate
        return [(tuple(p[0]), p[1] / self.rate) for p in self.parts], total


def _buffered(read_at, total):
    """One cached megabyte, so walking a million frame headers is
    not a million seeks on a cheap machine."""
    cache = [-1, b""]

    def read(offset, count):
        if count > 65536:
            return read_at(offset, count)
        block = offset // 1048576
        if block != cache[0]:
            cache[0] = block
            cache[1] = read_at(block * 1048576, 1048576)
        start = offset - block * 1048576
        if start + count <= len(cache[1]):
            return cache[1][start:start + count]
        return read_at(offset, count)
    return read


def _split_mp3(read, total, targets):
    tag = id3v2_length(read(0, 10))
    if tag is not None and (tag < 0 or tag >= total
                            or tag >= targets["part_bytes"]):
        return None, "unsafe"
    start = tag or 0
    end, suffix = total, None
    if end - start > 128 and read(end - 128, 3) == b"TAG":
        end, suffix = end - 128, (end - 128, 128)
    first = _parse_mp3_frame_header(read(start, 4), 0)
    if first is None:
        return None, "unsafe"
    offset = start
    if first[5][1] == 3:  # Layer III: a Xing/Info/VBRI header frame?
        head = read(start, min(first[3], 64))
        crc = 2 if len(head) > 1 and not head[1] & 1 else 0
        if any(head[o:o + 4] in (b"Xing", b"Info", b"VBRI")
               for o in (13 + crc, 21 + crc, 36 + crc, 36)):
            offset += first[3]  # metadata promising the whole file
    builder = _PartBuilder([(0, start)] if start else [], first[1],
                           targets["part_seconds"],
                           targets["part_bytes"])
    while offset < end:
        parsed = _parse_mp3_frame_header(read(offset, 4), 0)
        if parsed is None or parsed[5] != first[5] \
                or offset + parsed[3] > end:
            return None, "unsafe"
        builder.add(offset, parsed[3], parsed[4])
        offset += parsed[3]
    if offset != end or not builder.parts and not builder.current[1]:
        return None, "unsafe"
    parts, total_seconds = builder.finish(suffix,
                                          targets["tail_seconds"])
    if first[5][1] != 3:
        return parts, total_seconds  # Layers I/II carry no Xing
    headed = []
    for segments, seconds in parts:
        tag_bytes = segments[0][1] if start and segments[0] == (0, start) \
            else 0
        audio = segments[1] if tag_bytes else segments[0]
        header = bytearray(read(audio[0], 4))
        header[1] |= 1  # no CRC over a header we are writing
        parsed = _parse_mp3_frame_header(bytes(header), 0)
        place = (21 if parsed[2] == 1 else 36) \
            if first[5][0] == 3 else (13 if parsed[2] == 1 else 21)
        while parsed[3] < place + 16 and (header[2] >> 4) < 14:
            header[2] += 16  # a frame big enough for the fields
            parsed = _parse_mp3_frame_header(bytes(header), 0)
        if parsed[3] < place + 16:
            return None, "unsafe"
        xing = bytearray(parsed[3])
        xing[:4] = header
        xing[place:place + 4] = b"Xing"
        nbytes = sum(x[1] for x in segments) - tag_bytes \
            - (128 if suffix and segments[-1] == suffix else 0)
        frames = round(seconds * first[1] / first[4])
        struct.pack_into(">III", xing, place + 4, 3, frames + 1,
                         nbytes + len(xing))
        at = 1 if tag_bytes else 0
        headed.append((segments[:at] + (bytes(xing),) + segments[at:],
                       seconds))
    return headed, total_seconds


def _split_adts(read, total, targets):
    end, suffix = total, None
    if end > 128 and read(end - 128, 3) == b"TAG":
        end, suffix = end - 128, (end - 128, 128)
    offset, first, builder = 0, None, None
    while offset < end:
        h = read(offset, 7)
        if len(h) < 7:
            return None, "unsafe"
        rate_index = (h[2] >> 2) & 0x0F
        if h[0] != 0xFF or (h[1] & 0xF6) != 0xF0 \
                or rate_index >= len(_ADTS_RATES):
            return None, "unsafe"
        length = ((h[3] & 3) << 11) | (h[4] << 3) | (h[5] >> 5)
        key = (h[1] & 9, h[2] & 0xFD, h[3] & 0xC0)
        if length <= (7 if h[1] & 1 else 9) or offset + length > end:
            return None, "unsafe"
        if first is None:
            first = key
            builder = _PartBuilder([], _ADTS_RATES[rate_index],
                                   targets["part_seconds"],
                                   targets["part_bytes"])
        elif key != first:
            return None, "unsafe"
        builder.add(offset, length, ((h[6] & 3) + 1) * 1024)
        offset += length
    if builder is None or offset != end:
        return None, "unsafe"
    return builder.finish(suffix, targets["tail_seconds"])


def _split_wav(read, total, targets):
    fmt = data = None
    offset = 12
    while offset + 8 <= total:
        head = read(offset, 8)
        chunk_id, size = head[:4], struct.unpack_from("<I", head, 4)[0]
        body = offset + 8
        if chunk_id == b"fmt ":
            if fmt is not None or data is not None \
                    or not 16 <= size <= 4096 or body + size > total:
                return None, "unsafe"
            fmt = read(body, size)
        elif chunk_id == b"data":
            if fmt is None or data is not None:
                return None, "unsafe"
            data = (body, min(size, total - body))
        if size > total - body:
            break  # truncated or placeholder final chunk
        offset = body + size + (size & 1)
    if fmt is None or data is None:
        return None, "unsafe"
    audio_format, channels, rate, _br, align, bits = \
        struct.unpack_from("<HHIIHH", fmt)
    if audio_format not in (1, 3, 0xFFFE) \
            or not 1 <= channels <= _MAX_CHANNELS \
            or not _MIN_SAMPLE_RATE <= rate <= _MAX_SAMPLE_RATE \
            or bits not in (8, 16, 24, 32, 64) \
            or align != channels * (bits // 8):
        return None, "unsafe"
    frame = align
    frames = data[1] // frame
    header_len = 12 + 8 + len(fmt) + (len(fmt) & 1) + 8
    per = max(1, min(int(targets["part_seconds"] * rate),
                     (targets["part_bytes"] - header_len) // frame))
    ranges = []
    done = 0
    while done < frames:
        take = min(per, frames - done)
        ranges.append((done, take))
        done += take
    if len(ranges) >= 2 and ranges[-1][1] / rate < targets["tail_seconds"] \
            and header_len + (ranges[-1][1] + ranges[-2][1]) * frame \
            <= targets["part_bytes"] * 5 // 4:
        last = ranges.pop()
        ranges[-1] = (ranges[-1][0], ranges[-1][1] + last[1])
    parts = []
    for begin, count in ranges:
        nbytes = count * frame
        riff = 4 + (8 + len(fmt) + (len(fmt) & 1)) \
            + 8 + nbytes + (nbytes & 1)
        header = b"RIFF" + struct.pack("<I", riff) + b"WAVEfmt " \
            + struct.pack("<I", len(fmt)) + fmt \
            + (b"\0" if len(fmt) & 1 else b"") \
            + b"data" + struct.pack("<I", nbytes)
        segments = (header, (data[0] + begin * frame, nbytes)) \
            + ((b"\0",) if nbytes & 1 else ())
        parts.append((segments, count / rate))
    return parts, frames / rate


# Metadata a split will hold: ten hours of Opus is about 36,000 pages
# (measured), so this only stops a hostile file of tiny pages, which
# then goes in whole.
_OGG_SPLIT_MAX_PAGES = 400_000


def _ogg_page_header(serial, sequence, flags, granule, segments,
                     payload):
    """One rewritten page header, CRC over header and payload."""
    head = bytearray(b"OggS\0" + bytes((flags,))
                     + struct.pack("<qIII", granule, serial, sequence, 0)
                     + bytes((len(segments),)) + bytes(segments))
    struct.pack_into("<I", head, 22, _ogg_crc(bytes(head) + payload))
    return bytes(head)


def _ogg_header_pages(serial, ident, rest):
    """``(bytes, pages)``: the identification packet alone on the
    opening page, then comment and setup paginated, a packet bigger
    than a page continued across pages as the format defines."""
    def pieces(packet):
        out, at = [], 0
        while len(packet) - at >= 255:
            out.append((packet[at:at + 255], False))
            at += 255
        return out + [(packet[at:], True)]

    own = pieces(ident)
    pages = [_ogg_page_header(serial, 0, 2, 0,
                              [len(x) for x, _e in own], ident) + ident]
    items = [item for packet in rest for item in pieces(packet)]
    continued = False
    while items:
        take, items = items[:255], items[255:]
        payload = b"".join(x for x, _e in take)
        # Granule 0 where a header packet ends, -1 where none does.
        pages.append(_ogg_page_header(
            serial, len(pages), 1 if continued else 0,
            0 if any(end for _x, end in take) else -1,
            [len(x) for x, _e in take], payload) + payload)
        continued = not take[-1][1]
    return b"".join(pages), len(pages)


def _split_ogg(read, total, targets):
    """Ogg Vorbis/Opus on page boundaries, nothing re-encoded.

    Every page is walked and CRC-checked first: one serial, no
    sequence gap, continuation flags that agree with the lacing, a
    clock that never runs backwards, end of stream exactly at the
    end -- chained, multiplexed, truncated, glued-on junk or a lying
    granule goes in whole.  Headers are rebuilt by packet, with a
    minimal comment: real files share the setup page with the first
    audio (3 of this shelf's 30) and a book cover can make the
    comment 300 KB, which no part should carry.  A cut lands only
    where no packet continues; each part renumbers its pages, opens
    and closes its own stream and rebases the clock to zero.  Opus
    parts after the first also zero the pre-skip -- measured, that
    is sample-exact, where keeping it eats 6.5 ms of real audio and
    absolute granules make a player show double the duration.
    """
    pages = []  # (flags, granule, segments, payload offset, bytes)
    offset, serial, sequence, clock, continued = 0, None, None, None, False
    while offset < total:
        head = read(offset, 27)
        if len(head) < 27 or head[:4] != b"OggS" or head[4] != 0 \
                or head[5] & ~7 or not head[26]:
            return None, "unsafe"
        flags = head[5]
        granule = struct.unpack_from("<q", head, 6)[0]
        here, seq = struct.unpack_from("<II", head, 14)
        segments = read(offset + 27, head[26])
        size = 27 + len(segments) + sum(segments)
        page = read(offset, size) if len(segments) == head[26] else b""
        if len(page) != size or offset + size > total or granule < -1 \
                or bool(flags & 1) != continued \
                or (serial is not None and here != serial) \
                or (sequence is not None and seq != sequence + 1) \
                or (granule >= 0 and clock is not None
                    and granule < clock) \
                or bool(flags & 2) != (not pages) \
                or (flags & 4 and offset + size != total) \
                or not _ogg_crc_ok(page):
            return None, "unsafe"
        serial, sequence = here, seq
        if granule >= 0:
            clock = granule
        continued = segments[-1] == 255
        pages.append((flags, granule, segments,
                      offset + 27 + len(segments), sum(segments)))
        if len(pages) > _OGG_SPLIT_MAX_PAGES:
            return None, "unsafe"
        offset += size
    if not pages or pages[0][1] != 0 or not pages[-1][0] & 4 \
            or pages[-1][1] < 0 or continued:
        return None, "unsafe"

    # The header packets by lacing.  Only a comment's head is kept
    # (its vendor); a cover-sized comment is counted, not held.
    packets, kept, length, wanted, opus = [], bytearray(), 0, 3, None
    for index, (_f, _g, segments, at, nbytes) in enumerate(pages):
        payload, pos = read(at, nbytes), 0
        for place, size in enumerate(segments):
            chunk = payload[pos:pos + size]
            pos += size
            cap = (4096, 8192, 1048576)[len(packets)]
            kept += chunk[:max(0, cap - len(kept))]
            length += size
            if size == 255:
                continue
            packets.append((bytes(kept), length, index,
                            place == len(segments) - 1))
            kept, length = bytearray(), 0
            if len(packets) == 1:
                if packets[0][0][:8] == b"OpusHead":
                    opus, wanted = True, 2
                elif packets[0][0][:7] == b"\x01vorbis":
                    opus = False
                else:  # FLAC or Theora in Ogg: still a remuxer.
                    return None, "unsupported_format"
            if len(packets) >= wanted:
                break
        if len(packets) >= wanted:
            break
    if len(packets) < wanted:
        return None, "unsafe"
    ident, comment = packets[0], packets[1]
    parsed = _parse_ogg_id_header(ident[0])
    signature = b"OpusTags" if opus else b"\x03vorbis"
    if parsed is None or ident[1] != len(ident[0]) or ident[2] != 0 \
            or not ident[3] \
            or comment[0][:len(signature)] != signature \
            or len(comment[0]) < len(signature) + 4:
        return None, "unsafe"
    _channels, _rate, rate, pre_skip, _codec = parsed
    at = len(signature)
    vendor_len = struct.unpack_from("<I", comment[0], at)[0]
    if vendor_len > 4096 or at + 8 + vendor_len > comment[1] \
            or at + 4 + vendor_len > len(comment[0]):
        return None, "unsafe"
    vendor = comment[0][at + 4:at + 4 + vendor_len]
    rest = [signature + struct.pack("<I", vendor_len) + vendor
            + struct.pack("<I", 0) + (b"" if opus else b"\x01")]
    if not opus:
        if packets[2][1] != len(packets[2][0]) \
                or packets[2][0][:7] != b"\x05vorbis":
            return None, "unsafe"
        rest.append(packets[2][0])  # the setup, byte for byte
    last_header, at_page_end = packets[-1][2], packets[-1][3]
    audio = pages[last_header + 1:]
    origin = pre_skip if opus else 0
    if at_page_end:
        if pages[last_header][1] != 0:
            return None, "unsafe"
        base = origin
    else:
        # Audio shared the header page and cannot ride along: at
        # most a second of it (2.9 ms measured on a real file), the
        # next page continuing nothing, or the file goes in whole.
        base = pages[last_header][1]
        if base < origin or base - origin > rate or not audio \
                or audio[0][0] & 1:
            return None, "unsafe"
    if not audio or pages[-1][1] <= base \
            or not _plausible_duration((pages[-1][1] - origin) / rate,
                                       total):
        return None, "unsafe"
    clock = base
    for _f, granule, _s, _at, _n in audio:
        if granule >= 0:
            # A real page advances seconds (9.9 at most measured);
            # a lying granule must not invent parts or hours.
            if granule < clock or granule - clock > 120 * rate:
                return None, "unsafe"
            clock = granule

    def headers(zero_pre_skip):
        own = bytearray(ident[0])
        if zero_pre_skip:
            struct.pack_into("<H", own, 10, 0)
        return _ogg_header_pages(serial, bytes(own), rest)

    first = headers(opus and not at_page_end)
    later = headers(opus) if opus else first
    header_bytes = len(first[0])
    groups, start, group_bytes = [], 0, header_bytes
    for index, page in enumerate(audio):
        group_bytes += 27 + len(page[2]) + page[4]
        cuttable = index + 1 < len(audio) \
            and not audio[index + 1][0] & 1 and page[1] > base
        if cuttable and ((page[1] - base) / rate
                         >= targets["part_seconds"]
                         or group_bytes >= targets["part_bytes"]):
            groups.append([base, start, index + 1, page[1], group_bytes])
            base, start, group_bytes = page[1], index + 1, header_bytes
    groups.append([base, start, len(audio), pages[-1][1], group_bytes])
    if groups[-1][3] <= groups[-1][0]:
        return None, "unsafe"
    if len(groups) >= 2 \
            and (groups[-1][3] - groups[-1][0]) / rate \
            < targets["tail_seconds"] \
            and groups[-1][4] + groups[-2][4] - header_bytes \
            <= targets["part_bytes"] * 5 // 4:
        tail = groups.pop()
        groups[-1][2:] = [tail[2], tail[3],
                          groups[-1][4] + tail[4] - header_bytes]

    parts = []
    for number, (base, begin, end, final, _n) in enumerate(groups):
        headed, sequence = first if number == 0 else later
        # Part one of an untouched Opus keeps its own clock, pre-skip
        # and all; every other part starts at zero.
        subtract = 0 if number == 0 and opus and at_page_end else base
        segments = [headed]
        for index in range(begin, end):
            flags, granule, table, at, nbytes = audio[index]
            segments.append(_ogg_page_header(
                serial, sequence,
                (flags & 1) | (4 if index == end - 1 else 0),
                granule if granule < 0 else granule - subtract,
                table, read(at, nbytes)))
            if nbytes:
                segments.append((at, nbytes))
            sequence += 1
        parts.append((tuple(segments), (final - base) / rate))
    return parts, sum(seconds for _s, seconds in parts)


def split_long_plan(read_at, total_size: int, *, min_seconds=1500.0,
                    min_bytes=2 * 1024 * 1024, part_seconds=600.0,
                    part_bytes=12 * 1024 * 1024, tail_seconds=120.0):
    """``(parts, reason)``: how to cut one long file into parts that
    each play on their own, or ``(None, reason)`` to keep it whole.

    Reasons are ``"split"``, ``"too_small"``, ``"too_short"``,
    ``"unsupported_format"`` (FLAC/M4A/WebM need a remuxer) and
    ``"unsafe"`` (the stream past the head window did not prove a
    clean cut).  Duration decides, with only a low byte floor under
    it -- a heavy three-minute WAV is a song, not chapters, and an
    hour of speech in Opus is long however light it compressed --
    and every part's
    seconds come from counted samples, never a bitrate guess.
    ``read_at(offset, count)`` reads the real file by offsets.
    """
    if total_size <= min_bytes:
        return None, "too_small"
    targets = {"part_seconds": part_seconds, "part_bytes": part_bytes,
               "tail_seconds": tail_seconds}
    try:
        read = _buffered(read_at, total_size)
        head = read(0, 12)
        if head[:4] == b"OggS":
            plan = _split_ogg(read, total_size, targets)
        elif head[:4] == b"RIFF" and head[8:12] == b"WAVE":
            plan = _split_wav(read, total_size, targets)
        elif len(head) >= 2 and head[0] == 0xFF \
                and (head[1] & 0xF6) == 0xF0:
            plan = _split_adts(read, total_size, targets)
        elif head[:3] == b"ID3" or (len(head) >= 2 and head[0] == 0xFF
                                    and (head[1] & 0xE0) == 0xE0):
            plan = _split_mp3(read, total_size, targets)
        else:
            return None, "unsupported_format"
    except (struct.error, IndexError, OverflowError, ValueError,
            OSError, ZeroDivisionError):
        return None, "unsafe"
    parts, total = plan if plan[0] is not None else (None, plan[1])
    if parts is None:
        return None, total
    if total <= min_seconds or len(parts) < 2:
        return None, "too_short"
    return parts, "split"


# ---------------------------------------------------------------------------
# Bitrate planning helpers
# ---------------------------------------------------------------------------


def estimate_bytes(duration_seconds: float, bitrate_kbps: float) -> int:
    """Bytes needed to hold ``duration_seconds`` at ``bitrate_kbps``.

    Rounds up: a planning number must never promise a chapter fits in
    fewer bytes than it will really take. Raises ``ValueError`` for a
    negative duration or a non-positive bitrate.
    """
    _require_finite(duration_seconds, "duration_seconds")
    _require_finite(bitrate_kbps, "bitrate_kbps")
    if duration_seconds < 0:
        raise ValueError("duration_seconds must not be negative")
    if bitrate_kbps <= 0:
        raise ValueError("bitrate_kbps must be positive")
    result = duration_seconds * bitrate_kbps * 1000 / 8
    if not math.isfinite(result):
        raise ValueError("estimate overflows a finite byte count")
    return math.ceil(result)


def seconds_for_bytes(nbytes: int, bitrate_kbps: float) -> float:
    """Seconds of audio that ``nbytes`` holds at ``bitrate_kbps``.

    Raises ``ValueError`` for a negative byte count or a non-positive
    bitrate.
    """
    _require_finite(nbytes, "nbytes")
    _require_finite(bitrate_kbps, "bitrate_kbps")
    if nbytes < 0:
        raise ValueError("nbytes must not be negative")
    if bitrate_kbps <= 0:
        raise ValueError("bitrate_kbps must be positive")
    result = nbytes * 8 / (bitrate_kbps * 1000)
    if not math.isfinite(result):
        raise ValueError("estimate overflows a finite duration")
    return result


def _require_finite(value: float, name: str) -> None:
    """Reject NaN, infinities, bools, and non-numbers with ValueError."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number")
    try:
        finite = math.isfinite(value)
    except OverflowError:  # An int too large to represent as a float.
        finite = False
    if not finite:
        raise ValueError(f"{name} must be a finite number")
