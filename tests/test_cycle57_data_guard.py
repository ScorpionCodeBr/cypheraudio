"""The automatic next track stops spending a prepaid plan (cycle 57).

Hidden client H3-55: a track that ended started the next one with
no gesture at all, so a phone in a pocket on a prepaid plan kept
buying music nobody asked for. The light version had made each
track cheaper; it had not asked whether the chain itself was
wanted.

The decision, taken on technical grounds and written in app.js
beside the code: on the public site only, under the same signals
the light version already reads -- data saver, or a browser
estimate of slow-2g/2g/3g, read live at the end of the track, not
at page load -- the automatic next stops, fetches nothing, and the
player's own line says why and names the one tap that carries on
(the existing next button, or the lock screen's nexttrack; both
walk the same queue). A manual quality choice never re-arms the
silent chain: choosing Qualidade picks the file for a track you
tap, not consent to an unattended queue, and Leve is smaller, not
free. A good connection, no connection API, an invented estimate
or a connection that throws when read change nothing at all, and
loopback or a file copy never hold anything, network chapters
included: that audio is already on the device. The last track ends
plainly, with no invented warning, the finished place is cleared
exactly as on any finish, and the sleep timer freezes saying so.

Behaviour runs the real site/app.js in a Node VM
(tests/ui_data_guard_harness.mjs, stub DOM cloned from the cycle 56
light harness, three synthetic tracks, a navigator each scenario
controls, a fake monotonic clock, a captured Media Session).
Emulation, labelled: no real browser, phone, connection or audio
bytes, so a real browser's own estimate, its ended/pause order in
the wild and its play()-from-ended seeking are not proven here;
both event orders are exercised. The shell bytes that paid for
this -- the large install icon leaving the worker's shell, the
manifest still declaring it -- are pinned in
tests/test_site_pwa_20261217.py and its harness.
"""
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NODE = unittest.skipUnless(shutil.which("node"), "node not available")
APP = (ROOT / "site/app.js").read_text(encoding="utf-8")


@NODE
class TheGuardedNextTrack(unittest.TestCase):
    def run_scenario(self, name):
        p = subprocess.run(
            ["node", "tests/ui_data_guard_harness.mjs", name],
            capture_output=True, text=True, timeout=120, cwd=ROOT)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("PASS " + name, p.stdout)
        return p.stdout

    def test_data_saver_and_every_weak_estimate_stop_the_chain(self):
        self.run_scenario("held_save_data_and_slow")

    def test_a_good_connection_or_no_signal_changes_nothing(self):
        self.run_scenario("good_or_no_signal_unchanged")

    def test_a_manual_quality_choice_never_rearms_it(self):
        self.run_scenario("manual_quality_never_rearms")

    def test_the_installed_app_and_a_file_copy_never_hold(self):
        self.run_scenario("local_never_held")

    def test_timer_lock_screen_and_queue_survive_the_stop(self):
        self.run_scenario("held_keeps_timer_session_queue")

    def test_the_words_in_both_languages_and_a_hand_replay(self):
        self.run_scenario("held_words_pt_en_and_replay")

    def test_the_guarded_end_stays_cheap(self):
        self.run_scenario("held_speed")


class OneReadingShared(unittest.TestCase):
    def test_the_connection_is_read_in_exactly_one_place(self):
        # The light default and the guard must never drift into two
        # opinions about what a weak connection is.
        self.assertEqual(APP.count("navigator.connection"), 1)
        self.assertEqual(APP.count('"slow-2g", "2g", "3g"'), 1)
        self.assertIn("function weakConnectionReason()", APP)

    def test_both_reasons_speak_both_languages(self):
        for words in ("A faixa acabou e eu parei aqui",
                      "The track ended and I stopped here",
                      "“Próxima faixa”", "“Next track”",
                      "sem você pedir", "without you asking"):
            self.assertIn(words, APP)
        # The estimate is said as one, in the stop as in the default.
        self.assertIn("é uma estimativa dele —, e a próxima", APP)
        self.assertIn("that is its estimate -- and the next", APP)
