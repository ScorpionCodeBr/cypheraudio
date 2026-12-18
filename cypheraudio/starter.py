"""Starter commons catalog and generated demo work for CypherAudio (VOX).

LIV keeps the books; VOX speaks them. This module holds the two kinds of
starter content VOX may ship on day one without infringing anyone:

1. A *catalog* of well-known public-domain works (Portuguese first),
   recorded in ``data/starter_commons.json`` with provenance notes. These
   entries are catalogued, not bundled: no audio for them ships here.

2. A tiny *demo work* generated entirely in code -- gentle sine tones,
   no spoken words, no sampled material -- so a new listener can try
   playback, chapters, transcripts, and hash verification offline before
   fetching any real recording. The demo is released under CC0 and its
   bytes are deterministic: same code, same hashes, every machine.

The honest rule this module encodes: a public-domain *text* does not
make a *recording* of it free. A narration is a separate work with its
own rights. Before any real recording is bundled or replicated as a
starter work, the license of that specific recording must be verified
per recording, in writing from its source, and the evidence recorded in
the provenance. The same care applies to translations: an ancient text
is public-domain, but a modern translation of it may not be, so the
translation used must itself be public-domain.
"""

from __future__ import annotations

import datetime
import hashlib
import io
import json
import math
import re
import struct
import wave
from pathlib import Path
from typing import Optional, Union

__all__ = [
    "ALLOWED_LICENSES",
    "RECORDING_STATUS_CATALOGUED",
    "DEMO_CHUNK_SIZE",
    "load_starter_commons",
    "validate_starter_entry",
    "make_demo_work",
]

#: Licenses a starter entry may claim for its text.
ALLOWED_LICENSES = ("public-domain", "CC0", "CC-BY")

#: The only recording status a real starter work may have until the
#: license of a specific recording has been verified per recording.
RECORDING_STATUS_CATALOGUED = "catalogued-not-bundled"

#: Chunk size used for the demo work. Small on purpose: the whole demo
#: stays tiny, and chunking is still exercised by the longest chapter.
DEMO_CHUNK_SIZE = 65536

_REQUIRED_FIELDS = (
    "title",
    "author",
    "author_death_year",
    "language",
    "license",
    "provenance_note",
    "recording_status",
    "verification_steps",
)

# A translation is its own work: an ancient author with a modern
# translator is not public-domain, so the translator may (and, when a
# translation is used, must) be recorded and checked the same way.
_OPTIONAL_FIELDS = ("translator", "translator_death_year")

# Caps keep a forged entry from becoming a memory or display attack
# and keep every field human-reviewable at a glance.
_MAX_TITLE_CHARS = 300
_MAX_AUTHOR_CHARS = 200
_MAX_PROVENANCE_CHARS = 4000
_MIN_PROVENANCE_CHARS = 80
_MAX_VERIFICATION_STEPS = 20
_MIN_STEP_CHARS = 20
_MAX_STEP_CHARS = 500
_MAX_COMMONS_ENTRIES = 1000

_LANGUAGE_TAG = re.compile(r"^[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$")

# Terminal escapes, C0/C1 controls, and bidi overrides have no place
# in a catalogued title: they spoof terminals and reorder text.
_FORBIDDEN_TEXT = re.compile(
    "[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069\ufeff]"
)

# A verification step that negates the verification itself. The shipped
# steps say "never infer it from the text license", which is the
# opposite instruction, so negation must be tied to a verify verb.
# Judged per sentence in linear time, not with the one regex it spells
# (negation, ``[^.;]*``, verb): over a step repeating "not" with no
# verb and no full stop that regex rescans the step from every
# repetition -- quadratic, measured past 10 s at 20,000 characters,
# and the length cap is only a reported problem, so an over-long step
# still reached it. A sentence matches exactly when some negation
# ends at or before some verb starts.
_NEGATION = re.compile(
    r"(?=(\b(?:do not|don'?t|never|not|no need to|skip|without|"
    r"ignore)\b))",
    re.IGNORECASE,
)
_VERIFYING_VERB = re.compile(
    r"\b(?:verify|verifying|check|checking|confirm|confirming)\b",
    re.IGNORECASE,
)
_VERIFY_VERB = re.compile(r"\b(?:verify|confirm|check)\b", re.IGNORECASE)
_SENTENCE_END = re.compile(r"[.;]")


