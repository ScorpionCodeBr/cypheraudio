"""Cycle 77: the transcript window follows the passage being heard.

Reproduced against the shipped code before the fix:
renderTranscriptList() drew only the first TRANSCRIPT_CAP (250) cues
that matched, while updateTranscriptActive() looked the active cue
up in st.els -- so past cue 250 the passage being heard was never
drawn, never marked and never visible, although the search saw the
whole chapter. Real long chapters pass 250 cues (~25 minutes of
speech).

The fix, with no search and more than 250 cues: the drawn rows are
a window of 250 cues around the active cue (found by the existing
binary search over st.cues at audio.currentTime, only when the
chapter being read is the one playing; otherwise the window starts
at the top). The window's start lives in st.windowStart and moves
only when the active cue leaves the window, re-anchoring with the
active cue about 60 cues in; moving it for listening also scrolls
the list itself (never the page) to the active cue. An honest
status line names the shown interval in both languages. With a
search, and at 250 cues or fewer, behaviour is exactly as before.

Behaviour runs the real site/app.js in Node against a stub DOM
(tests/ui_transcript_harness.mjs, scenario "transcript_window").
Emulation, labelled: no real browser; the author's Windows 11
retest is the final proof.
"""
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order


class StaticContract(unittest.TestCase):
    def test_window_state_and_active_index_helper(self):
        self.assertIn("windowStart: 0", APP)
        self.assertIn("st.windowStart = start;", APP)
        # The active cue is found by the binary search over st.cues.
        self.assertIn("if (st.cues[mid].start <= t)", APP)
        # The window re-anchors with the active cue about 60 cues in.
        self.assertIn("active - 60", APP)

    def test_window_status_line_both_languages(self):
        self.assertIn("transcriptWindow: (from, to, total)", APP)
        self.assertIn("a lista acompanha o que você está ouvindo", APP)
        self.assertIn("the list follows what you are hearing", APP)
        self.assertIn("busque uma palavra para chegar a qualquer trecho",
                      APP)
        self.assertIn("search a word to reach any passage", APP)

    def test_search_behaviour_and_strings_untouched(self):
        # With a search the first matches are drawn, as before.
        self.assertIn("transcriptBounded: (shown, total)", APP)
        self.assertIn("d.transcriptBounded(TRANSCRIPT_CAP, matched.length)",
                      APP)
        self.assertIn("const TRANSCRIPT_CAP = 250;", APP)


@unittest.skipUnless(shutil.which("node"), "node not available")
class Behaviour(unittest.TestCase):
    def run_scenario(self, name):
        proc = subprocess.run(
            ["node", "tests/ui_transcript_harness.mjs", name],
            cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("PASS " + name + " ", proc.stdout)
        return proc.stdout

    def test_window_follows_the_heard_passage(self):
        # (a) 900 cues, no search, position at cue ~600: the drawn
        # rows include 600 and not cue 0, the status names the
        # interval; (b) position at the start: window 1-250 as
        # before; (c) the active cue crossing the window's edge
        # moves the window once and is marked (aria-current).
        self.run_scenario("transcript_window")


if __name__ == "__main__":
    unittest.main()
