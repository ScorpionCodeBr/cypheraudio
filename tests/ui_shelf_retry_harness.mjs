// Behaviour harness for the cheap phone's first visit (cycle 55,
// hidden clients H4+H6): a failed shelf list is retried alone, never
// by reloading the page, and the list is bounded before it is
// believed. Runs the real site/app.js in a fresh VM against a stub
// DOM cloned from ui_skip_player_harness.mjs, with shelf.json
// answers the scenario controls. Emulation, labelled: no real
// browser, phone or network here.
// Usage: node tests/ui_shelf_retry_harness.mjs <scenario>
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
  return { byId, audio, intervals, document, xhrs, window,
           storage: ctx.localStorage,
           $: (id) => document.getElementById(id),
           buttons: (attr) => document.querySelectorAll("[" + attr + "]") };
}



const scenario = process.argv[2];
const okShelf = (data) => Promise.resolve(
  { ok: true, status: 200, json: () => Promise.resolve(data) });
const realTracks = Array.isArray(shelf) ? shelf : shelf.tracks;

if (scenario === "retry_only_the_list_pt_en") {
  let calls = 0, failing = true;
  const page = await loadSite({ public: true, shelfFetch: () => {
    calls++;
    return failing ? Promise.reject(new TypeError("offline"))
                   : okShelf(shelf);
  } });
  assert(calls === 1, "one list fetch on arrival");
  assert(!page.$("shelfError").hidden &&
         /só a lista/.test(page.$("shelfError").textContent),
         "the error says only the list is fetched again: " +
         page.$("shelfError").textContent);
  assert(!page.$("shelfRetry").hidden &&
         page.$("shelfRetry").textContent === "Tentar de novo",
         "a Portuguese retry door is up");
  // Still failing: one more list fetch, nothing else, door stays.
  page.$("shelfRetry").fire("click"); await settle();
  assert(calls === 2 && !page.$("shelfRetry").hidden,
         "a failed retry fetched the list once and kept the door");
  // Language follows the person, door included.
  page.$("langEn").fire("click"); await settle();
  assert(page.$("shelfRetry").textContent === "Try again" &&
         /only the track list/.test(page.$("shelfError").textContent),
         "the door speaks English too");
  page.$("langPt").fire("click"); await settle();
  failing = false;
  page.$("shelfRetry").fire("click"); await settle();
  assert(calls === 3, "success took exactly one more list fetch");
  assert(page.$("shelfError").hidden && page.$("shelfRetry").hidden,
         "error and door leave once the list arrives");
  assert(page.$("shelf").innerHTML.includes(realTracks[0].composer) ||
         page.$("shelfCount").textContent.includes(String(realTracks.length)),
         "the real shelf rendered after the retry");
} else if (scenario === "bounded_list") {
  const good = JSON.parse(JSON.stringify(realTracks[0]));
  const hostile = [good,
    { ...good, id: "scheme", file: "https://elsewhere.example/x.ogg" },
    { ...good, id: "host", file: "//elsewhere.example/x.ogg" },
    { ...good, id: "escape", file: "audio/../../secret.ogg" },
    { ...good, id: "js", file: "javascript:alert(1)" },
    "not a track", null,
    { ...good, id: "huge", title_pt: "T".repeat(100000),
      chapters: Array.from({length: 5000},
        () => ({ title_pt: "C".repeat(5000), start_seconds: 0 })) }];
  for (let i = 0; i < 5000; i++) {
    hostile.push({ ...good, id: "filler-" + i });
  }
  const page = await loadSite({ public: true,
    shelfFetch: () => okShelf(hostile) });
  const html = page.$("shelf").innerHTML;
  assert(!html.includes("elsewhere.example") &&
         !html.includes("secret.ogg") && !html.includes("javascript:"),
         "no scheme, host or step outside reaches the page");
  assert(!html.includes("T".repeat(2001)),
         "a 100k title is cut at the declared bound");
  const count = page.$("shelfCount").textContent;
  assert(!/500[0-9]|499[0-9]/.test(count),
         "the list is capped well under the hostile 5008: " + count);
} else if (scenario === "real_shelf_unchanged") {
  const page = await loadSite({ public: true });
  assert(page.$("shelfCount").textContent.includes(String(realTracks.length)),
         "every real track survives the bounds: " +
         page.$("shelfCount").textContent);
  assert(page.$("shelfError").hidden && page.$("shelfRetry").hidden,
         "no error door on a good arrival");
} else {
  console.error("unknown scenario " + scenario); process.exit(2);
}
console.log("PASS " + scenario + " " + checks);
