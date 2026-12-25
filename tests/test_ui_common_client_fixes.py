"""Common/hurried-client UI fixes (site/, 2026-12-17 audit).

Measured flaws these pin down: at 360px the player's secondary row ran
to x=560 (share button entirely off screen, guessed padding hiding
the page end); "Baixar o VOX" inside the installed app was a 404 with
no site address and no version anywhere; the "fonte" link expelled
the person from the app window; search answered neither "choro" nor
"brasileira" nor "orquestra"; a Portuguese page showed "Public
domain" badges and "1 par(es) conhecido(s)"; Brazilian music came
last in the app; removing your own work asked nothing; the first
screen had no music.

Behaviour runs the real site/app.js in a stub DOM (the pattern of
tests/shelf_resume_harness.mjs; emulation, labelled as such). The
360/1100px geometry itself was measured in real headless Chromium
when the fix was made (360px: player 241->177px closed, share button
x=446..560 off screen -> 27..135 behind "Mais", body padding measured
from the player); the static checks here pin the exact CSS contract
whose absence caused it, since CI has no browser.
"""

import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

HARNESS = r"""
import { readFileSync } from "node:fs";
import { join } from "node:path";
import vm from "node:vm";
const root = process.argv[2];
const shelf = JSON.parse(readFileSync(join(root, "site/shelf.json"), "utf8"));
const appJs = readFileSync(join(root, "site/app.js"), "utf8")
  + "\n" + readFileSync(join(root, "site/net.js"), "utf8");
let checks = 0;
const assert = (c, m) => { checks++; if (!c) { console.error("FAIL:", m); process.exit(1); } };

class El {
  constructor(tag = "div") {
    this.tagName = tag.toUpperCase(); this.children = []; this.textContent = "";
    this.hidden = false; this.value = "1"; this.attrs = {}; this.listeners = {};
    this.className = ""; this.id = ""; this.options = []; this.style = {};
    let html = "";
    Object.defineProperty(this, "innerHTML", {
      get: () => html,
      set: (v) => { html = v; if (v === "") { this.children = []; this._cache = {}; } },
    });
    const set = new Set(); this._classes = set;
    this.classList = { toggle: (c, on) => (on ? set.add(c) : set.delete(c)),
                       add: (c) => set.add(c), contains: (c) => set.has(c) };
  }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return this.attrs[k]; }
  addEventListener(ev, fn) { (this.listeners[ev] ||= []).push(fn); }
  removeEventListener(ev, fn) { this.listeners[ev] = (this.listeners[ev] || []).filter((f) => f !== fn); }
  appendChild(c) { this.children.push(c); return c; }
  click() { (this.listeners.click || []).slice().forEach((f) => f({})); }
  fire(ev, arg) { (this.listeners[ev] || []).slice().forEach((f) => f(arg || { target: this })); }
  allHtml() { return [this.innerHTML, ...this.children.map((c) => c.allHtml())].join("\n"); }
  querySelectorAll(sel) {
    this._cache ||= {};
    const key = sel + "|" + this.allHtml().length + "|" + this.children.length;
    if (this._cache[key]) return this._cache[key];
    const m = /^\[(data-[a-z-]+)\]$/.exec(sel); const attr = m && m[1];
    const out = [];
    const walk = (el) => { if (el !== this) {
        if (attr && el.attrs[attr] != null) out.push(el);
        if (sel === ".card" && (el.className || "").split(/\s+/).includes("card")) out.push(el);
      } el.children.forEach(walk); };
    walk(this);
    if (attr && !out.length) {
      const re = new RegExp(attr + '="([^"]+)"', "g");
      for (const mm of this.allHtml().matchAll(re)) {
        const b = new El("button"); b.attrs[attr] = mm[1]; out.push(b);
      }
    }
    this._cache[key] = out; return out;
  }
}

async function load({ local, net, confirmAnswer }) {
  const byId = {}; const posts = []; let confirms = 0;
  const audio = new El("audio");
  audio.paused = true; audio.readyState = 0; audio.duration = NaN; audio.currentTime = 0;
  audio.play = () => { audio.paused = false; audio.fire("play"); return Promise.resolve(); };
  audio.pause = () => { audio.paused = true; };
  byId.audio = audio;
  byId.player = new El(); byId.player.offsetHeight = 177;
  byId.downloadExe = new El("a");
  /* A version that is NOT the shipped one: proves the app reads it
     from the page's installer link, so a release bump updates it. */
  byId.downloadExe.attrs.href = "download/CypherAudio-Setup-9.9.9.exe";
  const document = {
    documentElement: {}, activeElement: { tagName: "BODY" }, hidden: false,
    getElementById: (id) => (byId[id] ||= new El()),
    createElement: (t) => new El(t),
    querySelectorAll: (sel) => sel === ".card"
      ? (byId.shelf ? byId.shelf.querySelectorAll(".card") : [])
      : sel.startsWith("[data-")
        ? ["redeObras", "redeCuradores"].flatMap((id) => byId[id] ? byId[id].querySelectorAll(sel) : [])
        : [],
    addEventListener: () => {},
  };
  const location = local
    ? { hostname: "127.0.0.1", protocol: "http:", hash: "", href: "http://127.0.0.1:8765/site/" }
    : { hostname: "scorpioncodebr.github.io", protocol: "https:", hash: "",
        href: "https://scorpioncodebr.github.io/cypheraudio/" };
  const window = { location, history: { replaceState: () => {} },
    addEventListener: () => {}, setInterval: () => 0, setTimeout: () => 0,
    confirm: () => { confirms++; return confirmAnswer; } };
  const ctx = { document, window, navigator: {}, console, Date,
    localStorage: { getItem: () => null, setItem: () => {}, removeItem: () => {} },
    fetch: (url, opts) => {
      if (opts && opts.method === "POST") { posts.push(String(url));
        return Promise.resolve({ ok: true, json: () => Promise.resolve({}) }); }
      if (local && String(url) === "/api/rede/memoria")
        /* Cycle 52: a silent/older app; browser storage stays. */
        return Promise.resolve({ ok: false, status: 405,
          json: () => Promise.resolve({}) });
      if (String(url) === "/api/rede/status")
        return Promise.resolve({ ok: true, json: () => Promise.resolve(JSON.parse(JSON.stringify(net))) });
      assert(String(url) === "shelf.json", "fetch beyond shelf.json: " + url);
      return Promise.resolve({ ok: true, json: () => Promise.resolve(shelf) });
    } };
  vm.createContext(ctx); vm.runInContext(appJs, ctx, { filename: "site/app.js" });
  await new Promise((r) => setTimeout(r, 40));
  return { byId, audio, posts, confirms: () => confirms, $: (id) => document.getElementById(id) };
}
const search = (p, q) => { p.$("shelfSearch").fire("input", { target: { value: q } });
  return p.$("shelf").querySelectorAll(".card"); };

/* ---- public site: unchanged offer, human search, Portuguese badge */
let p = await load({ local: false });
assert(p.$("baixar").innerHTML === "", "site download section untouched");
assert(p.$("appVersion").textContent === "", "no app version on the site");
let home = p.$("shelf").allHtml();
assert(home.indexOf("Música clássica") < home.indexOf("Música brasileira"),
  "site category order unchanged");
assert(search(p, "choro").length === 2, "choro finds the Brazilian shelf");
assert(search(p, "brasileira").length === 2, "brasileira finds it too");
assert(search(p, "maxixe").length === 2, "category note is indexed");
let orq = search(p, "orquestra");
assert(orq.length >= 3, "orquestra finds Orchestra credits, got " + orq.length);
assert(search(p, "piano").length >= 5, "notes are indexed (piano)");
let cards = p.$("shelf").allHtml();
search(p, "choro"); cards = p.$("shelf").allHtml();
assert(cards.includes("Domínio público"), "Portuguese license badge");
assert(!cards.includes(">Public domain<"), "no English badge in Portuguese");
assert(/target="_blank" rel="noopener" aria-label="fonte: [^"]+">fonte<\/a>/.test(cards),
  "fonte opens a new tab, never expels from the app");
assert(p.$("page").style.paddingBottom === "205px",
  "page space measured from the player (177+28), got " + p.$("page").style.paddingBottom);

/* ---- installed app */
const own = "a".repeat(64), other = "b".repeat(64);
const net = { enabled: true, peers_online: 1, new_works_last_sync: 1,
  downloads: {}, blocked_works: [], curators: [],
  works: [
    { work_id: own, title: "Minha gravação", author: "Eu", trust: "own",
      local: true, chapter_count: 1, total_size_bytes: 10, license: "CC0" },
    { work_id: other, title: "De outra pessoa", author: "Alguém", trust: "followed", curator: "c".repeat(64), /* a catalog work always names its curator (cycle 45) */
      local: true, chapter_count: 1, total_size_bytes: 10, license: "Public domain" }] };
p = await load({ local: true, net, confirmAnswer: false });
const baixar = p.$("baixar").innerHTML;
assert(baixar.includes("Você já tem o VOX 9.9.9"), "installed title+version from page: " + baixar.slice(0, 120));
assert(baixar.includes("https://scorpioncodebr.github.io/cypheraudio/"), "official site address shown");
assert(baixar.includes("30 faixas") && baixar.includes("atualização"), "full shelf and updates named");
assert(!baixar.includes("download/CypherAudio-Setup"), "no 404 installer offer inside the app");
assert((baixar.match(/target="_blank" rel="noopener"/g) || []).length >= 2, "site links leave the app window intact");
assert(p.$("appVersion").textContent === "9.9.9", "version beside the brand");
assert(p.$("page").classList.contains("installed"), "compact installed hero class");
home = p.$("shelf").allHtml();
assert(home.indexOf("Música brasileira") < home.indexOf("Música clássica"),
  "Brazilian music first in the app");
const st = p.$("redeStatus").textContent;
assert(st.includes("1 par conhecido online") && st.includes("1 obra nova"), "real plurals: " + st);
assert(!st.includes("(s)"), "no (s) plurals");
/* Mais toggles the secondary controls, accessibly. */
p.$("moreBtn").click();
assert(p.$("player").classList.contains("is-open"), "Mais opens");
assert(p.$("moreBtn").getAttribute("aria-expanded") === "true", "aria-expanded");
assert(p.$("moreBtn").textContent === "Menos", "Menos label");
p.$("moreBtn").click();
assert(!p.$("player").classList.contains("is-open"), "Menos closes");
/* One tap on the first screen plays, Brazilian first. */
assert(p.$("playShelfBtn").hidden === false, "play-the-shelf shown");
p.$("playShelfBtn").click();
const gonzaga = shelf.find((t) => t.composer === "Chiquinha Gonzaga");
assert(p.audio.src === gonzaga.file && !p.audio.paused,
  "first tap plays the shelf in shown order, got " + p.audio.src);
/* Own work: refused confirmation removes nothing; other's copy is one tap. */
let btns = p.$("redeObras").querySelectorAll("[data-net-remove]");
btns.find((b) => b.getAttribute("data-net-remove") === own).click();
await new Promise((r) => setTimeout(r, 20));
assert(p.confirms() === 1 && !p.posts.includes("/api/rede/remover"),
  "own removal asks, and 'no' means no");
btns.find((b) => b.getAttribute("data-net-remove") === other).click();
await new Promise((r) => setTimeout(r, 20));
assert(p.confirms() === 1 && p.posts.includes("/api/rede/remover"),
  "someone else's copy stays one tap");
p = await load({ local: true, net, confirmAnswer: true });
p.$("redeObras").querySelectorAll("[data-net-remove]")
  .find((b) => b.getAttribute("data-net-remove") === own).click();
await new Promise((r) => setTimeout(r, 20));
assert(p.posts.includes("/api/rede/remover"), "confirmed own removal proceeds");
/* Sair do VOX: only where the local server exists. The button is in
   the installed section, posts the guarded exit, pauses and says
   how to come back; the public site never renders it. */
assert(p.$("baixar").innerHTML.includes('id="voxExitBtn"')
  && p.$("baixar").innerHTML.includes("Sair do VOX"), "exit button installed");
p.$("voxExitBtn").click();
await new Promise((r) => setTimeout(r, 20));
assert(p.posts.includes("/api/vox/sair"), "exit posts /api/vox/sair");
assert(p.$("voxExitMsg").textContent ===
  "O VOX foi fechado. Para abrir de novo, clique no ícone do VOX.",
  "closed message, got " + p.$("voxExitMsg").textContent);
assert(p.$("voxExitBtn").disabled === true, "button stays disabled after exit");
p = await load({ local: false });
assert(!p.$("baixar").innerHTML.includes("voxExitBtn"), "no exit button on the site");
console.log("PASS ui_common_client " + checks);
"""


