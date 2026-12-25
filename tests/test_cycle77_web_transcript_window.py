"""Cycle 77: the offline player's transcript follows the heard passage.

``web/app.js`` drew only the first TRANSCRIPT_CAP (250) passages
matching the search; with no search, ``markCurrentCue`` could only
mark drawn nodes, so past passage 250 the passage being heard was
never marked nor even visible -- and a long chapter easily passes
250 passages. Now, with no search and more passages than the cap,
the player draws a 250-passage window around the passage being
heard (the last one whose start the position reached). The window
moves only when the heard passage leaves it, re-centring with the
heard passage about 60 passages in, and the count line says the
drawn interval honestly in both languages. A running search keeps
the old first-matches behaviour and strings entire, and a
transcript at or under the cap is untouched.

Behaviour runs the real functions from web/app.js in Node against
stub elements, in the pattern of test_visible_limits_20261218.py.
Emulation, labelled: no real browser; the author's Windows 11
retest is the final proof.
"""
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = (ROOT / "web/app.js").read_text(encoding="utf-8")
NODE = unittest.skipUnless(shutil.which("node"), "node not available")


def run(script):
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
    const s = new Set();
    this.classList = { toggle: (c, on) => { on ? s.add(c) : s.delete(c); },
                       contains: (c) => s.has(c) }; }
  set innerHTML(v) { this._html = v; if (!v) this.children = []; }
  get innerHTML() { return this._html; }
  appendChild(c) { this.children.push(c); return c; }
  setAttribute(k, v) { this.attrs[k] = v; }
  getAttribute(k) { return this.attrs[k]; }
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
let position = 0;
const getPosition = () => position, totalDuration = () => 100000;
const setPosition = (p) => { position = p; }, play = () => {};
const drawn = () => els.transcriptList.querySelectorAll(".cue");
const drawnIdx = () => drawn().map((n) => Number(n.dataset.cueIndex));
const mkCues = (n) => Array.from({ length: n }, (_, i) => ({
  start: i * 5, end: i * 5 + 4, text: "Trecho " + i + " da fala" }));
"""


def web_code():
    strings = re.search(r"var STRINGS = \{.*?\n\};", WEB, re.S).group(0)
    caps = re.search(r"var MAX_CUES = \d+;.*?var TRANSCRIPT_CAP = \d+;",
                     WEB, re.S).group(0)
    return "\n".join([WEB_STUBS, strings, caps] + [web_fn(n) for n in (
        "t", "fmt", "cueText", "escapeHtml", "foldText",
        "renderTranscript", "markCurrentCue")])


class StaticContract(unittest.TestCase):
    def test_window_string_exists_in_both_languages(self):
        self.assertEqual(WEB.count("cuesWindow: function (from, to, total)"), 2)
        self.assertIn("a lista acompanha o que você está ouvindo", WEB)
        self.assertIn("the list follows what you are hearing", WEB)

    def test_window_state_and_guard_are_module_level(self):
        self.assertIn("var transcriptWindowStart = 0;", WEB)
        self.assertIn("var transcriptRendering = false;", WEB)
        body = web_fn("markCurrentCue")
        self.assertIn("transcriptRendering", body)
        self.assertIn("renderTranscript();", body)


@NODE
class TranscriptWindow(unittest.TestCase):
    def test_window_around_the_heard_passage(self):
        # (a) 900 passages, no search, position at passage ~600: the
        # drawn window holds 600, not passage 0, and the count line
        # names the drawn interval.
        run(web_code() + """
state.cues = mkCues(900);
position = state.cues[600].start;
renderTranscript();
const idx = drawnIdx();
must(idx.length === 250, "one window drawn, got " + idx.length);
must(idx.includes(600), "the heard passage is drawn");
must(!idx.includes(0), "passage 0 is not drawn");
must(idx[0] === 540 && idx[idx.length - 1] === 789,
     "window re-centres ~60 in: " + idx[0] + ".." + idx[idx.length - 1]);
must(els.transcriptCount.textContent
       .includes("Mostrando os trechos 541–790 de 900 trechos"),
     els.transcriptCount.textContent);
must(els.transcriptCount.textContent.includes("a lista acompanha"),
     "the line says the list follows the listening");
const cur = drawn().find((n) => Number(n.dataset.cueIndex) === 600);
must(cur.classList.contains("is-current")
     && cur.getAttribute("aria-current") === "true",
     "the heard passage is marked");
state.lang = "en"; renderTranscript();
must(els.transcriptCount.textContent
       .includes("Showing passages 541–790 of 900 passages"),
     els.transcriptCount.textContent);
""")

    def test_window_at_the_start_is_the_old_opening(self):
        # (b) Position at the start: the first 250, as before, with
        # the honest interval line.
        run(web_code() + """
state.cues = mkCues(900);
position = 0;
renderTranscript();
const idx = drawnIdx();
must(idx.length === 250 && idx[0] === 0 && idx[idx.length - 1] === 249,
     "the opening window is the first 250");
must(els.transcriptCount.textContent
       .includes("Mostrando os trechos 1–250 de 900 trechos"),
     els.transcriptCount.textContent);
""")

    def test_crossing_the_edge_moves_the_window_once(self):
        # (c) markCurrentCue past the drawn edge re-renders once
        # around the new heard passage and marks it; moving inside
        # the window never moves the window.
        run(web_code() + """
state.cues = mkCues(900);
position = 0;
renderTranscript();
must(drawnIdx()[0] === 0, "starts at the opening");
position = state.cues[300].start;
markCurrentCue(position);
let idx = drawnIdx();
must(idx[0] === 240 && idx.includes(300) && !idx.includes(0),
     "the window followed the heard passage: " + idx[0]);
const cur = drawn().find((n) => Number(n.dataset.cueIndex) === 300);
must(cur.classList.contains("is-current")
     && cur.getAttribute("aria-current") === "true",
     "the new heard passage is marked after the move");
position = state.cues[400].start;
markCurrentCue(position);
idx = drawnIdx();
must(idx[0] === 240, "inside the window, the window stays: " + idx[0]);
must(drawn().find((n) => Number(n.dataset.cueIndex) === 400)
       .classList.contains("is-current"), "and the mark still follows");
position = state.cues[100].start;
markCurrentCue(position);
idx = drawnIdx();
must(idx[0] === 40 && idx.includes(100),
     "seeking back before the window moves it back too: " + idx[0]);
""")

    def test_search_and_small_transcripts_unchanged(self):
        run(web_code() + """
state.cues = mkCues(900);
position = state.cues[600].start;
els.transcriptSearch.value = "fala"; renderTranscript();
must(drawnIdx().length === 250 && drawnIdx()[0] === 0,
     "a search still draws its first matches from the top");
must(els.transcriptCount.textContent
       .includes("250 de 900 trechos encontrados"),
     els.transcriptCount.textContent);
els.transcriptSearch.value = "";
state.cues = mkCues(250); position = 0; renderTranscript();
must(drawnIdx().length === 250 && els.transcriptCount.textContent === "",
     "exactly at the cap keeps the old silent shape");
state.cues = mkCues(3); renderTranscript();
must(drawnIdx().length === 3 && els.transcriptCount.textContent === "",
     "a small transcript is untouched");
""")


if __name__ == "__main__":
    unittest.main()
