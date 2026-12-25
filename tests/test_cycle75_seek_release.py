"""Cycle 75 (H3-58): the seek bar commits on release, not on drag.

A trembling hand on the seek bar used to make the audio jump on every
"input" event -- each tremor also recorded a resume place and cleared
the deep link's protection, so a shaky drag rewrote the saved place
the person never chose. Now "input" only previews: the clock text and
the bar's spoken value follow the finger over the known duration,
while the audio, the saved place and the link hold stay untouched,
and the timeupdate handler does not fight the finger by repainting
the bar from the real position. "change" (finger up; keyboard arrows
fire input+change together, so they still seek) commits through the
existing seekToFraction path -- including the pendingFraction path
when no duration is known yet, where the preview honestly says the
fraction itself instead of inventing a time.

Behaviour runs the real site/app.js in Node against a stub DOM
(tests/seek_release_harness.mjs, loader cloned from the shelf-resume
harness). Emulation, labelled: no real browser or finger; the
author's Windows 11 retest is the final proof.
"""
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = (ROOT / "site/app.js").read_text(encoding="utf-8")


class StaticContract(unittest.TestCase):
    def test_input_previews_and_change_commits(self):
        self.assertIn('$("seek").addEventListener("input", (e) =>\n'
                      '  previewSeekFraction(Number(e.target.value) / 1000));',
                      APP)
        self.assertIn('$("seek").addEventListener("change", (e) => {', APP)
        self.assertIn("seekPreviewing = false;\n"
                      "  seekToFraction(Number(e.target.value) / 1000);", APP)
        # The old immediate commit on input is gone.
        self.assertNotIn('$("seek").addEventListener("input", (e) =>\n'
                         '  seekToFraction', APP)

    def test_preview_never_touches_audio_place_or_link_hold(self):
        start = APP.index("function previewSeekFraction")
        body = APP[start:APP.index("function seekToFraction", start)]
        self.assertNotIn("audio.currentTime =", body)
        self.assertNotIn("clearLinkHold", body)
        self.assertNotIn("recordPosition", body)
        self.assertIn("seekPreviewing = true;", body)
        self.assertIn("knownDuration()", body)

    def test_timeupdate_yields_during_preview(self):
        self.assertIn("if (shown !== clockShown && !seekPreviewing) {", APP)


@unittest.skipUnless(shutil.which("node"), "node not available")
class Behaviour(unittest.TestCase):
    def run_scenario(self, name):
        proc = subprocess.run(
            ["node", "tests/seek_release_harness.mjs", name],
            cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("PASS " + name + " ", proc.stdout)
        return proc.stdout

    def test_drag_previews_then_change_commits(self):
        # (a) input moves neither audio, saved place nor link hold;
        # (b) preview shows the dragged time in clock and aria;
        # (c) change jumps exactly to the fraction;
        # (d) timeupdate during preview does not move bar or clock;
        # (e) after change, timeupdate moves them again.
        self.run_scenario("seek_release")

    def test_no_duration_preview_is_honest_and_change_pends(self):
        self.run_scenario("seek_release_no_duration")


if __name__ == "__main__":
    unittest.main()
