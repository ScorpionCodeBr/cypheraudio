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
untrusted input: path traversal, absolute paths, duplicate entries,
unknown entries, hash mismatches, missing or extra chunks, malformed
JSON, and declared sizes over a cap (zip bombs) are all rejected with
``ValueError``. Nothing is ever extracted to disk; entries are read
into memory with size limits, so a hostile bundle cannot write files
anywhere.

Conventions (see docs/spec-v1.md): Python 3.10+, standard library
only, hashes are SHA-256 hex (64 lowercase hex characters), and
invalid input raises ``ValueError`` with a plain-language message.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import zipfile
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Union

__all__ = ["export_bundle", "import_bundle", "bundle_info", "BUNDLE_FORMAT"]

BUNDLE_FORMAT = "cypheraudio-bundle/1"

_DEFAULT_MAX_TOTAL_BYTES = 2_000_000_000
# bundle.json holds only a manifest and an optional catalog; anything
# larger than this is not a plausible bundle description and is
# rejected before it is read into memory.
_MAX_BUNDLE_JSON_BYTES = 16 * 1024 * 1024
_READ_BLOCK_BYTES = 64 * 1024

_HASH_RE = re.compile(r"[0-9a-f]{64}")
_CHUNK_ENTRY_RE = re.compile(r"chunks/([0-9a-f]{64})")
_TRANSCRIPT_ENTRY_RE = re.compile(r"transcript/([^/]+)\.vtt")
_DRIVE_RE = re.compile(r"[A-Za-z]:")

_BUNDLE_FIELDS = frozenset(
    {"format", "created_at", "manifest", "catalog", "chunk_hashes"}
)


def _is_hash(value: Any) -> bool:
    return isinstance(value, str) and _HASH_RE.fullmatch(value) is not None


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _manifest_chunk_hashes(manifest: Any) -> list[str]:
    """Return every chunk hash named by *manifest*, in chapter order.

    Only the shape this module depends on is checked (a dict with a
    ``chapters`` list whose items carry ``chunk_hashes`` lists of
    hashes); full manifest validation belongs to the manifest module.
    """
    if not isinstance(manifest, dict):
        raise ValueError("manifest must be an object")
    chapters = manifest.get("chapters")
    if not isinstance(chapters, list):
        raise ValueError("manifest chapters must be a list")
    hashes: list[str] = []
    for chapter in chapters:
        if not isinstance(chapter, dict):
            raise ValueError("every manifest chapter must be an object")
        chunk_hashes = chapter.get("chunk_hashes")
        if not isinstance(chunk_hashes, list):
            raise ValueError("every chapter chunk_hashes must be a list")
        for chunk_hash in chunk_hashes:
            if not _is_hash(chunk_hash):
                raise ValueError(
                    "every chunk hash must be 64 lowercase hex characters"
                )
            hashes.append(chunk_hash)
    return hashes


def _check_catalog(catalog: Any) -> None:
    if catalog is not None and not isinstance(catalog, dict):
        raise ValueError("catalog must be an object or null")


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


