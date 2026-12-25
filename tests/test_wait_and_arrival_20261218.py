"""Give up the wait, keep the arrival; rows have a ceiling (cycle 42).

Reproduced first, in the real site/app.js against a stub DOM and
backend (labelled emulation; no live volunteer network exists):
the only door out of a remote "Listen" wait was cancelling the
download itself -- Listen disabled, a work nobody holds waiting
with total=0 for as long as the page lived. The arrival word lived
only in memory, so a reload lost it, its card had no way to close
it, away from the card it never said which work arrived, and
closing the page mid-wait forgot the person ever asked. Curator
and blocked rows had no ceiling either: measured in real headless
Chromium at 360px, CPU 4x, synthetic status (shared VM, absolutes
inflated, before/after is the signal), 2,000 curators took 2,186ms
and a 292,896px page on every repaint, 3,966ms at maximum names,
2,410ms a search; 2,000 blocked works 1,203ms; 2,000 works plus
2,000 curators 1,988ms a repaint.

After: "Parar de esperar" / "Stop waiting" retires only the wait
(poll loop by token, remembered ask dropped; the download, the
player and Cancel beside it untouched, focus back on Listen). The
ask is remembered on this device only, capped at 20, corrupt or
hostile storage dropped row by row: a landed work becomes a named,
closeable notice that stands through polls, a language switch and
a reload, never sound without a tap, and a work removed, no longer
playable or whose download failed or was cancelled takes the ask
with it. Rows draw in pages of 60 with true totals, and the search
-- which never looked at these lists -- sees every curator and
blocked work. Same Chromium bench after: 2,000 curators 372ms,
maximum names 373ms, blocked 130ms, works+curators 238ms, the last
curator found in 113ms, a normal 30-work list 141 -> 84ms, no
overflow at 360px (wait button 54px, notice close 50px).

All four scenarios fail on the previous app.js (measured). CI has
no browser, so behaviour here runs the real script in Node.
"""
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order
CSS = (ROOT / "site/style.css").read_text(encoding="utf-8")


@unittest.skipUnless(shutil.which("node"), "node not available")
class WaitAndArrivalTest(unittest.TestCase):
    def _run(self, scenario):
        done = subprocess.run(
            ["node", "tests/ui_play_while_downloading_harness.mjs",
             scenario], cwd=ROOT, capture_output=True, text=True,
            timeout=120)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn(f"PASS {scenario}", done.stdout)

    def test_giving_up_the_wait_keeps_the_download(self):
        self._run("give_up_waiting_keeps_the_download")

    def test_arrival_survives_poll_language_and_reload(self):
        self._run("arrival_survives_poll_language_and_reload")

    def test_wait_survives_reload_removed_never_resurrects(self):
        self._run("wait_survives_reload_removed_never_resurrects")

    def test_curators_and_blocked_have_a_ceiling(self):
        self._run("curators_and_blocked_have_a_ceiling")


class CeilingPinsTest(unittest.TestCase):
    def test_remembered_waits_are_capped_and_local(self):
        self.assertIn('const NET_WAITS_KEY = "vox:net-waits:v1";', APP)
        self.assertIn("const NET_WAITS_MAX = 20;", APP)
        # Only real work ids, only two states, bounded raw storage.
        self.assertIn("/^[0-9a-f]{64}$/.test(id)", APP)
        self.assertIn("raw.length > 16384", APP)

    def test_notice_close_is_a_real_target(self):
        self.assertIn(".rede-card-msg .btn-dl{", CSS)
        self.assertIn("min-height:44px", CSS)


if __name__ == "__main__":
    unittest.main()
