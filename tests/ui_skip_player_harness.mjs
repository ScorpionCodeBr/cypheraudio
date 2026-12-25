// Behaviour harness for reaching the player without 117 Tabs
// (cycle 55, design measured in cycle 52): Alt+P alternates between
// where the person is and Play/Pause, the second skip link teaches
// it, guards leave text fields and AltGr alone. Runs the real
// site/app.js in a fresh VM context against a stub DOM cloned from
// ui_access52_harness.mjs, with document keydown handlers kept (so
// keys are really dispatched) and the player controls nested in
// #player as index.html nests them. Emulation, labelled: no real
// browser, screen reader, or OS key routing here.
// Usage: node tests/ui_skip_player_harness.mjs <scenario>
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const shelf = JSON.parse(readFileSync(join(root, "site/shelf.json"), "utf8"));
const siteJs = readFileSync(join(root, "site/app.js"), "utf8")
  + "\n" + readFileSync(join(root, "site/net.js"), "utf8");
let checks = 0;
const assert = (cond, msg) => {
  checks++;
  if (!cond) { console.error("FAIL:", msg); process.exit(1); }
};
const settle = () => new Promise((r) => setTimeout(r, 30));

class El {
  constructor(tag = "div") {
    this.tagName = tag.toUpperCase(); this.children = [];
    this.hidden = false; this.value = ""; this._writes = 0;
    let text = "";
    Object.defineProperty(this, "textContent", {
      get: () => text,
      set: (v) => { text = v; this._writes++; },
    });
    this.attrs = {}; this.listeners = {}; this.className = ""; this.id = "";
    this.options = []; this.files = []; this.style = {}; this.disabled = false;
    this.dataset = {}; this.isConnected = true; this.scrollTop = 0;
    let html = "";
    Object.defineProperty(this, "innerHTML", {
      get: () => html,
      // A browser rebuilds the nodes on every innerHTML write, so
      // materialized buttons must not survive one either (listeners
      // would stack on the same stub object render after render).
      set: (v) => { html = v; this._version = (this._version || 0) + 1;
                    if (v === "") this.children = []; },
    });
    const set = new Set();
    this.classList = {
      toggle: (c, on) => (on ? set.add(c) : set.delete(c)),
      add: (c) => set.add(c), remove: (c) => set.delete(c),
      contains: (c) => set.has(c),
    };
  }
  get firstChild() { return this.children[0] || null; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return this.attrs[k]; }
  removeAttribute(k) { delete this.attrs[k]; }
  addEventListener(ev, fn) { (this.listeners[ev] ||= []).push(fn); }
  removeEventListener(ev, fn) {
    this.listeners[ev] = (this.listeners[ev] || []).filter((f) => f !== fn);
  }
  appendChild(c) { this.children.push(c); return c; }
  click() { if (this.disabled) return; /* a browser holds a disabled button */
    (this.listeners.click || []).slice().forEach((f) => f({})); }
  fire(ev, arg) {
    (this.listeners[ev] || []).slice()
      .forEach((f) => f(arg || { target: this }));
  }
  allHtml() {
    return [this.innerHTML, ...this.children.map((c) => c.allHtml())].join("\n");
  }
  walk() {
    return this.children.flatMap((c) => [c, ...c.walk()]);
  }
  contains(el) {
    return this.walk().includes(el)
      || [this, ...this.walk()].some((e) => e._made && e._made.has(el));
  }
  focus(opts) { if (this.hidden || this.disabled) return;
    if (El.doc) El.doc.activeElement = this; this._focused = true;
    this._focusOpts = opts || null; }
  scrollIntoView(o) { this._scrolledInto = o || true; }
  getBoundingClientRect() { return this._rect || { top: 500, bottom: 560 }; }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  querySelectorAll(sel) {
    this._cache ||= new Map();
    const key = sel + "|" + (this._version || 0) + "|" + this.allHtml()
      + "|" + this.walk().map((e) => JSON.stringify(e.attrs)).join(",");
    if (this._cache.has(key)) return this._cache.get(key);
    const m = /^\[([a-z-]+)\]$/.exec(sel);
    const attr = m ? m[1] : null;
    const out = attr
      ? this.walk().filter((e) => e.attrs[attr] != null) : [];
    if (attr) {
      // Buttons rendered through innerHTML: materialize each whole
      // tag, so a pin button keeps data-pinned and a curator button
      // keeps data-acao, exactly as a browser would hand them over.
      for (const tag of this.allHtml().matchAll(/<(?:button|a|details|p)\b[^>]*>/g)) {
        const attrs = {};
        for (const a of tag[0].matchAll(/([a-z-]+)="([^"]*)"/g)) {
          attrs[a[1]] = a[2];
        }
        if (attrs[attr] != null) {
          const b = new El("button"); b.attrs = attrs; out.push(b);
          (this._made ||= new Set()).add(b);
        }
      }
    }
    this._cache.set(key, out);
    return out;
  }
}

