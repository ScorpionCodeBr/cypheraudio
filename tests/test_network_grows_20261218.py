"""The network grows without freezing (cycle 40, response speed).

Cycle 39 measured it in real headless Chromium, 360px, CPU 4x
(labelled cheap phone), synthetic works: network cards had no cap,
so one full legal catalog (2,000 works) took 5.9s to draw, 4.8s a
search keystroke, and every 5-second poll during a download
repainted all of it -- frozen for as long as the download lasted.
A peer arriving (3 -> 4) repainted everything for one header
number; fields at backend caps stood whole in the card (500 such
works, tens of seconds; one card over 3,000px); 200 chapter titles
stood 23.2 phone screens tall; a transcript redrew 1,000 passages
a keystroke. Nobody meets this today -- there is no live volunteer
network yet -- but it was the ceiling on the network ever growing.

This front remeasured the same paths on the same harness before
and after (shared VM, absolutes inflated, before/after is the
signal): 2,000 works 2,871 -> 157ms, peer poll 3,601 -> 90ms,
download poll 4,331 -> 48ms with the count updated in place,
search matching everything 4,758 -> 82ms, keystroke blocking
8,067 -> 17ms (150ms pause, last words always drawn), 500
maximum-field works 30,780 -> 114ms, transcript common word
891 -> 99ms. On screen, verified by scrolling to them: a
maximum-field card is 542px with the whole text still in the page
and the search, 200 chapters fold behind "Capitulos (200)" and
open whole, focus stays on "Mostrar mais", pages reach the last
work, and a message on an undrawn card becomes a notice.

Equivalence is the contract: the search sees every work, headings
and counts say true totals, every work is reachable in pages of
60, nothing was removed. CI has no browser, so behaviour here runs
the real functions in Node and the geometry pins the CSS measured
above.
"""
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order
CSS = (ROOT / "site/style.css").read_text(encoding="utf-8")
NODE = unittest.skipUnless(shutil.which("node"), "node not available")


def fn(name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, APP, re.S)
    assert m, name
    return m.group(0)


def strings():
    m = re.search(r'const SITE_URL = "[^"]+";\nconst STR = \{.*?\n\};',
                  APP, re.S)
    assert m, "STR"
    # cycle 84: rede* words live in net.js (NET_STR),
    # merged into STR in load order, as net.js does.
    return (m.group(0) + "\n" + re.search(r"const NET_STR = \{.*?\n\};", APP, re.S).group(0)
            + "\nfor (const l of Object.keys(NET_STR))" " Object.assign(STR[l], NET_STR[l]);")


def block(start):
    m = re.search(re.escape(start) + r".*?^\}\);", APP, re.S | re.M)
    assert m, start
    return m.group(0)


