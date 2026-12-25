"""A network work's transcript reaches the person listening.

The gap, reproduced against the real script before the fix
(tests/ui_transcript_harness.mjs runs the actual site/app.js and
taps what a person taps; all three scenarios failed, and the word
"transcri" appeared nowhere in site/app.js or site/index.html):
transcripts replicated and verified with a work, and the CLI and the
standalone web player could search one, but the installed app --
the player a person actually opens -- had no control, no words and
no jump to the minute. A spoken work was audio only, however good
its verified transcript was.

The local contract the UI consumes: status work entries carry
"transcript_chapters" (sorted 0-based chapter indexes whose verified
transcript is on this device) and GET
/api/rede/transcricao/<work>/<chapter> serves WebVTT, or a Portuguese
404 when absent. The control shows whenever any chapter has one and
opens the playing chapter when it does, otherwise the first
transcribed one; chips offer every transcribed chapter, the sheet
always says which chapter is being read and which is playing, a
passage tapped in another chapter switches the chapter and lands on
that second, and an open sheet follows the audio into transcribed
chapters without a bare chapter throwing the reading away. Search
folds accents over the whole chapter while the drawn list stays
bounded for a cheap phone, the passage being heard is marked by
binary search with no auto-scroll, an old backend without the field
shows nothing and breaks nothing, and cue words reach the page
through textContent only.

360px geometry is kept by the CSS contracts below (the sheet is
anchored above the measured player, the list scrolls inside it,
every line wraps anywhere); no real browser ran in this cycle, so
the layout claim is the contracts plus the stub-DOM harness, stated
as such.
"""

import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCENARIOS = ["transcript_flow", "transcript_degrade_error",
             "transcript_long"]


def read(*parts):
    return ROOT.joinpath(*parts).read_text(encoding="utf-8")


@unittest.skipUnless(shutil.which("node"), "node not available")
class TestTranscriptBehaviour(unittest.TestCase):
    def test_scenarios(self):
        for scenario in SCENARIOS:
            with self.subTest(scenario=scenario):
                proc = subprocess.run(
                    ["node", "tests/ui_transcript_harness.mjs", scenario],
                    cwd=ROOT, capture_output=True, text=True, timeout=60)
                self.assertEqual(proc.returncode, 0,
                                 proc.stdout + proc.stderr)
                self.assertIn(f"PASS {scenario} ", proc.stdout)


class TestTranscriptContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = read("site", "app.js") + "\n" + read("site", "net.js")  # cycle 81 split
        cls.html = read("site", "index.html")
        cls.css = read("site", "style.css")
        cls.section = cls.js.split(
            "Searchable transcript of a network work")[1].split(
                "The saved place of a network work")[0]

    def test_the_local_contract_exactly(self):
        self.assertIn('"/api/rede/transcricao/"', self.section)
        self.assertIn("netPlay.transcript_chapters", self.js)
        # Only real indexes of this work are ever offered, so an old
        # or confused backend degrades to no control, never a lie.
        self.assertIn("Number.isInteger(i)", self.section)
        self.assertIn("i >= 0 && i < netPlay.chapters", self.section)
        # A transcript arriving on a sync appears while the work plays.
        self.assertIn("fresh.transcript_chapters", self.js)

    def test_cue_words_are_never_markup(self):
        self.assertNotIn("innerHTML", self.section)
        self.assertIn("wordsSpan.textContent = cue.text", self.section)
        self.assertIn("who.textContent", self.section)

    def test_control_is_visible_not_behind_more(self):
        # In the player centre, under the seek row -- on a 360px phone
        # the side controls live behind "Mais", and a transcript a
        # person cannot see is a transcript that does not exist.
        at = self.html.index('id="transcriptBtn"')
        self.assertLess(self.html.index('id="seek"'), at)
        self.assertLess(at, self.html.index('id="playerSide"'))
        self.assertIn('aria-controls="transcriptPanel" hidden', self.html)
        self.assertIn('id="transcriptPanel" class="transcript"'
                      ' aria-labelledby="transcriptTitle" hidden',
                      self.html)

    def test_search_and_list_stay_cheap(self):
        self.assertIn("const TRANSCRIPT_CAP = 250;", self.section)  # cycle 40
        self.assertIn("hay: fold(speaker", self.section)
        # The heard passage: binary search, page touched on change only.
        self.assertIn("while (lo <= hi)", self.section)
        self.assertIn("if (!force && index === st.active) return;",
                      self.section)
        # The 5-second poll rebuilds nothing under the reader.
        self.assertIn("if (key === transcriptHeadKey) return;",
                      self.section)

    def test_both_languages_speak_plainly(self):
        for bit in ("Transcrição: buscar uma palavra",
                    "Transcript: search a word",
                    "Uma palavra que você ouviu",
                    "A word you heard",
                    "acento não faz falta",
                    "accents are not needed",
                    "não vou inventar os trechos",
                    "I will not invent the passages",
                    "Tentar de novo", "Try again"):
            with self.subTest(bit=bit):
                self.assertIn(bit, self.js)

    def test_sheet_fits_a_small_phone(self):
        sheet = self.css.split(".transcript{")[1].split("}")[0]
        self.assertIn("position:fixed", sheet)
        self.assertIn("max-height:min(62vh,560px)", sheet)
        listing = self.css.split(".transcript-list{")[1].split("}")[0]
        self.assertIn("overflow-y:auto", listing)
        self.assertIn("min-height:0", listing)
        cue = self.css.split(".transcript-cue{")[1].split("}")[0]
        self.assertIn("min-height:48px", cue)
        for selector in (".transcript-sub{", ".transcript-words{",
                         ".transcript-error{", ".transcript-status{"):
            with self.subTest(selector=selector):
                block = self.css.split(selector)[1].split("}")[0]
                self.assertIn("overflow-wrap:anywhere", block)
        self.assertIn(".transcript{left:8px;right:8px", self.css)
        # Anchored above the measured player, never a guessed height.
        self.assertIn('sheet.style.bottom = (player.offsetHeight + 20)',
                      self.js)


if __name__ == "__main__":
    unittest.main()
