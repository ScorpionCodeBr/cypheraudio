"""The returning visit stops re-reading the showcase (cycle 58).

Hidden clients, cycle 57: H5 -- the public page knew the person
had saved places and still sold itself whole before "Continue
listening", though the installed app had long shrunk its hero;
H7 -- offline, Continue promised a tap first and the honest
offline line lived after it, down in the shelf.

Here the real site/app.js runs in Node against a stub DOM
(tests/ui_returning_hero_harness.mjs; emulation, labelled: no
real browser, no live network -- the 360px heights were measured
in a real Chromium by the cycle and recorded in its progress),
and the page and stylesheet are checked for the order and the
compact rules the harness cannot see. Executed first against the
published tree: the harness failed at "a valid place: the hero
steps aside", and the offline line stood after Continue.
"""
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "site/index.html").read_text(encoding="utf-8")
CSS = (ROOT / "site/style.css").read_text(encoding="utf-8")


@unittest.skipUnless(shutil.which("node"), "node not available")
class ReturningBehaviour(unittest.TestCase):
    def test_places_hero_and_offline_line(self):
        p = subprocess.run(
            ["node", "tests/ui_returning_hero_harness.mjs"],
            capture_output=True, text=True, timeout=60, cwd=ROOT)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("PASS returning_hero", p.stdout)


class PageOrderAndCompactHero(unittest.TestCase):
    def test_one_offline_line_before_the_promise(self):
        # One note, not two that drift, and it stands before
        # Continue and before the shelf: truth first, whichever
        # of the two the visit actually shows.
        self.assertEqual(HTML.count('id="offlineNote"'), 1)
        note = HTML.index('id="offlineNote"')
        self.assertLess(note, HTML.index('id="continueWrap"'))
        self.assertLess(note, HTML.index('id="shelfTitle"'))
        self.assertIn('role="status"', HTML[note - 60:note + 60])

    def test_compact_hero_is_the_installed_one_minus_the_door(self):
        # Every compact rule the installed app has, the returning
        # site shares -- read out of the stylesheet, so the two
        # cannot quietly drift apart.
        rules = re.findall(r"(body\.installed[^{]*)\{([^}]*)\}", CSS)
        self.assertGreaterEqual(len(rules), 8, rules)
        for selectors, _ in rules:
            for sel in selectors.split(","):
                sel = sel.strip()
                if not sel.startswith("body.installed"):
                    continue
                if sel.endswith(".hero-download"):
                    # The one difference, on purpose: installed,
                    # the installer is a dead end; returning to
                    # the site, downloading VOX is a real door and
                    # must stay on the first screen.
                    self.assertNotIn("body.returning .hero-download", CSS)
                    continue
                twin = sel.replace("body.installed", "body.returning", 1)
                self.assertIn(twin, selectors,
                              f"{sel} shrinks installed only")

    def test_nothing_essential_is_hidden(self):
        hidden = re.search(
            r"([^{}]*body\.returning[^{}]*)\{display:none\}", CSS)
        self.assertIsNotNone(hidden, "the pitch steps aside")
        for kept in ("h1", ".lede", ".hero-actions", ".hero-download",
                     ".skip-link", ".lang", ".continue-wrap"):
            self.assertNotIn("body.returning " + kept, hidden.group(1),
                             f"{kept} must stay for a returning person")
        # Screen readers lose exactly what eyes lose (display:none,
        # no visual-only trick), and the skip links still lead the
        # page in the markup.
        self.assertLess(HTML.index('class="skip-link"'),
                        HTML.index('<header class="hero">'))


if __name__ == "__main__":
    unittest.main()
