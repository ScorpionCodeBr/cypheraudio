// Behaviour harness for the shelf's light version (cycle 56): a
// visible, remembered quality choice on the public site only, a
// weak-connection default the person's own tap always outranks,
// honest sizes and downloads, and a switch that never loses the
// place. Runs the real site/app.js in a fresh VM against a stub DOM
// cloned from ui_shelf_retry_harness.mjs, with a synthetic shelf
// (with, without and with hostile light fields) and a navigator the
// scenario controls. Emulation, labelled: no real browser, phone,
// connection or audio bytes here -- the 360px layout is checked in
// a real Chromium by the Python side when one is present.
// Usage: node tests/ui_light_version_harness.mjs <scenario>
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
    document, window, navigator: options.navigator || {}, console,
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
const KEY = "vox:shelf-quality:v1";
const realTracks = Array.isArray(shelf) ? shelf : shelf.tracks;
const base = JSON.parse(JSON.stringify(realTracks[0]));
// The real shelf now carries light fields; synthetic tracks start without
// them so "without light" really is without (integration, cycle 56).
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
  chapters: [
    { start_seconds: 0, title_pt: "Abertura", title_en: "Opening" },
    { start_seconds: 300, title_pt: "Meio", title_en: "Middle" }],
});
const SEM = track({
  id: "sem-leve", title_pt: "Faixa Sem Leve", title_en: "Track Without Light",
  file: "audio/sem-leve.ogg", bytes: 1258291, sha256: "c".repeat(64),
});
const SHELF = [COM, SEM];
const conn = (c) => ({ connection: c });
const pressed = (page, id) => page.$(id).getAttribute("aria-pressed");
const mode = (page) => pressed(page, "qualityLight") === "true"
  ? "light" : pressed(page, "qualityHigh") === "true" ? "quality" : "?";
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