function makeStorage() {
  const data = new Map();
  return {
    getItem: (k) => (data.has(k) ? data.get(k) : null),
    setItem: (k, v) => data.set(k, String(v)),
    removeItem: (k) => data.delete(k),
  };
}

async function loadSite(options) {
  options = options || {};
  const byId = {};
  const audio = new El("audio");
  audio.paused = true; audio.readyState = 0; audio.duration = NaN;
  audio.currentTime = 0; audio.playbackRate = 1;
  let src = "";
  Object.defineProperty(audio, "src", {
    get: () => src,
    set: (v) => { src = v; audio.currentTime = 0; audio.readyState = 0; audio.duration = NaN; },
  });
  audio.play = () => { audio.paused = false; audio.fire("play"); return Promise.resolve(); };
  audio.pause = () => { if (!audio.paused) { audio.paused = true; audio.fire("pause"); } };
  byId.audio = audio;
  const document = {
    documentElement: { style: {} }, activeElement: { tagName: "BODY" },
    hidden: false, body: new El("body"),
    getElementById: (id) => {
      const el = (byId[id] ||= new El());
      if (id === "rede" && !el._sections) {
        el._sections = true; // the section really holds its lists
        ["redeObras", "redeCuradores", "redeAvisos"].forEach((x) =>
          el.appendChild(byId[x] ||= new El()));
      }
      return el;
    },
    createElement: (tag) => new El(tag),
    querySelectorAll: (sel) => {
      if (sel === "[data-i18n]") {
        return Object.values(byId).filter((e) => e.attrs["data-i18n"]);
      }
      if (sel.startsWith("[data-")) {
        return ["redeObras", "redeCuradores", "redeAvisos", "shelf",
           "continueList"].flatMap(
          (id) => (byId[id] ? byId[id].querySelectorAll(sel) : []));
      }
      return [];
    },
    listeners: {},
    addEventListener: (ev, fn) => { (document.listeners[ev] ||= []).push(fn); },
  };
  const intervals = [];
  const window = {
    location: { hostname: options.public ? "scorpioncodebr.github.io" : "127.0.0.1", protocol: options.public ? "https:" : "http:", hash: "",
                href: "http://127.0.0.1:8765/site/" },
    history: { replaceState: () => {} },
    listeners: {},
    addEventListener: (ev, fn) => { (window.listeners[ev] ||= []).push(fn); },
    confirm: (words) => { window.confirms.push(words);
                           return options.confirm !== false; },
    confirms: [],
    setInterval: (fn) => { intervals.push(fn); return intervals.length; },
    clearInterval: () => {},
    setTimeout: (fn, ms) => setTimeout(fn, ms || 0),
    scrollY: 0, scrolls: [],
  };
  window.scrollTo = (o) => window.scrolls.push(o);
  El.doc = document;
  // A controllable XMLHttpRequest: the scenario drives the upload
  // events a browser would fire, in the order it would fire them.
  const xhrs = [];
  class FakeXhr {
    constructor() {
      this.upload = {}; this.headers = {}; this.status = 0;
      this.responseText = ""; xhrs.push(this);
    }
    open(method, url) { this.method = method; this.url = url; }
    setRequestHeader(k, v) { this.headers[k] = v; }
    send(body) { this.body = body; }
  }
  const ctx = {
    document, window, navigator: {}, console,
    localStorage: (() => { const s = makeStorage();
      if (options.lang) s.setItem("vox:site-lang", options.lang);
      for (const [k, v] of Object.entries(options.storage || {})) {
        s.setItem(k, typeof v === "string" ? v : JSON.stringify(v));
      }
      return s; })(),
    setTimeout, clearTimeout,
    XMLHttpRequest: FakeXhr,
    fetch: (url, init) => {
      const u = String(url);
      if (u === "shelf.json") {
        return Promise.resolve({ ok: true,
          json: () => Promise.resolve(options.shelf || shelf) });
      }
      if (options.api) return options.api(u, init);
      throw new Error("unexpected fetch " + u);
    },
  };
  vm.createContext(ctx);
  document.getElementById("speed").value = "1";
  document.getElementById("sleep").value = "0";
  if (options.playerHeight) {
    document.getElementById("player").offsetHeight = options.playerHeight;
  }
  // index.html nests these in #player; without the nesting
  // player.contains() would always be false and the test would
  // prove the stub, not the product.
  ["playBtn", "moreBtn", "prevBtn", "backBtn", "forwardBtn", "nextBtn",
   "seek", "speed", "sleep", "shareBtn", "chapterBtn",
   "transcriptBtn"].forEach((x) =>
    document.getElementById("player")
      .appendChild(document.getElementById(x)));
  document.getElementById("seek").tagName = "INPUT";
  document.getElementById("seek").type = "range";
  document.getElementById("speed").tagName = "SELECT";
  document.getElementById("shelfSearch").tagName = "INPUT";
  document.getElementById("shelfSearch").type = "search";
  document.getElementById("skipPlayer").tagName = "A";
  document.getElementById("skipPlayer").setAttribute("data-i18n", "skipPlayer");
  vm.runInContext(siteJs, ctx, { filename: "site/app.js" });
  await settle();
  return { byId, audio, intervals, document, xhrs, window,
           storage: ctx.localStorage,
           $: (id) => document.getElementById(id),
           buttons: (attr) => document.querySelectorAll("[" + attr + "]") };
}


