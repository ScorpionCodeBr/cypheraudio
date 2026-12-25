"""Imported work in sight; audio chunks stored, not re-deflated (cycle 43).

Hidden clients found three cheap truths. A successful bundle import
said "ready in the list above" while an active search that did not
match it, or the page of 60, hid it from that list. A file refused
as too large kept the field filled, so choosing it again fired no
change at all -- a tap into silence. And export deflated audio that
was already compressed: 34.8 MB of real shelf Ogg took about 19x
the stored time to save 1%, and the importer paid the inflate too.

Success now clears the search and opens the work's group far enough
to hold it, the too-large refusal clears the field, and chunks ride
stored while bundle.json and transcripts still deflate. The content
is the equivalence: the same manifest, chunks and transcripts come
back, and a bundle written the old all-deflated way still imports.
Declared trade: uncompressed WAV makes a WAV-sized bundle.
"""
import hashlib
import re
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

from cypheraudio.bundle import export_bundle, import_bundle

ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n" + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, load order
NODE = unittest.skipUnless(shutil.which("node"), "node not available")


def fn(name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, APP, re.S)
    assert m, name
    return m.group(0)


CAP = re.search(r"const BUNDLE_FILE_MAX_BYTES = [^;]+;", APP).group(0)

STUBS = """
let lang = "pt";
const STR = { pt: { redeBundleSendFail: "x" } };
const must = (c, m) => { if (!c) { console.error(m); process.exit(1); } };
let form = [], renders = 0, clears = 0;
const netFormMsg = (f, key, args) => form.push([f, key, args]);
const netFormError = (f, e) => form.push([f, "erro", e.message]);
let netBundleImported = null;
const renderBundleListen = () => {};
const netFormState = {};
const renderNetFormMsgs = () => {};
const renderNetBundleProgress = () => {};
const renderSearchClears = () => { clears += 1; };
const renderNetwork = () => { renders += 1; };
const els = {};
const $ = (id) => els[id] ||= { disabled: false, value: "", hidden: true };
let netQuery = "", netCardCaps = {}, netSearchTimer = null;
let netStatus = { works: [] };
const netWorkById = (id) =>
  (netStatus.works || []).find((w) => w.work_id === id);
let fresh = null;
const netRefresh = () => { if (fresh) netStatus = fresh;
  return Promise.resolve(); };
let netBundleImporting = false, netBundleState = null;
let netBundleXhr = null, netBundleCancelled = null;
let answer = null;
const sendBundleFile = () => Promise.resolve(answer);
const tick = () => new Promise((r) => setTimeout(r, 25));
"""

CODE = STUBS + CAP + "\n" + "\n".join(
    fn(n) for n in ("revealImportedNetWork", "importNetBundle"))


def run(script):
    p = subprocess.run(["node", "-e", CODE + script], capture_output=True,
                       text=True, timeout=60)
    assert p.returncode == 0, p.stdout + p.stderr


@NODE
class ImportedWorkInSight(unittest.TestCase):
    def test_search_and_page_of_sixty_no_longer_hide_the_import(self):
        run("""
(async () => {
  /* A search that matches nothing imported, with its debounce
     still pending, and 61 works in the bundle group afterwards:
     the imported one last, past the page of 60. */
  netQuery = "zzz nada"; $("redeSearch").value = "zzz nada";
  netCardCaps = { bundle: 60, own: 180 };
  netSearchTimer = setTimeout(() => { netQuery = "zzz nada"; }, 5);
  fresh = { works: Array.from({ length: 61 }, (_, i) =>
    ({ work_id: "w" + i, trust: "bundle" })) };
  answer = { result: { state: "imported", title: "Aula",
                       work_id: "w60", missing_transcripts: 0 } };
  $("redeBundleFile").value = "pacote.zip";
  importNetBundle({ size: 99 });
  await tick(); await tick();
  must(netQuery === "" && $("redeSearch").value === "",
       "search cleared, pending debounce retired with it");
  must(netCardCaps.bundle === 120,
       "the group opens far enough to hold the 61st work");
  must(!("own" in netCardCaps), "other pages back to pages of 60");
  must(renders >= 1 && clears >= 1, "redrawn, clear button in step");
  must(form.at(-1)[1] === "redeBundleImported"
    && $("redeBundleFile").value === "", "success word, field usable");
  /* No search, work already in sight: nothing is disturbed. */
  netCardCaps = { bundle: 120 }; renders = 0;
  answer = { result: { state: "already", title: "Aula",
                       work_id: "w3", missing_transcripts: 0 } };
  importNetBundle({ size: 99 });
  await tick();
  must(netCardCaps.bundle === 120 && renders === 0,
       "a work already in sight moves nothing");
})();
""")

    def test_too_large_refusal_clears_the_field(self):
        run("""
$("redeBundleFile").value = "enorme.zip";
importNetBundle({ size: BUNDLE_FILE_MAX_BYTES + 1 });
must(form.at(-1)[1] === "redeBundleErrTooLarge", "refused in words");
must($("redeBundleFile").value === "",
     "choosing the same file again answers again");
must(!netBundleImporting, "nothing held");
""")


def sha(data):
    return hashlib.sha256(data).hexdigest()


CHUNK = bytes(range(256)) * 400          # stands in for compressed audio
TRANSCRIPT = "WEBVTT\n\n" + "00:00.000 --> 00:02.000\nOlá, ouvinte.\n\n" * 200


def manifest():
    return {
        "title": "Aula", "author": "Autora", "language": "pt-BR",
        "license": "public domain", "description": "",
        "created_at": "2026-01-01T00:00:00Z",
        "chapters": [{
            "id": "chapter-1", "title": "Um", "start_seconds": 0.0,
            "duration_seconds": 10.0, "chunk_hashes": [sha(CHUNK)],
            "size_bytes": len(CHUNK), "language": "pt-BR",
            "transcript_hash": sha(TRANSCRIPT.encode("utf-8")),
        }],
    }


class StoredAudioChunks(unittest.TestCase):
    def test_chunks_stored_text_deflated_content_identical(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "aula.zip"
            export_bundle(path, manifest(), {sha(CHUNK): CHUNK},
                          transcripts={"chapter-1": TRANSCRIPT})
            with zipfile.ZipFile(path) as archive:
                kinds = {i.filename: i.compress_type
                         for i in archive.infolist()}
                entries = {n: archive.read(n) for n in archive.namelist()}
            self.assertEqual(kinds["chunks/" + sha(CHUNK)],
                             zipfile.ZIP_STORED)
            self.assertEqual(kinds["bundle.json"], zipfile.ZIP_DEFLATED)
            self.assertEqual(kinds["transcript/chapter-1.vtt"],
                             zipfile.ZIP_DEFLATED)
            got = import_bundle(path)
            self.assertEqual(got["manifest"], manifest())
            self.assertEqual(got["chunks"], {sha(CHUNK): CHUNK})
            self.assertEqual(got["transcripts"],
                             {"chapter-1": TRANSCRIPT})
            # A bundle written the old all-deflated way still imports,
            # byte-identical in content: only the coat changed.
            old = Path(tmp) / "velho.zip"
            with zipfile.ZipFile(old, "w",
                                 compression=zipfile.ZIP_DEFLATED) as a:
                for name, data in entries.items():
                    a.writestr(name, data)
            again = import_bundle(old)
            self.assertEqual(again["manifest"], got["manifest"])
            self.assertEqual(again["chunks"], got["chunks"])
            self.assertEqual(again["transcripts"], got["transcripts"])


if __name__ == "__main__":
    unittest.main()
