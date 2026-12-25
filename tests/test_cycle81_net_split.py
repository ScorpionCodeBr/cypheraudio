"""Cycle 81 (H5-55): the network section is a separate script.

Measured in cycle 55: the network section of site/app.js -- from
the "Rede VOX (opt-in mesh)" banner to the end of the file, about
41% of it -- was downloaded and parsed on every visit to the
public site, where it can never run (the section stays hidden
unless the installed app's loopback API answers). The split:

* site/net.js carries that section; site/app.js loads it ONLY on
  a loopback page (the installed app), dynamically -- index.html
  never names it and the service worker's public shell does not
  carry it, which is exactly the public saving.
* What the public player itself touches stayed in app.js: the
  shared netPlay/netStatus state, NET_LOCAL, fmtBytes (the shelf's
  own cards print sizes) and the #rede anchor landing.
* Every call from app.js into net.js sits behind a guard that can
  only be true after net.js has run (netUi(), or a live netPlay,
  which only net.js code can create) -- proven below by running
  the real app.js ALONE on a public page in Node: it must load,
  render and play the shelf with no net.js anywhere near it.
* The installed app's payload must carry net.js, or the install
  has no network section at all.

Behaviour of the network section itself is proven by the older
harnesses, which now run app.js + net.js concatenated (the same
two classic scripts, in the browser's order).
"""

import gzip
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
APP = (SITE / "app.js").read_text(encoding="utf-8")
NET = (SITE / "net.js").read_text(encoding="utf-8")
HTML = (SITE / "index.html").read_text(encoding="utf-8")
SW = (SITE / "sw.js").read_text(encoding="utf-8")

NET_KEY_FUNCTIONS = (
    "initNetwork", "wireNetworkButtons", "netRefresh", "netApi",
    "renderNetwork", "renderChapterList", "syncChapterList",
    "renderTranscript", "syncTranscript", "updateTranscriptActive",
    "playNetChapter", "listenNetWork", "resumeNetEntry",
    "netWorkById", "matchesNetQuery", "renderNetFormMsgs",
    "renderNetUpload", "renderBundlePreview",
    "renderNetBundleProgress",
)
SHARED_STAYS = (
    "let netStatus = null;", "let netPlay = null;",
    "const NET_LOCAL =", "function fmtBytes(n)",
    "function scrollToNetworkAnchor()", "function netUi()",
)


class TestPublicPageNeverLoadsNet(unittest.TestCase):
    def test_index_html_names_no_net_js(self):
        self.assertNotIn("net.js", HTML)
        srcs = re.findall(r'<script[^>]+src="([^"]+)"', HTML)
        self.assertEqual(srcs, ["app.js"])

    def test_service_worker_shell_has_no_net_js(self):
        block = re.search(r"var SHELL = \[(.*?)\];", SW, re.S)
        self.assertIsNotNone(block)
        self.assertNotIn("net.js", block.group(1))
        self.assertIn('"app.js"', block.group(1))
        # The exclusion is explained where a future editor sees it.
        self.assertIn("net.js is deliberately NOT in the shell", SW)

    def test_loader_is_loopback_only(self):
        self.assertIn('netScript.src = "net.js";', APP)
        loader = APP.split('netScript.src = "net.js";')[0]
        self.assertIn("IS_LOOPBACK_PAGE", loader.rsplit("if (", 1)[-1])


