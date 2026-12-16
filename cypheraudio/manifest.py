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
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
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


def canonical_json(obj: Any) -> bytes:
    """Return the canonical JSON encoding of *obj* as UTF-8 bytes.

    Keys are sorted, separators are minimal, and non-ASCII text is kept
    as-is (not escaped), so the same object always produces the same
    bytes on every machine. This is the byte string that gets hashed
    and signed elsewhere in VOX.
    """
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False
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


def _require_non_empty_string(value: Any, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")


def _check_exact_fields(data: Any, expected: frozenset, what: str) -> dict:
    """Reject non-dicts and dicts with missing or unknown fields."""
    if not isinstance(data, dict):
        raise ValueError(f"{what} must be an object, got {type(data).__name__}")
    keys = set(data)
    missing = sorted(expected - keys)
    unknown = sorted(keys - expected)
    if missing:
        raise ValueError(f"{what} is missing field(s): {', '.join(missing)}")
    if unknown:
        raise ValueError(f"{what} has unknown field(s): {', '.join(unknown)}")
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
    searchable transcript the same way chunks identify audio.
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
        _require_non_empty_string(self.id, "chapter id")
        _require_non_empty_string(self.title, "chapter title")
        _require_non_empty_string(self.language, "chapter language")

        if not _is_number(self.start_seconds) or not math.isfinite(
            self.start_seconds
        ):
            raise ValueError("chapter start_seconds must be a number")
        if self.start_seconds < 0:
            raise ValueError("chapter start_seconds must not be negative")

        if not _is_number(self.duration_seconds) or not math.isfinite(
            self.duration_seconds
        ):
            raise ValueError("chapter duration_seconds must be a number")
        if self.duration_seconds <= 0:
            raise ValueError("chapter duration_seconds must be greater than zero")

        if not isinstance(self.chunk_hashes, (list, tuple)):
            raise ValueError("chapter chunk_hashes must be a list of hashes")
        for chunk_hash in self.chunk_hashes:
            if not is_hash(chunk_hash):
                raise ValueError(
                    "every chunk hash must be 64 lowercase hex characters"
                )

        if isinstance(self.size_bytes, bool) or not isinstance(
            self.size_bytes, int
        ):
            raise ValueError("chapter size_bytes must be a whole number")
        if self.size_bytes < 0:
            raise ValueError("chapter size_bytes must not be negative")

        if self.transcript_hash is not None and not is_hash(
            self.transcript_hash
        ):
            raise ValueError(
                "chapter transcript_hash must be 64 lowercase hex characters"
            )

    def to_dict(self) -> dict:
        """Return this chapter as a plain dict, ready for canonical JSON."""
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
    ``created_at`` is a free-form timestamp string kept for display; it
    is part of the hashed manifest, so it cannot be quietly rewritten.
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
        """The work's identity: SHA-256 of its canonical JSON manifest."""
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
        _require_non_empty_string(self.title, "work title")
        _require_non_empty_string(self.author, "work author")
        _require_non_empty_string(self.language, "work language")
        _require_non_empty_string(self.license, "work license")
        if not isinstance(self.description, str):
            raise ValueError("work description must be a string")
        if not isinstance(self.created_at, str):
            raise ValueError("work created_at must be a string")

        if not isinstance(self.chapters, (list, tuple)):
            raise ValueError("work chapters must be a list of chapters")
        if len(self.chapters) == 0:
            raise ValueError("a work must have at least one chapter")

        seen_ids: set[str] = set()
        previous_start: Optional[float] = None
        for chapter in self.chapters:
            if not isinstance(chapter, Chapter):
                raise ValueError("every chapter must be a Chapter")
            chapter.validate()
            if chapter.id in seen_ids:
                raise ValueError(f"duplicate chapter id: {chapter.id!r}")
            seen_ids.add(chapter.id)
            if (
                previous_start is not None
                and chapter.start_seconds < previous_start
            ):
                raise ValueError(
                    "chapters must be ordered by non-decreasing start_seconds"
                )
            previous_start = chapter.start_seconds

    def to_dict(self) -> dict:
        """Return this manifest as a plain dict, ready for canonical JSON."""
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
