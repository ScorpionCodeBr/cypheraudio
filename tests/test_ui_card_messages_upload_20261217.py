"""A card answers beside its own buttons, and upload progress is real.

Reproduced against the real script before the fix
(tests/ui_card_messages_upload_harness.mjs runs the actual
site/app.js and taps what a person taps):

- The forms learned to answer in place a cycle earlier, but every
  card and curator action still sent its refusal to the panel at
  the top of the network section and confirmed no success at all.
  On a phone the card is screens below that panel, so tapping
  "Baixar" with the network off met silence -- and the 5-second
  poll then overwrote even the top panel with any general sync
  error. Messages are state keyed by the work or curator now,
  re-rendered with the card on every poll, in the page language
  (a backend error keeps the backend's own words); when the action
  itself removes the card, the word stays as a closeable notice
  where the cards were. A remote listen says it is downloading to
  play, and clears when the play starts.
- Putting a large audio on your shelf was silence too: no sign
  anything was happening, and the button stayed live for a second
  tap to send the file twice. The browser's real upload percentage
  shows now (XMLHttpRequest; fetch cannot report it), and once the
  file is sent the bar goes indeterminate while the local app
  checks and stores it -- the backend exposes no progress for
  that, so no stage or number is invented. Refusal and a dead
  request speak beside the form and leave nothing stuck.

360px geometry was measured in real headless Chromium when the fix
was made (window 360, content 345 with the scrollbar): a card error
with a long unbroken title, a notice, a curator row message and
the progress bar report scrollWidth 345, worst right edge 331, no
horizontal overflow. The CSS contracts below keep it that way.
"""

import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCENARIOS = ["card_messages", "upload_progress"]


def read(*parts):
    return ROOT.joinpath(*parts).read_text(encoding="utf-8")


@unittest.skipUnless(shutil.which("node"), "node not available")
class TestCardMessagesBehaviour(unittest.TestCase):
    def test_scenarios(self):
        for scenario in SCENARIOS:
            with self.subTest(scenario=scenario):
                proc = subprocess.run(
                    ["node",
                     "tests/ui_card_messages_upload_harness.mjs", scenario],
                    cwd=ROOT, capture_output=True, text=True, timeout=60)
                self.assertEqual(proc.returncode, 0,
                                 proc.stdout + proc.stderr)
                self.assertIn(f"PASS {scenario} ", proc.stdout)


class TestCardMessagePlacement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = read("site", "app.js") + "\n" + read("site", "net.js")  # cycle 81 split
        cls.html = (read("site", "index.html") + "\n"
                    + read("site", "net.js"))  # cycle 86: #rede is net.js's injected template, in load order
        cls.css = read("site", "style.css")

    def test_no_card_action_writes_to_the_top_panel(self):
        # The top panel keeps only the whole network: connect, sync
        # and the poll's last error. Card and curator handlers live
        # between listenNetWork and initNetwork and must not call it.
        cards = self.js.split("function listenNetWork")[1]
        cards = cards.split("function initNetwork")[0]
        self.assertNotIn("netMsg(", cards)
        self.assertIn("if (st.last_error) netMsg(st.last_error);", self.js)

    def test_messages_are_poll_proof_state(self):
        # Keyed state re-rendered with every card, never a one-off
        # write into a node the 5-second poll rebuilds.
        self.assertIn("const netCardState = {};", self.js)
        self.assertIn('netCardMsgHtml("obra:" + w.work_id)', self.js)
        self.assertIn('netCardMsgHtml("curador:" + c.public_key)', self.js)
        self.assertIn("renderNetNotices(new Set([", self.js)
        # The notice area sits with the cards, not in the top panel.
        self.assertLess(self.html.index('id="redeObras"'),
                        self.html.index('id="redeAvisos"'))
        self.assertLess(self.html.index('id="redeAvisos"'),
                        self.html.index('id="redeCuradores"'))

    def test_successes_speak_in_both_languages(self):
        for bit in ("Fixada neste aparelho", "Pinned on this device",
                    "foi bloqueada e saiu do catálogo",
                    "was blocked and left the catalog",
                    "Você agora segue", "You now follow",
                    "Baixando para tocar", "Downloading to play",
                    "Fechar aviso", "Dismiss"):
            with self.subTest(bit=bit):
                self.assertIn(bit, self.js)

    def test_changed_pieces_fit_a_small_phone(self):
        for selector in (".rede-card-msg{", ".rede-notice{",
                         ".rede-progress{"):
            with self.subTest(selector=selector):
                block = self.css.split(selector)[1].split("}")[0]
                self.assertIn("overflow-wrap:anywhere", block)
        # A curator-row message takes the whole row, never the buttons.
        self.assertIn(".curator-row .rede-card-msg{flex:1 1 100%",
                      self.css)
        # The close button is a real touch target.
        self.assertIn(".rede-notice .btn-dl{min-height:44px", self.css)


class TestUploadProgressHonesty(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = read("site", "app.js") + "\n" + read("site", "net.js")  # cycle 81 split
        cls.html = (read("site", "index.html") + "\n"
                    + read("site", "net.js"))  # cycle 86: #rede is net.js's injected template, in load order

    def test_progress_lives_with_the_add_form(self):
        at = self.html.index('id="redeAddProgress"')
        self.assertLess(self.html.index('id="redeAddBtn"'), at)
        self.assertLess(at, self.html.index('id="redeAddMsg"'))
        self.assertIn('<progress id="redeAddBar" max="100">', self.html)
        self.assertIn('id="redeAddProgressText" role="status"', self.html)

    def test_only_the_real_sent_percentage_is_numbered(self):
        # Browser upload events for the sending; indeterminate while
        # the app checks and stores, because it exposes no progress.
        self.assertIn("xhr.upload.onprogress", self.js)
        self.assertIn("e.lengthComputable", self.js)
        self.assertIn('bar.removeAttribute("value")', self.js)
        self.assertIn("conferindo e guardando", self.js)
        self.assertIn("checking and storing", self.js)
        # The file no longer goes through fetch, which cannot
        # report how much of it has been sent.
        self.assertNotIn('fetch("/api/rede/adicionar-audio"', self.js)
        # One file at a time: the button is held while sending.
        self.assertIn("if (netUploadState) return;", self.js)
        self.assertIn('$("redeAddBtn").disabled = true;', self.js)


if __name__ == "__main__":
    unittest.main()
