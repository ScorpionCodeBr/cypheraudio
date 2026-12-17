// Behaviour harness for shelf resume / "Continue listening": runs the
// real site/app.js in a fresh VM context per page load against a stub
// DOM (emulation, labelled as such -- no real browser), sharing one
// localStorage object across "reloads" exactly as a browser would.
// Usage: node tests/shelf_resume_harness.mjs <scenario>
// Prints "PASS <scenario> <checks>" or exits non-zero with the failure.
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const shelf = JSON.parse(readFileSync(join(root, "site/shelf.json"), "utf8"));
const appJs = readFileSync(join(root, "site/app.js"), "utf8");
const RESUME_KEY = "vox:shelf-resume:v1";
let checks = 0;
const assert = (cond, msg) => {
  checks++;
  if (!cond) { console.error("FAIL:", msg); process.exit(1); }
};

class El {
  constructor(tag = "div") {
    this.tagName = tag.toUpperCase(); this.children = [];
    this.textContent = ""; this.hidden = false; this.value = "1";
    this.attrs = {}; this.listeners = {}; this.className = ""; this.id = "";
    this.options = [];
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
  }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return this.attrs[k]; }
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
    this._cache ||= {};
    const cacheKey = sel + "|" + this.allHtml().length + "|" + this.children.length;
    if (this._cache[cacheKey]) return this._cache[cacheKey];
    const attr = { "[data-play]": "data-play", "[data-chapter]": "data-chapter",
                   "[data-author]": "data-author", "[data-back]": "data-back",
                   "[data-net-listen]": "data-net-listen",
                   "[data-net-download]": "data-net-download",
                   "[data-net-pin]": "data-net-pin",
                   "[data-net-remove]": "data-net-remove",
                   "[data-net-block]": "data-net-block",
                   "[data-net-unblock]": "data-net-unblock",
                   "[data-curator]": "data-curator" }[sel];
    const out = [];
    const walk = (el) => {
      if (el !== this) {
        if (attr && el.attrs[attr] != null) out.push(el);
        if (sel === ".card" && (el.className || "").split(/\s+/).includes("card")) out.push(el);
      }
      el.children.forEach(walk);
    };
    walk(this);
    if (attr && !out.length) {
      // Buttons rendered through innerHTML: materialize them with attrs.
      const re = new RegExp(attr + '="([^"]+)"', "g");
      for (const m of this.allHtml().matchAll(re)) {
        const b = new El("button"); b.attrs[attr] = m[1]; out.push(b);
      }
    }
    this._cache[cacheKey] = out;
    return out;
  }
}

function makeStorage() {
  const data = new Map();
  return {
    getItem: (k) => (data.has(k) ? data.get(k) : null),
    setItem: (k, v) => data.set(k, String(v)),
    removeItem: (k) => data.delete(k),
    _data: data,
  };
}

/* One page load. storage: a localStorage stand-in, "throwing", or
   undefined (no localStorage global at all). */
async function loadPage(storage, clock, shelfData, netStatus) {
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
  const intervals = [];
  const winListeners = {};
  const document = {
    documentElement: {}, activeElement: { tagName: "BODY" }, hidden: false,
    getElementById: (id) => (byId[id] ||= new El()),
    createElement: (tag) => new El(tag),
    querySelectorAll: (sel) => {
      if (sel === ".card") return byId.shelf ? byId.shelf.querySelectorAll(".card") : [];
      if (sel.startsWith("[data-")) {
        return ["redeObras", "redeCuradores"].flatMap(
          (id) => (byId[id] ? byId[id].querySelectorAll(sel) : []));
      }
      return [];
    },
    addEventListener: (ev, fn) => { (winListeners["doc:" + ev] ||= []).push(fn); },
  };
  const window = {
    location: netStatus
      ? { hostname: "127.0.0.1", protocol: "http:" }
      : { hostname: "scorpioncodebr.github.io", protocol: "https:" },
    addEventListener: (ev, fn) => { (winListeners[ev] ||= []).push(fn); },
    setInterval: (fn) => { intervals.push(fn); return intervals.length; },
    clearInterval: () => {},
    setTimeout: (fn) => 0,
  };
  const ctx = {
    document, window, navigator: {}, console,
    Date: { now: () => clock.now },
    fetch: (url) => {
      if (netStatus && String(url) === "/api/rede/status") {
        return Promise.resolve({ ok: true,
          json: () => Promise.resolve(JSON.parse(JSON.stringify(netStatus))) });
      }
      assert(String(url) === "shelf.json", "no fetch beyond shelf.json, got " + url);
      return Promise.resolve({ ok: true, json: () => Promise.resolve(shelfData || shelf) });
    },
  };
  if (storage === "throwing") {
    ctx.localStorage = {
      getItem: () => { throw new Error("blocked"); },
      setItem: () => { throw new Error("full"); },
    };
  } else if (storage) ctx.localStorage = storage;
  vm.createContext(ctx);
  vm.runInContext(appJs, ctx, { filename: "site/app.js" });
  await new Promise((r) => setTimeout(r, 30));
  return { byId, audio, intervals, winListeners, document,
           $: (id) => document.getElementById(id) };
}

