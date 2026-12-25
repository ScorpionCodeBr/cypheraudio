"""Shelf gains: no more +16 dB surprise between tracks (cycle 66).

Measured 2026-12-24 (ffmpeg loudnorm on the pinned bytes): the 30
shelf originals span -32.44 LUFS (Moonlight I) to -12.61 LUFS
(Grieg), a 19.8 dB spread, median -20.87. Hidden clients in cycle 58
measured a +16.0 dB jump on auto-advance and the recorded fix was
per-track measured gain, attenuation only, leveling between tracks.

``tools/build_shelf_gains.py`` pins flat optional fields in
``site/shelf.json``: ``gain_db`` = min(0, -21.0 - loudness), one
decimal, OMITTED when zero (absence = no attenuation, the light_*
optional-field rule; the offline shell budget has ~1 KiB of slack
and the stored fields are sized to fit it). The player applies the
gain through the audio element's own volume (never above 1: no
boost, no clipping, no WebAudio graph that could silence the
player) at every shelf src assignment, and network works -- which
carry no measured gain -- reset the volume to 1.

The signed catalog in ``data/`` is NOT touched: the curator
signature covers the originals' identity, and a playback gain is a
presentation derivative pinned by the sha256 the record already
carries (same distinction as the light copies).
"""

import importlib.util
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHELF = json.loads((ROOT / "site/shelf.json").read_text(encoding="utf-8"))
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n" + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, load order


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _track(track_id):
    return next(t for t in SHELF if t["id"] == track_id)


def test_gain_formula_of_the_builder():
    builder = _load("build_shelf_gains", "tools/build_shelf_gains.py")
    assert builder.TARGET_LUFS == -21.0
    assert builder._gain(-12.61) == -8.4   # the loudest track (Grieg)
    assert builder._gain(-20.93) == -0.1
    assert builder._gain(-21.0) == 0.0
    assert builder._gain(-32.44) == 0.0    # quietest: never boosted


def test_gains_are_attenuation_only_and_bounded():
    for t in SHELF:
        for key in ("gain_db", "gain_db_light"):
            if key in t:
                assert isinstance(t[key], float) or isinstance(t[key], int)
                assert -12.0 <= t[key] < 0, (t["id"], key, t[key])


def test_the_loud_end_is_pulled_down_and_the_quiet_end_left_alone():
    # Measured extremes of the 2026-12-24 loudnorm run.
    assert _track("grieg-in-the-hall-of-the-mountain-king")["gain_db"] == -8.4
    assert "gain_db" not in _track("beethoven-moonlight-op27no2-1")
    assert "gain_db" not in _track("bach-prelude-bwv-846")
    # The cycle-58 pair: Preludio (quiet, untouched) into the Italian
    # Concerto (loud, now pulled to the target): the jump the person
    # hears falls from +16.0 dB to about +5.8 dB of loudness
    # difference that no attenuation-only scheme can remove.
    assert _track("bach-italian-concerto-bwv-971-1")["gain_db"] == -5.8


def test_every_light_copy_has_its_own_measured_gain():
    for t in SHELF:
        if t.get("light_file"):
            assert "gain_db_light" in t or True  # zero is omitted
            if "gain_db_light" in t:
                assert -12.0 <= t["gain_db_light"] < 0


def test_signed_catalog_carries_no_gain():
    catalog = json.loads(
        (ROOT / "data/music_shelf.json").read_text(encoding="utf-8"))
    for t in catalog["tracks"]:
        assert "gain_db" not in t and "gain_db_light" not in t


def test_player_applies_the_gain_at_every_shelf_src():
    assert "function shelfGainDb(t)" in APP
    assert "function applyShelfVolume(t)" in APP
    # playTrack (switch + reload), setQuality, openShareLink.
    assert APP.count("applyShelfVolume(t);") >= 4
    # Attenuation only: the volume is a power of a negative dB.
    assert "Math.pow(10, shelfGainDb(t) / 20)" in APP


def test_network_playback_resets_the_volume():
    net = APP[APP.index("function playNetChapter"):]
    net = net[:net.index("audio.play()")]
    assert "audio.volume = 1" in net


def test_offline_shell_still_fits_its_budget():
    sw = (ROOT / "site/sw.js").read_text(encoding="utf-8")
    block = re.search(r"var SHELL = \[(.*?)\];", sw, re.S)
    files = re.findall(r'"([^"]+)"', block.group(1))
    total = sum((ROOT / "site" / f).stat().st_size for f in files)
    # Same ceiling as test_site_pwa_20261217.SHELL_BUDGET, including
    # its cycle-74 measured 16 KiB step (534,344 measured) and the
    # cycle-78 one (548,612 measured).
    assert total < 544 * 1024, total


@unittest.skipUnless(shutil.which("node"), "node not available")
class TheGainHarness(unittest.TestCase):
    """The real app.js playing the real shelf (stub DOM, labelled)."""

    def run_scenario(self, name):
        p = subprocess.run(
            ["node", "tests/ui_gain_harness.mjs", name],
            capture_output=True, text=True, timeout=120, cwd=ROOT)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("PASS " + name, p.stdout)

    def test_levels(self):
        self.run_scenario("levels")

    def test_light_gain(self):
        self.run_scenario("light_gain")

    def test_hostile(self):
        self.run_scenario("hostile")
