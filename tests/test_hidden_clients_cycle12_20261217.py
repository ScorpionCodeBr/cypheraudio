"""Four real flaws the hidden clients found in 1.6.8, fixed together.

Reproduced before the fix, in a real Chromium at 360px and against
the real local app: (1) a 500-character unspaced title stretched the
page to 6,330px and every card with it; (2) the 5-second poll
rebuilt every card, so keyboard focus fell to the body; (3) the
add-audio license defaulted to public domain and its options did
not translate; (4) a WebVTT cue at 125:30.000 -- an audiobook past
two hours, minutes without hours -- passed the browser precheck and
was refused by the app only after the upload. The Chromium geometry
and focus proofs ran in the cycle integration; these tests keep the
contracts, run the real focus/timestamp code in Node, and pin the
server parser on both sides of the line.
"""

import re
import shutil
import subprocess
import unittest
from pathlib import Path

from cypheraudio.transcript import parse_vtt

ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order
HTML = (ROOT / "site/index.html").read_text(encoding="utf-8")
PAGE = (HTML + "\n" + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 86: the page in load order -- the #rede section is net.js's injected template now, so section assertions read index + net.js
CSS = (ROOT / "site/style.css").read_text(encoding="utf-8")


def vtt(timing):
    return parse_vtt(f"WEBVTT\n\n{timing}\numa fala\n")


class LongAudiobookMinutes(unittest.TestCase):
    def test_minutes_past_99_without_hours(self):
        cue = vtt("125:30.000 --> 125:35.000")[0]
        self.assertEqual((cue.start, cue.end), (7530.0, 7535.0))
        self.assertEqual(vtt("99:00.000 --> 100:00.000")[0].end, 6000.0)
        # The same instant with hours keeps working, identically.
        self.assertEqual(vtt("02:05:30.000 --> 02:05:35.000")[0].start,
                         7530.0)

    def test_nothing_else_loosened(self):
        for timing in ("02:125:30.000 --> 02:125:35.000",  # min<60 w/ hours
                       "125:60.000 --> 126:00.000",        # seconds < 60
                       "5:30.000 --> 5:35.000",            # two digits min
                       "9999999:00.000 --> 9999999:05.000",  # crafted field
                       "125:35.000 --> 125:30.000"):       # backwards
            with self.subTest(timing=timing), self.assertRaises(ValueError):
                vtt(timing)

    @unittest.skipUnless(shutil.which("node"), "node not available")
    def test_browser_and_app_agree_on_the_form(self):
        fn = re.search(r"function vttSeconds\(token\) \{.*?\n\}", APP,
                       re.S).group(0)
        script = fn + """
const cases = [["125:30.000", 7530], ["02:05:30.000", 7530],
  ["02:125:30.000", null], ["125:60.000", null], ["5:30.000", null]];
for (const [token, want] of cases) {
  const got = vttSeconds(token);
  if (got !== want) { console.error(token, got, want); process.exit(1); }
}
console.log("ok");"""
        proc = subprocess.run(["node", "-e", script], capture_output=True,
                              text=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


class LicenseDefault(unittest.TestCase):
    def test_safe_default_stable_values_translated_labels(self):
        select = re.search(
            r'<select id="redeAddLicenseInput">(.*?)</select>', PAGE,
            re.S).group(1)
        options = re.findall(r"<option([^>]*)>", select)
        self.assertEqual(len(options), 3)
        # First and selected: your own work, never a silent public
        # domain claim about audio a person just chose.
        self.assertIn('value="Minha obra, compartilho livremente"',
                      options[0])
        self.assertIn("selected", options[0])
        self.assertIn('data-i18n="redeAddLicenseOwn"', options[0])
        # Stored words are fixed values; only labels translate, so a
        # work added in English carries the same license words.
        self.assertIn('value="Domínio público"', options[1])
        self.assertIn('data-i18n="licensePublicDomain"', options[1])
        self.assertIn('value="CC0"', options[2])
        for key in ("redeAddLicenseOwn", "licensePublicDomain"):
            self.assertEqual(APP.count(key + ":"), 2, key)  # pt and en
        # Badges translate the own-work words both ways too.
        self.assertIn("my own work, shared freely", APP)


class ForeignWordsStayOnThePhone(unittest.TestCase):
    def test_unspaced_text_wraps_anywhere(self):
        for selector in (".card h4", ".performer", ".badge",
                         ".curator-who", ".author-name"):
            self.assertRegex(
                CSS, re.escape(selector) + r"[^{]*\{[^}]*"
                r"overflow-wrap:anywhere", selector)
        self.assertIn(".card,.author-card,.curator-row{min-width:0}", CSS)
        self.assertIn("minmax(min(300px,100%),1fr)", CSS)


class PollKeepsFocus(unittest.TestCase):
    def test_unchanged_poll_rebuilds_nothing(self):
        # Cards/curators/notices and continue rows are signature
        # guarded; the signature carries downloads and card words, so
        # a chapter that just arrived is a real change and shows.
        # Cycle 40, measured: the download's moving block count left
        # the signature (every poll repainted every card) and is
        # updated in place on a key hit; the download's shape --
        # running, cancelling, cancelled, failed, total -- stays.
        self.assertIn("if (key === netRenderKey) {", APP)
        self.assertIn("[data-net-progress]", APP)
        self.assertIn("if (key === continueRenderKey) return;", APP)
        sig = re.search(r"const key = JSON\.stringify\(\[lang, st\.enabled"
                        r".*?\]\);", APP, re.S).group(0)
        for field in ("st.works", "dl.total", "dl.error",
                      "!!dl.cancelling", "netCardState"):
            self.assertIn(field, sig)

    @unittest.skipUnless(shutil.which("node"), "node not available")
    def test_real_focus_helpers_restore_same_work_and_action(self):
        block = re.search(r"const FOCUS_ATTRS = .*?\nlet netRenderKey",
                          APP, re.S).group(0).rsplit("let netRenderKey", 1)[0]
        script = """
let focused = null;
const btn = (attrs) => ({ attrs,
  getAttribute: (k) => (k in attrs ? attrs[k] : null),
  focus: function () { focused = this; } });
let document = { activeElement: null };
""" + block + """
const box = (els) => ({ contains: (el) => els.includes(el),
  querySelectorAll: (sel) => els.filter(
    (el) => el.getAttribute(sel.slice(1, -1)) != null) });
// Focused Cancel of work B; the poll rebuilds with fresh nodes.
const before = [btn({"data-net-listen": "a"}),
  btn({"data-net-listen": "b"}), btn({"data-net-cancel": "b"})];
document.activeElement = before[2];
const saved = captureFocus(box(before));
const after = [btn({"data-net-listen": "a"}),
  btn({"data-net-listen": "b"}), btn({"data-net-cancel": "b"})];
restoreFocus(box(after), saved);
if (focused !== after[2]) { console.error("not same action"); process.exit(1); }
// The download finished: Cancel is gone, focus lands on B's Listen.
focused = null;
const done = [btn({"data-net-listen": "a"}), btn({"data-net-listen": "b"})];
restoreFocus(box(done), saved);
if (focused !== done[1]) { console.error("no listen fallback"); process.exit(1); }
// Curator buttons share the key; the action tells them apart.
const rows = [btn({"data-curator": "k", "data-acao": "seguir"}),
  btn({"data-curator": "k", "data-acao": "bloquear"})];
document.activeElement = rows[1];
const savedRow = captureFocus(box(rows));
const rows2 = [btn({"data-curator": "k", "data-acao": "seguir"}),
  btn({"data-curator": "k", "data-acao": "bloquear"})];
restoreFocus(box(rows2), savedRow);
if (focused !== rows2[1]) { console.error("curator action"); process.exit(1); }
// Focus outside the rebuilt box is never touched.
document.activeElement = btn({"data-net-listen": "a"});
if (captureFocus(box([])) !== null) process.exit(1);
console.log("ok");"""
        proc = subprocess.run(["node", "-e", script], capture_output=True,
                              text=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()
