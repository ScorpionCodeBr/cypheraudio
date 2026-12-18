"""Resume position + "Continue listening" in the shelf player.

The site/installed-app shelf (site/app.js -- the installed app opens
this same page, see packaging/launch_vox.py) used to lose the
listener's place on every close. Behaviour is exercised for real:
tests/shelf_resume_harness.mjs runs the actual app.js in a fresh VM
context per page load, sharing one localStorage across reloads, and
taps the same buttons a person taps. Static checks pin the contract
(local only, stable hash key, both languages, small screens).
"""

import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCENARIOS = [
    "roundtrip", "finished", "trivial_and_leave", "corrupt",
    "unavailable", "chapter_intent", "order_dismiss_language",
    "cap_pruning", "sleep_pause", "track_change",
    "net_resume", "net_player_flaws", "language_persists",
]


def read(*parts):
    return ROOT.joinpath(*parts).read_text(encoding="utf-8")


@unittest.skipUnless(shutil.which("node"), "node not available")
class TestShelfResumeBehaviour(unittest.TestCase):
    def test_scenarios(self):
        for scenario in SCENARIOS:
            with self.subTest(scenario=scenario):
                proc = subprocess.run(
                    ["node", "tests/shelf_resume_harness.mjs", scenario],
                    cwd=ROOT, capture_output=True, text=True, timeout=60)
                self.assertEqual(proc.returncode, 0,
                                 proc.stdout + proc.stderr)
                self.assertIn(f"PASS {scenario} ", proc.stdout)


class TestShelfResumeContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = read("site", "app.js")
        cls.html = read("site", "index.html")
        cls.css = read("site", "style.css")

    def test_section_exists_hidden_and_portuguese_first(self):
        self.assertIn('id="continueWrap"', self.html)
        self.assertIn("hidden>", self.html.split('id="continueWrap"')[1][:120])
        self.assertIn("Continuar ouvindo", self.html)
        self.assertIn("fica só neste aparelho", self.html)

    def test_both_languages(self):
        for text in ["Continuar ouvindo", "você parou em", "Tirar da lista",
                     "Continue listening", "you stopped at",
                     "Remove from list", "nothing is sent anywhere"]:
            self.assertIn(text, self.js, text)

    def test_stable_key_never_array_index(self):
        self.assertIn("t.sha256 || t.id || t.file", self.js)
        self.assertIn('RESUME_KEY = "vox:shelf-resume:v1"', self.js)

    def test_storage_always_guarded(self):
        self.assertIn("try { return localStorage; } catch (e)", self.js)
        self.assertIn("try { raw = store.getItem(RESUME_KEY); }", self.js)
        self.assertIn("catch (e) { /* full or blocked", self.js)
        self.assertIn("isFinite(pos)", self.js)

    def test_save_moments_and_finished_rules(self):
        self.assertIn("RESUME_MIN_SECONDS = 5", self.js)
        self.assertIn("RESUME_END_SECONDS = 10", self.js)
        self.assertIn("RESUME_MAX_ENTRIES = 100", self.js)
        # Cycle 52: closing records and flushes to the app at once.
        pagehide = self.js.split('"pagehide"', 1)[1][:200]
        self.assertIn('recordPosition()', pagehide)
        self.assertIn('flushResumeMemory(true)', pagehide)
        self.assertIn('"visibilitychange"', self.js)
        self.assertIn("Date.now() - lastResumeSave >= 5000", self.js)
        # An explicit chapter tap and the person's own seek win.
        self.assertIn("an explicit chapter tap always wins", self.js)
        self.assertIn("the person's own seek wins", self.js)

    def test_small_screens_and_identity(self):
        self.assertIn(".continue-row", self.css)
        self.assertIn("@media (max-width:380px)", self.css)
        block = self.css.split("/* Continue listening")[1]
        # Existing identity variables only; no new cream/beige tones.
        self.assertIn("var(--gold-soft)", block)
        self.assertIn("var(--card)", block)
        self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,8}\b", block))


if __name__ == "__main__":
    unittest.main()
