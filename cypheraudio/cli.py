"""Command line for CypherAudio (VOX): knowledge no one can silence.

LIV keeps the books; VOX speaks them. This module is the plain-language
front door for a non-technical person: make a demo, add an audio file,
check a manifest, serve a volunteer node, hand a work to a friend as a
bundle file, and search transcripts and catalogs.

Exit codes: 0 means success, 1 means the work could not be done (the
reason is printed in plain language), 2 means the command itself was
typed wrong (argparse prints how to fix it).

Sibling modules are imported lazily, inside each command, so ``--help``
always works even while another part of VOX is still being built.
"""

from __future__ import annotations

import argparse
import inspect
import json
import math
import os
import re
import shlex
import sys
import tempfile
from pathlib import Path
from typing import Any, Optional, Sequence

__all__ = ["main", "build_parser"]



# ---------------------------------------------------------------------------
# Terminal safety and output-path safety
# ---------------------------------------------------------------------------

# Titles, authors, curator names, and transcript lines come from files
# other people made. Printed raw, an escape sequence in a title can
# clear the screen, ring the bell, or forge a fresh "OK:" line, and a
# bidi override can visually reorder text. Everything untrusted that
# reaches the terminal passes through clean_terminal first.
_FORBIDDEN_TERMINAL = frozenset(
    list(range(0x00, 0x20))
    + list(range(0x7F, 0xA0))
    + list(range(0x202A, 0x202F))
    + list(range(0x2066, 0x206A))
    + [0xFEFF]
)


def clean_terminal(value: Any) -> str:
    """Render untrusted text safe to print: no escapes, no new lines."""
    return "".join(
        " " if ord(char) in _FORBIDDEN_TERMINAL else char
        for char in str(value)
    )


def quoted_path(path: Any) -> str:
    """A path as a copy-paste-safe shell word, with no escapes in it."""
    return clean_terminal(shlex.quote(str(path)))


def _refuse_symlink(path: Path, what: str) -> None:
    """Refuse to write through a symlink planted at an output path."""
    if path.is_symlink():
        raise ValueError(
            f"refusing to write {what} through a symlink: {path}; "
            "remove the symlink or choose another output"
        )


def _write_text_safely(path: Path, text: str, what: str) -> None:
    """Write text atomically, never following a symlink at ``path``."""
    _write_bytes_safely(path, text.encode("utf-8"), what)


