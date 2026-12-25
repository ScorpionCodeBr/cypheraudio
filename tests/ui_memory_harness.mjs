// Behaviour harness for the person's memory in the app (cycle 52):
// places that survive a neighbouring launcher port, migration from
// browser storage, a deletion a stale copy cannot resurrect, the
// public site and a silent backend keeping browser storage, and a
// Continue row whose saved chapter is not here. Runs the real
// site/app.js in a fresh VM context against a stub DOM (emulation,
// labelled -- no real browser); the memory route is the REAL local
// backend the Python test started, on two real ports, never a stub
// that could agree with itself. A fresh context with empty storage
// is the other origin: reproduced first in a real browser, same
// profile, where the second port read null.
// Usage: node tests/ui_memory_harness.mjs <scenario> [baseA] [baseB]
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
  const intervals = [];
  const window = {
    location: { hostname: options.public ? "scorpioncodebr.github.io" : "127.0.0.1", protocol: options.public ? "https:" : "http:", hash: "",
                href: "http://127.0.0.1:8765/site/" },
    history: { replaceState: () => {} },
    listeners: {},
    addEventListener: (e, f) => { (window.listeners[e] ||= []).push(f); },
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
  return { byId, audio, intervals, document, xhrs, window, ctx,
           $: (id) => document.getElementById(id),
           buttons: (attr) => document.querySelectorAll("[" + attr + "]") };
}

const reply = (ok, data) => Promise.resolve(
  { ok, status: ok ? 200 : 400, json: () => Promise.resolve(data) });
const work = (id, extra) => ({
  work_id: id, title: "Obra " + id, author: "Autora " + id,
  trust: "new", local: false, pinned: false, chapter_count: 1,
  total_size_bytes: 1024 * 1024, license: "CC0", curator_name: "",
  ...extra });
const scenario = process.argv[2];
let note = "";
/* Noon today minus whole calendar days: "today" is today at any
   hour the test runs, and a day of skew is the allowance kept. */
const daysAgo = (n) => {
  const d = new Date(); d.setHours(12, 0, 0, 0); d.setDate(d.getDate() - n);
  return d;
};
const seen = (n) => Math.floor(daysAgo(n) / 1000);
const apiOf = (status) => (url) => {
  if (url === "/api/rede/status") {
    return reply(true, JSON.parse(JSON.stringify(status)));
  }
  throw new Error("unexpected api " + url);
};
const empty = { enabled: true, peers_online: 1, last_error: "",
                downloads: {}, works: [], curators: [], blocked_works: [] };
const order = (html, titles) => titles.map((t) => html.indexOf(t));
const ascending = (xs) => xs.every((x, i) => x >= 0 && (!i || xs[i - 1] < x));
const type = (page, id, text) => {
  const f = page.$(id); f.value = text; f.fire("input", { target: f });
};
const places = (ages) => Object.fromEntries(ages.map((age, i) =>
  [shelf[i].sha256, { pos: 60 + i, dur: 300,
                      at: age === null ? 0 : daysAgo(age).getTime() }]));


const baseA = process.argv[3], baseB = process.argv[4];
const rows = (page) => page.$("continueList").children
  .filter((c) => c.className === "continue-row");
const html = (page) => page.$("continueList").allHtml();
async function until(fn, what) {
  for (let i = 0; i < 100; i++) {
    if (fn()) return;
    await new Promise((r) => setTimeout(r, 20));
  }
  assert(false, "timed out: " + what);
}
/* The real memory route on a real port; only the network status is
   a stub, because no live network exists to answer it. */
const realApi = (base, status, calls) => (url, init) => {
  if (url === "/api/rede/status") {
    return reply(true, JSON.parse(JSON.stringify(status || empty)));
  }
  if (url === "/api/rede/memoria") {
    if (calls) calls.push({ method: (init && init.method) || "GET",
      body: init && init.body ? JSON.parse(init.body) : null,
      keepalive: !!(init && init.keepalive) });
    return fetch(base + url, init);
  }
  throw new Error("unexpected api " + url);
};
const getMemory = async (base) => (await fetch(base + "/api/rede/memoria",
  { headers: { "X-VOX": "1" } })).json();
const key0 = shelf[0].sha256;
const metadata = (page) => { page.audio.duration = 600;
  page.audio.readyState = 4; page.audio.fire("loadedmetadata"); };
const place0 = (pos, at) => ({ [key0]: { pos, dur: 600, at } });

