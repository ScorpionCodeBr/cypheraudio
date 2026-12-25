// Behaviour harness for the stalled player's light door (cycle 82):
// twelve seconds of unbroken waiting on the original file offer the
// light version beside the stalled words, and one tap swaps the file
// at the same second. Already light, no light version, or the
// installed app: no door. Runs the real site/app.js in a fresh VM
// against a stub DOM, with a fake timer registry so the 350 ms grace
// and the 12 s stall clock are fired by hand, never waited out.
// Emulation, labelled: no real browser, phone, connection or audio
// bytes here.
// Usage: node tests/ui_stall_light_harness.mjs <scenario>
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
  click() { if (this.disabled) return;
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
        el._sections = true;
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
  // Fake timer registry: the stall clock is fired by hand.
  const timers = new Map(); let nextTimer = 1;
  const fakeSetTimeout = (fn, ms) => {
    const id = nextTimer++; timers.set(id, { fn, ms: ms || 0 }); return id;
  };
  const fakeClearTimeout = (id) => { timers.delete(id); };
  const fireMs = (ms) => {
    const due = [...timers.entries()].filter(([, t]) => t.ms === ms);
    due.forEach(([id]) => timers.delete(id));
    due.forEach(([, t]) => t.fn());
  };
  const window = {
    location: { hostname: options.public ? "scorpioncodebr.github.io" : "127.0.0.1", protocol: options.public ? "https:" : "http:", hash: options.hash || "",
                href: "http://127.0.0.1:8765/site/" },
    history: { replaceState: () => {} },
    listeners: {},
    addEventListener: (ev, fn) => { (window.listeners[ev] ||= []).push(fn); },
    confirm: (words) => { window.confirms.push(words);
                           return options.confirm !== false; },
    confirms: [],
    setInterval: (fn) => { intervals.push(fn); return intervals.length; },
    clearInterval: () => {},
    setTimeout: fakeSetTimeout, clearTimeout: fakeClearTimeout,
    scrollY: 0, scrolls: [],
  };
  window.scrollTo = (o) => window.scrolls.push(o);
  El.doc = document;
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
    document, window, navigator: options.navigator || {}, console,
    localStorage: (() => { const s = makeStorage();
      if (options.lang) s.setItem("vox:site-lang", options.lang);
      for (const [k, v] of Object.entries(options.storage || {})) {
        s.setItem(k, typeof v === "string" ? v : JSON.stringify(v));
      }
      return s; })(),
    setTimeout: fakeSetTimeout, clearTimeout: fakeClearTimeout,
    XMLHttpRequest: FakeXhr,
    fetch: (url, init) => {
      const u = String(url);
      if (u === "shelf.json") {
        if (options.shelfFetch) return options.shelfFetch();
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
  return { byId, audio, intervals, document, xhrs, window, fireMs, timers,
           storage: ctx.localStorage,
           $: (id) => document.getElementById(id),
           buttons: (attr) => document.querySelectorAll("[" + attr + "]") };
}

const scenario = process.argv[2];
const KEY = "vox:shelf-quality:v1";
const realTracks = Array.isArray(shelf) ? shelf : shelf.tracks;
const base = JSON.parse(JSON.stringify(realTracks[0]));
for (const k of Object.keys(base)) if (k.startsWith("light_")) delete base[k];
const track = (over) => Object.assign(JSON.parse(JSON.stringify(base)), {
  composer: "Ana Teste", performer: "", performer_en: "",
  notes_pt: "", notes_en: "", source_page: "", format: "ogg-vorbis",
  duration_seconds: 600, chapters: [],
}, over);
const COM = track({
  id: "com-leve", title_pt: "Faixa Com Leve", title_en: "Track With Light",
  file: "audio/com-leve.ogg", bytes: 10485760, sha256: "a".repeat(64),
  light_file: "audio-light/com-leve.ogg", light_bytes: 1572864,
  light_sha256: "b".repeat(64), light_kbps: 40,
});
const SEM = track({
  id: "sem-leve", title_pt: "Faixa Sem Leve", title_en: "Track Without Light",
  file: "audio/sem-leve.ogg", bytes: 1258291, sha256: "c".repeat(64),
});
const SHELF = [COM, SEM];
function search(page, words) {
  const el = page.$("shelfSearch");
  el.value = words; el.fire("input", { target: el });
}
function playButton(page, index) {
  return page.buttons("data-play")
    .find((b) => b.getAttribute("data-play") === String(index));
}
function metadata(page, duration) {
  page.audio.duration = duration || 600;
  page.audio.readyState = 1;
  page.audio.fire("loadedmetadata");
}
async function stall(page) {
  page.audio.fire("waiting");
  page.fireMs(350);
  page.fireMs(12000);
  await settle();
}

if (scenario === "stalled_original_offers_light_and_click_swaps") {
  const page = await loadSite({ public: true, shelf: SHELF,
    navigator: { connection: { effectiveType: "4g" } } });
  search(page, "Faixa");
  playButton(page, 0).fire("click"); await settle();
  assert(page.audio.src === "audio/com-leve.ogg" && !page.audio.paused,
         "the original starts: " + page.audio.src);
  metadata(page);
  page.audio.currentTime = 42;
  page.audio.fire("waiting");
  page.fireMs(350); await settle();
  assert(!page.$("playerLoading").hidden
         && page.$("stallLightBtn").hidden,
         "a short wait offers no light door yet");
  page.fireMs(12000); await settle();
  assert(/conexão está muito lenta/.test(page.$("playerLoading").textContent),
         "the stalled words are up: " + page.$("playerLoading").textContent);
  assert(!page.$("stallLightBtn").hidden,
         "beside them, the light version is offered");
  assert(page.$("stallLightBtn").textContent
           === "Ouvir a versão leve desta faixa",
         "in plain Portuguese: " + page.$("stallLightBtn").textContent);
  page.$("stallLightBtn").click(); await settle();
  assert(page.audio.src === "audio-light/com-leve.ogg",
         "the tap swaps the file to the light version: " + page.audio.src);
  assert(page.$("stallLightBtn").hidden,
         "the door closes once it is used");
  assert(page.storage.getItem(KEY) === "light",
         "the tap is the person's quality choice, remembered as one");
  metadata(page);
  assert(page.audio.currentTime === 42,
         "at the same second: " + page.audio.currentTime);
  // Sound arriving ends the loading line and the door together.
  page.audio.fire("waiting"); page.fireMs(350); await settle();
  page.audio.fire("canplay"); await settle();
  assert(page.$("playerLoading").hidden && page.$("stallLightBtn").hidden,
         "when the loading ends, the button goes with it");
} else if (scenario === "already_light_hides") {
  const page = await loadSite({ public: true, shelf: SHELF,
    storage: { [KEY]: "light" } });
  search(page, "Faixa");
  playButton(page, 0).fire("click"); await settle();
  assert(page.audio.src === "audio-light/com-leve.ogg",
         "already hearing the light file: " + page.audio.src);
  await stall(page);
  assert(/conexão está muito lenta/.test(page.$("playerLoading").textContent),
         "the stall really happened");
  assert(page.$("stallLightBtn").hidden,
         "no door to the version already playing");
} else if (scenario === "no_light_hides") {
  const page = await loadSite({ public: true, shelf: SHELF,
    navigator: { connection: { effectiveType: "4g" } } });
  search(page, "Faixa");
  playButton(page, 1).fire("click"); await settle();
  assert(page.audio.src === "audio/sem-leve.ogg",
         "the track without a light version plays its original");
  await stall(page);
  assert(/conexão está muito lenta/.test(page.$("playerLoading").textContent),
         "the stall really happened");
  assert(page.$("stallLightBtn").hidden,
         "no light version, no door promising one");
} else if (scenario === "installed_hides") {
  const page = await loadSite({ shelf: SHELF,
    api: () => Promise.resolve({ ok: false, status: 404,
      json: () => Promise.resolve({}) }),
    navigator: { connection: { effectiveType: "2g" } } });
  search(page, "Faixa");
  playButton(page, 0).fire("click"); await settle();
  assert(page.audio.src === "audio/com-leve.ogg",
         "the installed app plays the local original");
  await stall(page);
  assert(page.$("stallLightBtn").hidden,
         "installed, no light door: the audio is already here");
} else {
  console.error("unknown scenario " + scenario); process.exit(2);
}
console.log("PASS " + scenario + " " + checks);
