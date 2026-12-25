// Behaviour harness for cycle 75 seek-on-release (H3-58): runs the
// real site/app.js in a fresh VM context per page load against a stub
// DOM (emulation, labelled as such -- no real browser), sharing one
// localStorage object across "reloads" exactly as a browser would.
// The page loader below is cloned from tests/shelf_resume_harness.mjs.
// Usage: node tests/seek_release_harness.mjs <scenario>
// Prints "PASS <scenario> <checks>" or exits non-zero with the failure.
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const shelf = JSON.parse(readFileSync(join(root, "site/shelf.json"), "utf8"));
const appJs = readFileSync(join(root, "site/app.js"), "utf8")
  + "\n" + readFileSync(join(root, "site/net.js"), "utf8");
const RESUME_KEY = "vox:shelf-resume:v1";
let checks = 0;
const assert = (cond, msg) => {
  checks++;
  if (!cond) { console.error("FAIL:", msg); process.exit(1); }
};

class El {
  constructor(tag = "div") {
    this.tagName = tag.toUpperCase(); this.children = [];
    this.textContent = ""; this.hidden = false; this.value = "1";
    this.attrs = {}; this.listeners = {}; this.className = ""; this.id = "";
    this.options = [];
    let html = "";
    Object.defineProperty(this, "innerHTML", {
      get: () => html,
      set: (v) => { html = v; if (v === "") this.children = []; },
    });
    const set = new Set();
    this.classList = {
      toggle: (c, on) => (on ? set.add(c) : set.delete(c)),
      add: (c) => set.add(c), contains: (c) => set.has(c),
    };
  }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return this.attrs[k]; }
  addEventListener(ev, fn) { (this.listeners[ev] ||= []).push(fn); }
  removeEventListener(ev, fn) {
    this.listeners[ev] = (this.listeners[ev] || []).filter((f) => f !== fn);
  }
  appendChild(c) { this.children.push(c); return c; }
  click() { (this.listeners.click || []).slice().forEach((f) => f({})); }
  fire(ev, arg) {
    (this.listeners[ev] || []).slice()
      .forEach((f) => f(arg || { target: this }));
  }
  allHtml() {
    return [this.innerHTML, ...this.children.map((c) => c.allHtml())].join("\n");
  }
  querySelectorAll(sel) {
    this._cache ||= {};
    const cacheKey = sel + "|" + this.allHtml().length + "|" + this.children.length;
    if (this._cache[cacheKey]) return this._cache[cacheKey];
    const attr = { "[data-play]": "data-play", "[data-chapter]": "data-chapter",
                   "[data-author]": "data-author", "[data-back]": "data-back",
                   "[data-net-listen]": "data-net-listen",
                   "[data-net-download]": "data-net-download",
                   "[data-net-pin]": "data-net-pin",
                   "[data-net-remove]": "data-net-remove",
                   "[data-net-block]": "data-net-block",
                   "[data-net-unblock]": "data-net-unblock",
                   "[data-curator]": "data-curator" }[sel];
    const out = [];
    const walk = (el) => {
      if (el !== this) {
        if (attr && el.attrs[attr] != null) out.push(el);
        if (sel === ".card" && (el.className || "").split(/\s+/).includes("card")) out.push(el);
      }
      el.children.forEach(walk);
    };
    walk(this);
    if (attr && !out.length) {
      // Buttons rendered through innerHTML: materialize them with attrs.
      const re = new RegExp(attr + '="([^"]+)"', "g");
      for (const m of this.allHtml().matchAll(re)) {
        const b = new El("button"); b.attrs[attr] = m[1]; out.push(b);
      }
    }
    this._cache[cacheKey] = out;
    return out;
  }
}

function makeStorage() {
  const data = new Map();
  return {
    getItem: (k) => (data.has(k) ? data.get(k) : null),
    setItem: (k, v) => data.set(k, String(v)),
    removeItem: (k) => data.delete(k),
    _data: data,
  };
}

/* One page load. storage: a localStorage stand-in, "throwing", or
   undefined (no localStorage global at all). */
