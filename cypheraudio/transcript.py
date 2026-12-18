"""Searchable transcripts with jump-to-minute for CypherAudio (VOX).

A transcript turns audio into something a listener can search: find the
minute where a word was spoken, tap it, and hear it from there. That
matters most for the listener VOX is built for -- someone learning while
doing something else, on a cheap phone, possibly offline -- so this
module is pure standard library, works on plain text, and treats
Portuguese text as a first-class case: searching ``coracao`` finds
``coração`` and searching ``NAO`` finds ``não``.

Two subtitle formats are supported, because they are what the open web
already produces:

- WebVTT (``parse_vtt``): ``WEBVTT`` header, optional cue identifiers,
  ``HH:MM:SS.mmm`` or ``MM:SS.mmm`` timestamps, cue settings after the
  end time, ``<v Speaker>`` voice tags, and ``NOTE`` comment blocks.
- SRT (``parse_srt``): numbered blocks with comma decimals,
  ``HH:MM:SS,mmm --> HH:MM:SS,mmm``.

Conventions (see docs/spec-v1.md): Python 3.10+, standard library only,
and invalid input raises ``ValueError`` with a plain-language message.
A malformed timestamp line is never guessed at -- a wrong jump target
is worse than a clear error -- while blank blocks are simply skipped.
"""

from __future__ import annotations

import bisect
import html
import math
import re
import unicodedata
from dataclasses import dataclass
from typing import Iterable, Optional

__all__ = [
    "Cue",
    "WebVTTError",
    "MAX_TRANSCRIPT_BYTES",
    "validated_webvtt_cues",
    "decode_transcript",
    "checked_transcript",
    "srt_to_webvtt",
    "split_transcript",
    "parse_vtt",
    "parse_srt",
    "search",
    "cue_at",
    "format_timestamp",
    "word_count",
    "coverage_seconds",
]

# Hard caps for untrusted transcripts, far above real ones (a 30-day cue
# horizon, a 10k-character cue, a 500k-cue transcript).  Crafted input must
# raise ValueError, never overflow, exhaust memory, or smuggle terminal /
# bidi control characters into printed cue text.
MAX_CUE_SECONDS = 30 * 24 * 60 * 60.0
MAX_CUE_TEXT_CHARS = 10_000
MAX_SPEAKER_CHARS = 256
MAX_QUERY_CHARS = 4_096
MAX_QUERY_WORDS = 128
MAX_TRANSCRIPT_CHARS = 64 * 1024 * 1024
MAX_CUES = 500_000
# A stored chapter transcript replicates as ONE chunk under its hash,
# so the chunk store's 4 MiB ceiling is its ceiling too -- days of
# speech as text (an hour is ~55 KB), never a real chapter's problem.
MAX_TRANSCRIPT_BYTES = 4 * 1024 * 1024


class WebVTTError(ValueError):
    """A transcript a work cannot be born with, and why.

    ``reason`` is one of ``empty``, ``too_large``, ``not_utf8``
    (bytes no honest transcript encoding reads: neither UTF-8 nor
    plausible Windows-1252 text), ``malformed`` or ``no_cues``, so
    each surface (the app in
    Portuguese, the command line in English) can say the same truth
    in its own words instead of parsing this message.
    """

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason

_BIDI_CONTROLS = frozenset(
    "\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
)


def _reject_control_chars(value: str, name: str, *, allow_whitespace: bool) -> None:
    for char in value:
        code = ord(char)
        if allow_whitespace and char in "\t\n\r":
            continue
        if code < 0x20 or 0x7F <= code <= 0x9F or char in _BIDI_CONTROLS:
            raise ValueError(f"{name} must not contain control characters")


