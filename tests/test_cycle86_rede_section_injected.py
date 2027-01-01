"""Cycle 86: the #rede section leaves the public HTML.

Measured on 1.6.63 (the base this cycle started from): the
<section id="rede"> markup was 13,578 raw bytes (~4,094 gzipped)
of site/index.html, born hidden and only ever shown on the
installed app's loopback page -- because site/net.js only loads
there (cycle 81). Every public visitor downloaded and parsed it
for nothing. Now:

* site/index.html carries no trace of the section: not its id,
  none of its 66 inner ids, none of its data-i18n keys.
* site/net.js carries the section as one template string and
  injects it as it loads -- inside <main>, right before the
  "how" section, before initNetwork() at the end of the file --
  then paints the new nodes in the current language (applyLang
  may already have run: the shelf can settle first).
* Three listener bindings that used to sit at app.js top level
  (the network search input, the sort chips, this field's search
  clear) ran before net.js was even requested, so they would
  have missed the injected elements forever: they are wired by
  net.js's wireRedeSectionControls() now. Every other app.js
  reader of the section is call-time and guarded (applyLang's
  placeholder, renderNetSort, renderSearchClears,
  scrollToNetworkAnchor) -- audited one by one for this cycle.

Oracle: the section as shipped in 1.6.63, frozen below as the
ordered id list, the class set and the ordered data-i18n list
(extracted from the base commit's index.html, not from memory).
The injected markup must match it set for set and order for
order. The Node checks run the real scripts against stub DOMs
(emulation, labelled: no real browser); the template stub
records the exact string net.js hands to the DOM and where it
inserts it, and this file parses that string with a real HTML
parser.
"""

import gzip
import re
import shutil
import subprocess
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
HTML = (SITE / "index.html").read_text(encoding="utf-8")
APP = (SITE / "app.js").read_text(encoding="utf-8")
NET = (SITE / "net.js").read_text(encoding="utf-8")

EXPECTED_IDS = ['rede', 'redeTitle', 'redeState', 'redeStateText', 'redeToggle', 'redeSync', 'redeStatus', 'redeAddresses', 'redeDisk', 'redeMsg', 'redeSearchBox', 'redeSearch', 'redeSearchClear', 'redeSortRow', 'redeSortAuthor', 'redeSortRecent', 'redeHereOnly', 'redeSearchStatus', 'redeObras', 'redeAvisos', 'redeCuradores', 'redeAddFile', 'redeAddTitleInput', 'redeAddAuthorInput', 'redeAddLicenseInput', 'redeAddTranscriptFile', 'redeAddSplitRow', 'redeAddSplitLabel', 'redeAddSplit', 'redeAddSplitNote', 'redeAddBtn', 'redeAddProgress', 'redeAddBar', 'redeAddProgressText', 'redeAddCancel', 'redeAddMsg', 'redeBundleBox', 'redeBundleFile', 'redeBundleProgress', 'redeBundleBar', 'redeBundleProgressText', 'redeBundleCancel', 'redeBundlePreview', 'redeBundlePreviewText', 'redeBundleImport', 'redeBundlePreviewCancel', 'redeBundleMsg', 'redeBundleListen', 'redePeerInput', 'redePeerBtn', 'redePeerMsg', 'redePointInput', 'redePointBtn', 'redePointMsg', 'redeDirFile', 'redeDirMsg', 'redeShelfBox', 'redeShelfNameInput', 'redeShelfBtn', 'redeShelfMsg', 'redeSyncPolBox', 'redeSyncPolLangInput', 'redeSyncPolMaxWorkInput', 'redeSyncPolMaxTotalInput', 'redeSyncPolOrderInput', 'redeSyncPolBtn', 'redeSyncPolMsg']
EXPECTED_CLASSES = ['btn-dl', 'btn-play', 'chip-row', 'eyebrow', 'filter-chip', 'how', 'is-active', 'muted', 'notes', 'rede', 'rede-actions', 'rede-dot', 'rede-explain', 'rede-form-msg', 'rede-grid', 'rede-head', 'rede-msg', 'rede-panel', 'rede-preview', 'rede-preview-actions', 'rede-progress', 'rede-search', 'rede-sort', 'rede-state', 'rede-status', 'search-box', 'search-clear', 'search-field', 'search-status', 'split-check']
EXPECTED_I18N = ['redeEyebrow', 'redeTitle', 'redeStateOff', 'redeConsent', 'redeConnect', 'redeSyncNow', 'redeSearchLabel', 'redeSortAuthor', 'redeSortRecent', 'redeHereOnly', 'redeExplain', 'redeLimit', 'redeAddTitle', 'redeAddText', 'redeAddFile', 'redeAddWorkTitle', 'redeAddAuthor', 'redeAddLicense', 'redeAddLicenseOwn', 'licensePublicDomain', 'redeAddTranscript', 'redeAddTranscriptNote', 'redeAddSplit', 'redeAddSplitTranscriptNote', 'redeAddCheckNote', 'redeAddBtn', 'redeAddCancel', 'redeBundleTitle', 'redeBundleText', 'redeBundleFile', 'redeBundleCancel', 'redeBundleListen', 'redeManualTitle', 'redeManualText', 'redePeerLabel', 'redePeerBtn', 'redePointLabel', 'redePointBtn', 'redeDirLabel', 'redeDirExport', 'redeShelfTitle', 'redeShelfText', 'redeShelfLabel', 'redeShelfNote', 'redeShelfBtn', 'redeSyncPolTitle', 'redeSyncPolText', 'redeSyncPolLangLabel', 'redeSyncPolMaxWorkLabel', 'redeSyncPolMaxTotalLabel', 'redeSyncPolOrderLabel', 'redeSyncPolOrderSmallest', 'redeSyncPolOrderFewest', 'redeSyncPolOrderId', 'redeSyncPolBtn']


