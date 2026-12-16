// Local harness: runs the real site/app.js against a stub DOM (emulation,
// labelled as such -- no real browser). Proves in-page play wiring: the
// shelf loads from shelf.json only, clicking "listen" sets the same-page
// <audio> src to a local file and calls play(), and no external URL is
// ever fetched. Usage: node packaging/verify_site.mjs
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const shelf = JSON.parse(readFileSync(join(root, "site/shelf.json"), "utf8"));
const fetches = [];

class El {
  constructor(tag = "div") {
    this.tagName = tag.toUpperCase(); this.children = []; this.innerHTML = "";
    this.textContent = ""; this.hidden = false; this.value = "1";
    this.attrs = {}; this.listeners = {}; this._cache = {};
    const set = new Set();
    this.classList = {
      toggle: (c, on) => (on ? set.add(c) : set.delete(c)),
      add: (c) => set.add(c), contains: (c) => set.has(c),
    };
  }
  setAttribute(k, v) { this.attrs[k] = v; }
  getAttribute(k) { return this.attrs[k]; }
  addEventListener(ev, fn) { (this.listeners[ev] ||= []).push(fn); }
  removeEventListener() {}
  appendChild(c) { this.children.push(c); return c; }
  click() { (this.listeners.click || []).forEach((f) => f({})); }
  querySelectorAll(sel) {
    const html = this.children.map((c) => c.innerHTML).join("\n");
    const key = sel + "|" + html.length + "|" + this.children.length;
    if (this._cache[key]) return this._cache[key];
    const out = [];
    if (sel === "[data-play]") {
      for (const m of html.matchAll(/data-play="(\d+)"/g)) {
        const b = new El("button"); b.attrs["data-play"] = m[1]; out.push(b);
      }
    }
    if (sel === "[data-chapter]") {
      for (const m of html.matchAll(/data-chapter="([\d:]+)"/g)) {
        const b = new El("button"); b.attrs["data-chapter"] = m[1]; out.push(b);
      }
    }
    if (sel === ".card") out.push(...this.children);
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
  querySelectorAll: (sel) => (sel === ".card" ? byId.shelf.children : []),
  addEventListener: () => {},
};
globalThis.fetch = (url) => {
  fetches.push(String(url));
  if (String(url) !== "shelf.json") return Promise.reject(new Error("external fetch: " + url));
  return Promise.resolve({ ok: true, json: () => Promise.resolve(shelf) });
};

eval(readFileSync(join(root, "site/app.js"), "utf8"));
await new Promise((r) => setTimeout(r, 50));

const assert = (cond, msg) => { if (!cond) { console.error("FAIL:", msg); process.exit(1); } };
assert(fetches.length === 1 && fetches[0] === "shelf.json", "only shelf.json fetched, got " + fetches);
assert(byId.shelf.children.length === shelf.length,
  `shelf rendered ${byId.shelf.children.length}/${shelf.length} cards`);
const buttons = byId.shelf.querySelectorAll("[data-play]");
assert(buttons.length === shelf.length, "one in-page play button per track");
buttons[0].click();
assert(audio.src === shelf[0].file, "audio src is the local track file: " + audio.src);
assert(!/^https?:/.test(audio.src), "audio src is not external");
assert(playCalls === 1, "play() called inside the page");
buttons[1].click();
assert(audio.src === shelf[1].file && playCalls === 2, "second track plays in-page too");
console.log(JSON.stringify({
  ok: true, emulation: "stub DOM, no real browser",
  tracks: shelf.length, fetches, playCalls,
  firstSrc: shelf[0].file, secondSrc: shelf[1].file,
}));
