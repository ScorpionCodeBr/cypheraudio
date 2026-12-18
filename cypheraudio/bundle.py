"""Device-to-device bundles for CypherAudio (VOX).

A bundle is a single zip file a person can carry on a memory card or
share phone-to-phone with no server and no account. It contains:

- ``bundle.json`` -- ``{"format": "cypheraudio-bundle/1",
  "created_at": ..., "manifest": {...}, "catalog": {...} | null,
  "chunk_hashes": [...]}``
- ``chunks/<sha256-hex>`` -- one entry per audio chunk, named by the
  SHA-256 hash of its bytes, so every chunk is self-verifying.
- ``transcript/<chapter_id>.vtt`` -- optional WebVTT transcript per
  chapter.

Import is strict because a bundle arrives from another device and is
untrusted input, and export applies the same checks so it never mints
a bundle its own importer would refuse. Both directions verify that
the parts agree with each other, not merely that each part is
well-formed on its own:

- the manifest passes :class:`~cypheraudio.manifest.WorkManifest`
  validation, chapter ids are safe entry names and unique even under
  Unicode normalization and case folding, and every chapter's
  ``size_bytes`` is exactly the sum of the lengths of the chunks it
  references (counted per reference);
- the carried chunks are exactly the chunks the manifest references:
  no missing chunk, and no extra unreferenced (smuggled) chunk;
- a catalog, when present, is a genuinely signed
  :class:`~cypheraudio.catalog.SignedCatalog` whose signature verifies
  and which contains an entry describing this exact manifest (work id,
  manifest hash, title, author, language, license, total size, and
  chapter count all agree);
- every transcript belongs to a chapter of the manifest, that chapter
  declares a ``transcript_hash``, and the transcript bytes hash to it:
  ghost, unbound, and forged transcripts are refused.

The zip container itself is also checked: only stored/deflate regular
file entries, no symlinks or other non-regular entries, no duplicate
names even under NFC/case folding, no unknown entries, no bytes
outside or between the zip structures (prepended/appended junk,
comments), local headers agreeing with the central directory, strict
JSON (no duplicate keys, no NaN/Infinity, bounded nesting), and caps
on entry count, chapter count, chunk references, per-chunk and
per-transcript size, transcript compression ratio, and total declared
size (zip bombs) -- all rejected with ``ValueError``. Nothing is ever
extracted to disk; entries are read into memory with size limits, so
a hostile bundle cannot write files anywhere.

Conventions (see docs/spec-v1.md): Python 3.10+, standard library
only, hashes are SHA-256 hex (64 lowercase hex characters), and
invalid input raises ``ValueError`` with a plain-language message.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import struct
import tempfile
import unicodedata
import zipfile
import zlib
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Union

from .catalog import SignedCatalog
from .manifest import WorkManifest, canonical_json

__all__ = ["export_bundle", "import_bundle", "bundle_info", "BUNDLE_FORMAT",
           "MAX_BUNDLE_TOTAL_BYTES"]

BUNDLE_FORMAT = "cypheraudio-bundle/1"

# The format's size cap, in both directions: the declared entries
# together, and the work itself counted per chunk reference -- one
# chunk repeated a thousand times is a gigabyte chapter in a
# two-kilobyte zip, and used to pass a cap that only totalled the
# entries. Export refuses past it too, so it never mints a bundle
# its own importer would refuse.
MAX_BUNDLE_TOTAL_BYTES = 512_000_000
_DEFAULT_MAX_TOTAL_BYTES = MAX_BUNDLE_TOTAL_BYTES
# bundle.json holds only a manifest and an optional catalog; anything
# larger than this is not a plausible bundle description and is
# rejected before it is read into memory.
_MAX_BUNDLE_JSON_BYTES = 16 * 1024 * 1024
_READ_BLOCK_BYTES = 64 * 1024

# Format caps, sized for a cheap phone and for the chunking the rest
# of VOX uses (256 KiB default chunks, 4 MiB maximum chunk in the node
# store): a 512 MB bundle holds at most ~2,000 default chunks, so
# 4,096 entries leaves room for a transcript per chapter as well.
_MAX_ENTRIES = 4096
_MAX_CHAPTERS = 1024
# Total chunk references across all chapters. A whole 512 MB work at
# the 64 KiB demo chunk size needs ~8,000; 16,384 also bounds manifest
# amplification (one tiny chunk repeated to claim a huge chapter).
_MAX_CHUNK_REFERENCES = 16384
_MAX_CHUNK_BYTES = 4 * 1024 * 1024
# A chapter transcript is text: an hour of speech is ~55 KB of WebVTT,
# so 4 MiB is days of audio. The ratio cap only applies to transcripts
# (audio chunks may legitimately be near-silence and compress hugely);
# real text deflates well under 100:1.
_MAX_TRANSCRIPT_BYTES = 4 * 1024 * 1024
_TRANSCRIPT_RATIO_MIN_BYTES = 64 * 1024
_MAX_TRANSCRIPT_RATIO = 100

_HASH_RE = re.compile(r"[0-9a-f]{64}")
_CHUNK_ENTRY_RE = re.compile(r"chunks/([0-9a-f]{64})")
_TRANSCRIPT_ENTRY_RE = re.compile(r"transcript/([^/]+)\.vtt")
_DRIVE_RE = re.compile(r"[A-Za-z]:")

_BUNDLE_FIELDS = frozenset(
    {"format", "created_at", "manifest", "catalog", "chunk_hashes"}
)

_ALLOWED_COMPRESSION = frozenset({zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED})


def _is_hash(value: Any) -> bool:
    return isinstance(value, str) and _HASH_RE.fullmatch(value) is not None


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _fold_name(name: str) -> str:
    """Name identity under NFC normalization and case folding.

    Two entries (or chapter ids) that fold to the same string collide
    on common filesystems even when their bytes differ, so they are
    duplicates for bundle purposes.
    """
    return unicodedata.normalize("NFC", name).casefold()


def _canonical_json(obj: Any) -> bytes:
    # Single identity definition: manifest.canonical_json (NFC, integral
    # floats as ints, strict types). A local dumps would fork work ids.
    return canonical_json(obj)


def _check_transcript_id(chapter_id: Any) -> str:
    """Validate a chapter id used as a transcript entry name."""
    if not isinstance(chapter_id, str) or not chapter_id:
        raise ValueError("transcript chapter id must be a non-empty string")
    if (
        "/" in chapter_id
        or "\\" in chapter_id
        or "\x00" in chapter_id
        or chapter_id.strip(".") == ""
    ):
        raise ValueError(f"unsafe transcript chapter id: {chapter_id!r}")
    if any(ord(char) < 0x20 for char in chapter_id):
        raise ValueError(f"unsafe transcript chapter id: {chapter_id!r}")
    return chapter_id


def _parse_manifest(manifest_dict: Any) -> WorkManifest:
    """Validate *manifest_dict* through the manifest module's own API.

    Bundle-specific rules are added on top: chapter/reference caps
    (checked on the raw dict first, so an amplifying manifest is
    refused before thousands of objects are built), chapter ids safe
    to use as entry names, and ids unique under NFC/case folding. The
    dict must also be exactly the canonical form of the manifest, so
    what is hashed and signed is what was carried.
    """
    if isinstance(manifest_dict, dict):
        chapters = manifest_dict.get("chapters")
        if isinstance(chapters, list):
            if len(chapters) > _MAX_CHAPTERS:
                raise ValueError(
                    f"manifest has more than {_MAX_CHAPTERS} chapters"
                )
            references = 0
            for chapter in chapters:
                if isinstance(chapter, dict) and isinstance(
                    chapter.get("chunk_hashes"), list
                ):
                    references += len(chapter["chunk_hashes"])
                    if references > _MAX_CHUNK_REFERENCES:
                        raise ValueError(
                            "manifest references more than "
                            f"{_MAX_CHUNK_REFERENCES} chunks in total"
                        )
    try:
        manifest = WorkManifest.from_dict(manifest_dict)
    except ValueError:
        raise
    except (TypeError, OverflowError, RecursionError) as exc:
        raise ValueError(f"manifest is not valid: {exc}") from exc
    try:
        carried = _canonical_json(manifest_dict)
        canonical = _canonical_json(manifest.to_dict())
    except (TypeError, ValueError, UnicodeEncodeError, RecursionError) as exc:
        raise ValueError(f"manifest is not valid JSON data: {exc}") from exc
    if carried != canonical:
        raise ValueError("manifest is not in canonical form")
    if len(manifest.chapters) > _MAX_CHAPTERS:
        raise ValueError(f"manifest has more than {_MAX_CHAPTERS} chapters")
    references = sum(len(chapter.chunk_hashes) for chapter in manifest.chapters)
    if references > _MAX_CHUNK_REFERENCES:
        raise ValueError(
            f"manifest references more than {_MAX_CHUNK_REFERENCES} chunks "
            "in total"
        )
    folded: set[str] = set()
    for chapter in manifest.chapters:
        _check_transcript_id(chapter.id)
        key = _fold_name(chapter.id)
        if key in folded:
            raise ValueError(
                "chapter ids collide under normalization/case folding: "
                f"{chapter.id!r}"
            )
        folded.add(key)
    return manifest


def _verify_catalog(catalog_dict: Any, manifest: WorkManifest) -> None:
    """Verify a carried catalog against the bundled manifest.

    ``None`` (no catalog) is fine. Anything else must be a signed
    catalog in canonical form whose signature verifies under its own
    public key, and it must contain an entry describing this exact
    work: a valid signature for a *different* work does not bless this
    bundle, and an entry naming this work while disagreeing with the
    manifest on title, license, size, or chapter count is refused.
    Other entries (the curator's other works) are allowed.
    """
    if catalog_dict is None:
        return
    if not isinstance(catalog_dict, dict):
        raise ValueError("catalog must be an object or null")
    try:
        catalog = SignedCatalog.from_dict(catalog_dict)
    except ValueError:
        raise
    except (TypeError, OverflowError, RecursionError) as exc:
        raise ValueError(f"catalog is not valid: {exc}") from exc
    try:
        carried = _canonical_json(catalog_dict)
        canonical = _canonical_json(catalog.to_dict())
    except (TypeError, ValueError, UnicodeEncodeError, RecursionError) as exc:
        raise ValueError(f"catalog is not valid JSON data: {exc}") from exc
    if carried != canonical:
        raise ValueError("catalog is not in canonical form")
    if not catalog.signature:
        raise ValueError("catalog is unsigned")
    try:
        verified = catalog.verify()
    except Exception as exc:  # a verifier error is a refusal, not a pass
        raise ValueError(f"catalog signature cannot be verified: {exc}") from exc
    if verified is not True:
        raise ValueError("catalog signature does not verify")
    entry = catalog.entry_by_work_id(manifest.work_id)
    if entry is None:
        raise ValueError(
            "catalog has no entry for the bundled work; it does not "
            "describe this bundle"
        )
    disagreements = []
    if entry.manifest_hash != manifest.work_id:
        disagreements.append("manifest_hash")
    if entry.title != manifest.title:
        disagreements.append("title")
    if entry.author != manifest.author:
        disagreements.append("author")
    if entry.language != manifest.language:
        disagreements.append("language")
    if entry.license != manifest.license:
        disagreements.append("license")
    if entry.total_size_bytes != manifest.total_size_bytes:
        disagreements.append("total_size_bytes")
    if entry.chapter_count != len(manifest.chapters):
        disagreements.append("chapter_count")
    if disagreements:
        raise ValueError(
            "catalog entry disagrees with the bundled manifest on: "
            + ", ".join(disagreements)
        )


def _check_size_truth(
    manifest: WorkManifest, chunk_sizes: dict[str, int]
) -> None:
    """Every chapter's size_bytes must equal its chunks' true lengths."""
    for chapter in manifest.chapters:
        actual = sum(chunk_sizes[chunk_hash] for chunk_hash in chapter.chunk_hashes)
        if actual != chapter.size_bytes:
            raise ValueError(
                f"chapter {chapter.id!r} declares {chapter.size_bytes} "
                f"bytes but its chunks add up to {actual}; refusing bundle"
            )


def _check_transcript_binding(
    manifest: WorkManifest, transcripts: dict[str, bytes]
) -> None:
    """Transcripts must be bound to a chapter by transcript_hash."""
    chapters = {chapter.id: chapter for chapter in manifest.chapters}
    for chapter_id, raw in transcripts.items():
        chapter = chapters.get(chapter_id)
        if chapter is None:
            raise ValueError(
                f"transcript for unknown chapter {chapter_id!r}; "
                "refusing bundle"
            )
        if chapter.transcript_hash is None:
            raise ValueError(
                f"chapter {chapter_id!r} declares no transcript_hash, "
                "so its transcript is unbound; refusing bundle"
            )
        if _sha256_hex(raw) != chapter.transcript_hash:
            raise ValueError(
                f"transcript for chapter {chapter_id!r} does not match "
                "the manifest transcript_hash; refusing bundle"
            )


def _check_transcript_caps(chapter_id: str, size: int, compressed_size: int) -> None:
    if size > _MAX_TRANSCRIPT_BYTES:
        raise ValueError(
            f"transcript for chapter {chapter_id!r} is larger than the "
            f"{_MAX_TRANSCRIPT_BYTES} byte transcript cap"
        )
    if size > _TRANSCRIPT_RATIO_MIN_BYTES and size > _MAX_TRANSCRIPT_RATIO * max(
        1, compressed_size
    ):
        raise ValueError(
            f"transcript for chapter {chapter_id!r} has an implausible "
            "compression ratio; refusing bundle"
        )


def _summary(path: Union[str, os.PathLike], chunk_count: int) -> dict:
    return {
        "path": str(path),
        "chunks": chunk_count,
        "bytes": os.path.getsize(path),
    }


def export_bundle(
    path: Union[str, os.PathLike],
    manifest_dict: dict,
    chunks: dict[str, bytes],
    catalog_dict: Optional[dict] = None,
    transcripts: Optional[dict[str, str]] = None,
    max_total_bytes: int = _DEFAULT_MAX_TOTAL_BYTES,
) -> dict:
    """Write a bundle zip to *path* and return a summary dict.

    Export applies the same verification as import -- valid manifest,
    chunk bytes hashing to their keys, carried chunks exactly the
    manifest's chunks, truthful chapter sizes, a signed catalog that
    describes this work (when given), and transcripts bound by
    ``transcript_hash`` -- all checked before anything is written, so
    a rejected export leaves no partial file and preserves any
    existing destination. The write itself is atomic (temporary file
    in the same directory, then rename).

    Returns ``{"path": str, "chunks": int, "bytes": int}`` where
    ``bytes`` is the size of the bundle file on disk.
    """
    max_total_bytes = _check_max_total_bytes(max_total_bytes)
    destination = Path(path)
    if destination.is_dir():
        raise ValueError(f"bundle path is a directory: {path}")

    manifest = _parse_manifest(manifest_dict)
    if manifest.total_size_bytes > max_total_bytes:
        raise ValueError(
            f"work of {manifest.total_size_bytes} bytes exceeds the "
            f"cap of {max_total_bytes} bytes for one bundle"
        )
    _verify_catalog(catalog_dict, manifest)
    if not isinstance(chunks, dict):
        raise ValueError("chunks must be a dict of hash to bytes")
    if transcripts is None:
        transcripts = {}
    if not isinstance(transcripts, dict):
        raise ValueError("transcripts must be a dict of chapter id to text")

    # Verify all chunks before writing anything.
    verified: dict[str, bytes] = {}
    for chunk_hash, data in chunks.items():
        if not _is_hash(chunk_hash):
            raise ValueError(
                "every chunk key must be 64 lowercase hex characters"
            )
        if not isinstance(data, (bytes, bytearray, memoryview)):
            raise ValueError(f"chunk {chunk_hash} must be bytes")
        data = bytes(data)
        if len(data) > _MAX_CHUNK_BYTES:
            raise ValueError(
                f"chunk {chunk_hash} is larger than the "
                f"{_MAX_CHUNK_BYTES} byte chunk cap"
            )
        if _sha256_hex(data) != chunk_hash:
            raise ValueError(
                f"chunk bytes do not hash to their key: {chunk_hash}"
            )
        verified[chunk_hash] = data

    referenced = {
        chunk_hash
        for chapter in manifest.chapters
        for chunk_hash in chapter.chunk_hashes
    }
    missing = sorted(referenced - set(verified))
    if missing:
        raise ValueError(
            "manifest chunk(s) missing from chunks: " + ", ".join(missing)
        )
    extra = sorted(set(verified) - referenced)
    if extra:
        raise ValueError(
            "chunk(s) not referenced by the manifest must not be "
            "bundled: " + ", ".join(extra)
        )
    _check_size_truth(
        manifest, {chunk_hash: len(data) for chunk_hash, data in verified.items()}
    )

    transcript_entries: dict[str, bytes] = {}
    for chapter_id, text in transcripts.items():
        _check_transcript_id(chapter_id)
        if not isinstance(text, str):
            raise ValueError(
                f"transcript for chapter {chapter_id!r} must be text"
            )
        try:
            raw = text.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise ValueError(
                f"transcript for chapter {chapter_id!r} is not valid "
                f"UTF-8 text: {exc}"
            ) from exc
        # Judge the ratio by the raw-deflate size the zip will carry,
        # so export never mints a bundle the importer would refuse.
        compressed = len(raw)
        if len(raw) > _TRANSCRIPT_RATIO_MIN_BYTES:
            compressor = zlib.compressobj(
                zlib.Z_DEFAULT_COMPRESSION, zlib.DEFLATED, -15
            )
            compressed = len(compressor.compress(raw) + compressor.flush())
        _check_transcript_caps(chapter_id, len(raw), compressed)
        transcript_entries[chapter_id] = raw
    _check_transcript_binding(manifest, transcript_entries)

    if 1 + len(verified) + len(transcript_entries) > _MAX_ENTRIES:
        raise ValueError(f"bundle would have more than {_MAX_ENTRIES} entries")

    # Manifest order first (deduplicated), so the list is deterministic.
    ordered_hashes: list[str] = []
    seen: set[str] = set()
    for chapter in manifest.chapters:
        for chunk_hash in chapter.chunk_hashes:
            if chunk_hash not in seen:
                seen.add(chunk_hash)
                ordered_hashes.append(chunk_hash)

    bundle = {
        "format": BUNDLE_FORMAT,
        "created_at": datetime.now(timezone.utc)
        .isoformat()
        .replace("+00:00", "Z"),
        "manifest": manifest_dict,
        "catalog": catalog_dict,
        "chunk_hashes": ordered_hashes,
    }
    try:
        bundle_json = _canonical_json(bundle)
    except (TypeError, ValueError, UnicodeEncodeError, RecursionError) as exc:
        raise ValueError(f"manifest or catalog is not JSON data: {exc}") from exc
    if len(bundle_json) > _MAX_BUNDLE_JSON_BYTES:
        raise ValueError("bundle.json would be implausibly large")
    declared = len(bundle_json) \
        + sum(len(data) for data in verified.values()) \
        + sum(len(raw) for raw in transcript_entries.values())
    if declared > max_total_bytes:
        raise ValueError(
            f"bundle declared size exceeds the cap of "
            f"{max_total_bytes} bytes"
        )

    parent = destination.parent if str(destination.parent) else Path(".")
    fd, tmp_name = tempfile.mkstemp(
        dir=str(parent), prefix=".cypheraudio-bundle-", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "wb") as raw:
            with zipfile.ZipFile(
                raw, "w", compression=zipfile.ZIP_DEFLATED
            ) as archive:
                archive.writestr("bundle.json", bundle_json)
                for chunk_hash in ordered_hashes:
                    # Audio is already compressed: deflating 34.8 MB
                    # of real shelf Ogg took ~19x the stored time to
                    # save 1%, and the importer paid the inflate too.
                    # Chunks ride stored (uncompressed WAV makes a
                    # WAV-sized bundle); text above/below deflates.
                    archive.writestr(
                        f"chunks/{chunk_hash}", verified[chunk_hash],
                        compress_type=zipfile.ZIP_STORED,
                    )
                for chapter_id in sorted(transcript_entries):
                    archive.writestr(
                        f"transcript/{chapter_id}.vtt",
                        transcript_entries[chapter_id],
                    )
        os.replace(tmp_name, destination)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise

    return _summary(destination, len(ordered_hashes))


def _check_max_total_bytes(max_total_bytes: Any) -> int:
    if isinstance(max_total_bytes, bool) or not isinstance(
        max_total_bytes, int
    ):
        raise ValueError("max_total_bytes must be a whole number")
    if max_total_bytes < 0:
        raise ValueError("max_total_bytes must not be negative")
    return max_total_bytes


def _validate_entry_name(name: str) -> None:
    """Reject traversal, absolute, and otherwise unsafe entry names."""
    if not name:
        raise ValueError("bundle contains an entry with an empty name")
    if "\x00" in name or "\\" in name:
        raise ValueError(f"unsafe bundle entry name: {name!r}")
    if name.startswith("/") or _DRIVE_RE.match(name):
        raise ValueError(f"absolute bundle entry name: {name!r}")
    parts = name.split("/")
    for part in parts:
        if part in ("", ".", ".."):
            raise ValueError(f"unsafe bundle entry name: {name!r}")


def _validate_entry_type(info: zipfile.ZipInfo) -> None:
    """Only stored/deflate regular files are part of the format."""
    if info.compress_type not in _ALLOWED_COMPRESSION:
        raise ValueError(
            f"bundle entry uses unsupported compression: {info.filename!r}"
        )
    if info.comment:
        raise ValueError(f"bundle entry carries a comment: {info.filename!r}")
    if info.is_dir():
        raise ValueError(f"bundle entry is a directory: {info.filename!r}")
    if info.create_system == 3:  # unix: external_attr high bits are the mode
        mode = info.external_attr >> 16
        # Type bits may be absent (plain permission bits, as writestr
        # writes); any explicit non-regular type is refused.
        if stat.S_IFMT(mode) not in (0, stat.S_IFREG):
            raise ValueError(
                f"bundle entry is not a regular file: {info.filename!r}"
            )
    elif info.external_attr & 0x10:  # DOS directory bit
        raise ValueError(f"bundle entry is a directory: {info.filename!r}")


def _validate_zip_layout(
    path: Union[str, os.PathLike],
    infos: list[zipfile.ZipInfo],
) -> None:
    """The file must be exactly one zip: no junk around or between parts.

    Prepended/appended bytes and gaps between entries are a smuggling
    channel (polyglot files), and a local header that disagrees with
    the central directory is a differential-parsing hazard, so the
    layout is verified byte-exactly: first local header at offset 0,
    entries contiguous, central directory immediately after the last
    entry, end-of-central-directory record (with no comment) ending
    exactly at end of file.
    """
    file_size = os.path.getsize(path)
    with open(path, "rb") as handle:
        tail_size = min(file_size, 22 + 0xFFFF)
        handle.seek(file_size - tail_size)
        tail = handle.read(tail_size)
        eocd_at = None
        search_from = len(tail)
        while True:
            found = tail.rfind(b"PK\x05\x06", 0, search_from)
            if found < 0:
                break
            if found + 22 <= len(tail):
                comment_len = struct.unpack_from("<H", tail, found + 20)[0]
                if found + 22 + comment_len == len(tail):
                    eocd_at = file_size - tail_size + found
                    break
            search_from = found
        if eocd_at is None:
            raise ValueError(
                "bundle has bytes outside the zip structure; refusing it"
            )
        (
            _signature,
            disk,
            cd_disk,
            entries_on_disk,
            entries_total,
            cd_size,
            cd_offset,
            comment_len,
        ) = struct.unpack_from("<IHHHHIIH", tail, eocd_at - (file_size - tail_size))
        if comment_len:
            raise ValueError("bundle zip carries a comment; refusing it")
        if disk or cd_disk:
            raise ValueError("multi-disk bundles are not supported")
        if entries_on_disk != len(infos) or entries_total != len(infos):
            raise ValueError("bundle zip entry count does not agree")
        if cd_offset + cd_size != eocd_at or eocd_at + 22 != file_size:
            raise ValueError(
                "bundle has bytes outside the zip structure; refusing it"
            )

        expected_offset = 0
        for info in sorted(infos, key=lambda item: item.header_offset):
            if info.header_offset != expected_offset:
                raise ValueError(
                    "bundle has bytes outside the zip entries; refusing it"
                )
            handle.seek(info.header_offset)
            header = handle.read(30)
            if len(header) < 30 or header[:4] != b"PK\x03\x04":
                raise ValueError(
                    f"bundle entry has no local header: {info.filename!r}"
                )
            (
                _sig,
                _version,
                flags,
                method,
                _mtime,
                _mdate,
                crc,
                compressed_size,
                file_size_field,
                name_len,
                extra_len,
            ) = struct.unpack("<IHHHHHIIIHH", header)
            name_bytes = handle.read(name_len)
            if len(name_bytes) != name_len:
                raise ValueError(
                    f"bundle entry local header is truncated: {info.filename!r}"
                )
            encoding = "utf-8" if flags & 0x800 else "cp437"
            try:
                local_name = name_bytes.decode(encoding)
            except UnicodeDecodeError as exc:
                raise ValueError(
                    f"bundle entry name is not valid {encoding}: {exc}"
                ) from exc
            if local_name != info.filename:
                raise ValueError(
                    "bundle entry local and central names disagree: "
                    f"{info.filename!r}"
                )
            if method != info.compress_type or flags != info.flag_bits:
                raise ValueError(
                    "bundle entry local and central headers disagree: "
                    f"{info.filename!r}"
                )
            if not flags & 0x8:  # no data descriptor: sizes live here too
                if (
                    crc != info.CRC
                    or compressed_size != info.compress_size
                    or file_size_field != info.file_size
                ):
                    raise ValueError(
                        "bundle entry local and central sizes disagree: "
                        f"{info.filename!r}"
                    )
            data_end = (
                info.header_offset + 30 + name_len + extra_len + info.compress_size
            )
            if flags & 0x8:
                # Data descriptor after the data: optional signature,
                # then crc + sizes (4 bytes each, 8 for zip64 sizes).
                descriptor_at = data_end
                handle.seek(descriptor_at)
                peek = handle.read(4)
                if peek == b"PK\x07\x08":
                    descriptor_at += 4
                expected_offset = descriptor_at + 12
                # Accept the zip64 descriptor width only when the
                # 12-byte width does not land on the next structure;
                # the contiguity check on the next entry (or the
                # central directory) decides.
                following = [
                    item.header_offset
                    for item in infos
                    if item.header_offset > info.header_offset
                ]
                next_offset = min(following) if following else cd_offset
                if expected_offset != next_offset:
                    expected_offset = descriptor_at + 20
            else:
                expected_offset = data_end
        if expected_offset != cd_offset:
            raise ValueError(
                "bundle has bytes outside the zip entries; refusing it"
            )


def _read_entry(
    archive: zipfile.ZipFile, info: zipfile.ZipInfo, limit: int
) -> bytes:
    """Read one entry into memory, never beyond its declared size.

    Streaming with a hard cap means a zip bomb whose real output
    exceeds its declared size is stopped instead of exhausting
    memory. CRC and decompression errors become ``ValueError``.
    """
    cap = min(info.file_size, limit)
    pieces: list[bytes] = []
    total = 0
    try:
        with archive.open(info, "r") as stream:
            while True:
                block = stream.read(_READ_BLOCK_BYTES)
                if not block:
                    break
                total += len(block)
                if total > cap:
                    raise ValueError(
                        f"bundle entry {info.filename!r} is larger than "
                        "its declared size or the size cap"
                    )
                pieces.append(block)
    except ValueError:
        raise
    except (
        zipfile.BadZipFile,
        RuntimeError,
        NotImplementedError,
        zlib.error,
        EOFError,
        OSError,
    ) as exc:
        raise ValueError(
            f"cannot read bundle entry {info.filename!r}: {exc}"
        ) from exc
    if total != info.file_size:
        raise ValueError(
            f"bundle entry {info.filename!r} size does not match its "
            "declared size"
        )
    return b"".join(pieces)


def _strict_json_loads(raw: bytes) -> Any:
    """Parse JSON refusing duplicate keys and non-finite numbers."""

    def no_duplicates(pairs: list) -> dict:
        obj: dict = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"duplicate JSON key: {key!r}")
            obj[key] = value
        return obj

    def no_constants(token: str) -> Any:
        raise ValueError(f"non-finite JSON number: {token}")

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"bundle.json is malformed JSON: {exc}") from exc
    try:
        return json.loads(
            text,
            object_pairs_hook=no_duplicates,
            parse_constant=no_constants,
        )
    except ValueError as exc:
        # JSONDecodeError and the hooks above both land here.
        raise ValueError(f"bundle.json is malformed JSON: {exc}") from exc
    except RecursionError as exc:
        raise ValueError("bundle.json is nested too deeply") from exc


def _open_and_validate(
    path: Union[str, os.PathLike], max_total_bytes: int
) -> tuple[
    zipfile.ZipFile,
    dict,
    dict[str, zipfile.ZipInfo],
    dict[str, zipfile.ZipInfo],
    WorkManifest,
]:
    """Open a bundle and validate structure and declared sizes.

    Returns ``(archive, bundle_dict, chunk_infos, transcript_infos,
    manifest)`` with the archive still open; the caller must close it.
    Everything that can be decided from headers and ``bundle.json``
    is decided here -- entry names/types/layout, caps, manifest
    validity, chunk set agreement, chapter size truth against
    declared chunk sizes, catalog signature and agreement, and
    transcript-to-chapter binding -- which is what lets
    :func:`bundle_info` share the same boundary. Chunk and transcript
    bytes are not read here; their hashes are verified by
    :func:`import_bundle`. Declared (uncompressed) sizes are totalled
    and checked against the cap before anything is read, so a zip
    bomb is rejected from its headers alone.
    """
    if Path(path).is_dir():
        raise ValueError(f"bundle path is a directory: {path}")
    try:
        archive = zipfile.ZipFile(path, "r")
    except zipfile.BadZipFile as exc:
        raise ValueError(f"not a valid bundle zip file: {exc}") from exc
    except IsADirectoryError as exc:
        raise ValueError(f"bundle path is a directory: {path}") from exc
    except (RuntimeError, NotImplementedError) as exc:
        raise ValueError(f"cannot open bundle: {exc}") from exc

    try:
        infos = archive.infolist()
        if not infos:
            raise ValueError("bundle is empty")
        if len(infos) > _MAX_ENTRIES:
            raise ValueError(f"bundle has more than {_MAX_ENTRIES} entries")

        names = [info.filename for info in infos]
        folded_names = [_fold_name(name) for name in names]
        counts = Counter(folded_names)
        if len(counts) != len(folded_names):
            # Same refusal, same duplicate names, in one linear
            # pass: counting each folded name against the whole
            # list was quadratic -- a 893 KB zip at the entry cap
            # cost seconds and built a refusal of some 150,000
            # characters, paid again on every attempt. The words
            # name the first few and count the rest, each name cut
            # short, so the error is bounded whatever arrived.
            duplicates = sorted({
                name for name, folded in zip(names, folded_names)
                if counts[folded] > 1})
            shown = ", ".join(
                name if len(name) <= 80 else name[:77] + "..."
                for name in duplicates[:8])
            rest = len(duplicates) - 8
            raise ValueError(
                "bundle has duplicate entries: " + shown
                + (f", and {rest} more" if rest > 0 else ""))

        declared_total = 0
        for info in infos:
            _validate_entry_name(info.filename)
            _validate_entry_type(info)
            if info.flag_bits & 0x1:
                raise ValueError(
                    f"bundle entry is encrypted: {info.filename!r}"
                )
            if info.file_size < 0 or info.compress_size < 0:
                raise ValueError(
                    f"bundle entry has a negative declared size: "
                    f"{info.filename!r}"
                )
            declared_total += info.file_size
            if declared_total > max_total_bytes:
                raise ValueError(
                    f"bundle declared size exceeds the cap of "
                    f"{max_total_bytes} bytes"
                )

        _validate_zip_layout(path, infos)

        bundle_info_entry: Optional[zipfile.ZipInfo] = None
        chunk_infos: dict[str, zipfile.ZipInfo] = {}
        transcript_infos: dict[str, zipfile.ZipInfo] = {}
        for info in infos:
            name = info.filename
            if name == "bundle.json":
                bundle_info_entry = info
                continue
            chunk_match = _CHUNK_ENTRY_RE.fullmatch(name)
            if chunk_match:
                if info.file_size > _MAX_CHUNK_BYTES:
                    raise ValueError(
                        f"chunk {chunk_match.group(1)} is larger than the "
                        f"{_MAX_CHUNK_BYTES} byte chunk cap"
                    )
                chunk_infos[chunk_match.group(1)] = info
                continue
            transcript_match = _TRANSCRIPT_ENTRY_RE.fullmatch(name)
            if transcript_match:
                chapter_id = _check_transcript_id(transcript_match.group(1))
                _check_transcript_caps(
                    chapter_id, info.file_size, info.compress_size
                )
                transcript_infos[chapter_id] = info
                continue
            raise ValueError(f"unknown bundle entry: {name!r}")

        if bundle_info_entry is None:
            raise ValueError("bundle is missing bundle.json")
        if bundle_info_entry.file_size > _MAX_BUNDLE_JSON_BYTES:
            raise ValueError("bundle.json is implausibly large")

        raw_json = _read_entry(
            archive, bundle_info_entry, _MAX_BUNDLE_JSON_BYTES
        )
        bundle = _strict_json_loads(raw_json)

        if not isinstance(bundle, dict):
            raise ValueError("bundle.json must contain an object")
        keys = set(bundle)
        if keys != _BUNDLE_FIELDS:
            missing = sorted(_BUNDLE_FIELDS - keys)
            unknown = sorted(keys - _BUNDLE_FIELDS)
            details = []
            if missing:
                details.append("missing field(s): " + ", ".join(missing))
            if unknown:
                details.append("unknown field(s): " + ", ".join(unknown))
            raise ValueError("bundle.json is malformed (" + "; ".join(details) + ")")
        if bundle["format"] != BUNDLE_FORMAT:
            raise ValueError(
                f"unsupported bundle format: {bundle['format']!r}"
            )
        if not isinstance(bundle["created_at"], str) or not bundle[
            "created_at"
        ]:
            raise ValueError("bundle created_at must be a non-empty string")

        listed = bundle["chunk_hashes"]
        if not isinstance(listed, list):
            raise ValueError("bundle chunk_hashes must be a list")
        if len(listed) > _MAX_ENTRIES:
            raise ValueError(
                f"bundle chunk_hashes lists more than {_MAX_ENTRIES} chunks"
            )
        for chunk_hash in listed:
            if not _is_hash(chunk_hash):
                raise ValueError(
                    "every bundle chunk hash must be 64 lowercase hex "
                    "characters"
                )
        if len(set(listed)) != len(listed):
            raise ValueError("bundle chunk_hashes has duplicate hashes")

        listed_set = set(listed)
        present_set = set(chunk_infos)
        missing_chunks = sorted(listed_set - present_set)
        if missing_chunks:
            raise ValueError(
                "bundle is missing chunk(s): " + ", ".join(missing_chunks)
            )
        extra_chunks = sorted(present_set - listed_set)
        if extra_chunks:
            raise ValueError(
                "bundle has chunk(s) not listed in bundle.json: "
                + ", ".join(extra_chunks)
            )

        manifest = _parse_manifest(bundle["manifest"])

        referenced = {
            chunk_hash
            for chapter in manifest.chapters
            for chunk_hash in chapter.chunk_hashes
        }
        absent = sorted(referenced - listed_set)
        if absent:
            raise ValueError(
                "bundle does not carry manifest chunk(s): "
                + ", ".join(absent)
            )
        unreferenced = sorted(listed_set - referenced)
        if unreferenced:
            raise ValueError(
                "bundle carries chunk(s) no chapter references: "
                + ", ".join(unreferenced)
            )

        _check_size_truth(
            manifest,
            {
                chunk_hash: info.file_size
                for chunk_hash, info in chunk_infos.items()
            },
        )
        # Per reference, not per entry: a chunk repeated through a
        # chapter materializes at its repeated size, so the work
        # itself must fit the cap however small the zip is.
        if manifest.total_size_bytes > max_total_bytes:
            raise ValueError(
                f"work of {manifest.total_size_bytes} bytes exceeds "
                f"the cap of {max_total_bytes} bytes for one bundle"
            )
        _verify_catalog(bundle["catalog"], manifest)

        chapters = {chapter.id: chapter for chapter in manifest.chapters}
        for chapter_id in transcript_infos:
            chapter = chapters.get(chapter_id)
            if chapter is None:
                raise ValueError(
                    f"transcript for unknown chapter {chapter_id!r}; "
                    "refusing bundle"
                )
            if chapter.transcript_hash is None:
                raise ValueError(
                    f"chapter {chapter_id!r} declares no "
                    "transcript_hash, so its transcript is unbound; "
                    "refusing bundle"
                )

        return archive, bundle, chunk_infos, transcript_infos, manifest
    except BaseException:
        archive.close()
        raise


def import_bundle(
    path: Union[str, os.PathLike],
    max_total_bytes: int = _DEFAULT_MAX_TOTAL_BYTES,
) -> dict:
    """Read and fully verify a bundle, returning its contents.

    Returns ``{"manifest": ..., "catalog": ... | None,
    "chunks": {hash: bytes}, "transcripts": {chapter_id: text},
    "summary": {"path": str, "chunks": int, "bytes": int}}``.

    Strict: everything in :func:`bundle_info`, plus every chunk's
    bytes hashing to its name and every transcript's bytes hashing to
    its chapter's ``transcript_hash`` (and decoding as UTF-8).
    Declared sizes totalling more than *max_total_bytes* raise
    ``ValueError``. Nothing is extracted to disk.
    """
    max_total_bytes = _check_max_total_bytes(max_total_bytes)
    archive, bundle, chunk_infos, transcript_infos, manifest = (
        _open_and_validate(path, max_total_bytes)
    )
    try:
        chunks: dict[str, bytes] = {}
        for chunk_hash in bundle["chunk_hashes"]:
            data = _read_entry(
                archive, chunk_infos[chunk_hash], max_total_bytes
            )
            if _sha256_hex(data) != chunk_hash:
                raise ValueError(
                    f"chunk bytes do not hash to their name: {chunk_hash}"
                )
            chunks[chunk_hash] = data

        transcript_bytes: dict[str, bytes] = {}
        for chapter_id in sorted(transcript_infos):
            transcript_bytes[chapter_id] = _read_entry(
                archive, transcript_infos[chapter_id], max_total_bytes
            )
        _check_transcript_binding(manifest, transcript_bytes)
        transcripts: dict[str, str] = {}
        for chapter_id, raw in transcript_bytes.items():
            try:
                transcripts[chapter_id] = raw.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ValueError(
                    f"transcript for chapter {chapter_id!r} is not "
                    "valid UTF-8 text"
                ) from exc
    finally:
        archive.close()

    return {
        "manifest": bundle["manifest"],
        "catalog": bundle["catalog"],
        "chunks": chunks,
        "transcripts": transcripts,
        "summary": _summary(path, len(chunks)),
    }


def bundle_info(
    path: Union[str, os.PathLike],
    max_total_bytes: int = _DEFAULT_MAX_TOTAL_BYTES,
) -> dict:
    """Return a bundle summary without loading chunk bytes.

    Structure and declared sizes are validated exactly as in
    :func:`import_bundle` -- entry names, types and zip layout,
    duplicates, unknown entries, ``bundle.json`` shape, manifest
    validity, chunk set agreement, chapter size truth against
    declared chunk sizes, catalog signature and agreement,
    transcript-to-chapter binding, and the declared-size cap -- but
    chunk and transcript contents are not read, so their hashes are
    not verified here. Use :func:`import_bundle` before trusting the
    audio.

    Returns ``{"path": str, "chunks": int, "bytes": int}`` where
    ``bytes`` is the size of the bundle file on disk.
    """
    max_total_bytes = _check_max_total_bytes(max_total_bytes)
    archive, bundle, _chunk_infos, _transcript_infos, _manifest = (
        _open_and_validate(path, max_total_bytes)
    )
    try:
        return _summary(path, len(bundle["chunk_hashes"]))
    finally:
        archive.close()


def bundle_preview(
    path: Union[str, os.PathLike],
    max_total_bytes: int = _DEFAULT_MAX_TOTAL_BYTES,
) -> dict:
    """What a bundle claims, proven as far as headers can prove it.

    The same boundary as :func:`bundle_info` -- layout, caps before
    anything is decompressed (entries, declared total, the work per
    reference, so a small zip repeating one chunk is measured at the
    size it would materialize), manifest, catalog signature, size
    truth -- plus the facts a person consents to: the manifest, each
    chunk's declared size, and which chapters carry a transcript.
    Chunk and transcript bytes are NOT read, so their hashes and the
    audio itself are not proven here; :func:`import_bundle` remains
    the judge, and callers must say so.
    """
    max_total_bytes = _check_max_total_bytes(max_total_bytes)
    archive, bundle, chunk_infos, transcript_infos, _manifest = (
        _open_and_validate(path, max_total_bytes)
    )
    try:
        return {
            "manifest": bundle["manifest"],
            "chunk_sizes": {h: i.file_size
                            for h, i in chunk_infos.items()},
            "transcript_sizes": {c: i.file_size
                                 for c, i in transcript_infos.items()},
            "bytes": Path(path).stat().st_size,
        }
    finally:
        archive.close()
