"""Cycle 46 hidden clients, the three cheap ones.

Focus: a bundle in hand, a cheap phone, several files (common 6.0,
technician 7.5, hurried 6.5). Reproduced on 1.6.37 by reading and by
measurement: both manuals and both READMEs promised bundles "phone
to phone" while a phone has no bundle door at all, and the phone
card said nothing about the .zip that arrives by message; a shelf
track said its duration but never its size (0.8-9.6 MB measured --
money on a prepaid plan), though shelf.json already carries the
bytes; and the directory box read any file whole into memory with
no cap, never cleared its input (the same file again fired no
change), and the server's refusal past its 4 MiB body arrived as a
broken pipe, not words. The bigger slices (a file door on the
phone, a deadline in the service worker, a note inside the bundle
in two steps, preview progress) stay named in the queue.
"""

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order
HTML = (ROOT / "site/index.html").read_text(encoding="utf-8")
NODE = unittest.skipUnless(shutil.which("node"), "node not available")


def fn(name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, APP, re.S)
    assert m, name
    return m.group(0)


def strings():
    # cycle 84: rede* words live in net.js (NET_STR), merged on load
    return (re.search(r'const SITE_URL = "[^"]+";\nconst STR = \{.*?\n\};',
                      APP, re.S).group(0)
            + "\n" + re.search(r"const NET_STR = \{.*?\n\};", APP, re.S).group(0)
            + "\nfor (const l of Object.keys(NET_STR))"
              " Object.assign(STR[l], NET_STR[l]);")


def run_node(script):
    p = subprocess.run(["node", "-e", script], capture_output=True,
                       text=True, timeout=90)
    assert p.returncode == 0, p.stdout + p.stderr
    return p.stdout


MUST = ('const must=(c,m)=>{if(!c){console.error(m);'
        'process.exit(1);}};\n')


@NODE
class PhoneTruth(unittest.TestCase):
    def test_no_phone_to_phone_promise_anywhere(self):
        for name in ("docs/manual.pt-BR.md", "docs/manual.md",
                     "README.md", "README.pt-BR.md"):
            text = (ROOT / name).read_text(encoding="utf-8")
            self.assertNotIn("celular para celular", text, name)
            self.assertNotIn("phone to phone", text.lower(), name)
        pt = (ROOT / "docs/manual.pt-BR.md").read_text(encoding="utf-8")
        en = (ROOT / "docs/manual.md").read_text(encoding="utf-8")
        self.assertIn("o\ncelular não faz nem abre pacote", pt)
        self.assertIn("não\n descompacte".replace("\n ", "\n"), pt)
        self.assertIn("ainda não existe", pt)
        self.assertIn("neither make nor open a bundle", en)
        self.assertIn("does not exist yet", en)

    def test_phone_card_says_where_the_zip_opens(self):
        out = run_node(
            "let lang='pt';\n" + strings() + fn("fmtBytes") + """
console.log(JSON.stringify([STR.pt.downloadPhoneOffline,
                            STR.en.downloadPhoneOffline]));""")
        pt, en = json.loads(out)
        self.assertIn(".zip", pt)
        self.assertIn("o celular ainda não abre", pt)
        self.assertIn("sem descompactar", pt)
        self.assertIn("você", pt)
        self.assertIn("cannot open it yet", en)
        self.assertIn("without unzipping", en)
        # No-JS page says the same Portuguese the script would.
        self.assertIn(f'data-i18n="downloadPhoneOffline">{pt}<', HTML)


