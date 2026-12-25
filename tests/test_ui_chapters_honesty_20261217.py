"""Chapters only when they exist, and a form answers beside itself.

Reproduced against the real scripts before the fix
(tests/ui_chapters_forms_harness.mjs runs the actual site/app.js and
taps what a person taps):

- The shelf promised chapters it does not have. The presentation
  text said, in both languages, that "pausa, progresso, velocidade
  e capítulos ficam no tocador abaixo" -- yet every one of the 30
  shelf tracks is one whole recording with a single marker at 0:00,
  the player has no chapter control at all, and the card filter
  dropped the 0:00 chapter, so even a really chaptered work could
  never be restarted from its own card. The text is conditional and
  names the real place now; real chapters (at least two distinct
  starts inside the track) show in full, labelled, first included.
- Every network word landed in the panel at the top of the section,
  screens above the add-audio and manual forms on a phone, and the
  5-second poll overwrote even that with any general sync error.
  Each form (add audio, peer, meeting point, directory) answers
  beside its own button now, as state the poll never touches, in
  the page language; successes that used to be silent speak too.

360px geometry was measured in real headless Chromium when the fix
was made (window 360, content 345 with the scrollbar): the site
with a long-titled chapter chip and long form messages reports
scrollWidth 345, no horizontal overflow. The CSS contracts below keep it that way.
"""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCENARIOS = ["chapters_site", "network_form_messages"]


def read(*parts):
    return ROOT.joinpath(*parts).read_text(encoding="utf-8")


@unittest.skipUnless(shutil.which("node"), "node not available")
class TestChaptersAndFormsBehaviour(unittest.TestCase):
    def test_scenarios(self):
        for scenario in SCENARIOS:
            with self.subTest(scenario=scenario):
                proc = subprocess.run(
                    ["node", "tests/ui_chapters_forms_harness.mjs", scenario],
                    cwd=ROOT, capture_output=True, text=True, timeout=60)
                self.assertEqual(proc.returncode, 0,
                                 proc.stdout + proc.stderr)
                self.assertIn(f"PASS {scenario} ", proc.stdout)


class TestChapterHonesty(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = read("site", "app.js") + "\n" + read("site", "net.js")  # cycle 81 split
        cls.html = read("site", "index.html")
        cls.css = read("site", "style.css")
        cls.shelf = json.loads(read("site", "shelf.json"))

    def test_the_current_shelf_really_has_no_chapters(self):
        # The fact the text must stay honest about: one marker at
        # 0:00 per track is a whole recording, not chapters. If a
        # chaptered track ever joins the shelf, this test is the
        # place that notices and the conditional text still holds.
        for track in self.shelf:
            starts = [c["start_seconds"] for c in track.get("chapters", [])]
            self.assertEqual(starts, [0], track.get("id"))

    def test_no_unconditional_chapter_promise_anywhere(self):
        for text in (self.js, self.html):
            self.assertNotIn("capítulos ficam no tocador", text)
            self.assertNotIn("chapters live in the player", text)
        self.assertIn("Se uma faixa da prateleira tiver capítulos", self.js)
        self.assertIn("Se uma faixa da prateleira tiver capítulos", self.html)
        self.assertIn("If a shelf track has chapters", self.js)
        self.assertIn("no card dela", self.js)
        self.assertIn("on its own card", self.js)

    def test_real_chapters_are_whole_and_labelled(self):
        self.assertIn("function trackChapters(t)", self.js)
        self.assertIn("return chapters.length > 1 ? chapters : [];",
                      self.js)
        # The old filter that dropped the 0:00 chapter is gone.
        self.assertNotIn("(c.start_seconds || 0) > 0", self.js)
        self.assertIn('chaptersLabel: "Capítulos"', self.js)
        self.assertIn('chaptersLabel: "Chapters"', self.js)

    def test_changed_pieces_fit_a_small_phone(self):
        chip = self.css.split(".chip{")[1].split("}")[0]
        self.assertIn("max-width:100%", chip)
        self.assertIn("overflow-wrap:anywhere", chip)
        self.assertIn("min-height:44px", chip)   # a real touch target
        msg = self.css.split(".rede-form-msg{")[1].split("}")[0]
        self.assertIn("overflow-wrap:anywhere", msg)
        self.assertNotIn("width:", msg)


class TestFormMessagePlacement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = read("site", "app.js") + "\n" + read("site", "net.js")  # cycle 81 split
        cls.html = (read("site", "index.html") + "\n"
                    + read("site", "net.js"))  # cycle 86: #rede is net.js's injected template, in load order

    def test_each_message_sits_after_its_own_action(self):
        pairs = [("redeAddBtn", "redeAddMsg"),
                 ("redePeerBtn", "redePeerMsg"),
                 ("redePointBtn", "redePointMsg"),
                 ("redeDirFile", "redeDirMsg")]
        for action, msg in pairs:
            with self.subTest(msg=msg):
                at = self.html.index(f'id="{msg}"')
                self.assertLess(self.html.index(f'id="{action}"'), at)
                line = self.html[at:].split(">")[0]
                self.assertIn('aria-live="polite"', line)
                # Same article as the action, not the top panel.
                self.assertGreater(at, self.html.index('class="rede-grid"'))

    def test_forms_never_write_to_the_top_panel(self):
        for form in ("add", "peer", "point", "dir"):
            self.assertIn(f'netFormError("{form}"', self.js)
        # The poll's general error still belongs to the top panel.
        self.assertIn("if (st.last_error) netMsg(st.last_error);", self.js)

    def test_successes_speak_in_both_languages(self):
        for bit in ("Par adicionado e guardado",
                    "Ponto de encontro adicionado e guardado",
                    "Peer added and kept",
                    "Meeting point added and kept"):
            self.assertIn(bit, self.js)


if __name__ == "__main__":
    unittest.main()
