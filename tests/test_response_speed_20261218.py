"""Response speed is quality: hostile third-party text stays linear.

Measured before the fix, on a loaded VM, inside every declared cap:
a WebVTT cue of 80,000 ``<`` with no ``>`` took past 10 s, 20,002
bytes of repeated ``<v.a`` stranded before a lone space and ``>``
past 8 s, 80,000 bytes of SRT override openers with no ``}`` 8.4 s,
a starter step repeating "not" and a provenance note repeating
"recording" past 10 s each. At the 4 MiB transcript cap the cue
cases are hours: one crafted transcript in a downloaded work or an
imported bundle would freeze the app that only tried to check it.

The budgets below are generous on purpose (seconds, for work that
now takes milliseconds) so a loaded machine cannot flake them, and
still far under the old cost. Equivalence is judged against the
original regexes, copied here as an independent oracle, over
thousands of small adversarial strings -- same speaker, same text,
same accept/refuse.
"""

import html
import random
import re
import time
import unittest

from cypheraudio import starter, transcript

# The original patterns, as the oracle.
_VOICE = re.compile(r"<v(?:\.[^\s>]+)?(?:\s+([^>]+))?>")
_ANY = re.compile(r"<[^>]+>")
_BREAK = re.compile(r"<br\s*/?>", re.IGNORECASE)
_OVERRIDE = re.compile(r"\{\\[^}]*\}")
_NEGATED = re.compile(
    r"\b(?:do not|don'?t|never|not|no need to|skip|without|ignore)"
    r"\b[^.;]*\b(?:verify|verifying|check|checking|confirm|confirming)\b",
    re.IGNORECASE,
)
_RECORDING = re.compile(
    r"recording[^.]*\b(?:not bundled|verified per recording|"
    r"does not make|license)\b|\bnot bundled\b",
    re.IGNORECASE,
)


def _oracle_clean(raw):
    raw = raw.strip()
    speaker = ""
    for match in _VOICE.finditer(raw):
        if match.group(1) and match.group(1).strip():
            speaker = match.group(1).strip()
            break
    text = _ANY.sub("", _BREAK.sub(" ", _OVERRIDE.sub("", raw)))
    text = re.sub(r"\s+", " ", html.unescape(text)).strip()
    return text, speaker


class TranscriptEquivalenceTests(unittest.TestCase):
    def test_same_text_and_speaker_as_the_original_regexes(self):
        rng = random.Random(20261218)
        pieces = ["<v", "<v.", ".loud", ">", "<", " ", "  ", "\t", "Ana",
                  "<b>", "</b>", "<br>", "<br/>", "<br >", "{\\an8}",
                  "{\\", "}", "&lt;", "&amp;", "palavra", "<v>", "<vx",
                  "<v ", "<v  ", "a", ".", "<c.x>", "00:01.000", "<i>"]
        cases = ["", "<v>", "<v >", "<v  >", "<v Ana>oi", "<v.loud Ana>oi",
                 "<v.a >oi", "<v.a  >oi", "<v> <v Bia>oi", "<v  > <v Bia>x",
                 "a < b", "<>x", "{\\an8}oi", "oi {\\sem fim", "<br>oi"]
        cases += ["".join(rng.choice(pieces)
                           for _ in range(rng.randrange(1, 14)))
                  for _ in range(4000)]
        for raw in cases:
            self.assertEqual(transcript._clean_text([raw]),
                             _oracle_clean(raw), repr(raw))

    def test_a_huge_tag_around_short_words_is_still_accepted(self):
        cues = transcript.parse_vtt(
            "WEBVTT\n\n00:00.000 --> 00:05.000\n<"
            + "a" * 1_000_000 + ">ola\n")
        self.assertEqual(cues[0].text, "ola")


class TranscriptHostileSpeedTests(unittest.TestCase):
    def _refused_fast(self, payload):
        started = time.perf_counter()
        with self.assertRaises(ValueError):
            transcript.parse_vtt(
                "WEBVTT\n\n00:00.000 --> 00:05.000\n" + payload + "\n")
        self.assertLess(time.perf_counter() - started, 3.0)

    def test_openers_without_a_closer_do_not_rescan_the_cue(self):
        self._refused_fast("<" * 320_000)
        self._refused_fast("> " + "<" * 320_000)
        self._refused_fast("{\\a" * 100_000)

    def test_stranded_voice_tags_do_not_rescan_the_cue(self):
        self._refused_fast("<v.a" * 80_000)
        # Stranded before a lone space and ">": no voice matches, and
        # the whole run is one tag, so the cue is empty, not refused.
        started = time.perf_counter()
        cues = transcript.parse_vtt(
            "WEBVTT\n\n00:00.000 --> 00:05.000\n"
            + "<v.a" * 80_000 + " >\n")
        self.assertEqual((cues[0].text, cues[0].speaker), ("", ""))
        self.assertLess(time.perf_counter() - started, 3.0)


