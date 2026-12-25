"""A big book on a cheap device: no quadratic, no chip wall, no lie.

Cycle 49 hidden clients, synthetic 180-part book labelled as such:
the room measures rehashed the whole manifest per chapter and
extension (155 s measured for the loop), the transcript panel drew
every chapter chip with no scroll of its own, and Continue said
"1:00 left" at 90% in part 3 of 180. Real service methods and real
interface functions run below (Node emulation, no browser, no live
network).
"""
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from cypheraudio.manifest import canonical_json
from tests.test_network import make_service

ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order
CSS = (ROOT / "site/style.css").read_text(encoding="utf-8")
NODE = unittest.skipUnless(shutil.which("node"), "node not available")


class CountingManifest:
    """work_id rehashes the whole manifest in the real class; count
    the reads instead of trusting a fragile stopwatch."""

    def __init__(self, sizes):
        self.chapters = [SimpleNamespace(size_bytes=n) for n in sizes]
        self.reads = 0

    @property
    def work_id(self):
        self.reads += 1
        return "a" * 64

    @property
    def total_size_bytes(self):
        return sum(c.size_bytes for c in self.chapters)

    def to_dict(self):
        return {"chapters": len(self.chapters)}


class IdentityOnce(unittest.TestCase):
    def test_room_measures_read_the_identity_exactly_once(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            book = CountingManifest([4_800_000] * 180)
            self.assertEqual(service._playable_copy_room(book),
                             180 * 4_800_000)
            self.assertEqual(book.reads, 1)
            book.reads = 0
            needed, deltas, _ = service._bundle_room(book, {"b" * 64: 10})
            self.assertEqual(book.reads, 1)
            self.assertEqual(deltas, {"b" * 64: 10})
            self.assertGreater(needed, 180 * 4_800_000)

    def test_same_numbers_as_before_with_files_present_and_absent(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest = CountingManifest([1000, 1000, 500])
            here = service.audio_dir / ("a" * 64)
            here.mkdir(parents=True, exist_ok=True)
            (here / "0.mp3").write_bytes(b"x" * 400)
            (here / "1.mp3").write_bytes(b"x" * 2000)  # stale oversize
            # Per chapter: 600 missing + 0 (oversize pays no other
            # chapter) + 500 missing whole.
            self.assertEqual(service._playable_copy_room(manifest), 1100)
            chunks = service.root / "node" / "chunks"
            chunks.mkdir(parents=True, exist_ok=True)
            (chunks / ("b" * 64)).write_bytes(b"x" * 30)
            needed, deltas, manifest_delta = service._bundle_room(
                manifest, {"b" * 64: 100, "c" * 64: 50})
            self.assertEqual(deltas, {"b" * 64: 70, "c" * 64: 50})
            self.assertEqual(manifest_delta,
                             len(canonical_json(manifest.to_dict())))
            # 120 chunks + manifest + (2500 total - 2400 copy held).
            self.assertEqual(needed, 120 + manifest_delta + 100)


def fn(name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, APP, re.S)
    assert m, name
    return m.group(0)


def run(script):
    p = subprocess.run(["node", "-e", script], capture_output=True,
                       text=True, timeout=60, cwd=ROOT)
    assert p.returncode == 0, p.stdout + p.stderr
    return p.stdout


@NODE
class ContinueMeasuresTheBook(unittest.TestCase):
    def test_part_3_of_180_with_and_without_durations(self):
        ats = re.findall(r"continueAt: (\(pos, left\) => [^\n]+),", APP)
        self.assertEqual(len(ats), 2)
        out = run(fn("fmt") + fn("continueProgress") + """
const pt = %s, en = %s;
const e = {pos: 540, chapter: 2};
const bare = continueProgress(e, 600, 180, null);
const partial = continueProgress(e, 600, 180,
  Array.from({length: 180}, (_, i) => i ? 600 : null));
const full = continueProgress(e, 600, 180, Array(180).fill(600));
const one = continueProgress({pos: 540, chapter: 0}, 600, 1, null);
const track = continueProgress({pos: 90}, 240, 1, null);
console.log(JSON.stringify({bare, partial, full, one, track,
  ptFull: pt(fmt(540), fmt(full.left)),
  enFull: en(fmt(540), fmt(full.left)),
  ptBare: pt(fmt(540), bare.left ? fmt(bare.left) : ""),
  ptOne: pt(fmt(540), fmt(one.left))}));
""" % (ats[0], ats[1]))
        import json
        r = json.loads(out)
        # No durations: chapters counted, no invented hours.
        self.assertEqual(r["bare"], {"left": None, "pct": 2})
        self.assertEqual(r["partial"], r["bare"])
        self.assertNotIn("faltam", r["ptBare"])
        # Complete durations: the exact book, 29:31:00 still ahead.
        self.assertEqual(r["full"]["left"], 180 * 600 - 1740)
        self.assertEqual(r["full"]["pct"], 2)
        self.assertIn("faltam 29:31:00", r["ptFull"])
        self.assertIn("29:31:00 left", r["enFull"])
        # One chapter and a shelf track: today's words, unchanged.
        self.assertEqual(r["one"], {"left": 60, "pct": 90})
        self.assertIn("faltam 1:00", r["ptOne"])
        self.assertEqual(r["track"], {"left": 150, "pct": 38})


@NODE
class ChipBoxScrolls(unittest.TestCase):
    def test_css_cap_and_active_chip_brought_inside(self):
        m = re.search(r"\.transcript-chapters\{([^}]*)\}", CSS)
        self.assertIn("max-height:132px", m.group(1))
        self.assertIn("overflow-y:auto", m.group(1))
        out = run("""
let made = 0;
function el() { return {children: [], style: {}, scrollTop: 0,
  offsetTop: 0, offsetHeight: 44, clientHeight: 132, className: "",
  setAttribute() {}, addEventListener() {}, focus() {},
  replaceChildren(...c) { this.children = c; },
  querySelector(sel) { return this.children.find(
    (c) => c.className.includes("is-active")) || null; }}; }
const els = {};
const $ = (id) => els[id] || (els[id] = el());
const document = {createElement() { const c = el();
  c.offsetTop = Math.floor(made++ / 3) * 52; return c; },
  activeElement: null};
let lang = "pt", transcriptHeadKey = "";
let transcriptState = {open: true, work_id: "w", chapter: 120};
let netPlay = {chapter: 120, chapters: 180, title: "Livro",
               split_parts: true};
const transcriptChapters = () =>
  Array.from({length: 180}, (_, i) => i);
const STR = {pt: {transcript: "Transcrição",
  redePart: (a, b) => "parte " + a + " de " + b,
  redeChapter: (a, b) => "capítulo " + a + " de " + b,
  transcriptPlayingOtherPart: (n) => "tocando a parte " + n,
  transcriptPlayingOther: (n) => "tocando o capítulo " + n,
  transcriptClose: "Fechar", transcriptSearchLabel: "Buscar",
  transcriptSearchPlaceholder: "palavra", transcriptRetry: "De novo",
  transcriptPartsLabel: "Partes", transcriptChaptersLabel: "Capítulos",
  partN: (n) => "Parte " + n, chapterN: (n) => "Capítulo " + n}};
""" + fn("renderTranscriptHead") + """
renderTranscriptHead();
const box = els.transcriptChapters;
const active = box.querySelector(".chip.is-active");
console.log(JSON.stringify({chips: box.children.length,
  active: active.textContent, scrollTop: box.scrollTop,
  activeTop: active.offsetTop}));
""")
        import json
        r = json.loads(out)
        self.assertEqual(r["chips"], 180)
        self.assertEqual(r["active"], "Parte 121")
        # Scrolled so the active chip sits inside the 132px box.
        self.assertGreater(r["scrollTop"], 0)
        self.assertLessEqual(r["scrollTop"], r["activeTop"])
        self.assertLess(r["activeTop"] - r["scrollTop"], 132)


if __name__ == "__main__":
    unittest.main()
