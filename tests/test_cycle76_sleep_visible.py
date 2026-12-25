"""Cycle 76 (H2-58): the sleep timer must not vanish behind "Mais".

On a narrow screen (<=820px) the player's side row -- speed, the
sleep-timer select, copy link, download -- is display:none unless
"Mais" is open. The countdown (#sleepLeft) used to live in that row,
so the moment a person armed the timer and closed "Mais" (or never
opened it again), the timer disappeared: no visible countdown, no
visible "I paused so you can rest", nothing. The setting still lives
behind "Mais" with the other secondary controls; the countdown now
sits in the player's always-visible centre and takes no space while
no timer is armed (:empty hides it).
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read(*parts):
    return ROOT.joinpath(*parts).read_text(encoding="utf-8")


class TestSleepCountdownVisible(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = read("site", "index.html")
        cls.css = read("site", "style.css")
        cls.js = read("site", "app.js")

    def test_countdown_is_not_inside_the_side_row(self):
        side = re.search(
            r'<div class="player-side" id="playerSide">(.*?)</div>\s*'
            r'<audio', self.html, re.S)
        self.assertIsNotNone(side)
        self.assertNotIn('id="sleepLeft"', side.group(1))

    def test_countdown_sits_in_the_always_visible_centre(self):
        centre = re.search(
            r'<div class="player-center">(.*?)</div>\s*'
            r'<div class="player-side"', self.html, re.S)
        self.assertIsNotNone(centre)
        self.assertIn('id="sleepLeft"', centre.group(1))
        # After the seek row, so it reads as part of the playing track.
        self.assertLess(centre.group(1).index('class="seek-row"'),
                        centre.group(1).index('id="sleepLeft"'))

    def test_exactly_one_countdown_and_the_setting_stays(self):
        self.assertEqual(self.html.count('id="sleepLeft"'), 1)
        side = re.search(
            r'<div class="player-side" id="playerSide">(.*?)</div>\s*'
            r'<audio', self.html, re.S)
        self.assertIn('id="sleep"', side.group(1))

    def test_empty_countdown_takes_no_space(self):
        self.assertIn(".sleep-left:empty{display:none}", self.css)

    def test_the_clock_still_writes_the_same_element(self):
        self.assertIn('$("sleepLeft").textContent', self.js)
        self.assertIn("sleepPaused", self.js)
        self.assertIn("sleepDone", self.js)


if __name__ == "__main__":
    unittest.main()