def _write_bytes_safely(
    path: Path, data: bytes, what: str, refuse_overwrite: bool = False
) -> None:
    """Write bytes atomically, never following a symlink at ``path``.

    With ``refuse_overwrite`` the finished file is hard-linked into
    place, so an existing file (or one appearing mid-write) is never
    clobbered.
    """
    _refuse_symlink(path, what)
    if path.is_dir():
        raise ValueError(f"{what} path is a directory: {path}")
    if refuse_overwrite and path.exists():
        raise ValueError(
            f"refusing to overwrite existing file: {path}; "
            "choose a new output path"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=str(path.parent), prefix=".cypheraudio-", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.chmod(tmp_name, 0o644)
        if refuse_overwrite:
            try:
                os.link(tmp_name, path)
            except FileExistsError:
                raise ValueError(
                    f"refusing to overwrite existing file: {path}; "
                    "choose a new output path"
                ) from None
        else:
            os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    try:
        os.unlink(tmp_name)
    except OSError:
        pass


def _write_bytes_new(path: Path, data: bytes, what: str) -> None:
    """Write ``data`` to a brand-new file, refusing to overwrite anything.

    The file is created with O_EXCL and never follows a symlink, so a
    planted link or a file appearing mid-write cannot be clobbered.
    """
    _refuse_symlink(path, what)
    if path.exists():
        raise ValueError(
            f"refusing to overwrite existing file: {path}; "
            "choose a new output directory"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
    except BaseException:
        try:
            path.unlink()
        except OSError:
            pass
        raise


# ---------------------------------------------------------------------------
# Small helpers (testable without network)
# ---------------------------------------------------------------------------


def format_bytes(size: int) -> str:
    """Human size, e.g. ``1536`` -> ``"1.5 KiB (1536 bytes)"``."""
    units = ["bytes", "KiB", "MiB", "GiB"]
    value = float(size)
    unit = units[0]
    for unit in units:
        if value < 1024 or unit == units[-1]:
            break
        value /= 1024
    if unit == "bytes":
        return f"{size} bytes"
    return f"{value:.1f} {unit} ({size} bytes)"


def format_duration(seconds: float) -> str:
    """Human duration, e.g. ``75`` -> ``"1:15 (75.0 seconds)"``."""
    total = int(round(seconds))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    clock = f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"
    return f"{clock} ({seconds:.1f} seconds)"


_MAX_JSON_BYTES = 64 * 1024 * 1024


def load_json_file(path: str | Path, what: str) -> Any:
    """Read a JSON file, with plain-language errors.

    Duplicate keys are rejected: two ``title`` keys where the parser
    silently keeps the last is exactly how a file shows one thing to
    a human reviewer and another to the program. Deeply nested JSON
    is a clean error, never a RecursionError traceback.
    """
    target = Path(path)
    try:
        if target.stat().st_size > _MAX_JSON_BYTES:
            raise ValueError(
                f"{what} file {path} is too large to be a {what} "
                f"(over {_MAX_JSON_BYTES // (1024 * 1024)} MiB)"
            )
        text = target.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ValueError(f"{what} file not found: {path}") from None
    except UnicodeDecodeError:
        raise ValueError(f"{what} file {path} is not UTF-8 text") from None
    except OSError as exc:
        raise ValueError(f"could not read {what} file {path}: {exc}") from exc

    def _no_duplicate_keys(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(
                    f"{what} file {path} has a duplicate key: {key!r}"
                )
            obj[key] = value
        return obj

    try:
        return json.loads(text, object_pairs_hook=_no_duplicate_keys)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{what} file {path} is not valid JSON: {exc}") from exc
    except RecursionError:
        raise ValueError(
            f"{what} file {path} is nested too deeply to be a {what}"
        ) from None


def load_manifest(path: str | Path):
    """Load and validate a work manifest JSON file.

    Accepts either the manifest object itself or a wrapper object with
    ``manifest`` (and optionally ``work_id``) keys. Returns
    ``(manifest, declared_work_id_or_None)``.
    """
    from .manifest import WorkManifest

    data = load_json_file(path, "manifest")
    declared = None
    if isinstance(data, dict) and "manifest" in data and "chapters" not in data:
        declared = data.get("work_id")
        data = data["manifest"]
    manifest = WorkManifest.from_dict(data)  # validates; ValueError if bad
    manifest.validate()
    return manifest, declared


def store_work(manifest, chunks: dict[str, bytes], out_dir: str | Path) -> Path:
    """Store chunks + manifest in a node-store layout under ``out_dir``.

    Layout: ``chunks/<hash>``, ``manifests/<work_id>.json`` (via
    NodeStore), plus a convenience ``manifest.json`` at the top so a
    person can find and verify it without knowing the work id first.
    Every chunk is hash-checked by NodeStore before it is stored.
    """
    from .node import NodeStore

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    manifest_path = out / "manifest.json"
    # Check before storing anything: a planted manifest.json symlink
    # must not turn the demo/ingest/import into a write elsewhere.
    _refuse_symlink(manifest_path, "manifest.json")
    _warn_manifest_pointer_replace(manifest_path, manifest.work_id)
    store = NodeStore(out)
    for chunk_hash, data in sorted(chunks.items()):
        store.put_chunk(chunk_hash, data)
    store.put_manifest(manifest.work_id, manifest.to_dict())
    _write_text_safely(
        manifest_path,
        json.dumps(manifest.to_dict(), ensure_ascii=False, indent=2) + "\n",
        "manifest.json",
    )
    return manifest_path


def _warn_manifest_pointer_replace(manifest_path: Path, new_work_id: str) -> None:
    """Warn before manifest.json starts pointing at a different work.

    The old work's chunks and manifest stay in the node (nothing is
    deleted), but manifest.json is the pointer verify/export/bundle
    commands follow by default, so silently repointing it makes the
    previous work look lost. Name the previous work id so it can be
    found again under manifests/<work_id>.json.
    """
    if not manifest_path.is_file():
        return
    previous_id = None
    try:
        previous, _declared = load_manifest(manifest_path)
        previous_id = previous.work_id
    except (ValueError, OSError):
        previous_id = None
    if previous_id == new_work_id:
        return
    if previous_id is not None:
        print(
            f"warning: {manifest_path} pointed at work {previous_id}; "
            f"it will now point at work {new_work_id}. The previous "
            "work is not deleted: its manifest stays under "
            f"manifests/{previous_id}.json and its chunks stay in chunks/.",
            file=sys.stderr,
        )
    else:
        print(
            f"warning: replacing unreadable {manifest_path} with work "
            f"{new_work_id}.",
            file=sys.stderr,
        )


def _chunk_map(raw: Any) -> dict[str, bytes]:
    """Normalize chunk containers from sibling modules to {hash: bytes}.

    Accepts a dict of hash->bytes, a list of bytes, a list of
    (hash, bytes) pairs, or a chunk store with ``hashes()``/``get()``.
    """
    from .manifest import sha256_hex

    if raw is None:
        return {}
    if isinstance(raw, dict):
        result = {}
        for key, value in raw.items():
            data = bytes(value)
            result[str(key)] = data
        return result
    if hasattr(raw, "hashes") and hasattr(raw, "get"):
        return {h: bytes(raw.get(h)) for h in raw.hashes()}
    if isinstance(raw, (list, tuple)):
        result = {}
        for item in raw:
            if isinstance(item, (bytes, bytearray, memoryview)):
                data = bytes(item)
                result[sha256_hex(data)] = data
            elif isinstance(item, (list, tuple)) and len(item) == 2:
                result[str(item[0])] = bytes(item[1])
            elif isinstance(item, dict) and "data" in item:
                data = bytes(item["data"])
                result[str(item.get("hash") or sha256_hex(data))] = data
            else:
                raise ValueError(f"unrecognized chunk entry: {type(item).__name__}")
        return result
    raise ValueError(f"unrecognized chunks container: {type(raw).__name__}")


def _as_manifest(raw: Any):
    """Normalize a manifest given as object or dict to WorkManifest."""
    from .manifest import WorkManifest

    if isinstance(raw, WorkManifest):
        raw.validate()
        return raw
    if isinstance(raw, dict):
        manifest = WorkManifest.from_dict(raw)
        manifest.validate()
        return manifest
    raise ValueError(f"unrecognized manifest: {type(raw).__name__}")


def normalize_demo(result: Any):
    """Normalize ``starter.make_demo_work()`` output to (manifest, chunks).

    The starter front builds in parallel, so accept the reasonable
    shapes: ``(manifest, chunks)``, a dict with ``manifest``/``chunks``
    keys, an object with those attributes, or a bare manifest (chunks
    then empty, which the caller reports honestly).
    """
    if isinstance(result, dict) and ("manifest" in result or "chapters" in result):
        if "chapters" in result and "manifest" not in result:
            return _as_manifest(result), _chunk_map(result.get("chunks"))
        return _as_manifest(result["manifest"]), _chunk_map(result.get("chunks"))
    if isinstance(result, (list, tuple)):
        manifest_raw = None
        chunks_raw = None
        for item in result:
            if isinstance(item, (dict,)) and "chapters" in item:
                manifest_raw = item
            elif hasattr(item, "to_dict") and hasattr(item, "chapters"):
                manifest_raw = item
            elif isinstance(item, (dict, list, tuple)) or hasattr(item, "hashes"):
                chunks_raw = item
            elif isinstance(item, (str, Path)):
                continue  # a path or work id; identity is recomputed anyway
        if manifest_raw is None:
            raise ValueError("demo generator did not return a manifest")
        return _as_manifest(manifest_raw), _chunk_map(chunks_raw)
    if hasattr(result, "manifest"):
        return _as_manifest(result.manifest), _chunk_map(
            getattr(result, "chunks", None)
        )
    # Bare manifest object.
    return _as_manifest(result), {}


def _call_with_named_args(func, available: dict[str, Any], what: str):
    """Call ``func`` filling parameters by name from ``available``.

    Sibling fronts (bundle, transcript) build in parallel; their exact
    parameter names are matched here instead of guessed positionally.
    Unknown required parameters raise a plain-language ValueError.
    """
    signature = inspect.signature(func)
    kwargs: dict[str, Any] = {}
    missing = []
    for name, param in signature.parameters.items():
        if param.kind in (param.VAR_POSITIONAL, param.VAR_KEYWORD):
            continue
        if name in available:
            kwargs[name] = available[name]
        elif param.default is inspect.Parameter.empty:
            missing.append(name)
    if missing:
        raise ValueError(
            f"{what} needs argument(s) this command does not know how to "
            f"provide: {', '.join(missing)}"
        )
    return func(**kwargs)


def _summary_lines(summary: Any) -> list[str]:
    """Render a sibling module's return value as plain lines."""
    if summary is None:
        return []
    if isinstance(summary, dict):
        return [
            f"  {clean_terminal(key)}: {clean_terminal(value)}"
            for key, value in sorted(summary.items())
        ]
    if hasattr(summary, "to_dict"):
        try:
            return _summary_lines(summary.to_dict())
        except Exception:
            pass
    if hasattr(summary, "__dict__") and vars(summary):
        return _summary_lines(vars(summary))
    return [f"  {clean_terminal(summary)}"]


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------


def cmd_demo(args: argparse.Namespace) -> int:
    try:
        from . import starter
    except ImportError:
        raise ValueError(
            "the demo generator (cypheraudio.starter) is not built yet; "
            "try `ingest` with your own audio file instead"
        ) from None

    out = Path(args.out)
    transcripts: dict[str, str] = {}
    make = starter.make_demo_work
    params = [
        p
        for p in inspect.signature(make).parameters.values()
        if p.kind not in (p.VAR_POSITIONAL, p.VAR_KEYWORD)
        and p.default is inspect.Parameter.empty
    ]
    if params:
        # A generator that wants the output directory writes the store
        # itself; then just read back what it produced.
        out.mkdir(parents=True, exist_ok=True)
        result = _call_with_named_args(
            make,
            {"out": out, "out_dir": out, "root": out, "directory": out,
             "path": out, "dest": out, "destination": out},
            "make_demo_work",
        )
        manifest_file = out / "manifest.json"
        if manifest_file.is_file():
            manifest, _ = load_manifest(manifest_file)
            chunks = {}
        else:
            manifest, chunks = normalize_demo(result)
            transcripts = _transcripts_of(result)
            _require_demo_chunks(manifest, chunks)
            store_work(manifest, chunks, out)
    else:
        result = make()
        manifest, chunks = normalize_demo(result)
        transcripts = _transcripts_of(result)
        _require_demo_chunks(manifest, chunks)
        _check_transcript_targets(transcripts, out)
        store_work(manifest, chunks, out)
    written, missing_t = _sync_transcripts(manifest, transcripts, out)
    _warn_missing_transcripts(missing_t, out)

    # Suggested commands are copy-pasted into a shell, so every path in
    # them is shell-quoted: a directory name must never become code.
    print("Demo work created. It is generated audio, free of copyright.")
    print(f"  title:   {clean_terminal(manifest.title)}")
    print(f"  author:  {clean_terminal(manifest.author)}")
    print(f"  work id: {manifest.work_id}")
    print(f"  size:    {format_bytes(manifest.total_size_bytes)}")
    print(f"  length:  {format_duration(manifest.total_duration_seconds)}")
    print(f"  stored in: {quoted_path(out)} (manifest.json plus chunks/)")
    print()
    print("Serve it to other people (volunteer node):")
    print(f"  python3 -m cypheraudio serve --root {quoted_path(out)} --port 8765")
    if written:
        transcript_ref = f"{quoted_path(out)}/transcripts/{written[0].name}"
        print(f"  transcripts: {transcript_ref} "
              "(searchable text, in Portuguese)")
        print("Search the transcript and jump to the minute:")
        print("  python3 -m cypheraudio transcript-search "
              f"{transcript_ref} conhecimento")
    print("Check it any time:")
    print("  python3 -m cypheraudio verify "
          f"{quoted_path(out)}/manifest.json")
    print("Play it: hear this exact work by turning its verified chunks")
    print("back into playable audio files, then open one in the offline")
    print("player (web/index.html, \u201cChoose audio\u201d):")
    print(
        "  python3 -m cypheraudio export-audio "
        f"{quoted_path(out)}/manifest.json "
        f"--root {quoted_path(out)} --out-dir demo-audio"
    )
    print("  (extract-audio is the same command under its other name.)")
    print("Hand a friend a bundle file:")
    print(
        "  python3 -m cypheraudio bundle-export "
        f"{quoted_path(out)}/manifest.json "
        f"--root {quoted_path(out)} --out demo.zip"
    )
    return 0


def _require_demo_chunks(manifest, chunks: dict[str, bytes]) -> None:
    wanted = {h for chapter in manifest.chapters for h in chapter.chunk_hashes}
    missing = sorted(wanted - set(chunks))
    if missing:
        raise ValueError(
            "demo generator returned a manifest without its audio chunks "
            f"({len(missing)} missing); cannot store an unplayable demo"
        )


def _transcripts_of(result: Any) -> dict[str, str]:
    """Chapter-id -> WebVTT text from a demo/bundle result, if present."""
    raw = result.get("transcripts") if isinstance(result, dict) else getattr(
        result, "transcripts", None
    )
    if not isinstance(raw, dict):
        return {}
    return {str(k): v for k, v in raw.items() if isinstance(v, str)}


def _safe_chapter_id(chapter_id: str) -> bool:
    return (
        bool(chapter_id)
        and "/" not in chapter_id
        and "\\" not in chapter_id
        and chapter_id not in (".", "..")
        and not chapter_id.startswith(".")
        and clean_terminal(chapter_id) == chapter_id
    )


def _check_transcript_targets(transcripts: dict[str, str], root: Path) -> None:
    """Refuse planted symlinks where transcripts would be written."""
    folder = root / "transcripts"
    _refuse_symlink(folder, "transcripts directory")
    for chapter_id in transcripts:
        if _safe_chapter_id(chapter_id):
            _refuse_symlink(
                folder / f"{chapter_id}.vtt", "transcript file"
            )


def _write_transcripts(transcripts: dict[str, str], root: Path) -> list[Path]:
    """Write transcripts/<chapter-id>.vtt under root; skip unsafe ids.

    A symlink planted at the folder or at a transcript file is
    refused, never followed: importing a bundle or making a demo must
    not write through it into some other file.
    """
    _check_transcript_targets(transcripts, root)
    written = []
    for chapter_id, text in sorted(transcripts.items()):
        if not _safe_chapter_id(chapter_id):
            continue
        folder = root / "transcripts"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{chapter_id}.vtt"
        _write_text_safely(path, text, "transcript file")
        written.append(path)
    return written



# ---------------------------------------------------------------------------
# Transcripts as content-addressed chunks
#
# A chapter's transcript_hash is the SHA-256 of its WebVTT bytes, so the
# transcript is stored twice: as the loose transcripts/<chapter-id>.vtt
# file people can open and search, and as a chunk under that hash in
# chunks/. The chunk copy is what makes transcripts replicate: a
# volunteer node serves /chunks/<transcript_hash> exactly like audio,
# and fetch/verify/export/bundle-export accept either copy (always
# hash-checked) and heal the missing one. Without the chunk copy a
# second node could fetch every audio chunk and still fail verify
# with the origin off, because the declared transcript never travelled.
# ---------------------------------------------------------------------------


def _store_transcript_chunk(root: Path, transcript_hash: str, data: bytes) -> None:
    """Store transcript bytes under their hash in the chunk store."""
    from .node import MAX_CHUNK_BYTES, NodeStore

    if len(data) > MAX_CHUNK_BYTES:
        raise ValueError(
            f"transcript is {len(data)} bytes, over the "
            f"{MAX_CHUNK_BYTES}-byte chunk limit; it cannot replicate "
            "as one chunk yet"
        )
    NodeStore(root).put_chunk(transcript_hash, data)  # hash-verified


def _sync_transcripts(manifest, transcripts: dict[str, str], root: Path):
    """Write loose transcripts and their chunk copies; report gaps.

    Returns ``(written_paths, missing_chapter_ids)`` where missing are
    chapters whose manifest declares a transcript_hash but no
    transcript text was supplied or found loose on disk. A supplied
    transcript that does not hash to the manifest is refused, never
    stored under a hash it does not have.
    """
    from .manifest import sha256_hex

    written = _write_transcripts(transcripts, root)
    missing = []
    for chapter in manifest.chapters:
        if chapter.transcript_hash is None:
            continue
        text = transcripts.get(chapter.id)
        if text is None and _safe_chapter_id(chapter.id):
            candidate = root / "transcripts" / f"{chapter.id}.vtt"
            if candidate.is_file() and not candidate.is_symlink():
                text = candidate.read_text(encoding="utf-8")
        if text is None:
            missing.append(chapter.id)
            continue
        data = text.encode("utf-8")
        if sha256_hex(data) != chapter.transcript_hash:
            raise ValueError(
                f"transcript for chapter {chapter.id!r} does not match "
                "the manifest transcript_hash; refusing to store it"
            )
        _store_transcript_chunk(root, chapter.transcript_hash, data)
    return written, missing


def _warn_missing_transcripts(missing: list[str], root: Path) -> None:
    if missing:
        print(
            "warning: this work declares transcript(s) for chapter(s) "
            + ", ".join(clean_terminal(c) for c in missing)
            + f" but none arrived in {root}; the work is incomplete "
            "until they are fetched or imported (verify will say so).",
            file=sys.stderr,
        )


def _read_transcript(chapter, root: Path, store, materialize: bool = True):
    """Hash-checked transcript text for a chapter, or None if absent.

    Accepts the loose transcripts/<id>.vtt file or the chunk stored
    under transcript_hash, whichever is present, and heals the other
    copy (best effort for the chunk copy, so a read-only node still
    verifies). A present-but-wrong loose file and a corrupted chunk
    are errors, never silently replaced or returned.
    """
    from .manifest import sha256_hex

    if chapter.transcript_hash is None:
        return None
    if not _safe_chapter_id(chapter.id):
        raise ValueError(
            f"chapter id {chapter.id!r} is not safe to look up "
            "a transcript file by"
        )
    candidate = root / "transcripts" / f"{chapter.id}.vtt"
    if candidate.is_symlink():
        raise ValueError(
            f"refusing to read transcript through a symlink: {candidate}"
        )
    if candidate.is_file():
        data = candidate.read_bytes()
        if sha256_hex(data) != chapter.transcript_hash:
            raise ValueError(
                f"transcript for chapter {chapter.id!r} does not "
                "match the manifest transcript_hash"
            )
        # A stored chunk copy that exists must itself verify: healing
        # over a corrupted chunk would hide corruption from verify.
        if store.get_chunk(chapter.transcript_hash) is None:
            try:
                _store_transcript_chunk(root, chapter.transcript_hash, data)
            except (ValueError, OSError):
                pass  # healing is best effort; the loose copy verified
        return data.decode("utf-8")
    data = store.get_chunk(chapter.transcript_hash)  # raises if corrupted
    if data is None:
        return None
    text = data.decode("utf-8")  # hash already checked by get_chunk
    if materialize:
        _write_transcripts({chapter.id: text}, root)
    return text


# VOX carries public-domain and openly licensed audio only. The
# ingest license must be one of these (case and spacing forgiven);
# "all rights reserved", NC/ND variants, and invented labels are
# refused before anything is stored, not catalogued on trust.
_ALLOWED_INGEST_LICENSES = frozenset({
    "public-domain",
    "public domain",
    "cc0",
    "cc0-1.0",
    "cc-by",
    "cc-by-4.0",
    "cc-by-sa",
    "cc-by-sa-4.0",
})


#: One chapter is read into memory to be chunked, so its size is
#: bounded up front (the same total a bundle may carry). A longer
#: recording is ingested as several chapters/files instead of
#: exhausting a cheap phone's memory without a word.
_MAX_INGEST_BYTES = 512_000_000


def cmd_ingest(args: argparse.Namespace) -> int:
    from .audio_probe import probe_bytes
    from .chunks import split_bytes
    from .manifest import Chapter, WorkManifest, sha256_hex

    license_value = " ".join(str(args.license).split())
    if license_value.casefold() not in _ALLOWED_INGEST_LICENSES:
        raise ValueError(
            f"license {clean_terminal(license_value)!r} is not one VOX "
            "carries; use public-domain, CC0, CC-BY, or CC-BY-SA for "
            "audio you have the right to share"
        )

    # An optional transcript is born with the work or not at all:
    # checked before anything is stored (an .srt converted to
    # WebVTT first, a .vtt kept byte for byte), its hash in the
    # manifest, the stored bytes as a chunk (and the loose .vtt a
    # person can open). An existing work never gains one here -- that would
    # change its identity under everyone holding it; ingesting the
    # audio again with the text is a new work. The hash proves the
    # bytes chosen, never that the text matches the audio.
    transcript = None
    transcript_kind = None
    if getattr(args, "transcript", None):
        from .transcript import (MAX_TRANSCRIPT_BYTES, WebVTTError,
                                 checked_transcript)

        vtt_path = Path(args.transcript)
        if not vtt_path.is_file():
            raise ValueError(f"transcript file not found: {vtt_path}")
        if vtt_path.stat().st_size > MAX_TRANSCRIPT_BYTES:
            raise ValueError(
                f"transcript {vtt_path} is over the "
                f"{MAX_TRANSCRIPT_BYTES}-byte limit for one chapter. "
                "Nothing was stored"
            )
        try:
            transcript, transcript_kind = checked_transcript(
                vtt_path.read_bytes())
        except WebVTTError as exc:
            raise ValueError(
                f"transcript {vtt_path}: {exc}. Nothing was stored; "
                "fix the transcript (WebVTT .vtt or SRT .srt, "
                "UTF-8 or Windows-1252, every end at or after its "
                "start, at least "
                "one spoken line) or drop --transcript and try again"
            ) from None

    source = Path(args.file)
    if not source.is_file():
        raise ValueError(f"audio file not found: {source}")
    if source.stat().st_size > _MAX_INGEST_BYTES:
        raise ValueError(
            f"audio file {source} is too large for one chapter "
            f"(over {_MAX_INGEST_BYTES // 1_000_000} MB); split the "
            "recording into chapters and ingest each one"
        )
    data = source.read_bytes()
    if not data:
        raise ValueError(f"audio file is empty: {source}")

    # Probe the bytes already read: probing the file again would hold
    # a second full copy of a long recording in memory.
    info = probe_bytes(data)
    detected = getattr(info, "format", "unknown")
    if detected == "unknown":
        # A duration override cannot turn foreign bytes into audio.
        raise ValueError(
            f"could not recognize {source} as WAV, MP3, Ogg, FLAC, "
            "AAC, M4A, or WebM "
            "audio from its contents; convert it to one of those first"
        )
    probed = getattr(info, "duration_seconds", None)
    override = args.duration_seconds
    if override is not None and (
        not math.isfinite(override) or override <= 0
    ):
        raise ValueError("--duration-seconds must be a positive number")
    if probed is not None and probed > 0:
        if override is not None:
            tolerance = max(2.0, probed * 0.10)
            if abs(override - probed) > tolerance:
                raise ValueError(
                    f"--duration-seconds {override:g} contradicts the "
                    f"file itself, which plays {probed:.1f} seconds; "
                    "the manifest must tell the truth about the audio"
                )
        duration = float(probed)
    elif override is not None:
        duration = float(override)
    else:
        raise ValueError(
            f"could not tell how long {source} plays "
            f"(detected format: {detected}); "
            "pass --duration-seconds with the length in seconds"
        )

    pieces = split_bytes(data)
    hashes = [sha256_hex(piece) for piece in pieces]
    chapter = Chapter(
        id="chapter-1",
        title=args.chapter_title or args.title,
        start_seconds=0.0,
        duration_seconds=float(duration),
        chunk_hashes=hashes,
        size_bytes=len(data),
        language=args.language,
        transcript_hash=sha256_hex(transcript)
        if transcript is not None else None,
    )
    manifest = WorkManifest(
        title=args.title,
        author=args.author,
        language=args.language,
        license=license_value,
        chapters=[chapter],
        description=args.description or "",
        created_at=args.created_at or "",
    )
    manifest.validate()
    chunks = dict(zip(hashes, pieces))
    if transcript is not None:
        # A planted symlink where the loose .vtt would land refuses
        # the ingest before a single chunk is stored.
        _check_transcript_targets({chapter.id: ""}, Path(args.out))
        chunks[chapter.transcript_hash] = transcript
    manifest_path = store_work(manifest, chunks, args.out)
    if transcript is not None:
        _sync_transcripts(
            manifest, {chapter.id: transcript.decode("utf-8")},
            Path(args.out))

    print(f"Added: {clean_terminal(manifest.title)} "
          f"by {clean_terminal(manifest.author)}")
    print(f"  work id:  {manifest.work_id}")
    print(f"  size:     {format_bytes(len(data))} in {len(pieces)} chunk(s)")
    print(f"  duration: {format_duration(float(duration))}")
    print(f"  format:   {detected}")
    if transcript is not None:
        how = ("SRT converted to WebVTT, checked, and born with "
               "the work -- the hash proves the converted "
               "transcript stored, never that the text matches "
               "the audio"
               if transcript_kind == "srt" else
               "WebVTT checked and born with the work")
        print(f"  transcript: {how} "
              f"({quoted_path(args.out)}/transcripts/{chapter.id}.vtt, "
              "and a chunk that replicates with it)")
    print(f"  manifest: {quoted_path(manifest_path)}")
    print(f"  stored in: {quoted_path(args.out)} (serve it with: "
          f"python3 -m cypheraudio serve --root {quoted_path(args.out)})")
    return 0


def _node_root_for_manifest(manifest_path: Path) -> Path | None:
    """The node directory holding this manifest's chunks, if present.

    Accepts ``<root>/manifest.json`` and ``<root>/manifests/<id>.json``.
    Returns ``None`` for a manifest copied on its own, whose audio
    simply is not here to check.
    """
    parent = manifest_path.parent
    if (parent / "chunks").is_dir():
        return parent
    if parent.name == "manifests" and (parent.parent / "chunks").is_dir():
        return parent.parent
    return None


def _check_stored_chunks(manifest, root: Path) -> tuple[int, int]:
    """Hash every stored chunk the manifest names.

    Returns ``(audio_chunk_count, transcript_count)``.

    Missing or corrupted audio is an error, never a quiet OK: the
    manual sends people to ``verify`` precisely to learn whether the
    work on this device is complete and unaltered.
    """
    import hashlib

    wanted = {
        chunk_hash
        for chapter in manifest.chapters
        for chunk_hash in chapter.chunk_hashes
    }
    missing, corrupted, sizes = [], [], {}
    for chunk_hash in sorted(wanted):
        path = root / "chunks" / chunk_hash
        if path.is_symlink() or not path.is_file():
            missing.append(chunk_hash)
            continue
        digest = hashlib.sha256()
        size = 0
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(65536), b""):
                digest.update(block)
                size += len(block)
        sizes[chunk_hash] = size
        if digest.hexdigest() != chunk_hash:
            corrupted.append(chunk_hash)
    if missing or corrupted:
        parts = []
        if missing:
            parts.append(f"{len(missing)} chunk(s) missing")
        if corrupted:
            parts.append(f"{len(corrupted)} chunk(s) corrupted")
        raise ValueError(
            "stored audio is incomplete: " + ", ".join(parts) +
            f" under {root / 'chunks'}; fetch or import a clean copy "
            "before trusting this work"
        )
    for chapter in manifest.chapters:
        actual = sum(sizes[h] for h in chapter.chunk_hashes)
        if actual != chapter.size_bytes:
            raise ValueError(
                f"chapter {chapter.id!r} declares {chapter.size_bytes} "
                f"bytes but its stored chunks add up to {actual}"
            )
    # Declared transcripts are part of completeness too: accept the
    # loose file or the chunk under transcript_hash, hash-checked.
    from .node import NodeStore

    store = NodeStore(root)
    transcript_count = 0
    for chapter in manifest.chapters:
        if chapter.transcript_hash is None:
            continue
        if _read_transcript(chapter, root, store) is None:
            raise ValueError(
                f"transcript for chapter {chapter.id!r} is missing "
                f"from {root} (neither transcripts/{chapter.id}.vtt "
                "nor its chunk); the work is incomplete -- fetch it "
                "from a node that has it"
            )
        transcript_count += 1
    return len(wanted), transcript_count
def _audio_extension(data: bytes) -> str:
    """File extension from the audio bytes themselves, never the name."""
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return ".wav"
    if data[:4] == b"OggS":
        return ".ogg"
    if data[:4] == b"fLaC":
        return ".flac"
    if data[4:8] == b"ftyp":
        return ".m4a"
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return ".webm"
    if len(data) >= 2 and data[0] == 0xFF and (data[1] & 0xF6) == 0xF0:
        return ".aac"  # ADTS before MP3: its sync matches MP3's too.
    if data[:3] == b"ID3" or (
        len(data) >= 2 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0
    ):
        return ".mp3"
    return ".bin"


def _read_verified_work(manifest, root: Path):
    """Return [(chapter, audio_bytes, transcript_text_or_None), ...].

    Every chunk is read through NodeStore, which re-hashes the bytes
    on disk, and each chapter must add up to its declared size. A
    declared transcript must be present and hash to the manifest.
    Nothing is written by this helper, so callers can check the whole
    work before producing any output file.
    """
    from .node import NodeStore

    store = NodeStore(root)
    chapters = []
    missing = []
    for chapter in manifest.chapters:
        pieces = []
        for chunk_hash in chapter.chunk_hashes:
            data = store.get_chunk(chunk_hash)  # raises if corrupted
            if data is None:
                missing.append(chunk_hash)
            else:
                pieces.append(data)
        if missing:
            continue
        audio = b"".join(pieces)
        if len(audio) != chapter.size_bytes:
            raise ValueError(
                f"chapter {chapter.id!r} declares {chapter.size_bytes} "
                f"bytes but its chunks add up to {len(audio)}; "
                "the stored work does not match its manifest"
            )
        transcript = None
        if chapter.transcript_hash is not None:
            # Loose file or chunk under transcript_hash, hash-checked;
            # the missing copy is healed so this node can serve and
            # export the transcript onwards.
            transcript = _read_transcript(chapter, root, store)
            if transcript is None:
                raise ValueError(
                    f"transcript for chapter {chapter.id!r} is missing "
                    f"from {root} (neither transcripts/{chapter.id}.vtt "
                    "nor its chunk); the work is incomplete -- fetch "
                    "it from a node that has it"
                )
        chapters.append((chapter, audio, transcript))
    if missing:
        raise ValueError(
            f"node {root} is missing {len(missing)} chunk(s) of this "
            "work; fetch or import them before listening or verifying"
        )
    return chapters


def cmd_verify(args: argparse.Namespace) -> int:
    manifest, declared = load_manifest(args.manifest)
    work_id = manifest.work_id  # recomputed from the canonical JSON
    if declared is not None and declared != work_id:
        raise ValueError(
            f"work id mismatch: file declares {clean_terminal(declared)}, "
            f"but the manifest itself hashes to {work_id}"
        )
    chapters = None
    checked = None
    transcripts_checked = 0
    if getattr(args, "root", None):
        chapters = _read_verified_work(manifest, Path(args.root))
        checked = sum(len(c.chunk_hashes) for c, _a, _t in chapters)
        transcripts_checked = sum(1 for _c, _a, t in chapters if t is not None)
    else:
        inferred = _node_root_for_manifest(Path(args.manifest))
        if inferred is not None:
            checked, transcripts_checked = _check_stored_chunks(
                manifest, inferred
            )
    print("OK: manifest is valid.")
    print(f"  title:    {clean_terminal(manifest.title)}")
    print(f"  author:   {clean_terminal(manifest.author)}")
    print(f"  language: {clean_terminal(manifest.language)}")
    print(f"  license:  {clean_terminal(manifest.license)}")
    print(f"  chapters: {len(manifest.chapters)}")
    print(f"  size:     {format_bytes(manifest.total_size_bytes)}")
    print(f"  duration: {format_duration(manifest.total_duration_seconds)}")
    print(f"  work id:  {work_id}")
    if checked is not None:
        print(f"  audio:    {checked} chunk(s) present, every byte "
              "hash-verified against the manifest; the work is complete.")
        if transcripts_checked:
            print(f"  transcripts: {transcripts_checked} present, "
                  "hash-verified against the manifest.")
    else:
        print("  audio:    was not checked (manifest only, no chunks/ "
              "beside it); add --root node-data to verify it too.")
    return 0


def cmd_export_audio(args: argparse.Namespace) -> int:
    """Rebuild playable chapter files from a node's verified chunks.

    A node stores extensionless chunks, which no player can open.
    This is the bridge a listener needs after importing a bundle:
    hash-verified chunks in, ordinary audio files (plus transcripts)
    out, ready for the offline player's file picker.
    """
    manifest, _ = load_manifest(args.manifest)
    root = Path(args.root)
    out_dir = Path(args.out_dir)
    _refuse_symlink(out_dir, "output directory")
    chapters = _read_verified_work(manifest, root)
    planned: list[tuple[Path, bytes]] = []
    for index, (chapter, audio, transcript) in enumerate(chapters, 1):
        # Consistent zero-padded stems: an ingested "chapter-1" and a
        # demo "chapter-01" must not produce two naming schemes (or a
        # stale chapter-1.wav beside a fresh chapter-01.wav).
        numbered = re.fullmatch(r"chapter-(\d+)", chapter.id or "")
        if numbered:
            stem = f"chapter-{int(numbered.group(1)):02d}"
        elif _safe_chapter_id(chapter.id):
            stem = chapter.id
        else:
            stem = f"chapter-{index:02d}"
        planned.append((out_dir / f"{stem}{_audio_extension(audio)}", audio))
        if transcript is not None:
            planned.append(
                (out_dir / f"{stem}.vtt", transcript.encode("utf-8"))
            )
    names = [path.name for path, _data in planned]
    if len(set(names)) != len(names):
        raise ValueError("chapter ids would produce duplicate file names")
    if out_dir.is_dir():
        # Stale chapter files from another work/export: warn loudly,
        # never delete user files, never silently mix them in.
        stale = sorted(
            entry.name
            for entry in out_dir.iterdir()
            if entry.is_file()
            and re.fullmatch(r"chapter-.*\.(wav|vtt)", entry.name)
            and entry.name not in names
        )
        if stale:
            print(
                f"warning: {out_dir} already contains chapter file(s) "
                "that are not part of this export: "
                + ", ".join(stale)
                + ". They were left untouched; do not mistake them "
                "for chapters of this work.",
                file=sys.stderr,
            )
    for path, _data in planned:
        _refuse_symlink(path, "audio file")
        if path.exists():
            raise ValueError(
                f"refusing to overwrite existing file: {path}; "
                "choose a new --out-dir"
            )
    for path, data in planned:
        _write_bytes_new(path, data, "audio file")
    print(f"Playable audio written to {quoted_path(out_dir)}:")
    for (chapter, audio, transcript), (path, _data) in zip(
        chapters, [p for p in planned if p[0].suffix != ".vtt"]
    ):
        print(f"  {quoted_path(path)}  "
              f"({clean_terminal(chapter.title)}, {format_bytes(len(audio))})")
    print("Open the offline player (web/index.html), choose one of")
    print("these files with \u201cChoose audio\u201d, and press play. "
          "Every byte was")
    print("hash-verified against the manifest before writing.")
    return 0



# extract-audio is the same command as export-audio (two fronts named
# it independently; both names stay so manuals and habits keep working).
cmd_extract_audio = cmd_export_audio


def cmd_fetch(args: argparse.Namespace) -> int:
    """Fetch a whole work from a volunteer node into this node.

    Manifest first (its identity is its hash), then every audio chunk
    and every declared transcript chunk, each hash-verified before it
    is stored. Chunks already held are skipped, so re-running after a
    dropped connection resumes instead of starting over -- the cheap
    phone on a bad network is the design case. manifest.json only
    starts pointing at the work once everything is here and verified,
    so an interrupted fetch never leaves a pointer to an incomplete
    work; the chunks fetched so far stay for the resume.
    """
    import urllib.error

    from .node import MAX_CHUNK_BYTES, NodeStore, fetch_chunk, fetch_manifest

    if not math.isfinite(args.timeout) or args.timeout <= 0:
        raise ValueError("--timeout must be a positive number of seconds")
    root = Path(args.root)
    _refuse_symlink(root / "manifest.json", "manifest.json")
    _check_transcript_targets({}, root)
    try:
        manifest_dict = fetch_manifest(
            args.base_url, args.work_id, timeout=args.timeout
        )
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise ValueError(
                f"the node at {clean_terminal(args.base_url)} does not "
                f"have work {clean_terminal(args.work_id)}; check the "
                "work id, or ask another node"
            ) from None
        raise ValueError(
            f"the node at {clean_terminal(args.base_url)} answered "
            f"HTTP {exc.code}; try again or ask another node"
        ) from None
    manifest = _as_manifest(manifest_dict)
    if manifest.work_id != args.work_id:
        raise ValueError(
            f"manifest hashes to {manifest.work_id}, not "
            f"{clean_terminal(args.work_id)}; discarding it"
        )

    store = NodeStore(root)
    audio_hashes = list(dict.fromkeys(
        h for chapter in manifest.chapters for h in chapter.chunk_hashes
    ))
    transcript_hashes = {
        chapter.id: chapter.transcript_hash
        for chapter in manifest.chapters
        if chapter.transcript_hash is not None
    }
    wanted = list(dict.fromkeys(
        audio_hashes + list(transcript_hashes.values())
    ))
    # Refuse planted transcript symlinks before fetching anything.
    _check_transcript_targets(
        {chapter_id: "" for chapter_id in transcript_hashes}, root
    )
    fetched = already = 0
    for chunk_hash in wanted:
        try:
            existing = store.get_chunk(chunk_hash)
        except ValueError:
            existing = None  # corrupted local copy: refetch replaces it
        if existing is not None:
            already += 1
            continue
        kind = (
            "transcript" if chunk_hash in transcript_hashes.values()
            else "audio chunk"
        )
        try:
            data = fetch_chunk(args.base_url, chunk_hash, timeout=args.timeout)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise ValueError(
                    f"the node at {clean_terminal(args.base_url)} is "
                    f"missing the {kind} {chunk_hash} of this work, so "
                    "it cannot give you the complete work (an old node "
                    "may not carry transcripts as chunks yet). Nothing "
                    "was pointed at the incomplete work; chunks already "
                    "fetched stay in "
                    f"{quoted_path(root)} so re-running fetch resumes. "
                    "Try another node, or a bundle file."
                ) from None
            raise ValueError(
                f"the node at {clean_terminal(args.base_url)} answered "
                f"HTTP {exc.code} for the {kind} {chunk_hash}; "
                "re-running fetch resumes where it stopped"
            ) from None
        if len(data) > MAX_CHUNK_BYTES:
            raise ValueError(
                f"{kind} {chunk_hash} is {len(data)} bytes, over the "
                f"{MAX_CHUNK_BYTES}-byte chunk limit; refusing it"
            )
        store.put_chunk(chunk_hash, data)  # hash re-verified on store
        fetched += 1

    transcripts = {
        chapter_id: store.get_chunk(transcript_hash).decode("utf-8")
        for chapter_id, transcript_hash in transcript_hashes.items()
    }
    # Pointer last: only a complete, verified work becomes manifest.json.
    store_work(manifest, {}, root)
    written = _write_transcripts(transcripts, root)
    chapters = _read_verified_work(manifest, root)

    print(f"Fetched: {clean_terminal(manifest.title)} "
          f"by {clean_terminal(manifest.author)}")
    print(f"  work id:  {manifest.work_id}")
    print(f"  chunks:   {fetched} fetched, {already} already here, "
          f"{len(audio_hashes)} audio + {len(transcript_hashes)} "
          "transcript, every byte hash-verified")
    if written:
        print(f"  transcripts: {len(written)} file(s) in "
              f"{quoted_path(root)}/transcripts/")
    print(f"  stored in: {quoted_path(root)}; the work is complete "
          f"({len(chapters)} chapter(s)) and no longer needs the "
          "node it came from.")
    print("Check it any time:")
    print("  python3 -m cypheraudio verify "
          f"{quoted_path(root)}/manifest.json --root {quoted_path(root)}")
    print("Play it:")
    print("  python3 -m cypheraudio export-audio "
          f"{quoted_path(root)}/manifest.json --root {quoted_path(root)} "
          "--out-dir work-audio")
    print("Pass it on (volunteer node):")
    print(f"  python3 -m cypheraudio serve --root {quoted_path(root)} "
          "--port 8765")
    return 0



def _heal_transcript_chunks(root: Path, store) -> int:
    """Store loose transcripts as chunks for every work this node holds.

    Nodes created before transcripts replicated hold them only as
    loose files; serving such a node would hand out audio whose
    declared transcripts 404. Hash-checked and best effort per work:
    a corrupted manifest must not stop the node from serving the rest.
    """
    healed = 0
    for work_id in store.manifest_ids():
        try:
            manifest = _as_manifest(store.get_manifest(work_id))
        except (ValueError, OSError):
            continue
        for chapter in manifest.chapters:
            if chapter.transcript_hash is None:
                continue
            try:
                if store.get_chunk(chapter.transcript_hash) is not None:
                    continue
            except ValueError:
                pass  # corrupted chunk copy: replace from the loose file
            try:
                if _read_transcript(chapter, root, store) is not None:
                    healed += 1
            except (ValueError, OSError):
                continue
    return healed


def cmd_serve(args: argparse.Namespace) -> int:
    from .node import NodeStore, make_server

    if isinstance(args.port, bool) or not 1 <= args.port <= 65535:
        raise ValueError(
            f"port {clean_terminal(args.port)} is out of range; "
            "use a port between 1 and 65535"
        )
    if not str(args.host).strip():
        raise ValueError("host must not be empty")
    if args.max_store_mib <= 0:
        raise ValueError("--max-store-mib must be a positive number")
    store = NodeStore(args.root)
    healed = _heal_transcript_chunks(Path(args.root), store)
    if healed:
        print(f"  note: stored {healed} transcript(s) as chunks so "
              "they replicate to other nodes like the audio does.",
              flush=True)
    server = make_server(
        store, args.host, args.port,
        max_store_bytes=args.max_store_mib * 1024 * 1024,
    )
    host, port = server.server_address[:2]
    print(f"VOX node serving {quoted_path(args.root)}", flush=True)
    print(f"  address: http://{host}:{port}/", flush=True)
    print(f"  works:   {len(store.manifest_ids())} manifest(s), "
          f"{len(store.chunk_hashes())} chunk(s)", flush=True)
    if not store.manifest_ids():
        print("  note: this node holds no works yet. If you expected "
              "some, check --root points at the node directory where "
              "you ran demo, ingest, or bundle-import.", flush=True)
    if host in ("127.0.0.1", "localhost", "::1"):
        print("  note: reachable only from this device. To let other "
              "devices on your network fetch from it, restart with "
              "--host 0.0.0.0 (only on a network where that is "
              "acceptable to you).", flush=True)
    print("Press Ctrl+C to stop.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping node. Goodbye.")
    finally:
        server.server_close()
    return 0


def _bundle_module():
    try:
        from . import bundle
    except ImportError:
        raise ValueError(
            "bundles (cypheraudio.bundle) are not built yet"
        ) from None
    return bundle


def cmd_bundle_export(args: argparse.Namespace) -> int:
    from .node import NodeStore

    bundle = _bundle_module()
    manifest, _ = load_manifest(args.manifest)
    root = Path(args.root)
    store = NodeStore(root)
    out = Path(args.out)
    # Refuse to overwrite anything already there -- a victim file, the
    # manifest itself, or a symlink planted at the output path. The
    # bundle is built beside the destination and hard-linked into
    # place, so even a file appearing mid-export is not clobbered.
    if out.is_symlink() or out.exists():
        raise ValueError(
            f"refusing to overwrite existing file: {out}; "
            "choose a new bundle path"
        )
    if out.parent and str(out.parent) not in ("", "."):
        out.parent.mkdir(parents=True, exist_ok=True)
    chunks: dict[str, bytes] = {}
    missing = []
    for chapter in manifest.chapters:
        for chunk_hash in chapter.chunk_hashes:
            data = store.get_chunk(chunk_hash)  # hash-verified on read
            if data is None:
                missing.append(chunk_hash)
            else:
                chunks[chunk_hash] = data
    if missing:
        raise ValueError(
            f"node {root} is missing {len(missing)} chunk(s) of this work; "
            "fetch or ingest them before exporting a bundle"
        )
    transcripts = {}
    for chapter in manifest.chapters:
        if chapter.transcript_hash is None:
            continue
        # Loose file or chunk under transcript_hash, hash-checked.
        # An incomplete bundle must not silently propagate: whoever
        # imports it would get a work that fails verify, so refuse
        # here, where the gap can still be named and fixed.
        text = _read_transcript(chapter, root, store, materialize=False)
        if text is None:
            raise ValueError(
                f"refusing to export an incomplete bundle: transcript "
                f"for chapter {chapter.id!r} is missing from {root} "
                f"(neither transcripts/{chapter.id}.vtt nor its "
                "chunk); fetch or import it first, then export again"
            )
        transcripts[chapter.id] = text
    parent = out.parent if str(out.parent) not in ("", ".") else Path(".")
    fd, tmp_name = tempfile.mkstemp(
        dir=str(parent), prefix=".cypheraudio-export-", suffix=".tmp"
    )
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        summary = _call_with_named_args(
            bundle.export_bundle,
            {
                "chunks": chunks,
                "transcripts": transcripts or None,
                "catalog_dict": None,
                "catalog": None,
                "manifest": manifest,
                "manifest_dict": manifest.to_dict(),
                "manifest_path": Path(args.manifest),
                "work_id": manifest.work_id,
                "store": store,
                "chunk_store": store,
                "node_store": store,
                "root": root,
                "root_dir": root,
                "store_root": root,
                "out": tmp_path,
                "out_path": tmp_path,
                "output": tmp_path,
                "output_path": tmp_path,
                "destination": tmp_path,
                "dest": tmp_path,
                "path": tmp_path,
                "bundle_path": tmp_path,
                "zip_path": tmp_path,
            },
            "export_bundle",
        )
        try:
            os.link(tmp_path, out)
        except FileExistsError:
            raise ValueError(
                f"refusing to overwrite existing file: {out}; "
                "choose a new bundle path"
            ) from None
    finally:
        try:
            tmp_path.unlink()
        except OSError:
            pass
    if isinstance(summary, dict) and "path" in summary:
        summary = {**summary, "path": str(out)}
    print(f"Bundle written: {quoted_path(out)}")
    print(f"  work:    {clean_terminal(manifest.title)} ({manifest.work_id})")
    if out.is_file():
        print(f"  size:    {format_bytes(out.stat().st_size)}")
    for line in _summary_lines(summary):
        print(line)
    print("Give this file to anyone; they import it with bundle-import,")
    print("no server and no account needed.")
    return 0


def _validate_imported_bundle(manifest, chunks, transcripts, catalog) -> None:
    """Reject a bundle whose parts do not agree with each other.

    Runs before anything is written: a tampered signed catalog, a
    transcript that does not hash to the manifest's transcript_hash, or
    a chapter whose declared size_bytes is not the sum of its chunk
    lengths must never reach the node, not even partially.
    """
    from .manifest import sha256_hex

    for chapter in manifest.chapters:
        actual = sum(len(chunks[h]) for h in chapter.chunk_hashes)
        if actual != chapter.size_bytes:
            raise ValueError(
                f"chapter {chapter.id!r} declares {chapter.size_bytes} "
                f"bytes but its chunks add up to {actual}; refusing bundle"
            )
        text = transcripts.get(chapter.id)
        if text is not None and chapter.transcript_hash is not None:
            if sha256_hex(text.encode("utf-8")) != chapter.transcript_hash:
                raise ValueError(
                    f"transcript for chapter {chapter.id!r} does not match "
                    "the manifest transcript_hash; refusing bundle"
                )
    if catalog is not None:
        from .catalog import SignedCatalog

        if not isinstance(catalog, dict):
            raise ValueError("bundle catalog is not a signed catalog object")
        signed = SignedCatalog.from_dict(catalog)
        if not signed.verify():
            raise ValueError(
                "bundle catalog signature does not verify; refusing bundle"
            )


def cmd_bundle_import(args: argparse.Namespace) -> int:
    from .node import NodeStore

    bundle = _bundle_module()
    source = Path(args.bundle)
    if not source.is_file():
        raise ValueError(f"bundle file not found: {source}")
    root = Path(args.root)
    # Nothing is created or written until the bundle is fully verified.
    result = _call_with_named_args(
        bundle.import_bundle,
        {
            "bundle": source,
            "bundle_path": source,
            "path": source,
            "file": source,
            "source": source,
            "zip_path": source,
            "store": None,
            "chunk_store": None,
            "node_store": None,
            "root": root,
            "root_dir": root,
            "store_root": root,
            "destination": root,
            "dest": root,
            "out": root,
            "out_dir": root,
        },
        "import_bundle",
    )
    # No success line yet: storing can still fail (for example --root
    # is a file), and a hurried reader must never see "imported" for
    # a bundle that did not land.
    if isinstance(result, dict) and "manifest" in result:
        # import_bundle verifies and returns the contents; storing them
        # into the node (hash-checked again) is this command's job.
        manifest = _as_manifest(result["manifest"])
        chunks = _chunk_map(result.get("chunks"))
        _require_demo_chunks(manifest, chunks)
        transcripts = _transcripts_of(result)
        _validate_imported_bundle(
            manifest, chunks, transcripts, result.get("catalog")
        )
        if isinstance(result.get("catalog"), dict):
            _refuse_symlink(root / "catalog.json", "catalog.json")
        _check_transcript_targets(transcripts, root)
        store = NodeStore(root)
        store_work(manifest, chunks, root)
        written, missing_t = _sync_transcripts(manifest, transcripts, root)
        _warn_missing_transcripts(missing_t, root)
        if isinstance(result.get("catalog"), dict):
            _write_text_safely(
                root / "catalog.json",
                json.dumps(result["catalog"], ensure_ascii=False, indent=2)
                + "\n",
                "catalog.json",
            )
            print("  catalog: catalog.json")
        print(f"Bundle imported into {quoted_path(root)}.")
        print(f"  work:    {clean_terminal(manifest.title)} "
              f"by {clean_terminal(manifest.author)}")
        print(f"  work id: {manifest.work_id}")
        print(f"  chunks:  {len(chunks)} stored, all hash-verified")
        if written:
            print(f"  transcripts: {len(written)} file(s) in transcripts/")
    else:
        store = NodeStore(root)
        print(f"Bundle imported into {quoted_path(root)}.")
        for line in _summary_lines(result):
            print(line)
    print("  To listen, rebuild playable chapter files:")
    print(
        "  python3 -m cypheraudio export-audio "
        f"{quoted_path(root)}/manifest.json --root {quoted_path(root)} "
        "--out-dir work-audio"
    )
    print("  (extract-audio is the same command under its other name; "
          "open a file in web/index.html, \u201cChoose audio\u201d.)")
    return 0


def _cue_start(cue: Any) -> float:
    for name in ("start_seconds", "start", "start_time", "begin"):
        value = getattr(cue, name, None)
        if isinstance(value, (int, float)):
            return float(value)
    if isinstance(cue, dict):
        for name in ("start_seconds", "start", "start_time", "begin"):
            if isinstance(cue.get(name), (int, float)):
                return float(cue[name])
    if isinstance(cue, (list, tuple)) and cue and isinstance(cue[0], (int, float)):
        return float(cue[0])
    return 0.0


def _cue_text(cue: Any) -> str:
    value = getattr(cue, "text", None)
    if isinstance(value, str):
        return value
    if isinstance(cue, dict) and isinstance(cue.get("text"), str):
        return cue["text"]
    if isinstance(cue, (list, tuple)):
        for item in reversed(cue):
            if isinstance(item, str):
                return item
            if hasattr(item, "text"):
                return str(item.text)
    return str(cue)


def _clean_transcript_text(text: str) -> str:
    """Strip terminal escapes from transcript text, keeping line breaks.

    Escape sequences are removed whole; other control and bidi
    characters become spaces. Newlines and tabs survive because the
    WebVTT structure depends on them.
    """
    out = []
    index = 0
    while index < len(text):
        char = text[index]
        if char == "\x1b":
            # Skip a CSI/OSC escape sequence if one follows.
            index += 1
            if index < len(text) and text[index] == "[":
                index += 1
                while index < len(text) and not ("@" <= text[index] <= "~"):
                    index += 1
                index += 1
            elif index < len(text) and text[index] == "]":
                while index < len(text) and text[index] not in "\x07\x1b":
                    index += 1
                index += 1
            continue
        if char in "\n\t\r" or ord(char) not in _FORBIDDEN_TERMINAL:
            out.append(char)
        else:
            out.append(" ")
        index += 1
    return "".join(out)


def cmd_transcript_search(args: argparse.Namespace) -> int:
    try:
        from . import transcript
    except ImportError:
        raise ValueError(
            "transcript search (cypheraudio.transcript) is not built yet"
        ) from None

    source = Path(args.file)
    if not source.is_file():
        raise ValueError(f"transcript file not found: {source}")
    if source.stat().st_size > 32 * 1024 * 1024:
        raise ValueError(f"transcript file {source} is implausibly large")
    # The same decoder ingest uses: UTF-8 exactly, a plausible
    # Windows-1252 subtitle read as its words -- never the old
    # errors="replace", which turned every accent into U+FFFD and
    # then answered "no matches" for words plainly in the file.
    try:
        decoded, _encoding = transcript.decode_transcript(
            source.read_bytes())
    except ValueError:
        raise ValueError(
            f"transcript file {source} is not UTF-8 or "
            "Windows-1252 text; save it as UTF-8 and try again"
        ) from None
    text = _clean_transcript_text(decoded)
    query = " ".join(args.query).strip()
    if not query:
        raise ValueError("give a word or phrase to search for")

    if source.suffix.lower() == ".srt" and hasattr(transcript, "parse_srt"):
        cues = transcript.parse_srt(text)
    else:
        cues = transcript.parse_vtt(text)

    if hasattr(transcript, "search"):
        results = _call_with_named_args(
            transcript.search,
            {"cues": cues, "query": query, "text": query, "needle": query,
             "term": query, "phrase": query},
            "transcript search",
        )
    else:  # fall back to a plain substring scan over the cues
        needle = query.casefold()
        results = [c for c in cues if needle in _cue_text(c).casefold()]

    results = list(results or [])
    if not results:
        print(f'No matches for "{clean_terminal(query)}" '
              f"in {quoted_path(source)}.")
        return 0
    format_ts = getattr(transcript, "format_timestamp", None)
    for result in results:
        cue = result[0] if isinstance(result, (list, tuple)) and result and \
            hasattr(result[0], "text") else result
        start = _cue_start(cue)
        stamp = format_ts(start) if callable(format_ts) else format_duration(start)
        print(f"[{clean_terminal(stamp)}] "
              f"{clean_terminal(_cue_text(cue).strip())}")
    print(f"{len(results)} match(es) for \"{clean_terminal(query)}\". "
          "Jump to that minute in the player to hear it.")
    return 0


def cmd_catalog_search(args: argparse.Namespace) -> int:
    from .catalog import SignedCatalog

    data = load_json_file(args.catalog, "catalog")
    catalog = SignedCatalog.from_dict(data)
    query = " ".join(args.query).strip()

    # A present-but-invalid signature is forgery evidence: refuse the
    # catalog outright instead of printing its entries with a warning
    # a script (or a hurried person) will miss. An unsigned catalog is
    # still searchable, labelled as unsigned.
    if getattr(catalog, "signature", ""):
        try:
            valid = bool(catalog.verify())
        except Exception:
            valid = False
        if not valid:
            raise ValueError(
                "catalog signature does not verify; refusing to "
                "search a forged or tampered catalog"
            )
        signed = "signature OK"
    else:
        signed = "unsigned catalog"

    entries = catalog.search(query)
    curator = getattr(catalog, "curator_name", "")
    print(f"Catalog by {clean_terminal(curator)} ({signed}).")
    if not entries:
        print(f'No works match "{clean_terminal(query)}".')
        return 0
    for entry in entries:
        print(f"- {clean_terminal(entry.title)} — "
              f"{clean_terminal(entry.author)} "
              f"[{clean_terminal(entry.language)}] "
              f"({entry.chapter_count} chapter(s), "
              f"{format_bytes(entry.total_size_bytes)})")
        print(f"  work id: {clean_terminal(entry.work_id)}  "
              f"license: {clean_terminal(entry.license)}")
    print(f"{len(entries)} work(s) match \"{clean_terminal(query)}\".")
    return 0


def cmd_sync_plan(args: argparse.Namespace) -> int:
    """Plan a selective sync from a catalog: which works a policy
    would replicate, which it skips and why. Downloads nothing; the
    plan's SHA-256 lets two shelves compare plans exactly."""
    from .catalog import SignedCatalog
    from .sync_policy import SyncPolicy, select_works

    data = load_json_file(args.catalog, "catalog")
    catalog = SignedCatalog.from_dict(data)
    # Same discipline as catalog-search: a present-but-invalid
    # signature is forgery evidence, never a plan source.
    if getattr(catalog, "signature", ""):
        try:
            valid = bool(catalog.verify())
        except Exception:
            valid = False
        if not valid:
            raise ValueError(
                "catalog signature does not verify; refusing to "
                "plan from a forged or tampered catalog")
        signed = "signature OK"
    else:
        signed = "unsigned catalog"
    plan = select_works(catalog.entries, SyncPolicy(
        languages=tuple(args.language or ()),
        max_work_bytes=args.max_work_bytes,
        max_total_bytes=args.max_total_bytes,
        order=args.order))
    by_id = {e.work_id: e for e in catalog.entries}
    print(f"Catalog by {clean_terminal(catalog.curator_name)} "
          f"({signed}).")
    for work_id in plan["selected_work_ids"]:
        e = by_id[work_id]
        print(f"- {clean_terminal(e.title)} — "
              f"{clean_terminal(e.author)} "
              f"[{clean_terminal(e.language)}] "
              f"({e.chapter_count} chapter(s), "
              f"{format_bytes(e.total_size_bytes)})")
    reasons = {"language": "another language",
               "max_work_bytes": "over the per-work limit",
               "max_total_bytes": "over the total budget"}
    for item in plan["skipped"]:
        e = by_id[item["work_id"]]
        print(f"  skipped: {clean_terminal(e.title)} — "
              f"{reasons[item['reason']]}")
    print(f"{plan['selected_count']} work(s) selected, "
          f"{format_bytes(plan['selected_total_bytes'])} total.")
    print(f"plan sha256: {plan['sha256']}")
    return 0


def cmd_rendezvous(args: argparse.Namespace) -> int:
    """Run a meeting point (announcements + relay); see rendezvous.py."""
    from .rendezvous import serve_rendezvous

    if isinstance(args.port, bool) or not 1 <= args.port <= 65535:
        raise ValueError(
            f"port {clean_terminal(args.port)} is out of range; "
            "use a port between 1 and 65535")
    if not str(args.host).strip():
        raise ValueError("host must not be empty")
    return serve_rendezvous(args.host, args.port)


# ---------------------------------------------------------------------------
# Parser and entry point
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    from . import __version__

    parser = argparse.ArgumentParser(
        prog="cypheraudio",
        description="CypherAudio (VOX): knowledge no one can silence. "
                    "LIV keeps the books; VOX speaks them.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"cypheraudio {__version__}",
    )
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")

    p = sub.add_parser("demo", help="create a copyright-free demo work")
    p.add_argument("--out", required=True, help="directory to store the demo in")
    p.set_defaults(func=cmd_demo)

    p = sub.add_parser("ingest", help="add an audio file as a one-chapter work")
    p.add_argument("file", help="audio file (WAV, MP3, Ogg, FLAC, AAC, M4A, WebM)")
    p.add_argument("--title", required=True, help="title of the work")
    p.add_argument("--author", required=True, help="author of the work")
    p.add_argument("--language", default="pt-BR",
                   help="language tag (default: pt-BR)")
    p.add_argument("--license", required=True,
                   help="license VOX carries: public-domain, CC0, "
                        "CC-BY, or CC-BY-SA")
    p.add_argument("--out", required=True, help="node directory to store into")
    p.add_argument("--chapter-title", default=None,
                   help="chapter title (default: the work title)")
    p.add_argument("--description", default=None, help="short description")
    p.add_argument("--duration-seconds", type=float, default=None,
                   help="length in seconds, if it cannot be detected")
    p.add_argument("--created-at", default=None,
                   help="creation timestamp text recorded in the manifest")
    p.add_argument("--transcript", default=None,
                   help="optional WebVTT (.vtt) or SRT (.srt) "
                        "transcript for this chapter, born with "
                        "the work (SRT is converted to WebVTT "
                        "first): its hash goes in the manifest and "
                        "the stored bytes replicate with the audio")
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("verify", help="check a manifest file and recompute its work id")
    p.add_argument("manifest", help="manifest JSON file")
    p.add_argument("--root", default=None,
                   help="node directory; also verify every stored "
                        "audio chunk byte against the manifest")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser(
        "export-audio",
        help="rebuild playable chapter audio files from verified chunks",
    )
    p.add_argument("manifest", help="manifest JSON file")
    p.add_argument("--root", required=True,
                   help="node directory holding the chunks")
    p.add_argument("--out-dir", required=True,
                   help="new directory to write chapter audio files into")
    p.set_defaults(func=cmd_export_audio)

    p = sub.add_parser("serve", help="serve a node directory to other people")
    p.add_argument("--root", required=True, help="node directory to serve")
    p.add_argument("--port", type=int, default=8765, help="port (default: 8765)")
    p.add_argument("--host", default="127.0.0.1",
                   help="address to listen on (default: 127.0.0.1)")
    p.add_argument("--max-store-mib", type=int, default=1024,
                   help="cap on total stored MiB remote uploads may "
                        "grow the node to (default: 1024)")
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser(
        "fetch",
        help="fetch a whole work (audio + transcripts) from a node",
    )
    p.add_argument("base_url", help="node address, e.g. http://192.168.0.10:8765")
    p.add_argument("work_id", help="work id (64 lowercase hex characters)")
    p.add_argument("--root", required=True,
                   help="node directory to fetch into")
    p.add_argument("--timeout", type=float, default=10.0,
                   help="seconds to wait for the node (default: 10)")
    p.set_defaults(func=cmd_fetch)

    p = sub.add_parser("bundle-export",
                       help="pack a work into one file to hand to a friend")
    p.add_argument("manifest", help="manifest JSON file")
    p.add_argument("--root", required=True, help="node directory holding the chunks")
    p.add_argument("--out", required=True, help="bundle file to write (.zip)")
    p.set_defaults(func=cmd_bundle_export)

    p = sub.add_parser("bundle-import", help="import a bundle file into a node")
    p.add_argument("bundle", help="bundle file (.zip)")
    p.add_argument("--root", required=True, help="node directory to import into")
    p.set_defaults(func=cmd_bundle_import)

    p = sub.add_parser(
        "extract-audio",
        help="write a stored work as playable chapter audio files",
    )
    p.add_argument("manifest", help="manifest JSON file")
    p.add_argument("--root", required=True,
                   help="node directory holding the chunks")
    p.add_argument("--out-dir", required=True,
                   help="directory to write chapter audio files into")
    p.set_defaults(func=cmd_extract_audio)

    p = sub.add_parser("transcript-search",
                       help="search a transcript and jump to the minute")
    p.add_argument("file", help="transcript file (.vtt or .srt)")
    p.add_argument("query", nargs="+", help="word or phrase to find")
    p.set_defaults(func=cmd_transcript_search)

    p = sub.add_parser(
        "rendezvous",
        help="run a meeting point anyone can host: carries signed "
             "announcements and relays fetches for NATted shelves")
    p.add_argument("--port", type=int, default=8772,
                   help="port (default: 8772)")
    p.add_argument("--host", default="0.0.0.0",
                   help="address to listen on (default: 0.0.0.0)")
    p.set_defaults(func=cmd_rendezvous)

    p = sub.add_parser("catalog-search", help="search a curator catalog")
    p.add_argument("catalog", help="catalog JSON file")
    p.add_argument("query", nargs="+", help="word or phrase to find")
    p.set_defaults(func=cmd_catalog_search)

    p = sub.add_parser(
        "sync-plan",
        help="plan a selective sync: which works of a catalog a "
             "policy would replicate, and why the rest are skipped")
    p.add_argument("catalog", help="catalog JSON file")
    p.add_argument("--language", action="append",
                   help="accepted language (repeatable; default: all)")
    p.add_argument("--max-work-bytes", type=int,
                   help="largest single work to replicate, in bytes")
    p.add_argument("--max-total-bytes", type=int,
                   help="total storage budget, in bytes")
    p.add_argument("--order", default="smallest_first",
                   choices=("smallest_first", "fewest_chapters",
                            "work_id"),
                   help="selection order (default: smallest_first)")
    p.set_defaults(func=cmd_sync_plan)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run the VOX command line. Returns 0, 1, or 2 (see module docstring)."""
    parser = build_parser()
    args = parser.parse_args(argv)  # argparse exits 2 on a mistyped command
    if not getattr(args, "func", None):
        parser.print_help(sys.stderr)
        return 2
    try:
        return int(args.func(args))
    except BrokenPipeError:  # output piped into a closed reader
        return 0
    except RecursionError:
        print("error: input is nested too deeply", file=sys.stderr)
        return 1
    except (ValueError, OSError) as exc:
        print(f"error: {clean_terminal(exc)}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
