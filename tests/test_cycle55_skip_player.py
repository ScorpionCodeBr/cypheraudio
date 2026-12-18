"""Reaching the player without 117 Tabs (cycle 55).

Cycle 52 measured the real page in Chromium: from the playing card
to Pause, 117 Tabs (134 from the top of an empty page, worse with a
full catalog), and the one skip link only reached the shelf, dropping
focus to BODY on a title with no tabindex. The player had a named
region but no heading, so heading navigation found nothing either.

Alt+P now alternates between where the person is and Play/Pause --
one shortcut each way, constant whatever the catalog holds -- the
second skip link at the top teaches it, and the player carries a
hidden H2. Text fields, AltGr, a held key and bare letters stay
untouched; a card redrawn by a poll mid-jump is found again by the
same capture/restoreFocus the lists already trust, never BODY.

The Node harness runs the real ``site/app.js`` against a stub DOM
(emulation, labelled; no screen reader, Windows or OS key routing
exists here, so Alt+P being free in every browser is a grounded
expectation, not a measurement -- the author's Windows retest is the
final proof). Inside a text field the shortcut does not act, by
decision. ``web/`` keeps its own shortcuts and its own queue.
"""
import re
import shutil
import subprocess
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NODE = unittest.skipUnless(shutil.which("node"), "node not available")
APP = (ROOT / "site/app.js").read_text(encoding="utf-8")
HTML = (ROOT / "site/index.html").read_text(encoding="utf-8")
CSS = (ROOT / "site/style.css").read_text(encoding="utf-8")


@NODE
class OneShortcutEachWay(unittest.TestCase):
    def run_scenario(self, name):
        p = subprocess.run(
            ["node", "tests/ui_skip_player_harness.mjs", name],
            capture_output=True, text=True, timeout=120, cwd=ROOT)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("PASS " + name, p.stdout)
        return p.stdout.strip()

    def test_roundtrip_redraw_and_the_floor(self):
        # Card -> Play (page never scrolled) -> same card; a poll
        # redraw in between -> the same work's new button, shown;
        # the shelf card too; an origin gone for good -> the shelf
        # search, never BODY; at extreme zoom only the bar scrolls
        # Play into its own fold.
        self.run_scenario("alt_p_roundtrip_pt")

    def test_guards_and_equivalence(self):
        # Not in a search field, textarea or contentEditable; not
        # AltGr, meta, a held key or bare p. From a button, SELECT,
        # range and BODY it acts. Space and the arrows behave
        # exactly as before this branch existed.
        self.run_scenario("alt_p_guards")

    def test_the_skip_link_teaches_and_never_dirties_the_hash(self):
        self.run_scenario("skip_link")

    def test_a_key_stays_cheap(self):
        # 10,000 ordinary keys and 1,000 jumps, measured in the
        # harness; the numbers ride in its PASS line.
        print(self.run_scenario("speed"))


class _Order(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.els = []

    def handle_starttag(self, tag, attrs):
        self.els.append((tag, dict(attrs)))


class TheDoorsAreWhereTheKeyboardStarts(unittest.TestCase):
    def test_first_two_focusables_are_the_skip_links(self):
        p = _Order()
        p.feed(HTML)
        body = p.els[[t for t, _ in p.els].index("body"):]
        focusable = [(t, a) for t, a in body
                     if t in ("button", "input", "select", "textarea",
                              "summary")
                     or (t == "a" and a.get("href"))
                     or int(a.get("tabindex", -1)) >= 0]
        self.assertEqual([a.get("href") for _, a in focusable[:2]],
                         ["#shelfTitle", "#player"])
        self.assertEqual(focusable[1][1].get("aria-keyshortcuts"), "Alt+P")
        # No positive tabindex, no accesskey double-firing.
        self.assertFalse([a for _, a in body
                          if int(a.get("tabindex", 0)) > 0])
        self.assertNotIn("accesskey", HTML + APP)

    def test_player_heading_shortcut_name_and_old_link_floor(self):
        self.assertRegex(
            HTML,
            r'id="player" role="region" aria-label="Tocador">\s*'
            r'<h2 class="visually-hidden" data-i18n="playerLabel">'
            r"Tocador</h2>")
        self.assertRegex(HTML, r'id="playBtn"[^>]*aria-keyshortcuts="Alt\+P"')
        self.assertRegex(HTML, r'id="shelfTitle" tabindex="-1"')
        # The existing translated name is reused, not a second key
        # that could drift from the region's.
        self.assertIn('playerLabel: "Tocador"', APP)
        self.assertIn('playerLabel: "Player"', APP)
        self.assertIn('skipPlayer: "Ir direto ao tocador (Alt+P)"', APP)
        self.assertIn('skipPlayer: "Skip to the player (Alt+P)"', APP)

    def test_the_pill_never_outgrows_a_cheap_phone(self):
        skip = re.search(r"(?m)^\.skip-link\{[^}]*\}", CSS).group(0)
        self.assertIn("max-width:calc(100vw - 24px)", skip)

    def test_the_manuals_teach_it_in_both_languages(self):
        pt = (ROOT / "docs/manual.pt-BR.md").read_text(encoding="utf-8")
        en = (ROOT / "docs/manual.md").read_text(encoding="utf-8")
        for text in (pt, en):
            self.assertIn("**Alt+P**", text)
            self.assertIn("**Escape**", text)
        self.assertIn("só pelo teclado", pt)
        self.assertIn("by keyboard alone", en)


if __name__ == "__main__":
    unittest.main()