if (scenario === "defaults_and_choice_wins") {
  // No connection API, or a fast one: the original, as before.
  for (const nav of [{}, conn({ effectiveType: "4g" }),
                     conn({ effectiveType: "invented" }), conn({})]) {
    const page = await loadSite({ public: true, shelf: SHELF, navigator: nav });
    assert(mode(page) === "quality" && !page.$("qualityChoice").hidden,
           "quality by default for " + JSON.stringify(nav));
    assert(page.storage.getItem(KEY) === null,
           "a default is never stored as the person's choice");
  }
  for (const type of ["slow-2g", "2g", "3g"]) {
    const page = await loadSite({ public: true, shelf: SHELF,
      navigator: conn({ effectiveType: type }) });
    assert(mode(page) === "light", type + " starts light");
    assert(/estimativa/.test(page.$("qualityNote").textContent),
           "and says the browser is estimating: " +
           page.$("qualityNote").textContent);
  }
  const saver = await loadSite({ public: true, shelf: SHELF,
    navigator: conn({ saveData: true, effectiveType: "4g" }) });
  assert(mode(saver) === "light"
         && /economizar dados/.test(saver.$("qualityNote").textContent),
         "data saver starts light and is named");
  // The person's own tap, stored, outranks every estimate.
  const kept = await loadSite({ public: true, shelf: SHELF,
    navigator: conn({ effectiveType: "2g", saveData: true }),
    storage: { [KEY]: "quality" } });
  assert(mode(kept) === "quality", "a stored quality choice beats 2g");
  const keptLight = await loadSite({ public: true, shelf: SHELF,
    navigator: conn({ effectiveType: "4g" }),
    storage: { [KEY]: "light" } });
  assert(mode(keptLight) === "light", "a stored light choice beats 4g");
  // Corrupted storage is no choice at all: the safe default stands.
  for (const [bad, nav, want] of [
      ["{oops", conn({ effectiveType: "4g" }), "quality"],
      ["LIGHT", {}, "quality"],
      ["x".repeat(5000), conn({ effectiveType: "3g" }), "light"]]) {
    const page = await loadSite({ public: true, shelf: SHELF,
      navigator: nav, storage: { [KEY]: bad } });
    assert(mode(page) === want, "corrupted choice falls to " + want);
  }
} else if (scenario === "choice_sizes_downloads_pt_en") {
  const page = await loadSite({ public: true, shelf: SHELF,
    navigator: conn({ effectiveType: "4g" }) });
  assert(page.$("qualityHigh").textContent === "Qualidade"
         && page.$("qualityLight").textContent === "Leve (internet fraca)",
         "plain Portuguese on both doors");
  search(page, "Faixa");
  let html = page.$("shelf").allHtml();
  assert(html.includes("qualidade · 10,0 MB"),
         "the badge prices what will play: " + html.slice(0, 400));
  assert(html.includes('href="audio/com-leve.ogg"')
         && html.includes("Baixar original · 10,0 MB")
         && html.includes('href="audio-light/com-leve.ogg"')
         && html.includes("Baixar leve · 1,5 MB"),
         "both downloads, named with their real sizes");
  assert(/download="[^"]*\(leve\)\.ogg"/.test(html),
         "the light file does not land on the original's name");
  assert(!html.includes("audio-light/sem-leve"),
         "no invented light version for the track without one");
  page.$("qualityLight").fire("click"); await settle();
  assert(page.storage.getItem(KEY) === "light"
         && /guardada neste aparelho/.test(page.$("qualityNote").textContent),
         "the tap is remembered on this device, and says so");
  html = page.$("shelf").allHtml();
  assert(html.includes("leve · 1,5 MB") && !html.includes("qualidade · 10,0 MB"),
         "the badge now prices the light play");
  assert(html.includes("original · 1,2 MB"),
         "the track without a light version says it plays the original");
  assert(html.includes("Baixar original · 10,0 MB"),
         "the download never silently became the light file");
  // Tapping the mode already on is still the person's choice.
  page.$("qualityHigh").fire("click"); await settle();
  assert(page.storage.getItem(KEY) === "quality", "quality remembered too");
  page.$("langEn").fire("click"); await settle();
  assert(page.$("qualityHigh").textContent === "Quality"
         && page.$("qualityLight").textContent === "Light (weak internet)",
         "both doors speak English");
  search(page, "Track");
  html = page.$("shelf").allHtml();
  assert(html.includes("Download original · 10.0 MB")
         && html.includes("Download light · 1.5 MB"),
         "English downloads with English sizes");
  assert(/weak or expensive/.test(page.$("qualityNote").textContent),
         "the note follows the language: " + page.$("qualityNote").textContent);
} else if (scenario === "play_files_chapters_and_queue") {
  const page = await loadSite({ public: true, shelf: SHELF,
    storage: { [KEY]: "light" } });
  search(page, "Faixa");
  playButton(page, 0).fire("click"); await settle();
  assert(page.audio.src === "audio-light/com-leve.ogg" && !page.audio.paused,
         "light mode plays the light file: " + page.audio.src);
  assert(page.$("downloadNow").href === "audio/com-leve.ogg"
         && /original · 10,0 MB/.test(page.$("downloadNow").textContent),
         "the player's download stays the sized original");
  // A chapter of the same track seeks inside the light file.
  metadata(page);
  const chapter = page.buttons("data-chapter")
    .find((b) => b.getAttribute("data-chapter") === "0:300");
  chapter.fire("click"); await settle();
  assert(page.audio.src === "audio-light/com-leve.ogg"
         && page.audio.currentTime === 300, "chapter inside the light file");
  // Next walks to the track without a light version: original, no error.
  page.$("nextBtn").fire("click"); await settle();
  assert(page.audio.src === "audio/sem-leve.ogg"
         && page.$("playerError").hidden,
         "no light version, no error, no false promise: " + page.audio.src);
  // Quality mode plays the original of the first track again.
  page.$("qualityHigh").fire("click"); await settle();
  assert(page.audio.src === "audio/sem-leve.ogg",
         "switching never reloads a track with nothing to switch");
  page.$("prevBtn").fire("click"); await settle();
  assert(page.audio.src === "audio/com-leve.ogg", "quality plays the original");
} else if (scenario === "switch_keeps_the_place") {
  const page = await loadSite({ public: true, shelf: SHELF });
  search(page, "Faixa");
  playButton(page, 0).fire("click"); await settle();
  metadata(page);
  page.audio.currentTime = 123;
  page.$("qualityLight").fire("click"); await settle();
  assert(page.audio.src === "audio-light/com-leve.ogg" && !page.audio.paused,
         "the switch swaps the file and keeps playing");
  metadata(page);
  assert(page.audio.currentTime === 123,
         "at the same second: " + page.audio.currentTime);
  const resume = JSON.parse(page.storage.getItem("vox:shelf-resume:v1") || "{}");
  assert(resume["a".repeat(64)] && resume["a".repeat(64)].pos === 123,
         "the place is saved under the work, not the version");
  // Paused, the switch stays paused, same second.
  page.audio.pause(); page.audio.currentTime = 200;
  page.$("qualityHigh").fire("click"); await settle();
  assert(page.audio.src === "audio/com-leve.ogg" && page.audio.paused,
         "a paused switch starts nothing by itself");
  metadata(page);
  assert(page.audio.currentTime === 200, "paused at the same second");
  // A deep link in light mode: light file, paused at the moment, and
  // switching before any play neither moves nor overwrites the place
  // saved earlier.
  const saved = { ["a".repeat(64)]: { pos: 400, dur: 600, at: 1 } };
  const link = await loadSite({ public: true, shelf: SHELF,
    hash: "#faixa=com-leve&t=60",
    storage: { [KEY]: "light", "vox:shelf-resume:v1": saved } });
  assert(link.audio.src === "audio-light/com-leve.ogg" && link.audio.paused,
         "the link loads the light file, paused: " + link.audio.src);
  link.$("qualityHigh").fire("click"); await settle();
  assert(link.audio.src === "audio/com-leve.ogg" && link.audio.paused,
         "switching an unplayed link swaps only the file");
  metadata(link);
  assert(link.audio.currentTime === 60, "the link's moment survives");
  const after = JSON.parse(link.storage.getItem("vox:shelf-resume:v1") || "{}");
  assert(after["a".repeat(64)].pos === 400,
         "and the saved place was never overwritten");
} else if (scenario === "installed_app_never_light") {
  const page = await loadSite({ shelf: SHELF,   // 127.0.0.1
    api: () => Promise.resolve({ ok: false, status: 404,
      json: () => Promise.resolve({}) }),
    navigator: conn({ effectiveType: "2g", saveData: true }),
    storage: { [KEY]: "light" } });
  assert(page.$("qualityChoice").hidden,
         "no light control in the installed app");
  search(page, "Faixa");
  const html = page.$("shelf").allHtml();
  assert(!html.includes("audio-light/") && html.includes(">Baixar</a>")
         && html.includes("10,0 MB") && !html.includes("leve ·"),
         "local cards are exactly what they were");
  playButton(page, 0).fire("click"); await settle();
  assert(page.audio.src === "audio/com-leve.ogg",
         "a stored light choice never reaches the local original");
} else if (scenario === "hostile_light_dropped_track_kept") {
  const hostile = [
    "https://elsewhere.example/x.ogg", "//elsewhere.example/x.ogg",
    "audio-light/../../secret.ogg", "javascript:alert(1)",
    "/audio-light/x.ogg", "audio-light/x.ogg?token=1",
    "audio/com-leve.ogg",   // the original itself is no light version
    42, null,
  ].map((light, i) => track({
    id: "hostil-" + i, title_pt: "Hostil " + i, title_en: "Hostile " + i,
    file: "audio/com-leve.ogg", bytes: 10485760,
    sha256: String(i).repeat(64).slice(0, 64),
    light_file: light, light_bytes: 1000, light_kbps: 40,
  }));
  const page = await loadSite({ public: true, shelf: hostile,
    storage: { [KEY]: "light" } });
  assert(page.$("shelfCount").textContent.includes(String(hostile.length)),
         "every track survives its hostile light field");
  assert(page.$("qualityChoice").hidden,
         "no valid light version, no control promising one");
  search(page, "Hostil");
  const html = page.$("shelf").allHtml();
  assert(!html.includes("elsewhere.example") && !html.includes("secret.ogg")
         && !html.includes("javascript:") && !html.includes("audio-light/"),
         "nothing hostile reaches the page");
  playButton(page, 0).fire("click"); await settle();
  assert(page.audio.src === "audio/com-leve.ogg", "the original plays");
  // A valid light file with a nonsense size: light plays, but no
  // invented number prices it.
  const odd = await loadSite({ public: true,
    shelf: [{ ...COM, light_bytes: -5 }], storage: { [KEY]: "light" } });
  search(odd, "Faixa");
  const oddHtml = odd.$("shelf").allHtml();
  assert(oddHtml.includes(">leve</span>") && !oddHtml.includes("-5")
         && oddHtml.includes("Baixar leve</a>"),
         "no honest size, no size: " + oddHtml.slice(0, 500));
} else if (scenario === "light_error_no_silent_heavy") {
  const page = await loadSite({ public: true, shelf: SHELF,
    storage: { [KEY]: "light" } });
  search(page, "Faixa");
  playButton(page, 0).fire("click"); await settle();
  page.audio.paused = true;
  page.audio.error = { code: 4 };
  page.audio.fire("error"); await settle();
  assert(page.audio.src === "audio-light/com-leve.ogg",
         "the heavy original is never fetched behind the person's back");
  assert(/versão leve/.test(page.$("playerError").textContent)
         && /sem você pedir/.test(page.$("playerError").textContent),
         "the player says what failed and what it refused to do: " +
         page.$("playerError").textContent);
  // Tapping Listen again really reloads the light file.
  page.audio.error = null; page.audio.currentTime = 77;
  playButton(page, 0).fire("click"); await settle();
  assert(page.audio.src === "audio-light/com-leve.ogg"
         && page.audio.currentTime === 0 && !page.audio.paused,
         "a retry reloads instead of replaying a dead element");
  metadata(page);
  assert(page.audio.currentTime === 77,
         "and lands where it failed: " + page.audio.currentTime);
  // Or the person's own tap on Qualidade brings the original.
  page.audio.paused = true; page.audio.error = { code: 4 };
  page.audio.fire("error"); await settle();
  page.$("qualityHigh").fire("click"); await settle();
  assert(page.audio.src === "audio/com-leve.ogg" && page.audio.paused,
         "the original arrives only when asked, and does not autoplay");
} else if (scenario === "no_light_shelf_unchanged") {
  const page = await loadSite({ public: true, shelf: [SEM],
    navigator: conn({ effectiveType: "2g" }) });
  assert(page.$("qualityChoice").hidden, "no light data, no control");
  search(page, "Faixa");
  const html = page.$("shelf").allHtml();
  assert(html.includes(">Baixar</a>") && html.includes("1,2 MB")
         && !html.includes("original ·"), "the old card, word for word");
} else if (scenario === "real_shelf_light") {
  // Integration (cycle 56): the real published shelf, not a synthetic
  // one -- the control appears, the badge prices the real light bytes,
  // play uses audio-light/, a track with no light version plays its
  // original, and switching keeps the place.
  const gold = realTracks.find((t) => t.id === "bach-goldberg-aria");
  const odeon = realTracks.find((t) => t.id === "nazareth-odeon-1913");
  assert(gold.light_file && !odeon.light_file, "the real shelf as built");
  const fmt = (n) => (n / 1048576).toFixed(1).replace(".", ",") + " MB";
  const page = await loadSite({ public: true, storage: { [KEY]: "light" } });
  assert(!page.$("qualityChoice").hidden, "real light data, visible control");
  search(page, "Goldberg");
  let html = page.$("shelf").allHtml();
  assert(html.includes("leve · " + fmt(gold.light_bytes)),
         "badge prices the real light bytes: " + fmt(gold.light_bytes));
  assert(html.includes('href="' + gold.light_file + '"')
         && html.includes("Baixar original · " + fmt(gold.bytes)),
         "both real downloads named");
  page.buttons("data-play")[0].fire("click"); await settle();
  assert(page.audio.src === gold.light_file && !page.audio.paused,
         "real light file plays: " + page.audio.src);
  metadata(page, gold.duration_seconds);
  page.audio.currentTime = 90;
  page.$("qualityHigh").fire("click"); await settle();
  assert(page.audio.src === gold.file, "quality swaps to the real original");
  metadata(page, gold.duration_seconds);
  assert(page.audio.currentTime === 90, "same second after the switch");
  page.$("qualityLight").fire("click"); await settle();
  search(page, "Odeon");
  html = page.$("shelf").allHtml();
  assert(!html.includes("audio-light/nazareth"), "no invented light for Odeon");
  page.buttons("data-play")[0].fire("click"); await settle();
  assert(page.audio.src === odeon.file && page.$("playerError").hidden,
         "no light version, the original plays: " + page.audio.src);
} else if (scenario === "switch_speed") {
  const many = Array.from({ length: 30 }, (_, i) => ({
    ...COM, id: "faixa-" + i, title_pt: "Faixa " + i,
    file: "audio/faixa-" + i + ".ogg",
    light_file: "audio-light/faixa-" + i + ".ogg",
    sha256: (String(i).padStart(2, "0")).repeat(32), chapters: [],
  }));
  const page = await loadSite({ public: true, shelf: many });
  search(page, "Faixa");
  const start = Date.now();
  for (let i = 0; i < 10; i++) {
    page.$(i % 2 ? "qualityHigh" : "qualityLight").fire("click");
  }
  const ms = Date.now() - start;
  console.log("SWITCH_MS_10 " + ms);
  assert(ms < 6000, "10 full shelf redraws stay cheap: " + ms + "ms");
} else {
  console.error("unknown scenario " + scenario); process.exit(2);
}
console.log("PASS " + scenario + " " + checks);
