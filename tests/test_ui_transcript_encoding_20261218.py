"""The form pre-check learns Windows-1252, backend as oracle.

The backend learned to read a Windows-1252 transcript as its words,
but the browser pre-check still demanded UTF-8 and refused the file
before a byte was sent -- so the app could not honestly claim it.
decodeTranscriptBytes mirrors cypheraudio.transcript.decode_transcript
exactly; this test runs the real shipped functions in Node against
the real Python decoder on the same bytes, and proves the ORIGINAL
bytes are what readCheckedTranscript hands on (the app is the gate
that normalizes before any hash).

Emulation, labelled: Node's TextDecoder, not a browser.
"""
import base64, json, re, shutil, subprocess, sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from cypheraudio.transcript import WebVTTError, decode_transcript  # noqa: E402
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order

def fn(name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, APP, re.S)
    assert m, name
    return m.group(0)

VTT = ("WEBVTT\n\n00:00:01.000 --> 00:00:04.000\n"
       "O coração \u201cbrasileiro\u201d \u2014 ação e lição.\n")
SRT = ("1\n00:00:01,000 --> 00:00:04,000\n"
       "O coração brasileiro: ação, lição, manhã.\n")
CASES = {
    "utf8_vtt": VTT.encode("utf-8"),
    "cp1252_vtt": VTT.encode("cp1252"),
    "cp1252_srt": SRT.encode("cp1252"),
    "utf8_bom": b"\xef\xbb\xbf" + VTT.encode("utf-8"),
    "plain_cp1252": "coração sem tempos\n".encode("cp1252"),
    "binary": b"WEBVTT\n\n\x00\x01\x02 cora\xe7\xe3o\n",
    "utf16": VTT.encode("utf-16"),
    "bom_damaged": b"\xef\xbb\xbf" + VTT.encode("cp1252"),
    "undefined_byte": VTT.encode("cp1252") + b"\x81\n",
    "truncated_utf8": (VTT * 4).encode("utf-8") + b"\xc3",
    "controls": VTT.encode("cp1252") + b"\x07\n",
}
KINDS = {"utf8_vtt": "webvtt", "cp1252_vtt": "webvtt",
         "cp1252_srt": "srt", "utf8_bom": "webvtt"}

@unittest.skipUnless(shutil.which("node"), "node not available")
class PreCheckMirrorsBackend(unittest.TestCase):
    def test_same_bytes_same_reading_original_bytes_sent(self):
        code = "const TRANSCRIPT_MAX_BYTES = 4 * 1024 * 1024;\n" + "\n".join(
            fn(n) for n in ("fold", "vttSeconds", "vttWords",
                            "parseTranscriptVtt", "transcriptVttOk",
                            "srtSeconds", "srtTiming", "transcriptSrtOk",
                            "transcriptKindOk", "decodeTranscriptBytes",
                            "readCheckedTranscript"))
        payload = json.dumps({k: base64.b64encode(v).decode()
                              for k, v in CASES.items()})
        script = code + f"""
const cases = {payload};
(async () => {{
  const out = {{}};
  for (const [name, b64] of Object.entries(cases)) {{
    const raw = Buffer.from(b64, "base64");
    const buf = raw.buffer.slice(raw.byteOffset, raw.byteOffset + raw.length);
    const entry = {{ text: decodeTranscriptBytes(buf) }};
    try {{
      const checked = await readCheckedTranscript(
        {{ size: raw.length, arrayBuffer: async () => buf }});
      entry.kind = checked.kind;
      entry.same = Buffer.from(checked.bytes).equals(raw);
    }} catch (e) {{ entry.kind = null; entry.error = String(e); }}
    out[name] = entry;
  }}
  console.log(JSON.stringify(out));
}})();
"""
        p = subprocess.run(["node", "-e", script], capture_output=True,
                           text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        got = json.loads(p.stdout)
        for name, raw in CASES.items():
            try:
                text, _enc = decode_transcript(raw)
                text = text.lstrip("\ufeff")  # TextDecoder drops the BOM
            except WebVTTError:
                text = None
            self.assertEqual(got[name]["text"], text, name)
            self.assertEqual(got[name]["kind"], KINDS.get(name), name)
            if name in KINDS:
                self.assertTrue(got[name]["same"], name + ": original bytes")
        # The words really survive, accents and curly quotes included.
        self.assertIn("coração \u201cbrasileiro\u201d",
                      got["cp1252_vtt"]["text"])

    def test_words_on_the_form_say_windows_1252(self):
        self.assertIn("em UTF-8 ou Windows-1252", APP)
        self.assertIn("in UTF-8 or Windows-1252", APP)
        self.assertNotIn("(.srt), em UTF-8, com", APP)

if __name__ == "__main__":
    unittest.main()
