"""Cycle 58 hidden clients, the safe cheap fixes.

0.5x for ears that need it (the floor was 0.75x), a pale focus
ring inside the deep player (gold on plum scraped 3.29:1; the
house pale gold gives about 9:1), play without a double state
(the Play/Pause label is the truth; "Pause, pressed" says two
things), and a clock that writes to the DOM only when the visible
second changes (~4 timeupdates a second on a cheap phone).
Static pins; behaviour of the waiting place and hero is exercised
by their harnesses, and the data-guard harness now asserts the
label, not the removed attribute.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / "site/app.js").read_text(encoding="utf-8")
HTML = (ROOT / "site/index.html").read_text(encoding="utf-8")
CSS = (ROOT / "site/style.css").read_text(encoding="utf-8")


def lum(hexcolor):
    c = [int(hexcolor[i:i+2], 16) / 255 for i in (1, 3, 5)]
    c = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4
         for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contrast(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


class Cheap(unittest.TestCase):
    def test_half_speed_exists_and_is_accepted(self):
        self.assertIn('<option value="0.5">0.5×</option>', HTML)
        m = re.search(r"SPEED_OPTIONS = \[([^\]]+)\]", JS)
        self.assertEqual(float(m.group(1).split(",")[0]), 0.5)

    def test_player_focus_is_pale_and_really_contrasts(self):
        self.assertIn(".player :focus-visible{outline-color:"
                      "var(--gold-pale)}", CSS)
        pale = re.search(r"--gold-pale:(#[0-9a-f]{6})", CSS).group(1)
        for var in ("--player-1", "--player-2"):
            bg = re.search(var + r":(#[0-9a-f]{6})", CSS).group(1)
            self.assertGreater(contrast(pale, bg), 7.0, (var, bg))

    def test_play_has_one_state_the_label(self):
        btn = re.search(r'<button id="playBtn"[^>]*>', HTML).group(0)
        self.assertNotIn("aria-pressed", btn)
        self.assertNotIn('$("playBtn").setAttribute("aria-pressed"', JS)
        self.assertIn('$("playBtn").setAttribute("aria-label"', JS)

    def test_clock_writes_only_on_a_new_visible_second(self):
        block = JS[JS.index('audio.addEventListener("timeupdate"'):]
        block = block[:block.index("\n});")]
        self.assertIn("shown !== clockShown", block)
        # The saved place and transcript keep every event: they sit
        # after the guarded block, not inside it.
        self.assertLess(block.index("clockShown = shown"),
                        block.index("updateTranscriptActive"))
        self.assertIn("recordPosition()", block)
        self.assertIn('clockShown = ""; /* a new file', JS)


if __name__ == "__main__":
    unittest.main()