def _negated_verification(text: str) -> bool:
    for sentence in _SENTENCE_END.split(text):
        verbs = [m.start() for m in _VERIFYING_VERB.finditer(sentence)]
        if not verbs:
            continue
        ends = [m.end(1) for m in _NEGATION.finditer(sentence)]
        if ends and min(ends) <= max(verbs):
            return True
    return False

# Provenance must state its basis, not just its conclusion: where the
# text comes from (publication, edition, source, translation, ancient
# attribution) and the recording-rights status. A confident note with
# neither is a claim without evidence.
_PROVENANCE_BASIS = re.compile(
    r"\b(?:published|publication|edition|source|translation|translated|"
    r"attributed|ancient|released|recorded by|narrated by)\b",
    re.IGNORECASE,
)
# The recording-rights half, likewise per sentence: the one regex it
# spells (``recording[^.]*`` plus a rights phrase) rescans a note
# repeating "recording" with no rights phrase from every repetition
# -- quadratic inside the 4,000-character cap already (measured
# ~0.2 s for one note, past 10 s over-long), and a starter file may
# carry a thousand notes. The first "recording" of a sentence gives
# the widest window, so it alone decides that sentence.
_RECORDING_RIGHTS = re.compile(
    r"\b(?:not bundled|verified per recording|does not make|license)\b",
    re.IGNORECASE,
)
_NOT_BUNDLED = re.compile(r"\bnot bundled\b", re.IGNORECASE)
_RECORDING = re.compile(r"recording", re.IGNORECASE)


def _provenance_recording(text: str) -> bool:
    if _NOT_BUNDLED.search(text):
        return True
    for sentence in text.split("."):
        found = _RECORDING.search(sentence)
        if found and _RECORDING_RIGHTS.search(sentence, found.end()):
            return True
    return False

# A public-domain claim for an author who died after this year is almost
# certainly wrong in life-plus-70 jurisdictions (the common rule, and the
# rule where VOX's first listeners live). Ancient and unknown death
# years are recorded as null and skip this check.
_PUBLIC_DOMAIN_DEATH_YEAR_LIMIT = 1955


def _default_commons_path() -> Path:
    """Resolve ``data/starter_commons.json`` relative to the repo root."""
    repo_root = Path(__file__).resolve().parent.parent
    return repo_root / "data" / "starter_commons.json"


def _check_text(
    problems: list[str], entry: dict, field: str, max_chars: int,
    *, required: bool = True,
) -> str | None:
    """Validate one human-readable text field; return it or None."""
    value = entry.get(field)
    if value is None and not required:
        return None
    if not isinstance(value, str) or not value.strip():
        problems.append(f"{field} must be a non-empty string")
        return None
    if len(value) > max_chars:
        problems.append(f"{field} must be at most {max_chars} characters")
    if _FORBIDDEN_TEXT.search(value):
        problems.append(
            f"{field} must not contain control or bidi-override characters"
        )
    return value


def _check_death_year(
    problems: list[str], entry: dict, field: str
) -> int | None:
    """Validate a death year: integer or null, never in the future."""
    value = entry.get(field)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        problems.append(f"{field} must be an integer or null")
        return None
    if value > datetime.date.today().year:
        problems.append(f"{field} is in the future")
    if value < -10000:
        problems.append(f"{field} is implausibly far in the past")
    return value


