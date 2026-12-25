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
const siteJs = readFileSync(join(root, "site/app.js"), "utf8")
  + "\n" + readFileSync(join(root, "site/net.js"), "utf8");
let checks = 0;
let lastFocused = null; /* where restoreFocus really landed */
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
  focus() { lastFocused = this; }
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
  // A scenario may dress the element as a stricter browser (an
  // autoplay refusal, a canPlayType that says no) before the page
  // ever runs, the way a real browser arrives already decided.
  if (options.audio) options.audio(audio);
  byId.audio = audio;
  const document = {
    documentElement: {}, activeElement: { tagName: "BODY" },
    hidden: false, body: new El("body"),
    getElementById: (id) => {
      const el = (byId[id] ||= new El());
      if (id === "rede" && !el._sections) {
        // In the page the network section really contains the
        // cards, curators and notices, so focus restore searches
        // them through it; the stub must contain them too.
        el._sections = true;
        el.querySelectorAll = (sel) =>
          ["redeObras", "redeCuradores", "redeAvisos"].flatMap(
            (x) => (byId[x] ? byId[x].querySelectorAll(sel) : []));
      }
      return el;
    },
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
    location: { hostname: "127.0.0.1", protocol: "http:",
                hash: options.hash || "",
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
    send(body) { this.body = body;
      // The bundle import rides XHR now (cycle 41 progress); its
      // scenario answers through the same api stub fetch used.
      // Add-audio scenarios keep driving their xhr by hand.
      if (this.url.startsWith("/api/rede/importar-pacote") && options.api) {
        options.api(this.url, { method: this.method,
          headers: this.headers, body }).then(async (r) => {
          this.status = r.status;
          this.responseText = JSON.stringify(await r.json());
          if (this.upload.onload) this.upload.onload();
          this.onload();
        });
      } }
    abort() { if (this.onabort) this.onabort(); }
  }
  const ctx = {
    document, window, navigator: {}, console, setTimeout, clearTimeout,
    localStorage: (() => { const s = options.storage || makeStorage();
      if (options.lang) s.setItem("vox:site-lang", options.lang);
      options._storage = s; return s; })(),
    XMLHttpRequest: FakeXhr,
    fetch: (url, init) => {
      const u = String(url);
      if (u === "shelf.json") {
        return Promise.resolve({ ok: true,
          json: () => Promise.resolve(shelf) });
      }
      if (u === "/api/rede/memoria") {
        /* Cycle 52: a silent/older app; browser storage stays in
           charge and no download call is invented for it. */
        return Promise.resolve({ ok: false, status: 405,
          json: () => Promise.resolve({}) });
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
           storage: options._storage, focused: () => lastFocused,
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

// Remote works whose chapters land only when the scenario says so:
// the wait really polls (the stub clock runs it at once), and the
// person really taps other things in between.
async function waitPage(ids, options) {
  const status = {
    enabled: true, peers_online: 1, last_error: "", downloads: {},
    works: ids.map((id) => work(id, { chapter_count: 2,
                                     playable_chapters: [] })),
    curators: [], blocked_works: [],
  };
  const api = (url, init) => {
    if (url === "/api/rede/status") {
      return reply(true, JSON.parse(JSON.stringify(status)));
    }
    if (url === "/api/rede/baixar") {
      const id = JSON.parse(init.body).work_id;
      status.downloads[id] = downloading(0, 12);
      return reply(true, { ok: true });
    }
    throw new Error("unexpected api " + url);
  };
  const page = await loadSite({ api, ...(options || {}) });
  const land = (id) => {
    status.works.find((w) => w.work_id === id).playable_chapters = [0];
    status.downloads[id] = downloading(6, 12);
  };
  return { page, status, land, ...helpers(page) };
}
const arrivedPt = "não interrompi o seu tocador";
const arrivedEn = "I did not interrupt your player";


// Cycle 42: a wait the scenario can reload -- shared device storage
// and backend truth across page loads, real 64-hex work ids, every
// API call recorded so "the download was not canceled" is proved,
// not assumed.
async function listenPage(ids, options) {
  options = options || {};
  const titles = ["Obra Esperada", "Obra Que Sai", "Obra Parada"];
  const status = options.status || {
    enabled: true, peers_online: 1, last_error: "", downloads: {},
    works: ids.map((id, i) => work(id, { title: titles[i] || "Obra " + i,
      chapter_count: 2, playable_chapters: [] })),
    curators: [], blocked_works: [],
  };
  const calls = [];
  const api = (url, init) => {
    if (url === "/api/rede/status") {
      return reply(true, JSON.parse(JSON.stringify(status)));
    }
    calls.push(url);
    if (url === "/api/rede/baixar") {
      const id = JSON.parse(init.body).work_id;
      status.downloads[id] = downloading(0, 0); /* nobody holds it yet */
      return reply(true, { ok: true });
    }
    throw new Error("unexpected api " + url);
  };
  const page = await loadSite({ api, storage: options.storage });
  const land = (id) => {
    status.works.find((w) => w.work_id === id).playable_chapters = [0];
    status.downloads[id] = downloading(6, 12);
  };
  return { page, status, calls, land, ...helpers(page) };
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
} else if (scenario === "wait_loses_to_later_music") {
  // Tap Listen on a remote work, put shelf music on while it
  // travels: the landing chapter must not steal the player.
  const { page, land, obras, tap } = await waitPage(["r-livro"]);
  tap("data-net-listen", "r-livro");
  await settle();
  assert(obras().includes("Baixando para tocar"), "the wait speaks");
  page.$("playShelfBtn").click();
  await settle();
  const music = page.audio.src;
  assert(music.endsWith(".ogg") && !page.audio.paused,
         "shelf music really playing: " + music);
  land("r-livro");
  await settle(); await settle();
  assert(page.audio.src === music && !page.audio.paused,
         "the late chapter stole nothing: " + page.audio.src);
  assert(obras().includes(arrivedPt)
         && obras().includes("Toque em Ouvir para ouvir"),
         "the card says it arrived: " + obras());
  page.$("langEn").click();
  await settle();
  assert(obras().includes(arrivedEn) && !obras().includes(arrivedPt),
         "a language switch rewords the card");
  page.$("langPt").click();
  await settle();
  tap("data-net-listen", "r-livro");
  await settle();
  assert(page.audio.src === "/api/rede/audio/r-livro/0"
         && !page.audio.paused,
         "one tap now hears it: " + page.audio.src);
  assert(!obras().includes(arrivedPt),
         "no stale arrived word over the playing work");
} else if (scenario === "wait_loses_to_pause_and_to_playing") {
  // A deliberate pause is a decision too: music on, Listen tapped,
  // pause pressed, chapter lands -- silence stays silence.
  {
    const { page, land, obras, tap } = await waitPage(["r-livro"]);
    page.$("playShelfBtn").click();
    await settle();
    const music = page.audio.src;
    tap("data-net-listen", "r-livro");
    await settle();
    page.$("playBtn").click(); /* pause, on purpose */
    assert(page.audio.paused, "paused by hand");
    land("r-livro");
    await settle(); await settle();
    assert(page.audio.src === music && page.audio.paused,
           "the pause was respected: " + page.audio.src);
    assert(obras().includes(arrivedPt), "and the card says it arrived");
  }
  // Music already playing when Listen was tapped, untouched since:
  // still sounding at landing, so it is not cut off either.
  {
    const { page, land, obras, tap } = await waitPage(["r-livro"]);
    page.$("playShelfBtn").click();
    await settle();
    const music = page.audio.src;
    tap("data-net-listen", "r-livro");
    await settle();
    land("r-livro");
    await settle(); await settle();
    assert(page.audio.src === music && !page.audio.paused,
           "music already playing keeps the player: " + page.audio.src);
    assert(obras().includes(arrivedPt), "the card says it arrived");
  }
} else if (scenario === "only_last_wait_may_start") {
  // Three works asked for, nothing playing: only the last one asked
  // may start by itself; the others arrive in words. A work removed
  // mid-wait ends its wait with no play and no arrived word.
  const { page, status, land, obras, tap } =
    await waitPage(["a-livro", "b-livro", "c-livro", "d-livro"]);
  tap("data-net-listen", "a-livro");
  tap("data-net-listen", "b-livro");
  tap("data-net-listen", "c-livro");
  await settle();
  land("a-livro");
  await settle(); await settle();
  assert(!page.audio.src && page.audio.paused,
         "the first to land was not the last asked: " + page.audio.src);
  assert(obras().includes(arrivedPt), "it arrived in words");
  land("b-livro");
  await settle(); await settle();
  assert(!page.audio.src, "nor the second: " + page.audio.src);
  land("c-livro");
  await settle(); await settle();
  assert(page.audio.src === "/api/rede/audio/c-livro/0"
         && !page.audio.paused,
         "the last asked starts by itself: " + page.audio.src);
  // Removed while waiting (nothing asked after it): no resurrection.
  page.$("playBtn").click(); /* pause c */
  tap("data-net-listen", "d-livro");
  await settle();
  status.works = status.works.filter((w) => w.work_id !== "d-livro");
  delete status.downloads["d-livro"];
  await settle(); await settle();
  assert(page.audio.src === "/api/rede/audio/c-livro/0"
         && page.audio.paused,
         "a removed work plays nothing: " + page.audio.src);
  assert(!obras().includes("d-livro"), "and its card is gone");
} else if (scenario === "not_allowed_says_tap_play") {
  // The browser refuses a play() long after the gesture: verified
  // audio must never be called invalid for that.
  let allowed = false;
  const { page, land, tap } = await waitPage(["r-livro"], {
    audio: (audio) => {
      const real = audio.play;
      audio.play = () => {
        if (allowed) return real();
        const e = new Error("play() failed because the user didn't "
                            + "interact with the document first");
        e.name = "NotAllowedError";
        return Promise.reject(e);
      };
    },
  });
  tap("data-net-listen", "r-livro");
  await settle();
  land("r-livro");
  await settle(); await settle();
  assert(page.audio.src === "/api/rede/audio/r-livro/0"
         && page.audio.paused,
         "loaded and paused, ready: " + page.audio.src);
  const line = () => page.$("playerError").textContent;
  assert(line().includes("Toque no play para ouvir")
         && !line().includes("inválido"),
         "honest word, never a broken file: " + line());
  page.$("langEn").click();
  await settle();
  assert(line().includes("Tap play to listen")
         && !line().includes("invalid"),
         "the same truth in English: " + line());
  page.$("langPt").click();
  allowed = true;
  page.$("playBtn").click();
  await settle();
  assert(!page.audio.paused && line() === "",
         "the person's tap plays it and clears the line");
} else if (scenario === "browser_cannot_play_ogg") {
  // Every shelf track is Ogg; a browser that says no to the codec
  // must be named as the limit, never the file.
  const asked = [];
  const noOgg = (audio) => {
    audio.canPlayType = (mime) => { asked.push(mime); return ""; };
  };
  const { page } = await waitPage([], { audio: noOgg });
  page.$("playShelfBtn").click();
  await settle();
  const line = () => page.$("playerError").textContent;
  assert(asked.some((m) => m.includes("audio/ogg")
                           && m.includes("codecs=")),
         "asked about the real codec: " + asked);
  assert(line().includes("Este navegador não toca Ogg")
         && line().includes("Baixe o arquivo")
         && !line().includes("inválido"),
         "the browser is the limit: " + line());
  assert(page.audio.paused && !page.audio.src,
         "nothing half-loaded: " + page.audio.src);
  assert(page.$("downloadNow").hidden === false
         && String(page.$("downloadNow").href).endsWith(".ogg"),
         "and the file is right there to download");
  page.$("playBtn").click();
  await settle();
  assert(line().includes("Este navegador não toca Ogg")
         && !line().includes("inválido"),
         "play again still tells the truth: " + line());
  page.$("langEn").click();
  await settle();
  assert(line().includes("This browser does not play Ogg")
         && !line().includes("invalid"),
         "the same truth in English: " + line());
  // A shared link into the same browser: same honesty, no dead src.
  const linked = await waitPage([], {
    audio: noOgg, hash: "#faixa=" + shelf[0].id + "&t=30" });
  await settle();
  assert(linked.page.$("playerError").textContent
           .includes("Este navegador não toca Ogg"),
         "deep link: " + linked.page.$("playerError").textContent);
  assert(!linked.page.audio.src && linked.page.audio.paused,
         "deep link loads no dead audio: " + linked.page.audio.src);
} else if (scenario === "maybe_plays_real_error_truthful") {
  // "maybe" is not a no: the track is tried. And a media error on a
  // format the browser accepts still says the file may be broken.
  const { page } = await waitPage([], {
    audio: (audio) => { audio.canPlayType = () => "maybe"; } });
  page.$("playShelfBtn").click();
  await settle();
  assert(page.audio.src.endsWith(".ogg") && !page.audio.paused,
         "maybe plays: " + page.audio.src);
  page.audio.fire("error");
  await settle();
  assert(page.$("playerError").textContent
           .includes("inválido ou incompleto"),
         "a real media error keeps its words: "
         + page.$("playerError").textContent);
} else if (scenario === "waiting_chapter_outranks_stale_tap_line") {
  // Integrator review: a NotAllowedError line ("tap play") used to
  // outrank the chapter-waiting line forever -- stepping to a chapter
  // still travelling kept saying one tap would play it.
  const { page, land, tap } = await waitPage(["r-livro"], {
    audio: (audio) => {
      audio.play = () => { const e = new Error("no gesture");
        e.name = "NotAllowedError"; return Promise.reject(e); };
    },
  });
  tap("data-net-listen", "r-livro");
  await settle();
  land("r-livro");
  await settle(); await settle();
  const line = () => page.$("playerError").textContent;
  assert(line().includes("Toque no play para ouvir"),
         "tap line first: " + line());
  page.$("nextBtn").click();
  await settle();
  assert(line().includes("ainda não baixou por completo")
         && !line().includes("Toque no play"),
         "the travelling chapter speaks, not the stale tap: " + line());
} else if (scenario === "net_format_refused") {
  // Cycle 38: the local app measured each chapter; a browser
  // without Ogg Opus is named as the limit for a network chapter
  // too, with its file to download and no ghost place.
  const asked = [];
  const status = {
    enabled: true, peers_online: 1, last_error: "", downloads: {},
    works: [work("f-livro", { trust: "followed", local: true,
      pinned: true, chapter_count: 3, playable_chapters: [0, 1, 2],
      chapter_formats: ["mp3", "ogg-opus", "flac"] })],
    curators: [], blocked_works: [],
  };
  const api = (url) => url === "/api/rede/status"
    ? reply(true, JSON.parse(JSON.stringify(status)))
    : Promise.reject(new Error("unexpected api " + url));
  const page = await loadSite({ api, audio: (audio) => {
    audio.canPlayType = (mime) => { asked.push(mime);
      return mime.includes("audio/ogg") ? "" : "maybe"; };
    audio.removeAttribute = (k) => { if (k === "src") audio.src = ""; };
  } });
  const { tap } = helpers(page);
  const line = () => page.$("playerError").textContent;
  tap("data-net-listen", "f-livro");
  await settle();
  assert(page.audio.src === "/api/rede/audio/f-livro/0"
         && !page.audio.paused, "\"maybe\" is tried: " + page.audio.src);
  page.audio.currentTime = 50;
  page.$("playBtn").click(); /* pause: the real place is chapter 1 */
  await settle();
  page.$("nextBtn").click();
  await settle();
  assert(asked.includes('audio/ogg; codecs="opus"'),
         "asked about the measured codec: " + asked);
  assert(line().includes("Este navegador não toca Ogg Opus")
         && line().includes("Baixe o arquivo")
         && !line().includes("inválido"),
         "the browser is the limit: " + line());
  assert(page.audio.paused && !page.audio.src,
         "no dead src: " + page.audio.src);
  assert(page.$("curTime").textContent === "0:00"
         && page.$("totTime").textContent === "0:00",
         "no clock of the chapter before: " + page.$("curTime").textContent);
  assert(page.$("downloadNow").hidden === false
         && page.$("downloadNow").href === "/api/rede/audio/f-livro/1"
         && String(page.$("downloadNow").getAttribute("download"))
              .endsWith(".ogg"),
         "the chapter file is right there: "
         + page.$("downloadNow").getAttribute("download"));
  page.$("playBtn").click();
  page.$("forwardBtn").click();
  await settle();
  assert(line().includes("Este navegador não toca Ogg Opus")
         && page.audio.paused && !page.audio.src,
         "play and skip keep telling the truth: " + line());
  page.$("langEn").click();
  await settle();
  assert(line().includes("This browser does not play Ogg Opus")
         && page.$("downloadNow").hidden === false,
         "same truth and remedy in English: " + line());
  page.$("langPt").click();
  await settle();
  // The saved place was never overwritten by the refused chapter:
  // Listen returns to chapter 1, not to the one that cannot play.
  tap("data-net-listen", "f-livro");
  await settle();
  assert(page.audio.src === "/api/rede/audio/f-livro/0",
         "the real place survived: " + page.audio.src);
  page.$("nextBtn").click();
  await settle();
  assert(line().includes("Ogg Opus"), "refused again: " + line());
  page.$("nextBtn").click();
  await settle();
  assert(page.audio.src === "/api/rede/audio/f-livro/2"
         && !page.audio.paused && line() === ""
         && page.$("downloadNow").hidden === true,
         "another format plays normally: " + page.audio.src);
} else if (scenario === "net_format_unknown_and_containers") {
  // Unknown, absent (older app) and hostile format words are tried
  // exactly as before; M4A is asked with no codec promise and
  // Layer II is never called MP3.
  const asked = [];
  const local = (id, extra) => work(id, { trust: "own", local: true,
    chapter_count: 1, playable_chapters: [0], ...extra });
  const status = {
    enabled: true, peers_online: 0, last_error: "", downloads: {},
    works: [local("u-velho", {}),
            local("u-nulo", { chapter_formats: [null] }),
            local("u-hostil", { chapter_formats: ["__proto__"] }),
            local("u-m4a", { chapter_formats: ["m4a"] }),
            local("u-mp2", { chapter_formats: ["mp2"] })],
    curators: [], blocked_works: [],
  };
  const api = (url) => url === "/api/rede/status"
    ? reply(true, JSON.parse(JSON.stringify(status)))
    : Promise.reject(new Error("unexpected api " + url));
  const page = await loadSite({ api, audio: (audio) => {
    audio.canPlayType = (mime) => { asked.push(mime); return ""; };
    audio.removeAttribute = (k) => { if (k === "src") audio.src = ""; };
  } });
  const { tap } = helpers(page);
  const line = () => page.$("playerError").textContent;
  for (const id of ["u-velho", "u-nulo", "u-hostil"]) {
    tap("data-net-listen", id);
    await settle();
    assert(page.audio.src === "/api/rede/audio/" + id + "/0"
           && !page.audio.paused, id + " tried as before: " + page.audio.src);
  }
  assert(asked.length === 0, "nothing guessed: " + asked);
  tap("data-net-listen", "u-m4a");
  await settle();
  assert(asked.join() === "audio/mp4",
         "container asked with no codec word: " + asked);
  assert(line().includes("M4A/MP4") && !page.audio.src,
         "M4A refused honestly: " + line());
  tap("data-net-listen", "u-mp2");
  await settle();
  assert(line().includes("MPEG Layer II") && !line().includes("MP3"),
         "Layer II is not MP3: " + line());
} else if (scenario === "bundle_listen_now") {
  // Cycle 38: a verified import offers "Ouvir agora" beside the
  // success word; nothing starts unasked, a duplicate is offered
  // too, and a work taken away takes the button with it.
  const status = {
    enabled: false, peers_online: 0, last_error: "", downloads: {},
    bundles: true, bundle_preview: true,
    works: [work("b-outra", { trust: "own", local: true,
      chapter_count: 1, playable_chapters: [0],
      chapter_formats: ["mp3"] })],
    curators: [], blocked_works: [],
  };
  let imports = 0;
  const api = (url) => {
    if (url === "/api/rede/status") {
      return reply(true, JSON.parse(JSON.stringify(status)));
    }
    if (url === "/api/rede/previa-pacote") {
      /* Cycle 44: choosing only previews; consent carries a token. */
      return reply(true, { preview: { token: "tok44",
        work_id: "b-pacote", title: "Obra b-pacote", author: "Autora",
        chapters: 1, total_size_bytes: 1048576, file_bytes: 1234,
        needed_bytes: 2097152, transcripts: 0, missing_transcripts: 0,
        state: imports ? "already" : "new", fits: true, evictions: [] } });
    }
    if (url === "/api/rede/importar-pacote?previa=tok44") {
      imports++;
      if (!status.works.some((w) => w.work_id === "b-pacote")) {
        status.works.push(work("b-pacote", { trust: "bundle",
          local: true, chapter_count: 1, playable_chapters: [0],
          chapter_formats: ["mp3"] }));
      }
      return reply(true, { result: { work_id: "b-pacote",
        title: "Obra b-pacote", missing_transcripts: 0,
        state: imports > 1 ? "already" : "imported" } });
    }
    return Promise.reject(new Error("unexpected api " + url));
  };
  const page = await loadSite({ api });
  const { tap, poll } = helpers(page);
  const btn = () => page.$("redeBundleListen");
  const send = async () => {
    const input = page.$("redeBundleFile");
    input.files = [{ size: 1234, name: "pacote.zip" }];
    input.fire("change", { target: input });
    await settle(); await settle();
    assert(page.$("redeBundlePreview").hidden === false
           && page.$("redeBundlePreviewText").textContent
                .includes("Obra b-pacote"),
           "the preview names the work before anything lands");
    page.$("redeBundleImport").click();   /* the person's consent */
    await settle(); await settle();
  };
  assert(btn().hidden === true, "no offer before any import");
  tap("data-net-listen", "b-outra");
  await settle();
  assert(!page.audio.paused, "other music playing");
  await send();
  assert(page.$("redeBundleMsg").textContent.includes("verificada"),
         "success word: " + page.$("redeBundleMsg").textContent);
  assert(btn().hidden === false
         && btn().textContent === "Ouvir agora",
         "listen now offered beside it");
  assert(page.audio.src === "/api/rede/audio/b-outra/0"
         && !page.audio.paused, "the import interrupted nothing");
  btn().click();
  await settle();
  assert(page.audio.src === "/api/rede/audio/b-pacote/0"
         && !page.audio.paused,
         "the person's tap plays the imported work: " + page.audio.src);
  await send();
  assert(page.$("redeBundleMsg").textContent.includes("já tinha")
         && btn().hidden === false,
         "a duplicate is offered too: "
         + page.$("redeBundleMsg").textContent);
  status.works = status.works.filter((w) => w.work_id !== "b-pacote");
  await poll();
  assert(btn().hidden === true
         && page.$("redeBundleMsg").textContent
              .includes("não está mais neste aparelho"),
         "gone work, gone button, said plainly: "
         + page.$("redeBundleMsg").textContent);
  page.$("langEn").click();
  await settle();
  assert(page.$("redeBundleMsg").textContent
           .includes("no longer on this device"),
         "the same truth in English: "
         + page.$("redeBundleMsg").textContent);
} else if (scenario === "give_up_waiting_keeps_the_download") {
  // Cycle 42: the only way out of a remote wait used to be cancelling
  // the download itself (reproduced: Listen disabled, no other door,
  // and a work nobody holds waits with total=0 for as long as the
  // page lives). Giving up the wait is its own choice: the work will
  // not start by itself, the download keeps going, the player and
  // the focus stay where the person left them.
  const id = "a".repeat(64);
  const { page, status, calls, land, obras, button, tap, poll } =
    await listenPage([id]);
  tap("data-net-listen", id);
  await settle();
  assert(obras().includes("Baixando para tocar"), "the wait speaks");
  assert(obras().includes("disabled data-net-listen"), "Listen held");
  const unwait = button("data-net-unwait", id);
  assert(!!unwait, "a way out of the wait itself: " + obras());
  assert(obras().includes("Parar de esperar"), "named in Portuguese");
  assert(!!button("data-net-cancel", id),
         "cancelling the download stays its own, separate button");
  page.document.activeElement = unwait; /* keyboard person, on it */
  unwait.click();
  unwait.click(); /* an impatient second tap changes nothing */
  await settle();
  assert(!obras().includes("Baixando para tocar"), "the wait is over");
  assert(obras().includes("Você parou de esperar")
         && obras().includes("o download não foi cancelado"),
         "said plainly, download untouched: " + obras());
  assert(!obras().includes("disabled data-net-listen"),
         "Listen is the person's again");
  assert(!calls.some((c) => c.includes("cancel")),
         "no cancel ever sent: " + calls);
  assert(page.focused()
         && page.focused().getAttribute("data-net-listen") === id,
         "focus lands on Listen, never BODY");
  // The chapter lands minutes later: no sound, no arrival notice --
  // the person said they were done waiting, and that is respected.
  land(id);
  await poll(); await settle();
  assert(page.audio.paused && !page.audio.src,
         "nothing starts by itself: " + page.audio.src);
  assert(!obras().includes(arrivedPt), "and no notice they refused");
  assert(status.downloads[id] && !status.downloads[id].cancelled,
         "the download really kept going");
  // English says the same, and asking again really waits again:
  // a fresh wait on a work still travelling, which may start.
  const id2 = "b".repeat(64);
  status.works.push(work(id2, { title: "Segunda Obra",
    chapter_count: 2, playable_chapters: [] }));
  await poll();
  tap("data-net-listen", id2);
  await settle();
  page.$("langEn").click();
  await settle();
  assert(obras().includes("Stop waiting"), "the door in English");
  tap("data-net-unwait", id2);
  await settle();
  assert(obras().includes("You stopped waiting")
         && obras().includes("the download was not canceled"),
         "the same truth in English: " + obras());
  page.$("langPt").click();
  await settle();
  tap("data-net-listen", id2); /* changed their mind: wait again */
  await settle();
  assert(obras().includes("Baixando para tocar"), "waiting again");
  land(id2);
  await settle(); await settle();
  assert(page.audio.src === "/api/rede/audio/" + id2 + "/0"
         && !page.audio.paused,
         "the new wait may start it: " + page.audio.src);
} else if (scenario === "arrival_survives_poll_language_and_reload") {
  // Cycle 42: the arrival word lived only in memory (reproduced: a
  // reload lost it, the card had no way to close it, and away from
  // its card it never said which work arrived). Now it names the
  // work, stands through polls and a language switch, survives a
  // reload on this device only, closes on the person's tap, and a
  // reload never makes sound.
  const id = "c".repeat(64);
  const first = await listenPage([id]);
  first.tap("data-net-listen", id);
  await settle();
  first.page.$("playShelfBtn").click(); /* other music, deliberately */
  await settle();
  first.land(id);
  await settle(); await settle();
  assert(first.obras().includes("“Obra Esperada” já chegou e foi verificada")
         && first.obras().includes(arrivedPt),
         "the notice names the work: " + first.obras());
  assert(!first.page.audio.paused
         && !first.page.audio.src.includes("/api/rede/"),
         "the player was never stolen");
  await first.poll();
  assert(first.obras().includes(arrivedPt), "the poll keeps it standing");
  first.page.$("langEn").click();
  await settle();
  assert(first.obras().includes(arrivedEn), "reworded in English");
  first.page.$("langPt").click();
  await settle();
  // Reload: same device storage, same backend truth.
  const again = await listenPage([id],
    { storage: first.page.storage, status: first.status });
  await settle();
  assert(again.obras().includes("“Obra Esperada” já chegou e foi verificada")
         && again.obras().includes(arrivedPt),
         "the notice survived the reload: " + again.obras());
  assert(again.page.audio.paused && !again.page.audio.src,
         "and no sound without a tap");
  const close = again.button("data-net-dismiss", "obra:" + id);
  assert(!!close, "closeable on its own card");
  again.page.document.activeElement = close;
  close.click();
  await settle();
  assert(!again.obras().includes(arrivedPt), "closed means closed");
  assert(again.page.focused()
         && again.page.focused().getAttribute("data-net-listen") === id,
         "focus on Listen, never BODY");
  const third = await listenPage([id],
    { storage: first.page.storage, status: first.status });
  await settle();
  assert(!third.obras().includes(arrivedPt),
         "a closed notice does not come back on reload");
} else if (scenario === "wait_survives_reload_removed_never_resurrects") {
  // Closing the page mid-wait used to forget the person ever asked
  // (reproduced). The ask is remembered on this device: when the
  // work lands, the notice appears -- never sound, the gesture is
  // gone. A work removed, blocked or whose download was cancelled
  // takes the ask with it, and corrupt storage breaks nothing.
  const id = "d".repeat(64), gone = "e".repeat(64), stoppedId = "f".repeat(64);
  const first = await listenPage([id, gone, stoppedId]);
  first.tap("data-net-listen", id);
  first.tap("data-net-listen", gone);
  first.tap("data-net-listen", stoppedId);
  await settle();
  const status = first.status;
  status.works = status.works.filter((w) => w.work_id !== gone);
  status.downloads[stoppedId] = stopped(3, 12); /* cancelled meanwhile */
  const again = await listenPage([], { storage: first.page.storage, status });
  await settle();
  assert(!again.obras().includes(arrivedPt),
         "nothing arrived yet, nothing claimed");
  assert(again.page.audio.paused && !again.page.audio.src, "no sound");
  again.land(id);
  await again.poll();
  assert(again.obras().includes("“Obra Esperada” já chegou e foi verificada")
         && again.obras().includes(arrivedPt),
         "the remembered ask is answered: " + again.obras());
  assert(again.page.audio.paused && !again.page.audio.src,
         "a notice, never autoplay after a reload");
  // The removed and the cancelled come back playable later: no
  // notice resurrects for an ask that already ended.
  status.works.push(work(gone, { title: "Obra Removida", local: true,
    chapter_count: 1, playable_chapters: [0] }));
  status.works.find((w) => w.work_id === stoppedId).local = true;
  status.works.find((w) => w.work_id === stoppedId).playable_chapters = [0];
  delete status.downloads[stoppedId];
  await again.poll();
  const notices = (again.obras().match(/não interrompi o seu tocador/g)
                   || []).length;
  assert(notices === 1, "only the real wait speaks: " + notices);
  // Corrupt and hostile storage: the page loads, the player works.
  const bad = makeStorage();
  bad.setItem("vox:net-waits:v1", "{broken json");
  const p1 = await listenPage([id], { storage: bad });
  assert(!!p1.button("data-net-listen", id), "corrupt JSON breaks nothing");
  const hostile = {};
  for (let i = 0; i < 500; i++) {
    hostile[String(i).padStart(64, "0")] = { at: i, state: "arrived" };
  }
  hostile["../../etc"] = { at: 1, state: "arrived" };
  hostile[id] = { at: "x", state: "arrived" };
  bad.setItem("vox:net-waits:v1", JSON.stringify(hostile));
  const p2 = await listenPage([id], { storage: bad });
  await settle();
  assert(!!p2.button("data-net-listen", id)
         && !p2.obras().includes(arrivedPt),
         "hostile rows are dropped, not drawn: " + p2.obras().slice(0, 300));
} else if (scenario === "curators_and_blocked_have_a_ceiling") {
  // Cycle 42 (speed): curator and blocked rows had no ceiling --
  // measured in real Chromium, 360px, CPU 4x, synthetic: 2,000
  // curators 2.2s and a 293,000px page on every repaint, 2.4s a
  // search. Pages of 60 like the cards, true totals, and the search
  // still sees every curator and blocked work.
  const status = {
    enabled: true, peers_online: 1, last_error: "", downloads: {},
    works: [work("a".repeat(64), { title: "Obra Solta" })],
    curators: Array.from({ length: 200 }, (_, i) => ({
      public_key: String(i).padStart(64, "a"),
      name: "Curadora Numero " + i,
      trust: i % 3 ? "new" : "followed", works: 3 })),
    blocked_works: Array.from({ length: 150 }, (_, i) => ({
      work_id: String(i).padStart(64, "c"),
      title: "Bloqueada " + i, author: "Autora" })),
  };
  const api = (url) => url === "/api/rede/status"
    ? reply(true, JSON.parse(JSON.stringify(status)))
    : Promise.reject(new Error("unexpected api " + url));
  const page = await loadSite({ api });
  const { button, tap } = helpers(page);
  const box = () => page.$("redeCuradores").innerHTML;
  const rows = () => (box().match(/curator-row/g) || []).length;
  assert(rows() === 120, "60 + 60 rows drawn, not 350: " + rows());
  assert(box().includes("200 curadores") && box().includes("150 obras"),
         "true totals in the headings");
  assert(box().includes("você está vendo 60 de 200 curadores"),
         "the road to the rest, counted: " + box().slice(0, 400));
  tap("data-net-more", "curadores");
  await settle();
  assert(rows() === 180, "one more page of curators: " + rows());
  // The search sees everyone: the last curator and the last blocked
  // work are one search away, and non-matching rows step aside.
  const search = async (text) => {
    const el = page.$("redeSearch");
    el.value = text;
    el.fire("input", { target: el });
    await new Promise((r) => setTimeout(r, 230));
  };
  await search("Numero 199");
  assert(box().includes("Curadora Numero 199") && rows() === 1,
         "the last curator, found: " + rows());
  await search("Bloqueada 149");
  assert(box().includes("Bloqueada 149") && rows() === 1,
         "the last blocked work, found: " + rows());
  await search("");
  assert(rows() === 120, "clearing brings the pages back: " + rows());
  page.$("langEn").click();
  await settle();
  assert(box().includes("200 curators")
         && box().includes("you are seeing 60 of 200 curators"),
         "the same ceiling in English");
  assert(!!button("data-net-more", "bloqueadas"),
         "blocked works keep their own road");
} else {
  console.error("unknown scenario", scenario);
  process.exit(2);
}
console.log("PASS", scenario, checks);