async function loadPage(storage, clock, shelfData, netStatus, options) {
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
  const intervals = [];
  const winListeners = {};
  const document = {
    documentElement: {}, activeElement: { tagName: "BODY" }, hidden: false,
    getElementById: (id) => (byId[id] ||= new El()),
    createElement: (tag) => new El(tag),
    querySelectorAll: (sel) => {
      if (sel === ".card") return byId.shelf ? byId.shelf.querySelectorAll(".card") : [];
      if (sel.startsWith("[data-")) {
        return ["redeObras", "redeCuradores"].flatMap(
          (id) => (byId[id] ? byId[id].querySelectorAll(sel) : []));
      }
      return [];
    },
    addEventListener: (ev, fn) => { (winListeners["doc:" + ev] ||= []).push(fn); },
  };
  const base = netStatus ? "http://127.0.0.1:8765/site/"
                         : "https://example.test/cypheraudio/";
  const location = netStatus
    ? { hostname: "127.0.0.1", protocol: "http:" }
    : { hostname: "scorpioncodebr.github.io", protocol: "https:" };
  location.hash = options.hash || "";
  location.href = base + location.hash;
  const replaced = [];
  const window = {
    location,
    history: options.noHistory ? undefined : {
      replaceState: (_st, _t, url) => {
        replaced.push(String(url));
        location.href = String(url);
        location.hash = String(url).includes("#")
          ? "#" + String(url).split("#").slice(1).join("#") : "";
      },
    },
    addEventListener: (ev, fn) => { (winListeners[ev] ||= []).push(fn); },
    setInterval: (fn) => { intervals.push(fn); return intervals.length; },
    clearInterval: () => {},
    setTimeout: (fn) => 0,
  };
  const ctx = {
    document, window, navigator: options.navigator || {}, console,
    // A real Date on the fake clock (cycle 51: rows say when, so
    // calendar arithmetic runs; now() is still the clock's).
    Date: class extends Date {
      constructor(...a) { super(...(a.length ? a : [clock.now])); }
      static now() { return clock.now; }
    },
    performance: { now: () => clock.now }, /* monotonic timer, cycle 44; the fake clock only moves forward here */
    fetch: (url) => {
      if (netStatus && String(url) === "/api/rede/status") {
        return Promise.resolve({ ok: true,
          json: () => Promise.resolve(JSON.parse(JSON.stringify(netStatus))) });
      }
      if (netStatus && String(url) === "/api/rede/memoria") {
        /* Cycle 52: the installed app asks for its memory; this
           harness is the older/silent app (405), so browser storage
           stays in charge exactly as these scenarios pin. On the
           public page the assert below still forbids the ask. */
        return Promise.resolve({ ok: false, status: 405,
          json: () => Promise.resolve({}) });
      }
      assert(String(url) === "shelf.json", "no fetch beyond shelf.json, got " + url);
      return Promise.resolve({ ok: true, json: () => Promise.resolve(shelfData || shelf) });
    },
  };
  if (storage === "throwing") {
    ctx.localStorage = {
      getItem: () => { throw new Error("blocked"); },
      setItem: () => { throw new Error("full"); },
    };
  } else if (storage) ctx.localStorage = storage;
  vm.createContext(ctx);
  vm.runInContext(appJs, ctx, { filename: "site/app.js" });
  await new Promise((r) => setTimeout(r, 30));
  return { byId, audio, intervals, winListeners, document, location, replaced,
           $: (id) => document.getElementById(id) };
}

const keyOf = (t) => t.sha256 || t.id || t.file;
function stored(storage) {
  const raw = storage.getItem(RESUME_KEY);
  return raw ? JSON.parse(raw) : {};
}
/* Play shelf track i the way a person does: open the author, tap the
   card's listen button, then metadata arrives. */
function playFromCard(page, i, chapter) {
  const t = shelf[i];
  const authorBtn = page.$("shelf").querySelectorAll("[data-author]")
    .find((b) => b.getAttribute("data-author") === t.composer);
  if (authorBtn) authorBtn.click();
  if (chapter != null) {
    const btns = page.$("shelf").querySelectorAll("[data-chapter]");
    const b = btns.find((x) => x.getAttribute("data-chapter") === i + ":" + chapter);
    assert(b, "chapter button " + i + ":" + chapter);
    b.click();
  } else {
    const b = page.$("shelf").querySelectorAll("[data-play]")
      .find((x) => x.getAttribute("data-play") === String(i));
    assert(b, "play button for track " + i);
    b.click();
  }
  page.audio.duration = t.duration_seconds;
  page.audio.readyState = 1;
  page.audio.fire("loadedmetadata");
}
function continueRows(page) { return page.$("continueList").children; }


