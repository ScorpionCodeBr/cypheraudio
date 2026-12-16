"""Signed catalog and curator collections for CypherAudio (VOX).

A curator publishes a :class:`SignedCatalog`: a list of works (identified
by hash, never by location), grouped into collections, signed with the
curator's Ed25519 key. Anyone can verify the catalog offline; no account
and no server are involved. The catalog carries metadata only -- audio
itself replicates per chapter through volunteer nodes.

The signature covers the canonical JSON of :meth:`SignedCatalog.payload_dict`
(everything except the signature itself), so changing any entry, the
curator name, a collection, or the issue date breaks verification.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field

try:  # Preferred: the shared manifest contract (spec-v1.md).
    from .manifest import canonical_json
except ImportError:  # Manifest front has not landed yet; spec formula.
    def canonical_json(obj) -> bytes:  # type: ignore[no-redef]
        return json.dumps(
            obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")


try:  # Preferred: the shared signing contract (spec-v1.md).
    from .signing import sign as _sign_message
    from .signing import verify as _verify_message
except ImportError:  # Signing front has not landed yet.
    _sign_message = None  # type: ignore[assignment]
    _verify_message = None  # type: ignore[assignment]


_HEX64 = re.compile(r"^[0-9a-fA-F]{64}$")


def _require_str(value, field_name: str, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be a string")
    if not allow_empty and not value.strip():
        raise ValueError(f"{field_name} must not be empty")
    return value


def _require_hash(value, field_name: str) -> str:
    if not isinstance(value, str) or not _HEX64.match(value):
        raise ValueError(f"{field_name} must be 64 hexadecimal characters")
    return value.lower()


def _require_int(value, field_name: str, *, minimum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field_name} must be an integer")
    if value < minimum:
        raise ValueError(f"{field_name} must be at least {minimum}")
    return value


def _strict_keys(data, expected: set, what: str) -> None:
    if not isinstance(data, dict):
        raise ValueError(f"{what} must be an object")
    keys = set(data)
    if keys != expected:
        missing = sorted(expected - keys)
        extra = sorted(keys - expected)
        parts = []
        if missing:
            parts.append(f"missing keys: {', '.join(missing)}")
        if extra:
            parts.append(f"unexpected keys: {', '.join(extra)}")
        raise ValueError(f"{what} has wrong keys ({'; '.join(parts)})")


def _fold(text: str) -> str:
    """Casefold and strip accents, so "coracao" matches "Coração"."""
    decomposed = unicodedata.normalize("NFKD", text)
    without_marks = "".join(
        ch for ch in decomposed if not unicodedata.combining(ch)
    )
    return without_marks.casefold()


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
        _require_str(self.title, "title")
        _require_str(self.author, "author")
        _require_str(self.language, "language")
        _require_str(self.license, "license")
        _require_int(self.total_size_bytes, "total_size_bytes", minimum=0)
        _require_int(self.chapter_count, "chapter_count", minimum=1)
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
        _require_str(self.name, "collection name")
        _require_str(self.description, "collection description", allow_empty=True)
        if not isinstance(self.work_ids, list):
            raise ValueError("collection work_ids must be a list")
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
    strings; an empty ``signature`` means the catalog is unsigned."""

    curator_name: str
    public_key: str
    entries: list[CatalogEntry]
    collections: list[Collection] = field(default_factory=list)
    issued_at: str = ""
    signature: str = ""

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        _require_str(self.curator_name, "curator_name")
        _require_str(self.public_key, "public_key")
        _require_str(self.issued_at, "issued_at", allow_empty=True)
        _require_str(self.signature, "signature", allow_empty=True)
        if not isinstance(self.entries, list):
            raise ValueError("entries must be a list")
        if not isinstance(self.collections, list):
            raise ValueError("collections must be a list")
        for entry in self.entries:
            if not isinstance(entry, CatalogEntry):
                raise ValueError("entries must contain CatalogEntry objects")
            entry.validate()
        seen: set = set()
        for entry in self.entries:
            if entry.work_id in seen:
                raise ValueError(f"duplicate work_id in catalog: {entry.work_id}")
            seen.add(entry.work_id)
        for collection in self.collections:
            if not isinstance(collection, Collection):
                raise ValueError("collections must contain Collection objects")
            collection.validate()
            for work_id in collection.work_ids:
                if work_id not in seen:
                    raise ValueError(
                        "collection "
                        f"{collection.name!r} references unknown work_id: {work_id}"
                    )

    def payload_dict(self) -> dict:
        """Everything the signature covers: all fields but ``signature``."""
        return {
            "curator_name": self.curator_name,
            "public_key": self.public_key,
            "entries": [entry.to_dict() for entry in self.entries],
            "collections": [c.to_dict() for c in self.collections],
            "issued_at": self.issued_at,
        }

    def _payload_bytes(self) -> bytes:
        payload = canonical_json(self.payload_dict())
        if isinstance(payload, str):  # tolerate a str-returning canonical_json
            payload = payload.encode("utf-8")
        return payload

    def sign(self, private_hex: str) -> str:
        """Sign the catalog with the curator's private key (hex).

        Sets ``self.signature`` and returns it as a hex string.
        """
        self.validate()
        _require_str(private_hex, "private_hex")
        if _sign_message is None:
            raise ImportError("cypheraudio.signing is not available yet")
        payload = self._payload_bytes()
        try:
            signature = _sign_message(private_hex, payload)
        except Exception:
            # Tolerate a (message, private_hex) argument order.
            signature = _sign_message(payload, private_hex)  # type: ignore[arg-type]
        if isinstance(signature, (bytes, bytearray)):
            signature = bytes(signature).hex()
        if not isinstance(signature, str) or not signature:
            raise ValueError("signing did not return a signature")
        self.signature = signature
        return self.signature

    def verify(self) -> bool:
        """True only if the catalog is well-formed and the signature
        matches the current payload under ``public_key``."""
        if not isinstance(self.signature, str) or not self.signature:
            return False
        if _verify_message is None:
            raise ImportError("cypheraudio.signing is not available yet")
        try:
            self.validate()
            payload = self._payload_bytes()
        except (ValueError, TypeError):
            return False
        attempts = [(self.public_key, payload, self.signature)]
        try:
            attempts.append(
                (self.public_key, payload, bytes.fromhex(self.signature))
            )
        except ValueError:
            pass  # not hex; the string attempt above decides
        for args in attempts:
            try:
                return bool(_verify_message(*args))
            except Exception:
                continue
        return False

    def to_dict(self) -> dict:
        self.validate()
        data = self.payload_dict()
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
