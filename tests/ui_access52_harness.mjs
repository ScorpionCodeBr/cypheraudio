// Behaviour harness for cycle 52's accessibility cheap doors: every
// control named with what it acts on, focus that never falls to BODY
// when a list redraws, live regions that speak only on a real change,
// clearing the whole history in one gesture (tombstones included),
// and the player's measured scroll room. Runs the real site/app.js in
// a fresh VM context against a stub DOM (emulation, labelled: no real
// browser, no screen reader, no live network; a "mutation" here is a
// textContent write counted by the stub, which is what a browser
// would report to a MutationObserver). The stub memory endpoint only
// records what the page sends; the backend's merge has its own tests.
// Usage: node tests/ui_access52_harness.mjs <scenario>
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
  contains(el) {
    return this.walk().includes(el)
      || [this, ...this.walk()].some((e) => e._made && e._made.has(el));
  }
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
  vm.runInContext(siteJs, ctx, { filename: "site/app.js" });
  await settle();
  return { byId, audio, intervals, document, xhrs, window,
           storage: ctx.localStorage,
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
const type = (page, id, text) => {
  const f = page.$(id); f.value = text; f.fire("input", { target: f });
};
const poll = async (page) => {
  page.intervals.forEach((fn) => fn()); await settle();
};
const id = (c) => c.repeat(64);
const placesOf = (n) => Object.fromEntries(shelf.slice(0, n).map((t, i) =>
  [t.sha256, { pos: 60 + i, dur: 300, at: Date.now() - i * 1000 }]));

if (scenario === "names_pt") {
  const hostile = 'Livro "><script>alert(1)</script>';
  const status = { ...empty, bundles: true, work_details: true,
    bundle_max_bytes: 10 ** 9,
    works: [
      work(id("a"), { title: "Dom Casmurro" }),
      work(id("b"), { title: "Memórias Póstumas", trust: "followed",
                      local: true, pinned: true }),
      work(id("c"), { title: "Livro Andando" }),
      work(id("d"), { title: "Livro Pausado" }),
      work(id("e"), { title: "Livro Parcial", chunks_held: 3,
                      chunks_total: 9 }),
      work(id("f"), { title: hostile }),
    ],
    downloads: { [id("c")]: { done: 45, total: 4000, cancelled: false } },
    download_intents: {
      [id("c")]: { state: "wanted" },
      [id("d")]: { state: "paused" } },
    curators: [
      { public_key: id("1"), name: "Curadora Um", trust: "new", works: 2 },
      { public_key: id("2"), name: "Curadora Dois", trust: "followed", works: 3 },
      { public_key: id("3"), name: "Curadora Três", trust: "blocked", works: 1 }],
    blocked_works: [{ work_id: id("9"), title: "Livro Bloqueado",
                      author: "Alguém" }] };
  const page = await loadSite({ api: apiOf(status) });
  const html = page.$("redeObras").allHtml()
    + page.$("redeCuradores").allHtml();
  for (const name of [
    "Ouvir: Dom Casmurro", "Baixar: Dom Casmurro",
    "Detalhes: Dom Casmurro", "Bloquear obra: Dom Casmurro",
    "Desfixar: Memórias Póstumas",
    "Remover deste aparelho: Memórias Póstumas",
    "Pacote para outro aparelho · ≈ 1,0 MB: Memórias Póstumas",
    "Pausar: Livro Andando", "Cancelar download: Livro Andando",
    "Continuar: Livro Pausado", "Cancelar download: Livro Pausado",
    "Continuar o download: Livro Parcial",
    "Remover deste aparelho: Livro Parcial",
    "Desbloquear: Livro Bloqueado",
    "Seguir: Curadora Um", "Bloquear: Curadora Um",
    "Deixar de seguir: Curadora Dois", "Desbloquear: Curadora Três",
  ]) {
    assert(html.includes('aria-label="' + name + '"'),
           "named control: " + name);
  }
  // Visible words stay short; a hostile title stays escaped in the name.
  assert(html.includes("<span>Ouvir</span>") && html.includes(">Baixar</button>"),
         "visible text intact");
  assert(!html.includes("<script>alert"), "no raw hostile title anywhere");
  assert(html.includes("&quot;&gt;&lt;script&gt;"),
         "hostile title escaped inside the accessible name");
  // No two card buttons share an accessible name any more.
  const names = [...html.matchAll(/<button\b[^>]*aria-label="([^"]*)"/g)]
    .map((m) => m[1]);
  assert(new Set(names).size === names.length,
         "every name distinct: " + names.join(" | "));
  note = names.length + " named buttons, all distinct";
  // Shelf: Download and source carry the track, like Listen always did.
  type(page, "shelfSearch", "Goldberg");
  const shelfHtml = page.$("shelf").allHtml();
  const t = shelf.find((x) => x.title_pt.includes("Goldberg"));
  // This scenario is the installed app (loopback API): the light
  // files never travel in it, so even a track whose catalog entry
  // carries one keeps the old single download, named (cycle 56;
  // the public card's two sized downloads are proven in
  // ui_light_version_harness.mjs).
  assert(shelfHtml.includes('aria-label="Baixar: ' + t.title_pt + '"'),
         "shelf download named");
  assert(shelfHtml.includes('aria-label="fonte: ' + t.title_pt + '"'),
         "shelf source named");
  assert(shelfHtml.includes(">Baixar</a>")
         && shelfHtml.includes(">fonte</a>")
         && !shelfHtml.includes("audio-light/"),
         "shelf visible words intact, no light promise in the app");
} else if (scenario === "focus_shelf") {
  const mine = JSON.parse(JSON.stringify(shelf));
  mine[0].chapters = [
    { start_seconds: 0, title_pt: "Abertura", title_en: "Opening" },
    { start_seconds: 60, title_pt: "Meio", title_en: "Middle" }];
  const page = await loadSite({ public: true, shelf: mine,
                                playerHeight: 200 });
  assert(page.document.documentElement.style.scrollPaddingBottom === "228px"
    && page.$("page").style.paddingBottom === "228px",
    "the keyboard gets the same measured room as the page end");
  type(page, "shelfSearch", "Goldberg");
  const box = page.$("shelf");
  const play = box.querySelectorAll("[data-play]")[0];
  page.document.activeElement = play; // Enter, from the keyboard
  play.click(); await settle();
  assert(!page.audio.paused, "the track really plays");
  assert(page.document.activeElement.getAttribute
    && page.document.activeElement.getAttribute("data-play")
       === play.getAttribute("data-play"),
    "focus back on the same Listen, never BODY");
  // A chapter chip survives a redraw too (language switch here).
  const chip = box.querySelectorAll("[data-chapter]")
    .find((b) => b.getAttribute("data-chapter").endsWith(":60"));
  assert(!!chip, "chapter chip drawn");
  page.document.activeElement = chip;
  page.$("langEn").click(); await settle();
  assert(page.document.activeElement.getAttribute("data-chapter")
       === chip.getAttribute("data-chapter"),
    "focus back on the same chapter chip");
  assert(page.$("player").getAttribute("aria-label") === "Player",
         "the player region follows the language");
} else if (scenario === "focus_network") {
  const status = { ...empty, work_details: true,
    works: [work(id("a"), { title: "Livro Longo", chapter_count: 10 })] };
  const api = (url) => {
    if (url === "/api/rede/status") {
      return reply(true, JSON.parse(JSON.stringify(status)));
    }
    if (url === "/api/rede/detalhes") {
      return reply(true, { details: { stored: true, chapters:
        Array.from({ length: 10 }, (_, i) =>
          ({ title: "Capítulo " + (i + 1), size_bytes: 1000 })) } });
    }
    throw new Error("unexpected api " + url);
  };
  const page = await loadSite({ api });
  const details = page.buttons("data-net-details")[0];
  page.document.activeElement = details;
  status.works.push(work(id("b"), { title: "Chegou Agora" }));
  await poll(page);
  assert(page.document.activeElement.getAttribute
    && page.document.activeElement.getAttribute("data-net-details") === id("a"),
    "Details keeps focus when a work arrives (was BODY)");
  page.buttons("data-net-details")
    .find((b) => b.getAttribute("data-net-details") === id("a")).click();
  await settle(); await settle();
  const fold = page.$("redeObras").querySelectorAll("[data-net-chapters]")[0];
  assert(!!fold, "the folded chapter list is drawn");
  // A browser focuses the <summary>; the name lives on the <details>.
  const summary = new El("summary");
  summary.parentElement = fold;
  page.$("redeObras").appendChild(summary);
  page.document.activeElement = summary;
  status.works.push(work(id("c"), { title: "Outra Chegada" }));
  await poll(page);
  assert(page.document.activeElement.getAttribute
    && page.document.activeElement.getAttribute("data-net-chapters") === id("a"),
    "the chapter fold keeps focus across a real repaint");
} else if (scenario === "live_quiet") {
  const status = { ...empty, my_addresses: ["192.168.0.10:8770",
                                             "10.0.0.5:8770"],
    works: [work(id("c"), { title: "Livro Andando" })],
    downloads: { [id("c")]: { done: 45, total: 4000, cancelled: false } } };
  const page = await loadSite({ api: apiOf(status) });
  const html = page.$("redeObras").allHtml();
  assert(html.includes('<p class="meta" data-net-progress='),
         "moving blocks carry no live role");
  assert(!html.includes('role="status" data-net-progress='),
         "no spoken percentage every poll");
  assert(!page.$("redeStatus").textContent.includes("192.168"),
         "addresses out of the live region");
  assert(page.$("redeAddresses").textContent
       === "192.168.0.10:8770 · 10.0.0.5:8770",
    "addresses still there to copy, quiet");
  await poll(page); // first unchanged poll fills the stub's progress line
  const line = page.$("rede").querySelectorAll("[data-net-progress]")[0];
  const before = [page.$("redeStatus")._writes,
                  page.$("redeStateText")._writes, line._writes];
  await poll(page); await poll(page); await poll(page);
  assert(page.$("redeStatus")._writes === before[0]
    && page.$("redeStateText")._writes === before[1]
    && line._writes === before[2],
    "three unchanged polls, zero live writes (was 6 in 16 s, cycle 52)");
  // A real change still speaks, exactly once.
  status.peers_online = 2;
  await poll(page);
  assert(page.$("redeStatus")._writes === before[0] + 1
    && page.$("redeStatus").textContent.includes("2"),
    "a changed status is written once: " + page.$("redeStatus").textContent);
  // Moving blocks update the quiet line in place.
  status.downloads[id("c")].done = 90;
  await poll(page);
  assert(line.textContent.includes("90/4000"),
         "progress still true on screen: " + line.textContent);
  note = "unchanged polls: 0 live writes; change: 1";
} else if (scenario === "search_voice") {
  const page = await loadSite({ public: true });
  const status = page.$("searchStatus");
  let typed = "";
  for (const c of "beethoven") { typed += c; type(page, "shelfSearch", typed); }
  assert(page.$("shelf").allHtml().includes("data-play"),
         "cards answer at once, debounce or not");
  assert(status._writes === 0, "nine keystrokes, no announcement yet");
  await new Promise((r) => setTimeout(r, 260));
  assert(status._writes === 1 && /encontrad/.test(status.textContent),
         "one announcement after the pause: " + status.textContent);
  type(page, "shelfSearch", "");
  assert(status.textContent === "", "clearing is immediate");
  note = "9 keystrokes -> 1 announcement (was 9)";
} else if (scenario === "clear_app") {
  const posts = [];
  const opts = { confirm: false, api: (url, init) => {
    if (url === "/api/rede/status") return reply(true, { ...empty });
    if (url === "/api/rede/memoria") {
      if (!init || init.method !== "POST") {
        return reply(true, { places: placesOf(3), gone: {} });
      }
      const body = JSON.parse(init.body); posts.push(body);
      return reply(true, { places: {}, gone: body.delete || {} });
    }
    throw new Error("unexpected api " + url);
  } };
  const page = await loadSite(opts); await settle();
  const rows = () => page.$("continueList").children
    .filter((c) => c.className === "continue-row");
  const btn = page.$("continueClear");
  assert(rows().length === 3 && btn.hidden === false
    && btn.textContent === "Apagar todo o histórico",
    "one door beside the list: " + btn.textContent);
  btn.click(); await settle();
  assert(page.window.confirms.length === 1
    && page.window.confirms[0].includes("3 lugares guardados")
    && page.window.confirms[0].includes("obras baixadas ficam")
    && page.window.confirms[0].includes("não dá para desfazer"),
    "confirmation names what goes and what stays: " + page.window.confirms[0]);
  assert(rows().length === 3 && !posts.length, "no means no, nothing sent");
  opts.confirm = true;
  page.document.activeElement = btn;
  const t0 = Date.now();
  btn.click();
  const clickMs = Date.now() - t0;
  await settle(); await settle();
  assert(rows().length === 0 && btn.hidden === true
    && page.$("continueWrap").hidden === true, "the whole list, one gesture");
  const del = posts.flatMap((p) => Object.keys(p.delete || {}));
  assert(del.length === 3,
         "every place a tombstone to the app: " + JSON.stringify(posts));
  assert(page.storage.getItem("vox:shelf-resume:v1") === "{}"
    && Object.keys(JSON.parse(
         page.storage.getItem("vox:shelf-resume-gone:v1"))).length === 3,
    "the browser mirror emptied, tombstones kept");
  assert(page.document.activeElement === page.$("shelfSearch"),
         "focus lands somewhere real, never BODY");
  note = "clear click itself " + clickMs + " ms";
} else if (scenario === "clear_public_paused") {
  const page = await loadSite({ public: true,
    storage: { "vox:shelf-resume:v1": placesOf(2) } });
  type(page, "shelfSearch", "Goldberg");
  page.$("shelf").querySelectorAll("[data-play]")[0].click();
  await settle();
  page.audio.currentTime = 90; page.audio.pause(); await settle();
  page.$("continueClear").click(); await settle();
  assert(page.storage.getItem("vox:shelf-resume:v1") === "{}",
         "localStorage emptied on the public site");
  // Closing must not put the paused work's place straight back.
  (page.window.listeners.pagehide || []).forEach((fn) => fn({}));
  (page.window.listeners.beforeunload || []).forEach((fn) => fn({}));
  await settle();
  assert(page.storage.getItem("vox:shelf-resume:v1") === "{}",
         "closing resurrects nothing");
} else if (scenario === "english") {
  const status = { ...empty, work_details: true, works: [
    work(id("a"), { title: "A Long Book" }),
    work(id("b"), { title: "Kept Book", trust: "followed", local: true })] };
  const page = await loadSite({ api: apiOf(status), lang: "en",
    storage: { "vox:shelf-resume:v1": placesOf(1) } });
  await settle();
  const html = page.$("redeObras").allHtml();
  for (const name of ["Listen: A Long Book", "Download: A Long Book",
                      "Details: A Long Book", "Block work: A Long Book",
                      "Remove from this device: Kept Book"]) {
    assert(html.includes('aria-label="' + name + '"'), "EN name: " + name);
  }
  assert(page.$("player").getAttribute("aria-label") === "Player",
         "EN player region");
  assert(page.$("continueClear").textContent === "Clear the whole history",
         "EN clear door");
  page.$("continueClear").click(); await settle();
  assert(page.window.confirms[0].includes("1 saved place")
    && page.window.confirms[0].includes("Downloaded works stay"),
    "EN confirmation, singular kept: " + page.window.confirms[0]);
} else {
  console.error("unknown scenario " + scenario); process.exit(2);
}
console.log("PASS " + scenario + " " + checks + (note ? " " + note : ""));
