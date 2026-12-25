"""Who does not see well, and who shares the device (cycle 52).

The hidden clients measured the real page in Chromium and found the
fundamentals good and the road bad: playing a track dropped keyboard
focus to BODY, 24 network works were 24 buttons all named "Listen"
(and "Remove from this device" never said what), the live regions
spoke the whole network status -- addresses included -- every
5-second poll even standing still (6 mutations in 16 s, plus a spoken
download percentage), the shelf search announced every keystroke,
the fixed player was no landmark and a long error at 400% zoom stood
312% of the screen tall with its top unreachable, and a shared
device's history cost one tap per place to erase.

The cheap halves, closed here: every card/shelf control named
"<action>: <title>" with the visible words intact, the shelf and the
forgotten network buttons keeping focus across redraws, live regions
written only on a real change (addresses in a quiet line of their
own, moving blocks no longer live, the search count waiting for a
pause), the whole history cleared in one confirmed gesture through
the app memory's own tombstones, and a player that is a named region,
never taller than the screen, scrolling inside itself, with the same
measured room reserved for the keyboard.

The Node harness runs the real ``site/app.js`` against a stub DOM
(emulation, labelled; no screen reader exists here -- a counted
``textContent`` write is what a browser would report as a mutation,
and the spoken words vary by reader). Geometry was also measured in
real headless Chromium when this landed: normal player unchanged
(183 px at 320x256), a 351-character error capped at 240 px with its
top on screen and the rest scrolling inside (was 799 px, top at
-551 px), focus on the same Listen button after playing.
"""
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NODE = unittest.skipUnless(shutil.which("node"), "node not available")
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order
HTML = (ROOT / "site/index.html").read_text(encoding="utf-8")
PAGE = (HTML + "\n" + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 86: the page in load order -- the #rede section is net.js's injected template now, so section assertions read index + net.js
CSS = (ROOT / "site/style.css").read_text(encoding="utf-8")


@NODE
class TheRoadNotOnlyTheFundamentals(unittest.TestCase):
    def run_scenario(self, name):
        p = subprocess.run(
            ["node", "tests/ui_access52_harness.mjs", name],
            capture_output=True, text=True, timeout=120, cwd=ROOT)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("PASS " + name, p.stdout)
        return p.stdout.strip()

    def test_every_control_says_what_it_acts_on(self):
        # Listen/Download/Details/Block/Unpin/Remove/Bundle/Pause/
        # Cancel/Continue/Resume, curators and blocked works, shelf
        # Download and source: all distinct accessible names, visible
        # words intact, a hostile title escaped inside the name.
        self.run_scenario("names_pt")

    def test_playing_the_shelf_never_drops_focus(self):
        # Same Listen back after the redraw, same chapter chip across
        # a language switch, and the keyboard's measured scroll room.
        self.run_scenario("focus_shelf")

    def test_details_and_the_chapter_fold_keep_focus(self):
        # The two buttons FOCUS_ATTRS forgot, the fold through its
        # <summary> as a browser focuses it.
        self.run_scenario("focus_network")

    def test_live_regions_speak_only_on_a_real_change(self):
        # Three unchanged polls: zero writes to status, state or the
        # progress line; addresses quiet and copyable; a real change
        # written once; moving blocks still true on screen, not live.
        self.run_scenario("live_quiet")

    def test_the_search_count_waits_for_a_pause(self):
        self.run_scenario("search_voice")

    def test_clearing_the_history_in_the_app(self):
        # Confirmation names the count, what stays and that it cannot
        # be undone; no means nothing sent; yes sends one tombstone
        # per place, empties the mirror and lands focus somewhere real.
        self.run_scenario("clear_app")

    def test_clearing_on_the_public_site_survives_closing(self):
        # localStorage emptied, and the work paused in the player is
        # not put straight back by the closing save.
        self.run_scenario("clear_public_paused")

    def test_the_same_in_english(self):
        self.run_scenario("english")


class ThePlayerIsAPlace(unittest.TestCase):
    def test_named_region_quiet_addresses_and_the_clear_door(self):
        self.assertIn('id="player" role="region" aria-label="Tocador"',
                      HTML)
        addresses = re.search(r'<p id="redeAddresses"[^>]*>', PAGE)
        self.assertIsNotNone(addresses)
        self.assertNotIn("role=", addresses.group(0))
        self.assertNotIn("aria-live", addresses.group(0))
        self.assertIn('id="continueClear"', HTML)
        # Honest inside the house, in both languages and the page.
        self.assertIn("quem usa este aparelho também vê esta lista", HTML)
        self.assertIn("quem usa este aparelho também vê esta lista", APP)
        self.assertIn("whoever uses this device sees this list too", APP)

    def test_the_bar_never_outgrows_the_screen(self):
        player = re.search(r"(?m)^\.player\{[^}]*\}", CSS).group(0)
        self.assertIn("max-height:calc(100dvh - 16px)", player)
        self.assertIn("overflow-y:auto", player)
        self.assertIn("align-items:safe center", player)

    def test_the_wait_button_is_named_too(self):
        # Its road needs a live remote wait the harness does not fake;
        # the name is the same one helper every other card button uses.
        self.assertIn("named(d.redeStopWaiting, w.title)", APP)
        self.assertIn("scrollPaddingBottom", APP)


if __name__ == "__main__":
    unittest.main()
