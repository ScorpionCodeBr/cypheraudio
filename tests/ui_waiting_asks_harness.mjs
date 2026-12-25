// Behaviour harness for waiting asks with no work to stand on
// (cycle 55): runs the real site/app.js in a fresh VM context
// against a stub DOM (emulation, labelled as such -- no real
// browser), tapping the same controls a person taps. The stub
// backend answers with the waiting_asks contract the real service
// sends (identity and reason; state still in download_intents);
// the Python tests of the backend prove the service produces it.
// VOX_APP_JS points the same harness at another app.js (the old
// one, to count what used to fail).
// Usage: node tests/ui_waiting_asks_harness.mjs <scenario>
// Prints "PASS <scenario> <checks> [note]" or exits non-zero.
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const shelf = JSON.parse(readFileSync(join(root, "site/shelf.json"), "utf8"));
const siteJs = process.env.VOX_APP_JS
  ? readFileSync(process.env.VOX_APP_JS, "utf8")
  : readFileSync(join(root, "site/app.js"), "utf8")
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
    document, window, navigator: {}, console, setTimeout, clearTimeout,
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

const CURATOR = "c".repeat(64);
const ask = (id, extra) => ({
  work_id: id, title: "Pedido " + id, author: "Autora " + id,
  language: "pt", license: "CC0", total_size_bytes: 1024,
  chapter_count: 3, curator: "", curator_name: "",
  why_hidden: "not_in_catalogs", name_from: "saved",
  saved_kind: "catalog", ...extra });
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

function waitingStatus() {
  return {
    enabled: true, peers_online: 1, last_error: "",
    downloads: { ativa: downloading(5, 40) },
    download_intents: {
      sumida: intent({ waiting_reason: "queue", queue_position: 2 }),
      ativa: intent({ active: true }),
      bloqueada: intent({ last_error_code: "blocked" }),
      antiga: intent({ state: "paused", waiting_reason: "paused" }),
    },
    waiting_asks: [
      ask("sumida", { title: "Obra que sumiu", author: "Autora Sumida" }),
      ask("ativa", { title: "Obra em voo", name_from: "manifest",
                     saved_kind: "" }),
      ask("bloqueada", { title: "Obra do curador bloqueado",
        why_hidden: "curator_blocked", curator: CURATOR,
        curator_name: "Curadora X", name_from: "catalog",
        saved_kind: "" }),
      ask("antiga", { title: "Obra abcdef123456…", author: "",
        why_hidden: "unknown", name_from: "fallback", saved_kind: "" }),
      /* Never drawn: a listed work again, and mangled rows. */
      ask("nova", { title: "Duplicada" }),
      { work_id: "torta", why_hidden: "talvez", title: "Torta" },
      { why_hidden: "unknown", title: "Sem id" },
      "nada",
    ],
    works: [
      work("seguida", { trust: "followed" }),
      work("nova"),
    ],
    curators: [{ public_key: CURATOR, name: "Curadora X",
                 trust: "blocked", works: 0 }],
    blocked_works: [],
  };
}
function waitingApi(status, calls) {
  return (url, init) => {
    if (url === "/api/rede/status") {
      return reply(true, JSON.parse(JSON.stringify(status)));
    }
    const body = JSON.parse((init && init.body) || "{}");
    calls.push([url, body]);
    if (url === "/api/rede/pausar-download") {
      status.download_intents[body.work_id] = intent(
        { state: "paused", waiting_reason: "paused" });
      return reply(true, { ok: true });
    }
    if (url === "/api/rede/cancelar-download") {
      delete status.download_intents[body.work_id];
      status.waiting_asks = (status.waiting_asks || []).filter(
        (a) => !a || a.work_id !== body.work_id);
      return reply(true, { ok: true, result: {} });
    }
    if (url === "/api/rede/baixar") {
      status.download_intents[body.work_id] = intent(
        { waiting_reason: "queue", queue_position: 1 });
      return reply(true, { ok: true });
    }
    if (url === "/api/rede/curador") {
      const c = status.curators.find((x) => x.public_key === body.public_key);
      if (c) c.trust = "new";
      return reply(true, { ok: true });
    }
    throw new Error("unexpected api " + url);
  };
}
const noWorkDoors = (button, id) => {
  for (const attr of ["data-net-listen", "data-net-details",
                      "data-net-bundle", "data-net-pin",
                      "data-net-remove", "data-net-block"]) {
    assert(!button(attr, id), "no " + attr + " on waiting ask " + id);
  }
};

