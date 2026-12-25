"""The add-audio form can give a new work its transcript.

The hidden common client, with only the manual: a recording and its
.vtt in hand, the form offered no place for the text at all, so a
locally added work could never be searched or jumped into. Now an
optional WebVTT field sits in the same form, with the honest
contract beside it -- a transcript only joins at creation, an
existing work never changes identity, and the hash proves the exact
bytes, never that the text matches the audio.

Behaviour runs the real site/app.js in
tests/ui_add_transcript_harness.mjs (a stub DOM, emulation labelled
as such; Blob and TextDecoder are real, so the bytes that would be
sent are read back): the common mistakes -- a backwards .srt, a header with
no speech, a broken or backwards cue, empty, oversize, broken
UTF-8 -- are a plain word beside the form with nothing sent and
every choice kept, never a whole audio upload lost to a small
error; a good .vtt rides first in the same request with its byte
count declared; the app's stricter refusal keeps its own words; no
transcript is the old raw upload, immediate and unchanged.
"""

import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read(*parts):
    return ROOT.joinpath(*parts).read_text(encoding="utf-8")


@unittest.skipUnless(shutil.which("node"), "node not available")
class TestAddTranscriptBehaviour(unittest.TestCase):
    def test_scenario(self):
        proc = subprocess.run(
            ["node", "tests/ui_add_transcript_harness.mjs",
             "add_transcript"],
            cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("PASS add_transcript ", proc.stdout)


class TestAddTranscriptPlacement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = read("site", "app.js") + "\n" + read("site", "net.js")  # cycle 81 split
        cls.html = (read("site", "index.html") + "\n"
                    + read("site", "net.js"))  # cycle 86: #rede is net.js's injected template, in load order

    def test_the_field_and_its_contract_live_with_the_form(self):
        field = self.html.index('id="redeAddTranscriptFile"')
        self.assertLess(self.html.index('id="redeAddLicenseInput"'),
                        field)
        self.assertLess(field, self.html.index('id="redeAddBtn"'))
        self.assertIn('accept=".vtt,.srt,text/vtt,application/x-subrip"',
                      self.html)
        # The contract is read before the tap, not learned after it.
        note = self.html.index('data-i18n="redeAddTranscriptNote"')
        self.assertLess(field, note)
        self.assertLess(note, self.html.index('id="redeAddBtn"'))

    def test_the_contract_is_honest_in_both_languages(self):
        for bit in (
                # Only at creation; an existing work never changes.
                "só entra junto, na criação",
                "uma obra que já está na prateleira não muda",
                "nasce uma obra nova",
                "only joins at creation",
                "a work already on the shelf never changes",
                "a new work is born",
                # Exact bytes proven; matching the audio is not.
                "guarda os bytes exatos",
                "Só você sabe se o texto combina com o áudio",
                "keeps its exact bytes",
                "Only you know whether the text matches the audio",
                # An .srt is converted, and the hash proves that.
                "um .srt ele converte para WebVTT ao criar a obra",
                "o hash prova a transcrição convertida guardada",
                "an .srt it converts to WebVTT",
                "the hash proves the converted transcript stored",
                # A bad file loses nothing, in either language.
                "Nada foi enviado",
                "Nothing was sent",
        ):
            with self.subTest(bit=bit):
                self.assertIn(bit, self.js)

    def test_checked_here_and_again_by_the_app(self):
        # The mirror check runs before any request, the declared
        # count is the real byte length, and the old path is intact.
        self.assertIn("readCheckedTranscript(transcriptFile)", self.js)
        self.assertIn('"&transcricao_bytes=" + checked.bytes.byteLength',
                      self.js)
        self.assertIn("new Blob([checked.bytes, file])", self.js)
        self.assertIn('send(file, query, "redeAddDone")', self.js)
        self.assertIn("const TRANSCRIPT_MAX_BYTES = 4 * 1024 * 1024;",
                      self.js)


if __name__ == "__main__":
    unittest.main()
