"""Cycle 36: a waited-on download never hijacks the player.

The cycle-34 hidden clients found it by reading; the Node harness
reproduced it against the cycle-35 code before any fix, running the
real ``site/app.js`` against a stub DOM and a stub backend whose
chapters land only when the scenario says so (emulation, labelled --
no live volunteer network exists, no real browser):

(1) Listen tapped on a remote work, shelf music put on meanwhile:
the landing chapter cut the music off, unannounced. The same for a
deliberate pause (undone minutes later), for music already playing
at the tap, and for three works asked for at once, where whichever
landed last won the player. Now a playback generation stands for
the person's latest intent -- anything played, paused, loaded from
a link or asked for after the tap outranks the wait -- and a chapter
that may not start by itself says so on its card ("arrived, and I
did not interrupt your player; tap Listen"), in keyed state a
language switch rewords. Only the last of several waits may start
by itself, and only into silence; a work removed mid-wait still
ends its wait with nothing played.

(2) A ``play()`` long after the gesture refused by the browser
(NotAllowedError) fell into the media-error line and called
hash-verified audio "invalid or incomplete", even advising a
redownload. It now leaves the work loaded and paused and says the
browser wants one tap, in both languages. Real media errors keep
their source-aware words.

(3) Every shelf track is Ogg (Vorbis or Opus) and nothing asked
``canPlayType``: a browser that cannot play the codec got a dead
src reported as an invalid file. The shelf knows each codec before
the tap, so only a plain "" is a no ("maybe" is tried), the browser
is named as the limit, the track still takes the player with its
download button, and a shared link into the same browser is just
as honest. Limit, declared: network and own works carry no format
in the status the local app sends, so nothing is guessed there.
"""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81/84: app.js + net.js, in load order (rede* words live in net.js)


@unittest.skipUnless(shutil.which("node"), "node not available")
class WaitNeverStealsTest(unittest.TestCase):
    def _run(self, scenario):
        done = subprocess.run(
            ["node", "tests/ui_play_while_downloading_harness.mjs",
             scenario], cwd=ROOT, capture_output=True, text=True,
            timeout=120)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn(f"PASS {scenario}", done.stdout)

    def test_later_music_keeps_the_player_and_the_card_says_so(self):
        self._run("wait_loses_to_later_music")

    def test_a_pause_and_music_already_playing_both_outrank_it(self):
        self._run("wait_loses_to_pause_and_to_playing")

    def test_only_the_last_wait_may_start_and_removed_plays_nothing(self):
        self._run("only_last_wait_may_start")

    def test_autoplay_refusal_says_tap_play_never_a_broken_file(self):
        self._run("not_allowed_says_tap_play")

    def test_a_browser_without_ogg_is_named_as_the_limit(self):
        self._run("browser_cannot_play_ogg")

    def test_maybe_is_tried_and_a_real_error_keeps_its_words(self):
        self._run("maybe_plays_real_error_truthful")

    def test_a_travelling_chapter_outranks_a_stale_tap_line(self):
        self._run("waiting_chapter_outranks_stale_tap_line")


class ShelfFormatsAreKnownTest(unittest.TestCase):
    def test_every_shelf_codec_can_be_asked_about(self):
        # The oracle is the shelf itself: a track whose format the
        # player cannot ask canPlayType about would silently go
        # back to the dead-src lie.
        shelf = json.loads((ROOT / "site/shelf.json").read_text(
            encoding="utf-8"))
        formats = {t["format"] for t in shelf}
        self.assertTrue(formats)
        block = re.search(r"const AUDIO_FORMATS = \{(.*?)\};",
                          APP, re.S)
        self.assertIsNotNone(block, "no format table in the player")
        for name in formats:
            self.assertIn(f'"{name}"', block.group(1), name)
        for key in ("audioTapToPlay", "audioFormatUnsupported",
                    "redeListenArrived"):
            self.assertEqual(APP.count(key + ":"), 2,
                             f"{key} must speak PT and EN")


if __name__ == "__main__":
    unittest.main()
