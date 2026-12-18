"""Sleep timer in both players (web/ installable player and site/ shelf).

Static contract checks, in the style of test_web_static.py: the control
exists with the same choices in both players, both languages name it,
the countdown counts only while playing, and the timer is session-only
(never persisted, so a reload cannot pause a fresh session by surprise).
Behaviour itself is exercised by running the real app.js files in a
Node harness during maintenance rounds.
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHOICES = ["0", "5", "10", "15", "30", "45", "60"]


def read(*parts):
    return ROOT.joinpath(*parts).read_text(encoding="utf-8")


def sleep_options(html, select_id):
    block = re.search(
        rf'<select id="{select_id}"[^>]*>(.*?)</select>', html, re.S)
    assert block, select_id
    return re.findall(r'<option value="(\d+)"', block.group(1))


class TestSleepTimerWebPlayer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = read("web", "index.html")
        cls.js = read("web", "app.js")

    def test_control_and_choices(self):
        self.assertIn('id="sleepSelect"', self.html)
        self.assertIn('id="sleepLeft"', self.html)
        self.assertEqual(sleep_options(self.html, "sleepSelect"), CHOICES)
        self.assertIn("Temporizador para dormir", self.html)

    def test_both_languages_name_it(self):
        for text in ["Temporizador", "Desligado", "pausei para você descansar",
                     "Sleep timer", "I paused so you can rest"]:
            self.assertIn(text, self.js, text)

    def test_counts_only_while_playing_and_pauses_at_zero(self):
        self.assertIn("if (state.playing && state.sleepRemaining !== null)",
                      self.js)
        self.assertIn("state.sleepRemaining <= 0", self.js)
        self.assertIn('setStatus(t("sleepDone"))', self.js)
        self.assertIn("window.clearInterval(state.sleepTimerId)", self.js)

    def test_session_only_never_persisted(self):
        self.assertNotIn("vox:sleep", self.js)

    def test_single_file_player_carries_it(self):
        single = read("packaging", "VOX.html")
        self.assertIn('id="sleepSelect"', single)
        self.assertIn("sleepDone", single)


class TestSleepTimerSitePlayer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = read("site", "index.html")
        cls.js = read("site", "app.js")

    def test_control_and_choices(self):
        self.assertIn('id="sleep"', self.html)
        self.assertIn('id="sleepLeft"', self.html)
        self.assertIn('id="sleepMsg"', self.html)
        self.assertEqual(sleep_options(self.html, "sleep"), CHOICES)
        self.assertIn("Temporizador para dormir", self.html)

    def test_both_languages_name_it(self):
        for text in ["Temporizador", "Desligado", "pausei para você descansar",
                     "Sleep timer", "I paused so you can rest"]:
            self.assertIn(text, self.js, text)

    def test_counts_only_while_playing_and_pauses_at_zero(self):
        self.assertIn("if (!audio.paused && !audioWaiting"
                      " && sleepRemaining !== null)", self.js)
        self.assertIn("sleepRemaining <= 0", self.js)
        self.assertIn("audio.pause();", self.js)
        self.assertIn("window.clearInterval(sleepTimerId)", self.js)

    def test_session_only_never_persisted(self):
        # The shelf now persists resume positions (vox:shelf-resume:v1,
        # test_shelf_resume.py); the sleep timer itself still never is.
        self.assertNotIn("vox:sleep", self.js)
        self.assertNotIn("sleepRemaining:", self.js)
        self.assertNotIn("sleepRemaining }", self.js)


if __name__ == "__main__":
    unittest.main()