if (scenario === "ports") {
  const at = Date.now() - 7 * 86400000;
  const calls = [];
  // Port A, a week of browser-only memory: it migrates by itself.
  const a = await loadSite({ api: realApi(baseA, empty, calls),
    storage: { "vox:shelf-resume:v1": place0(123, at) } });
  await until(() => calls.some((c) => c.body && c.body.merge), "migration");
  await settle();
  assert(rows(a).length === 1 && html(a).includes("2:03"),
    "the place is on screen after migrating: " + html(a));
  let memory = await getMemory(baseA);
  assert(memory.places[key0] && memory.places[key0].pos === 123,
    "and in the app, exact: " + JSON.stringify(memory));
  // Port B: a different origin, empty browser storage -- the exact
  // morning the memory used to look lost.
  const callsB = [];
  const b = await loadSite({ api: realApi(baseB, empty, callsB) });
  await until(() => rows(b).length === 1, "same memory, other port");
  assert(html(b).includes("2:03"), "same place, other port: " + html(b));
  // Taken out on port B and closed at once: the closing flush
  // carries it, keepalive and all.
  rows(b)[0].children[1].click(); /* Tirar da lista */
  assert(rows(b).length === 0, "gone from the list");
  b.window.listeners.pagehide.forEach((f) => f());
  await until(() => true, "flush");
  for (let i = 0; i < 50; i++) {
    memory = await getMemory(baseB);
    if (!memory.places[key0]) break;
    await new Promise((r) => setTimeout(r, 20));
  }
  assert(!memory.places[key0] && memory.gone[key0],
    "the deletion and its tombstone reached the app");
  assert(callsB.some((c) => c.keepalive && c.body && c.body.delete),
    "sent as the app closed, keepalive: " + JSON.stringify(callsB));
  // Port A again, its browser copy still holding the old place:
  // the stale copy cannot resurrect what the person took out.
  const again = await loadSite({ api: realApi(baseA, empty, []),
    storage: { "vox:shelf-resume:v1": place0(123, at) } });
  await settle(); await settle();
  assert(rows(again).length === 0,
    "no resurrection from a stale origin: " + html(again));
  memory = await getMemory(baseA);
  assert(!memory.places[key0], "and the app still says gone");
} else if (scenario === "listening") {
  // Listening writes the changed place only, on pause at once.
  const calls = [];
  const page = await loadSite({ api: realApi(baseA, empty, calls),
    storage: { "vox:shelf-resume:v1":
      { ...place0(60, Date.now() - 1000),
        [shelf[1].sha256]: { pos: 70, dur: 600, at: Date.now() - 2000 } } } });
  await until(() => rows(page).length === 2, "two places");
  await settle();
  calls.length = 0;
  rows(page)[0].children[0].click(); /* resume the first */
  metadata(page);
  page.audio.currentTime = 180;
  page.audio.fire("timeupdate"); /* a playing save: held, not written
     (checked synchronously: a loaded VM cannot stretch this) */
  assert(!calls.some((c) => c.body && c.body.set),
    "no disk write per playing save: " + JSON.stringify(calls));
  page.audio.currentTime = 200;
  page.audio.duration = 600;
  page.audio.pause();
  await until(() => calls.some((c) => c.body && c.body.set), "pause flush");
  const sent = calls.filter((c) => c.body && c.body.set);
  assert(sent.length === 1
    && Object.keys(sent[0].body.set).length === 1
    && sent[0].body.set[key0].pos === 200,
    "one changed place, not the whole memory: " + JSON.stringify(sent));
  const memory = await getMemory(baseA);
  assert(memory.places[key0].pos === 200
    && memory.places[shelf[1].sha256].pos === 70, "both kept, exact");
} else if (scenario === "static_and_silent") {
  const at = Date.now() - 1000;
  // The public site never even asks, and browser storage is whole.
  let asked = 0;
  const pub = await loadSite({ public: true,
    api: () => { asked++; throw new Error("the site asked"); },
    storage: { "vox:shelf-resume:v1": place0(123, at) } });
  await settle();
  assert(asked === 0, "the public site probes for no app");
  assert(rows(pub).length === 1 && html(pub).includes("2:03"),
    "browser storage, as before");
  // An app whose memory route is silent (older, or down): the
  // session keeps browser storage, the player works, a pause
  // still saves where it can.
  const page = await loadSite({ api: apiOf(empty),
    storage: { "vox:shelf-resume:v1": place0(123, at) } });
  await settle();
  assert(rows(page).length === 1, "no place erased by silence");
  rows(page)[0].children[0].click();
  metadata(page);
  page.audio.currentTime = 222;
  page.audio.duration = 600;
  page.audio.pause();
  await settle();
  const kept = JSON.parse(page.ctx.localStorage.getItem("vox:shelf-resume:v1"));
  assert(kept[key0].pos === 222,
    "the fallback saved the new place: " + JSON.stringify(kept));
} else if (scenario === "held") {
  // H3: chapter 12 saved, only 1-2 here. The row says so, the tap
  // plays what is here, and no pause overwrites chapter 12 -- until
  // the person chooses a chapter themselves.
  const id = "a".repeat(64);
  const status = { ...empty, works: [work(id, {
    title: "Livro Longo", author: "Autora", chapter_count: 40,
    playable_chapters: [0, 1], local: false })] };
  const entry = { pos: 300, dur: 600, at: Date.now() - 7 * 86400000,
    chapter: 11, chapters: 40, title: "Livro Longo", author: "Autora" };
  const page = await loadSite({ api: realApi(baseA, status, []),
    storage: { "vox:shelf-resume:v1": { ["net:" + id]: entry } } });
  await until(() => rows(page).length === 1, "the row");
  await settle();
  assert(html(page).includes("capítulo 12 de 40")
    && html(page).includes("ainda não está neste aparelho")
    && html(page).includes("o seu lugar fica guardado"),
    "the row tells the truth: " + html(page));
  rows(page)[0].children[0].click();
  await settle();
  assert(page.audio.src.endsWith("/0"),
    "what is here plays: " + page.audio.src);
  page.audio.currentTime = 120;
  page.audio.duration = 600;
  page.audio.pause();
  await settle(); await settle();
  let memory = await getMemory(baseA);
  assert(memory.places["net:" + id].chapter === 11
    && memory.places["net:" + id].pos === 300,
    "chapter 12 survives the substitute's pause: "
      + JSON.stringify(memory.places));
  // Choosing the next chapter by hand is a new place, honestly.
  page.$("nextBtn").click();
  await settle();
  page.audio.currentTime = 90;
  page.audio.duration = 600;
  page.audio.pause();
  await settle(); await settle();
  memory = await getMemory(baseA);
  assert(memory.places["net:" + id].chapter === 1
    && memory.places["net:" + id].pos === 90,
    "a hand-chosen chapter moves the place: "
      + JSON.stringify(memory.places));
} else {
  console.error("unknown scenario " + scenario);
  process.exit(2);
}
console.log("PASS " + scenario + " " + checks + (note ? " " + note : ""));