const keyOf = (t) => t.sha256 || t.id || t.file;
function stored(storage) {
  const raw = storage.getItem(RESUME_KEY);
  return raw ? JSON.parse(raw) : {};
}
/* Play shelf track i the way a person does: open the author, tap the
   card's listen button, then metadata arrives. */
function playFromCard(page, i, chapter) {
  const t = shelf[i];
  const authorBtn = page.$("shelf").querySelectorAll("[data-author]")
    .find((b) => b.getAttribute("data-author") === t.composer);
  if (authorBtn) authorBtn.click();
  if (chapter != null) {
    const btns = page.$("shelf").querySelectorAll("[data-chapter]");
    const b = btns.find((x) => x.getAttribute("data-chapter") === i + ":" + chapter);
    assert(b, "chapter button " + i + ":" + chapter);
    b.click();
  } else {
    const b = page.$("shelf").querySelectorAll("[data-play]")
      .find((x) => x.getAttribute("data-play") === String(i));
    assert(b, "play button for track " + i);
    b.click();
  }
  page.audio.duration = t.duration_seconds;
  page.audio.readyState = 1;
  page.audio.fire("loadedmetadata");
}
function continueRows(page) { return page.$("continueList").children; }


const NET_WORK = "a".repeat(64);
function netFixture(over) {
  return Object.assign({
    enabled: false, peers_online: 0, downloads: {}, blocked_works: [],
    works: [{ work_id: NET_WORK, title: "Dom Casmurro (áudio)",
      author: "Machado de Assis", trust: "followed", local: true,
      chapter_count: 3, total_size_bytes: 9000000,
      license: "Public domain", curator_name: "Curadora", pinned: false }],
    curators: [
      { public_key: "b".repeat(64), name: "Curadora", trust: "followed", works: 1 },
      { public_key: "c".repeat(64), name: "Barulhento", trust: "blocked", works: 4 },
    ],
  }, over || {});
}
function metadata(page, dur) {
  page.audio.duration = dur; page.audio.readyState = 1;
  page.audio.fire("loadedmetadata");
}

const scenario = process.argv[2];
const clock = { now: 1_700_000_000_000 };

