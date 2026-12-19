"""The shelf's light version, in the open (cycle 56).

A track may carry a far smaller encoding beside the original
(``light_file`` and its own bytes and hash in the catalog). On a
prepaid plan that is the difference between hearing a track and
not, so the public site shows the choice above the shelf, never
behind a menu: Qualidade, or Leve (internet fraca). The person's
own tap is kept on this device and outranks everything; with no
tap yet, a browser reporting a weak connection -- its estimate,
said as one -- or data saver starts light, and anything else
starts with the original. A default is never stored as a choice,
and corrupted storage is no choice at all.

The installed app and a file copy have no control and always play
the local original: the light files do not travel in the
installer. The card prices the file that will actually play, a
track with no light version says "original" in light mode,
downloads keep both files under their own names and sizes (never
a silent swap), switching mid-track swaps only the file at the
same second, and a light file that does not arrive is named in
the player instead of the heavy original being fetched behind
the person's back. The service worker's allowlist already kept
audio out of the shell cache; the light path is now pinned there
too. Emulation, labelled: Node VM harnesses against a stub DOM
and a synthetic shelf; the 360px layout was measured in a real
headless Chromium during the cycle, not in this suite.
"""
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NODE = unittest.skipUnless(shutil.which("node"), "node not available")
HTML = (ROOT / "site/index.html").read_text(encoding="utf-8")
CSS = (ROOT / "site/style.css").read_text(encoding="utf-8")
APP = (ROOT / "site/app.js").read_text(encoding="utf-8")
SW = (ROOT / "site/sw.js").read_text(encoding="utf-8")


@NODE
class TheLightVersion(unittest.TestCase):
    def run_scenario(self, name, harness="tests/ui_light_version_harness.mjs"):
        p = subprocess.run(
            ["node", harness, name],
            capture_output=True, text=True, timeout=120, cwd=ROOT)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("PASS " + name, p.stdout)
        return p.stdout

    def test_defaults_and_the_persons_choice_wins(self):
        self.run_scenario("defaults_and_choice_wins")

    def test_choice_sizes_and_downloads_in_both_languages(self):
        self.run_scenario("choice_sizes_downloads_pt_en")

    def test_play_chapters_and_the_queue_use_the_right_file(self):
        self.run_scenario("play_files_chapters_and_queue")

    def test_switching_never_loses_the_place(self):
        self.run_scenario("switch_keeps_the_place")

    def test_the_installed_app_never_goes_light(self):
        self.run_scenario("installed_app_never_light")

    def test_a_hostile_light_field_costs_only_the_light(self):
        self.run_scenario("hostile_light_dropped_track_kept")

    def test_a_light_error_never_fetches_the_heavy_file(self):
        self.run_scenario("light_error_no_silent_heavy")

    def test_a_shelf_without_light_is_unchanged(self):
        self.run_scenario("no_light_shelf_unchanged")

    def test_the_real_shelf_light_version_end_to_end(self):
        self.run_scenario("real_shelf_light")

    def test_switching_stays_cheap(self):
        self.run_scenario("switch_speed")

    def test_light_audio_never_enters_the_shell_cache(self):
        self.run_scenario("never_intercepted",
                          "tests/site_pwa_harness.mjs")


class InTheOpenNotBehindAMenu(unittest.TestCase):
    def test_the_control_sits_with_the_shelf_tools(self):
        tools = HTML.split('class="shelf-tools"')[1].split("searchStatus")[0]
        self.assertIn('id="qualityChoice"', tools)
        self.assertIn("Leve (internet fraca)", tools)
        self.assertIn('aria-labelledby="qualityLabel"', tools)
        # Hidden until the shelf really carries a light file, and
        # never in the installed app: no promise without the bytes.
        self.assertIn('id="qualityChoice" hidden', HTML)

    def test_it_wraps_instead_of_scrolling_sideways(self):
        block = CSS.split(".quality-choice{")[1].split("}")[0]
        self.assertIn("flex-wrap:wrap", block)
        self.assertIn("flex:1 1 100%", block)

    def test_the_worker_allowlist_names_no_audio(self):
        shell = SW.split("var SHELL = [")[1].split("];")[0]
        self.assertNotIn("audio", shell)

    def test_the_estimate_is_said_as_one(self):
        self.assertIn("é uma estimativa dele", APP)
        self.assertIn("that is its estimate", APP)


if __name__ == "__main__":
    unittest.main()