def _canonical_json(obj: Any) -> bytes:
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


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
) -> dict:
    """Write a bundle zip to *path* and return a summary dict.

    Every chunk's bytes must hash to its key, and every chunk hash
    named by the manifest must be present in *chunks*; both are
    checked before anything is written, so a rejected export leaves
    no partial file behind. The write itself is atomic (temporary
    file in the same directory, then rename).

    Returns ``{"path": str, "chunks": int, "bytes": int}`` where
    ``bytes`` is the size of the bundle file on disk.
    """
    manifest_hashes = _manifest_chunk_hashes(manifest_dict)
    _check_catalog(catalog_dict)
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
        if _sha256_hex(data) != chunk_hash:
            raise ValueError(
                f"chunk bytes do not hash to their key: {chunk_hash}"
            )
        verified[chunk_hash] = data

    missing = sorted(set(manifest_hashes) - set(verified))
    if missing:
        raise ValueError(
            "manifest chunk(s) missing from chunks: " + ", ".join(missing)
        )

    transcript_entries: dict[str, bytes] = {}
    for chapter_id, text in transcripts.items():
        _check_transcript_id(chapter_id)
        if not isinstance(text, str):
            raise ValueError(
                f"transcript for chapter {chapter_id!r} must be text"
            )
        transcript_entries[chapter_id] = text.encode("utf-8")

    # Manifest order first (deduplicated), then any extra verified
    # chunks in sorted order, so the list is deterministic.
    ordered_hashes: list[str] = []
    seen: set[str] = set()
    for chunk_hash in manifest_hashes:
        if chunk_hash not in seen:
            seen.add(chunk_hash)
            ordered_hashes.append(chunk_hash)
    for chunk_hash in sorted(set(verified) - seen):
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
    except (TypeError, ValueError) as exc:
        raise ValueError(f"manifest or catalog is not JSON data: {exc}") from exc

    destination = Path(path)
    if destination.is_dir():
        raise ValueError(f"bundle path is a directory: {path}")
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
                    archive.writestr(
                        f"chunks/{chunk_hash}", verified[chunk_hash]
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


def _open_and_validate(
    path: Union[str, os.PathLike], max_total_bytes: int
) -> tuple[
    zipfile.ZipFile,
    dict,
    dict[str, zipfile.ZipInfo],
    dict[str, zipfile.ZipInfo],
]:
    """Open a bundle and validate structure and declared sizes.

    Returns ``(archive, bundle_dict, chunk_infos, transcript_infos)``
    with the archive still open; the caller must close it. Chunk and
    transcript bytes are not read here, which is what lets
    :func:`bundle_info` avoid loading them. Declared (uncompressed)
    sizes are totalled and checked against the cap before anything
    is read, so a zip bomb is rejected from its headers alone.
    """
    try:
        archive = zipfile.ZipFile(path, "r")
    except zipfile.BadZipFile as exc:
        raise ValueError(f"not a valid bundle zip file: {exc}") from exc
    except (RuntimeError, NotImplementedError) as exc:
        raise ValueError(f"cannot open bundle: {exc}") from exc

    try:
        infos = archive.infolist()
        if not infos:
            raise ValueError("bundle is empty")

        names = [info.filename for info in infos]
        if len(set(names)) != len(names):
            duplicates = sorted(
                {name for name in names if names.count(name) > 1}
            )
            raise ValueError(
                "bundle has duplicate entries: " + ", ".join(duplicates)
            )

        declared_total = 0
        for info in infos:
            _validate_entry_name(info.filename)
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
                chunk_infos[chunk_match.group(1)] = info
                continue
            transcript_match = _TRANSCRIPT_ENTRY_RE.fullmatch(name)
            if transcript_match:
                chapter_id = _check_transcript_id(transcript_match.group(1))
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
        try:
            bundle = json.loads(raw_json.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"bundle.json is malformed JSON: {exc}") from exc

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
        _check_catalog(bundle["catalog"])

        listed = bundle["chunk_hashes"]
        if not isinstance(listed, list):
            raise ValueError("bundle chunk_hashes must be a list")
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

        manifest_hashes = _manifest_chunk_hashes(bundle["manifest"])
        absent = sorted(set(manifest_hashes) - listed_set)
        if absent:
            raise ValueError(
                "bundle does not carry manifest chunk(s): "
                + ", ".join(absent)
            )

        return archive, bundle, chunk_infos, transcript_infos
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

    Strict: traversal or absolute entry names, duplicates, unknown
    entries, malformed JSON, missing/extra chunks versus the
    ``bundle.json`` list, any chunk whose bytes do not hash to its
    name, non-UTF-8 transcripts, and declared sizes totalling more
    than *max_total_bytes* all raise ``ValueError``. Nothing is
    extracted to disk.
    """
    max_total_bytes = _check_max_total_bytes(max_total_bytes)
    archive, bundle, chunk_infos, transcript_infos = _open_and_validate(
        path, max_total_bytes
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

        transcripts: dict[str, str] = {}
        for chapter_id in sorted(transcript_infos):
            raw = _read_entry(
                archive, transcript_infos[chapter_id], max_total_bytes
            )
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
    :func:`import_bundle` (entry names, duplicates, unknown entries,
    ``bundle.json`` shape, missing/extra chunks versus the list, and
    the declared-size cap), but chunk and transcript contents are
    not read, so chunk hashes are not verified here. Use
    :func:`import_bundle` before trusting the audio.

    Returns ``{"path": str, "chunks": int, "bytes": int}`` where
    ``bytes`` is the size of the bundle file on disk.
    """
    max_total_bytes = _check_max_total_bytes(max_total_bytes)
    archive, bundle, _chunk_infos, _transcript_infos = _open_and_validate(
        path, max_total_bytes
    )
    try:
        return _summary(path, len(bundle["chunk_hashes"]))
    finally:
        archive.close()
