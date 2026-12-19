"""The light shelf: music that fits a weak connection (cycle 56).

Measured before (2026-12-18): 30 tracks, 127,519,373 bytes, median
109.3 kbit/s, worst track 363.3 kbit/s -- on a 50-100 kbit/s
throttled prepaid or weak 3G link most of the shelf could not sustain
continuous playback at all. ``tools/build_light_shelf.py`` derives a
nominal 40 kbit/s Opus copy per track (kept only under 85% of the
original, so the already-light old Brazilian recordings stay as they
are) and pins it in ``site/shelf.json`` with flat optional fields:
``light_file``, ``light_bytes``, ``light_sha256``, ``light_kbps``.

What is pinned here, without needing ffmpeg in CI: the contract
shape, exact bytes and hashes on disk, really lighter, full public
domain or CC0 only, safe relative paths, no orphan files, the
originals untouched, and the honest signature distinction -- the
curator signature in ``data/`` covers the originals only, and no
record claims otherwise. Local copies (installer payload, release
archives) carry no ``light_*`` field at all: their audio is already
on the device, at the original quality, and no record may point at a
file that copy does not hold. Full decode and duration checks run in
the build tool itself, before anything is pinned.
"""

import hashlib
import importlib.util
import json
import re
from pathlib import Path

import pytest

from cypheraudio import winpackage
from cypheraudio.manifest import canonical_json
from cypheraudio.signing import verify

ROOT = Path(__file__).resolve().parent.parent
SHELF = json.loads((ROOT / "site/shelf.json").read_text(encoding="utf-8"))
CATALOG = json.loads(
    (ROOT / "data/music_shelf.json").read_text(encoding="utf-8"))
LIGHT_FIELDS = ("light_file", "light_bytes", "light_sha256", "light_kbps")


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _light_tracks():
    return [t for t in SHELF if "light_file" in t]


def test_light_fields_are_all_or_none_and_exactly_the_contract():
    assert _light_tracks(), "no light copies pinned at all"
    for track in SHELF:
        present = [f for f in LIGHT_FIELDS if f in track]
        assert present in ([], list(LIGHT_FIELDS)), (track["id"], present)
        assert not [k for k in track
                    if k.startswith("light_") and k not in LIGHT_FIELDS]
    for track in _light_tracks():
        assert track["light_file"] == f"audio-light/{track['id']}.ogg"
        assert ".." not in Path(track["light_file"]).parts
        assert "\\" not in track["light_file"]
        assert not track["light_file"].startswith(("/", "http"))
        assert isinstance(track["light_bytes"], int) \
            and not isinstance(track["light_bytes"], bool)
        assert re.fullmatch(r"[0-9a-f]{64}", track["light_sha256"])
        assert track["light_kbps"] == 40


def test_every_light_copy_is_the_pinned_opus_and_really_lighter():
    for track in _light_tracks():
        assert track["license"] in ("Public domain", "CC0"), track["id"]
        path = ROOT / "site" / track["light_file"]
        assert path.is_file(), track["light_file"]
        data = path.read_bytes()
        assert len(data) == track["light_bytes"], track["id"]
        assert hashlib.sha256(data).hexdigest() == \
            track["light_sha256"], track["id"]
        # Kept only under 85% of the original: a light copy that is
        # barely lighter is a second file to carry for nothing.
        assert track["light_bytes"] < 0.85 * track["bytes"], track["id"]
        # Ogg container, Opus stream, no cover art stream to find.
        assert data[:4] == b"OggS" and b"OpusHead" in data[:200]
        assert b"METADATA_BLOCK_PICTURE" not in data[:65536]
        # The whole point, measured on the pinned bytes: container
        # included, this sustains playback on a 50 kbit/s link.
        total_kbps = track["light_bytes"] * 8 \
            / track["duration_seconds"] / 1000
        assert total_kbps <= 45, (track["id"], total_kbps)


