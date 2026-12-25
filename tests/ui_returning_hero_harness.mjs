// Behaviour harness for the returning visit (cycle 58, hidden
// clients H5/H7 of cycle 57): a public page that already holds a
// valid saved place stops re-selling itself before "Continue
// listening", and the one honest offline line stands before that
// promise instead of after it. Runs the real site/app.js in a
// fresh VM context against a stub DOM (emulation, labelled as
// such -- no real browser here, no live network); the 360px
// heights are measured in a real Chromium by the cycle, not here.
// Usage: node tests/ui_returning_hero_harness.mjs
// Prints "PASS returning_hero <checks>" or exits non-zero.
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
    this.textContent = ""; this.hidden = false; this.value = "";
    this.attrs = {}; this.listeners = {}; this.className = ""; this.id = "";
    this.options = []; this.files = []; this.style = {}; this.disabled = false;
    this.dataset = {};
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
  contains(el) { return this.walk().includes(el); }
  focus() { if (El.doc) El.doc.activeElement = this; this._focused = true; }
  getBoundingClientRect() { return { top: 500 }; }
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
      for (const tag of this.allHtml().matchAll(/<button\b[^>]*>/g)) {
        const attrs = {};
        for (const a of tag[0].matchAll(/([a-z-]+)="([^"]*)"/g)) {
          attrs[a[1]] = a[2];
        }
        if (attrs[attr] != null) {
          const b = new El("button"); b.attrs = attrs; out.push(b);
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
    documentElement: {}, activeElement: { tagName: "BODY" },
    hidden: false, body: new El("body"),
    getElementById: (id) => (byId[id] ||= new El()),
    createElement: (tag) => new El(tag),
    querySelectorAll: (sel) => {
      if (sel.startsWith("[data-") && sel !== "[data-i18n]") {
        return ["redeObras", "redeCuradores", "redeAvisos"].flatMap(
          (id) => (byId[id] ? byId[id].querySelectorAll(sel) : []));
      }
      return [];
    },
    addEventListener: () => {},
  };
  const intervals = []; const fetches = [];
  const window = {
    location: { hostname: options.public ? "scorpioncodebr.github.io" : "127.0.0.1", protocol: options.public ? "https:" : "http:", hash: "",
                href: "http://127.0.0.1:8765/site/" },
    history: { replaceState: () => {} },
    listeners: {},
    addEventListener(ev, fn) { (this.listeners[ev] ||= []).push(fn); },
    confirm: () => true,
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
    document, window, navigator: options.navigator || { onLine: true }, console,
    localStorage: (() => { const s = makeStorage();
      if (options.lang) s.setItem("vox:site-lang", options.lang);
      for (const [k, v] of Object.entries(options.storage || {})) {
        s.setItem(k, typeof v === "string" ? v : JSON.stringify(v));
      }
      return s; })(),
    setTimeout, clearTimeout,
    XMLHttpRequest: FakeXhr,
    fetch: (url, init) => {
      const u = String(url); fetches.push(u);
      if (u === "shelf.json") {
        return Promise.resolve({ ok: true,
          json: () => Promise.resolve(shelf) });
      }
      if (options.api) return options.api(u, init);
      throw new Error("unexpected fetch " + u);
    },
  };
  vm.createContext(ctx);
  document.getElementById("speed").value = "1";
  document.getElementById("sleep").value = "0";
  vm.runInContext(siteJs, ctx, { filename: "site/app.js" });
  await settle();
  return { byId, audio, intervals, document, xhrs, window, fetches,
           $: (id) => document.getElementById(id),
           buttons: (attr) => document.querySelectorAll("[" + attr + "]") };
}

const reply = (data) => Promise.resolve(
  { ok: true, status: 200, json: () => Promise.resolve(data) });
const empty = { enabled: false, peers_online: 0, last_error: "",
                downloads: {}, works: [], curators: [], blocked_works: [] };
