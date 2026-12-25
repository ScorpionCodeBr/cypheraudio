// Behaviour harness for the returning person's three cheap doors
// (cycle 51): the whole Continue list with when each place was
// left, newest arrivals first with their seal, and the bridge
// between the two searches. Runs the real site/app.js in a fresh
// VM context against a stub DOM (emulation, labelled as such --
// no real browser, no live network), tapping what a person taps.
// The stub status carries first_seen exactly as the real service
// sends it (seconds, or null); an older app sends no field at all.
// Usage: node tests/ui_return_harness.mjs <scenario>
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
  walk() {
    return this.children.flatMap((c) => [c, ...c.walk()]);
  }
  contains(el) { return this.walk().includes(el); }
  focus() { if (El.doc) El.doc.activeElement = this; this._focused = true; }
  getBoundingClientRect() { return { top: 500 }; }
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
    location: { hostname: options.public ? "scorpioncodebr.github.io" : "127.0.0.1", protocol: options.public ? "https:" : "http:", hash: "",
                href: "http://127.0.0.1:8765/site/" },
    history: { replaceState: () => {} },
    addEventListener: () => {},
    confirm: () => true,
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
  return { byId, audio, intervals, document, xhrs, window,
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
let note = "";
/* Noon today minus whole calendar days: "today" is today at any
   hour the test runs, and a day of skew is the allowance kept. */
const daysAgo = (n) => {
  const d = new Date(); d.setHours(12, 0, 0, 0); d.setDate(d.getDate() - n);
  return d;
};
const seen = (n) => Math.floor(daysAgo(n) / 1000);
const apiOf = (status) => (url) => {
  if (url === "/api/rede/status") {
    return reply(true, JSON.parse(JSON.stringify(status)));
  }
  throw new Error("unexpected api " + url);
};
const empty = { enabled: true, peers_online: 1, last_error: "",
                downloads: {}, works: [], curators: [], blocked_works: [] };
const order = (html, titles) => titles.map((t) => html.indexOf(t));
const ascending = (xs) => xs.every((x, i) => x >= 0 && (!i || xs[i - 1] < x));
const type = (page, id, text) => {
  const f = page.$(id); f.value = text; f.fire("input", { target: f });
};
const places = (ages) => Object.fromEntries(ages.map((age, i) =>
  [shelf[i].sha256, { pos: 60 + i, dur: 300,
                      at: age === null ? 0 : daysAgo(age).getTime() }]));

if (scenario === "continue_pt") {
  const ages = [0, 1, 7, 10, 40, 50, 60, 70, 80, null];
  const page = await loadSite({ api: apiOf(empty),
    storage: { "vox:shelf-resume:v1": places(ages) } });
  const list = page.$("continueList");
  const rows = () => list.children.filter((c) => c.className === "continue-row");
  const more = () => list.querySelectorAll("[data-continue-more]")[0];
  assert(rows().length === 6, "born closed at six: " + rows().length);
  assert(more() && more().textContent === "Mostrar todos os 10 lugares"
    && more().getAttribute("aria-expanded") === "false",
    "the true total, closed: " + (more() && more().textContent));
  const html = () => rows().map((r) => r.allHtml());
  assert(html()[0].includes(" · hoje"), "today named: " + html()[0]);
  assert(html()[1].includes(" · ontem"), "yesterday named");
  assert(html()[2].includes(" · há 7 dias"), "a week named: " + html()[2]);
  assert(html()[4].includes(daysAgo(40).toLocaleDateString("pt-BR")),
         "past a month, the short date: " + html()[4]);
  assert(!list.allHtml().includes(shelf[6].title_pt),
         "the seventh waits behind the button, not on screen");
  // The tap a person makes, with the focus a browser gives it.
  page.document.activeElement = more();
  more().click();
  assert(rows().length === 10, "every place: " + rows().length);
  assert(ascending(order(list.allHtml(),
      shelf.slice(0, 10).map((t) => t.title_pt.split(" — ")[0]))),
    "recency order intact, the 1970 stamp last");
  assert(!/1970|hoje|ontem|há \d+ dias/.test(html()[9]),
         "an absurd stamp says no when at all: " + html()[9]);
  assert(more().textContent === "Mostrar menos"
    && more().getAttribute("aria-expanded") === "true", "and back");
  assert(page.document.activeElement === more(),
         "focus stays on the button across the rebuild");
  // An unchanged poll neither rebuilds nor closes the open list.
  const drawn = list._version;
  page.intervals.forEach((fn) => fn()); await settle();
  assert(list._version === drawn && rows().length === 10,
         "the poll leaves the open list alone");
  more().click();
  assert(rows().length === 6
    && more().textContent === "Mostrar todos os 10 lugares", "closed again");
} else if (scenario === "continue_en_small") {
  const page = await loadSite({ api: apiOf(empty), lang: "en",
    storage: { "vox:shelf-resume:v1": places([0, 1, 7]) } });
  const list = page.$("continueList");
  assert(list.children.length === 3
    && !list.querySelectorAll("[data-continue-more]").length,
    "three places are today's screen, no button");
  const html = list.allHtml();
  assert(html.includes(" · today") && html.includes(" · yesterday")
    && html.includes(" · 7 days ago"), "EN when: " + html);
  assert(!/hoje|ontem|há/.test(html), "no PT left");
} else if (scenario === "recent_pt") {
  const status = { ...empty, works: [
    work("fa", { trust: "followed", title: "Seguida Velha", first_seen: seen(30) }),
    work("fb", { trust: "followed", title: "Seguida Nova", first_seen: seen(0) }),
    work("velha", { title: "Livro Velho", first_seen: seen(30) }),
    work("hoje", { title: "Livro de Hoje", first_seen: seen(0) }),
    work("sem", { title: "Livro Sem Carimbo", first_seen: null }),
    work("sete", { title: "Livro da Semana", first_seen: seen(7) }),
    work("torta", { title: "Livro Torto", first_seen: "ontem" }),
    work("ontem", { title: "Livro de Ontem", first_seen: seen(1) }),
    work("quinze", { title: "Livro da Quinzena", first_seen: seen(15) }),
    work("zero", { title: "Livro Zero", first_seen: 0 }),
  ] };
  const page = await loadSite({ api: apiOf(status) });
  const obras = () => page.$("redeObras").allHtml();
  assert(page.$("redeSortRow").hidden === false, "the order is offered");
  assert(page.$("redeSortAuthor").textContent === "Por autor"
    && page.$("redeSortRecent").textContent === "Chegaram por último"
    && page.$("redeSortAuthor").getAttribute("aria-pressed") === "true",
    "author order is the default, named");
  assert(ascending(order(obras(), ["Seguida Velha", "Seguida Nova",
      "Livro Velho", "Livro de Hoje", "Livro Sem Carimbo"])),
    "the server's order until asked");
  assert(obras().includes("chegou hoje") && obras().includes("chegou ontem")
    && obras().includes("chegou há 7 dias"), "seals inside a fortnight");
  assert((obras().match(/chegou/g) || []).length === 4,
         "15 and 30 days, absent and mangled wear no seal: " + obras());
  assert(obras().includes("Novos na rede (aguardando sua confiança)"),
         "the trust group keeps its name in this slice");
  page.$("redeSortRecent").click();
  assert(page.$("redeSortRecent").getAttribute("aria-pressed") === "true",
         "the chip says where you are");
  assert(ascending(order(obras(), ["Seguida Nova", "Seguida Velha",
      "Livro de Hoje", "Livro de Ontem", "Livro da Semana",
      "Livro da Quinzena", "Livro Velho", "Livro Sem Carimbo",
      "Livro Torto", "Livro Zero"])),
    "trust leads, arrivals inside it, stampless last and stable: "
      + order(obras(), ["Seguida Nova", "Livro de Hoje", "Livro Zero"]));
  // An unchanged poll keeps the order and rebuilds nothing.
  const box = page.$("redeObras"); const drawn = box._version;
  page.intervals.forEach((fn) => fn()); await settle();
  assert(box._version === drawn, "the poll does not reshuffle");
  // Search and arrivals compose.
  type(page, "redeSearch", "livro da");
  await new Promise((r) => setTimeout(r, 220));
  assert(ascending(order(obras(), ["Livro da Semana", "Livro da Quinzena"]))
    && !obras().includes("Livro de Hoje"), "filtered, still newest first");
  page.$("redeSortAuthor").click();
  assert(ascending(order(obras(), ["Livro da Semana", "Livro da Quinzena"])),
         "back to the server's order inside the same search");
} else if (scenario === "recent_page") {
  const works = Array.from({ length: 65 }, (_, i) => work("w" + i, {
    title: "Obra " + String(i).padStart(2, "0"),
    first_seen: seen(i === 64 ? 0 : 30) }));
  const page = await loadSite({ api: apiOf({ ...empty, works }) });
  const obras = () => page.$("redeObras").allHtml();
  assert(!obras().includes("Obra 64") && obras().includes("65 obras"),
         "yesterday's news starts past the page, total true");
  page.$("redeSortRecent").click();
  assert(obras().indexOf("Obra 64") >= 0
    && obras().indexOf("Obra 64") < obras().indexOf("Obra 00"),
    "ordered before the page is cut: the new one leads page one");
  assert((obras().match(/data-net-listen=/g) || []).length <= 60,
         "still a page of 60, never the whole catalog");
} else if (scenario === "recent_en_old") {
  const status = { ...empty, works: [
    work("a", { title: "Old Book", first_seen: seen(30) }),
    work("b", { title: "New Book", first_seen: seen(7) })] };
  const page = await loadSite({ api: apiOf(status), lang: "en" });
  assert(page.$("redeSortAuthor").textContent === "By author"
    && page.$("redeSortRecent").textContent === "Most recent first",
    "EN chips");
  assert(page.$("redeObras").allHtml().includes("arrived 7 days ago"),
         "EN seal");
  page.$("redeSortRecent").click();
  assert(ascending(order(page.$("redeObras").allHtml(),
                         ["New Book", "Old Book"])), "EN order");
  // An older app: no field, no control, no seal, the old order.
  const old = await loadSite({ api: apiOf({ ...empty, works: [
    work("a", { title: "Primeira" }), work("b", { title: "Segunda" })] }) });
  assert(old.$("redeSortRow").hidden === true,
         "no stamp, no promised order");
  assert(!old.$("redeObras").allHtml().includes("chegou"), "no seal invented");
  assert(ascending(order(old.$("redeObras").allHtml(),
                         ["Primeira", "Segunda"])), "today's list entire");
} else if (scenario === "bridge_pt") {
  const status = { ...empty, works: [
    work("c1", { title: "Dom Casmurro", author: "Machado de Assis" }),
    work("c2", { title: "Dom Casmurro, outra leitura", author: "Machado de Assis" }),
    work("b1", { title: "Bach na rede", author: "Alguém" }),
    work("x1", { title: "Tratado Distante", author: "Outra" })] };
  const page = await loadSite({ api: apiOf(status) });
  const bridge = () => page.$("shelf").querySelectorAll("[data-search-bridge]")[0];
  type(page, "shelfSearch", "casmurro");
  await new Promise((r) => setTimeout(r, 220));
  assert(page.$("shelf").allHtml().includes("Nenhuma música com esse nome"),
         "the shelf empty stays honest");
  assert(bridge() && bridge().textContent
      === "2 obras na rede com esse nome — ver na rede",
    "the exact count on the dead end: " + (bridge() && bridge().textContent));
  bridge().click();
  assert(page.$("redeSearch").value === "casmurro", "the words travel");
  const obras = page.$("redeObras").allHtml();
  assert(obras.includes("Dom Casmurro") && !obras.includes("Tratado Distante"),
         "the network list is already filtered: " + obras);
  assert(page.window.scrolls.length === 1, "and the page lands there");
  assert(page.document.activeElement === page.$("redeSearch"),
         "focus in the box the words went to");
  // Results on the shelf do not hide the network's one (singular),
  // and the count never borrows the network query left behind.
  type(page, "shelfSearch", "bach");
  await new Promise((r) => setTimeout(r, 220));
  assert(bridge() && bridge().textContent
      === "1 obra na rede com esse nome — ver na rede",
    "beside results too: " + (bridge() && bridge().textContent));
  type(page, "shelfSearch", "xyzzy-ninguem");
  await new Promise((r) => setTimeout(r, 220));
  assert(!bridge(), "zero on the network, no bridge");
  type(page, "shelfSearch", "");
  assert(!bridge(), "no words, no bridge");
  // Back across: the network finds nothing, the shelf has it.
  type(page, "redeSearch", "goldberg");
  await new Promise((r) => setTimeout(r, 220));
  const back = page.$("redeObras").querySelectorAll("[data-search-bridge]")[0];
  assert(back, "the way back is offered: " + page.$("redeObras").allHtml());
  assert(page.$("redeObras").allHtml()
      .includes("1 música na prateleira com esse nome — ver na prateleira"),
    "exact and singular");
  back.click();
  assert(page.$("shelfSearch").value === "goldberg"
    && page.$("shelf").allHtml().includes("Goldberg"),
    "landed on the shelf, the track on screen");
} else if (scenario === "bridge_absent") {
  // The public site never probes a network, and a local app whose
  // status has not answered changes nothing either.
  const pub = await loadSite({ public: true });
  type(pub, "shelfSearch", "casmurro");
  assert(!pub.$("shelf").querySelectorAll("[data-search-bridge]").length
    && pub.$("shelf").allHtml().includes("Nenhuma música"),
    "public site: today's empty, word for word");
  const down = await loadSite({ api: () => Promise.reject(new Error("down")) });
  type(down, "shelfSearch", "casmurro");
  assert(!down.$("shelf").querySelectorAll("[data-search-bridge]").length,
         "no status answered, no bridge invented");
  const en = await loadSite({ lang: "en", api: apiOf({ ...empty, works: [
    work("c1", { title: "Dom Casmurro" })] }) });
  type(en, "shelfSearch", "casmurro");
  await new Promise((r) => setTimeout(r, 220));
  const b = en.$("shelf").querySelectorAll("[data-search-bridge]")[0];
  assert(b && b.textContent
      === "1 work on the network with that name — see on the network",
    "EN bridge: " + (b && b.textContent));
} else if (scenario === "return_cost") {
  // 2,000 synthetic works (a full legal catalog), labelled: what a
  // shelf keystroke with the bridge count and the arrivals order
  // cost in this stub DOM -- the shape, not a phone.
  const works = Array.from({ length: 2000 }, (_, i) => work("w" + i, {
    title: "Obra Sintética " + i, author: "Autora " + (i % 90),
    first_seen: seen(i % 40) }));
  const page = await loadSite({ api: apiOf({ ...empty, works }) });
  const timed = (fn) => {
    const xs = [];
    for (let i = 0; i < 7; i++) {
      const t0 = performance.now(); fn(i); xs.push(performance.now() - t0);
    }
    return xs.sort((a, b) => a - b)[3];
  };
  const bridgeMs = timed((i) => type(page, "shelfSearch", "sintetica " + i));
  const t0 = performance.now();
  await new Promise((r) => setTimeout(r, 400));
  assert(!!page.$("shelf").querySelectorAll("[data-search-bridge]").length,
         "the count really ran, after the pause");
  const counted = performance.now() - t0;
  const sortMs = timed(() => {
    page.$("redeSortRecent").click(); page.$("redeSortAuthor").click();
  });
  note = "2,000 synthetic works, stub DOM: shelf keystroke with the "
    + "bridge armed " + bridgeMs.toFixed(1) + " ms median (the count "
    + "itself runs once, 150 ms after the last keystroke; bridge up "
    + "within " + counted.toFixed(0) + " ms of the wait); arrivals "
    + "order and back (60 cards each) " + sortMs.toFixed(1) + " ms";
} else {
  console.error("unknown scenario", scenario);
  process.exit(2);
}
console.log("PASS", scenario, checks, note);