def test_no_orphan_light_files_and_the_weak_shelf_is_small():
    on_disk = {p.name for p in (ROOT / "site/audio-light").glob("*")}
    pinned = {Path(t["light_file"]).name for t in _light_tracks()}
    assert on_disk == pinned, (on_disk ^ pinned)
    original = sum(t["bytes"] for t in SHELF)
    weak = sum(t.get("light_bytes", t["bytes"]) for t in SHELF)
    # Measured 2026-12-18: about a third of the original shelf. The
    # bound leaves room for a future track, not for silent bloat.
    assert weak < 0.45 * original, (weak, original)
    assert len(_light_tracks()) >= 25


def test_tracks_without_a_light_copy_were_already_light():
    for track in SHELF:
        if "light_file" not in track:
            kbps = track["bytes"] * 8 / track["duration_seconds"] / 1000
            # 40 kbit/s constrained VBR plus container lands near
            # 41; anything the 85% rule refused must already live
            # in that neighbourhood, never be a heavy track skipped.
            assert kbps <= 55, (track["id"], kbps)


def test_signed_catalog_still_records_only_the_originals():
    # The curator signature covers {shelf, tracks:[{id, sha256,
    # bytes}]} of the originals. Light copies are derived files
    # pinned in site/shelf.json; this test proves the distinction
    # instead of letting anyone assume the signature grew.
    signature = json.loads(
        (ROOT / "data/music_shelf.signature.json").read_text())
    payload = canonical_json({
        "shelf": signature["shelf"],
        "tracks": [{k: t[k] for k in ("id", "sha256", "bytes")}
                   for t in CATALOG["tracks"]]})
    assert hashlib.sha256(payload).hexdigest() == \
        signature["payload_sha256"]
    assert verify(signature["public_key"], payload,
                  signature["signature"])
    assert not [k for t in CATALOG["tracks"] for k in t
                if k.startswith("light_")]
    # And the site's original pins are still exactly the signed ones.
    signed = {t["id"]: (t["sha256"], t["bytes"])
              for t in CATALOG["tracks"]}
    assert {t["id"]: (t["sha256"], t["bytes"]) for t in SHELF} == signed


def test_installed_shelf_carries_no_light_pointers(tmp_path):
    target = tmp_path / "site"
    target.mkdir()
    count, _total = winpackage._starter_shelf(ROOT, target)
    assert count == len(winpackage.STARTER_TRACK_IDS)
    installed = json.loads((target / "shelf.json").read_text())
    for track in installed:
        assert not [k for k in track if k.startswith("light_")], \
            track["id"]
        assert (target / track["file"]).is_file(), track["id"]
    assert not (target / "audio-light").exists()


def test_release_archive_shelf_carries_no_light_pointers():
    build_release = _load("build_release_light",
                          "packaging/build_release.py")
    data = build_release.payloads(with_audio=False)
    archived = json.loads(data["site/shelf.json"])
    assert [t["id"] for t in archived] == [t["id"] for t in SHELF]
    for track in archived:
        assert not [k for k in track if k.startswith("light_")], \
            track["id"]
    assert not [name for name in data if "audio-light" in name]


def test_build_tool_refuses_wrong_license_pin_and_id():
    tool = _load("build_light_shelf", "tools/build_light_shelf.py")
    track = dict(SHELF[0])
    assert tool.verified_original(track).is_file()
    for broken in ({**track, "license": "CC BY 3.0"},
                   {**track, "license": "CC BY-SA 4.0"},
                   {**track, "sha256": "0" * 64},
                   {**track, "bytes": track["bytes"] + 1},
                   {**track, "id": "../escape"},
                   {**track, "file": "audio/../../etc/passwd"},
                   {**track, "file": "https://example.invalid/x.ogg"}):
        with pytest.raises(tool.LightShelfError):
            tool.verified_original(broken)
    # A refused or absent result leaves no stale pins behind.
    stale = {**track, "light_file": "audio-light/old.ogg",
             "light_bytes": 1, "light_sha256": "0" * 64,
             "light_kbps": 40}
    assert not [k for k in tool.with_light_fields(stale, None)
                if k.startswith("light_")]