const reply = (ok, data) => Promise.resolve(
  { ok, status: ok ? 200 : 400, json: () => Promise.resolve(data) });
const id = (c) => c.repeat(64);
const work = (i, extra) => ({
  work_id: i, title: "Obra " + i.slice(0, 1), author: "Autora",
  trust: "new", local: false, pinned: false, chapter_count: 1,
  total_size_bytes: 1024 * 1024, license: "CC0", curator_name: "",
  ...extra });
const scenario = process.argv[2];
let note = "";
const key = (page, props) => {
  const e = { code: "", key: "", altKey: false, ctrlKey: false,
    metaKey: false, repeat: false, prevented: false,
    preventDefault() { this.prevented = true; }, ...props };
  (page.document.listeners.keydown || []).forEach((f) => f(e));
  return e;
};
const altP = (page, extra) =>
  key(page, { code: "KeyP", key: "p", altKey: true, ...extra });
const statusOf = (works) => ({ enabled: true, peers_online: 1,
  last_error: "", downloads: {}, works, curators: [],
  blocked_works: [] });

if (scenario === "alt_p_roundtrip_pt") {
  let status = statusOf([work(id("a")), work(id("b"))]);
  const page = await loadSite({ api: (u) => {
    if (u === "/api/rede/status") return reply(true, JSON.parse(JSON.stringify(status)));
    throw new Error("unexpected api " + u); } });
  const listen = page.buttons("data-net-listen")
    .find((b) => b.getAttribute("data-net-listen") === id("b"));
  assert(listen, "network card rendered");
  listen.focus();
  const e = altP(page);
  assert(e.prevented, "Alt+P is ours, not the browser's");
  assert(page.document.activeElement === page.$("playBtn"),
         "one shortcut from the card to Play/Pause");
  assert(page.$("playBtn")._focusOpts
         && page.$("playBtn")._focusOpts.preventScroll === true,
         "going never scrolls the page away from the place");
  altP(page);
  assert(page.document.activeElement === listen,
         "Alt+P again returns to the same control, never BODY");
  // A poll redraws the card while focus is in the player: the old
  // node dies, the same work's new Listen is the destination.
  altP(page);
  status = statusOf([work(id("a")),
                     work(id("b"), { title: "Obra b, nova edição" })]);
  page.intervals.forEach((fn) => fn()); await settle();
  listen.isConnected = false; /* what a browser does to a replaced node */
  altP(page);
  const back = page.document.activeElement;
  assert(back !== listen && back.getAttribute
         && back.getAttribute("data-net-listen") === id("b"),
         "redrawn card: back to the same work's new button");
  assert(back._scrolledInto, "the deliberate return shows the place");
  // The shelf keeps its place too (data-author is in FOCUS_ATTRS).
  const author = page.buttons("data-author")[0];
  assert(author, "shelf author card rendered");
  author.focus(); altP(page);
  assert(page.document.activeElement === page.$("playBtn"), "shelf to player");
  altP(page);
  assert(page.document.activeElement === author, "player back to the shelf card");
  // Origin gone for good: the shelf search, never BODY.
  const stray = page.$("strayBtn"); stray.tagName = "BUTTON";
  stray.focus(); altP(page); stray.isConnected = false; altP(page);
  assert(page.document.activeElement === page.$("shelfSearch"),
         "lost origin lands on the shelf search, never BODY");
  // Extreme zoom: the bar scrolls inside itself (cycle 52), so Play
  // can sit below its fold; only the bar is nudged, not the page.
  page.$("player")._rect = { top: 500, bottom: 600 };
  page.$("playBtn")._rect = { top: 650, bottom: 710 };
  page.$("player").scrollTop = 0;
  author.focus(); altP(page);
  assert(page.$("player").scrollTop === 110,
         "the bar itself scrolls Play into view");
} else if (scenario === "alt_p_guards") {
  const page = await loadSite({ public: true });
  const stays = (el, why, extra) => {
    el.focus(); const e = altP(page, extra);
    assert(page.document.activeElement === el && !e.prevented, why);
  };
  stays(page.$("shelfSearch"), "search field is the person's");
  const ta = page.$("someText"); ta.tagName = "TEXTAREA";
  stays(ta, "textarea untouched");
  const ce = page.$("someEdit"); ce.tagName = "DIV"; ce.isContentEditable = true;
  stays(ce, "contentEditable untouched");
  const btn = page.$("someBtn"); btn.tagName = "BUTTON";
  stays(btn, "AltGr (ctrl+alt) untouched", { ctrlKey: true });
  stays(btn, "meta+alt untouched", { metaKey: true });
  stays(btn, "a held key does not flip back and forth", { repeat: true });
  btn.focus();
  const bare = key(page, { code: "KeyP", key: "p" });
  assert(page.document.activeElement === btn && !bare.prevented,
         "bare p belongs to screen-reader quick navigation");
  // It acts from a button, a SELECT, a range and BODY.
  altP(page);
  assert(page.document.activeElement === page.$("playBtn"), "from a button");
  page.$("speed").focus(); altP(page);
  assert(page.document.activeElement === btn,
         "SELECT inside the bar acts too: back to the saved place");
  page.$("speed").focus(); altP(page);
  assert(page.document.activeElement === page.$("playBtn"),
         "no saved place: lands on Play, no invented jump away");
  page.$("seek").focus(); altP(page);
  assert(page.document.activeElement === page.$("playBtn"), "from range");
  page.document.activeElement = page.document.body; altP(page);
  assert(page.document.activeElement === page.$("playBtn"), "from BODY");
  // Equivalence: Space and arrows exactly as before this branch.
  btn.focus();
  const sp = key(page, { code: "Space", key: " " });
  assert(!sp.prevented, "Space still belongs to the focused button");
  page.document.activeElement = page.document.body;
  const ar = key(page, { code: "ArrowRight", key: "ArrowRight" });
  assert(!ar.prevented, "arrows with nothing chosen stay the page's");
  const sp2 = key(page, { code: "Space", key: " " });
  assert(sp2.prevented, "Space outside a control still toggles play");
} else if (scenario === "skip_link") {
  const page = await loadSite({ public: true });
  assert(page.$("skipPlayer").textContent === "Ir direto ao tocador (Alt+P)",
         "the sign teaches the shortcut, in Portuguese");
  page.window.location.hash = "";
  page.$("skipPlayer").focus();
  let prevented = false;
  page.$("skipPlayer").fire("click",
    { preventDefault: () => { prevented = true; } });
  assert(prevented && page.window.location.hash === "",
         "no #player dirtying history or a shareable link");
  assert(page.document.activeElement === page.$("playBtn"),
         "two Tabs and Enter reach Play");
  assert(page.audio.paused, "nothing chosen: it lands, it never plays alone");
  altP(page);
  assert(page.document.activeElement === page.$("skipPlayer"),
         "and Alt+P returns to the top it came from");
  page.$("langEn").click(); await settle();
  assert(page.$("skipPlayer").textContent === "Skip to the player (Alt+P)",
         "same key, English words");
} else if (scenario === "speed") {
  const page = await loadSite({ public: true });
  const btn = page.$("someBtn"); btn.tagName = "BUTTON"; btn.focus();
  let t0 = performance.now();
  for (let i = 0; i < 10000; i++) key(page, { code: "KeyA", key: "a" });
  const plain = performance.now() - t0;
  t0 = performance.now();
  for (let i = 0; i < 1000; i++) altP(page);
  const jumps = performance.now() - t0;
  note = " plain_key_ms=" + (plain / 10000).toFixed(4)
    + " alt_p_ms=" + (jumps / 1000).toFixed(4);
  assert(plain / 10000 < 0.5, "an ordinary key stays O(1) cheap" + note);
  assert(jumps / 1000 < 5, "a jump is not a wait" + note);
  assert(page.document.activeElement === btn, "1000 flips end where they began");
} else {
  console.error("unknown scenario " + scenario); process.exit(2);
}
console.log("PASS " + scenario + " checks=" + checks + note);
