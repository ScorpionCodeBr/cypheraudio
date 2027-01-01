"""Hidden-client queue: the wrong advice, and a findable network shelf.

Reproduced on the cycle-13 tree before the fix: one audio-error text
told everybody to "try downloading the work again" -- including the
person whose own work may be the only copy in existence, where
removing it to download again destroys it, and including a shelf
track that is not a downloadable work at all. And network works had
no search at all (the shelf box filters only shelf tracks) and their
cards never said how many chapters a work has or that a transcript
is here, although the local status already sends ``chapter_count``
and ``transcript_chapters``.

Honest gap, not papered over: the status sends no duration for a
network work (checked in ``network.py``: own, catalog and downloaded
rows alike), so no duration badge is invented here. That needs a
backend field first.

The real functions run in Node against small stubs (emulation,
labelled: no real browser here).
"""

import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order
INDEX = ((ROOT / "site/index.html").read_text(encoding="utf-8")
         + "\n" + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 86: the page in load order -- the #rede section is net.js's injected template now
NODE = unittest.skipUnless(shutil.which("node"), "node not available")


def fn(source, name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, source, re.S)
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


def run_node(script):
    # By stdin, not -e: the strings plus the real functions crossed
    # the kernel's single-argument ceiling (cycle 51).
    proc = subprocess.run(["node", "-"], input=script,
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return proc.stdout


STUBS = """
let lang = "pt";
let netPlay = null, netStatus = null, netQuery = "", netRenderKey = "";
let netShelfNameDirty = false;
let netCardState = {};
const netListenWaiting = new Set();
const netBundleBusy = new Set();  /* cycle 35: bundles being built */
const netDetailsCache = {}; const netDetailsBusy = new Set();  /* cycle 37 */
const must = (c, m) => { if (!c) { console.error(m); process.exit(1); } };
class El {
  constructor() { this.children = []; this.hidden = false;
    this.textContent = ""; this._html = ""; this.className = ""; }
  set innerHTML(v) { this._html = v; if (!v) this.children = []; }
  get innerHTML() { return this._html
    + this.children.map((c) => c.innerHTML).join(""); }
  appendChild(c) { this.children.push(c); return c; }
  setAttribute() {} getAttribute() { return null; }
}
const els = {};
const $ = (id) => (els[id] ||= new El());
const document = { createElement: () => new El() };
const netCardMsgHtml = () => "";
const netMsg = () => {};
const captureFocus = () => null;
const restoreFocus = () => {};
const renderNetNotices = () => {};
const wireNetworkButtons = () => {};
const renderBundleListen = () => {};  /* cycle 38 */
const reconcileNetWaits = () => {};  /* cycle 42: real-script harness */
let netCardCaps = {};  /* cycle 40: cards drawn per group */
let netSortRecent = false, tracks = [];  /* cycle 51: arrivals order */
let netOnlyHere = false;  /* cycle 108: only-on-this-device filter */
const dlRateSamples = new Map();  /* cycle 80: proved in its own harness */
const renderNetSort = () => {};  /* cycle 51: chips outside the list */
"""


@NODE
class AdviceFollowsTheSource(unittest.TestCase):
    def test_own_shelf_downloaded_and_unknown_in_both_languages(self):
        run_node(STUBS + strings() + fn(APP, "audioErrorText") + """
for (const L of ["pt", "en"]) {
  lang = L;
  netPlay = null;
  const shelf = audioErrorText();
  must(shelf === STR[L].audioErrorShelf, L + " shelf");
  must(!/baixar a obra de novo|downloading the work again/i.test(shelf),
       L + " shelf never says download the work again: " + shelf);
  netPlay = { trust: "own" };
  const own = audioErrorText();
  must(own === STR[L].audioErrorOwn, L + " own");
  must(!/^[^.]*\\b(Tente baixar|Try downloading)\\b/.test(own),
       L + " own is not told to download again");
  must(L === "pt" ? /não remova/.test(own) && /única cópia/.test(own)
                  : /do not remove/i.test(own) && /only copy/.test(own),
       L + " own warns it may be the only copy: " + own);
  must(/MP3/.test(own), L + " own gets a real next step");
  for (const trust of ["followed", "new"]) {
    netPlay = { trust };
    must(audioErrorText() === STR[L].audioError, L + " " + trust);
  }
  must(L === "pt" ? /se outra pessoa/i.test(STR.pt.audioError)
                  : /if someone/i.test(STR.en.audioError),
       L + " redownload is conditional on a holder existing");
  for (const trust of [undefined, null, "", "crafted"]) {
    netPlay = { trust };
    const t = audioErrorText();
    must(t === STR[L].audioErrorUnknown, L + " unknown " + trust);
    must(!/baixar de novo|download(ing)? (it|the work) again/i.test(t),
         L + " unknown never guesses a redownload: " + t);
  }
}
console.log("ok");
""")

    def test_netplay_carries_trust_and_the_poll_refreshes_it(self):
        # Without these the text above could never know the source:
        # listen, resume-before-status, and the poll that answers later.
        self.assertIn("trust: fresh.trust", APP)
        self.assertIn("trust: known && known.trust", APP)
        self.assertIn("netPlay.trust = fresh.trust", APP)
        self.assertIn("audioErrorText()", fn(APP, "showAudioError"))
        self.assertIn("audioErrorText()", fn(APP, "renderPlayerError"))


@NODE
class NetworkCardAndSearch(unittest.TestCase):
    def code(self):
        return STUBS + strings() + "\n".join(
            fn(APP, n) for n in ("esc", "named", "setText", "initials", "licenseWord", "curatorName",
                                 "fmtBytes", "chaptersOf", "playableOf", "fold",
                                 "matchesNetQuery", "netQueryMatches", "chapterRanges", "partialHeldOf", "netWorkCard", "netWorkHere",
                                 "sharedCuratorKeys",
                                 "saneWhen", "firstSeenWhen", "arrivedWords",
                                 "recentFirst", "downloadIntentOf",
                                 "intentTryWhen", "intentLineOf",
                                 "renderShelfNameForm", "diskLine", "syncWhen",
                                 "syncLine", "clockLine", "waitingAsksOf",
                                 "noteDownloadSamples", "downloadEtaSeconds",
                                 "downloadEtaSuffix", "fmtLong",
                                 "waitingAskCard", "renderNetwork"))

    def test_card_says_chapters_and_transcript_only_when_true(self):
        run_node(self.code() + """
netStatus = { downloads: {} };
const base = { work_id: "a".repeat(64), title: "Aulas de coração",
  author: "Maria", license: "CC0", total_size_bytes: 2048,
  trust: "own", local: true, chapter_count: 3,
  transcript_chapters: [0, 2], playable_chapters: [0, 1, 2] };
let html = netWorkCard(base, STR.pt).innerHTML;
must(html.includes("3 capítulos"), "chapters badge: " + html);
must(html.includes("com transcrição"), "transcript badge");
html = netWorkCard({ ...base, chapter_count: 1,
  transcript_chapters: [] }, STR.pt).innerHTML;
must(!/capítulo/.test(html),
     "one chapter is not chapters (cycle 19): " + html);
must(!html.includes("transcrição"), "no transcript promised");
for (const bad of [0, -2, NaN, "x", undefined, 99999]) {
  html = netWorkCard({ ...base, chapter_count: bad,
    transcript_chapters: "x" }, STR.pt).innerHTML;
  must(!/capítulo/.test(html), "crafted count " + bad + ": " + html);
  must(!html.includes("com transcrição"), "crafted transcript");
}
lang = "en";
html = netWorkCard(base, STR.en).innerHTML;
must(html.includes("3 chapters") && html.includes("with transcript"),
     "english badges: " + html);
console.log("ok");
""")

    def test_search_filters_the_network_works_accent_free(self):
        run_node(self.code() + """
const w = (id, title, author, extra) => ({ work_id: id, title, author,
  license: "CC0", total_size_bytes: 1024, trust: "own", local: true,
  chapter_count: 2, transcript_chapters: [], playable_chapters: [],
  ...extra });
netStatus = { enabled: false, downloads: {}, curators: [],
  blocked_works: [], works: [
    w("a".repeat(64), "Aulas de coração", "Maria"),
    w("b".repeat(64), "História do Brasil", "João",
      { trust: "followed", curator_name: "Prateleira Livre" }),
    w("c".repeat(64), "Física simples", "Ana", { trust: "new" }) ] };
renderNetwork();
must(els.redeObras.innerHTML.includes("Física simples"), "all shown");
must(els.redeSearchBox.hidden === false, "box appears with works");
netQuery = "coracao maria"; renderNetwork();
let html = els.redeObras.innerHTML;
must(html.includes("Aulas de coração"), "accent-free multiword");
must(!html.includes("Física simples"), "others filtered out");
must(/1 obra/.test(els.redeSearchStatus.textContent),
     "count said: " + els.redeSearchStatus.textContent);
netQuery = "prateleira livre"; renderNetwork();
must(els.redeObras.innerHTML.includes("História do Brasil"),
     "curator finds the work");
netQuery = "nada disso"; renderNetwork();
must(els.redeObras.innerHTML.includes(STR.pt.redeSearchNone),
     "honest none, not the empty-shelf text");
netQuery = ""; renderNetwork();
must(els.redeObras.innerHTML.includes("Física simples"), "clearing restores");
must(els.redeSearchStatus.textContent === "", "no stale count");
netStatus = { ...netStatus, works: [] }; renderNetwork();
must(els.redeSearchBox.hidden === true, "no box over an empty shelf");
console.log("ok");
""")

    def test_search_box_is_real_markup_wired_outside_the_rebuilt_list(self):
        self.assertIn('id="redeSearch"', INDEX)
        self.assertIn('id="redeSearchStatus"', INDEX)
        # The input must not live inside redeObras: the 5s poll rebuilds
        # that list and would eat the typing and the focus.
        self.assertLess(INDEX.index('id="redeSearch"'),
                        INDEX.index('id="redeObras"'))
        self.assertIn("netQuery", fn(APP, "renderNetwork"))
        # Cycle 86: the field's listener is wired by net.js's
        # wireRedeSectionControls, on the element it just injected
        # (a binding in app.js would run before the field exists).
        wire = fn(APP, "wireRedeSectionControls")
        self.assertIn('document.getElementById("redeSearch")', wire)
        self.assertIn('addEventListener("input"', wire)


if __name__ == "__main__":
    unittest.main()