if (scenario === "waiting_pt") {
  const status = waitingStatus();
  const calls = [];
  const page = await loadSite({ api: waitingApi(status, calls) });
  const { obras, button, tap } = helpers(page);
  const html = obras();
  const at = (t) => html.indexOf(t);
  assert(at("De curadores que você segue") >= 0
    && at("De curadores que você segue") < at("Pedidos seus esperando")
    && at("Pedidos seus esperando")
       < at("Novos na rede (aguardando sua confiança)"),
    "own asks after the followed, before discovery: " + html);
  assert(html.includes("4 pedidos esperando"),
         "true count, duplicates and mangled rows out");
  assert(!html.includes("Duplicada") && !html.includes("Torta")
    && !html.includes("Sem id"), "nothing drawn twice or mangled");
  assert(html.includes("Você pediu esta obra, mas ela não está mais nos "
    + "catálogos que este aparelho conhece. Eu guardo o seu pedido e "
    + "tento de novo quando alguém que a guarda aparecer — sem "
    + "promessa de quando, porque isso depende de quem estiver na "
    + "rede."), "exact PT not_in_catalogs");
  assert(html.includes("Você bloqueou o curador desta obra, então ela "
    + "saiu da lista e este pedido não vai baixar. Cancele o pedido, "
    + "ou desbloqueie o curador se mudou de ideia."),
    "exact PT curator_blocked");
  assert(html.includes("Este aparelho guarda um pedido antigo sem o "
    + "nome da obra. Você pode deixar esperando ou cancelar."),
    "exact PT unknown");
  assert(html.includes("Obra abcdef123456…"),
         "fallback name exactly as the backend sent it");
  assert((html.match(/Nome como estava no catálogo quando você pediu\./g)
          || []).length === 1,
         "saved-catalog note only on the saved catalog name");
  assert(html.includes("Na fila para baixar (posição 2)"),
         "the intent's own state line, reused");
  assert(html.includes("Baixando blocos verificados: 5/40"),
         "a moving ask keeps the progress line");
  assert(html.includes("Download pausado por você."), "paused line");
  assert(!html.includes("Parei de tentar esta obra"),
         "no retry invited on a blocked curator's ask");
  for (const id of ["sumida", "ativa", "bloqueada", "antiga"]) {
    noWorkDoors(button, id);
  }
  assert(!!button("data-net-pause", "sumida")
    && !!button("data-net-cancel", "sumida")
    && !button("data-net-download", "sumida"), "queued doors");
  assert(!!button("data-net-pause", "ativa")
    && !!button("data-net-cancel", "ativa")
    && !button("data-net-download", "ativa"), "active doors");
  assert(!!button("data-net-download", "antiga")
    && !!button("data-net-cancel", "antiga")
    && !button("data-net-pause", "antiga"), "paused: continue and cancel");
  assert(!!button("data-net-cancel", "bloqueada")
    && !button("data-net-download", "bloqueada")
    && !button("data-net-pause", "bloqueada"),
    "blocked curator: cancel, never continue");
  const unblock = page.buttons("data-curator").find((b) =>
    (b.getAttribute("aria-label") || "").startsWith("Desbloquear o curador"));
  assert(!!unblock && unblock.getAttribute("data-curator") === CURATOR
    && unblock.getAttribute("data-acao") === "desbloquear",
    "the curator row's own unblock door, on the card");

  // Real doors, real routes: pause a queued ask, continue a paused
  // one, cancel the blocked one away, unblock through the shortcut.
  tap("data-net-pause", "sumida"); await settle();
  assert(calls.some(([u, b]) => u === "/api/rede/pausar-download"
    && b.work_id === "sumida"), "pause route: " + JSON.stringify(calls));
  assert(!!button("data-net-download", "sumida"), "paused, continuable");
  tap("data-net-download", "antiga"); await settle();
  assert(calls.some(([u, b]) => u === "/api/rede/baixar"
    && b.work_id === "antiga"), "continue is the old download route");
  unblock.click(); await settle();
  assert(calls.some(([u, b]) => u === "/api/rede/curador"
    && b.public_key === CURATOR && b.acao === "desbloquear"),
    "unblock route: " + JSON.stringify(calls));
  tap("data-net-cancel", "bloqueada"); await settle();
  assert(calls.some(([u, b]) => u === "/api/rede/cancelar-download"
    && b.work_id === "bloqueada"), "cancel route");
  assert(!obras().includes("Obra do curador bloqueado"),
         "cancelled ask leaves the screen");
} else if (scenario === "waiting_en") {
  const status = waitingStatus();
  const page = await loadSite({ api: waitingApi(status, []), lang: "en" });
  const { obras, button } = helpers(page);
  const html = obras();
  assert(html.includes("Your waiting asks")
    && html.indexOf("From curators you follow")
       < html.indexOf("Your waiting asks")
    && html.indexOf("Your waiting asks")
       < html.indexOf("New on the network"), "EN group, same place");
  assert(html.includes("You asked for this work, but it is no longer in "
    + "the catalogs this device knows. I keep your ask and try again "
    + "when someone who holds it shows up — no promise of when, "
    + "because that depends on who is on the network."),
    "exact EN not_in_catalogs");
  assert(html.includes("You blocked this work&#39;s curator, so it left the "
    + "list and this ask will not download. Cancel the ask, or "
    + "unblock the curator if you changed your mind."),
    "exact EN curator_blocked");
  assert(html.includes("This device holds an old ask without the work&#39;s "
    + "name. You can leave it waiting or cancel it."), "exact EN unknown");
  assert(html.includes("Name as the catalog had it when you asked."),
         "EN saved note");
  assert(html.includes("In line to download (position 2)"),
         "EN state line reused");
  assert(!/Pedidos seus|Você pediu|bloqueou o curador|pedido antigo/
           .test(html), "no PT left in the group");
  assert(!!button("data-net-cancel", "bloqueada")
    && !button("data-net-download", "bloqueada"), "EN blocked doors");
} else if (scenario === "waiting_old") {
  // No field (older app) and an empty field draw today's screen,
  // byte for byte the same network list.
  const base = waitingStatus();
  delete base.waiting_asks;
  const old = await loadSite({ api: waitingApi(base, []) });
  const emptyStatus = waitingStatus();
  emptyStatus.waiting_asks = [];
  const empty = await loadSite({ api: waitingApi(emptyStatus, []) });
  assert(helpers(old).obras() === helpers(empty).obras(),
         "absent field is exactly an empty one");
  assert(!helpers(old).obras().includes("Pedidos seus esperando"),
         "no group promised by an older app");
  assert(helpers(old).obras().includes("Novos na rede"),
         "today's groups stand");
} else if (scenario === "waiting_search") {
  const status = waitingStatus();
  const page = await loadSite({ api: waitingApi(status, []) });
  const { obras } = helpers(page);
  const type = async (text) => {
    const f = page.$("redeSearch");
    f.value = text; f.fire("input", { target: f });
    await wait(230); await settle();
  };
  await type("sumiu");
  assert(obras().includes("Obra que sumiu")
    && obras().includes("Pedidos seus esperando"),
    "the ask is found by its title: " + obras());
  assert(!obras().includes("Nada na rede com esse nome"),
         "no nothing-found over a visible ask");
  assert((page.$("redeSearchStatus").textContent || "")
           .includes("1 pedido esperando"),
         "the count includes it: "
           + page.$("redeSearchStatus").textContent);
  await type("abcdef123456");
  assert(obras().includes("Obra abcdef123456…"),
         "found by the fallback name too");
  await type("bloqueada");
  assert(obras().includes("Obra do curador bloqueado"),
         "found by id and title words");
  await type("");
  assert(obras().includes("4 pedidos esperando"), "clearing restores all");
} else if (scenario === "waiting_key") {
  const status = waitingStatus();
  const page = await loadSite({ api: waitingApi(status, []) });
  const { obras, poll } = helpers(page);
  const box = page.$("redeObras");
  const drawn = box._version;
  status.waiting_asks[0].chapter_count = 99; /* never shown */
  await poll();
  assert(box._version === drawn,
         "an unchanged poll repaints nothing");
  status.waiting_asks[0].why_hidden = "unknown";
  await poll();
  assert(box._version !== drawn
    && obras().includes("pedido antigo sem o nome"),
    "a changed reason repaints, with the new words");
  const again = box._version;
  status.waiting_asks[0].title = "Nome resolvido depois";
  await poll();
  assert(box._version !== again
    && obras().includes("Nome resolvido depois"),
    "a changed resolved title repaints");
} else if (scenario === "waiting_xss") {
  const status = waitingStatus();
  status.waiting_asks = [ask("hostil", {
    title: '<img src=x onerror="pwn()">',
    author: '"><script>pwn()</script>' })];
  status.download_intents = { hostil: intent(
    { waiting_reason: "queue", queue_position: 1 }) };
  const page = await loadSite({ api: waitingApi(status, []) });
  const html = helpers(page).obras();
  assert(!html.includes("<img") && !html.includes("<script"),
         "no live markup from a saved name: " + html);
  assert(html.includes("&lt;img src=x onerror=&quot;pwn()&quot;&gt;"),
         "the hostile title stands as escaped text");
} else if (scenario === "waiting_cost") {
  // 200 waiting asks (the intent ceiling): a page of 60 with the
  // true total, what an unchanged poll (the key alone) and a
  // transition repaint cost in this stub DOM -- emulation, so the
  // shape, not a phone.
  const status = { enabled: true, peers_online: 1, last_error: "",
    downloads: {}, download_intents: {}, works: [], waiting_asks: [],
    curators: [], blocked_works: [] };
  for (let i = 0; i < 200; i++) {
    const id = "pedido" + String(i).padStart(3, "0");
    status.waiting_asks.push(ask(id));
    status.download_intents[id] = intent(
      { waiting_reason: "queue", queue_position: i + 1 });
  }
  const page = await loadSite({ api: waitingApi(status, []) });
  const html = helpers(page).obras();
  assert(html.includes("200 pedidos esperando"), "true total in the head");
  assert((html.match(/data-net-cancel=/g) || []).length === 60,
         "a page of 60 cards, never 200 at once");
  const walk = (el) => [el, ...el.children.flatMap(walk)];
  const more = walk(page.$("redeObras")).find(
    (el) => el.attrs && el.attrs["data-net-more"] === "waiting");
  assert(!!more && more.textContent.includes("60 de 200 pedidos esperando"),
         "show-more says how much of the true total is on screen: "
           + (more && more.textContent));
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
    status.waiting_asks[0].title = "Pedido " + i; });
  assert(box._version !== before, "transitions really repainted");
  assert(calm < 100, "an unchanged poll stays cheap: " + calm + " ms");
  status.waiting_asks = [];
  status.download_intents = {};
  await run(1, null);
  const calmBare = await run(50, null);
  note = "200 waiting asks, stub DOM, 60 cards drawn: unchanged poll "
    + calm.toFixed(2) + " ms with them vs " + calmBare.toFixed(2)
    + " ms with none; transition repaint " + repaint.toFixed(2) + " ms";
} else {
  console.error("unknown scenario", scenario);
  process.exit(2);
}
console.log("PASS", scenario, checks, note);
