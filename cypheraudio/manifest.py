"""Hash-identified works and chapters for CypherAudio (VOX).

A work manifest is the small, signed-later description of one audio work:
its title, author, language, license, and ordered chapters. Each chapter
names the verifiable chunks that carry its audio, so a node can replicate
one chapter at a time and any listener can check that the audio received
is exactly the audio the manifest promised.

The work id is the SHA-256 hash of the manifest's canonical JSON, so
changing any field -- a title, a chunk hash, a duration -- changes the id.
That is what makes a work identifiable without any central registry.

Conventions (see docs/spec-v1.md): Python 3.10+, standard library only,
hashes are SHA-256 hex (64 lowercase hex characters), and invalid input
raises ``ValueError`` with a plain-language message.

Adversarial hardening (slice 17): a manifest is untrusted input from
another node, so validation is bounded and strict before any identity
is minted.  Display fields reject control characters, bidi overrides
and other invisible format characters that could spoof a title on a
listener's screen; sizes and counts are capped at values a cheap phone
can survive; timestamps must be real ISO 8601 dates; chapters may not
overlap; and canonical JSON (below) gives one byte string per meaning,
so ``60`` vs ``60.0``, ``-0.0`` vs ``0``, and composed vs decomposed
Unicode spellings of the same title all share one work id instead of
forking identity (or minting a look-alike work).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional

__all__ = [
    "canonical_json",
    "sha256_hex",
    "is_hash",
    "Chapter",
    "WorkManifest",
]

_HASH_RE = re.compile(r"[0-9a-f]{64}")

_CHAPTER_FIELDS = frozenset(
    {
        "id",
        "title",
        "start_seconds",
        "duration_seconds",
        "chunk_hashes",
        "size_bytes",
        "language",
        "transcript_hash",
    }
)

_WORK_FIELDS = frozenset(
    {
        "title",
        "author",
        "language",
        "license",
        "chapters",
        "description",
        "created_at",
    }
)

# --- Bounds ---------------------------------------------------------------
# Generous for real audiobooks and catalogs (the starter commons' longest
# title is 32 characters; the low-end budget tests use 100 chapters and
# 1,000 catalog entries), far below the crafted-input sizes the
# adversarial pass throws at a cheap phone (100k-character titles,
# 20,000 chapters/entries, 200,000 chunks in one chapter).  Length caps
# are checked before iterating, so rejecting an oversized list does not
# itself become the denial of service.
MAX_TITLE_CHARS = 1024
MAX_AUTHOR_CHARS = 512
MAX_LICENSE_CHARS = 512
MAX_LANGUAGE_CHARS = 64
MAX_CHAPTER_ID_CHARS = 128
MAX_DESCRIPTION_CHARS = 16_384
MAX_CHAPTERS = 10_000
MAX_CHUNKS_PER_CHAPTER = 16_384  # 4 GiB of audio at 256 KiB chunks
MAX_TOTAL_CHUNKS = 100_000  # ~25 GiB of audio; ~6.6 MB of hash text
# 2**31 - 1 seconds is about 68 years: no chapter starts or runs longer.
MAX_SECONDS = 2**31 - 1
# Largest integer every JSON consumer in VOX (including the web player,
# where numbers are IEEE-754 doubles) represents exactly.
MAX_SAFE_INTEGER = 2**53
MAX_CANONICAL_DEPTH = 100

# Invisible characters that are not already category Cf (format) but can
# still spoof or hide display text: combining grapheme joiner, Hangul
# fillers, Khmer inherent vowels, Mongolian vowel separator, Braille
# blank, Hangul filler, halfwidth Hangul filler.
_INVISIBLE_DISPLAY_CHARS = frozenset(
    "\u034f\u115f\u1160\u17b4\u17b5\u180e\u2800\u3164\uffa0"
)
# Zero-width joiner/non-joiner are legitimate in Persian, Arabic, Indic
# scripts and emoji sequences, so they are the only Cf characters a
# display field may carry.  Every other format character -- bidi
# embeddings/overrides/isolates (U+202A-U+202E, U+2066-U+2069), bidi
# marks, zero-width space, word joiner, BOM, soft hyphen, tag
# characters -- is refused.
_ALLOWED_FORMAT_CHARS = frozenset("\u200c\u200d")

_ISO_DATETIME_RE = re.compile(
    r"\d{4}-\d{2}-\d{2}"
    r"(?:[Tt ]\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?"
    r"(?:[Zz]|[+-]\d{2}:\d{2})?)?"
)


def _canonicalize(obj: Any, depth: int, path: set[int]) -> Any:
    """Return the canonical form of *obj*, or raise ``ValueError``.

    Only plain JSON values survive: dicts with string keys, lists,
    strings, finite numbers, booleans, and None.  Tuples, sets, bytes,
    non-string keys, and other types are refused rather than silently
    coerced into a colliding spelling (``{1: "a"}`` vs ``{"1": "a"}``,
    ``(1, 2)`` vs ``[1, 2]``).  Strings and keys are NFC-normalized --
    two keys that differ only in normalization form are a collision and
    are refused -- and integral floats become ints, so ``60.0``,
    ``60``, and ``-0.0``/``0`` share one encoding.  Numbers beyond
    2**53 are refused: no consumer could read them back exactly.
    Nesting depth is capped and reference cycles are refused, both as
    ``ValueError``, never a recursion crash.
    """
    if obj is None or isinstance(obj, bool):
        return obj
    if isinstance(obj, int):
        if abs(obj) > MAX_SAFE_INTEGER:
            raise ValueError(
                "canonical JSON numbers must not exceed 2**53 in magnitude"
            )
        return obj
    if isinstance(obj, float):
        if not math.isfinite(obj):
            raise ValueError("canonical JSON numbers must be finite")
        if abs(obj) > MAX_SAFE_INTEGER:
            raise ValueError(
                "canonical JSON numbers must not exceed 2**53 in magnitude"
            )
        if obj.is_integer():
            return int(obj)  # also folds -0.0 to 0
        return obj
    if isinstance(obj, str):
        if any(0xD800 <= ord(char) <= 0xDFFF for char in obj):
            raise ValueError("canonical JSON strings must not contain surrogates")
        return unicodedata.normalize("NFC", obj)
    if isinstance(obj, (list, dict)):
        if depth >= MAX_CANONICAL_DEPTH:
            raise ValueError("canonical JSON is nested too deeply")
        marker = id(obj)
        if marker in path:
            raise ValueError("canonical JSON must not contain reference cycles")
        path.add(marker)
        try:
            if isinstance(obj, list):
                return [_canonicalize(item, depth + 1, path) for item in obj]
            canonical: dict[str, Any] = {}
            for key, value in obj.items():
                if not isinstance(key, str):
                    raise ValueError("canonical JSON object keys must be strings")
                canonical_key = _canonicalize(key, depth + 1, path)
                if canonical_key in canonical:
                    raise ValueError(
                        "canonical JSON object keys collide after "
                        "Unicode normalization"
                    )
                canonical[canonical_key] = _canonicalize(value, depth + 1, path)
            return canonical
        finally:
            path.discard(marker)
    raise ValueError(
        f"canonical JSON cannot encode {type(obj).__name__}; "
        "only objects, lists, strings, finite numbers, booleans, "
        "and null are allowed"
    )


def canonical_json(obj: Any) -> bytes:
    """Return the canonical JSON encoding of *obj* as UTF-8 bytes.

    Keys are sorted, separators are minimal, and non-ASCII text is kept
    as-is (not escaped), so the same object always produces the same
    bytes on every machine. This is the byte string that gets hashed
    and signed elsewhere in VOX.  The input is first canonicalized (see
    :func:`_canonicalize`): NFC-normalized strings, integral floats as
    ints, and strict rejection of NaN/Infinity, non-string keys,
    tuples and other non-JSON types, cycles, and excessive nesting --
    every refusal is a ``ValueError``.
    """
    return json.dumps(
        _canonicalize(obj, 0, set()),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    """Return the SHA-256 hash of *data* as 64 lowercase hex characters."""
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise TypeError("sha256_hex expects bytes")
    return hashlib.sha256(bytes(data)).hexdigest()


def is_hash(value: Any) -> bool:
    """Return True when *value* is a SHA-256 hash: 64 lowercase hex chars."""
    return isinstance(value, str) and _HASH_RE.fullmatch(value) is not None


def _is_number(value: Any) -> bool:
    """True for int/float but not bool (bool is a subclass of int)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _require_display_string(
    value: Any,
    name: str,
    max_chars: int,
    *,
    allow_empty: bool = False,
    allow_newlines: bool = False,
) -> str:
    """Validate a human-displayed string; return it unchanged.

    Spelling is preserved in the object and its dict form; identity
    unification (NFC, int/float) happens in :func:`canonical_json`,
    the single canonicalizer every hash/signature must go through.

    Rejects non-strings, empty/whitespace-only values (unless allowed),
    overlong values, and characters that can spoof what a listener
    sees: control characters (including ESC and NUL; newline/tab only
    where *allow_newlines*, i.e. free-text descriptions), surrogates,
    line/paragraph separators, bidi and other format characters, and
    known invisible filler characters.
    """
    if not isinstance(value, str):
        raise ValueError(f"{name} must be a string")
    if not allow_empty and not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    if len(value) > max_chars:
        raise ValueError(f"{name} must be at most {max_chars} characters")
    for char in value:
        if allow_newlines and char in "\n\t":
            continue
        category = unicodedata.category(char)
        if (
            category in ("Cc", "Cs", "Zl", "Zp")
            or (category == "Cf" and char not in _ALLOWED_FORMAT_CHARS)
            or char in _INVISIBLE_DISPLAY_CHARS
        ):
            raise ValueError(
                f"{name} must not contain control, bidi, or invisible "
                f"characters (found U+{ord(char):04X})"
            )
    return value


