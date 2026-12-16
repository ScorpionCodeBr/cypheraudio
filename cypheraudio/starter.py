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

import hashlib
import io
import json
import math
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

# A public-domain claim for an author who died after this year is almost
# certainly wrong in life-plus-70 jurisdictions (the common rule, and the
# rule where VOX's first listeners live). Ancient and unknown death
# years are recorded as null and skip this check.
_PUBLIC_DOMAIN_DEATH_YEAR_LIMIT = 1955


def _default_commons_path() -> Path:
    """Resolve ``data/starter_commons.json`` relative to the repo root."""
    repo_root = Path(__file__).resolve().parent.parent
    return repo_root / "data" / "starter_commons.json"


def validate_starter_entry(entry) -> list[str]:
    """Return a list of problems with one starter entry (empty = valid).

    Checks the required fields and their types, that the license is one
    VOX may carry, that a public-domain claim is plausible given the
    author's death year, that the recording is honestly marked as
    catalogued-not-bundled, and that the verification steps include
    verifying the recording license per recording -- because a
    public-domain text does not make a recording free.
    """
    problems: list[str] = []
    if not isinstance(entry, dict):
        return [f"entry must be an object, got {type(entry).__name__}"]

    for field in _REQUIRED_FIELDS:
        if field not in entry:
            problems.append(f"missing field: {field}")
    for field in sorted(set(entry) - set(_REQUIRED_FIELDS)):
        problems.append(f"unknown field: {field}")
    if problems:
        # Further checks would only cascade; report the shape first.
        return problems

    for field in ("title", "author", "language", "provenance_note"):
        value = entry[field]
        if not isinstance(value, str) or not value.strip():
            problems.append(f"{field} must be a non-empty string")

    death_year = entry["author_death_year"]
    if death_year is not None:
        if isinstance(death_year, bool) or not isinstance(death_year, int):
            problems.append("author_death_year must be an integer or null")
        elif death_year > 2100:
            problems.append("author_death_year is implausibly in the future")

    license_value = entry["license"]
    if license_value not in ALLOWED_LICENSES:
        problems.append(
            "license must be one of: " + ", ".join(ALLOWED_LICENSES)
        )
    elif (
        license_value == "public-domain"
        and isinstance(death_year, int)
        and not isinstance(death_year, bool)
        and death_year > _PUBLIC_DOMAIN_DEATH_YEAR_LIMIT
    ):
        problems.append(
            "license claims public-domain but the author died in "
            f"{death_year}; verify the claim before cataloguing"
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
    else:
        for step in steps:
            if not isinstance(step, str) or not step.strip():
                problems.append(
                    "every verification step must be a non-empty string"
                )
                break
        joined = " ".join(
            step.lower() for step in steps if isinstance(step, str)
        )
        if "recording" not in joined or "license" not in joined:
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
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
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

    entries: list[dict] = []
    for index, entry in enumerate(data):
        problems = validate_starter_entry(entry)
        if problems:
            title = entry.get("title") if isinstance(entry, dict) else None
            label = f"entry {index} ({title!r})" if title else f"entry {index}"
            raise ValueError(
                f"invalid starter commons {label}: " + "; ".join(problems)
            )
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
