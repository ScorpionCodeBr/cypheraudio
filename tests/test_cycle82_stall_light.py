"""The stalled player offers the light version (cycle 82, slice F2).

Reproduced on the base tree first: a weak connection the browser
still called "4g" started the original file, the twelve-second
stall line (cycle 47) named only pause-then-play or a reload, and
renderPlayerLoading showed text alone -- the light version sat in
a shelf control the person in the player never reached.

Here the door stands beside the stalled words, in the player:
shown only while stalled, on the public page, for a shelf track
that really has a light file the person is not already hearing,
and never over a refused format or a network work. One tap is the
person's own quality choice (setQuality), swapping the file at
the same second; when the loading ends, the button goes with the
line. Structural checks pin the page, the words and the guard;
the Node harness runs the real app.js with a hand-fired stall
clock. Emulation, labelled: stub DOM, synthetic shelf, no real
browser, connection or audio bytes.
"""
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NODE = unittest.skipUnless(shutil.which("node"), "node not available")
HTML = (ROOT / "site/index.html").read_text(encoding="utf-8")
CSS = (ROOT / "site/style.css").read_text(encoding="utf-8")
APP = (ROOT / "site/app.js").read_text(encoding="utf-8")


def fn(name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, APP, re.S)
    assert m, name
    return m.group(0)


class TheDoorStandsInThePlayer(unittest.TestCase):
    def test_button_right_after_the_loading_line(self):
        meta = HTML.split('class="player-meta"')[1].split("playerError")[0]
        self.assertIn('id="playerLoading"', meta)
        self.assertIn('id="stallLightBtn"', meta)
        self.assertLess(meta.index('id="playerLoading"'),
                        meta.index('id="stallLightBtn"'))
        self.assertIn('id="stallLightBtn" type="button" '
                      'class="btn-ghost stall-light-btn" hidden', HTML)
        self.assertIn("Ouvir a versão leve desta faixa", HTML)

    def test_the_words_in_both_languages(self):
        self.assertIn('stallLightBtn: "Ouvir a versão leve desta faixa"',
                      APP)
        self.assertIn('stallLightBtn: "Hear the light version of this track"',
                      APP)

    def test_the_css_is_a_margin_and_nothing_pale(self):
        block = CSS.split(".stall-light-btn{")[1].split("}")[0]
        self.assertIn("margin-top:6px", block)

    def test_the_guard_names_every_condition(self):
        body = fn("stallLightOffered")
        for needle in ("audioStalled", "netPlay", "current < 0",
                       "lightFile(t)", "!playsLight(t)",
                       "IS_LOCAL_PAGE", "audioFormatRefused"):
            self.assertIn(needle, body, needle)
        self.assertIn("tracks[current]", body)

    def test_render_updates_the_button_with_the_line(self):
        body = fn("renderPlayerLoading")
        self.assertIn('$("stallLightBtn")', body)
        self.assertIn("stallLightOffered()", body)
        self.assertIn("STR[lang].stallLightBtn", body)
        self.assertIn("setText(", body)

    def test_the_click_is_the_persons_quality_choice(self):
        self.assertIn('$("stallLightBtn").addEventListener("click"', APP)
        click = APP.split('$("stallLightBtn").addEventListener("click"')[1]
        click = click.split("});")[0]
        self.assertIn("audioStalled = false", click)
        self.assertIn('setQuality("light")', click)
        self.assertIn("renderPlayerLoading()", click)


@NODE
class TheStallInNode(unittest.TestCase):
    def run_scenario(self, name):
        p = subprocess.run(
            ["node", "tests/ui_stall_light_harness.mjs", name],
            capture_output=True, text=True, timeout=120, cwd=ROOT)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("PASS " + name, p.stdout)
        return p.stdout

    def test_stalled_original_offers_light_and_click_swaps(self):
        self.run_scenario("stalled_original_offers_light_and_click_swaps")

    def test_already_light_hides(self):
        self.run_scenario("already_light_hides")

    def test_no_light_hides(self):
        self.run_scenario("no_light_hides")

    def test_installed_hides(self):
        self.run_scenario("installed_hides")


if __name__ == "__main__":
    unittest.main()
