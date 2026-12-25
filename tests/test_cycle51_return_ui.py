"""The person back after a week: where was I, what arrived, where is it.

Cycle 51's hidden clients (synthetic, labelled; no live network)
walked the return and found three cheap wounds beside the deep
ones left in the queue. "Continue listening" kept a hundred places,
showed six, said no when, and the only road to the seventh was
taking the rows above it out (H2). "12 new works" named none of
them while ``first_seen`` already travelled in every status and
the interface never read it (H4's half without a backend). And the
two searches did not talk: a network book typed into the first box
answered "no track by that name here" (M1).

Now the list opens whole with its true total and each row's when,
"Most recent first" orders arrivals inside each trust group with a
fortnight's seal, and each search counts and carries the other's
hits. Session state only, an older app keeps today's screen, the
public site changes nothing, and "Novos na rede" keeps its name in
this slice (a words decision, still in the queue).

The Node harness runs the real ``site/app.js`` against a stub DOM
(emulation, labelled; no real browser, no live network, no
Chromium geometry at 360 px -- the buttons reuse the wrapping
chips and the full-width 52 px doors the page already keeps).
"""
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NODE = unittest.skipUnless(shutil.which("node"), "node not available")


@NODE
class TheReturningPerson(unittest.TestCase):
    def run_scenario(self, name):
        p = subprocess.run(
            ["node", "tests/ui_return_harness.mjs", name],
            capture_output=True, text=True, timeout=120, cwd=ROOT)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("PASS " + name, p.stdout)
        return p.stdout.strip()

    def test_continue_whole_with_when_in_portuguese(self):
        # Ten places: six born closed, the true total on the button,
        # today/yesterday/a week/the date, every place in recency
        # order with the 1970 stamp last and saying no when, focus
        # kept, an unchanged poll closing nothing, and back.
        self.run_scenario("continue_pt")

    def test_a_short_list_is_todays_screen_in_english(self):
        self.run_scenario("continue_en_small")

    def test_arrivals_inside_trust_with_their_seal(self):
        # Followed still leads; today, yesterday, a week, then the
        # unsealed; absent and mangled stamps last and stable; the
        # seal stops at a fortnight; search composes; the poll does
        # not reshuffle.
        self.run_scenario("recent_pt")

    def test_ordered_before_the_page_is_cut(self):
        self.run_scenario("recent_page")

    def test_english_and_an_older_app(self):
        # No first_seen field at all: no control promised, no seal
        # invented, the server's order entire.
        self.run_scenario("recent_en_old")

    def test_the_two_searches_talk(self):
        # The dead end counts the network's works exactly, the tap
        # carries the words, filters, lands and focuses; beside
        # shelf results too, singular kept; zero and empty stay
        # silent; and the way back from a network search that found
        # nothing.
        self.run_scenario("bridge_pt")

    def test_no_bridge_without_a_network(self):
        self.run_scenario("bridge_absent")

    def test_a_full_catalog_stays_typable(self):
        # 2,000 synthetic works in the stub DOM, whose own button
        # hunt is quadratic: the shape that matters is the shelf
        # keystroke (the bridge count waits for a 150 ms pause, like
        # the network search) and a page of 60 either way.
        print(self.run_scenario("return_cost"))

    def test_the_control_is_real_html_and_the_doors_are_tappable(self):
        html = ((ROOT / "site/index.html").read_text(encoding="utf-8")
                + "\n" + (ROOT / "site/net.js").read_text(
                    encoding="utf-8"))  # cycle 86: #rede is net.js's injected template, in load order
        self.assertIn('id="redeSortRow"', html)
        self.assertIn('id="redeSortRecent"', html)
        self.assertIn("hidden>", html.split('id="redeSortRow"')[1][:120])
        css = (ROOT / "site/style.css").read_text(encoding="utf-8")
        self.assertIn(".continue-more,.search-bridge{", css)
        self.assertIn("min-height:52px;width:100%}", css)


if __name__ == "__main__":
    unittest.main()
