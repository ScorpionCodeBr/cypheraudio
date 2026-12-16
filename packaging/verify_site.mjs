// Local harness: runs the real site/app.js against a stub DOM (emulation,
// labelled as such -- no real browser). Proves the shelf navigation and
// in-page play wiring: categories with alphabetical author cards, clicking
// an author (Vivaldi) opens only his tracks, clicking "listen" sets the
// same-page <audio> src to a local file and calls play(), next walks the
// author's queue, back returns to the authors, exactly one player icon is
// visible at a time, and no external URL is ever fetched.
// Usage: node packaging/verify_site.mjs
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const shelf = JSON.parse(readFileSync(join(root, "site/shelf.json"), "utf8"));
const indexHtml = readFileSync(join(root, "site/index.html"), "utf8");
const appJs = readFileSync(join(root, "site/app.js"), "utf8");
const styleCss = readFileSync(join(root, "site/style.css"), "utf8");
const fetches = [];
const created = [];

class El {
  constructor(tag = "div") {
    this.tagName = tag.toUpperCase(); this.children = [];
    this.textContent = ""; this.hidden = false; this.value = "1";
    this.attrs = {}; this.listeners = {}; this._cache = {};
    this.className = ""; this.id = "";
    let html = "";
    Object.defineProperty(this, "innerHTML", {
      get: () => html,
      set: (v) => { html = v; if (v === "") this.children = []; },
    });
    const set = new Set();
    this.classList = {
      toggle: (c, on) => (on ? set.add(c) : set.delete(c)),
      add: (c) => set.add(c), contains: (c) => set.has(c),
    };
    created.push(this);
  }
  setAttribute(k, v) { this.attrs[k] = v; }
  getAttribute(k) { return this.attrs[k]; }
  addEventListener(ev, fn) { (this.listeners[ev] ||= []).push(fn); }
  removeEventListener() {}
  appendChild(c) { this.children.push(c); return c; }
  click() { (this.listeners.click || []).forEach((f) => f({})); }
  fire(ev) { (this.listeners[ev] || []).forEach((f) => f({ target: this })); }
  allHtml() {
    return [this.innerHTML, ...this.children.map((c) => c.allHtml())].join("\n");
  }
  querySelectorAll(sel) {
    const html = this.allHtml();
    const key = sel + "|" + html.length + "|" + this.children.length;
    if (this._cache[key]) return this._cache[key];
    const out = [];
    const grab = (re, attr) => {
      for (const m of html.matchAll(re)) {
        const b = new El("button"); b.attrs[attr] = m[1]; out.push(b);
      }
    };
    const attr = { "[data-play]": "data-play", "[data-chapter]": "data-chapter",
                   "[data-author]": "data-author", "[data-back]": "data-back" }[sel];
    if (attr) {
      /* Real elements first (author cards are elements, not innerHTML). */
      const walk = (el) => {
        if (el !== this && el.attrs[attr] != null) out.push(el);
        el.children.forEach(walk);
      };
      walk(this);
      if (!out.length) {
        const re = new RegExp(attr + '="([^"]+)"', "g");
        grab(re, attr);
      }
    }
    if (sel === ".card") {
      const walk = (el) => {
        if ((el.className || "").split(/\s+/).includes("card")) out.push(el);
        el.children.forEach(walk);
      };
      walk(this);
    }
    this._cache[key] = out;
    return out;
  }
}

const byId = {};
const audio = new El("audio");
audio.paused = true; audio.readyState = 0; audio.duration = 0;
audio.currentTime = 0; audio.playbackRate = 1; audio.src = "";
let playCalls = 0;
audio.play = () => { playCalls++; audio.paused = false; return Promise.resolve(); };
audio.pause = () => { audio.paused = true; };
byId.audio = audio;

globalThis.document = {
  documentElement: {},
  activeElement: { tagName: "BODY" },
  getElementById: (id) => (byId[id] ||= new El()),
  createElement: (tag) => new El(tag),
  querySelectorAll: (sel) => (sel === ".card" ? byId.shelf.querySelectorAll(".card") : []),
  addEventListener: () => {},
};
globalThis.fetch = (url) => {
  fetches.push(String(url));
  if (String(url) !== "shelf.json") return Promise.reject(new Error("external fetch: " + url));
  return Promise.resolve({ ok: true, json: () => Promise.resolve(shelf) });
};

