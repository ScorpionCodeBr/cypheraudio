// Behaviour harness for the place waiting in the player on opening
// (cycle 58, hidden client H1-57): reopening used to show an empty
// player, and play with nothing chosen started shelf track zero, not
// where the person was. The newest valid place -- shelf track, or a
// network work really here in the installed app -- now sits in the
// player paused, named, at its second, with NO audio source at all
// until a tap (the element preloads metadata, so a source would
// spend a prepaid plan unasked); one tap resumes there. A shared
// link always wins, nothing saved is yesterday exactly, and orphan,
// corrupt, future or nearly finished places resurrect nothing.
// Runs the real site/app.js in a fresh VM against the stub DOM cloned
// from ui_data_guard_harness.mjs. Emulation, labelled: no real
// browser, phone, connection or audio bytes; srcWrites and the fetch
// log are what a browser would have asked for, and metadata is fired
// by hand. Usage: node tests/ui_opening_place_harness.mjs <scenario>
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
  if (options.canPlayType) audio.canPlayType = options.canPlayType;
  audio.paused = true; audio.readyState = 0; audio.duration = NaN;
  audio.currentTime = 0; audio.playbackRate = 1;
  let src = "";
  audio.srcWrites = 0;  // every write is a file the browser would fetch
  Object.defineProperty(audio, "src", {
    get: () => src,
    set: (v) => { src = v; audio.srcWrites++; audio.currentTime = 0; audio.readyState = 0; audio.duration = NaN; },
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
    location: { hostname: options.file ? "" : options.public ? "scorpioncodebr.github.io" : "127.0.0.1", protocol: options.file ? "file:" : options.public ? "https:" : "http:", hash: options.hash || "",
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
  const clock = { now: 0 };
  const ctx = {
    document, window, navigator: options.navigator || {}, console,
    performance: { now: () => clock.now },
    MediaMetadata: class { constructor(fields) { Object.assign(this, fields); } },
    localStorage: (() => { const s = makeStorage();
      if (options.lang) s.setItem("vox:site-lang", options.lang);
      for (const [k, v] of Object.entries(options.storage || {})) {
        s.setItem(k, typeof v === "string" ? v : JSON.stringify(v));
      }
      return s; })(),
    setTimeout, clearTimeout,
    XMLHttpRequest: FakeXhr,
    fetch: (url, init) => {
      const u = String(url); (options.fetches ||= []).push(u);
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
  return { byId, audio, intervals, document, xhrs, window, clock,
           storage: ctx.localStorage,
           $: (id) => document.getElementById(id),
           buttons: (attr) => document.querySelectorAll("[" + attr + "]") };
}


const scenario = process.argv[2];
const RESUME = "vox:shelf-resume:v1";
const realTracks = Array.isArray(shelf) ? shelf : shelf.tracks;
const base = JSON.parse(JSON.stringify(realTracks[0]));
for (const k of Object.keys(base)) if (k.startsWith("light_")) delete base[k];
const track = (letter, over) => Object.assign(JSON.parse(JSON.stringify(base)), {
  id: "faixa-" + letter, composer: "Ana Teste", performer: "",
  performer_en: "", notes_pt: "", notes_en: "", source_page: "",
  format: "ogg-vorbis", duration_seconds: 600, chapters: [],
  title_pt: "Faixa " + letter.toUpperCase(),
  title_en: "Track " + letter.toUpperCase(),
  file: "audio/faixa-" + letter + ".ogg", bytes: 10485760,
  sha256: letter.repeat(64),
  light_file: "audio-light/faixa-" + letter + ".ogg",
  light_bytes: 1572864, light_sha256: "f".repeat(64), light_kbps: 40,
}, over);
const SHELF = [track("a"), track("b"), track("c")];
const NOW = Date.now();
const place = (pos, at, dur) => ({ pos, dur: dur || 600, at });
const stored = (page) => JSON.parse(page.storage.getItem(RESUME) || "{}");
const api404 = () => Promise.resolve({ ok: false, status: 404,
  json: () => Promise.resolve({}) });
function metadata(page, dur) {
  page.audio.duration = dur || 600; page.audio.readyState = 1;
  page.audio.fire("loadedmetadata");
}
function playCard(page, index) {
  const el = page.$("shelfSearch");
  el.value = "Faixa"; el.fire("input", { target: el });
  page.buttons("data-play")
    .find((b) => b.getAttribute("data-play") === String(index)).click();
}
const open = (options) => loadSite({ public: true, shelf: SHELF,
  fetches: [], ...options });
const BOOK = "d".repeat(64);
const work = (id, extra) => ({
  work_id: id, title: "Livro Longo", author: "Autora Teste",
  trust: "own", local: true, pinned: false, chapter_count: 12,
  playable_chapters: Array.from({ length: 12 }, (_, i) => i),
  chapter_durations: Array(12).fill(600),
  total_size_bytes: 1024 * 1024, license: "CC0", curator_name: "",
  ...extra });
const statusOf = (works) => ({ enabled: true, peers_online: 0,
  last_error: "", downloads: {}, works, curators: [],
  blocked_works: [] });
const apiOf = (works) => (url) => url === "/api/rede/status"
  ? Promise.resolve({ ok: true, status: 200,
      json: () => Promise.resolve(JSON.parse(JSON.stringify(statusOf(works)))) })
  : api404();
const bookPlace = (at, over) => ({ pos: 240, dur: 600, at, chapter: 11,
  chapters: 12, title: "Livro Longo", author: "Autora Teste", ...over });

if (scenario === "shelf_place_waits_paused") {
  const fetches = [];
  const page = await open({ fetches, storage: { [RESUME]: {
    ["a".repeat(64)]: place(100, NOW - 86400000),
    ["b".repeat(64)]: place(300, NOW - 3600000),
    ["c".repeat(64)]: place(200, NOW - 7200000) } } });
  assert(page.$("nowTitle").textContent === "Faixa B"
         && page.$("nowSub").textContent.includes("Ana Teste"),
         "the newest place, named: " + page.$("nowTitle").textContent);
  assert(page.audio.paused && page.audio.src === ""
         && page.audio.srcWrites === 0,
         "paused with no source at all: preload spends nothing");
  assert(JSON.stringify(fetches) === JSON.stringify(["shelf.json"]),
         "the list was the only fetch: " + fetches);
  assert(page.$("curTime").textContent === "5:00"
         && page.$("totTime").textContent === "10:00"
         && page.$("seek").value === "500"
         && page.$("seek").getAttribute("aria-valuetext") === "5:00 / 10:00",
         "its second, visible and spoken, before any byte");
  assert(!page.$("player").classList.contains("is-empty")
         && !page.$("nextBtn").disabled && !page.$("seek").disabled,
         "a whole player, not the slim invitation");
  assert(page.$("continueList").children.length === 3,
         "Continue keeps every row, this one included");
  // Closing again unplayed keeps the place exactly.
  (page.window.listeners.pagehide || []).forEach((f) => f());
  assert(stored(page)["b".repeat(64)].pos === 300
         && stored(page)["b".repeat(64)].at === NOW - 3600000,
         "an unplayed opening rewrites nothing");
  page.$("langEn").click(); await settle();
  assert(page.$("nowTitle").textContent === "Track B"
         && page.$("curTime").textContent === "5:00"
         && page.audio.srcWrites === 0,
         "a language switch keeps the waiting place, still byte-free");
  page.$("langPt").click(); await settle();
  page.$("playBtn").click(); await settle();
  assert(page.audio.src === "audio/faixa-b.ogg"
         && page.audio.srcWrites === 1 && !page.audio.paused,
         "one tap asks for exactly that file: " + page.audio.src);
  metadata(page);
  assert(page.audio.currentTime === 300,
         "and lands on the saved second: " + page.audio.currentTime);
  page.audio.currentTime = 320; page.audio.pause();
  assert(stored(page)["b".repeat(64)].pos === 320,
         "listening on saves the new place as always");
  // English, and the card of the waiting track itself.
  const en = await open({ lang: "en", storage: { [RESUME]: {
    ["c".repeat(64)]: place(60, NOW) } } });
  assert(en.$("nowTitle").textContent === "Track C" && en.audio.src === "",
         "the same return in English");
  playCard(en, 2); await settle(); metadata(en);
  assert(en.audio.src === "audio/faixa-c.ogg" && en.audio.currentTime === 60,
         "its own card loads it too, never a dead play()");
} else if (scenario === "nothing_or_nothing_valid") {
  let page = await open({});
  assert(page.$("nowTitle").textContent === "Escolha o que você quer ouvir"
         && page.$("player").classList.contains("is-empty")
         && page.audio.srcWrites === 0, "nothing saved: yesterday");
  page.$("playBtn").click(); await settle(); metadata(page);
  assert(page.audio.src === "audio/faixa-a.ogg" && page.audio.currentTime === 0,
         "play with nothing still starts the shelf");
  // Orphan, corrupt, a clock years ahead, trivial, nearly finished,
  // past the end: none is a place, and nothing breaks.
  page = await open({ storage: { [RESUME]: {
    ["9".repeat(64)]: place(300, NOW),
    ["a".repeat(64)]: { pos: "meio", dur: 600, at: NOW },
    ["b".repeat(64)]: place(595, NOW),
    ["c".repeat(64)]: place(300, NOW + 3 * 86400000) } } });
  assert(page.$("nowTitle").textContent === "Escolha o que você quer ouvir"
         && page.audio.srcWrites === 0,
         "no ghost is resurrected: " + page.$("nowTitle").textContent);
  page = await open({ storage: { [RESUME]:
    "{isto nao e json" } });
  assert(page.$("player").classList.contains("is-empty"),
         "corrupt storage is no resume, never a broken player");
  // The newest nearly finished does not hide an older real place,
  // and a format this browser refuses is not the opening either.
  page = await open({ storage: { [RESUME]: {
    ["b".repeat(64)]: place(599, NOW),
    ["a".repeat(64)]: place(120, NOW - 1000) } } });
  assert(page.$("nowTitle").textContent === "Faixa A"
         && page.$("curTime").textContent === "2:00",
         "nearly finished steps aside for the real place");
  page = await open({ canPlayType: () => "", storage: { [RESUME]: {
    ["b".repeat(64)]: place(300, NOW) } } });
  assert(page.$("player").classList.contains("is-empty")
         && page.$("playerError").hidden,
         "no refusal line greets an opening nobody tapped");
  // A day of clock skew is still a clock (the standing allowance).
  page = await open({ storage: { [RESUME]: {
    ["b".repeat(64)]: place(300, NOW + 3600000) } } });
  assert(page.$("nowTitle").textContent === "Faixa B", "skew kept");
} else if (scenario === "a_shared_link_always_wins") {
  const places = { [RESUME]: { ["b".repeat(64)]: place(300, NOW) } };
  let page = await open({ hash: "#faixa=faixa-c&t=60", storage: places });
  assert(page.$("nowTitle").textContent === "Faixa C" && page.audio.paused
         && page.$("curTime").textContent === "1:00"
         && page.audio.src === "audio/faixa-c.ogg",
         "the link, exactly as before: " + page.$("nowTitle").textContent);
  (page.window.listeners.pagehide || []).forEach((f) => f());
  assert(stored(page)["b".repeat(64)].pos === 300,
         "and the saved place stays untouchable");
  page = await open({ hash: "#faixa=nao-existe", storage: places });
  assert(page.$("player").classList.contains("is-empty")
         && /não está nesta prateleira/.test(page.$("shareMsg").textContent)
         && page.audio.srcWrites === 0,
         "an unknown link says so over an empty player, no swap");
  // A link pasted into the tab after the place was already waiting.
  page = await open({ storage: places });
  assert(page.$("nowTitle").textContent === "Faixa B" && page.audio.src === "",
         "waiting first");
  page.window.location.hash = "#faixa=faixa-a&t=30";
  (page.window.listeners.hashchange || []).forEach((f) => f());
  await settle();
  assert(page.$("nowTitle").textContent === "Faixa A"
         && page.audio.src === "audio/faixa-a.ogg"
         && page.$("curTime").textContent === "0:30",
         "the pasted link takes the player");
  page.$("playBtn").click(); await settle(); metadata(page);
  assert(page.audio.currentTime === 30 && !page.audio.paused,
         "and plays its moment, not the waiting place");
  assert(stored(page)["b".repeat(64)].pos === 300, "the place survives");
} else if (scenario === "intent_before_the_tap") {
  const places = { [RESUME]: { ["b".repeat(64)]: place(300, NOW) } };
  // +30s and a dragged bar move the waiting intent, still byte-free.
  let page = await open({ storage: places });
  page.$("forwardBtn").click();
  assert(page.audio.srcWrites === 0, "skipping fetches nothing");
  page.$("playBtn").click(); await settle(); metadata(page);
  assert(page.audio.currentTime === 330, "the skip is where play lands");
  page = await open({ storage: places });
  const seek = page.$("seek"); seek.value = "250";
  seek.fire("input", { target: seek });
  seek.fire("change", { target: seek });     // release commits the drag (cycle 75)
  assert(page.audio.srcWrites === 0, "dragging fetches nothing");
  page.$("playBtn").click(); await settle(); metadata(page);
  assert(page.audio.currentTime === 150, "the drag is where play lands");
  // Quality chosen while it waits prices the tap that follows.
  page = await open({ storage: places });
  page.$("qualityLight").click(); await settle();
  assert(page.audio.srcWrites === 0 && page.audio.paused,
         "choosing light downloads neither encoding");
  page.$("playBtn").click(); await settle(); metadata(page);
  assert(page.audio.src === "audio-light/faixa-b.ogg"
         && page.audio.currentTime === 300,
         "the light file, the same second: " + page.audio.src);
  // A weak connection opens light by default, and still waits.
  page = await open({ storage: places,
    navigator: { connection: { saveData: true } } });
  assert(page.audio.srcWrites === 0, "data saver: nothing asked");
  page.$("playBtn").click(); await settle(); metadata(page);
  assert(page.audio.src === "audio-light/faixa-b.ogg", "light on the tap");
  // Choosing something else, and Continue itself, are untouched.
  page = await open({ storage: { [RESUME]: {
    ["b".repeat(64)]: place(300, NOW),
    ["a".repeat(64)]: place(120, NOW - 1000) } } });
  playCard(page, 2); await settle(); metadata(page);
  assert(page.audio.src === "audio/faixa-c.ogg" && page.audio.currentTime === 0
         && stored(page)["b".repeat(64)].pos === 300,
         "another card wins, the waiting place kept");
  page = await open({ storage: { [RESUME]: {
    ["b".repeat(64)]: place(300, NOW),
    ["a".repeat(64)]: place(120, NOW - 1000) } } });
  page.buttons("data-continue")
    .find((b) => b.getAttribute("data-continue") === "a".repeat(64)).click();
  await settle(); metadata(page);
  assert(page.audio.src === "audio/faixa-a.ogg" && page.audio.currentTime === 120,
         "a Continue row still resumes its own place");
  // Next from the waiting track walks the shelf queue from there.
  page = await open({ storage: places });
  page.$("nextBtn").click(); await settle();
  assert(page.audio.src === "audio/faixa-c.ogg" && !page.audio.paused,
         "next means next: " + page.audio.src);
} else if (scenario === "the_book_in_the_installed_app") {
  const fetches = [];
  let page = await loadSite({ shelf: SHELF, fetches, api: apiOf([work(BOOK)]),
    storage: { [RESUME]: {
      ["b".repeat(64)]: place(300, NOW - 86400000),
      ["net:" + BOOK]: bookPlace(NOW - 3600000) } } });
  assert(page.$("nowTitle").textContent === "Livro Longo"
         && /Capítulo 12 de 12/.test(page.$("nowSub").textContent),
         "the book, its chapter: " + page.$("nowSub").textContent);
  assert(page.audio.paused && page.audio.src === "" && page.audio.srcWrites === 0
         && !fetches.some((u) => u.includes("/audio/")),
         "no chapter asked for: " + fetches);
  assert(page.$("curTime").textContent === "4:00"
         && page.$("totTime").textContent === "10:00",
         "where in the chapter, before a byte");
  page.$("playBtn").click(); await settle();
  assert(page.audio.src === "/api/rede/audio/" + BOOK + "/11"
         && !page.audio.paused, "one tap, that chapter: " + page.audio.src);
  metadata(page);
  assert(page.audio.currentTime === 240, "that second");
  page.audio.currentTime = 260; page.audio.pause();
  assert(stored(page)["net:" + BOOK].pos === 260
         && stored(page)["net:" + BOOK].chapter === 11,
         "and the place moves on as always");
  // A chapter not on this device, a work gone, an older app with no
  // status at all: the shelf place waits instead, nothing pretends.
  for (const [api, why] of [
      [apiOf([work(BOOK, { playable_chapters: [0, 1], local: false })]),
       "chapter still travelling"],
      [apiOf([]), "work no longer here"],
      [api404, "no network API"]]) {
    page = await loadSite({ shelf: SHELF, fetches: [], api,
      storage: { [RESUME]: {
        ["b".repeat(64)]: place(300, NOW - 86400000),
        ["net:" + BOOK]: bookPlace(NOW) } } });
    assert(page.$("nowTitle").textContent === "Faixa B"
           && page.audio.srcWrites === 0, why + ": " + page.$("nowTitle").textContent);
  }
  // The app's own memory, arriving after the shelf (a new port: this
  // browser copy is empty), is still the opening.
  const memory = { places: { ["net:" + BOOK]: bookPlace(NOW) }, gone: {} };
  page = await loadSite({ shelf: SHELF, fetches: [],
    api: (url) => url === "/api/rede/memoria"
      ? Promise.resolve({ ok: true, status: 200,
          json: () => Promise.resolve(JSON.parse(JSON.stringify(memory))) })
      : apiOf([work(BOOK)])(url) });
  assert(page.$("nowTitle").textContent === "Livro Longo"
         && page.audio.srcWrites === 0,
         "the memory is the app's, and so is the return");
  // A chapter start is a place too (chapter 12 at 0:00).
  page = await loadSite({ shelf: SHELF, fetches: [], api: apiOf([work(BOOK)]),
    storage: { [RESUME]: { ["net:" + BOOK]: bookPlace(NOW, { pos: 0, dur: 0 }) } } });
  assert(page.$("nowTitle").textContent === "Livro Longo"
         && page.$("curTime").textContent === "0:00", "chapter start waits");
  page.$("playBtn").click(); await settle();
  assert(page.audio.src.endsWith("/11") && !page.audio.paused,
         "and plays from its start");
  // A bar dragged before the tap, no duration in the element yet.
  page = await loadSite({ shelf: SHELF, fetches: [], api: apiOf([work(BOOK)]),
    storage: { [RESUME]: { ["net:" + BOOK]: bookPlace(NOW) } } });
  const bar = page.$("seek"); bar.value = "500";
  bar.fire("input", { target: bar });
  bar.fire("change", { target: bar });       // release commits the drag (cycle 75)
  assert(page.audio.srcWrites === 0, "dragging a book fetches nothing");
  page.$("playBtn").click(); await settle(); metadata(page);
  assert(page.audio.currentTime === 300,
         "the drag lands when metadata does: " + page.audio.currentTime);
} else if (scenario === "session_timer_and_the_guarded_end") {
  const handlers = {};
  const session = { metadata: null, playbackState: "none",
    setActionHandler: (a, f) => { handlers[a] = f; },
    setPositionState: () => {} };
  let page = await open({ navigator: { mediaSession: session },
    storage: { [RESUME]: { ["b".repeat(64)]: place(300, NOW) } } });
  assert(session.metadata && session.metadata.title === "Faixa B"
         && session.playbackState === "paused",
         "the lock screen already names it, paused");
  const sleep = page.$("sleep");
  sleep.value = "15"; sleep.fire("change", { target: sleep });
  const tick = () => page.intervals.forEach((f) => f());
  page.clock.now += 600000; tick();
  assert(/faltam 15:00/.test(page.$("sleepLeft").textContent)
         && page.audio.srcWrites === 0,
         "the timer freezes over a waiting place: "
         + page.$("sleepLeft").textContent);
  handlers.play(); await settle(); metadata(page);
  assert(page.audio.src === "audio/faixa-b.ogg" && page.audio.currentTime === 300
         && session.playbackState === "playing",
         "a pocket tap resumes it too");
  page.clock.now += 60000; tick();
  assert(/14:00/.test(page.$("sleepLeft").textContent),
         "and only sound burns the timer");
  // The guarded automatic next (cycle 57) survives the new opening:
  // the resumed track ends under data saver and spends nothing.
  page = await open({ navigator: { connection: { saveData: true } },
    storage: { [RESUME]: { ["b".repeat(64)]: place(300, NOW) } } });
  page.$("playBtn").click(); await settle(); metadata(page);
  const writes = page.audio.srcWrites;
  page.audio.currentTime = 600; page.audio.paused = true;
  page.audio.fire("ended"); await settle();
  assert(page.audio.srcWrites === writes && page.audio.paused
         && /economizar dados/.test(page.$("playerError").textContent),
         "the chain still stops and says why");
  page.$("nextBtn").click(); await settle();
  assert(/faixa-c\.ogg$/.test(page.audio.src) && !page.audio.paused,
         "one tap carries on from the resumed track");
} else if (scenario === "opening_speed_and_hostile_storage") {
  // Whole opening in the harness (VM parse of app.js included, the
  // same both ways), medians printed; the bound only catches a
  // pathological opening, the numbers are the evidence.
  const timed = async (options) => {
    const runs = [];
    for (let i = 0; i < 5; i++) {
      const t0 = performance.now();
      const page = await open(options);
      runs.push(performance.now() - t0);
      if (i === 4) timed.page = page;
    }
    return runs.sort((a, b) => a - b)[2];
  };
  const empty = await timed({});
  const waiting = await timed({ storage: { [RESUME]: {
    ["b".repeat(64)]: place(300, NOW) } } });
  console.log("OPEN_MS empty=" + empty.toFixed(1)
              + " waiting=" + waiting.toFixed(1));
  assert(timed.page.$("nowTitle").textContent === "Faixa B"
         && timed.page.audio.srcWrites === 0, "ready, byte-free");
  assert(waiting < empty + 500,
         "the place costs no opening worth naming: " + waiting);
  // Hostile storage keeps its standing caps: past 256 KiB is dropped
  // unread, and a hundred orphan places scan in nothing.
  let t0 = performance.now();
  let page = await open({ storage: { [RESUME]:
    JSON.stringify(Object.fromEntries(Array.from({ length: 20000 },
      (_, i) => ["k" + i, place(300, NOW)]))) } });
  const hostile = performance.now() - t0;
  console.log("HOSTILE_MS " + hostile.toFixed(1));
  assert(page.$("player").classList.contains("is-empty")
         && page.storage.getItem(RESUME) === "{}",
         "oversized memory dropped once, as before");
  const orphans = Object.fromEntries(Array.from({ length: 100 },
    (_, i) => [String(i).padStart(64, "0"), place(300, NOW - i)]));
  orphans["b".repeat(64)] = place(300, NOW - 100000);
  t0 = performance.now();
  page = await open({ storage: { [RESUME]: orphans } });
  console.log("ORPHANS_MS " + (performance.now() - t0).toFixed(1));
  assert(page.$("nowTitle").textContent === "Faixa B",
         "a hundred orphans hide no real place");
} else {
  console.error("unknown scenario " + scenario); process.exit(2);
}
console.log("PASS " + scenario + " " + checks);
