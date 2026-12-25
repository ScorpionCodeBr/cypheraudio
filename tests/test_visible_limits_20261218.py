"""Visible limits, without freezing or promising (cycle 41).

Two queue items, both reproduced first in real headless Chromium,
360px, CPU 4x (labelled cheap phone; shared VM, absolutes noisy,
before/after is the signal):

1. The offline player (``web/``) drew its whole transcript. At the
   parser's own ceiling -- 5,000 synthetic passages -- one draw took
   1,757ms and stood 645,478px tall (about 1,009 phone screens), a
   common-word keystroke 5,421ms, clearing 2,780ms, and the
   playing-second marker walked all 5,000 buttons several times a
   second (20 marks: 900ms). The shelf player got a 250-passage
   ceiling in cycle 40; this one never did. After: draw 132ms,
   common word applied 184ms with the keystroke itself blocking
   1ms (the same 150ms pause as the shelf searches), rare word in
   the last passage still found in 50ms, 20 marks 16ms, no overflow
   at 360px. The search sees every passage and the line above the
   list says the true total; nothing is dropped from the work.

2. A local work past the bundle ceiling still wore an active
   "Bundle for another device" button (reproduced at 667.6 MB):
   the refusal existed only after the tap, on the server. The local
   app already sends its ceiling (``bundle_max_bytes``) and its
   export checks the hash-proven manifest's size, so the card now
   says both numbers instead of selling the tap, with the real
   roads left and no split-bundle promise. No ceiling sent (an
   older app) or an insane one keeps the old card entire. A work
   at or under the ceiling keeps its button: the bundle's own
   index and transcripts ride the same ceiling, which no card can
   know, so the export stays the judge of the last bytes.

CI has no browser, so behaviour here runs the real functions in
Node; the geometry above was measured in Chromium.
"""
import importlib.util
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = (ROOT / "web/app.js").read_text(encoding="utf-8")
NODE = unittest.skipUnless(shutil.which("node"), "node not available")


def run(script):
    # By stdin, not -e: the strings plus the real functions crossed
    # the kernel's single-argument ceiling (cycle 51).
    p = subprocess.run(["node", "-"], input=script, capture_output=True,
                       text=True, timeout=60)
    assert p.returncode == 0, p.stdout + p.stderr


def web_fn(name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, WEB, re.S)
    assert m, name
    return m.group(0)


WEB_STUBS = """
const must = (c, m) => { if (!c) { console.error(m); process.exit(1); } };
class El {
  constructor() { this.children = []; this.attrs = {}; this.dataset = {};
    this.textContent = ""; this._html = ""; this.className = "";
    this.value = ""; this.listeners = {};
    this.classList = { toggle: () => {} }; }
  set innerHTML(v) { this._html = v; if (!v) this.children = []; }
  get innerHTML() { return this._html; }
  appendChild(c) { this.children.push(c); return c; }
  setAttribute(k, v) { this.attrs[k] = v; }
  removeAttribute(k) { delete this.attrs[k]; }
  addEventListener(t, f) { (this.listeners[t] ||= []).push(f); }
  querySelectorAll(sel) {
    const out = [];
    const walk = (e) => e.children.forEach((c) => {
      if (sel === ".cue" && c.className === "cue") out.push(c); walk(c); });
    walk(this); return out; }
}
const els = { transcriptList: new El(), transcriptSearch: new El(),
              transcriptCount: new El() };
const document = { createElement: () => new El() };
var state = { lang: "pt", cues: [], playing: false };
const getPosition = () => 0, totalDuration = () => 100000;
const setPosition = () => {}, play = () => {};
const cuesDrawn = () => els.transcriptList.querySelectorAll(".cue");
const mkCues = (n) => Array.from({ length: n }, (_, i) => ({
  start: i * 5, end: i * 5 + 4,
  text: "Trecho " + i + " da história no ônibus"
    + (i === n - 1 ? " zumbidofinal" : "") }));
"""


def web_code():
    strings = re.search(r"var STRINGS = \{.*?\n\};", WEB, re.S).group(0)
    caps = re.search(r"var MAX_CUES = \d+;.*?var TRANSCRIPT_CAP = \d+;",
                     WEB, re.S)
    # On the old tree there is no ceiling to extract; the tests below
    # then fail on behaviour, which is the point of a regression.
    cap = caps.group(0) if caps else "var MAX_CUES = 5000;"
    return "\n".join([WEB_STUBS, strings, cap] + [web_fn(n) for n in (
        "t", "fmt", "cueText", "escapeHtml", "foldText",
        "renderTranscript", "markCurrentCue")])