def _require_iso_datetime_or_empty(value: Any, name: str) -> str:
    """Validate an optional ISO 8601 date/datetime string.

    Empty means "not recorded" and stays allowed (the defaults use it);
    anything present must be a real calendar date/time such as
    ``2026-12-16T18:00:00-03:00`` or ``2026-12-16T00:00:00Z``, so
    freshness and rollback checks by listeners are always possible.
    """
    if not isinstance(value, str):
        raise ValueError(f"{name} must be a string")
    if value == "":
        return value
    if _ISO_DATETIME_RE.fullmatch(value) is None:
        raise ValueError(f"{name} must be an ISO 8601 date/time or empty")
    candidate = value.replace("t", "T").replace("z", "Z")
    if candidate.endswith("Z"):
        candidate = candidate[:-1] + "+00:00"
    try:
        datetime.fromisoformat(candidate)
    except (ValueError, OverflowError):
        raise ValueError(
            f"{name} must be a real ISO 8601 date/time or empty"
        ) from None
    return value


def _require_seconds(value: Any, name: str, *, allow_zero: bool) -> None:
    """Validate a start/duration in seconds, bounded and finite.

    Ints are range-checked as ints first: ``math.isfinite(10**400)``
    raises ``OverflowError``, and invalid input must raise
    ``ValueError`` instead, never an unrelated crash.
    """
    if not _is_number(value):
        raise ValueError(f"{name} must be a number")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    if value < 0 or (value == 0 and not allow_zero):
        if allow_zero:
            raise ValueError(f"{name} must not be negative")
        raise ValueError(f"{name} must be greater than zero")
    if value > MAX_SECONDS:
        raise ValueError(f"{name} must be at most {MAX_SECONDS} seconds")


