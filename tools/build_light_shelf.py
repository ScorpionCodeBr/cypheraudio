#!/usr/bin/env python3
"""Build the light (weak-connection) copies of the public music shelf.

The shelf originals were measured at a median of 109 kbit/s and a
worst track of 363 kbit/s (2026-12-18): on a throttled prepaid or
weak 3G link of 50-100 kbit/s most tracks cannot sustain continuous
playback at all, however honest the player's waiting message is.
This tool derives, per track, an Opus copy at a nominal 40 kbit/s
(constrained VBR; the Ogg container adds about 1 kbit/s, so the
measured total is about 41 kbit/s) under ``site/audio-light/`` and
pins it in ``site/shelf.json`` with flat optional fields::

    light_file    "audio-light/<track id>.ogg"
    light_bytes   exact byte count
    light_sha256  exact SHA-256, hex
    light_kbps    40

No light fields means no light copy: a copy is kept only when it is
under 85% of the original's bytes, so a track that is already light
(the two old Brazilian recordings, about 36-38 kbit/s) stays as it
is instead of being re-encoded into something bigger or worse.

Rules that do not bend:

* Only full public domain or CC0 recordings are transcoded -- never
  CC BY, even with attribution, the same shelf policy as
  ``tools/fetch_music_shelf.py``.
* Every original is verified against its ``bytes``/``sha256`` pin in
  ``site/shelf.json`` BEFORE transcoding; one divergence refuses the
  whole run, so a light copy can never descend from unknown bytes.
* Metadata, chapters and cover art are dropped (``-map_metadata -1``,
  audio stream only); provenance lives in the shelf record, not in
  tags nobody checks.
* Every output is probed (one Opus stream, duration within 1.0 s of
  the shelf record -- Opus priming is milliseconds, so a second of
  drift already means something else went wrong) and decoded end to
  end without an error before it is pinned.
* ``-fflags +bitexact`` keeps the output byte-identical across runs
  of the same ffmpeg/libopus build (measured); a different encoder
  build may produce different bytes, which is exactly why the pins
  are rewritten from the files actually produced, never assumed.

What this tool deliberately does NOT touch: ``data/music_shelf.json``
and ``data/music_shelf.signature.json``. That signed catalog is the
record of the original quality -- the curator signature covers
``{shelf, tracks:[{id, sha256, bytes}]}`` of the originals, and there
is no signing step in this repository (the curator key lives outside
it). Light copies are derived, reproducible files pinned by SHA-256
in ``site/shelf.json``, served from the same site as the originals;
claiming the curator signature covered them would be false, so the
distinction is kept and tested (``tests/test_light_shelf_*.py``).
Re-running ``tools/fetch_music_shelf.py`` rewrites ``site/shelf.json``
without light fields; run this tool again afterwards.

Usage: python3 tools/build_light_shelf.py [--jobs N]
Requires ffmpeg and ffprobe with libopus on PATH.
"""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
SHELF = SITE / "shelf.json"
LIGHT_DIR = SITE / "audio-light"

LIGHT_KBPS = 40
KEEP_UNDER = 0.85  # of the original's bytes; else already light
DURATION_TOLERANCE_SECONDS = 1.0
ALLOWED_LICENSES = {"Public domain", "CC0"}
LIGHT_FIELDS = ("light_file", "light_bytes", "light_sha256", "light_kbps")
_ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")


class LightShelfError(RuntimeError):
    pass


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verified_original(track: dict) -> Path:
    """The track's original file, proven against its shelf pin."""
    track_id = track.get("id")
    if not isinstance(track_id, str) or not _ID.match(track_id):
        raise LightShelfError(f"unsafe track id {track_id!r}; refusing")
    if track.get("license") not in ALLOWED_LICENSES:
        raise LightShelfError(
            f"{track_id}: license {track.get('license')!r} is not full "
            "public domain or CC0; refusing to transcode it")
    rel = track.get("file")
    if not isinstance(rel, str) or not rel.startswith("audio/") \
            or ".." in Path(rel).parts or "\\" in rel:
        raise LightShelfError(f"{track_id}: unsafe file {rel!r}; refusing")
    path = SITE / rel
    if not path.is_file():
        raise LightShelfError(f"{track_id}: missing original {rel}")
    if path.stat().st_size != track.get("bytes") \
            or _sha256(path) != track.get("sha256"):
        raise LightShelfError(
            f"{track_id}: original bytes do not match the shelf.json "
            "pin; refusing to derive a light copy from unknown bytes")
    return path


def _run(command: list) -> subprocess.CompletedProcess:
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise LightShelfError(
            f"{command[0]} failed ({result.returncode}): "
            f"{result.stderr.strip()[-500:]}")
    return result