class TestSplitShape(unittest.TestCase):
    def test_both_scripts_parse(self):
        node = shutil.which("node")
        if node is None:
            self.skipTest("node not available")
        for name in ("app.js", "net.js"):
            proc = subprocess.run([node, "--check", str(SITE / name)],
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_net_js_carries_the_network_section(self):
        for fn in NET_KEY_FUNCTIONS:
            self.assertIn(f"function {fn}(", NET, fn)
            self.assertNotIn(f"function {fn}(", APP, fn)
        self.assertIn("netLoaded = true;", NET)
        self.assertTrue(NET.rstrip().endswith("initNetwork();"))

    def test_shared_state_stayed_exactly_once(self):
        both = APP + NET
        for decl in SHARED_STAYS:
            self.assertIn(decl, APP, decl)
            self.assertEqual(both.count(decl), 1, decl)
        for fn in ("function fmtBytes(n)",):
            self.assertNotIn(fn, NET)

    def test_public_calls_into_net_are_guarded(self):
        # applyLang / updateNow paint the network only behind netUi().
        apply_lang = APP.split("function applyLang()")[1] \
            .split("function installedVersion()")[0]
        for call in ("renderNetFormMsgs()", "renderNetUpload()",
                     "renderBundlePreview()",
                     "renderNetBundleProgress()", "renderNetwork()",
                     "renderTranscript()", "renderChapterList(true)"):
            self.assertIn(call, apply_lang)
        self.assertIn("if (netUi())", apply_lang)
        update_now = APP.split("function updateNow()")[1] \
            .split("function ")[0]
        self.assertIn("if (netUi()) { syncTranscript(false);"
                      " syncChapterList(); }", update_now)
        # The per-tick transcript follow requires a live network
        # work, a state only net.js code can create.
        self.assertIn("if (netPlay) updateTranscriptActive(false);",
                      APP)


class TestPublicAppJsAloneRuns(unittest.TestCase):
    """The real app.js, alone, on a public page (Node, stub DOM)."""

    def test_public_page_loads_and_renders_without_net_js(self):
        node = shutil.which("node")
        if node is None:
            self.skipTest("node not available")
        harness = r"""
const { readFileSync } = require("fs");
const vm = require("vm");
const appJs = readFileSync(process.argv[2], "utf8");
const shelf = JSON.parse(readFileSync(process.argv[3], "utf8"));
class El {
  constructor(tag) { this.tagName = tag || "div"; this.children = [];
    this.classList = { add() {}, remove() {}, toggle() {},
      contains: () => false };
    this.style = {}; this.dataset = {}; this.options = [];
    this.hidden = false; this.disabled = false; this.value = "0";
    this.textContent = ""; this.innerHTML = ""; }
  setAttribute() {} getAttribute() { return null; }
  addEventListener() {} appendChild(c) { this.children.push(c); return c; }
  querySelectorAll() { return []; } querySelector() { return null; }
  getBoundingClientRect() { return { top: 0 }; } focus() {}
  replaceChildren(...k) { this.children = k; }
}
const byId = {};
const audio = new El("audio");
audio.paused = true; audio.duration = NaN; audio.currentTime = 0;
audio.playbackRate = 1; audio.play = () => Promise.resolve();
audio.pause = () => {};
byId.audio = audio;
const documentStub = {
  documentElement: new El("html"), head: new El("head"),
  activeElement: null, hidden: false,
  getElementById: (id) => (byId[id] ||= new El()),
  createElement: (tag) => new El(tag),
  querySelectorAll: () => [], querySelector: () => null,
  addEventListener: () => {},
};
const created = [];
const realCreate = documentStub.createElement;
documentStub.createElement = (tag) => {
  const el = realCreate(tag); created.push(el); return el; };
const ctx = {
  document: documentStub, console, setTimeout, clearTimeout,
  setInterval: () => 0, clearInterval: () => {},
  localStorage: { getItem: () => null, setItem: () => {},
                  removeItem: () => {} },
  navigator: {},
  fetch: (url) => {
    if (String(url) !== "shelf.json") {
      throw new Error("public page fetched " + url); }
    return Promise.resolve({ ok: true,
      json: () => Promise.resolve(shelf) });
  },
};
ctx.window = { location: { hostname: "scorpioncodebr.github.io",
    protocol: "https:", hash: "", href: "https://x.test/" },
  addEventListener: () => {}, scrollTo: () => {},
  history: { replaceState: () => {}, state: null },
  setTimeout, clearTimeout, setInterval: ctx.setInterval };
ctx.window.window = ctx.window;
vm.createContext(ctx);
vm.runInContext(appJs, ctx, { filename: "site/app.js" });
setTimeout(() => {
  const scripts = created.filter((el) => el.src);
  if (scripts.length) {
    console.error("public page created a script: " +
      scripts.map((s) => s.src).join(","));
    process.exit(1); }
  console.log("PUBLIC-OK");
}, 60);
"""
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp) / "probe.cjs"
            probe.write_text(harness, encoding="utf-8")
            proc = subprocess.run(
                [node, str(probe), str(SITE / "app.js"),
                 str(SITE / "shelf.json")],
                capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0,
                         proc.stdout + proc.stderr)
        self.assertIn("PUBLIC-OK", proc.stdout)


class TestPayloadCarriesNetJs(unittest.TestCase):
    def test_payload_site_folder_has_net_js(self):
        from cypheraudio import winpackage
        env = dict(os.environ)
        if not env.get(winpackage.EMBED_ZIP_ENV):
            for cache in (Path.home() / ".cache" / "cypheraudio",
                          Path.home() / ".cache" / "cypherlibrary"):
                cand = cache / winpackage.EMBED_PYTHON_FILENAME
                if cand.is_file():
                    env[winpackage.EMBED_ZIP_ENV] = str(cand)
                    break
            else:
                self.skipTest("pinned embed zip not cached here")
        with tempfile.TemporaryDirectory() as tmp:
            report = winpackage.build_payload(ROOT, tmp, env=env)
            carried = report.payload / "app" / "site" / "net.js"
            self.assertTrue(carried.is_file())
            self.assertEqual(carried.read_bytes(),
                             (SITE / "net.js").read_bytes())


class TestMeasuredSaving(unittest.TestCase):
    def test_net_js_is_a_real_share_of_the_old_file(self):
        # The split is only worth anything while the network script
        # stays a substantial file the public page no longer pays
        # for; if it ever shrinks to a stub, this asks why.
        self.assertGreater(len(NET.encode("utf-8")), 100_000)
        self.assertLess(len(gzip.compress(APP.encode("utf-8"))),
                        len(gzip.compress((APP + NET).encode("utf-8"))))


if __name__ == "__main__":
    unittest.main()