def _check_exact_fields(data: Any, expected: frozenset, what: str) -> dict:
    """Reject non-dicts and dicts with missing or unknown fields."""
    if not isinstance(data, dict):
        raise ValueError(f"{what} must be an object, got {type(data).__name__}")
    keys = set(data)
    missing = sorted(expected - keys)
    # Unknown keys may be of mixed, unorderable types; sort by repr.
    unknown = sorted((keys - expected), key=repr)
    if missing:
        raise ValueError(f"{what} is missing field(s): {', '.join(missing)}")
    if unknown:
        raise ValueError(
            f"{what} has unknown field(s): "
            f"{', '.join(repr(key) for key in unknown)}"
        )
    return data


@dataclass
class Chapter:
    """One chapter of an audio work, replicated as verifiable chunks.

    ``start_seconds`` is where the chapter begins in the whole work and
    ``duration_seconds`` is how long it plays. ``chunk_hashes`` lists, in
    order, the SHA-256 hashes of the audio chunks that make up the
    chapter; ``size_bytes`` is the chapter's total audio size, so a
    listener on a cheap phone knows the download cost before starting.
    ``transcript_hash``, when present, identifies the chapter's
    searchable transcript the same way chunks identify audio.  A chapter
    always carries at least one chunk and a positive size: a chapter
    promising playing time but no verifiable chunks could never be
    checked, and a size of zero would lie about the download cost.
    """

    id: str
    title: str
    start_seconds: float
    duration_seconds: float
    chunk_hashes: list[str]
    size_bytes: int
    language: str = "pt-BR"
    transcript_hash: Optional[str] = None

    def __post_init__(self) -> None:
        # Copy the list so later mutation of the caller's list cannot
        # silently change this chapter (and therefore the work id).
        if isinstance(self.chunk_hashes, (list, tuple)):
            self.chunk_hashes = list(self.chunk_hashes)

    def validate(self) -> None:
        """Raise ``ValueError`` if this chapter is not well-formed."""
        _require_display_string(
            self.id, "chapter id", MAX_CHAPTER_ID_CHARS
        )
        _require_display_string(
            self.title, "chapter title", MAX_TITLE_CHARS
        )
        _require_display_string(
            self.language, "chapter language", MAX_LANGUAGE_CHARS
        )

        _require_seconds(
            self.start_seconds, "chapter start_seconds", allow_zero=True
        )
        _require_seconds(
            self.duration_seconds, "chapter duration_seconds", allow_zero=False
        )
        if self.start_seconds + self.duration_seconds > MAX_SECONDS:
            raise ValueError(
                f"chapter must end within {MAX_SECONDS} seconds of the start"
            )

        if not isinstance(self.chunk_hashes, (list, tuple)):
            raise ValueError("chapter chunk_hashes must be a list of hashes")
        if len(self.chunk_hashes) == 0:
            raise ValueError("a chapter must carry at least one chunk")
        if len(self.chunk_hashes) > MAX_CHUNKS_PER_CHAPTER:
            raise ValueError(
                f"a chapter must carry at most {MAX_CHUNKS_PER_CHAPTER} chunks"
            )
        for chunk_hash in self.chunk_hashes:
            if not is_hash(chunk_hash):
                raise ValueError(
                    "every chunk hash must be 64 lowercase hex characters"
                )

        if isinstance(self.size_bytes, bool) or not isinstance(
            self.size_bytes, int
        ):
            raise ValueError("chapter size_bytes must be a whole number")
        if self.size_bytes < 1:
            raise ValueError("chapter size_bytes must be greater than zero")
        if self.size_bytes > MAX_SAFE_INTEGER:
            raise ValueError(
                f"chapter size_bytes must be at most {MAX_SAFE_INTEGER}"
            )

        if self.transcript_hash is not None and not is_hash(
            self.transcript_hash
        ):
            raise ValueError(
                "chapter transcript_hash must be 64 lowercase hex characters"
            )

    def to_dict(self) -> dict:
        """Return this chapter as a plain dict, ready for canonical JSON.

        Validates first: a chapter ``validate`` rejects has no dict
        form that could be hashed into an identity.
        """
        self.validate()
        return {
            "id": self.id,
            "title": self.title,
            "start_seconds": self.start_seconds,
            "duration_seconds": self.duration_seconds,
            "chunk_hashes": list(self.chunk_hashes),
            "size_bytes": self.size_bytes,
            "language": self.language,
            "transcript_hash": self.transcript_hash,
        }

    @classmethod
    def from_dict(cls, data: Any) -> "Chapter":
        """Build a chapter from a dict, rejecting anything malformed.

        Strict on purpose: unknown fields, missing fields, and
        wrong-typed fields (including ``True``/``False`` where a number
        belongs) all raise ``ValueError``. A manifest arriving from
        another node is untrusted input until it passes this check and
        its hash matches the work id that was asked for.
        """
        _check_exact_fields(data, _CHAPTER_FIELDS, "chapter")

        for name in ("id", "title", "language"):
            if not isinstance(data[name], str):
                raise ValueError(f"chapter {name} must be a string")
        for name in ("start_seconds", "duration_seconds"):
            if not _is_number(data[name]):
                raise ValueError(f"chapter {name} must be a number")
        if not isinstance(data["chunk_hashes"], list):
            raise ValueError("chapter chunk_hashes must be a list of hashes")
        if len(data["chunk_hashes"]) > MAX_CHUNKS_PER_CHAPTER:
            raise ValueError(
                f"a chapter must carry at most {MAX_CHUNKS_PER_CHAPTER} chunks"
            )
        for chunk_hash in data["chunk_hashes"]:
            if not isinstance(chunk_hash, str):
                raise ValueError("every chunk hash must be a string")
        if isinstance(data["size_bytes"], bool) or not isinstance(
            data["size_bytes"], int
        ):
            raise ValueError("chapter size_bytes must be a whole number")
        if data["transcript_hash"] is not None and not isinstance(
            data["transcript_hash"], str
        ):
            raise ValueError("chapter transcript_hash must be a string or null")

        chapter = cls(
            id=data["id"],
            title=data["title"],
            start_seconds=data["start_seconds"],
            duration_seconds=data["duration_seconds"],
            chunk_hashes=list(data["chunk_hashes"]),
            size_bytes=data["size_bytes"],
            language=data["language"],
            transcript_hash=data["transcript_hash"],
        )
        chapter.validate()
        return chapter