def validate_starter_entry(entry) -> list[str]:
    """Return a list of problems with one starter entry (empty = valid).

    Checks the required fields and their types, that the license is one
    VOX may carry, that a public-domain claim is plausible given the
    author's (and any translator's) death year, that the recording is
    honestly marked as catalogued-not-bundled, that the provenance note
    states its basis and the recording-rights status, and that the
    verification steps affirmatively include verifying the recording
    license per recording -- because a public-domain text does not
    make a recording free. Text fields are capped and may not carry
    control or bidi-override characters.
    """
    problems: list[str] = []
    if not isinstance(entry, dict):
        return [f"entry must be an object, got {type(entry).__name__}"]

    for field in _REQUIRED_FIELDS:
        if field not in entry:
            problems.append(f"missing field: {field}")
    known = set(_REQUIRED_FIELDS) | set(_OPTIONAL_FIELDS)
    for field in sorted(set(entry) - known):
        problems.append(f"unknown field: {field}")
    if problems:
        # Further checks would only cascade; report the shape first.
        return problems

    _check_text(problems, entry, "title", _MAX_TITLE_CHARS)
    _check_text(problems, entry, "author", _MAX_AUTHOR_CHARS)
    provenance = _check_text(
        problems, entry, "provenance_note", _MAX_PROVENANCE_CHARS
    )
    if provenance is not None:
        if len(provenance.strip()) < _MIN_PROVENANCE_CHARS:
            problems.append(
                "provenance_note is too short to state any evidence"
            )
        if not _PROVENANCE_BASIS.search(provenance):
            problems.append(
                "provenance_note must state its basis (publication, "
                "edition, source, or translation), not only its conclusion"
            )
        if not _provenance_recording(provenance):
            problems.append(
                "provenance_note must state the recording-rights status: "
                "no recording is bundled until its own license is "
                "verified per recording"
            )

    language = entry["language"]
    if not isinstance(language, str) or not _LANGUAGE_TAG.match(language):
        problems.append(
            "language must be a language tag such as 'pt-BR' or 'en'"
        )

    death_year = _check_death_year(problems, entry, "author_death_year")
    translator = _check_text(
        problems, entry, "translator", _MAX_AUTHOR_CHARS, required=False
    )
    translator_death_year = _check_death_year(
        problems, entry, "translator_death_year"
    )
    if translator_death_year is not None and translator is None:
        problems.append("translator_death_year without a translator")

    license_value = entry["license"]
    if license_value not in ALLOWED_LICENSES:
        problems.append(
            "license must be one of: " + ", ".join(ALLOWED_LICENSES)
        )
    elif license_value == "public-domain":
        if death_year is not None and \
                death_year > _PUBLIC_DOMAIN_DEATH_YEAR_LIMIT:
            problems.append(
                "license claims public-domain but the author died in "
                f"{death_year}; verify the claim before cataloguing"
            )
        if translator is not None:
            if translator_death_year is None:
                problems.append(
                    "license claims public-domain but the translator's "
                    "death year is unrecorded; a translation is its own "
                    "work and must be checked"
                )
            elif translator_death_year > _PUBLIC_DOMAIN_DEATH_YEAR_LIMIT:
                problems.append(
                    "license claims public-domain but the translator "
                    f"died in {translator_death_year}; the translation "
                    "is its own work"
                )

    if entry["recording_status"] != RECORDING_STATUS_CATALOGUED:
        problems.append(
            "recording_status must be "
            f"{RECORDING_STATUS_CATALOGUED!r} for starter works: no real "
            "recording is bundled until its own license is verified"
        )

    steps = entry["verification_steps"]
    if not isinstance(steps, list) or not steps:
        problems.append("verification_steps must be a non-empty list")
    elif len(steps) > _MAX_VERIFICATION_STEPS:
        problems.append(
            f"verification_steps must have at most "
            f"{_MAX_VERIFICATION_STEPS} steps"
        )
    else:
        affirmative = False
        for step in steps:
            if not isinstance(step, str) or not step.strip():
                problems.append(
                    "every verification step must be a non-empty string"
                )
                continue
            if not _MIN_STEP_CHARS <= len(step) <= _MAX_STEP_CHARS:
                problems.append(
                    "every verification step must be between "
                    f"{_MIN_STEP_CHARS} and {_MAX_STEP_CHARS} characters"
                )
            if _FORBIDDEN_TEXT.search(step):
                problems.append(
                    "verification steps must not contain control or "
                    "bidi-override characters"
                )
            if _negated_verification(step):
                problems.append(
                    "a verification step negates the verification; "
                    "steps must require checking, never skipping it"
                )
            lowered = step.lower()
            if (
                "recording" in lowered
                and "license" in lowered
                and _VERIFY_VERB.search(step)
                and not _negated_verification(step)
            ):
                affirmative = True
        if not affirmative:
            problems.append(
                "verification_steps must include verifying the recording "
                "license per recording: a public-domain text does not "
                "make a recording free"
            )

    return problems


