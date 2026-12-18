"""Shareable deep links to a shelf track and moment (site/app.js).

The link lives in the URL hash (#faixa=<stable id>&t=<seconds>): no
server, nothing sent anywhere, and reordering the shelf cannot point
an old link at the wrong music. Behaviour is exercised for real by
tests/shelf_resume_harness.mjs, which runs the actual app.js -- copy
with a clipboard stub, clipboard denied/absent, opening a link
paused, the saved resume place surviving an unplayed link, and the
invalid family. Static checks pin the contract the harness cannot
see (unique ids, accessible control, no hash in innerHTML).
"""

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCENARIOS = [
    "deep_link_open", "deep_link_copy",
    "deep_link_fallback", "deep_link_invalid",
]


def read(*parts):
    return ROOT.joinpath(*parts).read_text(encoding="utf-8")


@unittest.skipUnless(shutil.which("node"), "node not available")
class TestDeepLinkBehaviour(unittest.TestCase):
    def test_scenarios(self):
        for scenario in SCENARIOS:
            with self.subTest(scenario=scenario):
                proc = subprocess.run(
                    ["node", "tests/shelf_resume_harness.mjs", scenario],
                    cwd=ROOT, capture_output=True, text=True, timeout=60)
                self.assertEqual(proc.returncode, 0,
                                 proc.stdout + proc.stderr)
                self.assertIn(f"PASS {scenario} ", proc.stdout)


class TestDeepLinkContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = read("site", "app.js")
        cls.html = read("site", "index.html")
        cls.css = read("site", "style.css")
        cls.shelf = json.loads(read("site", "shelf.json"))

    def test_track_ids_unique_and_link_safe(self):
        ids = [t["id"] for t in self.shelf]
        self.assertEqual(len(ids), len(set(ids)), "duplicate shelf id")
        for track_id in ids:
            # A link must survive a chat app untouched: plain slugs.
            self.assertRegex(track_id, r"^[a-z0-9][a-z0-9-]*$", track_id)

    def test_control_exists_portuguese_first_and_accessible(self):
        self.assertIn('id="shareBtn"', self.html)
        self.assertIn("Copiar link", self.html)
        self.assertIn("disabled", self.html.split('id="shareBtn"')[1][:160])
        msg = self.html.split('id="shareMsg"')[1][:160]
        self.assertIn('aria-live="polite"', msg)
        self.assertIn(".share-msg", self.css)
        self.assertIn("button.btn-ghost:disabled", self.css)

    def test_both_languages(self):
        for text in ["Copiar link", "Link copiado", "aperte o play",
                     "não está nesta prateleira", "só deste aparelho",
                     "Copy link", "Link copied", "press play",
                     "not on this shelf", "only works on this device"]:
            self.assertIn(text, self.js, text)

    def test_stable_id_never_array_index_and_no_server(self):
        self.assertIn('"#faixa=" + encodeURIComponent(t.id)', self.js)
        self.assertIn("tracks.findIndex((t) => t.id === link.id)", self.js)
        block = self.js.split("Shareable deep links")[1].split(
            "/* Play inside this page")[0]
        self.assertNotIn("fetch(", block)
        self.assertNotRegex(block, r"https?://")

    def test_paused_open_and_resume_protection(self):
        block = self.js.split("function applyDeepLink")[1].split(
            "/* Play inside this page")[0]
        self.assertNotIn("audio.play(", block)   # never an autoplay attempt
        self.assertIn("unplayedLink = true", block)
        self.assertIn("if (unplayedLink && !netPlay) return;", self.js)
        self.assertIn("actually playing ends the link's protection", self.js)

    def test_hash_never_reaches_innerhtml(self):
        block = self.js.split("Shareable deep links")[1].split(
            "/* Play inside this page")[0]
        self.assertNotIn("innerHTML =", block)
        self.assertIn("el.textContent", block)
        # Moment syntax is a strict number, ids are capped.
        self.assertIn(r"/^\d+(\.\d+)?$/", self.js)
        self.assertIn("hash.length > 500", self.js)

    def test_network_work_gets_no_dead_link(self):
        self.assertIn("btn.hidden = !!netPlay", self.js)
        self.assertIn("if (shareCopying || netPlay || current < 0", self.js)

    def test_clipboard_fallback_and_own_hash_guard(self):
        self.assertIn("navigator.clipboard.writeText(url)", self.js)
        self.assertIn("replaceState", self.js)
        self.assertIn("hash === ownHash", self.js)
        self.assertIn('window.addEventListener("hashchange", applyDeepLink)',
                      self.js)
        # A plain anchor (the skip link) carries no faixa and is ignored.
        self.assertIn('if (!("faixa" in params)) return null;', self.js)
        self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,8}\b",
                                    self.css.split(".share-msg{")[1][:200]))


if __name__ == "__main__":
    unittest.main()