@dataclass
class WorkManifest:
    """The manifest of one audio work: identity, license, and chapters.

    ``license`` is required and must be non-empty: VOX only carries
    public-domain or openly licensed audio, and the license travels with
    the work so every node can see on what terms it may share it.
    ``created_at``, when present, is an ISO 8601 date/time kept for
    display; it is part of the hashed manifest, so it cannot be quietly
    rewritten.  Chapters are ordered by start and must not overlap
    (gaps are allowed); two chapters claiming the same playing time
    would make resume positions and chapter markers ambiguous.
    """

    title: str
    author: str
    language: str
    license: str
    chapters: list[Chapter]
    description: str = ""
    created_at: str = ""

    def __post_init__(self) -> None:
        if isinstance(self.chapters, (list, tuple)):
            self.chapters = list(self.chapters)

    @property
    def work_id(self) -> str:
        """The work's identity: SHA-256 of its canonical JSON manifest.

        Raises ``ValueError`` for a manifest ``validate`` rejects: an
        invalid manifest has no identity to bless.
        """
        return sha256_hex(canonical_json(self.to_dict()))

    @property
    def total_size_bytes(self) -> int:
        """Total audio size of all chapters, in bytes."""
        return sum(chapter.size_bytes for chapter in self.chapters)

    @property
    def total_duration_seconds(self) -> float:
        """Total playing time of all chapters, in seconds."""
        return sum(chapter.duration_seconds for chapter in self.chapters)

    def chapter_by_id(self, chapter_id: str) -> Chapter:
        """Return the chapter with *chapter_id*.

        Raises ``ValueError`` when no chapter has that id.
        """
        for chapter in self.chapters:
            if chapter.id == chapter_id:
                return chapter
        raise ValueError(f"no chapter with id {chapter_id!r} in this work")

    def validate(self) -> None:
        """Raise ``ValueError`` if this manifest is not well-formed."""
        _require_display_string(
            self.title, "work title", MAX_TITLE_CHARS
        )
        _require_display_string(
            self.author, "work author", MAX_AUTHOR_CHARS
        )
        _require_display_string(
            self.language, "work language", MAX_LANGUAGE_CHARS
        )
        _require_display_string(
            self.license, "work license", MAX_LICENSE_CHARS
        )
        _require_display_string(
            self.description,
            "work description",
            MAX_DESCRIPTION_CHARS,
            allow_empty=True,
            allow_newlines=True,
        )
        _require_iso_datetime_or_empty(self.created_at, "work created_at")

        if not isinstance(self.chapters, (list, tuple)):
            raise ValueError("work chapters must be a list of chapters")
        if len(self.chapters) == 0:
            raise ValueError("a work must have at least one chapter")
        if len(self.chapters) > MAX_CHAPTERS:
            raise ValueError(f"a work must have at most {MAX_CHAPTERS} chapters")
        # Bound the total hash list before validating chapter by
        # chapter, so the check itself stays cheap on crafted input.
        total_chunks = sum(
            len(chapter.chunk_hashes)
            for chapter in self.chapters
            if isinstance(chapter, Chapter)
            and isinstance(chapter.chunk_hashes, (list, tuple))
        )
        if total_chunks > MAX_TOTAL_CHUNKS:
            raise ValueError(
                f"a work must carry at most {MAX_TOTAL_CHUNKS} chunks in total"
            )

        seen_ids: set[str] = set()
        previous: Optional[Chapter] = None
        for chapter in self.chapters:
            if not isinstance(chapter, Chapter):
                raise ValueError("every chapter must be a Chapter")
            chapter.validate()
            if chapter.id in seen_ids:
                raise ValueError(f"duplicate chapter id: {chapter.id!r}")
            seen_ids.add(chapter.id)
            if previous is not None:
                if chapter.start_seconds < previous.start_seconds:
                    raise ValueError(
                        "chapters must be ordered by non-decreasing "
                        "start_seconds"
                    )
                # A nanosecond of slack absorbs float summation noise
                # (0.1 + 0.2 vs a producer's rounded 0.3) without
                # admitting any real overlap.
                previous_end = previous.start_seconds + previous.duration_seconds
                if chapter.start_seconds < previous_end - 1e-9:
                    raise ValueError("chapters must not overlap")
            previous = chapter

    def to_dict(self) -> dict:
        """Return this manifest as a plain dict, ready for canonical JSON.

        Validates first, like :meth:`Chapter.to_dict`.
        """
        self.validate()
        return {
            "title": self.title,
            "author": self.author,
            "language": self.language,
            "license": self.license,
            "chapters": [chapter.to_dict() for chapter in self.chapters],
            "description": self.description,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: Any) -> "WorkManifest":
        """Build a manifest from a dict, rejecting anything malformed.

        Strict on purpose, like :meth:`Chapter.from_dict`: the dict must
        carry exactly the manifest fields, with the right types, and the
        result must pass :meth:`validate`.
        """
        _check_exact_fields(data, _WORK_FIELDS, "work manifest")

        for name in (
            "title",
            "author",
            "language",
            "license",
            "description",
            "created_at",
        ):
            if not isinstance(data[name], str):
                raise ValueError(f"work {name} must be a string")
        if not isinstance(data["chapters"], list):
            raise ValueError("work chapters must be a list of chapters")
        if len(data["chapters"]) > MAX_CHAPTERS:
            raise ValueError(f"a work must have at most {MAX_CHAPTERS} chapters")

        manifest = cls(
            title=data["title"],
            author=data["author"],
            language=data["language"],
            license=data["license"],
            chapters=[Chapter.from_dict(item) for item in data["chapters"]],
            description=data["description"],
            created_at=data["created_at"],
        )
        manifest.validate()
        return manifest
