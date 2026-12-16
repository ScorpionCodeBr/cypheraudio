"""Signed catalog and curator collections for CypherAudio (VOX).

A curator publishes a :class:`SignedCatalog`: a list of works (identified
by hash, never by location), grouped into collections, signed with the
curator's Ed25519 key. Anyone can verify the catalog offline; no account
and no server are involved. The catalog carries metadata only -- audio
itself replicates per chapter through volunteer nodes.

The signature covers the canonical JSON of :meth:`SignedCatalog.payload_dict`
(everything except the signature itself), so changing any entry, the
curator name, a collection, or the issue date breaks verification.

Adversarial hardening (slice 17): a catalog is untrusted input until
validated and verified, so validation is bounded and strict.  Display
fields reject control/bidi/invisible characters that could spoof a
curator or title; the curator public key must be a real prime-order
Ed25519 point and a present signature must be well-formed (format,
``S`` below the group order, ``R`` in the prime-order subgroup) at
validation time, not only at verification; ``issued_at`` must be a
real ISO 8601 date so freshness/rollback checks are possible;
collection names must be unique after case/accent folding, so a spoof
collection cannot shadow a real one; counts and magnitudes are capped
at cheap-phone sizes; ``payload_dict`` validates before anything is
signed over it; and ``sign`` refuses a private key that does not match
the catalog's public key instead of silently emitting a catalog that
can never verify.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from .manifest import (
    MAX_AUTHOR_CHARS,
    MAX_CHAPTERS,
    MAX_DESCRIPTION_CHARS,
    MAX_LANGUAGE_CHARS,
    MAX_LICENSE_CHARS,
    MAX_SAFE_INTEGER,
    MAX_TITLE_CHARS,
    _require_display_string,
    _require_iso_datetime_or_empty,
    canonical_json,
)
from .signing import public_from_private as _public_from_private
from .signing import sign as _sign_message
from .signing import validate_public_key as _validate_public_key
from .signing import validate_signature as _validate_signature
from .signing import verify as _verify_message

_HEX64 = re.compile(r"^[0-9a-fA-F]{64}$")

# Bounds, in the same spirit as manifest.py: generous for a real
# curator (the low-end budget tests use a 1,000-entry catalog), far
# below crafted-input sizes (20,000 entries, 100k-character names,
# chapter counts of 10**30).  Length caps are checked before iterating.
MAX_CURATOR_NAME_CHARS = 256
MAX_COLLECTION_NAME_CHARS = 256
MAX_ENTRIES = 10_000
MAX_COLLECTIONS = 1_000
MAX_COLLECTION_WORK_IDS = MAX_ENTRIES
MAX_TOTAL_COLLECTION_REFS = 100_000


def _require_hash(value, field_name: str) -> str:
    if not isinstance(value, str) or not _HEX64.match(value):
        raise ValueError(f"{field_name} must be 64 hexadecimal characters")
    return value.lower()


def _require_int(value, field_name: str, *, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field_name} must be an integer")
    if value < minimum:
        raise ValueError(f"{field_name} must be at least {minimum}")
    if value > maximum:
        raise ValueError(f"{field_name} must be at most {maximum}")
    return value


def _strict_keys(data, expected: set, what: str) -> None:
    if not isinstance(data, dict):
        raise ValueError(f"{what} must be an object")
    keys = set(data)
    if keys != expected:
        missing = sorted(expected - keys)
        # Unexpected keys may be of mixed, unorderable types.
        extra = sorted((keys - expected), key=repr)
        parts = []
        if missing:
            parts.append(f"missing keys: {', '.join(missing)}")
        if extra:
            parts.append(
                f"unexpected keys: {', '.join(repr(key) for key in extra)}"
            )
        raise ValueError(f"{what} has wrong keys ({'; '.join(parts)})")


def _fold(text: str) -> str:
    """Casefold and strip accents, so "coracao" matches "Coração"."""
    decomposed = unicodedata.normalize("NFKD", text)
    without_marks = "".join(
        ch for ch in decomposed if not unicodedata.combining(ch)
    )
    return without_marks.casefold()


def _fold_name(text: str) -> str:
    """Fold a collection name for uniqueness: case/accent-insensitive,
    with whitespace runs collapsed, so "Clássicos", "classicos", and
    " Classicos " are one name, not three look-alikes."""
    return " ".join(_fold(text).split())


@dataclass
class CatalogEntry:
    """One work in a catalog. ``work_id`` and ``manifest_hash`` are
    SHA-256 hex digests; the entry points at content, not at a server."""

    work_id: str
    title: str
    author: str
    language: str
    license: str
    total_size_bytes: int
    chapter_count: int
    manifest_hash: str

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        self.work_id = _require_hash(self.work_id, "work_id")
        _require_display_string(self.title, "title", MAX_TITLE_CHARS)
        _require_display_string(
            self.author, "author", MAX_AUTHOR_CHARS
        )
        _require_display_string(
            self.language, "language", MAX_LANGUAGE_CHARS
        )
        _require_display_string(
            self.license, "license", MAX_LICENSE_CHARS
        )
        _require_int(
            self.total_size_bytes,
            "total_size_bytes",
            minimum=0,
            maximum=MAX_SAFE_INTEGER,
        )
        _require_int(
            self.chapter_count,
            "chapter_count",
            minimum=1,
            maximum=MAX_CHAPTERS,
        )
        self.manifest_hash = _require_hash(self.manifest_hash, "manifest_hash")

    def to_dict(self) -> dict:
        self.validate()
        return {
            "work_id": self.work_id,
            "title": self.title,
            "author": self.author,
            "language": self.language,
            "license": self.license,
            "total_size_bytes": self.total_size_bytes,
            "chapter_count": self.chapter_count,
            "manifest_hash": self.manifest_hash,
        }

    @classmethod
    def from_dict(cls, data) -> "CatalogEntry":
        _strict_keys(
            data,
            {
                "work_id",
                "title",
                "author",
                "language",
                "license",
                "total_size_bytes",
                "chapter_count",
                "manifest_hash",
            },
            "catalog entry",
        )
        return cls(
            work_id=data["work_id"],
            title=data["title"],
            author=data["author"],
            language=data["language"],
            license=data["license"],
            total_size_bytes=data["total_size_bytes"],
            chapter_count=data["chapter_count"],
            manifest_hash=data["manifest_hash"],
        )


@dataclass
class Collection:
    """A curator's named grouping of works already in the catalog."""

    name: str
    description: str
    work_ids: list[str]

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        _require_display_string(
            self.name, "collection name", MAX_COLLECTION_NAME_CHARS
        )
        _require_display_string(
            self.description,
            "collection description",
            MAX_DESCRIPTION_CHARS,
            allow_empty=True,
            allow_newlines=True,
        )
        if not isinstance(self.work_ids, list):
            raise ValueError("collection work_ids must be a list")
        if len(self.work_ids) > MAX_COLLECTION_WORK_IDS:
            raise ValueError(
                f"a collection must reference at most "
                f"{MAX_COLLECTION_WORK_IDS} works"
            )
        normalized = [_require_hash(w, "collection work_id") for w in self.work_ids]
        if len(set(normalized)) != len(normalized):
            raise ValueError("collection work_ids must not contain duplicates")
        self.work_ids = normalized

    def to_dict(self) -> dict:
        self.validate()
        return {
            "name": self.name,
            "description": self.description,
            "work_ids": list(self.work_ids),
        }

    @classmethod
    def from_dict(cls, data) -> "Collection":
        _strict_keys(data, {"name", "description", "work_ids"}, "collection")
        return cls(
            name=data["name"],
            description=data["description"],
            work_ids=data["work_ids"],
        )


