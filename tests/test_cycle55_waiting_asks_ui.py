"""No ask of the person's is invisible (cycle 55, the face).

The design's tests 12-16: a download ask whose work left every
list the status carries -- a catalog replaced without it, its
curator blocked after the ask, an old ask that kept no name --
used to keep retrying, counting against the ceiling and holding
blocks with no card and no door. The backend now sends
``waiting_asks`` (identity and a closed reason, state still in
``download_intents``); this is its group, after the followed and
before discovery, because it is the person's own ask. Exact words
in both languages, the saved-catalog note only where the name came
from a saved catalog, the fallback name exactly as sent, the
intent's own state line reused, and only doors that can work:
pause/cancel while it waits or moves, continue/cancel when paused,
cancel (and the curator row's own unblock) for a blocked curator,
never Listen, Details, bundle or pin. An older app without the
field draws today's screen byte for byte; the search finds and
counts asks; an unchanged poll repaints nothing and a changed
reason does; a hostile saved name stands as escaped text.

The Node harness runs the real ``site/app.js`` against a stub DOM
(emulation, labelled; no real browser, no live network) and taps
what a person taps; the stub answers the contract, and the backend
tests prove the service produces it. Zero new CSS: the lean card
reuses the network card and its wrapping actions, so a 360 px phone
wraps the short words -- geometry itself was not re-measured in
Chromium here.
"""
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NODE = unittest.skipUnless(shutil.which("node"), "node not available")


@NODE
class WaitingAsksOnScreen(unittest.TestCase):
    def run_scenario(self, name):
        p = subprocess.run(
            ["node", "tests/ui_waiting_asks_harness.mjs", name],
            capture_output=True, text=True, timeout=120, cwd=ROOT)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("PASS " + name, p.stdout)
        return p.stdout.strip()

    def test_every_reason_and_door_in_portuguese(self):
        # Test 12: place, exact words, saved note, state lines,
        # doors per state, blocked without Continue, real routes.
        self.run_scenario("waiting_pt")

    def test_every_reason_in_english(self):
        self.run_scenario("waiting_en")

    def test_an_older_app_keeps_todays_screen(self):
        # Test 13: absent field is exactly an empty one.
        self.run_scenario("waiting_old")

    def test_the_search_finds_and_counts_the_ask(self):
        # Test 14: title, fallback name and id; no nothing-found
        # over a visible ask.
        self.run_scenario("waiting_search")

    def test_the_render_key_is_calm_and_awake(self):
        # Test 15: unchanged poll repaints nothing; a changed
        # reason or resolved title does.
        self.run_scenario("waiting_key")

    def test_a_hostile_saved_name_is_text(self):
        # Test 16.
        self.run_scenario("waiting_xss")

    def test_two_hundred_waiting_asks_stay_calm(self):
        # The intent ceiling: a page of 60, the true total, the
        # unchanged poll measured against none at all.
        print(self.run_scenario("waiting_cost"))


if __name__ == "__main__":
    unittest.main()
