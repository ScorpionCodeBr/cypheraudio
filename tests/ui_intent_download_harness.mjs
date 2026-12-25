// Behaviour harness for a remembered download ask on its card
// (queue, network off, retry, paused, no room): runs the real
// site/app.js in a fresh VM context against a stub DOM (emulation,
// labelled as such -- no real browser), tapping the same controls
// a person taps. The stub backend answers with the download_intents
// contract the real service sends; the Python tests of the backend
// prove the service itself produces them.
// Usage: node tests/ui_intent_download_harness.mjs <scenario>
// Prints "PASS <scenario> <checks> [note]" or exits non-zero.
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

const intent = (extra) => ({
  state: "wanted", origin: "person", asked_at: 1760000000,
  attempts: 1, next_try_at: null, last_error_code: null,
  queue_position: null, active: false, waiting_reason: null,
  ...extra });
const pad = (n) => String(n).padStart(2, "0");
const hhmm = (dt) => pad(dt.getHours()) + ":" + pad(dt.getMinutes());
let note = "";
const LISTEN_ID = "e".repeat(64); /* waits remember real ids only */

/* Every waiting reason at once, in one language. The retry hour is
   built in local time here and read back off the card, so a UTC
   leak or a wrong day fails in any timezone the test runs in. */
function intentStatus() {
  const soon = new Date(Date.now() + 2 * 3600 * 1000);
  const tomorrow = new Date(); tomorrow.setDate(tomorrow.getDate() + 1);
  tomorrow.setHours(9, 5, 0, 0);
  return { soon, tomorrow, status: {
    enabled: true, peers_online: 1, last_error: "",
    downloads: {
      ativo: downloading(37, 412),
      // The scary old ending, still in the status beside the retry.
      tenta: { done: 37, total: 412, finished: true, cancelling: false,
               cancelled: false,
               error: "Nenhum aparelho ligado está servindo esta obra agora." },
    },
    download_intents: {
      fila: intent({ waiting_reason: "queue", queue_position: 3 }),
      semrede: intent({ waiting_reason: "network_off" }),
      tenta: intent({ waiting_reason: "retry", attempts: 2,
                      last_error_code: "unavailable",
                      next_try_at: Math.floor(soon / 1000) }),
      amanha: intent({ waiting_reason: "retry",
                       next_try_at: Math.floor(tomorrow / 1000) }),
      pausada: intent({ state: "paused", waiting_reason: "paused" }),
      semespaco: intent({ waiting_reason: "no_space" }),
      ativo: intent({ active: true }),
      torta: { state: "talvez", waiting_reason: "queue" },
      local: intent({ waiting_reason: "queue", queue_position: 1 }),
    },
    works: [
      work("fila", { chunks_held: 37, chunks_total: 412 }),
      work("semrede"), work("tenta", { chunks_held: 37, chunks_total: 412 }),
      work("amanha"),
      work("pausada", { chunks_held: 37, chunks_total: 412 }),
      work("semespaco", { chunks_held: 37, chunks_total: 412 }),
      work("ativo"), work("torta"), work(LISTEN_ID),
      work("local", { trust: "followed", local: true, pinned: true }),
    ],
    curators: [], blocked_works: [],
  } };
}
function intentApi(status, calls) {
  return (url, init) => {
    if (url === "/api/rede/status") {
      return reply(true, JSON.parse(JSON.stringify(status)));
    }
    const body = JSON.parse((init && init.body) || "{}");
    calls.push([url, body]);
    if (url === "/api/rede/pausar-download") {
      delete status.downloads[body.work_id];
      status.download_intents[body.work_id] = intent(
        { state: "paused", waiting_reason: "paused" });
      return reply(true, { ok: true });
    }
    if (url === "/api/rede/cancelar-download") {
      delete status.downloads[body.work_id];
      delete status.download_intents[body.work_id];
      return reply(true, { ok: true, result: {} });
    }
    if (url === "/api/rede/baixar") {
      status.download_intents[body.work_id] = intent(
        body.origin === "listen"
          ? { waiting_reason: "retry", origin: "listen",
              next_try_at: Math.floor(Date.now() / 1000) + 3600 }
          : { waiting_reason: "queue", queue_position: 2 });
      return reply(true, { ok: true });
    }
    throw new Error("unexpected api " + url);
  };
}

