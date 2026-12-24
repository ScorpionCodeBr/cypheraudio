#!/usr/bin/env python3
"""Measure shelf loudness and pin per-track playback gains.

Measured 2026-12-24 (ffmpeg loudnorm, integrated loudness): the 30
shelf originals span -32.44 to -12.61 LUFS, a 19.8 dB spread, median
-20.87 LUFS. Hidden clients (cycle 58) measured a +16.0 dB jump on
auto-advance between two neighbouring tracks: the person is startled
and reaches for the volume. The fix recorded then, applied here:
level BETWEEN tracks by attenuation only.

This tool measures every original (and every light copy) with
ffmpeg's loudnorm analysis and pins flat optional fields in
``site/shelf.json``::

    gain_db             min(0, TARGET_LUFS - loudness), 1 decimal
    gain_db_light       same formula for the light copy

A zero gain is OMITTED, not stored: absence means no attenuation,
the same optional-field rule as the light copies -- and the offline
shell budget (512 KiB for page + script + style + shelf.json) has
about a kilobyte of slack, which the stored fields are sized to
fit. The measured loudness itself is printed, never pinned.

TARGET_LUFS is -21.0, the measured median rounded: half the shelf
already sits at or below it and keeps gain 0, the loud half is pulled
down to it. Attenuation only, never amplification: the player applies
the gain through the audio element's own volume (<= 1), so no
WebAudio graph can silence or clip the player, and a quiet recording
keeps its own character instead of being pumped toward its true peak.
The worst upward jump between tracks falls from 19.8 dB to the
distance from the quietest track to the target, 11.4 dB.

Rules that do not bend:

* Every file is verified against its ``bytes``/``sha256`` pin in
  ``site/shelf.json`` BEFORE measuring; one divergence refuses the
  whole run, so a gain can never describe unknown bytes.
* ``data/music_shelf.json`` and its signature are NOT touched: the
  curator signature covers the originals' identity, and a playback
  gain is a presentation derivative pinned by the same sha256 the
  record already carries -- claiming the signature covered it would
  be false (same distinction as the light copies).
* Re-running ``tools/fetch_music_shelf.py`` or
  ``tools/build_light_shelf.py`` rewrites ``site/shelf.json`` without
  gain fields; run this tool again afterwards.

Usage: python3 tools/build_shelf_gains.py [--jobs N]
Requires ffmpeg on PATH.
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
SHELF = SITE / "shelf.json"

TARGET_LUFS = -21.0

_I_RE = re.compile(r'"input_i"\s*:\s*"(-?[\d.]+)"')


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _measure(path):
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(path),
         "-af", "loudnorm=print_format=json", "-f", "null", "-"],
        capture_output=True, text=True)
    m = _I_RE.search(proc.stderr)
    if not m:
        raise SystemExit(f"loudnorm failed for {path}: {proc.stderr[-400:]}")
    return float(m.group(1))


def _gain(loudness):
    return round(min(0.0, TARGET_LUFS - loudness), 1)


def _check(track, file_key, bytes_key, sha_key):
    path = SITE / track[file_key]
    if path.stat().st_size != track[bytes_key] or _sha256(path) != track[sha_key]:
        raise SystemExit(
            f"{track['id']}: {file_key} bytes do not match the shelf pin; "
            "refusing to measure unknown bytes")
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=4)
    args = ap.parse_args()

    tracks = json.loads(SHELF.read_text(encoding="utf-8"))
    jobs = []
    for track in tracks:
        jobs.append((track, "file", "bytes", "sha256", "gain_db"))
        if track.get("light_file"):
            jobs.append((track, "light_file", "light_bytes", "light_sha256",
                         "gain_db_light"))

    def run(job):
        track, fk, bk, sk, gk = job
        path = _check(track, fk, bk, sk)
        loudness = _measure(path)
        return track, gk, round(loudness, 2), _gain(loudness)

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for track, gk, loudness, gain in pool.map(run, jobs):
            track.pop(gk, None)
            if gain < 0:
                track[gk] = gain
            print(f"{track['id']}: {gk} loudness={loudness} gain={gain}",
                  flush=True)

    SHELF.write_text(
        json.dumps(tracks, ensure_ascii=False,
                   separators=(",", ":")) + "\n",  # compact, as the shelf is always written
        encoding="utf-8")
    print(f"pinned gains for {len(tracks)} tracks in {SHELF}")


if __name__ == "__main__":
    sys.exit(main())
