"""A remembered download ask, spoken calmly on its card.

Cycle 50's hidden clients named the wound: closing the app erased
the intention, a transient drop killed a manual download with no
retry, and simultaneous downloads starved each other on a bad
connection. The backend now persists the ask (``download_intents``
in the status, one manual download at a time, retries with a named
hour); this is its face. One line per waiting reason -- in line
with its place, waiting for the network, retrying at a local hour
(the date too, on another day), paused by the person, out of room
-- carrying the blocks already here instead of stacking the
partial line under it, and outranking the old scary error. Pause
while it moves or waits, Continue when paused or out of room,
Cancel on every ask (cancelling is what forgets it), no second
Download beside a queue. An older local app, which sends no field,
keeps its card word for word.

The Node harness runs the real ``site/app.js`` against a stub DOM
(emulation, labelled; no real browser, no live network) and taps
what a person taps; the stub answers the contract, and the backend
tests prove the service produces it. Buttons reuse the wrapping
card actions with short words, so a 360 px phone wraps them instead
of squeezing -- geometry itself was not re-measured in Chromium
here.
"""
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NODE = unittest.skipUnless(shutil.which("node"), "node not available")


@NODE
class RememberedAskOnTheCard(unittest.TestCase):
    def run_scenario(self, name):
        p = subprocess.run(
            ["node", "tests/ui_intent_download_harness.mjs", name],
            capture_output=True, text=True, timeout=120, cwd=ROOT)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("PASS " + name, p.stdout)
        return p.stdout.strip()

    def test_every_wait_and_door_in_portuguese(self):
        # Queue place, network off, retry at the local hour and on
        # another day, paused, no room; the calm line outranks the
        # old error; a poll with no transition repaints nothing;
        # pause, continue, queued cancel and listen origin post the
        # real routes, one call per double tap.
        self.run_scenario("intent_pt")

    def test_every_wait_and_door_in_english(self):
        self.run_scenario("intent_en")

    def test_an_older_app_keeps_its_old_card(self):
        self.run_scenario("intent_old_app")

    def test_two_hundred_asks_stay_calm(self):
        # The backend ceiling of asks: an unchanged poll is the key
        # alone, measured against the same works with no asks.
        print(self.run_scenario("intent_cost"))

    def test_buttons_reuse_the_wrapping_card_actions(self):
        css = (ROOT / "site/style.css").read_text(encoding="utf-8")
        self.assertIn(".card-actions{display:flex;flex-wrap:wrap", css)
        app = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
               + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81 split
        # The pause door mirrors cancel's own route and payload.
        self.assertIn('netApi("/api/rede/pausar-download", '
                      "{ work_id: workId })", app)
        self.assertIn('"data-net-pause"', app)


if __name__ == "__main__":
    unittest.main()