def probe_and_decode(path: Path, expected_seconds: float) -> float:
    """One Opus stream, honest duration, decodes end to end."""
    probed = json.loads(_run([
        "ffprobe", "-v", "error", "-show_streams", "-show_format",
        "-of", "json", str(path)]).stdout)
    streams = probed.get("streams") or []
    if len(streams) != 1 or streams[0].get("codec_name") != "opus" \
            or streams[0].get("codec_type") != "audio":
        raise LightShelfError(
            f"{path.name}: expected one Opus audio stream, got "
            f"{[(s.get('codec_type'), s.get('codec_name')) for s in streams]}")
    duration = float(probed["format"]["duration"])
    if abs(duration - expected_seconds) > DURATION_TOLERANCE_SECONDS:
        raise LightShelfError(
            f"{path.name}: duration {duration:.3f}s is more than "
            f"{DURATION_TOLERANCE_SECONDS}s from the shelf record "
            f"{expected_seconds}s; refusing to pin it")
    decoded = _run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path),
                    "-f", "null", "-"])
    if decoded.stderr.strip():
        raise LightShelfError(
            f"{path.name}: decoding reported errors: "
            f"{decoded.stderr.strip()[-500:]}")
    return duration


def build_one(track: dict, original: Path) -> dict | None:
    """Transcode, verify, and keep only a copy that is really lighter."""
    LIGHT_DIR.mkdir(parents=True, exist_ok=True)
    target = LIGHT_DIR / f"{track['id']}.ogg"
    scratch = LIGHT_DIR / f".{track['id']}.tmp.ogg"
    try:
        _run(["ffmpeg", "-nostdin", "-v", "error", "-y",
              "-threads", "1", "-i", str(original),
              "-map", "0:a:0", "-map_metadata", "-1",
              "-map_chapters", "-1", "-vn",
              "-c:a", "libopus", "-b:a", f"{LIGHT_KBPS}k",
              "-vbr", "constrained", "-application", "audio",
              "-fflags", "+bitexact", str(scratch)])
        duration = probe_and_decode(scratch, track["duration_seconds"])
        size = scratch.stat().st_size
        if size >= KEEP_UNDER * track["bytes"]:
            target.unlink(missing_ok=True)
            return {"id": track["id"], "kept": False, "bytes": size,
                    "original_bytes": track["bytes"],
                    "duration": duration}
        scratch.replace(target)
        return {"id": track["id"], "kept": True, "bytes": size,
                "original_bytes": track["bytes"], "duration": duration,
                "sha256": _sha256(target)}
    finally:
        scratch.unlink(missing_ok=True)


def with_light_fields(track: dict, result: dict | None) -> dict:
    """The shelf record with fresh light pins (or none), order kept."""
    clean = {k: v for k, v in track.items() if k not in LIGHT_FIELDS}
    if not result or not result["kept"]:
        return clean
    light = {"light_file": f"audio-light/{track['id']}.ogg",
              "light_bytes": result["bytes"],
              "light_sha256": result["sha256"],
              "light_kbps": LIGHT_KBPS}
    out = {}
    for key, value in clean.items():
        out[key] = value
        if key == "sha256":  # pins sit together, readable in a diff
            out.update(light)
    if "light_file" not in out:
        out.update(light)
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            print(f"{tool} not on PATH; nothing built", file=sys.stderr)
            return 2
    tracks = json.loads(SHELF.read_text(encoding="utf-8"))
    # Prove every original first: one bad pin refuses the whole run,
    # before a single output file is written.
    originals = {track["id"]: verified_original(track) for track in tracks}
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        results = list(pool.map(
            lambda t: build_one(t, originals[t["id"]]), tracks))
    elapsed = time.perf_counter() - started
    kept = {r["id"]: r for r in results if r and r["kept"]}
    # No orphans: audio-light/ holds exactly the pinned copies.
    if LIGHT_DIR.is_dir():
        for path in LIGHT_DIR.glob("*.ogg"):
            if path.stem not in kept:
                path.unlink()
    SHELF.write_text(
        json.dumps([with_light_fields(t, kept.get(t["id"]))
                    for t in tracks], ensure_ascii=False,
                    separators=(",", ":")) + "\n",  # compact: the cheap phone pays these bytes; data/ stays readable
        encoding="utf-8")
    for result in results:
        verdict = "light" if result["kept"] else "already light, kept original"
        print(f"{result['id']}: {result['original_bytes']} -> "
              f"{result['bytes']} bytes ({verdict}, "
              f"{result['duration']:.3f}s)")
    original_total = sum(t["bytes"] for t in tracks)
    # What a weak connection actually pays for the whole shelf: the
    # light copy where one exists, the original where it was lighter.
    weak_total = sum(kept[t["id"]]["bytes"] if t["id"] in kept
                     else t["bytes"] for t in tracks)
    print(f"{len(kept)} of {len(tracks)} tracks gained a light copy; "
          f"shelf {original_total} -> {weak_total} bytes on a weak "
          f"connection; built and fully decoded in {elapsed:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