def template_markup():
    m = re.search(r"const REDE_SECTION_HTML = `(.*?)`;\n", NET, re.S)
    assert m, "net.js carries no REDE_SECTION_HTML template"
    return m.group(1)


class Markup(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids = []
        self.classes = []
        self.i18n = []
        self.section_attrs = None

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag == "section" and self.section_attrs is None:
            self.section_attrs = (attrs, d)
        if "id" in d:
            self.ids.append(d["id"])
        if "class" in d:
            self.classes.extend(d["class"].split())
        if "data-i18n" in d:
            self.i18n.append(d["data-i18n"])


def parse(markup):
    p = Markup()
    p.feed(markup)
    return p


class TestPublicHtmlHasNoRedeSection(unittest.TestCase):
    def test_no_section_id_and_no_inner_id(self):
        self.assertNotIn('id="rede"', HTML)
        for inner in EXPECTED_IDS:
            self.assertNotIn('id="%s"' % inner, HTML, inner)

    def test_no_rede_data_i18n_keys_left(self):
        for key in EXPECTED_I18N:
            self.assertNotIn('data-i18n="%s"' % key, HTML, key)

    def test_the_rest_of_the_page_is_still_there(self):
        # The hero link that points at the section is NOT part of
        # the section: it stays, hidden, for net.js to reveal.
        self.assertEqual(HTML.count('id="heroRede"'), 1)
        self.assertIn('href="#rede"', HTML)
        for keep in ('id="shelf"', 'id="baixar"', 'id="player"',
                     'aria-labelledby="howTitle"'):
            self.assertIn(keep, HTML, keep)


class TestInjectedMarkupEqualsTheShippedSection(unittest.TestCase):
    def test_template_matches_the_1_6_63_oracle(self):
        got = parse(template_markup())
        self.assertEqual(got.ids, EXPECTED_IDS)
        self.assertEqual(sorted(set(got.classes)), EXPECTED_CLASSES)
        self.assertEqual(got.i18n, EXPECTED_I18N)

    def test_section_shell_itself_is_preserved(self):
        attrs, d = parse(template_markup()).section_attrs
        self.assertEqual(d.get("id"), "rede")
        self.assertEqual(d.get("class"), "how rede")
        self.assertEqual(d.get("aria-labelledby"), "redeTitle")
        self.assertIn(("hidden", None), attrs)

    def test_injection_and_wiring_run_before_init_network(self):
        self.assertLess(NET.index("injectRedeSection();"),
                        NET.rindex("initNetwork();"))
        self.assertLess(NET.index("wireRedeSectionControls();"),
                        NET.rindex("initNetwork();"))
        # The injection looks for its old home, not just any end
        # of the document: <main>, before the howTitle section.
        body = NET.split("function injectRedeSection()")[1] \
            .split("injectRedeSection();")[0]
        self.assertIn('document.querySelector("main")', body)
        self.assertIn('"howTitle"', body)
        self.assertIn("insertBefore(node, anchor)", body)

    def test_the_moved_bindings_live_in_net_js_not_app_top_level(self):
        self.assertIn("function wireRedeSectionControls()", NET)
        self.assertIn('field.addEventListener("input"', NET)
        self.assertNotIn('$("redeSearch").addEventListener', APP)
        self.assertNotIn('$("redeSearch") $("redeSearch")', APP)
        # The shared state and roads the wiring uses stayed put.
        self.assertIn("let netSearchTimer = null;", APP)
        self.assertIn("function applyNetQuery(value)", APP)
        self.assertIn("function renderNetSort()", APP)


NODE = unittest.skipUnless(shutil.which("node"),
                           "node not available")

HARNESS_HEAD = r"""
const { readFileSync } = require("fs");
const vm = require("vm");
process.on("unhandledRejection", () => {});
const appJs = readFileSync(process.argv[2], "utf8");
const netJs = readFileSync(process.argv[3], "utf8");
const shelf = JSON.parse(readFileSync(process.argv[4], "utf8"));
class El {
  constructor(tag) { this.tagName = (tag || "div").toUpperCase();
    this.children = []; this.attrs = {}; this.listeners = {};
    this.classList = { add() {}, remove() {}, toggle() {},
      contains: () => false };
    this.style = {}; this.dataset = {}; this.options = [];
    this.hidden = false; this.disabled = false; this.value = "0";
    this.textContent = ""; this.innerHTML = ""; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  addEventListener(ev, fn) { (this.listeners[ev] ||= []).push(fn); }
  appendChild(c) { this.children.push(c); return c; }
  querySelectorAll() { return []; } querySelector() { return null; }
  getBoundingClientRect() { return { top: 0 }; } focus() {}
  replaceChildren(...k) { this.children = k; }
}
class Tpl {
  constructor() { this._html = ""; this._node = null;
    const self = this;
    this.content = { get firstElementChild() {
      if (!self._node) { const n = new El("section");
        n.injectedHtml = self._html;
        n.querySelectorAll = () => []; self._node = n; }
      return self._node; } }; }
  set innerHTML(v) { this._html = v; }
  get innerHTML() { return this._html; }
}
const byId = {};
const audio = new El("audio");
audio.paused = true; audio.duration = NaN; audio.currentTime = 0;
audio.playbackRate = 1; audio.play = () => Promise.resolve();
audio.pause = () => {};
byId.audio = audio;
const anchor = new El("section");
anchor.getAttribute = (k) =>
  (k === "aria-labelledby" ? "howTitle" : null);
const main = new El("main");
main.children = [anchor];
main.insertBefore = (node, ref) => {
  main.children.splice(main.children.indexOf(ref), 0, node);
  main.inserted = node; return node; };
const created = [];
const documentStub = {
  documentElement: new El("html"), head: new El("head"),
  activeElement: null, hidden: false,
  getElementById: (id) => (byId[id] ||= new El()),
  createElement: (tag) => {
    if (tag === "template") return new Tpl();
    const el = new El(tag); created.push(el); return el; },
  querySelectorAll: () => [], querySelector: (sel) =>
    (sel === "main" ? main : null),
  addEventListener: () => {},
};
const ctx = {
  document: documentStub, console, setTimeout, clearTimeout,
  setInterval: () => 0, clearInterval: () => {},
  localStorage: { getItem: () => null, setItem: () => {},
                  removeItem: () => {} },
  navigator: {},
  fetch: (url) => {
    if (String(url) === "shelf.json") {
      return Promise.resolve({ ok: true,
        json: () => Promise.resolve(shelf) }); }
    return Promise.reject(new Error("no api in this harness")); },
};
"""


@NODE
class TestNetJsInjectsTheSection(unittest.TestCase):
    def run_scripts(self, scripts, location, tail):
        harness = HARNESS_HEAD + (
            "ctx.window = { location: " + location + ","
            " addEventListener: () => {}, scrollTo: () => {},"
            " history: { replaceState: () => {}, state: null },"
            " setTimeout, clearTimeout, setInterval: ctx.setInterval };"
            "ctx.window.window = ctx.window;"
            "vm.createContext(ctx);"
            + "".join(
                'vm.runInContext(%s, ctx, { filename: "%s" });'
                % (var, name) for var, name in scripts)
            + tail)
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp) / "probe.cjs"
            probe.write_text(harness, encoding="utf-8")
            return subprocess.run(
                [shutil.which("node"), str(probe), str(SITE / "app.js"),
                 str(SITE / "net.js"), str(SITE / "shelf.json")],
                capture_output=True, text=True, timeout=60)

    def test_loopback_load_injects_before_the_how_section(self):
        tail = r"""
setTimeout(() => {
  if (!main.inserted) {
    console.error("net.js inserted nothing into <main>");
    process.exit(1); }
  if (main.children[0] !== main.inserted
      || main.children[1] !== anchor) {
    console.error("section not inserted before the how section");
    process.exit(1); }
  console.log("INJECTED_HTML_BEGIN");
  console.log(main.inserted.injectedHtml);
  console.log("INJECTED_HTML_END");
}, 60);
"""
        proc = self.run_scripts(
            [("appJs", "site/app.js"), ("netJs", "site/net.js")],
            '{ hostname: "127.0.0.1", protocol: "http:", hash: "",'
            ' href: "http://127.0.0.1/" }', tail)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        markup = proc.stdout.split("INJECTED_HTML_BEGIN\n", 1)[1] \
            .split("\nINJECTED_HTML_END", 1)[0]
        got = parse(markup)
        self.assertEqual(got.ids, EXPECTED_IDS)
        self.assertEqual(sorted(set(got.classes)), EXPECTED_CLASSES)
        self.assertEqual(got.i18n, EXPECTED_I18N)

    def test_public_page_alone_never_injects_nor_loads_net(self):
        tail = r"""
setTimeout(() => {
  const scripts = created.filter((el) => el.src);
  if (scripts.length) {
    console.error("public page created a script: " +
      scripts.map((s) => s.src).join(","));
    process.exit(1); }
  if (main.inserted) {
    console.error("public page injected the section");
    process.exit(1); }
  console.log("PUBLIC-OK");
}, 60);
"""
        proc = self.run_scripts(
            [("appJs", "site/app.js")],
            '{ hostname: "scorpioncodebr.github.io",'
            ' protocol: "https:", hash: "", href: "https://x.test/" }',
            tail)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("PUBLIC-OK", proc.stdout)


class TestBuildersStillWorkWithoutTheSection(unittest.TestCase):
    def test_installed_index_swaps_only_the_download_section(self):
        from cypheraudio.winpackage import installed_index
        out = installed_index(HTML, "9.9.9")
        self.assertIn('id="baixar"', out)
        self.assertIn('data-vox-version="9.9.9"', out)
        self.assertNotIn('id="rede"', out)


class TestMeasuredSaving(unittest.TestCase):
    def test_index_shrank_by_about_the_section(self):
        # The section was 13,578 raw / ~4,094 gzipped bytes of the
        # 34,801-byte 1.6.63 index; the template now rides net.js,
        # which the public page never downloads.
        raw = len(HTML.encode("utf-8"))
        self.assertLess(raw, 34_801 - 12_000)
        self.assertGreater(len(NET.encode("utf-8")), 200_000)
        self.assertLess(len(gzip.compress(HTML.encode("utf-8"))),
                        10_511 - 3_000)


if __name__ == "__main__":
    unittest.main()
