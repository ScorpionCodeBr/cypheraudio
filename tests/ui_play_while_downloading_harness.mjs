// Behaviour harness for playing while downloading, chapter by verified
// chapter: runs the real site/app.js in a fresh VM context against a stub
// DOM (emulation, labelled as such -- no real browser), tapping the same
// controls a person taps. The stub backend answers with the states the
// real service sends (playable_chapters); the Python tests prove the
// service itself produces them from hash-verified chunks.
// Usage: node tests/ui_play_while_downloading_harness.mjs <scenario>
// Prints "PASS <scenario> <checks>" or exits non-zero with the failure.
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const shelf = JSON.parse(readFileSync(join(root, "site/shelf.json"), "utf8"));
const siteJs = readFileSync(join(root, "site/app.js"), "utf8");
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
  querySelectorAll(sel) {
    this._cache ||= new Map();
    const key = sel + "|" + (this._version || 0) + "|" + this.allHtml();
    if (this._cache.has(key)) return this._cache.get(key);
    const m = /^\[([a-z-]+)\]$/.exec(sel);
    const attr = m ? m[1] : null;
    const out = [];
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
    location: { hostname: "127.0.0.1", protocol: "http:", hash: "",
                href: "http://127.0.0.1:8765/site/" },
    history: { replaceState: () => {} },
    addEventListener: () => {},
    confirm: () => true,
    setInterval: (fn) => { intervals.push(fn); return intervals.length; },
    clearInterval: () => {},
    setTimeout: (fn) => setTimeout(fn, 0),
  };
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
      if (options.lang) s.setItem("vox:site-lang", options.lang); return s; })(),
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
  return { byId, audio, intervals, document, xhrs,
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

const downloading = (done, total) => ({
  done, total, error: null, finished: false,
  cancelling: false, cancelled: false });
const stopped = (done, total) => ({
  done, total, error: null, finished: true,
  cancelling: false, cancelled: true });

function helpers(page) {
  const obras = () => page.$("redeObras").allHtml();
  const button = (attr, id) =>
    page.buttons(attr).find((x) => x.getAttribute(attr) === id);
  const tap = (attr, id) => {
    const b = button(attr, id);
    assert(!!b, "button " + attr + "=" + id + " on screen");
    b.click();
    return b;
  };
  const poll = async () => {
    page.intervals.forEach((fn) => fn()); await settle(); };
  return { obras, button, tap, poll };
}

if (scenario === "play_while") {
  const status = {
    enabled: true, peers_online: 2, last_error: "",
    downloads: { "a-livro": downloading(4, 12),
                 "b-parada": stopped(8, 12) },
    works: [
      work("a-livro", { chapter_count: 3, playable_chapters: [0] }),
      work("b-parada", { chapter_count: 3, playable_chapters: [0, 2] }),
      work("d-local", { trust: "followed", local: true, pinned: true,
                        chapter_count: 2, playable_chapters: [0, 1] }),
    ],
    curators: [], blocked_works: [],
  };
  const calls = [];
  const api = (url, init) => {
    if (url === "/api/rede/status") {
      return reply(true, JSON.parse(JSON.stringify(status)));
    }
    calls.push([url, JSON.parse((init && init.body) || "{}").work_id]);
    throw new Error("unexpected api " + url);
  };
  const page = await loadSite({ api });
  const { obras, button, tap, poll } = helpers(page);
  assert(obras().includes("Já dá para ouvir o capítulo 1 de 3 — "
         + "o resto continua baixando enquanto você ouve."),
         "card names what plays while it downloads: " + obras());
  assert(obras().includes("Já dá para ouvir os capítulos 1, 3 de 3 — "
         + "o resto ainda não baixou por completo."),
         "cancelled card is honest, not 'still downloading'");
  assert(!!button("data-net-cancel", "a-livro"),
         "cancel still offered beside the listening");

  // Listen plays the verified chapter now and asks for no download:
  // the one running keeps running by itself.
  tap("data-net-listen", "a-livro");
  await settle();
  assert(page.audio.src === "/api/rede/audio/a-livro/0",
         "chapter 1 playing mid-download: " + page.audio.src);
  assert(!page.audio.paused, "really playing");
  assert(calls.length === 0, "no second download asked: " + calls);

  // Next into a chapter still travelling: none of it plays, the
  // player itself says why, and the place does not move.
  page.$("nextBtn").click();
  await settle();
  assert(page.audio.src === "/api/rede/audio/a-livro/0",
         "partial chapter never becomes the source");
  assert(page.$("playerError").textContent.includes(
           "O capítulo 2 de 3 ainda não baixou por completo e "
           + "verificado, então não toquei nada dele."),
         "waiting spoken in the player: "
         + page.$("playerError").textContent);

  // The poll brings chapter 2: the line turns to arrived without
  // sound starting unasked, and Next now really plays it.
  status.works[0].playable_chapters = [0, 1];
  status.downloads["a-livro"] = downloading(8, 12);
  await poll();
  assert(page.$("playerError").textContent.includes(
           "O capítulo 2 de 3 já chegou e foi verificado"),
         "arrival spoken: " + page.$("playerError").textContent);
  assert(page.audio.src === "/api/rede/audio/a-livro/0",
         "nothing auto-started");
  page.$("nextBtn").click();
  await settle();
  assert(page.audio.src === "/api/rede/audio/a-livro/1",
         "chapter 2 plays while 3 downloads");

  // Ending chapter 2 before 3 arrives is a plain wait, not broken
  // audio and not a 404.
  page.audio.fire("ended");
  await settle();
  assert(page.audio.src === "/api/rede/audio/a-livro/1",
         "ended does not fetch the missing chapter");
  assert(page.$("playerError").textContent.includes("O capítulo 3 de 3"),
         "ended waits honestly: " + page.$("playerError").textContent);
  assert(!page.$("playerError").textContent.includes("inválido"),
         "never dressed as a broken file");

  // A cancelled work's verified chapters play without undoing the
  // person's cancel.
  tap("data-net-listen", "b-parada");
  await settle();
  assert(page.audio.src === "/api/rede/audio/b-parada/0",
         "kept chapter plays after a cancel");
  assert(calls.length === 0,
         "listen never restarts a cancelled download: " + calls);
  assert(!!button("data-net-download", "b-parada"),
         "Download stays the person's own choice");
} else if (scenario === "listen_starts_early") {
  const status = {
    enabled: true, peers_online: 1, last_error: "", downloads: {},
    works: [work("e-livro", { chapter_count: 3, playable_chapters: [] })],
    curators: [], blocked_works: [],
  };
  let polls = 0;
  const api = (url, init) => {
    if (url === "/api/rede/status") {
      if (status.downloads["e-livro"]) {
        polls++;
        // Chapter 1 lands; the work is nowhere near local.
        if (polls >= 2) {
          status.works[0].playable_chapters = [0];
          status.downloads["e-livro"] = downloading(4, 12);
        }
      }
      return reply(true, JSON.parse(JSON.stringify(status)));
    }
    if (url === "/api/rede/baixar") {
      status.downloads["e-livro"] = downloading(0, 12);
      return reply(true, { ok: true });
    }
    throw new Error("unexpected api " + url);
  };
  const page = await loadSite({ api });
  const { obras, tap } = helpers(page);
  assert(!obras().includes("Já dá para ouvir"),
         "nothing promised before a chapter is verified");
  tap("data-net-listen", "e-livro");
  for (let i = 0; i < 40 && !page.audio.src; i++) await settle();
  assert(page.audio.src === "/api/rede/audio/e-livro/0",
         "play started at one verified chapter: " + page.audio.src);
  assert(status.works[0].local === false
         && !status.downloads["e-livro"].finished,
         "and the rest was still downloading");
  assert(obras().includes("o resto continua baixando"),
         "card keeps saying so");
} else if (scenario === "play_while_en_old") {
  const status = {
    enabled: true, peers_online: 1, last_error: "",
    downloads: { "a-livro": downloading(4, 12),
                 "c-antiga": downloading(4, 12) },
    works: [
      work("a-livro", { chapter_count: 3, playable_chapters: [0] }),
      // Older local app: no field, so no new promise and no block.
      work("c-antiga", { chapter_count: 3 }),
    ],
    curators: [], blocked_works: [],
  };
  const calls = [];
  const api = (url, init) => {
    if (url === "/api/rede/status") {
      return reply(true, JSON.parse(JSON.stringify(status)));
    }
    calls.push(url);
    return reply(true, { ok: true });
  };
  const page = await loadSite({ api, lang: "en" });
  const { obras, tap } = helpers(page);
  assert(obras().includes("You can already hear chapter 1 of 3 — "
         + "the rest keeps downloading while you listen."),
         "EN line: " + obras());
  assert((obras().match(/You can already hear/g) || []).length === 1,
         "old backend card promises nothing new");
  assert(!obras().includes("Já dá"), "no PT left in EN");
  tap("data-net-listen", "a-livro");
  await settle();
  page.$("nextBtn").click();
  await settle();
  assert(page.$("playerError").textContent.includes(
           "Chapter 2 of 3 has not downloaded complete and verified"),
         "EN waiting: " + page.$("playerError").textContent);
} else {
  console.error("unknown scenario", scenario);
  process.exit(2);
}
console.log("PASS", scenario, checks);
