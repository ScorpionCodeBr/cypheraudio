// Behaviour harness for chapter honesty and per-form network
// messages: runs the real site/app.js in a fresh VM context against a stub DOM (emulation, labelled as such -- no real
// browser), tapping the same controls a person taps.
// Usage: node tests/ui_chapters_forms_harness.mjs <scenario>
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
      set: (v) => { html = v; if (v === "") this.children = []; },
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
  click() { (this.listeners.click || []).slice().forEach((f) => f({})); }
  fire(ev, arg) {
    (this.listeners[ev] || []).slice()
      .forEach((f) => f(arg || { target: this }));
  }
  allHtml() {
    return [this.innerHTML, ...this.children.map((c) => c.allHtml())].join("\n");
  }
  querySelectorAll(sel) {
    this._cache ||= new Map();
    const key = sel + "|" + this.allHtml();
    if (this._cache.has(key)) return this._cache.get(key);
    const m = /^\[([a-z-]+)\]$/.exec(sel);
    const attr = m ? m[1] : null;
    const out = [];
    const walk = (el) => {
      if (el !== this) {
        if (attr && el.attrs[attr] != null) out.push(el);
        if (sel === ".card"
            && (el.className || "").split(/\s+/).includes("card")) out.push(el);
      }
      el.children.forEach(walk);
    };
    walk(this);
    if (attr && !out.length) {
      // Buttons rendered through innerHTML: materialize them with attrs.
      const re = new RegExp(attr + '="([^"]+)"', "g");
      for (const hit of this.allHtml().matchAll(re)) {
        const b = new El("button"); b.attrs[attr] = hit[1]; out.push(b);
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

function makeDocument(byId, i18nKeys) {
  const i18n = (i18nKeys || []).map((k) => {
    const el = new El("p"); el.attrs["data-i18n"] = k; return el;
  });
  return {
    documentElement: {}, activeElement: { tagName: "BODY" },
    hidden: false, body: new El("body"),
    getElementById: (id) => (byId[id] ||= new El()),
    createElement: (tag) => new El(tag),
    querySelectorAll: (sel) => {
      if (sel === "[data-i18n]") return i18n;
      if (sel === ".card") return byId.shelf ? byId.shelf.querySelectorAll(".card") : [];
      if (sel.startsWith("[data-")) {
        return ["redeObras", "redeCuradores"].flatMap(
          (id) => (byId[id] ? byId[id].querySelectorAll(sel) : []));
      }
      return [];
    },
    addEventListener: () => {},
    _i18n: Object.fromEntries(i18n.map((el) => [el.attrs["data-i18n"], el])),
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
  const document = makeDocument(byId, ["how1"]);
  const intervals = [];
  const local = !!options.local;
  const location = local
    ? { hostname: "127.0.0.1", protocol: "http:", hash: "",
        href: "http://127.0.0.1:8765/site/" }
    : { hostname: "scorpioncodebr.github.io", protocol: "https:", hash: "",
        href: "https://example.test/cypheraudio/" };
  const window = {
    location,
    history: { replaceState: () => {} },
    addEventListener: () => {},
    setInterval: (fn) => { intervals.push(fn); return intervals.length; },
    clearInterval: () => {},
    setTimeout: (fn) => setTimeout(fn, 0),
  };
  // Add-audio sends through XMLHttpRequest (only it reports real
  // upload progress); route the stub to the same scenario API the
  // fetch stub uses, firing the events a browser would fire.
  class FakeXhr {
    constructor() { this.upload = {}; this.headers = {}; }
    open(method, url) { this.method = method; this.url = url; }
    setRequestHeader(k, v) { this.headers[k] = v; }
    send(body) {
      const done = options.api
        ? options.api(this.url, { method: this.method,
                                  headers: this.headers, body })
        : Promise.reject(new Error("unexpected xhr " + this.url));
      Promise.resolve(done).then(async (r) => {
        this.status = r.status || (r.ok ? 200 : 400);
        this.responseText = JSON.stringify(await r.json());
        if (this.upload.onload) this.upload.onload();
        if (this.onload) this.onload();
      });
    }
  }
  const ctx = {
    document, window, navigator: {}, console,
    localStorage: makeStorage(),
    XMLHttpRequest: FakeXhr,
    fetch: (url, init) => {
      const u = String(url);
      if (u === "shelf.json") {
        return Promise.resolve({ ok: true,
          json: () => Promise.resolve(options.shelfData || shelf) });
      }
      if (options.api) return options.api(u, init);
      throw new Error("unexpected fetch " + u);
    },
  };
  vm.createContext(ctx);
  // Player defaults a real page carries in its markup.
  document.getElementById("speed").value = "1";
  document.getElementById("sleep").value = "0";
  vm.runInContext(siteJs, ctx, { filename: "site/app.js" });
  await settle();
  return { byId, audio, intervals, document,
           $: (id) => document.getElementById(id),
           how1: () => document._i18n.how1.textContent };
}

function search(page, text) {
  const box = page.$("shelfSearch");
  box.value = text;
  box.fire("input", { target: box });
}

const scenario = process.argv[2];

if (scenario === "chapters_site") {
  // The real shelf first: every track is one whole recording (a
  // single marker at 0:00), so no card may show chapters and the
  // presentation text may not promise them in the player.
  let page = await loadSite();
  assert(!page.how1().includes("capítulos ficam no tocador"),
         "PT text still promises chapters in the player: " + page.how1());
  assert(page.how1().includes("Se uma faixa da prateleira tiver capítulos"),
         "PT text says chapters are conditional: " + page.how1());
  assert(page.how1().includes("no card dela"),
         "PT text says where chapters actually live: " + page.how1());
  search(page, "musica");          // both categories answer to it
  const cards = page.$("shelf").querySelectorAll(".card");
  assert(cards.length === shelf.length,
         "all " + shelf.length + " real cards shown, got " + cards.length);
  assert(!page.$("shelf").allHtml().includes("data-chapter"),
         "no chapter control on a shelf with no chapters");
  assert(!page.$("shelf").allHtml().includes('class="chapters"'),
         "no empty chapters section either");
  page.$("langEn").click();
  assert(!page.how1().includes("chapters live in the player"),
         "EN text still promises chapters in the player: " + page.how1());
  assert(page.how1().includes("If a shelf track has chapters"),
         "EN text says chapters are conditional: " + page.how1());
  assert(page.how1().includes("on its own card"),
         "EN text says where chapters actually live: " + page.how1());

  // A track that really has chapters: all of them, first included,
  // labelled; one-marker and out-of-range metadata stay chapterless.
  const base = shelf[0];
  const fixture = [
    { ...base, id: "com-capitulos", sha256: "a".repeat(64),
      composer: "Autora Teste", duration_seconds: 180,
      title_pt: "Obra com capítulos", title_en: "Work with chapters",
      chapters: [
        { title_pt: "Início", title_en: "Opening", start_seconds: 0 },
        { title_pt: "Meio", title_en: "Middle", start_seconds: 60 },
        { title_pt: "Fim", title_en: "End", start_seconds: 120 }] },
    { ...base, id: "inteira", sha256: "b".repeat(64),
      composer: "Autora Teste", duration_seconds: 180,
      title_pt: "Obra inteira", title_en: "Whole work",
      chapters: [{ title_pt: "Obra inteira", title_en: "Whole work",
                   start_seconds: 0 }] },
    { ...base, id: "fora", sha256: "c".repeat(64),
      composer: "Autora Teste", duration_seconds: 180,
      title_pt: "Marcador fora da faixa", title_en: "Marker past the end",
      chapters: [
        { title_pt: "Início", title_en: "Opening", start_seconds: 0 },
        { title_pt: "Além do fim", title_en: "Past the end",
          start_seconds: 999 }] },
  ];
  page = await loadSite({ shelfData: fixture });
  search(page, "Autora Teste");
  const html = page.$("shelf").allHtml();
  assert(html.includes("Capítulos"), "chapters are labelled: " + html);
  for (const bit of ["Início · 0:00", "Meio · 1:00", "Fim · 2:00"]) {
    assert(html.includes(bit), "chapter chip " + bit);
  }
  const chips = page.$("shelf").querySelectorAll("[data-chapter]");
  assert(chips.length === 3,
         "exactly the 3 real chapters, got " + chips.length);
  assert(!html.includes("Além do fim"), "a marker past the end is not offered");
  // Tapping a chapter really seeks there.
  chips.find((b) => b.getAttribute("data-chapter") === "0:60").click();
  page.audio.duration = 180; page.audio.readyState = 1;
  page.audio.fire("loadedmetadata");
  assert(page.audio.currentTime === 60,
         "chapter tap landed at 60s, got " + page.audio.currentTime);
  assert(!page.audio.paused, "and playing");
} else if (scenario === "network_form_messages") {
  const status = { enabled: false, peers_online: 0, downloads: {},
                   blocked_works: [], works: [], curators: [],
                   last_error: "" };
  let peerAttempts = 0;
  const reply = (ok, data) => Promise.resolve(
    { ok, status: ok ? 200 : 400, json: () => Promise.resolve(data) });
  const api = (url) => {
    if (url === "/api/rede/status") {
      return reply(true, JSON.parse(JSON.stringify(status)));
    }
    if (url === "/api/rede/par") {
      peerAttempts++;
      return peerAttempts === 1
        ? reply(false, { erro: "Endereço de par inválido." })
        : reply(true, {});
    }
    if (url === "/api/rede/ponto-encontro") return reply(true, {});
    if (url === "/api/rede/diretorio") {
      return reply(true, { result: { announcements: 2, catalogs: 1 } });
    }
    if (url.startsWith("/api/rede/adicionar-audio")) return reply(true, {});
    throw new Error("unexpected api " + url);
  };
  const page = await loadSite({ local: true, api });
  const $ = page.$;
  assert($("rede").hidden === false, "network section up in the app");

  // Add-audio with nothing filled: the word lands under that form,
  // not in the panel at the top of the section.
  $("redeAddBtn").click();
  assert($("redeAddMsg").textContent.includes("Escolha o arquivo"),
         "add error beside the add form: " + $("redeAddMsg").textContent);
  assert(!$("redeMsg").textContent.includes("Escolha o arquivo"),
         "add error not dumped at the top");
  // It follows the language, like every other line on the page.
  $("langEn").click();
  assert($("redeAddMsg").textContent.includes("Choose the file"),
         "add error follows EN: " + $("redeAddMsg").textContent);
  $("langPt").click();
  assert($("redeAddMsg").textContent.includes("Escolha o arquivo"),
         "and back to PT");

  // A bad peer address: the backend's word beside the peer button.
  $("redePeerInput").value = "isto-nao-e-um-endereco";
  $("redePeerBtn").click();
  await settle();
  assert($("redePeerMsg").textContent === "Endereço de par inválido.",
         "peer error beside the peer form: " + $("redePeerMsg").textContent);
  assert($("redeMsg").textContent !== "Endereço de par inválido.",
         "peer error not at the top");

  // The 5-second poll brings a general sync error to the top panel
  // and must not wipe or overwrite what the forms are saying.
  status.last_error = "A sincronização falhou agora.";
  page.intervals.forEach((fn) => fn());
  await settle();
  assert($("redeMsg").textContent === "A sincronização falhou agora.",
         "general error in the top panel");
  assert($("redePeerMsg").textContent === "Endereço de par inválido.",
         "poll keeps the peer message");
  assert($("redeAddMsg").textContent.includes("Escolha o arquivo"),
         "poll keeps the add message");

  // Successes speak too, each beside its own action.
  $("redePeerInput").value = "192.168.0.10:8770";
  $("redePeerBtn").click();
  await settle();
  assert($("redePeerMsg").textContent.includes("Par adicionado"),
         "peer success beside the peer form: " + $("redePeerMsg").textContent);
  $("redePointInput").value = "exemplo.org:8772";
  $("redePointBtn").click();
  await settle();
  assert($("redePointMsg").textContent.includes("Ponto de encontro adicionado"),
         "point success beside its form: " + $("redePointMsg").textContent);
  const dir = $("redeDirFile");
  dir.files = [{ text: () => Promise.resolve("{}") }];
  dir.fire("change", { target: dir });
  await settle();
  assert($("redeDirMsg").textContent.includes("Diretório importado: 2 anúncios, 1 catálogo"),
         "directory result beside the file picker: " + $("redeDirMsg").textContent);
  $("redeAddFile").files = [{ type: "audio/mpeg", name: "aula.mp3" }];
  $("redeAddTitleInput").value = "Aula";
  $("redeAddAuthorInput").value = "Autora";
  $("redeAddLicenseInput").value = "CC0";
  $("redeAddBtn").click();
  await settle();
  assert($("redeAddMsg").textContent.includes("Áudio colocado na sua prateleira"),
         "add success beside the add form: " + $("redeAddMsg").textContent);
  // A later poll still leaves every form message standing.
  page.intervals.forEach((fn) => fn());
  await settle();
  assert($("redeAddMsg").textContent.includes("Áudio colocado"),
         "no flicker: add message survives the poll");
  assert($("redeDirMsg").textContent.includes("Diretório importado"),
         "no flicker: directory message survives the poll");
} else {
  console.error("unknown scenario", scenario);
  process.exit(2);
}
console.log("PASS", scenario, checks);