@dataclass
class SignedCatalog:
    """A curator-signed catalog. ``public_key`` and ``signature`` are hex
    strings; an empty ``signature`` means the catalog is unsigned.  A
    non-empty signature and the public key must be well-formed Ed25519
    values (see :mod:`cypheraudio.signing`) or validation refuses the
    catalog outright."""

    curator_name: str
    public_key: str
    entries: list[CatalogEntry]
    collections: list[Collection] = field(default_factory=list)
    issued_at: str = ""
    signature: str = ""

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        _require_display_string(
            self.curator_name, "curator_name", MAX_CURATOR_NAME_CHARS
        )
        # Normalizes to lowercase; raises for malformed/small-order keys.
        self.public_key = _validate_public_key(self.public_key)
        _require_iso_datetime_or_empty(self.issued_at, "issued_at")
        if not isinstance(self.signature, str):
            raise ValueError("signature must be a string")
        if self.signature:
            # Well-formedness only; verify() decides authenticity.
            self.signature = _validate_signature(self.signature)
        if not isinstance(self.entries, list):
            raise ValueError("entries must be a list")
        if not isinstance(self.collections, list):
            raise ValueError("collections must be a list")
        if len(self.entries) > MAX_ENTRIES:
            raise ValueError(f"a catalog must have at most {MAX_ENTRIES} entries")
        if len(self.collections) > MAX_COLLECTIONS:
            raise ValueError(
                f"a catalog must have at most {MAX_COLLECTIONS} collections"
            )
        total_refs = sum(
            len(collection.work_ids)
            for collection in self.collections
            if isinstance(collection, Collection)
            and isinstance(collection.work_ids, list)
        )
        if total_refs > MAX_TOTAL_COLLECTION_REFS:
            raise ValueError(
                "collections must reference at most "
                f"{MAX_TOTAL_COLLECTION_REFS} works in total"
            )
        for entry in self.entries:
            if not isinstance(entry, CatalogEntry):
                raise ValueError("entries must contain CatalogEntry objects")
            entry.validate()
        seen: set = set()
        for entry in self.entries:
            if entry.work_id in seen:
                raise ValueError(f"duplicate work_id in catalog: {entry.work_id}")
            seen.add(entry.work_id)
        seen_names: set = set()
        for collection in self.collections:
            if not isinstance(collection, Collection):
                raise ValueError("collections must contain Collection objects")
            collection.validate()
            folded = _fold_name(collection.name)
            if folded in seen_names:
                raise ValueError(
                    f"duplicate collection name: {collection.name!r}"
                )
            seen_names.add(folded)
            for work_id in collection.work_ids:
                if work_id not in seen:
                    raise ValueError(
                        "collection "
                        f"{collection.name!r} references unknown work_id: {work_id}"
                    )

    def payload_dict(self) -> dict:
        """Everything the signature covers: all fields but ``signature``.

        Validates first: nothing is signed (or verified) over a payload
        the catalog itself would reject.
        """
        self.validate()
        return {
            "curator_name": self.curator_name,
            "public_key": self.public_key,
            "entries": [entry.to_dict() for entry in self.entries],
            "collections": [c.to_dict() for c in self.collections],
            "issued_at": self.issued_at,
        }

    def sign(self, private_hex: str) -> str:
        """Sign the catalog with the curator's private key (hex).

        Sets ``self.signature`` and returns it as a hex string.  Raises
        ``ValueError`` -- leaving any existing signature untouched --
        when the catalog is invalid, the private key is malformed, or
        the private key does not match the catalog's ``public_key``
        (signing anyway could only produce a catalog that never
        verifies, a curator-confusion trap).
        """
        payload = self.payload_dict()  # validates before signing surface
        derived_public = _public_from_private(private_hex)
        if derived_public != self.public_key:
            raise ValueError(
                "private key does not match this catalog's public_key; "
                "refusing to sign"
            )
        signature = _sign_message(private_hex, canonical_json(payload))
        self.signature = _validate_signature(signature)
        return self.signature

    def verify(self) -> bool:
        """True only if the catalog is well-formed and the signature
        matches the current payload under ``public_key``."""
        if not isinstance(self.signature, str) or not self.signature:
            return False
        try:
            payload = canonical_json(self.payload_dict())
        except (ValueError, TypeError):
            return False
        try:
            return bool(
                _verify_message(self.public_key, payload, self.signature)
            )
        except Exception:
            return False

    def to_dict(self) -> dict:
        data = self.payload_dict()  # validates
        data["signature"] = self.signature
        return data

    @classmethod
    def from_dict(cls, data) -> "SignedCatalog":
        _strict_keys(
            data,
            {
                "curator_name",
                "public_key",
                "entries",
                "collections",
                "issued_at",
                "signature",
            },
            "signed catalog",
        )
        if not isinstance(data["entries"], list):
            raise ValueError("entries must be a list")
        if not isinstance(data["collections"], list):
            raise ValueError("collections must be a list")
        if len(data["entries"]) > MAX_ENTRIES:
            raise ValueError(f"a catalog must have at most {MAX_ENTRIES} entries")
        if len(data["collections"]) > MAX_COLLECTIONS:
            raise ValueError(
                f"a catalog must have at most {MAX_COLLECTIONS} collections"
            )
        return cls(
            curator_name=data["curator_name"],
            public_key=data["public_key"],
            entries=[CatalogEntry.from_dict(e) for e in data["entries"]],
            collections=[Collection.from_dict(c) for c in data["collections"]],
            issued_at=data["issued_at"],
            signature=data["signature"],
        )

    def search(self, query: str) -> list[CatalogEntry]:
        """Accent- and case-insensitive substring search over title and
        author, in catalog order. An empty query returns every entry."""
        if not isinstance(query, str):
            raise ValueError("query must be a string")
        needle = _fold(query.strip())
        if not needle:
            return list(self.entries)
        results = []
        for entry in self.entries:
            haystacks = (
                _fold(entry.title),
                _fold(entry.author),
                _fold(f"{entry.title} {entry.author}"),
            )
            if any(needle in haystack for haystack in haystacks):
                results.append(entry)
        return results

    def entry_by_work_id(self, work_id: str) -> CatalogEntry | None:
        """The entry for ``work_id``, or None if the catalog lacks it."""
        wanted = _require_hash(work_id, "work_id")
        for entry in self.entries:
            if entry.work_id == wanted:
                return entry
        return None