def site_code():
    """The cycle-40 harness, reused: real functions, stubbed page."""
    spec = importlib.util.spec_from_file_location(
        "grows", ROOT / "tests/test_network_grows_20261218.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.code()


SITE_WORKS = """
const mkWork = (i, opt) => ({ work_id: String(i).padStart(64, "0"),
  title: "Obra " + i, author: "Autor " + i, license: "CC0",
  trust: opt.trust || "own", local: opt.local !== false,
  chapter_count: 3, manifest_chapter_count: 3, transcript_chapters: [],
  playable_chapters: [0, 1, 2], total_size_bytes: opt.total,
  manifest_size_bytes: opt.manifest === undefined ? opt.total : opt.manifest });
const htmlOf = (i) => cards()[i].innerHTML;
const show = (works, extra) => { netRenderKey = "";
  netStatus = status(works, { bundles: true,
    bundle_max_bytes: 512000000, ...(extra || {}) }); renderNetwork(); };
"""


@NODE
class OfflineTranscriptCeiling(unittest.TestCase):
    def test_five_thousand_passages_bounded_and_search_sees_all(self):
        run(web_code() + """
state.cues = mkCues(5000);
renderTranscript();
must(cuesDrawn().length === 250, "drawn " + cuesDrawn().length);
must(els.transcriptCount.textContent.includes("250 de 5000 trechos"),
     els.transcriptCount.textContent);
must(els.transcriptCount.textContent.includes("busque uma palavra"),
     "the road to the rest is said");
els.transcriptSearch.value = "historia"; renderTranscript();
must(cuesDrawn().length === 250, "common word bounded too");
must(els.transcriptCount.textContent
       .includes("250 de 5000 trechos encontrados"),
     els.transcriptCount.textContent);
els.transcriptSearch.value = "zumbidofinal"; renderTranscript();
must(cuesDrawn().length === 1, "the last passage is never lost");
must(cuesDrawn()[0].dataset.cueIndex === "4999", "and it is the last");
els.transcriptSearch.value = "zzzzqq"; renderTranscript();
must(cuesDrawn().length === 0
     && els.transcriptCount.textContent.includes("Nenhum trecho"),
     "no match still says so");
""")

    def test_small_and_boundary_transcripts_unchanged(self):
        run(web_code() + """
state.cues = mkCues(2); renderTranscript();
must(cuesDrawn().length === 2 && els.transcriptCount.textContent === "",
     "a small transcript keeps its old shape entire");
state.cues = mkCues(250); renderTranscript();
must(cuesDrawn().length === 250 && els.transcriptCount.textContent === "",
     "exactly at the ceiling is not bounded");
state.cues = mkCues(251); renderTranscript();
must(cuesDrawn().length === 250
     && els.transcriptCount.textContent.includes("250 de 251"),
     "one past it says the true total");
els.transcriptSearch.value = "zumbidofinal"; renderTranscript();
must(cuesDrawn().length === 1
     && els.transcriptCount.textContent.includes("1 trecho(s)"),
     "a found few keep the old words");
state.cues = []; els.transcriptSearch.value = ""; renderTranscript();
must(els.transcriptCount.textContent.includes("Sem transcrição"),
     "none is still none");
""")

    def test_hostile_passage_stays_words_and_english_speaks(self):
        run(web_code() + """
state.cues = mkCues(3000);
state.cues[2999].text = "fim <img src=x onerror=alert(1)>";
els.transcriptSearch.value = "onerror"; renderTranscript();
must(cuesDrawn().length === 1, "reachable past the ceiling");
const body = cuesDrawn()[0].children[1];
must(!body.innerHTML.includes("<img"), "never markup: " + body.innerHTML);
must(body.innerHTML.includes("&lt;img"), "the words themselves survive");
state.lang = "en"; els.transcriptSearch.value = ""; renderTranscript();
/* Cycle 77: with no search the list is a window around the heard
   passage, so the line names the drawn interval instead of
   claiming the first 250. */
must(els.transcriptCount.textContent
       .includes("Showing passages 1–250 of 3000 passages"),
     els.transcriptCount.textContent);
""")

    def test_typing_pause_last_words_win_clearing_at_once(self):
        block = re.search(r"var transcriptSearchTimer.*?^\}\);", WEB,
                          re.S | re.M)
        self.assertIsNotNone(block, "the 150ms pause exists")
        run(web_code() + """
let timers = [];
global.setTimeout = (f, ms) => { timers.push([f, ms]); return timers.length; };
global.clearTimeout = () => { timers = []; };
""" + block.group(0) + """
state.cues = mkCues(5000); renderTranscript();
const fire = (v) => { els.transcriptSearch.value = v;
  els.transcriptSearch.listeners.input[0](); };
fire("his"); fire("historia");
must(timers.length === 1 && timers[0][1] === 150,
     "one pause, not a draw a keystroke");
must(els.transcriptCount.textContent.includes("de 5000 trechos —"),
     "nothing drawn yet");
timers[0][0]();
must(els.transcriptCount.textContent.includes("encontrados"),
     "the field as it stands is what fired");
fire("");
must(els.transcriptCount.textContent.includes("de 5000 trechos —"),
     "clearing answers at once");
""")

    def test_cache_moved_and_single_file_is_the_player(self):
        worker = (ROOT / "web/sw.js").read_text(encoding="utf-8")
        version = int(re.search(r'cypheraudio-vox-v(\d+)', worker).group(1))
        self.assertGreaterEqual(version, 11,
                                "cache-first: the fix must reach copies")
        sys.path.insert(0, str(ROOT / "packaging"))
        import build_release
        self.assertEqual((ROOT / "packaging/VOX.html").read_bytes(),
                         build_release.single_file_player())


@NODE
class BundleCeilingOnTheCard(unittest.TestCase):
    def test_past_the_ceiling_words_instead_of_a_refusing_button(self):
        run(site_code() + SITE_WORKS + """
show([mkWork(1, { total: 700000000 })]);
const h = htmlOf(0);
must(!h.includes("data-net-bundle"), "no button that would only refuse");
must(h.includes("rede-bundle-note"), "the limit has its own row");
must(h.includes("667,6 MB") && h.includes("488,3 MB"),
     "both sizes, one ruler: " + h);
must(h.includes("continua ouvível aqui"), "nothing was taken away");
must(h.includes("rede do VOX") && h.includes("cópia menor")
     && h.includes("obras separadas menores"), "the real roads left");
must(!/fatia|parte 1 de|divid/i.test(h.split("rede-bundle-note")[1]),
     "no split bundle promised");
must(h.includes("data-net-listen"), "listening untouched");
""")

    def test_under_exact_and_the_manifest_outranks_the_catalog(self):
        run(site_code() + SITE_WORKS + """
show([mkWork(1, { total: 40000000 }),
      mkWork(2, { total: 512000000 }),
      mkWork(3, { total: 900000000, manifest: 10000000 }),
      mkWork(4, { total: 10000000, manifest: 700000000 })]);
must(htmlOf(0).includes("data-net-bundle"), "under keeps its button");
must(htmlOf(1).includes("data-net-bundle"),
     "exact: the export judges the last bytes, not the card");
must(htmlOf(2).includes("data-net-bundle"),
     "a catalog that lied large takes no button away");
must(!htmlOf(3).includes("data-net-bundle")
     && htmlOf(3).includes("rede-bundle-note"),
     "the manifest the export checks is the size judged");
""")

    def test_older_or_insane_backend_keeps_the_old_card(self):
        run(site_code() + SITE_WORKS + """
const big = [mkWork(1, { total: 700000000 })];
netRenderKey = ""; netStatus = status(big, { bundles: true });
renderNetwork();
must(htmlOf(0).includes("data-net-bundle"),
     "no ceiling sent, no ceiling invented");
for (const bad of ["512000000", 0, -5, null, true, NaN]) {
  show(big, { bundle_max_bytes: bad });
  must(htmlOf(0).includes("data-net-bundle"),
       "insane ceiling " + bad + " changes nothing");
}
show([mkWork(1, { total: 700000000, local: false, trust: "followed" })]);
must(!htmlOf(0).includes("rede-bundle-note"),
     "a work not here was never offered a bundle");
show(big, { bundles: false });
must(!htmlOf(0).includes("rede-bundle-note")
     && !htmlOf(0).includes("data-net-bundle"),
     "no bundle door, no bundle words");
""")

    def test_the_number_is_the_backends_and_a_change_repaints(self):
        run(site_code() + SITE_WORKS + """
const works = [mkWork(1, { total: 200000000 })];
show(works);
must(htmlOf(0).includes("data-net-bundle"), "under the sent ceiling");
/* Only the ceiling changes, key left alone: the poll must repaint. */
netStatus = { ...netStatus, bundle_max_bytes: 100000000 };
renderNetwork();
must(htmlOf(0).includes("rede-bundle-note")
     && htmlOf(0).includes("95,4 MB"),
     "the ceiling said is the one sent, never a baked number");
lang = "en"; show([mkWork(1, { total: 700000000 })]);
must(htmlOf(0).includes("No bundle for this work")
     && htmlOf(0).includes("667.6 MB")
     && htmlOf(0).includes("separate smaller works"),
     "english says the same");
""")

    def test_backend_contract_the_card_reads(self):
        from cypheraudio.bundle import MAX_BUNDLE_TOTAL_BYTES
        from cypheraudio.network import NetworkService
        with tempfile.TemporaryDirectory() as data:
            svc = NetworkService(data, node_port=0, lan_port=0,
                                 sync_interval=3600, enable_dht=False,
                                 enable_upnp=False, enable_lan=False,
                                 seed_starter=False)
            self.assertEqual(svc.status()["bundle_max_bytes"],
                             MAX_BUNDLE_TOTAL_BYTES)
            self.assertTrue(svc.status()["bundles"])


if __name__ == "__main__":
    unittest.main()
