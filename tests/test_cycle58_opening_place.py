"""The place is waiting in the player on opening (cycle 58).

Hidden client H1-57: reopening showed an empty player and play with
nothing chosen started shelf track zero, not where the person was --
in the installed app, a book left in chapter 12 met "Escolha o que
você quer ouvir". The manual was aligned to that truth in cycle 57;
this cycle makes the player do the better thing and aligns the
manual again.

The decision, in full. Once the shelf list, the app's own memory and
the local network status have each answered or failed (a new port, an
older app and a dead status all still open), and only while nothing
has touched the player -- playback generation zero, so any card,
link, play, pause or wait the person already chose outranks it -- the
newest valid place sits in the player paused, named, at its second:
a shelf track, or in the app a network work whose saved chapter is
really on this device (complete and verified, or a local work on an
older app), chapter and book named. It carries NO audio source at
all. The element preloads metadata, so setting a source on opening
would spend a prepaid plan unasked, on exactly the weak connections
this player is for; one tap on play (or the lock screen's, or the
waiting track's own card) loads exactly that file at that second, in
the quality chosen meanwhile. Skips and a dragged bar before the tap
move only the pending intent, byte-free, and land when metadata does.
A shared link always wins, known or unknown. Nothing saved is
yesterday exactly: slim empty player, play starts the shelf.
loadResume already drops corrupt, trivial and far-future rows under
its standing caps; orphans, a travelling or format-refused chapter
and the nearly finished are skipped rather than resurrected, and an
older real place waits instead. Unplayed, nothing is rewritten: the
pending seek holds recordPosition off, so closing again keeps the
place and its stamp. Continue keeps every row; the sleep timer
freezes over the waiting place; the guarded automatic next of cycle
57 still stops a resumed track under data saver.

Honest limits, stated: the app memory ask has no deadline of its
own, so a local backend that hangs that one request (the status has
its 15-second deadline) leaves the opening empty rather than wrong;
a chapter that arrives after the first status does not take the
player mid-session; previous on a waiting network chapter walks
chapters as a pre-metadata player already did; and a returning
person meets the whole player, not the slim invitation -- that is
the point, and it is the same bar any chosen track shows.

Behaviour runs the real site/app.js in a Node VM
(tests/ui_opening_place_harness.mjs, stub DOM cloned from the cycle
57 harness, fetch log and source writes counted -- what a browser
would have asked for). Emulation, labelled: no real browser, phone,
connection or audio bytes, so a real browser's preload, its
play()-after-seek and the fixed bar's height on a 360px phone are
not proven here; the author's Windows 11 retest is the app's final
proof. Every scenario was run against the cycle 57 code first and
failed there (empty player, track zero).
"""
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NODE = unittest.skipUnless(shutil.which("node"), "node not available")


@NODE
class TheWaitingPlace(unittest.TestCase):
    def run_scenario(self, name):
        p = subprocess.run(
            ["node", "tests/ui_opening_place_harness.mjs", name],
            capture_output=True, text=True, timeout=120, cwd=ROOT)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("PASS " + name, p.stdout)
        return p.stdout

    def test_the_newest_shelf_place_waits_paused_and_byte_free(self):
        self.run_scenario("shelf_place_waits_paused")

    def test_nothing_saved_or_nothing_valid_is_yesterday(self):
        self.run_scenario("nothing_or_nothing_valid")

    def test_a_shared_link_always_wins(self):
        self.run_scenario("a_shared_link_always_wins")

    def test_intent_before_the_tap_fetches_nothing(self):
        self.run_scenario("intent_before_the_tap")

    def test_the_book_and_its_chapter_in_the_installed_app(self):
        self.run_scenario("the_book_in_the_installed_app")

    def test_lock_screen_timer_and_the_guarded_end(self):
        self.run_scenario("session_timer_and_the_guarded_end")

    def test_the_opening_stays_cheap_under_hostile_storage(self):
        self.run_scenario("opening_speed_and_hostile_storage")


class TheManualTellsTheNewTruth(unittest.TestCase):
    def test_both_manuals(self):
        pt = (ROOT / "docs/manual.pt-BR.md").read_text(encoding="utf-8")
        en = (ROOT / "docs/manual.md").read_text(encoding="utf-8")
        self.assertNotIn("o tocador começa vazio", pt)
        self.assertNotIn("the player starts empty", en)
        for words in ("já espera no tocador, pausado",
                      "Nenhum áudio é baixado só por abrir",
                      "Um link compartilhado vence sempre",
                      "sem nada guardado o tocador abre vazio"):
            self.assertIn(words, pt)
        for words in ("already waiting in the player, paused",
                      "No audio is downloaded just for opening",
                      "A shared link always wins",
                      "with nothing\nsaved the player opens empty"):
            self.assertIn(words, en)

    def test_no_source_is_set_by_the_opening(self):
        app = (ROOT / "site/app.js").read_text(encoding="utf-8")
        block = app.split("function restorePlace()")[1] \
                   .split("function startPlace()")[0]
        self.assertNotIn("audio.src", block)
        self.assertNotIn("audio.play", block)
        self.assertIn("placeUnloaded = true", block)