def run(script):
    # Stdin, not argv: the real strings plus the real functions
    # outgrew the kernel's single-argument ceiling.
    p = subprocess.run(["node", "-"], input=script,
                       capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stdout + p.stderr


STUBS = """
let lang = "pt";
let netPlay = null, netStatus = null, netQuery = "", netRenderKey = "";
let netCardCaps = {}, netShelfNameDirty = false, netCardState = {};
const netListenWaiting = new Set(), netBundleBusy = new Set();
const netDetailsCache = {}, netDetailsBusy = new Set();
const must = (c, m) => { if (!c) { console.error(m); process.exit(1); } };
class El {
  constructor() { this.children = []; this.hidden = false; this.attrs = {};
    this.textContent = ""; this._html = ""; this.className = "";
    this.disabled = false; this.value = ""; this.listeners = {};
    this.clears = 0; }
  set innerHTML(v) { this._html = v; if (!v) { this.children = []; this.clears++; } }
  get innerHTML() { return this._html
    + this.children.map((c) => c.innerHTML + c.textContent).join(""); }
  appendChild(c) { this.children.push(c); return c; }
  append(...cs) { this.children.push(...cs); }
  replaceChildren(...cs) { this.children = cs; }
  setAttribute(k, v) { this.attrs[k] = v; }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  addEventListener(t, f) { (this.listeners[t] ||= []).push(f); }
}
const els = {};
const $ = (id) => (els[id] ||= new El());
let docQuery = () => [];
const document = { createElement: () => new El(),
                   querySelectorAll: (s) => docQuery(s) };
const netMsg = () => {};
const captureFocus = () => null;
const restoreFocus = () => {};
const renderBundleListen = () => {};
const reconcileNetWaits = () => {}; /* cycle 42: proved in the real-script harness */
let netSortRecent = false, tracks = [];  /* cycle 51: arrivals order */
let netOnlyHere = false;  /* cycle 108: only-on-this-device filter */
const dlRateSamples = new Map();  /* cycle 80: proved in its own harness */
const renderNetSort = () => {};  /* cycle 51: chips outside the list */
const flat = (e) => [e, ...e.children.flatMap(flat)];
const cards = () => flat(els.redeObras)
  .filter((e) => e.className.includes("rede-card"));
const moreBtns = () => flat(els.redeObras)
  .filter((e) => e.getAttribute("data-net-more"));
const mk = (n, trust, off) => Array.from({ length: n }, (_, i) => ({
  work_id: String((off || 0) + i).padStart(64, "0"),
  title: "Obra numero " + ((off || 0) + i) + " sobre historia",
  author: "Autor " + (i % 9), license: "CC0", total_size_bytes: 1024,
  trust: trust || "followed", local: false, chapter_count: 2,
  transcript_chapters: [], playable_chapters: [] }));
const status = (works, extra) => ({ enabled: true, peers_online: 3,
  downloads: {}, curators: [], blocked_works: [], works, ...extra });
"""

def code(wire=False):
    parts = [STUBS, strings()] + [fn(n) for n in (
        "esc", "named", "setText", "fmt", "initials", "licenseWord", "curatorName",
        "fmtBytes", "chaptersOf", "playableOf", "fold", "matchesNetQuery", "netQueryMatches",
        "splitReasonText", "netMsgText", "netCardMsgHtml", "renderNetNotices",
        "sharedCuratorKeys", "renderShelfNameForm", "chapterRanges", "partialHeldOf", "saneWhen", "firstSeenWhen", "arrivedWords",
        "recentFirst", "downloadIntentOf", "intentTryWhen", "intentLineOf", "netWorkCard", "netWorkHere",
        "diskLine", "syncWhen", "syncLine", "clockLine",
        "noteDownloadSamples", "downloadEtaSeconds", "downloadEtaSuffix", "fmtLong",
        "waitingAsksOf", "waitingAskCard", "renderNetwork")]
    parts.append(fn("wireNetworkButtons") if wire
                 else "const wireNetworkButtons = () => {};")
    return "\n".join(parts)


@NODE
class PagesOfCards(unittest.TestCase):
    def test_cap_per_group_true_totals_and_search_sees_all(self):
        run(code() + """
netStatus = status([...mk(100, "followed"), ...mk(100, "new", 1000)]);
renderNetwork();
must(cards().length === 120, "60 a group, not 200: " + cards().length);
must(moreBtns().length === 2, "a road in each group");
must(moreBtns()[0].textContent.includes("60 de 100"),
     "how much is on screen, said: " + moreBtns()[0].textContent);
must(els.redeObras.innerHTML.includes("100 obras"),
     "the heading still says the true total");
/* Past the page is not gone: the search finds the very last work. */
netQuery = "numero 1099"; renderNetwork();
must(cards().length === 1
     && els.redeObras.innerHTML.includes("Obra numero 1099"),
     "search sees every work");
netQuery = "historia"; netCardCaps = {}; renderNetwork();
must(els.redeSearchStatus.textContent.includes("200"),
     "the count is the true total: " + els.redeSearchStatus.textContent);
must(cards().length === 120, "and the drawing stays a page");
lang = "en"; renderNetwork();
must(moreBtns()[0].textContent.includes("Show more")
     && moreBtns()[0].textContent.includes("60 of 100"),
     "english too: " + moreBtns()[0].textContent);
""")

    def test_show_more_reaches_the_end_and_then_leaves(self):
        run(code(wire=True) + """
netStatus = status(mk(150));
const btn = new El(); btn.setAttribute("data-net-more", "followed");
docQuery = (s) => s === "[data-net-more]" ? [btn] : [];
renderNetwork();
must(cards().length === 60, "first page");
btn.listeners.click[0]();
must(cards().length === 120, "one tap, one more page: " + cards().length);
must(moreBtns()[0].textContent.includes("120 de 150"), "count follows");
btn.listeners.click[0]();
must(cards().length === 150, "the end is reachable");
must(!moreBtns().length, "nothing left to ask for");
must(els.redeObras.innerHTML.includes("Obra numero 149"), "last work here");
""")

    def test_message_on_an_undrawn_card_is_a_notice(self):
        run(code() + """
netStatus = status(mk(100));
netCardState["obra:" + netStatus.works[99].work_id] =
  { key: "redeDownloadAsked", args: [] };
renderNetwork();
must(els.redeAvisos.innerHTML.includes(STR.pt.redeDownloadAsked),
     "readable, not nowhere: " + els.redeAvisos.innerHTML);
""")


@NODE
class PollsThatDoNotRepaint(unittest.TestCase):
    def test_peer_count_and_progress_in_place_shape_repaints(self):
        run(code() + """
netStatus = status(mk(200));
renderNetwork();
const clears = els.redeObras.clears;
netStatus = { ...netStatus, peers_online: 4 };
renderNetwork();
must(els.redeObras.clears === clears, "3 -> 4 peers repaints nothing");
must(els.redeStatus.textContent.includes("4"),
     "the header still says it: " + els.redeStatus.textContent);
/* A download running is shape: buttons change, so it repaints. */
const wid = netStatus.works[0].work_id;
const dl = (done, extra) => ({ [wid]: { done, total: 100, error: null,
  finished: false, cancelling: false, cancelled: false, ...extra } });
netStatus = { ...netStatus, downloads: dl(1) };
renderNetwork();
must(els.redeObras.clears === clears + 1, "download starting repaints");
must(els.redeObras.innerHTML.includes('data-net-progress="' + wid + '"'),
     "the line carries its hook");
const line = new El(); line.setAttribute("data-net-progress", wid);
els.rede.querySelectorAll = () => [line];
netStatus = { ...netStatus, downloads: dl(57) };
renderNetwork();
must(els.redeObras.clears === clears + 1,
     "the moving count repaints nothing");
must(line.textContent.includes("57/100"),
     "and the count itself moved: " + line.textContent);
netStatus = { ...netStatus, downloads: dl(57, { cancelling: true }) };
renderNetwork();
must(els.redeObras.clears === clears + 2, "cancelling is shape again");
netStatus = { ...netStatus,
  downloads: dl(57, { finished: true, cancelled: true }) };
renderNetwork();
must(els.redeObras.innerHTML.includes("57/100"), "cancelled, kept, said");
""")

    def test_a_peer_arriving_still_changes_the_empty_words(self):
        run(code() + """
netStatus = status([], { peers_online: 0 });
renderNetwork();
must(els.redeObras.innerHTML.includes(STR.pt.redeEmptyNoPeers), "nobody");
netStatus = { ...netStatus, peers_online: 2 };
renderNetwork();
must(els.redeObras.innerHTML.includes(STR.pt.redeEmptyNoWorks),
     "someone there, no works yet -- the boolean in the key");
""")


@NODE
class TypingWaitsForAPause(unittest.TestCase):
    def test_network_search_last_words_never_lost_clear_at_once(self):
        run(STUBS + """
const renderSearchClears = () => {};
const netUi = () => true; /* cycle 81: net.js is loaded in this page */
let renders = 0; const renderNetwork = () => { renders++; };
""" + "let netSearchTimer = null;\n" + fn("applyNetQuery") + """
document.getElementById = (id) => $(id);
const clearSearch = () => {};
""" + fn("wireRedeSectionControls") + """
wireRedeSectionControls();
(async () => {
  const fire = (v) => { els.redeSearch.value = v;
    els.redeSearch.listeners.input[0]({ target: els.redeSearch }); };
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  netCardCaps = { followed: 180 };
  fire("h"); await sleep(40); fire("historia"); await sleep(40);
  fire("historia do brasil");
  must(renders === 0, "fast typing draws nothing yet");
  await sleep(300);
  must(renders === 1 && netQuery === "historia do brasil",
       "once, with the last words: " + renders + " " + netQuery);
  must(!Object.keys(netCardCaps).length, "a new search, first pages");
  fire("");
  must(renders === 2 && netQuery === "", "clearing answers at once");
})();
""")

    def test_transcript_search_same_terms(self):
        run(STUBS + """
const renderSearchClears = () => {};
let renders = 0; const renderTranscriptList = () => { renders++; };
let transcriptState = { query: "" };
""" + block("let transcriptSearchTimer") + """
(async () => {
  const fire = (v) => { els.transcriptSearch.value = v;
    els.transcriptSearch.listeners.input[0]({ target: els.transcriptSearch }); };
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  fire("a"); await sleep(40); fire("assunto");
  must(renders === 0, "nothing per keystroke");
  await sleep(300);
  must(renders === 1 && transcriptState.query === "assunto",
       "the last words, once");
  fire("");
  must(renders === 2 && transcriptState.query === "", "clear at once");
})();
""")


@NODE
class FoldedChaptersAndBoundedTranscript(unittest.TestCase):
    def test_long_list_folds_short_list_stays_open(self):
        run(code() + """
netStatus = { downloads: {}, work_details: true };
const w = mk(1)[0];
const chapters = (n) => Array.from({ length: n }, (_, i) => ({
  title: "Capitulo " + (i + 1), size_bytes: 1000,
  declared_duration_seconds: 60, transcript_declared: false }));
netDetailsCache[w.work_id] = { chapters: chapters(200),
  chapters_truncated: false, stored: true };
let html = netWorkCard(w, STR.pt).innerHTML;
must(html.includes('<details class="rede-chapters-fold" data-net-chapters="')
     && html.includes("><summary>Capítulos (200)</summary>"),
     "folded behind its count");
must(!html.includes(" open>"), "folded until the person opens it");
netDetailsCache[w.work_id].chapters_open = true;
must(netWorkCard(w, STR.pt).innerHTML.includes(" open><summary>"),
     "opened, a repainting poll does not fold it away");
delete netDetailsCache[w.work_id].chapters_open;
must(html.includes("Capitulo 200") && html.includes("</details>"),
     "whole inside, one tap away");
netDetailsCache[w.work_id] = { chapters: chapters(3),
  chapters_truncated: false, stored: true };
html = netWorkCard(w, STR.pt).innerHTML;
must(!html.includes("<details") && html.includes("Capitulo 3"),
     "a short list stays in the open, as before");
netDetailsCache[w.work_id] = { chapters: chapters(20),
  chapters_truncated: false, stored: true };
must(netWorkCard({ ...w, split_parts: true }, STR.en).innerHTML
     .includes("Parts (20)"), "parts are parts, in english too");
/* A stranger's whole title stays in the page and its title. */
const big = { ...w, title: "T".repeat(1000), description: "d ".repeat(300) };
delete netDetailsCache[w.work_id];
html = netWorkCard(big, STR.pt).innerHTML;
must(html.includes("T".repeat(1000)), "clamped on screen, never cut");
must(html.includes('class="notes" title="'), "description whole too");
""")

    def test_transcript_draws_250_and_says_the_true_total(self):
        cap = re.search(r"const TRANSCRIPT_CAP = \d+;", APP)
        assert cap
        run(STUBS + strings() + cap.group(0) + fn("fmt") + fn("fold")
            + "const updateTranscriptActive = () => {};"
              "const seekToCue = () => {};"
              "let transcriptState = null;\n"
            + fn("renderTranscriptList") + """
const cues = Array.from({ length: 10000 }, (_, i) => ({ start: i * 5,
  text: "frase " + i, hay: "frase numero " + i, speaker: "" }));
transcriptState = { cues, loading: false, error: "", notice: null,
  query: "", els: new Map(), active: -1 };
renderTranscriptList();
must(els.transcriptList.children.length === 250,
     "a page of passages: " + els.transcriptList.children.length);
must(els.transcriptStatus.textContent.includes("250 de 10000"),
     "true total said: " + els.transcriptStatus.textContent);
transcriptState.query = "numero 9999"; renderTranscriptList();
must(els.transcriptList.children.length === 1,
     "search still sees them all");
""")


@NODE
class TheSearchTellsTheTruth(unittest.TestCase):
    """Cycle 43: the two cycle-42 minors, reproduced on the real
    renderNetwork (Node, labelled DOM stubs, synthetic status --
    no live network yet). A search that found only a curator or a
    blocked work still announced "no network work by that name"
    over the row it had found, its count never mentioned those
    lists, and with zero works the box itself stayed hidden even
    when curators and blocked works were there to search. A query
    left behind when everything vanished also hid the only field
    that could clear it."""

    PEOPLE = """
const curator = (name, key, extra) => ({ name, public_key: key,
  trust: "new", works: 3, ...extra });
const blocked = (title, id) => ({ title, author: "Alguem",
  work_id: id });
const rows = () =>
  (els.redeCuradores.innerHTML.match(/curator-row/g) || []).length;
"""

    def test_only_a_curator_or_blocked_found_is_not_nothing(self):
        run(code() + self.PEOPLE + """
netStatus = status(mk(1), {
  curators: [curator("Biblioteca Central", "a".repeat(64))],
  blocked_works: [blocked("Livro Recusado", "b".repeat(64))] });
netQuery = "biblioteca central"; renderNetwork();
must(els.redeCuradores.innerHTML.includes("Biblioteca Central"),
     "the curator is found");
must(!els.redeObras.innerHTML.includes(STR.pt.redeSearchNone)
     && !els.redeObras.innerHTML.includes("Nenhuma obra"),
     "no nothing-found words over a found row: "
     + els.redeObras.innerHTML);
must(els.redeSearchStatus.textContent
     === "A busca achou: 0 obras · 1 curador · 0 obras bloqueadas",
     "every list there is, counted: "
     + els.redeSearchStatus.textContent);
netQuery = "livro recusado"; renderNetwork();
must(els.redeCuradores.innerHTML.includes("Livro Recusado"),
     "the blocked work is found");
must(!els.redeObras.innerHTML.includes("Nenhuma obra"),
     "and not denied either");
must(els.redeSearchStatus.textContent
     === "A busca achou: 0 obras · 0 curadores · 1 obra bloqueada",
     "singular where singular: " + els.redeSearchStatus.textContent);
netQuery = "nada disso"; renderNetwork();
must(els.redeObras.innerHTML.includes(STR.pt.redeSearchNone),
     "nothing anywhere still says so");
must(els.redeSearchStatus.textContent
     === "A busca achou: 0 obras · 0 curadores · 0 obras bloqueadas",
     "the live count says it too: "
     + els.redeSearchStatus.textContent);
lang = "en"; netQuery = "biblioteca"; renderNetwork();
must(els.redeSearchStatus.textContent
     === "The search found: 0 works · 1 curator · 0 blocked works",
     "english too: " + els.redeSearchStatus.textContent);
must(!els.redeObras.innerHTML.includes("No network work"),
     "no english denial over a found row");
""")

    def test_box_appears_for_any_searchable_row_and_works(self):
        run(code() + self.PEOPLE + """
const many = Array.from({ length: 150 }, (_, i) =>
  curator("Prateleira numero " + i, String(i).padStart(64, "0")));
netStatus = status([], { curators: many,
  blocked_works: [blocked("Livro Recusado", "b".repeat(64))] });
renderNetwork();
must(els.redeSearchBox.hidden === false,
     "zero works, rows to search: the box is there");
netQuery = "numero 149"; renderNetwork();
must(rows() === 1
     && els.redeCuradores.innerHTML.includes("Prateleira numero 149"),
     "the last curator, one search away");
must(els.redeSearchStatus.textContent
     === "A busca achou: 1 curador · 0 obras bloqueadas",
     "no works list exists, so none is counted: "
     + els.redeSearchStatus.textContent);
/* Show more still pages a search with more than a page of hits. */
netQuery = "prateleira"; netCardCaps = {}; renderNetwork();
must(rows() === 60
     && els.redeCuradores.innerHTML.includes("60 de 150"),
     "a page of hits, true total: " + rows());
netCardCaps = { curadores: 120 }; renderNetwork();
must(rows() === 120, "one more page of the same search");
/* Everything vanishing under a query keeps the field that clears
   it; nothing to search and nothing typed keeps no box at all,
   and one's own curator row is not a searchable row. */
netStatus = status([]); renderNetwork();
must(els.redeSearchBox.hidden === false,
     "the query can still be cleared");
netQuery = ""; renderNetwork();
must(els.redeSearchBox.hidden === true, "empty and untyped: no box");
netStatus = status([], { curators: [curator("Eu", "c".repeat(64),
  { trust: "own" })] });
renderNetwork();
must(els.redeSearchBox.hidden === true, "own row alone: no box");
must(STR.pt.redeSearchLabel === "Buscar na rede"
     && STR.en.redeSearchLabel === "Search the network",
     "the label stops promising works only");
""")


class GeometryContract(unittest.TestCase):
    def test_clamp_and_skip_only_network_cards(self):
        for needle in (".rede-card h4{-webkit-line-clamp:3",
                       ".rede-card .performer{-webkit-line-clamp:2",
                       ".rede-card .notes{-webkit-line-clamp:4",
                       ".rede-card{content-visibility:auto",
                       ".rede-more{margin-top:16px;min-height:52px",
                       "min-height:44px"):
            self.assertIn(needle, CSS)
        # The shelf's curated cards keep their whole titles.
        self.assertNotIn("\n.card h4{-webkit-line-clamp", CSS)
        self.assertIn(".rede-chapters-fold summary{", CSS)

    def test_words_in_both_languages(self):
        for key in ("redeShowMore", "redeChapterTitles"):
            self.assertEqual(APP.count(key + ": ("), 2, key)
        self.assertIn("você está vendo", APP)
        self.assertIn('"data-net-more"', APP)  # focus survives the tap


if __name__ == "__main__":
    unittest.main()