if (scenario === "roundtrip") {
  const storage = makeStorage();
  let page = await loadPage(storage, clock);
  assert(page.$("continueWrap").hidden, "no Continue section before any listening");
  playFromCard(page, 0);
  assert(page.audio.currentTime === 0, "fresh track starts at 0");
  page.audio.currentTime = 42;
  clock.now += 6000;
  page.audio.fire("timeupdate");           // throttled save while playing
  assert(stored(storage)[keyOf(shelf[0])].pos === 42, "timeupdate saved 42s");
  page.audio.currentTime = 75;
  page.audio.pause();                       // hand pause saves the exact place
  assert(stored(storage)[keyOf(shelf[0])].pos === 75, "pause saved 75s");
  assert(continueRows(page).length === 1, "row visible after pause");

  page = await loadPage(storage, clock);    // close and reopen the app
  assert(!page.$("continueWrap").hidden, "Continue section back after reload");
  const row = continueRows(page)[0];
  const html = row.children[0].innerHTML;
  assert(html.includes(shelf[0].title_pt), "row names the track in Portuguese");
  assert(html.includes(shelf[0].composer), "row names the composer");
  assert(html.includes("você parou em 1:15"), "row shows the place, got: " + html);
  assert(html.includes("faltam"), "row shows what is left");
  row.children[0].click();                  // one tap resumes
  page.audio.duration = shelf[0].duration_seconds;
  page.audio.readyState = 1;
  page.audio.fire("loadedmetadata");
  assert(page.audio.currentTime === 75, "resumed at 75s, got " + page.audio.currentTime);
  assert(!page.audio.paused, "and playing");
  assert(page.audio.src === shelf[0].file, "same-page local file");
} else if (scenario === "finished") {
  const storage = makeStorage();
  const page = await loadPage(storage, clock);
  playFromCard(page, 0);
  page.audio.currentTime = 60; page.audio.pause();
  assert(stored(storage)[keyOf(shelf[0])], "in-progress saved");
  page.audio.play();
  page.audio.currentTime = shelf[0].duration_seconds - 5;  // near the end
  page.audio.pause();
  assert(!stored(storage)[keyOf(shelf[0])], "near-end pause clears, no credits resume");
  playFromCard(page, 1);
  page.audio.currentTime = 50; page.audio.pause();
  assert(stored(storage)[keyOf(shelf[1])], "second track saved");
  page.audio.play();
  page.audio.currentTime = shelf[1].duration_seconds;
  page.audio.fire("ended");
  assert(!stored(storage)[keyOf(shelf[1])], "ended clears the finished track");
} else if (scenario === "trivial_and_leave") {
  const storage = makeStorage();
  const page = await loadPage(storage, clock);
  playFromCard(page, 0);
  page.audio.currentTime = 3; page.audio.pause();
  assert(!stored(storage)[keyOf(shelf[0])], "3s is not worth resuming");
  page.audio.play();
  page.audio.currentTime = 90;
  (page.winListeners.pagehide || []).forEach((f) => f());
  assert(stored(storage)[keyOf(shelf[0])].pos === 90, "pagehide keeps the place");
  page.audio.currentTime = 120;
  page.document.hidden = true;
  (page.winListeners["doc:visibilitychange"] || []).forEach((f) => f());
  assert(stored(storage)[keyOf(shelf[0])].pos === 120, "switching apps keeps the place");
  page.audio.currentTime = 0; page.audio.pause();   // rewound to the start
  assert(!stored(storage)[keyOf(shelf[0])], "rewind to start clears the old place");
} else if (scenario === "corrupt") {
  const storage = makeStorage();
  storage.setItem(RESUME_KEY, "{not json at all");
  let page = await loadPage(storage, clock);
  assert(page.$("continueWrap").hidden, "corrupt JSON: no section, no crash");
  playFromCard(page, 0);
  page.audio.currentTime = 40; page.audio.pause();
  assert(stored(storage)[keyOf(shelf[0])].pos === 40, "saving recovers over corrupt data");
  storage.setItem(RESUME_KEY, JSON.stringify({
    [keyOf(shelf[0])]: { pos: "NaN-ish", dur: 300, at: 1 },
    [keyOf(shelf[1])]: { pos: 999999, dur: 300, at: 2 },
    [keyOf(shelf[2])]: { pos: 33, dur: 300, at: -5 },
    [keyOf(shelf[3])]: { pos: 44, dur: shelf[3].duration_seconds, at: 9 },
    ["x".repeat(500)]: { pos: 50, dur: 300, at: 3 },
  }));
  page = await loadPage(storage, clock);
  assert(continueRows(page).length === 1,
    "only the one valid entry survives, got " + continueRows(page).length);
  assert(continueRows(page)[0].children[0].innerHTML.includes(shelf[3].title_pt),
    "and it is the valid track");
} else if (scenario === "unavailable") {
  for (const storage of [undefined, "throwing"]) {
    const page = await loadPage(storage, clock);
    playFromCard(page, 0);
    page.audio.currentTime = 60; page.audio.pause();
    assert(page.$("continueWrap").hidden, "no storage: no section, player still works");
    page.audio.play();
    assert(!page.audio.paused, "playback unaffected");
  }
} else if (scenario === "chapter_intent") {
  /* The current shelf is one chapter per track, so inject a second
     chapter into track 0: the chapter-chip code path is real and a
     future chaptered shelf must not be overridden by resume. */
  const data = JSON.parse(JSON.stringify(shelf));
  data[0].chapters = [
    { title_pt: "Início", title_en: "Start", start_seconds: 0 },
    { title_pt: "Meio", title_en: "Middle", start_seconds: 150 },
  ];
  const storage = makeStorage();
  storage.setItem(RESUME_KEY, JSON.stringify({
    [keyOf(shelf[0])]: { pos: 30, dur: shelf[0].duration_seconds, at: clock.now },
  }));
  const page = await loadPage(storage, clock, data);
  playFromCard(page, 0, 150);
  assert(page.audio.currentTime === 150,
    "chapter tap wins over saved 30s, got " + page.audio.currentTime);
  /* And the person's own seek cancels a pending resume. */
  const page2 = await loadPage(storage, clock, data);
  const rows = continueRows(page2);
  rows[0].children[0].click();               // resume pending, no metadata yet
  page2.audio.duration = shelf[0].duration_seconds;
  const seek = page2.$("seek"); seek.value = "500";
  seek.fire("input", { target: seek });      // person drags to the middle
  page2.audio.readyState = 1;
  page2.audio.fire("loadedmetadata");
  assert(Math.abs(page2.audio.currentTime - shelf[0].duration_seconds / 2) < 1,
    "own seek wins over pending resume, got " + page2.audio.currentTime);
} else if (scenario === "order_dismiss_language") {
  const storage = makeStorage();
  storage.setItem(RESUME_KEY, JSON.stringify({
    [keyOf(shelf[0])]: { pos: 60, dur: shelf[0].duration_seconds, at: clock.now - 9000 },
    [keyOf(shelf[1])]: { pos: 30, dur: shelf[1].duration_seconds, at: clock.now },
  }));
  const page = await loadPage(storage, clock);
  let rows = continueRows(page);
  assert(rows.length === 2, "two rows");
  assert(rows[0].children[0].innerHTML.includes(shelf[1].title_pt),
    "most recent first");
  assert(rows[0].children[1].textContent === "Tirar da lista", "dismiss named in PT");
  rows[0].children[1].click();
  rows = continueRows(page);
  assert(rows.length === 1 && !stored(storage)[keyOf(shelf[1])], "dismiss removes it");
  page.$("langEn").click();
  rows = continueRows(page);
  assert(rows[0].children[0].innerHTML.includes("you stopped at 1:00"),
    "English row, got: " + rows[0].children[0].innerHTML);
  assert(rows[0].children[1].textContent === "Remove from list", "dismiss named in EN");
  rows[0].children[1].click();
  assert(page.$("continueWrap").hidden, "section hidden entirely when empty");
} else if (scenario === "cap_pruning") {
  const storage = makeStorage();
  const map = {};
  for (let n = 0; n < 100; n++) map["old-" + n] = { pos: 60, dur: 600, at: clock.now - (100 - n) * 1000 };
  storage.setItem(RESUME_KEY, JSON.stringify(map));
  const page = await loadPage(storage, clock);
  playFromCard(page, 0);
  page.audio.currentTime = 55; page.audio.pause();
  const after = stored(storage);
  assert(Object.keys(after).length === 100, "capped at 100, got " + Object.keys(after).length);
  assert(after[keyOf(shelf[0])].pos === 55, "the new place is in");
  assert(!after["old-0"], "the oldest was pruned");
} else if (scenario === "sleep_pause") {
  const storage = makeStorage();
  const page = await loadPage(storage, clock);
  playFromCard(page, 0);
  const sleep = page.$("sleep");
  sleep.value = "5";
  sleep.fire("change", { target: sleep });
  assert(page.intervals.length >= 1, "sleep timer armed");
  page.audio.currentTime = 80;
  clock.now += 301_000;                       // five minutes of playing
  page.intervals.forEach((f) => f());
  assert(page.audio.paused, "sleep timer paused");
  assert(stored(storage)[keyOf(shelf[0])].pos === 80,
    "and the place was kept for tomorrow");
} else if (scenario === "track_change") {
  const storage = makeStorage();
  const page = await loadPage(storage, clock);
  playFromCard(page, 0);
  page.audio.currentTime = 66;
  page.$("nextBtn").click();                   // walk the queue mid-track
  assert(stored(storage)[keyOf(shelf[0])].pos === 66,
    "leaving a track keeps its place");
} else if (scenario === "net_resume") {
  /* The declared 1.3.0 limit: a network work lost the listener's
     place on every close. Chapter + position now survive, local
     only, and Continue listening offers the work back. */
  const storage = makeStorage();
  let page = await loadPage(storage, clock, null, netFixture());
  const listen = page.document.querySelectorAll("[data-net-listen]")[0];
  assert(listen, "network work has a listen button");
  listen.click();
  assert(page.audio.src === "/api/rede/audio/" + NET_WORK + "/0", "chapter 1 plays locally");
  metadata(page, 600);
  page.audio.currentTime = 600; page.audio.fire("ended");   // auto-advance
  assert(page.audio.src.endsWith("/1"), "chapter 2 follows by itself");
  assert(stored(storage)["net:" + NET_WORK].chapter === 1,
    "the new chapter is the saved place even at 0:00");
  metadata(page, 700);
  page.audio.currentTime = 123; page.audio.pause();
  const e = stored(storage)["net:" + NET_WORK];
  assert(e.chapter === 1 && e.pos === 123 && e.chapters === 3,
    "pause saved chapter 2 at 2:03, got " + JSON.stringify(e));
  assert(e.title.includes("Dom Casmurro"), "row can name the work");

  page = await loadPage(storage, clock, null, netFixture());  // close, reopen
  const rows = continueRows(page);
  assert(rows.length === 1, "network work in Continue listening, got " + rows.length);
  const html = rows[0].children[0].innerHTML;
  assert(html.includes("Dom Casmurro") && html.includes("você parou em 2:03")
    && html.includes("capítulo 2 de 3"), "row names work, place, chapter: " + html);
  rows[0].children[0].click();
  assert(page.audio.src.endsWith("/1"), "one tap returns to chapter 2");
  metadata(page, 700);
  assert(page.audio.currentTime === 123, "at 2:03, got " + page.audio.currentTime);
  /* Pausing at the very end of a middle chapter resumes at the next. */
  page.audio.currentTime = 695; page.audio.pause();
  const e2 = stored(storage)["net:" + NET_WORK];
  assert(e2.chapter === 2 && e2.pos === 0, "middle end -> next chapter, not nowhere");
  /* Finishing the work clears it, and the shelf does not start by itself. */
  page = await loadPage(storage, clock, null, netFixture());
  continueRows(page)[0].children[0].click();
  metadata(page, 500);
  page.audio.currentTime = 500; page.audio.fire("ended");
  assert(!stored(storage)["net:" + NET_WORK], "finished work cleared");
  assert(page.audio.src.endsWith("/2"), "no surprise shelf track after the work ends");
  /* A work the local status no longer lists (blocked/removed) drops out. */
  storage.setItem(RESUME_KEY, JSON.stringify({ ["net:" + NET_WORK]:
    { pos: 60, dur: 600, at: clock.now, chapter: 0, chapters: 3,
      title: "Dom Casmurro (áudio)", author: "Machado de Assis" } }));
  page = await loadPage(storage, clock, null, netFixture({ works: [], curators: [] }));
  assert(continueRows(page).length === 0, "gone work offers no dead tap");
  /* And the public site never shows network rows at all. */
  page = await loadPage(storage, clock);
  assert(continueRows(page).length === 0, "public site: no network rows");
} else if (scenario === "net_player_flaws") {
  /* Hidden flaws found 2026-12-17: pause a network work and press
     play -> the music shelf started; next/previous dumped the
     listener into the shelf; switching language wiped Now playing;
     a followed curator's button said "Desbloquear"; blocked
     curators/works had no way back in the interface. */
  const storage = makeStorage();
  const page = await loadPage(storage, clock, null, netFixture({
    blocked_works: [{ work_id: "d".repeat(64), title: "Obra ruim", author: "Alguém" }] }));
  const cur = page.$("redeCuradores").allHtml();
  assert(cur.includes("Deixar de seguir"), "followed curator: unfollow, named honestly");
  assert(cur.includes("Barulhento") && cur.includes("bloqueado"),
    "blocked curator still listed and named");
  assert(cur.includes("Obras bloqueadas") && cur.includes("Obra ruim"),
    "blocked works listed with the way back");
  assert(page.document.querySelectorAll("[data-net-unblock]").length === 1,
    "unblock button exists");
  page.document.querySelectorAll("[data-net-listen]")[0].click();
  metadata(page, 600);
  page.audio.currentTime = 90; page.audio.pause();
  page.$("playBtn").click();
  assert(!page.audio.paused && page.audio.src.includes(NET_WORK),
    "play resumes the network work, never the shelf");
  page.$("nextBtn").click();
  assert(page.audio.src.endsWith("/1"), "next walks chapters");
  metadata(page, 700);
  page.audio.currentTime = 50;
  page.$("prevBtn").click();
  assert(page.audio.currentTime === 0 && page.audio.src.endsWith("/1"),
    "previous first restarts the chapter");
  page.$("prevBtn").click();
  assert(page.audio.src.endsWith("/0"), "then goes to the chapter before");
  page.$("langEn").click();
  assert(page.$("nowTitle").textContent.includes("Dom Casmurro"),
    "language switch keeps Now playing, got " + page.$("nowTitle").textContent);
  assert(page.$("iconPause").hidden === false,
    "and the pause icon still shows it is playing");
} else if (scenario === "language_persists") {
  const storage = makeStorage();
  let page = await loadPage(storage, clock);
  assert(page.$("langPt").attrs["aria-pressed"] === "true", "Portuguese first");
  page.$("langEn").click();
  page = await loadPage(storage, clock);
  assert(page.$("langEn").attrs["aria-pressed"] === "true",
    "the person's own choice survives a reload");
  page.$("langPt").click();
  page = await loadPage(storage, clock);
  assert(page.$("langPt").attrs["aria-pressed"] === "true", "and back");
} else {
  console.error("unknown scenario: " + scenario);
  process.exit(2);
}
console.log("PASS " + scenario + " " + checks);