class StarterSpeedTests(unittest.TestCase):
    def test_same_verdicts_as_the_original_regexes(self):
        rng = random.Random(1812)
        pieces = ["not", "never", "do not", "don't", "skip", "without",
                  "ignore", "no need to", "verify", "checking", "confirm",
                  "recording", "license", "not bundled", "does not make",
                  "verified per recording", "the", "text", ".", ";", ",",
                  "RECORDING", "Verify", "note", "recordings", "licenses"]
        for _ in range(4000):
            text = " ".join(rng.choice(pieces)
                            for _ in range(rng.randrange(1, 12)))
            self.assertEqual(starter._negated_verification(text),
                             bool(_NEGATED.search(text)), text)
            self.assertEqual(starter._provenance_recording(text),
                             bool(_RECORDING.search(text)), text)

    def test_repeated_words_without_the_phrase_stay_fast(self):
        started = time.perf_counter()
        self.assertFalse(starter._negated_verification("not " * 50_000))
        self.assertFalse(
            starter._provenance_recording("recording " * 50_000))
        self.assertFalse(starter._provenance_recording(
            "license " + "recording " * 50_000))
        self.assertLess(time.perf_counter() - started, 3.0)


if __name__ == "__main__":
    unittest.main()


class PlayerTranscriptSpeedTests(unittest.TestCase):
    """The same freeze lived in the player: 80,000 ``<`` in one cue
    measured past 20 s in Node. The real ``vttWords`` from
    ``site/net.js`` (its home since the cycle 81 split) is judged against the original regexes and timed
    on the hostile cues."""

    def test_vtt_words_linear_and_equivalent(self):
        import json
        import shutil
        import subprocess
        from pathlib import Path

        node = shutil.which("node")
        if not node:
            self.skipTest("node not available")
        root = Path(__file__).resolve().parent.parent
        program = r"""
const fs = require("fs");
const src = fs.readFileSync(process.argv[1], "utf8");
function fn(name) {
  const i = src.indexOf("function " + name + "(");
  let d = 0;
  for (let k = src.indexOf("{", i); k < src.length; k++) {
    if (src[k] === "{") d++;
    if (src[k] === "}") { d--; if (!d) return src.slice(i, k + 1); }
  }
}
const vttWords = eval("(" + fn("vttWords") + ")");
function oracle(raw) {
  raw = raw.trim();
  const v = /<v(?:\.[^\s>]+)?(?:\s+([^>]+))?>/.exec(raw);
  const text = raw.replace(/<[^>]+>/g, "").replace(/\s+/g, " ").trim();
  return { text, speaker: v && v[1] ? v[1].trim() : "" };
}
let seed = 42;
const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648)
  / 2147483648;
const pieces = ["<v", "<v.", ".loud", ">", "<", " ", "  ", "\t", "Ana",
  "<b>", "</b>", "palavra", "<v>", "<vx", "a", ".", "<c.x>"];
let bad = 0;
for (let n = 0; n < 4000; n++) {
  let raw = "";
  const k = 1 + Math.floor(rnd() * 13);
  for (let i = 0; i < k; i++)
    raw += pieces[Math.floor(rnd() * pieces.length)];
  const a = vttWords([raw]), b = oracle(raw);
  if (a.text !== b.text || a.speaker !== b.speaker) bad++;
}
const times = {};
for (const [name, s] of [["openers", "<".repeat(320000)],
    ["voice", "<v.a".repeat(80000)],
    ["stranded", "<v.a".repeat(80000) + " >"]]) {
  const t = Date.now(); vttWords([s]); times[name] = Date.now() - t;
}
console.log(JSON.stringify({ bad, times,
  normal: vttWords(["<v Ana>ola <b>mundo</b>"]) }));
"""
        done = subprocess.run(
            [node, "-e", program, str(root / "site" / "net.js")],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual(result["bad"], 0)
        self.assertEqual(result["normal"],
                         {"text": "ola mundo", "speaker": "Ana"})
        for name, millis in result["times"].items():
            self.assertLess(millis, 3000, name)


class OfflinePlayerCacheTests(unittest.TestCase):
    """The offline player is cache-first, so the linear transcript
    scan in ``web/app.js`` only reaches an installed copy when the
    worker's cache version moves with it (the rule in ``web/sw.js``
    itself). It shipped unmoved in the speed front; the shelf worker
    needs no bump, being network-first by design."""

    def test_cache_version_moved_with_the_player_fix(self):
        from pathlib import Path
        root = Path(__file__).resolve().parent.parent
        worker = (root / "web" / "sw.js").read_text(encoding="utf-8")
        version = int(re.search(
            r'CACHE_NAME\s*=\s*"cypheraudio-vox-v(\d+)"', worker).group(1))
        self.assertGreaterEqual(version, 10)
        self.assertIn('lastIndexOf(">")',
                      (root / "web" / "app.js").read_text(encoding="utf-8"))
