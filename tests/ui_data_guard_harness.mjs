// Behaviour harness for the guarded automatic next track (cycle 57,
// hidden client H3-55): a track that ends used to start the next one
// with no gesture at all, which on a prepaid plan spends data nobody
// asked for. On the public site, under the same signals the light
// version already reads -- data saver, or a browser estimate of
// slow-2g/2g/3g, read live at the end of the track -- the player now
// stops and says why, and one tap on the existing next button (or the
// lock screen's) carries on. A manual quality choice never re-arms
// the silent chain, a good connection or no signal at all changes
// nothing, and the installed app and a file copy never hold anything:
// their audio is local. Runs the real site/app.js in a fresh VM
// against the stub DOM cloned from ui_light_version_harness.mjs, with
// three synthetic tracks, a navigator the scenario controls, a fake
// monotonic clock and a captured Media Session. Emulation, labelled:
// no real browser, phone, connection or audio bytes here, so a real
// browser's own estimate and its ended/play seeking are not proven.
// Usage: node tests/ui_data_guard_harness.mjs <scenario>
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
  return { byId, audio, intervals, document, xhrs, window, clock,
           storage: ctx.localStorage,
           $: (id) => document.getElementById(id),
           buttons: (attr) => document.querySelectorAll("[" + attr + "]") };
}

const scenario = process.argv[2];
const KEY = "vox:shelf-quality:v1";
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
const conn = (c) => ({ connection: c });
const api404 = () => Promise.resolve({ ok: false, status: 404,
  json: () => Promise.resolve({}) });
function playCard(page, index) {
  const el = page.$("shelfSearch");
  el.value = "Faixa"; el.fire("input", { target: el });
  page.buttons("data-play")
    .find((b) => b.getAttribute("data-play") === String(index)).click();
}
function metadata(page) {
  page.audio.duration = 600; page.audio.readyState = 1;
  page.audio.fire("loadedmetadata");
}
// The harder browser shape: ended with no pause event in front of it,
// so the ended handler itself must clear the place, freeze the sleep
// words and settle the player. (A pause first is exercised too.)
function endTrack(page, pauseFirst) {
  if (!isFinite(page.audio.duration)) metadata(page);
  page.audio.currentTime = 600;
  if (pauseFirst) page.audio.pause(); else page.audio.paused = true;
  page.audio.fire("ended");
}
const stored = (page) => JSON.parse(page.storage.getItem(RESUME) || "{}");
const line = (page) => page.$("playerError").textContent;
async function started(options, index) {
  const page = await loadSite({ public: true, shelf: SHELF, ...options });
  playCard(page, index || 0); await settle(); metadata(page);
  return page;
}