@unittest.skipUnless(shutil.which("node"), "node not available")
class TestBehaviour(unittest.TestCase):
    def test_real_app_js_site_and_installed(self):
        with tempfile.TemporaryDirectory() as d:
            harness = Path(d) / "harness.mjs"
            harness.write_text(HARNESS, encoding="utf-8")
            proc = subprocess.run(
                ["node", str(harness), str(ROOT)],
                capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("PASS ui_common_client ", proc.stdout)


class TestNarrowPlayerContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.css = (ROOT / "site/style.css").read_text(encoding="utf-8")
        cls.js = (ROOT / "site/app.js").read_text(encoding="utf-8")
        cls.html = (ROOT / "site/index.html").read_text(encoding="utf-8")

    def test_360px_regression_contract(self):
        # The bug: .player-side{flex:0 0 auto} inside a wrapping parent
        # kept its 533px content width on a 360px phone.
        self.assertNotRegex(self.css, r"\.player-side\{[^}]*flex:0 0 auto")
        narrow = self.css.split("@media (max-width:820px)")[1].split("@media")[0]
        side = re.search(r"\.player-side\{([^}]*)\}", narrow).group(1)
        for needle in ("flex:1 1 100%", "min-width:0", "flex-wrap:wrap",
                       "max-width:none"):
            self.assertIn(needle, side, needle)
        self.assertIn(".player.is-open .player-side{display:flex}", narrow)
        self.assertIn(".player .player-more{display:inline-flex}", narrow)
        # Desktop keeps every control visible (no Mais), side may wrap.
        self.assertIn(".player .player-more{display:none", self.css)
        self.assertRegex(self.css, r"\.player-side\{[^}]*min-width:0[^}]*"
                                   r"flex-wrap:wrap")
        self.assertIn('name="viewport"', self.html)
        self.assertIn('id="moreBtn"', self.html)
        self.assertIn('aria-controls="playerSide"', self.html)
        self.assertIn('id="playerSide"', self.html)

    def test_page_space_is_measured_not_guessed(self):
        self.assertIn("player.offsetHeight + 28", self.js)
        self.assertIn("ResizeObserver(syncPlayerSpace)", self.js)
        self.assertIn('addEventListener("resize", syncPlayerSpace)', self.js)

    def test_no_external_link_expels_and_no_fake_plurals(self):
        # Every noopener link also opens a new tab.
        for m in re.finditer(r'rel=\\?"noopener\\?"', self.js):
            self.assertIn('target="_blank"', self.js[max(0, m.start() - 30):m.start()])
        for gone in ("par(es)", "conhecido(s)", "obra(s)", "nova(s)",
                     "anúncio(s)", "catálogo(s)", "peer(s)", "work(s)",
                     "announcement(s)", "catalog(s)"):
            self.assertNotIn(gone, self.js, gone)

    def test_first_screen_and_installed_hero(self):
        self.assertIn('id="playShelfBtn"', self.html)
        self.assertIn("Tocar a prateleira", self.html)
        self.assertIn("body.installed .hero-text", self.css)
        self.assertIn('id="appVersion"', self.html)
        # Version is read from the page, never duplicated in app.js.
        self.assertIn(r"Setup-([0-9][0-9A-Za-z.+-]*)\.exe", self.js)
        self.assertNotRegex(self.js, r"VOX \d+\.\d+\.\d+")


if __name__ == "__main__":
    unittest.main()