const NET_WORK = "a".repeat(64);
function netFixture(over) {
  return Object.assign({
    enabled: false, peers_online: 0, downloads: {}, blocked_works: [],
    works: [{ work_id: NET_WORK, title: "Dom Casmurro (áudio)",
      author: "Machado de Assis", trust: "followed", local: true,
      chapter_count: 3, total_size_bytes: 9000000,
      license: "Public domain", curator_name: "Curadora", pinned: false }],
    curators: [
      { public_key: "b".repeat(64), name: "Curadora", trust: "followed", works: 1 },
      { public_key: "c".repeat(64), name: "Barulhento", trust: "blocked", works: 4 },
    ],
  }, over || {});
}
function metadata(page, dur) {
  page.audio.duration = dur; page.audio.readyState = 1;
  page.audio.fire("loadedmetadata");
}


const scenario = process.argv[2];
const clock = { now: 1_700_000_000_000 };
const fmtH = (s) => { s = Math.floor(s); const h = Math.floor(s/3600), m = Math.floor((s%3600)/60), r = s%60; return (h ? h+":"+String(m).padStart(2,"0") : m) + ":" + String(r).padStart(2,"0"); };

if (scenario === "seek_release") {
  const storage = makeStorage();
  storage.setItem(RESUME_KEY, JSON.stringify({
    [keyOf(shelf[0])]: { pos: 90, dur: shelf[0].duration_seconds, at: clock.now },
  }));
  const page = await loadPage(storage, clock, null, null,
    { hash: "#faixa=" + shelf[0].id + "&t=30" });
  const dur = shelf[0].duration_seconds;
  metadata(page, dur);
  assert(page.audio.currentTime === 30, "link moment loaded, got " + page.audio.currentTime);
  const seek = page.$("seek");
  seek.value = "500";
  seek.fire("input", { target: seek });
  assert(page.audio.currentTime === 30,
    "(a) input does not move the audio, got " + page.audio.currentTime);
  assert(page.$("curTime").textContent === fmtH(dur / 2),
    "(b) preview clock shows the dragged place, got " + page.$("curTime").textContent);
  assert((seek.getAttribute("aria-valuetext") || "").includes(fmtH(dur / 2)),
    "(b) preview aria shows the dragged place, got " + seek.getAttribute("aria-valuetext"));
  (page.winListeners.pagehide || []).forEach((f) => f());
  assert(stored(storage)[keyOf(shelf[0])].pos === 90,
    "(a) input neither records a place nor clears the link hold, stored "
    + JSON.stringify(stored(storage)));
  /* timeupdate during the preview must not fight the finger. */
  page.audio.currentTime = 10;
  page.audio.fire("timeupdate");
  assert(seek.value === "500",
    "(d) timeupdate during preview does not move the bar, got " + seek.value);
  assert(page.$("curTime").textContent === fmtH(dur / 2),
    "(d) timeupdate during preview does not move the clock, got "
    + page.$("curTime").textContent);
  page.audio.currentTime = 30;
  seek.fire("change", { target: seek });
  assert(Math.abs(page.audio.currentTime - dur / 2) < 1,
    "(c) change commits exactly to the fraction, got " + page.audio.currentTime);
  /* After the commit, timeupdate owns the bar again. */
  page.audio.currentTime = 20;
  page.audio.fire("timeupdate");
  assert(seek.value === String(Math.round((20 / dur) * 1000)),
    "(e) timeupdate moves the bar again after change, got " + seek.value);
  assert(page.$("curTime").textContent === fmtH(20),
    "(e) timeupdate moves the clock again after change, got "
    + page.$("curTime").textContent);
} else if (scenario === "seek_release_no_duration") {
  const storage = makeStorage();
  const page = await loadPage(storage, clock, null, netFixture());
  page.document.querySelectorAll("[data-net-listen]")[0].click();
  const seek = page.$("seek");
  seek.value = "250";
  seek.fire("input", { target: seek });
  assert(seek.getAttribute("aria-valuetext") === "25%",
    "no duration: preview says the fraction, got " + seek.getAttribute("aria-valuetext"));
  assert(page.audio.currentTime === 0,
    "no duration: input does not move the audio, got " + page.audio.currentTime);
  seek.fire("change", { target: seek });
  assert(page.audio.currentTime === 0,
    "no duration: change waits for metadata, got " + page.audio.currentTime);
  metadata(page, 600);
  assert(Math.abs(page.audio.currentTime - 150) < 1,
    "no duration: pending fraction lands on metadata, got " + page.audio.currentTime);
} else {
  console.error("unknown scenario: " + scenario);
  process.exit(2);
}
console.log("PASS " + scenario + " " + checks);
