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
import sys
from pathlib import Path
from typing import Any, Optional, Sequence

__all__ = ["main", "build_parser"]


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


def load_json_file(path: str | Path, what: str) -> Any:
    """Read a JSON file, with plain-language errors."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ValueError(f"{what} file not found: {path}") from None
    except OSError as exc:
        raise ValueError(f"could not read {what} file {path}: {exc}") from exc
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{what} file {path} is not valid JSON: {exc}") from exc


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
    store = NodeStore(out)
    for chunk_hash, data in sorted(chunks.items()):
        store.put_chunk(chunk_hash, data)
    store.put_manifest(manifest.work_id, manifest.to_dict())
    manifest_path = out / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return manifest_path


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
        return [f"  {key}: {value}" for key, value in sorted(summary.items())]
    if hasattr(summary, "to_dict"):
        try:
            return _summary_lines(summary.to_dict())
        except Exception:
            pass
    if hasattr(summary, "__dict__") and vars(summary):
        return _summary_lines(vars(summary))
    return [f"  {summary}"]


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
        store_work(manifest, chunks, out)
    written = _write_transcripts(transcripts, out)

    print("Demo work created. It is generated audio, free of copyright.")
    print(f"  title:   {manifest.title}")
    print(f"  author:  {manifest.author}")
    print(f"  work id: {manifest.work_id}")
    print(f"  size:    {format_bytes(manifest.total_size_bytes)}")
    print(f"  length:  {format_duration(manifest.total_duration_seconds)}")
    print(f"  stored in: {out} (manifest.json plus chunks/)")
    print()
    print("Serve it to other people (volunteer node):")
    print(f"  python3 -m cypheraudio serve --root {out} --port 8765")
    if written:
        print(f"  transcripts: {written[0]} (searchable text, in Portuguese)")
        print("Search the transcript and jump to the minute:")
        print(f'  python3 -m cypheraudio transcript-search {written[0]} "conhecimento"')
    print("Check it any time:")
    print(f"  python3 -m cypheraudio verify {out / 'manifest.json'}")
    print("Play it: open the offline web player (web/index.html) and pick")
    print(f"the work id {manifest.work_id} from your node, or hand a friend")
    print("a bundle file:")
    print(
        f"  python3 -m cypheraudio bundle-export {out / 'manifest.json'} "
        f"--root {out} --out demo.zip"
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


def _write_transcripts(transcripts: dict[str, str], root: Path) -> list[Path]:
    """Write transcripts/<chapter-id>.vtt under root; skip unsafe ids."""
    written = []
    for chapter_id, text in sorted(transcripts.items()):
        if not chapter_id or "/" in chapter_id or "\\" in chapter_id \
                or chapter_id in (".", ".."):
            continue
        folder = root / "transcripts"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{chapter_id}.vtt"
        path.write_text(text, encoding="utf-8")
        written.append(path)
    return written


def cmd_ingest(args: argparse.Namespace) -> int:
    from .audio_probe import probe_file
    from .chunks import split_bytes
    from .manifest import Chapter, WorkManifest, sha256_hex

    source = Path(args.file)
    if not source.is_file():
        raise ValueError(f"audio file not found: {source}")
    data = source.read_bytes()
    if not data:
        raise ValueError(f"audio file is empty: {source}")

    info = probe_file(source)
    duration = args.duration_seconds
    if duration is None:
        duration = getattr(info, "duration_seconds", None)
    if duration is None or duration <= 0:
        raise ValueError(
            f"could not tell how long {source} plays "
            f"(detected format: {getattr(info, 'format', 'unknown')}); "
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
    )
    manifest = WorkManifest(
        title=args.title,
        author=args.author,
        language=args.language,
        license=args.license,
        chapters=[chapter],
        description=args.description or "",
        created_at=args.created_at or "",
    )
    manifest.validate()
    manifest_path = store_work(manifest, dict(zip(hashes, pieces)), args.out)

    print(f"Added: {manifest.title} by {manifest.author}")
    print(f"  work id:  {manifest.work_id}")
    print(f"  size:     {format_bytes(len(data))} in {len(pieces)} chunk(s)")
    print(f"  duration: {format_duration(float(duration))}")
    print(f"  format:   {getattr(info, 'format', 'unknown')}")
    print(f"  manifest: {manifest_path}")
    print(f"  stored in: {args.out} (serve it with: "
          f"python3 -m cypheraudio serve --root {args.out})")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    manifest, declared = load_manifest(args.manifest)
    work_id = manifest.work_id  # recomputed from the canonical JSON
    if declared is not None and declared != work_id:
        raise ValueError(
            f"work id mismatch: file declares {declared}, "
            f"but the manifest itself hashes to {work_id}"
        )
    print("OK: manifest is valid.")
    print(f"  title:    {manifest.title}")
    print(f"  author:   {manifest.author}")
    print(f"  language: {manifest.language}")
    print(f"  license:  {manifest.license}")
    print(f"  chapters: {len(manifest.chapters)}")
    print(f"  size:     {format_bytes(manifest.total_size_bytes)}")
    print(f"  duration: {format_duration(manifest.total_duration_seconds)}")
    print(f"  work id:  {work_id}")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    from .node import NodeStore, make_server

    store = NodeStore(args.root)
    server = make_server(store, args.host, args.port)
    host, port = server.server_address[:2]
    print(f"VOX node serving {args.root}")
    print(f"  address: http://{host}:{port}/")
    print(f"  works:   {len(store.manifest_ids())} manifest(s), "
          f"{len(store.chunk_hashes())} chunk(s)")
    print("Press Ctrl+C to stop.")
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
    transcript_dir = root / "transcripts"
    if transcript_dir.is_dir():
        for chapter in manifest.chapters:
            candidate = transcript_dir / f"{chapter.id}.vtt"
            if candidate.is_file():
                transcripts[chapter.id] = candidate.read_text(encoding="utf-8")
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
            "out": out,
            "out_path": out,
            "output": out,
            "output_path": out,
            "destination": out,
            "dest": out,
            "path": out,
            "bundle_path": out,
            "zip_path": out,
        },
        "export_bundle",
    )
    print(f"Bundle written: {out}")
    print(f"  work:    {manifest.title} ({manifest.work_id})")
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
    print(f"Bundle imported into {root}.")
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
        store = NodeStore(root)
        store_work(manifest, chunks, root)
        written = _write_transcripts(transcripts, root)
        if isinstance(result.get("catalog"), dict):
            (root / "catalog.json").write_text(
                json.dumps(result["catalog"], ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            print("  catalog: catalog.json")
        print(f"  work:    {manifest.title} by {manifest.author}")
        print(f"  work id: {manifest.work_id}")
        print(f"  chunks:  {len(chunks)} stored, all hash-verified")
        if written:
            print(f"  transcripts: {len(written)} file(s) in transcripts/")
    else:
        store = NodeStore(root)
        for line in _summary_lines(result):
            print(line)
    print(f"  node now holds {len(store.manifest_ids())} manifest(s) and "
          f"{len(store.chunk_hashes())} chunk(s).")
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
    text = source.read_text(encoding="utf-8", errors="replace")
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
        print(f'No matches for "{query}" in {source}.')
        return 0
    format_ts = getattr(transcript, "format_timestamp", None)
    for result in results:
        cue = result[0] if isinstance(result, (list, tuple)) and result and \
            hasattr(result[0], "text") else result
        start = _cue_start(cue)
        stamp = format_ts(start) if callable(format_ts) else format_duration(start)
        print(f"[{stamp}] {_cue_text(cue).strip()}")
    print(f"{len(results)} match(es) for \"{query}\". "
          "Jump to that minute in the player to hear it.")
    return 0


def cmd_catalog_search(args: argparse.Namespace) -> int:
    from .catalog import SignedCatalog

    data = load_json_file(args.catalog, "catalog")
    catalog = SignedCatalog.from_dict(data)
    query = " ".join(args.query).strip()
    entries = catalog.search(query)

    curator = getattr(catalog, "curator_name", "")
    if getattr(catalog, "signature", ""):
        try:
            signed = "signature OK" if catalog.verify() else "SIGNATURE INVALID"
        except Exception:
            signed = "signature could not be checked"
    else:
        signed = "unsigned catalog"
    print(f"Catalog by {curator} ({signed}).")
    if not entries:
        print(f'No works match "{query}".')
        return 0
    for entry in entries:
        print(f"- {entry.title} — {entry.author} [{entry.language}] "
              f"({entry.chapter_count} chapter(s), "
              f"{format_bytes(entry.total_size_bytes)})")
        print(f"  work id: {entry.work_id}  license: {entry.license}")
    print(f"{len(entries)} work(s) match \"{query}\".")
    return 0


# ---------------------------------------------------------------------------
# Parser and entry point
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cypheraudio",
        description="CypherAudio (VOX): knowledge no one can silence. "
                    "LIV keeps the books; VOX speaks them.",
    )
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")

    p = sub.add_parser("demo", help="create a copyright-free demo work")
    p.add_argument("--out", required=True, help="directory to store the demo in")
    p.set_defaults(func=cmd_demo)

    p = sub.add_parser("ingest", help="add an audio file as a one-chapter work")
    p.add_argument("file", help="audio file (WAV, MP3, Ogg, FLAC)")
    p.add_argument("--title", required=True, help="title of the work")
    p.add_argument("--author", required=True, help="author of the work")
    p.add_argument("--language", default="pt-BR",
                   help="language tag (default: pt-BR)")
    p.add_argument("--license", required=True,
                   help="license, e.g. 'public domain' or 'CC-BY-4.0'")
    p.add_argument("--out", required=True, help="node directory to store into")
    p.add_argument("--chapter-title", default=None,
                   help="chapter title (default: the work title)")
    p.add_argument("--description", default=None, help="short description")
    p.add_argument("--duration-seconds", type=float, default=None,
                   help="length in seconds, if it cannot be detected")
    p.add_argument("--created-at", default=None,
                   help="creation timestamp text recorded in the manifest")
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("verify", help="check a manifest file and recompute its work id")
    p.add_argument("manifest", help="manifest JSON file")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("serve", help="serve a node directory to other people")
    p.add_argument("--root", required=True, help="node directory to serve")
    p.add_argument("--port", type=int, default=8765, help="port (default: 8765)")
    p.add_argument("--host", default="127.0.0.1",
                   help="address to listen on (default: 127.0.0.1)")
    p.set_defaults(func=cmd_serve)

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

    p = sub.add_parser("transcript-search",
                       help="search a transcript and jump to the minute")
    p.add_argument("file", help="transcript file (.vtt or .srt)")
    p.add_argument("query", nargs="+", help="word or phrase to find")
    p.set_defaults(func=cmd_transcript_search)

    p = sub.add_parser("catalog-search", help="search a curator catalog")
    p.add_argument("catalog", help="catalog JSON file")
    p.add_argument("query", nargs="+", help="word or phrase to find")
    p.set_defaults(func=cmd_catalog_search)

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
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except BrokenPipeError:  # output piped into a closed reader
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