if (scenario === "intent_pt") {
  const { soon, tomorrow, status } = intentStatus();
  const calls = [];
  const page = await loadSite({ api: intentApi(status, calls) });
  const { obras, button, tap, poll } = helpers(page);
  const html = obras();
  assert(html.includes("Na fila para baixar (posição 3) — baixo uma "
    + "obra de cada vez, para a conexão ruim não derrubar todas. "
    + "Pode fechar o VOX: eu lembro. Já aqui: 37 de 412 blocos (8%)."),
    "queue line carries the blocks, one line only: " + html);
  assert(!html.includes("nada se perdeu"),
         "no stacked partial line under a remembered ask");
  assert(html.includes("Você pediu esta obra; ela baixa quando você "
    + "ligar a rede. Pode fechar o VOX: eu lembro."), "network off");
  const sameDay = soon.getDate() === new Date().getDate()
    && soon.getMonth() === new Date().getMonth();
  assert(html.includes("Quem guarda não respondeu agora. Tento de novo "
    + "sozinho " + (sameDay ? "às " + hhmm(soon)
      : "em " + pad(soon.getDate()) + "/" + pad(soon.getMonth() + 1)
        + ", às " + hhmm(soon))
    + " — o que já baixou está guardado. Pode fechar o VOX."),
    "retry at the local hour " + hhmm(soon) + ": " + html);
  assert(!html.includes("Nenhum aparelho ligado"),
         "the calm retry outranks the old scary error");
  assert(html.includes("sozinho em " + pad(tomorrow.getDate()) + "/"
    + pad(tomorrow.getMonth() + 1) + ", às 09:05 —"),
    "another day names the date");
  assert(html.includes("Download pausado por você. Os blocos já "
    + "baixados ficam; continue quando quiser. Já aqui: 37 de 412"),
    "paused with what stayed");
  assert(html.includes("Sem espaço na prateleira para esta obra agora, "
    + "então parei sem apagar nada seu. Remova obras ou blocos "
    + "parciais que você não quer guardar e toque em Continuar."),
    "no room, no invented numbers, a door named");
  assert(!!button("data-net-remove", "semespaco"),
         "the partial really is removable from that card");
  assert(html.includes("Baixando blocos verificados: 37/412 · 8%"),
         "moving blocks keep the old progress line");
  assert((html.match(/Na fila para baixar/g) || []).length === 1,
         "a mangled ask and a local work say nothing");

  // Doors: Pause while moving or waiting, Continue when paused or
  // out of room, Cancel on every ask, no Download beside a queue.
  for (const id of ["ativo", "fila", "semrede", "tenta"]) {
    assert(!!button("data-net-pause", id), "pause on " + id);
    assert(!!button("data-net-cancel", id), "cancel on " + id);
    assert(!button("data-net-download", id), "no second ask on " + id);
  }
  assert(!!button("data-net-download", "pausada")
    && !!button("data-net-cancel", "pausada")
    && !button("data-net-pause", "pausada"), "paused doors");
  assert(!!button("data-net-download", "semespaco"), "continue after room");
  assert(html.includes(">Pausar</button>")
    && html.includes(">Continuar</button>"), "short PT words");
  assert(!!button("data-net-download", "torta")
    && !button("data-net-pause", "torta"), "mangled ask, old card");

  // Calm repaint: moving blocks and unseen fields (attempts) never
  // rebuild the cards; a real transition does.
  const box = page.$("redeObras");
  const drawn = box._version;
  status.downloads.ativo.done = 38;
  status.download_intents.tenta.attempts = 3;
  await poll();
  assert(box._version === drawn,
         "a poll with no transition repaints nothing");
  status.download_intents.fila.queue_position = 2;
  await poll();
  assert(box._version !== drawn && obras().includes("(posição 2)"),
         "a moved queue place repaints once, with the new place");

  // Pause the moving one: one call for a double tap, the backend's
  // paused state on the card, Continue already there.
  const b = tap("data-net-pause", "ativo"); b.click();
  await settle();
  assert(calls.filter(([u]) => u === "/api/rede/pausar-download").length
    === 1, "one pause sent: " + JSON.stringify(calls));
  assert(calls[0][1].work_id === "ativo", "pause names the work");
  assert(!!button("data-net-download", "ativo")
    && !button("data-net-pause", "ativo"), "paused, continuable");

  // Continue is the download door that already existed; the queue
  // line speaks, with no extra "requested" word stacked on it.
  tap("data-net-download", "pausada");
  await settle();
  assert(calls.some(([u, body]) => u === "/api/rede/baixar"
    && body.work_id === "pausada" && !("origin" in body)),
    "continue posts the old download, no origin invented");
  assert(!obras().includes("Download pedido"),
         "the queue line is the whole answer");

  // Cancel forgets a queued ask, not only a moving download.
  tap("data-net-cancel", "fila");
  await settle();
  assert(calls.some(([u, body]) => u === "/api/rede/cancelar-download"
    && body.work_id === "fila"), "cancel reaches the queue");
  assert(!button("data-net-pause", "fila")
    && !!button("data-net-download", "fila"), "forgotten, askable again");
  assert(obras().includes("nada se perdeu"),
         "its blocks go back to the plain partial line");

  // Listen that downloads says so, and a retry ends the fast wait
  // instead of polling for hours (the card line carries it).
  tap("data-net-listen", LISTEN_ID);
  await settle(); await settle();
  assert(calls.some(([u, body]) => u === "/api/rede/baixar"
    && body.work_id === LISTEN_ID && body.origin === "listen"),
    "listen origin sent: " + JSON.stringify(calls));
  assert(obras().includes("Tento de novo sozinho às")
    || obras().includes("Tento de novo sozinho em"),
    "the listen card shows the retry");
  // And when that retry lands hours later, the arrival notice is
  // still owed: ending the fast poll never forgot the Listen ask.
  delete status.download_intents[LISTEN_ID];
  status.works.find((w) => w.work_id === LISTEN_ID).local = true;
  await poll();
  assert(obras().includes("já chegou e foi verificada"),
         "arrival noticed after the retry: " + obras());
} else if (scenario === "intent_en") {
  const { tomorrow, status } = intentStatus();
  const calls = [];
  const page = await loadSite({ api: intentApi(status, calls), lang: "en" });
  const { obras, button, tap } = helpers(page);
  const html = obras();
  assert(html.includes("In line to download (position 3) — I download "
    + "one work at a time, so a bad connection does not bring them "
    + "all down. You can close VOX: I will remember. Already here: "
    + "37 of 412 blocks (8%)."), "EN queue: " + html);
  assert(html.includes("You asked for this work; it downloads when you "
    + "switch the network on."), "EN network off");
  assert(html.includes("Whoever holds it did not answer just now. I "
    + "will try again by myself on " + pad(tomorrow.getMonth() + 1)
    + "/" + pad(tomorrow.getDate()) + ", at 09:05 —"),
    "EN retry, EN date order");
  assert(html.includes("Download paused by you. The blocks already "
    + "downloaded stay; continue whenever you like."), "EN paused");
  assert(html.includes("No room on the shelf for this work right now, "
    + "so I stopped without deleting anything of yours."),
    "EN no room");
  assert(html.includes(">Pause</button>")
    && html.includes(">Continue</button>"), "EN doors");
  assert(!/Na fila|Pausar|blocos|Você|fechar o VOX/.test(html),
         "no PT left: " + html);
  tap("data-net-pause", "fila");
  await settle();
  assert(calls[0][0] === "/api/rede/pausar-download", "EN pause route");
  assert(!!button("data-net-download", "fila"), "EN paused, continuable");
} else if (scenario === "intent_old_app") {
  // No download_intents at all: byte for byte the old card -- the
  // error speaks, the partial line stands, no Pause is promised.
  const status = {
    enabled: true, peers_online: 1, last_error: "",
    downloads: {
      ativo: downloading(37, 412),
      erro: { done: 37, total: 412, finished: true, cancelling: false,
              cancelled: false, error: "Ninguém serve agora." },
    },
    works: [work("ativo"),
            work("erro", { chunks_held: 37, chunks_total: 412 }),
            work("parada", { chunks_held: 3, chunks_total: 9 })],
    curators: [], blocked_works: [],
  };
  const page = await loadSite({ api: intentApi(status, []) });
  const { obras, button } = helpers(page);
  const html = obras();
  assert(html.includes("Ninguém serve agora."), "old error still speaks");
  assert(html.includes("Você já tem 37 de 412 blocos (8%) neste "
    + "aparelho — nada se perdeu."), "old partial line, word for word");
  assert(html.includes("Continuar o download"), "old resume label");
  assert(!html.includes("data-net-pause") && !html.includes("Na fila"),
         "no door an old app cannot serve");
  assert(!!button("data-net-cancel", "ativo")
    && !button("data-net-download", "ativo"), "old moving card");
} else if (scenario === "intent_cost") {
  // 200 remembered asks (the backend ceiling) over 200 works: what
  // an unchanged poll (the key alone) and a transition repaint cost
  // in this stub DOM -- emulation, so the shape, not a phone.
  const status = { enabled: true, peers_online: 1, last_error: "",
    downloads: {}, download_intents: {}, works: [],
    curators: [], blocked_works: [] };
  for (let i = 0; i < 200; i++) {
    const id = "obra" + String(i).padStart(3, "0");
    status.works.push(work(id, { chunks_held: 37, chunks_total: 412 }));
    status.download_intents[id] = intent(
      { waiting_reason: "queue", queue_position: i + 1 });
  }
  const page = await loadSite({ api: intentApi(status, []) });
  const flush = async () => {
    for (let i = 0; i < 12; i++) await Promise.resolve();
    await new Promise((r) => setTimeout(r, 0));
  };
  const run = async (n, change) => {
    const t0 = performance.now();
    for (let i = 0; i < n; i++) {
      if (change) change(i);
      page.intervals.forEach((fn) => fn());
      await flush();
    }
    return (performance.now() - t0) / n;
  };
  const calm = await run(50, null);
  const box = page.$("redeObras");
  const before = box._version;
  const repaint = await run(10, (i) => {
    status.download_intents.obra000.queue_position = i + 2; });
  assert(box._version !== before, "transitions really repainted");
  assert(calm < 100, "an unchanged poll stays cheap: " + calm + " ms");
  /* The same 200 works with no asks at all, so the delta -- not the
     stub DOM's own quadratic button hunt -- is what is read. */
  delete status.download_intents;
  await run(1, null);
  const calmBare = await run(50, null);
  const repaintBare = await run(10, (i) => {
    status.works[0].title = "Obra " + i; });
  note = "200 works, stub DOM, 60 cards drawn: unchanged poll "
    + calm.toFixed(2) + " ms with 200 asks vs " + calmBare.toFixed(2)
    + " ms without; transition repaint " + repaint.toFixed(2)
    + " vs " + repaintBare.toFixed(2) + " ms";
} else {
  console.error("unknown scenario", scenario);
  process.exit(2);
}
console.log("PASS", scenario, checks, note);