def load_starter_commons(
    path: Optional[Union[str, Path]] = None,
) -> list[dict]:
    """Load and validate the starter commons catalog.

    With no *path*, reads ``data/starter_commons.json`` resolved
    relative to the repository root (from this file's location), so it
    works from any current directory. The file holds a JSON array of
    entries (an object with an ``entries`` or ``works`` array is also
    accepted). Raises ``ValueError`` with a plain-language message if
    the file is malformed or any entry fails validation.
    """
    commons_path = Path(path) if path is not None else _default_commons_path()
    try:
        raw = commons_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ValueError(
            f"could not read starter commons at {commons_path}: {exc}"
        ) from exc
    def _no_duplicate_keys(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"duplicate key in JSON: {key!r}")
            obj[key] = value
        return obj

    try:
        data = json.loads(raw, object_pairs_hook=_no_duplicate_keys)
    except (json.JSONDecodeError, RecursionError) as exc:
        raise ValueError(
            f"starter commons at {commons_path} is not valid JSON: {exc}"
        ) from exc

    if isinstance(data, dict):
        for key in ("entries", "works"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
    if not isinstance(data, list):
        raise ValueError("starter commons must be a JSON array of entries")
    if not data:
        raise ValueError("starter commons is empty; nothing is catalogued")
    if len(data) > _MAX_COMMONS_ENTRIES:
        raise ValueError(
            f"starter commons has more than {_MAX_COMMONS_ENTRIES} entries"
        )

    entries: list[dict] = []
    seen: set[tuple[str, str, str]] = set()
    for index, entry in enumerate(data):
        problems = validate_starter_entry(entry)
        if problems:
            title = entry.get("title") if isinstance(entry, dict) else None
            label = f"entry {index} ({title!r})" if title else f"entry {index}"
            raise ValueError(
                f"invalid starter commons {label}: " + "; ".join(problems)
            )
        identity = (
            str(entry["title"]).casefold(),
            str(entry["author"]).casefold(),
            str(entry["language"]).casefold(),
        )
        if identity in seen:
            raise ValueError(
                f"invalid starter commons entry {index}: duplicate of "
                f"an earlier entry ({entry['title']!r})"
            )
        seen.add(identity)
        entries.append(entry)
    return entries


# --- Demo work -----------------------------------------------------------
#
# Three short chapters of generated sine tones (different pitch each),
# 16 kHz mono 16-bit WAV, with a gentle fade in/out so there are no
# clicks. No randomness, no clock: the bytes are identical on every
# call and every machine, so the chunk hashes are stable test vectors.

_DEMO_SAMPLE_RATE = 16000
_DEMO_AMPLITUDE = 8000  # of 32767: gentle, well below clipping
_DEMO_FADE_SECONDS = 0.15

# (chapter id, title, duration seconds, pitch Hz, transcript cues)
# Cues are (start, end, Portuguese text). The audio itself is tones;
# the transcript carries the explanation, and says so honestly.
_DEMO_CHAPTERS = (
    (
        "chapter-01",
        "Capítulo 1 — O que é o VOX",
        2.0,
        330.0,
        (
            (0.0, 1.0, "Bem-vindo ao VOX: conhecimento que ninguém pode calar."),
            (
                1.0,
                2.0,
                "O áudio desta demonstração são tons gerados por código; "
                "a explicação está nesta transcrição.",
            ),
        ),
    ),
    (
        "chapter-02",
        "Capítulo 2 — Ouvir sem depender de servidor",
        2.5,
        440.0,
        (
            (
                0.0,
                1.25,
                "No VOX, cada obra é identificada por hash e replicada "
                "por capítulo, em blocos verificáveis.",
            ),
            (
                1.25,
                2.5,
                "Assim você ouve offline, num celular simples, sem conta "
                "obrigatória e sem depender de um servidor central.",
            ),
        ),
    ),
    (
        "chapter-03",
        "Capítulo 3 — LIV guarda, VOX fala",
        3.0,
        550.0,
        (
            (
                0.0,
                1.5,
                "A LIV guarda os livros; o VOX fala os livros, para "
                "aprender enquanto você faz seus afazeres.",
            ),
            (
                1.5,
                3.0,
                "Cada bloco recebido é conferido pelo hash: o que você "
                "ouve é exatamente o que o manifesto prometeu.",
            ),
        ),
    ),
)


def _format_vtt_timestamp(seconds: float) -> str:
    """Format seconds as a WebVTT timestamp (HH:MM:SS.mmm)."""
    total_ms = int(round(seconds * 1000))
    hours, remainder = divmod(total_ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"


def _make_transcript(cues) -> str:
    """Build WebVTT transcript text from (start, end, text) cues."""
    lines = ["WEBVTT", ""]
    for start, end, text in cues:
        lines.append(
            f"{_format_vtt_timestamp(start)} --> {_format_vtt_timestamp(end)}"
        )
        lines.append(text)
        lines.append("")
    return "\n".join(lines)


def _make_wav_tone(duration_seconds: float, pitch_hz: float) -> bytes:
    """Generate one chapter of WAV audio: a gentle sine tone.

    16 kHz mono 16-bit, small enough for a cheap phone, with a short
    fade in and out. Fully deterministic.
    """
    frame_count = int(round(duration_seconds * _DEMO_SAMPLE_RATE))
    fade_frames = int(round(_DEMO_FADE_SECONDS * _DEMO_SAMPLE_RATE))
    samples = []
    for index in range(frame_count):
        envelope = 1.0
        if index < fade_frames:
            envelope = index / fade_frames
        elif index >= frame_count - fade_frames:
            envelope = (frame_count - 1 - index) / fade_frames
        samples.append(
            int(
                _DEMO_AMPLITUDE
                * envelope
                * math.sin(
                    2.0 * math.pi * pitch_hz * index / _DEMO_SAMPLE_RATE
                )
            )
        )
    frames = struct.pack(f"<{frame_count}h", *samples)

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(_DEMO_SAMPLE_RATE)
        wav.writeframes(frames)
    return buffer.getvalue()


def make_demo_work() -> dict:
    """Build the generated CC0 demo work.

    Returns a dict with three keys:

    - ``manifest``: a work manifest dict matching the manifest contract
      in docs/spec-v1.md (title, author, language, license, chapters,
      description, created_at; each chapter with id, title,
      start_seconds, duration_seconds, chunk_hashes, size_bytes,
      language, transcript_hash).
    - ``chunks``: mapping of SHA-256 chunk hash to chunk bytes, chunked
      at :data:`DEMO_CHUNK_SIZE`.
    - ``transcripts``: mapping of chapter id to WebVTT transcript text
      in Portuguese explaining VOX. The demo audio is generated tones,
      not speech; the description and the first transcript say so.
    """
    chapters: list[dict] = []
    chunks: dict[str, bytes] = {}
    transcripts: dict[str, str] = {}
    start_seconds = 0.0

    for chapter_id, title, duration, pitch, cues in _DEMO_CHAPTERS:
        audio = _make_wav_tone(duration, pitch)
        chunk_hashes: list[str] = []
        for offset in range(0, len(audio), DEMO_CHUNK_SIZE):
            piece = audio[offset : offset + DEMO_CHUNK_SIZE]
            piece_hash = hashlib.sha256(piece).hexdigest()
            chunks[piece_hash] = piece
            chunk_hashes.append(piece_hash)

        transcript = _make_transcript(cues)
        transcripts[chapter_id] = transcript
        chapters.append(
            {
                "id": chapter_id,
                "title": title,
                "start_seconds": start_seconds,
                "duration_seconds": duration,
                "chunk_hashes": chunk_hashes,
                "size_bytes": len(audio),
                "language": "pt-BR",
                "transcript_hash": hashlib.sha256(
                    transcript.encode("utf-8")
                ).hexdigest(),
            }
        )
        start_seconds += duration

    manifest = {
        "title": "VOX Demo — conhecimento que ninguém pode calar",
        "author": "VOX contributors",
        "language": "pt-BR",
        "license": "CC0",
        "chapters": chapters,
        "description": (
            "Demonstração gerada por código, sem nenhum material de "
            "terceiros: o áudio são tons senoidais suaves (não há voz), "
            "e a explicação do VOX está nas transcrições em português. "
            "Serve para testar reprodução, capítulos, transcrição "
            "pesquisável e verificação por hash, tudo offline. "
            "LIV guarda, VOX fala."
        ),
        # Fixed, not the current time: demo bytes must be deterministic.
        "created_at": "2026-12-16T00:00:00Z",
    }
    return {"manifest": manifest, "chunks": chunks, "transcripts": transcripts}