@NODE
class TrackSizeBeforeTheTap(unittest.TestCase):
    def test_real_shelf_bytes_are_the_real_files(self):
        tracks = json.loads((ROOT / "site/shelf.json")
                            .read_text(encoding="utf-8"))
        self.assertEqual(len(tracks), 30)
        for t in tracks:
            real = ROOT / "site" / t["file"]
            self.assertTrue(real.is_file(), t["file"])
            self.assertEqual(t["bytes"], real.stat().st_size, t["id"])

    def test_card_shows_size_and_only_honest_numbers(self):
        stubs = MUST + """
let lang = "pt", current = -1;
const shelfQuality = "quality", shelfHasLight = false;
const lightFile = () => "", playsLight = () => false;
const audio = { paused: true };
const document = { createElement: () => ({ setAttribute() {} }) };
const esc = (s) => String(s == null ? "" : s)
  .replace(/&/g, "&amp;").replace(/</g, "&lt;");
const fmt = (s) => Math.floor(s / 60) + ":" +
  String(Math.floor(s % 60)).padStart(2, "0");
const initials = () => "X", title = (t) => t.id,
  performer = () => "", categoryOf = () => ({ title: "cat" }),
  licenseWord = () => "Domínio público", notes = () => "",
  downloadName = () => "x.ogg", attribution = () => "";
"""
        script = (stubs + fn("named") + fn("fmtBytes") + fn("honestBytes")
                  + fn("sizedWords") + fn("trackChapters")
                  + fn("trackCard") + r"""
const d = { cat: "Clássica", chaptersLabel: "Capítulos",
  chapterN: (n) => "Capítulo " + n, listen: "Ouvir",
  download: "Baixar", source: "Fonte", hash: "Hash" };
const base = { id: "t", composer: "C", duration_seconds: 300,
  license: "PD", file: "audio/t.ogg", sha256: "ab".repeat(32) };
let html = trackCard({ ...base, bytes: 9582203 }, 0, d).innerHTML;
must(html.includes("9,1 MB"), "pt size badge: " + html);
must(html.indexOf("5:00") < html.indexOf("9,1 MB"),
     "size beside the duration");
lang = "en";
html = trackCard({ ...base, bytes: 9582203 }, 0, d).innerHTML;
must(html.includes("9.1 MB"), "en size badge");
lang = "pt";
for (const bad of [undefined, 0, -5, "9582203", NaN, Infinity]) {
  html = trackCard({ ...base, bytes: bad }, 0, d).innerHTML;
  must(!/MB|KB|NaN|Infinity/.test(html),
       "invented a size for " + String(bad) + ": " + html);
}
""")
        run_node(script)


@NODE
class DirectoryCapAndCleanInput(unittest.TestCase):
    def test_big_file_never_read_or_sent_and_input_always_clean(self):
        start = APP.index('$("redeDirFile").addEventListener')
        end = APP.index("const bundleListen", start)
        handler = APP[start:end]
        cap = re.search(r"const DIR_FILE_MAX_BYTES = [^;]+;", APP).group(0)
        script = (MUST + "let lang='pt';\n" + strings() + fn("fmtBytes")
                  + cap + r"""
let onChange = null, sent = [], msgs = [], reads = 0;
const $ = (id) => ({ addEventListener: (ev, f) => { onChange = f; } });
const netFormMsg = (form, key, args) => msgs.push([form, key, args]);
const netFormError = (form, e) => msgs.push([form, "ERR", String(e)]);
const netRefresh = () => Promise.resolve();
const netApi = (path, body) => { sent.push([path, body]);
  return Promise.resolve({ result: { queued: true } }); };
""" + handler + r"""
(async () => {
  const pick = (file) => { const input = { files: [file],
      value: "C:\\fakepath\\x.json" };
    onChange({ target: input }); return input; };
  /* A wrong file, hundreds of MB: refused in words, never read,
     never sent, input clean so the same pick speaks again. */
  const huge = { size: 400 * 1024 * 1024,
    text: () => { reads += 1; return Promise.resolve("{}"); } };
  let input = pick(huge);
  must(input.value === "", "input not cleaned on refusal");
  must(reads === 0 && sent.length === 0, "huge file read or sent");
  must(msgs.length === 1 && msgs[0][1] === "redeDirTooLarge",
       "no words for the refusal: " + JSON.stringify(msgs));
  const words = STR.pt.redeDirTooLarge(...msgs[0][2]);
  must(words.includes("400,0 MB") && words.includes("3,0 MB")
       && words.includes("você") && /nada foi enviado/.test(words),
       "pt refusal: " + words);
  lang = "en";
  must(/nothing was sent/.test(STR.en.redeDirTooLarge(...msgs[0][2])),
       "en refusal");
  lang = "pt";
  input = pick(huge);            /* the same file again: not silence */
  must(msgs.length === 2, "second pick met silence");
  /* A real small directory still travels, and the input is clean
     on success too. */
  const small = { size: 2048,
    text: () => Promise.resolve('{"peers":[]}') };
  input = pick(small);
  must(input.value === "", "input not cleaned on success");
  await new Promise((r) => setTimeout(r, 20));
  must(sent.length === 1 && sent[0][0] === "/api/rede/diretorio"
       && sent[0][1].texto === '{"peers":[]}', "small file not sent");
  must(msgs[2][1] === "redeDirQueued", "success not said");
  /* Exactly at the cap is allowed; one byte past it is not. */
  pick({ size: DIR_FILE_MAX_BYTES, text: () => Promise.resolve("{}") });
  await new Promise((r) => setTimeout(r, 20));
  must(sent.length === 2, "at-cap file refused");
  pick({ size: DIR_FILE_MAX_BYTES + 1,
         text: () => { reads += 1; return Promise.resolve("{}"); } });
  must(reads === 0 && sent.length === 2, "past-cap file travelled");
  must(DIR_FILE_MAX_BYTES < 4 * 1024 * 1024,
       "client cap must leave room inside the server body");
})();
""")
        run_node(script)


if __name__ == "__main__":
    unittest.main()