def _finite_seconds(value, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number of seconds")
    try:
        number = float(value)
    except OverflowError:
        raise ValueError(f"{name} must be a finite number of seconds") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number of seconds")
    return number


@dataclass
class Cue:
    """One timed line of transcript.

    ``start`` and ``end`` are seconds from the beginning of the audio.
    ``speaker`` is the voice name when the source names one (WebVTT
    ``<v Speaker>`` tags), otherwise the empty string.
    """

    start: float
    end: float
    text: str
    speaker: str = ""

    def __post_init__(self) -> None:
        for name in ("start", "end"):
            value = _finite_seconds(getattr(self, name), f"cue {name}")
            if value < 0 or value > MAX_CUE_SECONDS:
                raise ValueError(
                    f"cue {name} must be between 0 and {MAX_CUE_SECONDS} seconds"
                )
            setattr(self, name, value)
        if self.end < self.start:
            raise ValueError("cue end must not be before its start")
        if not isinstance(self.text, str):
            raise ValueError("cue text must be a string")
        if not isinstance(self.speaker, str):
            raise ValueError("cue speaker must be a string")
        self.text = self.text.strip()
        self.speaker = self.speaker.strip()
        if len(self.text) > MAX_CUE_TEXT_CHARS:
            raise ValueError(
                f"cue text must be at most {MAX_CUE_TEXT_CHARS} characters"
            )
        if len(self.speaker) > MAX_SPEAKER_CHARS:
            raise ValueError(
                f"cue speaker must be at most {MAX_SPEAKER_CHARS} characters"
            )
        _reject_control_chars(self.text, "cue text", allow_whitespace=True)
        _reject_control_chars(self.speaker, "cue speaker", allow_whitespace=False)

    def to_dict(self) -> dict:
        """Return the cue as a plain dict, ready for canonical JSON."""
        return {
            "start": self.start,
            "end": self.end,
            "text": self.text,
            "speaker": self.speaker,
        }


# ---------------------------------------------------------------------------
# Timestamp parsing
# ---------------------------------------------------------------------------

# WebVTT: HH:MM:SS.mmm or MM:SS.mmm. Without hours minutes may pass 99
# (125:30.000 in a 2 h+ audiobook, as the browser already accepted);
# with hours they stay under 60, seconds always, fraction 3 digits.
_VTT_TIME_RE = re.compile(
    r"(?:(?P<hours>\d{2,}):)?(?P<minutes>\d{2,}):(?P<seconds>\d{2})"
    r"\.(?P<millis>\d{3})"
)

# SRT: HH:MM:SS,mmm, with the spellings real tools produce: hours
# omitted or written with one digit (``0:00:01,000``), one or two
# minute digits, and a fraction of one to three digits (``,5`` is
# half a second, exactly as a decimal reads). The decimal separator
# is a comma, never a period -- a period file is WebVTT or broken,
# and guessing which is how jump targets go wrong.
_SRT_TIME_RE = re.compile(
    r"(?:(?P<hours>\d+):)?(?P<minutes>\d{1,2}):(?P<seconds>\d{2})"
    r",(?P<millis>\d{1,3})"
)


def _timestamp_seconds(token: str, pattern: re.Pattern, line: str) -> float:
    match = pattern.fullmatch(token)
    if match is None:
        raise ValueError(f"malformed timestamp {token!r} in line: {line!r}")
    hours_text = match.group("hours") or ""
    # Reject absurd fields before int()/float() can overflow on them: a
    # jump target beyond the cue horizon is crafted, not a chapter.
    if len(hours_text) > 6 or len(match.group("minutes")) > 6:
        raise ValueError(f"timestamp out of range in line: {line!r}")
    hours = int(hours_text) if hours_text else 0
    minutes = int(match.group("minutes"))
    seconds = int(match.group("seconds"))
    millis = int(match.group("millis").ljust(3, "0"))
    if seconds > 59 or (hours_text and minutes > 59):
        raise ValueError(f"malformed timestamp {token!r} in line: {line!r}")
    total = hours * 3600 + minutes * 60 + seconds + millis / 1000.0
    if total > MAX_CUE_SECONDS:
        raise ValueError(f"timestamp out of range in line: {line!r}")
    return total


def _parse_timing_line(line: str, pattern: re.Pattern) -> tuple[float, float]:
    """Parse ``start --> end`` plus any settings after the end time.

    Cue settings (WebVTT ``align:start position:0%``) and SRT positioning
    coordinates (``X1:10 X2:600``) after the end timestamp are ignored:
    they describe how a video player would draw the text, which a
    searchable transcript does not need.
    """
    parts = line.split("-->")
    if len(parts) != 2:
        raise ValueError(f"malformed timestamp line: {line!r}")
    start_token = parts[0].strip()
    end_fields = parts[1].strip().split()
    if not start_token or len(start_token.split()) != 1 or not end_fields:
        raise ValueError(f"malformed timestamp line: {line!r}")
    start = _timestamp_seconds(start_token, pattern, line)
    end = _timestamp_seconds(end_fields[0], pattern, line)
    if end < start:
        raise ValueError(f"cue end is before its start in line: {line!r}")
    return start, end


# ---------------------------------------------------------------------------
# Cue text cleanup
# ---------------------------------------------------------------------------

# <v Speaker>, <v.loud Speaker>, <v> -- classes hang off the tag name,
# the speaker name follows after whitespace. The voice tag is scanned
# by hand, not with the regex it spells
# (``<v(?:\.[^\s>]+)?(?:\s+([^>]+))?>``): a cue inside every size cap
# can repeat ``<v.a`` tens of thousands of times with no closing
# ``>`` (or one stranded after a lone space), and the regex then
# rescans the whole cue from every repetition -- quadratic, measured
# past 8 s at 20,002 bytes and far worse at the 4 MiB transcript cap.
_ANY_TAG_RE = re.compile(r"<[^>]+>")
_BREAK_TAG_RE = re.compile(r"<br\s*/?>", re.IGNORECASE)
# SRT positioning/override blocks such as {\an8}.
_OVERRIDE_RE = re.compile(r"\{\\[^}]*\}")
_WHITESPACE_RE = re.compile(r"\s+")
_ONE_SPACE_RE = re.compile(r"\s")


def _sub_to_last(pattern: re.Pattern, repl: str, text: str,
                 closer: str) -> str:
    """``pattern.sub(repl, text)`` for a pattern whose every match ends
    at ``closer`` and crosses none, in linear time.

    No match can start after the last ``closer``, so the tail past it
    is kept untouched -- exactly what the regex would leave, without
    paying for it: ``<[^>]+>`` over a cue of 80,000 ``<`` and no ``>``
    rescans the cue from every ``<`` (measured past 10 s; a 4 MiB cue
    would take hours), and ``{\\\\[^}]* }`` does the same without a
    ``}``. Inside the kept prefix the first opener always consumes
    through the next closer, so the regex itself stays linear.
    """
    cut = text.rfind(closer) + 1
    if not cut:
        return text
    return pattern.sub(repl, text[:cut]) + text[cut:]


def _voice_speaker(raw: str) -> str:
    """The first named voice in ``raw``, exactly as the regex above
    would find it, in linear time.

    A voice match crosses no ``>`` and ends at one, so each
    ``>``-separated segment holds at most one match, consuming the
    segment's end. Within a segment a ``<v`` matches when what
    follows is nothing, a ``.class`` run of non-whitespace (then
    either the end, or whitespace plus at least one more character),
    or whitespace plus at least one more character; the speaker is
    what the greedy whitespace run leaves, or its last character when
    it leaves nothing. Whitespace positions are listed once per
    segment, so a segment full of failing ``<v`` repetitions is
    judged by bisection, never rescanned from each one.
    """
    segments = raw.split(">")
    for segment in segments[:-1]:  # the last has no closing > at all
        if "<v" not in segment:
            continue
        size = len(segment)
        spaces = [m.start() for m in _ONE_SPACE_RE.finditer(segment)]
        at = segment.find("<v")
        while at >= 0:
            start = at + 2
            rest = None  # where the \s+ before the speaker begins
            matched = False
            if start == size:
                matched = True
            elif segment[start] == ".":
                index = bisect.bisect_left(spaces, start + 1)
                first = spaces[index] if index < len(spaces) else None
                if start + 1 < size and first != start + 1:
                    if first is None:
                        matched = True
                    elif size - first >= 2:
                        matched, rest = True, first
            elif _ONE_SPACE_RE.match(segment, start):
                if size - start >= 2:
                    matched, rest = True, start
            if matched:
                if rest is None:
                    break  # an unnamed voice; the segment is spent
                end = _WHITESPACE_RE.match(segment, rest).end()
                name = segment[end:] if end < size else segment[-1:]
                if name.strip():
                    return name.strip()
                break
            at = segment.find("<v", at + 1)
    return ""


def _clean_text(lines: list[str]) -> tuple[str, str]:
    """Join payload lines into (text, speaker), stripping markup.

    The first named voice wins: a cue carries one speaker field, and in
    practice a cue is one person speaking. Other tags (``<b>``, ``<i>``,
    ``<c.class>``, inline timestamps) are removed, HTML entities are
    decoded after tag removal so ``&lt;`` stays literal text, and
    whitespace is collapsed to single spaces.
    """
    raw = " ".join(line.strip() for line in lines)
    speaker = _voice_speaker(raw)
    text = _sub_to_last(_BREAK_TAG_RE, " ",
                        _sub_to_last(_OVERRIDE_RE, "", raw, "}"), ">")
    text = _sub_to_last(_ANY_TAG_RE, "", text, ">")
    text = html.unescape(text)
    text = _WHITESPACE_RE.sub(" ", text).strip()
    return text, speaker


def _blocks(text: str) -> list[list[str]]:
    """Split normalized text into blank-line-separated blocks of lines."""
    if not isinstance(text, str):
        raise ValueError("transcript input must be a string")
    if len(text) > MAX_TRANSCRIPT_CHARS:
        raise ValueError("transcript input is too large")
    normalized = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    blocks: list[list[str]] = []
    current: list[str] = []
    for line in normalized.split("\n"):
        if line.strip():
            current.append(line.rstrip())
        elif current:
            blocks.append(current)
            current = []
    if current:
        blocks.append(current)
    return blocks


def _cue_from_block(
    lines: list[str], timing_index: int, pattern: re.Pattern
) -> Cue:
    start, end = _parse_timing_line(lines[timing_index].strip(), pattern)
    text, speaker = _clean_text(lines[timing_index + 1 :])
    return Cue(start=start, end=end, text=text, speaker=speaker)


# ---------------------------------------------------------------------------
# Parsers
# ---------------------------------------------------------------------------


def parse_vtt(text: str) -> list[Cue]:
    """Parse a WebVTT transcript into cues sorted by start time.

    The ``WEBVTT`` header is required; metadata lines in the header
    block (``Kind: captions`` and friends) are ignored. Cue identifiers
    are optional and discarded -- a cue is identified by its time.
    ``NOTE`` comment blocks (and ``STYLE``/``REGION`` blocks) are
    skipped, as are blank blocks. A block whose timing line is missing
    or malformed, or whose end is before its start, raises
    ``ValueError``.
    """
    blocks = _blocks(text)
    if not blocks:
        raise ValueError("empty WebVTT input: missing WEBVTT header")
    header = blocks[0][0].strip()
    if header != "WEBVTT" and not (
        header.startswith("WEBVTT") and header[6] in " \t-"
    ):
        raise ValueError("missing WEBVTT header on the first line")

    # The rest of the header block is metadata, unless a cue timing line
    # follows the header with no blank line in between.
    first = blocks[0][1:]
    pending: list[list[str]] = []
    for index, line in enumerate(first):
        if "-->" in line:
            # Timing line directly after the header, or after one cue
            # identifier line directly after the header.
            start_at = index - 1 if index > 0 else index
            pending.append(first[start_at:])
            break
    cues: list[Cue] = []
    for lines in pending + blocks[1:]:
        head = lines[0].strip()
        if (
            head == "NOTE"
            or head.startswith(("NOTE ", "NOTE\t"))
            or head in ("STYLE", "REGION")
        ):
            continue
        if "-->" in lines[0]:
            timing_index = 0
        elif len(lines) > 1 and "-->" in lines[1]:
            timing_index = 1  # lines[0] is the cue identifier
        else:
            raise ValueError(
                f"malformed cue block, no timestamp line: {lines[0]!r}"
            )
        cues.append(_cue_from_block(lines, timing_index, _VTT_TIME_RE))
        if len(cues) > MAX_CUES:
            raise ValueError("transcript has too many cues")
    cues.sort(key=lambda cue: (cue.start, cue.end))
    return cues


def validated_webvtt_cues(data: bytes) -> list[Cue]:
    """The cues of transcript bytes a work may be born with.

    One gate for every local way in (the app's add-audio form, the
    command line), checked before anything is stored: present, at
    most :data:`MAX_TRANSCRIPT_BYTES`, real UTF-8 (stored bytes are
    always UTF-8; :func:`checked_transcript` normalizes a
    Windows-1252 file before it reaches here), real WebVTT by
    the same strict parser that searches it later, and at least one
    cue with words in it -- a header alone, or timings with no
    speech, would promise a transcript the player cannot show.
    The bytes themselves are never rewritten: a BOM, CRLF line
    endings and cue settings stay exactly as chosen, because the
    manifest hash must prove the file the person picked. What this
    cannot check, and never claims to: that the text matches the
    audio. Only the person adding both knows that.
    """
    if not isinstance(data, (bytes, bytearray)) or not data:
        raise WebVTTError("empty", "the transcript is empty")
    if len(data) > MAX_TRANSCRIPT_BYTES:
        raise WebVTTError(
            "too_large",
            f"the transcript is {len(data)} bytes, over the "
            f"{MAX_TRANSCRIPT_BYTES}-byte limit for one chapter")
    try:
        text = bytes(data).decode("utf-8")
    except UnicodeDecodeError:
        raise WebVTTError(
            "not_utf8", "the transcript is not UTF-8 text") from None
    try:
        cues = parse_vtt(text)
    except ValueError as exc:
        raise WebVTTError(
            "malformed", f"not valid WebVTT ({exc})") from None
    if not any(cue.text for cue in cues):
        raise WebVTTError(
            "no_cues", "the transcript has no spoken line in it")
    return cues


def _srt_timing(line: str) -> tuple[float, float] | None:
    """The times of a real SRT timing line, or ``None``.

    Used only to tell a next cue from spoken words that happen to
    carry an arrow: a timing line that is merely *shaped* like one
    at a cue boundary is parsed strictly (and refused) by
    :func:`parse_srt`, never quietly treated as speech.
    """
    try:
        return _parse_timing_line(line.strip(), _SRT_TIME_RE)
    except ValueError:
        return None


def parse_srt(text: str) -> list[Cue]:
    """Parse an SRT transcript into cues sorted by start time.

    Each cue is an optional index line, a ``HH:MM:SS,mmm -->
    HH:MM:SS,mmm`` timing line (comma decimals; positioning
    coordinates after the end time are ignored), then the words.
    The spellings real subtitle tools produce are read as written:
    a BOM, CRLF or CR endings, index lines missing or numbered
    wrong (the number identifies nothing, so it is never trusted),
    one-digit hours, omitted hours, a one-to-three digit fraction,
    several payload lines, simple formatting tags (``<i>``, ``<b>``,
    ``<u>``, ``<font ...>``, ``{\\an8}``) dropped as drawing
    instructions, and a missing blank line between cues when the
    next index and timing are unmistakable. What is never guessed:
    a malformed or out-of-range timing, an end before its start, or
    words where a cue should begin raise ``ValueError`` -- a wrong
    jump target is worse than a clear refusal. Blank input yields
    no cues; a timed cue with no words is kept here and dropped
    only by the converter, which says so.
    """
    if not isinstance(text, str):
        raise ValueError("transcript input must be a string")
    if len(text) > MAX_TRANSCRIPT_CHARS:
        raise ValueError("transcript input is too large")
    lines = text.lstrip("\ufeff").replace("\r\n", "\n") \
        .replace("\r", "\n").split("\n")
    cues: list[Cue] = []
    at = 0
    while at < len(lines):
        while at < len(lines) and not lines[at].strip():
            at += 1
        if at >= len(lines):
            break
        # An index line is a bare number directly before a timing
        # line; its value is ignored, right or wrong.
        if lines[at].strip().isdigit() and at + 1 < len(lines) \
                and "-->" in lines[at + 1]:
            at += 1
        if "-->" not in lines[at]:
            raise ValueError(
                f"malformed SRT block, no timestamp line: "
                f"{lines[at].strip()!r}")
        start, end = _parse_timing_line(lines[at].strip(), _SRT_TIME_RE)
        at += 1
        payload: list[str] = []
        while at < len(lines) and lines[at].strip():
            # A missing blank line: the next cue begins only when
            # it is unmistakable -- a real timing line, or an index
            # directly before one. Spoken words with an arrow in
            # them stay spoken words.
            if _srt_timing(lines[at]) is not None:
                break
            if lines[at].strip().isdigit() and at + 1 < len(lines) \
                    and _srt_timing(lines[at + 1]) is not None:
                break
            payload.append(lines[at].rstrip())
            at += 1
        words, speaker = _clean_text(payload)
        cues.append(Cue(start=start, end=end, text=words,
                        speaker=speaker))
        if len(cues) > MAX_CUES:
            raise ValueError("transcript has too many cues")
    cues.sort(key=lambda cue: (cue.start, cue.end))
    return cues


def _vtt_clock(seconds: float) -> str:
    """Seconds as one deterministic WebVTT timestamp, to the
    millisecond the source actually named (never a float tail)."""
    total = round(seconds * 1000)
    hours, rest = divmod(total, 3_600_000)
    minutes, rest = divmod(rest, 60_000)
    secs, millis = divmod(rest, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"


def _vtt_words(words: str) -> str:
    """Spoken words safe inside WebVTT: ``&``, ``<`` and ``>`` are
    escaped, so words that *say* ``<script>`` or ``-->`` stay words
    -- never markup, never a forged timing line -- and the reader
    that searches them later decodes them back exactly."""
    return words.replace("&", "&amp;").replace("<", "&lt;") \
        .replace(">", "&gt;")


def srt_to_webvtt(text: str) -> str:
    """One SRT transcript as deterministic WebVTT text.

    The same SRT always converts to the same bytes: cues sorted by
    time, ``HH:MM:SS.mmm`` clocks, payload lines joined, formatting
    and positioning dropped (they draw text on video; a searchable
    transcript has no video), a named voice kept, timed cues with
    no words dropped, and spoken markup escaped back into words.
    Nothing is invented: a malformed SRT raises ``ValueError``
    exactly as :func:`parse_srt` does, and whether the words match
    any audio is something no converter can know.
    """
    return _webvtt_text(parse_srt(text))


def _webvtt_text(cues: Iterable[Cue]) -> str:
    """Cues as deterministic WebVTT: full clocks, a named voice
    kept, wordless cues dropped, spoken markup escaped."""
    blocks = ["WEBVTT"]
    for cue in cues:
        if not cue.text:
            continue
        words = _vtt_words(cue.text)
        if cue.speaker:
            words = f"<v {_vtt_words(cue.speaker)}>{words}"
        blocks.append(
            f"{_vtt_clock(cue.start)} --> {_vtt_clock(cue.end)}\n{words}")
    return "\n\n".join(blocks) + "\n"


def split_transcript(data: bytes,
                     part_seconds: Iterable[float]
                     ) -> list[bytes | None] | None:
    """One checked transcript cut with a split file's parts.

    ``part_seconds`` are the parts' real durations in order (the
    counted samples of the audio cut, not the round target it aimed
    at), accumulated exactly as the manifest accumulates its starts,
    so a cue rebases to the clock the part really plays on. The
    answer is one WebVTT per part, ``None`` where a part holds no
    words -- or ``None`` whole when the words cannot be cut safely
    (a rendered part past the one-chunk ceiling, or more cue copies
    than the parser cap, which is crafted input, not speech), so the
    caller keeps the file whole instead of storing a promise a chunk
    cannot carry.

    A cue crossing a cut belongs to every part it is spoken in,
    clipped to that part: no part opens mid-sentence with the words
    missing, and none names a second it does not hold. Ending exactly
    at a cut stays before it, starting exactly there goes after it, a
    zero-length cue goes to the part its instant opens, and words
    past the audio's end stay in the last part, rebased -- the whole
    file kept them too, and whether the text matches the audio is
    the adder's word, never silently trimmed. Parts are rendered
    from the cues, as an SRT conversion already is: words, speaker
    and times to the millisecond survive; comments, cue settings,
    formatting and wordless cues do not. Keeping the file whole is
    what preserves a chosen .vtt byte for byte.
    """
    durations = []
    for value in part_seconds:
        seconds = _finite_seconds(value, "part duration")
        if seconds <= 0:
            raise ValueError("part durations must be positive")
        durations.append(seconds)
    if not durations:
        raise ValueError("at least one part duration is required")
    cues = [cue for cue in validated_webvtt_cues(data) if cue.text]
    starts, at = [], 0.0
    for seconds in durations:
        starts.append(at)
        at += seconds
    carried: list[list[Cue]] = [[] for _ in durations]
    copies = 0
    for cue in cues:
        first = min(bisect.bisect_right(starts, cue.start) - 1,
                    len(durations) - 1)
        for index in range(first, len(durations)):
            lo = starts[index]
            if cue.end == cue.start:
                # One instant, one part: the one it opens (the last,
                # past the end).
                begin, finish = cue.start, cue.end
            else:
                begin = max(cue.start, lo)
                finish = cue.end if index == len(durations) - 1 \
                    else min(cue.end, starts[index + 1])
                if finish <= begin:
                    break
            carried[index].append(Cue(
                start=begin - lo, end=finish - lo,
                text=cue.text, speaker=cue.speaker))
            copies += 1
            if copies > MAX_CUES:
                return None
            if cue.end == cue.start:
                break
    parts: list[bytes | None] = []
    for here in carried:
        if not here:
            parts.append(None)
            continue
        stored = _webvtt_text(here).encode("utf-8")
        if len(stored) > MAX_TRANSCRIPT_BYTES:
            return None
        parts.append(stored)
    return parts


_HIGH_BYTES_RE = re.compile(rb"[\x80-\xff]+")
# Bytes no subtitle file carries: NUL and the other C0 controls
# except tab/CR/LF, plus DEL. Their presence says binary, whatever
# the rest of the file pretends to be.
_BINARY_BYTES_RE = re.compile(rb"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _utf8_evidence(data: bytes) -> tuple[int, int]:
    """(valid multibyte sequences, stray high bytes) in *data*.

    Real Windows-1252 Portuguese is mostly stray high bytes (the
    ``ç`` and ``ã`` of ``coração`` form no UTF-8 sequence); a UTF-8
    file with one truncated or damaged character is mostly valid
    sequences. Counting both is what tells the two apart instead
    of turning the damaged file into ``coraÃ§Ã£o`` mojibake.
    """
    valid = stray = 0
    for run in _HIGH_BYTES_RE.findall(data):
        at = 0
        while at < len(run):
            lead = run[at]
            size = (2 if 0xC2 <= lead <= 0xDF else
                    3 if 0xE0 <= lead <= 0xEF else
                    4 if 0xF0 <= lead <= 0xF4 else 0)
            if size and at + size <= len(run):
                try:
                    run[at:at + size].decode("utf-8")
                except UnicodeDecodeError:
                    pass
                else:
                    valid += 1
                    at += size
                    continue
            stray += 1
            at += 1
    return valid, stray


def decode_transcript(data: bytes) -> tuple[str, str]:
    """Transcript bytes as text, and the encoding they were in.

    Returns ``(text, "utf-8" | "cp1252")``. Valid UTF-8 always
    wins and reads exactly as before, BOM included -- no existing
    file changes meaning. Only when UTF-8 fails does the file a
    Brazilian listener very often actually has get its reading:
    Windows-1252 (the superset of Latin-1 subtitle tools on
    Windows write, curly quotes and em dash included), and only
    when the bytes are plausible text in it:

    - a UTF-8 BOM declared UTF-8, and a UTF-16/32 BOM another
      encoding entirely, so damaged bytes behind either are
      refused, never reinterpreted;
    - no NUL or other control byte a subtitle never carries, and
      none of the five bytes Windows-1252 leaves undefined, so
      binary and random bytes are refused as what they are;
    - stray high bytes must outnumber valid UTF-8 sequences, so a
      UTF-8 transcript with a truncated character is refused
      plainly instead of being silently mojibaked word by word.
      The one case no decoder can tell apart -- a file whose only
      accented character is the damaged one -- reads as the
      Windows-1252 text those bytes also honestly are.

    Structure is not this function's claim: printable nonsense
    still has to pass the strict SRT/WebVTT parsers after it, and
    size caps belong to the callers. Unreadable bytes raise
    :class:`WebVTTError` with reason ``not_utf8``.
    """
    raw = bytes(data)
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass
    unreadable = WebVTTError(
        "not_utf8",
        "the transcript is not UTF-8 or Windows-1252 text")
    if raw.startswith((b"\xef\xbb\xbf", b"\xff\xfe", b"\xfe\xff")) \
            or _BINARY_BYTES_RE.search(raw):
        raise unreadable
    valid, stray = _utf8_evidence(raw)
    if stray <= valid:
        raise unreadable
    try:
        return raw.decode("cp1252"), "cp1252"
    except UnicodeDecodeError:
        raise unreadable from None


def checked_transcript(data: bytes) -> tuple[bytes, str]:
    """The WebVTT bytes a work may be born with, and what arrived.

    Returns ``(bytes_to_store, "webvtt" | "srt")``. UTF-8 WebVTT is
    kept byte for byte, exactly as before SRT was welcome, so no
    work that exists -- and no identity a .vtt would have produced
    -- changes. SRT, the file a person usually actually has, is
    converted to WebVTT here, before any hash or manifest exists:
    the manifest then proves the converted transcript that is
    stored and replicated, verifiable by everyone, and never
    claims the words match the audio. The format is read from the
    content, not a file name nobody sends.

    Encoding is normalized at this same gate, before any hash:
    what is stored and replicated is always UTF-8, because every
    reader after this point (bundle, node, player) rightly demands
    it of hash-bound bytes. A Windows-1252 file -- what subtitle
    tools on Windows very often write in Brazil -- is decoded by
    :func:`decode_transcript` and stored as the UTF-8 of the same
    text, everything else (line endings, cue settings, comments)
    untouched. Identity follows the words, not the accident of
    encoding: the same transcript chosen in UTF-8 or Windows-1252
    stores the same bytes and hashes to the same work, so no
    duplicate work is born from a re-save -- the one exception
    kept on purpose is a UTF-8 BOM, preserved byte for byte as it
    always was. Both ways in share one gate: present, at most
    :data:`MAX_TRANSCRIPT_BYTES` as chosen *and* as stored
    (escaping or re-encoding must not smuggle a transcript past
    the chunk ceiling), readable text -- binary, damaged UTF-8
    and other encodings are refused plainly, never mojibaked --
    real timings with every end at or after its start, the cue
    caps of the strict parsers, and at least one spoken line.
    Plain text with no timings is still not a transcript here,
    in any encoding.
    """
    if not isinstance(data, (bytes, bytearray)) or not data:
        raise WebVTTError("empty", "the transcript is empty")
    if len(data) > MAX_TRANSCRIPT_BYTES:
        raise WebVTTError(
            "too_large",
            f"the transcript is {len(data)} bytes, over the "
            f"{MAX_TRANSCRIPT_BYTES}-byte limit for one chapter")
    text, encoding = decode_transcript(data)
    first = next((line.strip() for line in
                  text.lstrip("\ufeff").replace("\r\n", "\n")
                  .replace("\r", "\n").split("\n")
                  if line.strip()), "")
    if first == "WEBVTT" or (first.startswith("WEBVTT")
                             and len(first) > 6 and first[6] in " \t-"):
        # UTF-8 stays byte for byte; Windows-1252 is stored as the
        # UTF-8 of the same text, under the same stored ceiling
        # (every accent grows a byte) and the same strict gate.
        stored = bytes(data) if encoding == "utf-8" \
            else text.encode("utf-8")
        if len(stored) > MAX_TRANSCRIPT_BYTES:
            raise WebVTTError(
                "too_large",
                f"the transcript is {len(stored)} bytes as stored, "
                f"over the {MAX_TRANSCRIPT_BYTES}-byte limit for "
                "one chapter")
        validated_webvtt_cues(stored)
        return stored, "webvtt"
    try:
        converted = srt_to_webvtt(text)
    except ValueError as exc:
        raise WebVTTError(
            "malformed",
            f"not valid WebVTT or SRT ({exc})") from None
    if converted == "WEBVTT\n":
        raise WebVTTError(
            "no_cues", "the transcript has no spoken line in it")
    stored = converted.encode("utf-8")
    if len(stored) > MAX_TRANSCRIPT_BYTES:
        raise WebVTTError(
            "too_large",
            f"the transcript converts to {len(stored)} bytes, over "
            f"the {MAX_TRANSCRIPT_BYTES}-byte limit for one chapter")
    # The converted bytes pass the same gate every stored
    # transcript passes, by the parser that searches them later.
    validated_webvtt_cues(stored)
    return stored, "srt"

# ---------------------------------------------------------------------------
# Search and lookup
# ---------------------------------------------------------------------------


def _fold(value: str) -> str:
    """Case-fold and strip accents: ``Coração`` and ``coracao`` agree."""
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    if decomposed.isascii():
        return decomposed  # No combining mark is ASCII.
    combining = unicodedata.combining
    # The lowest combining mark is U+0300, so plain letters skip
    # the call: same result, measured ~1.8x on accented text.
    return "".join(char for char in decomposed
                   if char < "\u0300" or not combining(char))


_WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)


def search(cues: Iterable[Cue], query: str) -> list[dict]:
    """Find cues whose text contains every word of *query*.

    Matching is accent-insensitive and case-insensitive, so a listener
    typing on a cheap phone keyboard without accents still finds the
    passage. A multi-word query requires all of its words to be present
    in the same cue (in any order); punctuation in the query is ignored.
    An empty query matches nothing.

    Each result is a dict with ``cue_index`` (position in *cues* as
    given), ``start`` and ``end`` in seconds, ``text``, ``speaker``,
    and ``timestamp`` -- the jump-to-minute label for ``start``, as
    produced by :func:`format_timestamp`.
    """
    if not isinstance(query, str):
        raise ValueError("search query must be a string")
    if len(query) > MAX_QUERY_CHARS:
        raise ValueError(f"search query must be at most {MAX_QUERY_CHARS} characters")
    _reject_control_chars(query, "search query", allow_whitespace=True)
    words = list(dict.fromkeys(_WORD_RE.findall(_fold(query))))
    if len(words) > MAX_QUERY_WORDS:
        raise ValueError(f"search query must have at most {MAX_QUERY_WORDS} words")
    if not words:
        return []
    results: list[dict] = []
    for index, cue in enumerate(cues):
        folded = _fold(cue.text)
        if all(word in folded for word in words):
            results.append(
                {
                    "cue_index": index,
                    "start": cue.start,
                    "end": cue.end,
                    "text": cue.text,
                    "speaker": cue.speaker,
                    "timestamp": format_timestamp(cue.start),
                }
            )
    return results


def cue_at(cues: list[Cue], t: float) -> Optional[Cue]:
    """Return the cue being spoken at time *t* seconds, or ``None``.

    *cues* must be sorted by start time, as both parsers return them;
    the lookup is a binary search over start times. A cue covers
    ``start <= t < end``, so at an exact boundary the cue that starts
    there wins. When cues overlap, the one that started most recently
    wins; if that cue has already ended but an earlier, longer cue
    still covers *t*, the earlier cue is returned.
    """
    if isinstance(t, bool) or not isinstance(t, (int, float)):
        raise ValueError("time must be a number of seconds")
    try:
        moment = float(t)
    except OverflowError:
        raise ValueError("time must be a finite number of seconds") from None
    if not math.isfinite(moment) or moment < 0 or not cues:
        return None
    index = bisect.bisect_right(cues, moment, key=lambda cue: cue.start) - 1
    while index >= 0:
        if cues[index].end > moment:
            return cues[index]
        index -= 1
    return None


def format_timestamp(seconds: float) -> str:
    """Format seconds as a jump-to-minute label: ``M:SS`` or ``H:MM:SS``.

    The label names the whole second the position falls in, so 65.9
    seconds is ``"1:05"`` -- the minute a listener jumps to, never a
    rounded-up minute that has not started yet.
    """
    value = _finite_seconds(seconds, "seconds")
    if value < 0 or value > MAX_CUE_SECONDS:
        raise ValueError(
            f"seconds must be between 0 and {MAX_CUE_SECONDS}"
        )
    total = int(value)
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def word_count(cues: Iterable[Cue]) -> int:
    """Return the total number of words across all cue texts."""
    return sum(len(cue.text.split()) for cue in cues)


def coverage_seconds(cues: Iterable[Cue]) -> float:
    """Return how many seconds of audio the transcript covers.

    Overlapping cues are counted once: this is the size of the union of
    the cue intervals, so it can be compared honestly against the
    chapter duration to say how much of the audio has a transcript.
    """
    intervals = sorted((cue.start, cue.end) for cue in cues)
    total = 0.0
    merged_start: Optional[float] = None
    merged_end = 0.0
    for start, end in intervals:
        if merged_start is None:
            merged_start, merged_end = start, end
        elif start <= merged_end:
            merged_end = max(merged_end, end)
        else:
            total += merged_end - merged_start
            merged_start, merged_end = start, end
    if merged_start is not None:
        total += merged_end - merged_start
    return total