if (scenario === "held_save_data_and_slow") {
  // Data saver on a fast estimate, and every weak estimate: the end
  // of a track fetches nothing, says why in plain words, and the
  // existing next button carries on in one tap.
  for (const [nav, why] of [
      [conn({ saveData: true, effectiveType: "4g" }), /economizar dados/],
      [conn({ effectiveType: "slow-2g" }), /estimativa dele/],
      [conn({ effectiveType: "2g" }), /estimativa dele/],
      [conn({ effectiveType: "3g" }), /estimativa dele/]]) {
    const page = await started({ navigator: nav });
    const before = page.audio.src;
    // A real place, saved mid-track, so its clearing is proven.
    page.audio.currentTime = 300; page.audio.pause();
    assert(stored(page)["a".repeat(64)].pos === 300, "the place was saved");
    page.audio.play();
    const writes = page.audio.srcWrites;
    endTrack(page); await settle();
    assert(page.audio.src === before && page.audio.srcWrites === writes
           && page.audio.paused,
           "no next file is even asked for: " + JSON.stringify(nav)
           + " -> " + page.audio.src);
    assert(!page.$("playerError").hidden && why.test(line(page))
           && /sem você pedir/.test(line(page))
           && /“Próxima faixa”/.test(line(page)),
           "the stop names its reason and the one tap: " + line(page));
    assert(!stored(page)["a".repeat(64)],
           "finished is finished: no resume at the credits");
    assert(page.$("playBtn").getAttribute("aria-pressed") == null
           && /Tocar|Play/.test(page.$("playBtn").getAttribute("aria-label") || "")
           && !page.$("nextBtn").disabled,
           "the player is honestly paused, next within reach");
    page.$("nextBtn").click(); await settle();
    assert(/faixa-b\.ogg$/.test(page.audio.src) && !page.audio.paused,
           "one tap on next really plays the next track: " + page.audio.src);
    assert(page.$("playerError").hidden && line(page) === "",
           "and the warning is history, not a stuck banner");
  }
  // The same end with a pause event in front of it, as some browsers
  // fire it: still held, still one line, place still cleared.
  const page = await started({ navigator: conn({ saveData: true }) });
  page.audio.currentTime = 300; page.audio.pause(); page.audio.play();
  endTrack(page, true); await settle();
  assert(/faixa-a\.ogg$/.test(page.audio.src) && page.audio.paused
         && /economizar dados/.test(line(page))
         && !stored(page)["a".repeat(64)],
         "pause-then-ended holds exactly the same");
  // Leaving the page while held must not resurrect the finished place.
  (page.window.listeners.pagehide || []).forEach((f) => f());
  assert(!stored(page)["a".repeat(64)],
         "pagehide at the end saves no ghost place");
} else if (scenario === "good_or_no_signal_unchanged") {
  // No API, a fast estimate, an invented one, an empty connection, a
  // connection that throws when read: yesterday's behaviour, exactly
  // -- the next track by itself, from the beginning, no warning.
  const throwing = {};
  Object.defineProperty(throwing, "connection",
    { get: () => { throw new Error("denied"); } });
  for (const nav of [{}, conn({ effectiveType: "4g" }),
                     conn({ effectiveType: "invented" }), conn({}),
                     conn({ saveData: false, effectiveType: "4g" }),
                     throwing]) {
    const page = await started({ navigator: nav, storage: {
      [RESUME]: { ["b".repeat(64)]: { pos: 400, dur: 600, at: 1 } } } });
    endTrack(page); await settle();
    assert(page.audio.src === "audio/faixa-b.ogg" && !page.audio.paused,
           "the chain plays on with no weak signal: " + page.audio.src);
    metadata(page);
    assert(page.audio.currentTime === 0,
           "from the beginning, never the saved middle");
    assert(page.$("playerError").hidden, "and no invented warning");
  }
} else if (scenario === "manual_quality_never_rearms") {
  // The decision, exercised: choosing a file size is not consent to
  // an unattended chain. A stored Qualidade under data saver, a tap
  // on Qualidade mid-track on 3g, and the light version itself (still
  // data) all stop at the end. The signal is read live, so it can
  // also arrive -- or leave -- during the track.
  let page = await started({ navigator: conn({ saveData: true }),
    storage: { [KEY]: "quality" } });
  assert(page.audio.src === "audio/faixa-a.ogg",
         "the stored choice still picks the original");
  endTrack(page); await settle();
  assert(page.audio.src === "audio/faixa-a.ogg" && page.audio.paused
         && /economizar dados/.test(line(page)),
         "but it never re-arms the silent chain: " + line(page));

  page = await started({ navigator: conn({ effectiveType: "3g" }) });
  assert(page.audio.src === "audio-light/faixa-a.ogg", "3g starts light");
  page.audio.currentTime = 120;
  page.$("qualityHigh").click(); await settle(); metadata(page);
  assert(page.audio.src === "audio/faixa-a.ogg" && !page.audio.paused,
         "the tap swaps to the original, playing");
  endTrack(page); await settle();
  assert(page.audio.src === "audio/faixa-a.ogg" && page.audio.paused
         && /estimativa dele/.test(line(page)),
         "a mid-track quality tap is not a blank cheque either");

  page = await started({ navigator: conn({ effectiveType: "2g" }),
    storage: { [KEY]: "light" } });
  endTrack(page); await settle();
  assert(page.audio.src === "audio-light/faixa-a.ogg" && page.audio.paused,
         "light is smaller, not free: it stops too");

  const live = { effectiveType: "4g" };
  page = await started({ navigator: conn(live) });
  live.effectiveType = "3g";   // the train left the city mid-track
  endTrack(page); await settle();
  assert(/faixa-a\.ogg$/.test(page.audio.src) && page.audio.paused,
         "a signal that arrives mid-track is heard at the end");
  const better = { effectiveType: "2g", saveData: false };
  page = await started({ navigator: conn(better) });
  better.effectiveType = "4g"; // and one that leaves is not a sentence
  endTrack(page); await settle();
  assert(/faixa-b\.ogg$/.test(page.audio.src) && !page.audio.paused,
         "a recovered connection plays on, no page-load verdict");
  // And a quality tap while already held starts nothing by itself:
  // at most the same finished track's other file, still paused.
  page = await started({ navigator: conn({ saveData: true }) });
  endTrack(page); await settle();
  assert(page.audio.paused && /economizar dados/.test(line(page)), "held");
  page.$("qualityHigh").click(); await settle();
  assert(page.audio.paused && /faixa-a\.ogg$/.test(page.audio.src),
         "switching quality at a held end never autoplays the queue: "
         + page.audio.src);
  page.$("nextBtn").click(); await settle();
  assert(page.audio.src === "audio/faixa-b.ogg" && !page.audio.paused,
         "the next tap still works, in the quality just chosen");
} else if (scenario === "local_never_held") {
  // Installed (loopback) and a file copy: the audio is already on
  // this device, so data saver and 2g together hold nothing.
  for (const where of [{ public: false }, { public: false, file: true }]) {
    const page = await loadSite({ ...where, shelf: SHELF, api: api404,
      navigator: conn({ saveData: true, effectiveType: "2g" }) });
    playCard(page, 0); await settle(); metadata(page);
    endTrack(page); await settle();
    assert(page.audio.src === "audio/faixa-b.ogg" && !page.audio.paused
           && page.$("playerError").hidden,
           "local bytes cost no internet: " + JSON.stringify(where)
           + " -> " + page.audio.src);
  }
} else if (scenario === "held_keeps_timer_session_queue") {
  const handlers = {};
  const session = { metadata: null, playbackState: "none",
    setActionHandler: (a, f) => { handlers[a] = f; },
    setPositionState: () => {} };
  const page = await started({ navigator: {
    connection: { saveData: true }, mediaSession: session } });
  const sleep = page.$("sleep");
  sleep.value = "15"; sleep.fire("change", { target: sleep });
  const tick = () => page.intervals.forEach((f) => f());
  page.clock.now += 60000; tick();
  assert(/14:00/.test(page.$("sleepLeft").textContent),
         "a minute heard: " + page.$("sleepLeft").textContent);
  endTrack(page); await settle();
  assert(/temporizador pausado · faltam 14:00/.test(page.$("sleepLeft").textContent),
         "the held end freezes the timer and says so: "
         + page.$("sleepLeft").textContent);
  page.clock.now += 600000; tick();
  assert(/faltam 14:00/.test(page.$("sleepLeft").textContent)
         && !/descansar/.test(page.$("sleepLeft").textContent),
         "ten held minutes burn no listening time");
  assert(session.playbackState === "paused"
         && session.metadata.title === "Faixa A",
         "the lock screen shows the finished track, paused");
  assert(typeof handlers.nexttrack === "function",
         "and still offers its next");
  handlers.nexttrack(); await settle(); metadata(page);
  assert(/faixa-b\.ogg$/.test(page.audio.src) && !page.audio.paused
         && session.playbackState === "playing"
         && session.metadata.title === "Faixa B"
         && page.$("playerError").hidden,
         "one lock-screen tap carries on, queue intact");
  page.clock.now += 60000; tick();
  assert(/13:00/.test(page.$("sleepLeft").textContent),
         "the timer counts again only while sound does: "
         + page.$("sleepLeft").textContent);
  endTrack(page); await settle();
  assert(/faixa-b\.ogg$/.test(page.audio.src) && page.audio.paused,
         "the next end is held too, not just the first");
  page.$("nextBtn").click(); await settle(); metadata(page);
  assert(/faixa-c\.ogg$/.test(page.audio.src) && !page.audio.paused,
         "the queue walked a, b, c -- nothing skipped or repeated");
  endTrack(page); await settle();
  assert(/faixa-c\.ogg$/.test(page.audio.src) && page.audio.paused
         && page.$("playerError").hidden,
         "the last track ends plainly: nothing would have been spent, "
         + "so no warning is invented");
} else if (scenario === "held_words_pt_en_and_replay") {
  const page = await started({ navigator: conn({ saveData: true }) });
  endTrack(page); await settle();
  assert(/A faixa acabou e eu parei aqui/.test(line(page))
         && /você/.test(line(page)), "plain Portuguese: " + line(page));
  page.$("langEn").click(); await settle();
  assert(/The track ended and I stopped here/.test(line(page))
         && /data-saver/.test(line(page))
         && /“Next track”/.test(line(page)),
         "the same state in English, button named as labelled: "
         + line(page));
  assert(page.$("nextBtn").getAttribute("aria-label") === "Next track",
         "which is really that button's name now");
  page.$("langPt").click(); await settle();
  assert(page.$("nextBtn").getAttribute("aria-label") === "Próxima faixa"
         && /“Próxima faixa”/.test(line(page)),
         "and back again, still naming the real button");
  // Play on the finished track is the person's own replay: it plays
  // and the line clears. (A real browser seeks an ended element to
  // its start inside play(); the stub proves only the tap and state.)
  page.$("playBtn").click(); await settle();
  assert(!page.audio.paused && page.$("playerError").hidden,
         "replay by hand works and clears the line");
} else if (scenario === "held_speed") {
  const page = await started({ navigator: conn({ saveData: true }) });
  const start = Date.now();
  for (let i = 0; i < 300; i++) endTrack(page);
  const ms = Date.now() - start;
  console.log("HELD_END_MS_300 " + ms);
  assert(/faixa-a\.ogg$/.test(page.audio.src) && page.audio.paused,
         "300 ends, still held, nothing fetched");
  assert(ms < 3000, "the guarded end stays cheap: " + ms + "ms/300");
} else {
  console.error("unknown scenario " + scenario); process.exit(2);
}
console.log("PASS " + scenario + " " + checks);