eval(appJs);
await new Promise((r) => setTimeout(r, 50));

const assert = (cond, msg) => { if (!cond) { console.error("FAIL:", msg); process.exit(1); } };
assert(fetches.length === 1 && fetches[0] === "shelf.json", "only shelf.json fetched, got " + fetches);

/* The removed footer sentence must be gone, in both languages. */
for (const gone of ["LIV guarda, VOX fala. Nenhuma conta, nenhum rastreio",
                    "LIV keeps, VOX speaks. No account, no tracking"]) {
  assert(!indexHtml.includes(gone) && !appJs.includes(gone),
    "removed sentence still present: " + gone);
}
/* Exactly one player icon can show: [hidden] must win in the CSS. */
assert(/\[hidden\]\{display:none!important\}/.test(styleCss),
  "style.css must make [hidden] win so play/pause never stack");

/* Home: two categories, author cards alphabetical inside each. */
const homeHtml = byId.shelf.allHtml();
assert(homeHtml.includes("Música clássica"), "classical category shown");
assert(homeHtml.includes("Música brasileira antiga"), "Brazilian category shown");
const authorBtns = byId.shelf.querySelectorAll("[data-author]");
const authorOrder = authorBtns.map((b) => b.attrs["data-author"]);
const expectedAuthors = [
  "Johann Sebastian Bach", "Ludwig van Beethoven", "Frédéric Chopin",
  "Claude Debussy", "Edvard Grieg", "Wolfgang Amadeus Mozart",
  "Johann Pachelbel", "Erik Satie", "Antonio Vivaldi",
  "Chiquinha Gonzaga", "Ernesto Nazareth",
];
assert(JSON.stringify(authorOrder) === JSON.stringify(expectedAuthors),
  "author cards alphabetical per category, got " + authorOrder.join(" | "));
assert(byId.shelf.querySelectorAll("[data-play]").length === 0,
  "home shows authors, not a flat track list");

/* Click Vivaldi: only his 4 tracks, with a way back. */
authorBtns[authorOrder.indexOf("Antonio Vivaldi")].click();
const vivaldi = shelf.filter((t) => t.composer === "Antonio Vivaldi");
assert(vivaldi.length === 4, "shelf has 4 Vivaldi tracks");
const playBtns = byId.shelf.querySelectorAll("[data-play]");
assert(playBtns.length === 4, "author page shows only Vivaldi's 4 tracks, got " + playBtns.length);
const authorHtml = byId.shelf.allHtml();
assert(authorHtml.includes("Antonio Vivaldi"), "author heading shown");
assert(authorHtml.includes("Voltar para os autores"), "clear way back shown");
assert(!authorHtml.includes("Para Elisa"), "other authors' tracks are not on Vivaldi's page");

/* Play inside the page. */
playBtns[0].click();
assert(audio.src === vivaldi[0].file, "audio src is the local Vivaldi file: " + audio.src);
assert(!/^https?:/.test(audio.src), "audio src is not external");
assert(playCalls === 1, "play() called inside the page");
audio.fire("play");
assert(byId.iconPlay.hidden === true && byId.iconPause.hidden === false,
  "while playing only the pause icon shows");
audio.fire("pause");
assert(byId.iconPlay.hidden === false && byId.iconPause.hidden === true,
  "while paused only the play icon shows");

/* Speed + next walks Vivaldi's own queue. */
byId.speed.value = "1.5";
byId.speed.fire("change");
assert(audio.playbackRate === 1.5, "speed control applies");
byId.nextBtn.click();
assert(audio.src === vivaldi[1].file && playCalls === 2,
  "next stays inside Vivaldi's tracks: " + audio.src);

/* Back returns to the author cards. */
byId.shelf.querySelectorAll("[data-back]")[0].click();
assert(byId.shelf.querySelectorAll("[data-author]").length === expectedAuthors.length,
  "back returns to all author cards");

console.log(JSON.stringify({
  ok: true, emulation: "stub DOM, no real browser",
  tracks: shelf.length, authors: authorOrder.length,
  categories: ["Música clássica", "Música brasileira antiga"],
  vivaldiTracks: playBtns.length, fetches, playCalls,
  firstSrc: vivaldi[0].file, secondSrc: vivaldi[1].file,
}));
