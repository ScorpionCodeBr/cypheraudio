// Behaviour harness for cancelling a network download from its card:
// runs the real site/app.js in a fresh VM context against a stub DOM
// (emulation, labelled as such -- no real browser), tapping the same
// controls a person taps. The stub backend answers with the states
// the real service sends (downloading, cancelling, cancelled); the
// Python tests prove the service itself produces them.
// Usage: node tests/ui_cancel_download_harness.mjs <scenario>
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

if (scenario === "cancel_card") {
  const status = {
    enabled: true, peers_online: 2, last_error: "",
    downloads: {
      "a-baixando": downloading(2, 8),
      // An older local app: progress, but no cancelled field, so
      // it cannot cancel and must not be dressed as if it could.
      "b-antiga": { done: 2, total: 10 },
      "d-local": stopped(8, 8),
      "f-erro": downloading(1, 5),
    },
    works: [
      work("a-baixando"), work("b-antiga"), work("c-parada"),
      work("d-local", { trust: "followed", local: true, pinned: true }),
      work("e-ouvir"), work("f-erro"),
    ],
    curators: [], blocked_works: [],
  };
  const calls = [];
  let statusCalls = 0;
  let ouvirPolls = 0;
  const api = (url, init) => {
    if (url === "/api/rede/status") {
      statusCalls++;
      const dl = status.downloads["e-ouvir"];
      if (dl && !dl.finished) {
        ouvirPolls++;
        if (ouvirPolls >= 3) status.downloads["e-ouvir"] = stopped(1, 6);
      }
      return reply(true, JSON.parse(JSON.stringify(status)));
    }
    const body = JSON.parse((init && init.body) || "{}");
    calls.push([url, body.work_id]);
    if (url === "/api/rede/cancelar-download") {
      if (body.work_id === "f-erro") {
        return reply(false, { erro: "Obra inválida." });
      }
      status.downloads[body.work_id].cancelling = true;
      return reply(true, { ok: true,
                           result: { cancelling: true } });
    }
    if (url === "/api/rede/baixar") {
      status.downloads[body.work_id] = downloading(0, 6);
      return reply(true, { ok: true });
    }
    throw new Error("unexpected api " + url);
  };
  const page = await loadSite({ api });
  const { obras, button, tap, poll } = helpers(page);

  // 1. Only a work really downloading, on a backend that can
  // cancel, offers Cancel -- and it takes Download's place.
  assert(obras().includes("Baixando blocos verificados: 2/8"),
         "progress on the card");
  assert(obras().includes("Cancelar download"), "cancel word in PT");
  assert(!!button("data-net-cancel", "a-baixando"), "cancel button");
  assert(!button("data-net-download", "a-baixando"),
         "no second Download beside Cancel");
  assert(!button("data-net-cancel", "b-antiga"),
         "old backend promises no cancel");
  assert(!!button("data-net-download", "b-antiga"),
         "old backend keeps its old card");
  assert(!button("data-net-cancel", "c-parada"),
         "nothing downloading, nothing to cancel");
  assert(!button("data-net-cancel", "d-local"),
         "a local work offers no cancel");
  assert(!obras().includes("Download cancelado"),
         "a work already here wears no cancelled line");

  // 2. The hurried double tap sends one cancel; the card answers
  // "cancelling" at once, with neither button to wonder about.
  const b = tap("data-net-cancel", "a-baixando");
  b.click();
  await settle();
  assert(calls.filter(([u]) => u === "/api/rede/cancelar-download")
           .length === 1, "one cancel sent, not two: " + calls);
  assert(calls[0][1] === "a-baixando", "cancel names the work");
  assert(obras().includes("Cancelando o download"),
         "cancelling spoken on the card: " + obras());
  assert(!button("data-net-cancel", "a-baixando")
         && !button("data-net-download", "a-baixando"),
         "neither button while the cancel lands");

  // 3. The download really stops: cancelled, with what stayed,
  // Download already back -- and the 5-second poll keeps it all
  // standing instead of erasing it or reviving "baixando".
  status.downloads["a-baixando"] = stopped(2, 8);
  await poll();
  assert(obras().includes("Download cancelado. Os blocos já "
         + "verificados (2/8 · 25%) ficaram guardados"),
         "cancelled with the kept blocks: " + obras());
  assert(obras().includes("continua de onde parou"),
         "resume promised only because it is real");
  assert(!obras().includes("Baixando blocos verificados: 2/8"),
         "not stuck on downloading");
  assert(!!button("data-net-download", "a-baixando"),
         "Download back for whenever");
  assert(!button("data-net-cancel", "a-baixando"), "cancel gone");
  await poll();
  assert(obras().includes("Download cancelado"),
         "poll does not erase the cancelled line");

  // 4. A refused cancel speaks on its own card and leaves the
  // button usable again, never a dead control.
  tap("data-net-cancel", "f-erro");
  await settle();
  assert(obras().includes("Obra inválida."),
         "refusal on the card: " + obras());
  assert(!!button("data-net-cancel", "f-erro"),
         "cancel offered again after a refusal");

  // 5. Listen tapped, then the download cancelled under it: the
  // wait ends instead of polling forever for a stopped download.
  tap("data-net-listen", "e-ouvir");
  for (let i = 0; i < 40 && !obras().includes("(1/6 · 16%)"); i++) {
    await settle(); /* the wait polls on timers; meet it, do not race it */
  }
  assert(obras().includes("Download cancelado. Os blocos já "
         + "verificados (1/6 · 16%)"), "listen card shows the cancel: " + obras() + " calls=" + statusCalls);
  assert(!obras().includes("Baixando para tocar"),
         "waiting word stepped aside");
  const settledCalls = statusCalls;
  await settle();
  assert(statusCalls === settledCalls,
         "the listen wait really ended: " + statusCalls
         + " vs " + settledCalls);
} else if (scenario === "cancel_card_en") {
  const status = {
    enabled: true, peers_online: 1, last_error: "",
    downloads: { "a-baixando": downloading(2, 8) },
    works: [work("a-baixando")], curators: [], blocked_works: [],
  };
  const api = (url, init) => {
    if (url === "/api/rede/status") {
      return reply(true, JSON.parse(JSON.stringify(status)));
    }
    const body = JSON.parse((init && init.body) || "{}");
    if (url === "/api/rede/cancelar-download") {
      status.downloads[body.work_id].cancelling = true;
      return reply(true, { ok: true, result: { cancelling: true } });
    }
    throw new Error("unexpected api " + url);
  };
  const page = await loadSite({ api, lang: "en" });
  const { obras, button, tap, poll } = helpers(page);
  assert(obras().includes("Downloading verified blocks: 2/8"),
         "EN progress");
  assert(obras().includes("Cancel download"), "EN cancel button");
  tap("data-net-cancel", "a-baixando");
  await settle();
  assert(obras().includes("Canceling the download"),
         "EN cancelling: " + obras());
  status.downloads["a-baixando"] = stopped(2, 8);
  await poll();
  assert(obras().includes("Download canceled. The blocks already "
         + "verified (2/8 · 25%) stay stored"), "EN cancelled: " + obras());
  assert(!!button("data-net-download", "a-baixando"),
         "EN Download back");
  assert(!obras().includes("Cancelar"), "no PT left in the EN card");
} else {
  console.error("unknown scenario", scenario);
  process.exit(2);
}
console.log("PASS", scenario, checks);