const api = (url) => {
  if (url === "/api/rede/status") return reply(JSON.parse(JSON.stringify(empty)));
  if (url === "/api/rede/memoria") return reply({});
  throw new Error("unexpected api " + url);
};
const at = Date.now() - 7 * 86400000;
const place = { [shelf[2].sha256]: { pos: 61, dur: 300, at } };
const stored = (map) => ({ "vox:shelf-resume:v1": map });
const returning = (p) => p.$("page").classList.contains("returning");
const fire = (p, ev) => (p.window.listeners[ev] || []).forEach((f) => f());

// First visit: today's page, untouched -- full showcase, no
// Continue, no offline line while online, one shelf fetch.
{
  const p = await loadSite({ public: true });
  assert(!returning(p), "no places: the showcase stays whole");
  assert(p.$("continueWrap").hidden, "no places: no Continue invented");
  assert(p.$("offlineNote").hidden, "online: the offline line is silent");
  assert(JSON.stringify(p.fetches) === '["shelf.json"]',
         "opening fetches the shelf only: " + p.fetches);
}
// A place that is not a place earns nothing: an orphan hash the
// shelf no longer carries, and a trivial start the memory itself
// refuses, both keep the first-visit page.
for (const map of [{ ["0".repeat(64)]: { pos: 61, dur: 300, at } },
                   { [shelf[2].sha256]: { pos: 2, dur: 300, at } }]) {
  const p = await loadSite({ public: true, storage: stored(map) });
  assert(!returning(p) && p.$("continueWrap").hidden,
         "no valid place on this shelf: no compact hero");
}
// Returning, public site: compact hero, Continue up, still one
// fetch. Offline, the truth appears (PT) and leaves with the
// connection; nothing is disabled. Clearing the history brings
// the whole showcase back, in the same visit.
{
  const nav = { onLine: true };
  const p = await loadSite({ public: true, navigator: nav,
                             storage: stored(place) });
  assert(returning(p), "a valid place: the hero steps aside");
  assert(!p.$("continueWrap").hidden, "Continue is there to reach");
  // Integrated (cycle 58 A+B): the place also waits in the player,
  // named at its second, paused, no audio source -- compact hero
  // and waiting place live together, still one fetch below.
  assert(p.$("nowTitle").textContent.length > 3
         && p.$("curTime").textContent === "1:01"
         && p.audio.paused && !p.audio.src,
         "waiting place under the compact hero: "
         + p.$("nowTitle").textContent + " " + p.$("curTime").textContent
         + " src=" + p.audio.src);
  assert(JSON.stringify(p.fetches) === '["shelf.json"]',
         "returning costs no extra fetch: " + p.fetches);
  nav.onLine = false; fire(p, "offline");
  const note = p.$("offlineNote");
  assert(!note.hidden && note.textContent.includes("sem internet")
         && note.textContent.includes("VOX instalado"),
         "offline said in PT, with the way out: " + note.textContent);
  nav.onLine = true; fire(p, "online");
  assert(note.hidden && note.textContent === "",
         "the connection back, the line gone");
  p.$("continueClear").click(); await settle();
  assert(!returning(p) && p.$("continueWrap").hidden,
         "history cleared: the full showcase returns");
}
// English, opened already offline: the line is up before any tap.
{
  const p = await loadSite({ public: true, lang: "en",
    navigator: { onLine: false }, storage: stored(place) });
  assert(returning(p) && !p.$("offlineNote").hidden
         && p.$("offlineNote").textContent.includes("offline"),
         "EN offline at open: " + p.$("offlineNote").textContent);
}
// Installed (loopback): unchanged. Its own compact hero, never the
// site's class, and no "needs internet" where the audio is local.
{
  const p = await loadSite({ api, navigator: { onLine: false },
                             storage: stored(place) });
  assert(p.$("page").classList.contains("installed") && !returning(p),
         "installed keeps its own hero, no second class");
  assert(p.$("offlineNote").hidden,
         "local audio plays offline: no false warning");
}
console.log("PASS returning_hero", checks);
