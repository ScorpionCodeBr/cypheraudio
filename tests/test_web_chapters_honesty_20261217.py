"""The offline web/ player shows chapters only when the work has them.

A person's own file carries no chapter metadata here, so it used to
meet a chapters section with one fake row ("chapter 1 of 1 -- whole
file") and a next-chapter button that did nothing. Static contract
checks, in the style of test_sleep_timer.py; behaviour was measured
in a real browser at 360px during the maintenance round that made
this change. The demo really has four chapters and keeps them.
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read(*parts):
    return ROOT.joinpath(*parts).read_text(encoding="utf-8")


class TestWebPlayerChaptersOnlyWhenTheyExist(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = read("web", "index.html")
        cls.js = read("web", "app.js")
        cls.css = read("web", "style.css")

    def test_one_whole_file_is_not_a_chapter(self):
        self.assertIn("function hasChapters() { return state.chapters.length > 1; }",
                      self.js)

    def test_section_and_dead_buttons_hide_together(self):
        self.assertIn('id="chaptersCard"', self.html)
        self.assertIn("els.chaptersCard.hidden = !show", self.js)
        self.assertIn("els.prevChapterBtn.hidden = !show", self.js)
        self.assertIn("els.nextChapterBtn.hidden = !show", self.js)
        self.assertIn("[hidden]{display:none!important}", self.css)

    def test_no_invented_chapter_line_or_lock_screen_album(self):
        # Both the in-page chapter line and the media-session album
        # are gated on real chapters, never on a lone whole file.
        self.assertEqual(self.js.count("(ch && hasChapters())"), 2)

    def test_single_file_player_carries_it(self):
        single = read("packaging", "VOX.html")
        self.assertIn('id="chaptersCard"', single)
        self.assertIn("hasChapters()", single)
        self.assertIn("[hidden]{display:none!important}", single)


if __name__ == "__main__":
    unittest.main()
