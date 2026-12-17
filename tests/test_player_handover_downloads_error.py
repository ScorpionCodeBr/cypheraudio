"""Player handover, download names and the player's own error line.

Three things a listener actually meets, each reproduced against the
real site/app.js before the fix (tests/shelf_resume_harness.mjs runs
the actual script and taps the same buttons a person taps):

- A track that ended by itself handed over to the next track in the
  MIDDLE whenever that track had a saved place (reproduced: landed
  at the saved 60s), which sounds like half the music was skipped.
  Auto-advance now starts at 0; the person's own card tap and
  Continue listening still resume exactly.
- Downloads carried the shelf slug ("bach-goldberg-aria.ogg"), so a
  downloads folder was a pile of codes. Card and player downloads
  now name composer and title in the page language, sanitized for
  real filesystems, extension kept.
- The audio error line existed, but in the shelf section at the top
  of the page while the player is fixed at the bottom: scrolled down
  -- the normal case -- a broken file failed in silence, and the
  message never cleared or followed the language. It lives inside
  the player now, clears when something plays, and a quick track
  switch (AbortError) never flashes it.

The installable web/ player has none of these: one work at a time
(no queue handover, no track downloads) and its status line already
sits in the player.
"""

import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCENARIOS = ["auto_advance_start", "download_names", "player_audio_error"]


def read(*parts):
    return ROOT.joinpath(*parts).read_text(encoding="utf-8")


@unittest.skipUnless(shutil.which("node"), "node not available")
class TestPlayerHandoverBehaviour(unittest.TestCase):
    def test_scenarios(self):
        for scenario in SCENARIOS:
            with self.subTest(scenario=scenario):
                proc = subprocess.run(
                    ["node", "tests/shelf_resume_harness.mjs", scenario],
                    cwd=ROOT, capture_output=True, text=True, timeout=60)
                self.assertEqual(proc.returncode, 0,
                                 proc.stdout + proc.stderr)
                self.assertIn(f"PASS {scenario} ", proc.stdout)


class TestPlayerErrorPlacement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = read("site", "app.js")
        cls.html = read("site", "index.html")
        cls.css = read("site", "style.css")

    def test_error_line_is_inside_the_fixed_player(self):
        player = self.html.index('id="player"')
        error = self.html.index('id="playerError"')
        audio = self.html.index('id="audio"')
        self.assertLess(player, error)
        self.assertLess(error, audio)
        line = self.html[error:audio]
        self.assertIn('role="alert"', line.split(">")[0])
        self.assertIn("hidden", line.split(">")[0])
        # The shelf section keeps only the shelf-load error.
        self.assertEqual(self.js.count('$("shelfError")'), 1)

    def test_both_languages_and_a_way_out(self):
        self.assertIn("Não consegui tocar este áudio", self.js)
        self.assertIn("escolha outra faixa", self.js)
        self.assertIn("I could not play this audio", self.js)
        self.assertIn("choose another track", self.js)

    def test_error_fits_a_small_phone(self):
        self.assertIn(".player-error{", self.css)
        block = self.css.split(".player-error{")[1].split("}")[0]
        self.assertIn("overflow-wrap:anywhere", block)
        self.assertNotIn("width:", block)      # flows with the bar
        self.assertIn("[hidden]{display:none!important}", self.css)

    def test_downloads_are_named_everywhere_they_are_offered(self):
        # Card link and the player's own download, same helper.
        self.assertIn("esc(downloadName(t))", self.js)
        self.assertIn('setAttribute("download", downloadName(t))', self.js)
        self.assertNotIn('" download>', self.js)


if __name__ == "__main__":
    unittest.main()
