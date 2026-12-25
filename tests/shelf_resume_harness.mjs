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
const appJs = readFileSync(join(root, "site/app.js"), "utf8")
  + "\n" + readFileSync(join(root, "site/net.js"), "utf8");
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
async function loadPage(storage, clock, shelfData, netStatus, options) {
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
  const base = netStatus ? "http://127.0.0.1:8765/site/"
                         : "https://example.test/cypheraudio/";
  const location = netStatus
    ? { hostname: "127.0.0.1", protocol: "http:" }
    : { hostname: "scorpioncodebr.github.io", protocol: "https:" };
  location.hash = options.hash || "";
  location.href = base + location.hash;
  const replaced = [];
  const window = {
    location,
    history: options.noHistory ? undefined : {
      replaceState: (_st, _t, url) => {
        replaced.push(String(url));
        location.href = String(url);
        location.hash = String(url).includes("#")
          ? "#" + String(url).split("#").slice(1).join("#") : "";
      },
    },
    addEventListener: (ev, fn) => { (winListeners[ev] ||= []).push(fn); },
    setInterval: (fn) => { intervals.push(fn); return intervals.length; },
    clearInterval: () => {},
    setTimeout: (fn) => 0,
  };
  const ctx = {
    document, window, navigator: options.navigator || {}, console,
    // A real Date on the fake clock (cycle 51: rows say when, so
    // calendar arithmetic runs; now() is still the clock's).
    Date: class extends Date {
      constructor(...a) { super(...(a.length ? a : [clock.now])); }
      static now() { return clock.now; }
    },
    performance: { now: () => clock.now }, /* monotonic timer, cycle 44; the fake clock only moves forward here */
    fetch: (url) => {
      if (netStatus && String(url) === "/api/rede/status") {
        return Promise.resolve({ ok: true,
          json: () => Promise.resolve(JSON.parse(JSON.stringify(netStatus))) });
      }
      if (netStatus && String(url) === "/api/rede/memoria") {
        /* Cycle 52: the installed app asks for its memory; this
           harness is the older/silent app (405), so browser storage
           stays in charge exactly as these scenarios pin. On the
           public page the assert below still forbids the ask. */
        return Promise.resolve({ ok: false, status: 405,
          json: () => Promise.resolve({}) });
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
  return { byId, audio, intervals, winListeners, document, location, replaced,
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
  seek.fire("change", { target: seek });     // and lets go: the seek lands (cycle 75)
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

} else if (scenario === "deep_link_open") {
  /* A shared link loads that track PAUSED at that moment, the link
     moment beats the saved resume for this load, and the saved
     place survives untouched until the person actually plays. */
  const storage = makeStorage();
  storage.setItem(RESUME_KEY, JSON.stringify({
    [keyOf(shelf[0])]: { pos: 90, dur: shelf[0].duration_seconds, at: clock.now },
  }));
  const page = await loadPage(storage, clock, null, null,
    { hash: "#faixa=" + shelf[0].id + "&t=30" });
  assert(page.audio.src === shelf[0].file, "link track loaded");
  assert(page.audio.paused, "paused: no autoplay attempt");
  assert(page.$("nowTitle").textContent === shelf[0].title_pt, "now playing names it");
  assert(page.$("curTime").textContent === "0:30",
    "moment shown before metadata, got " + page.$("curTime").textContent);
  assert(page.$("shareMsg").textContent.includes("aperte o play e a música começa em 0:30"),
    "clear ready state, got: " + page.$("shareMsg").textContent);
  assert(!page.$("shareBtn").disabled && !page.$("shareBtn").hidden,
    "copy control live for a shelf track");
  assert(continueRows(page).length === 1, "saved place still offered");
  metadata(page, shelf[0].duration_seconds);
  assert(page.audio.currentTime === 30,
    "link moment beats saved 90s for this load, got " + page.audio.currentTime);
  (page.winListeners.pagehide || []).forEach((f) => f());
  page.document.hidden = true;
  (page.winListeners["doc:visibilitychange"] || []).forEach((f) => f());
  page.audio.fire("pause");
  assert(stored(storage)[keyOf(shelf[0])].pos === 90,
    "unplayed link never overwrites the saved place");
  page.$("langEn").click();
  assert(page.$("shareMsg").textContent.includes("press play and the track starts at 0:30"),
    "ready state in English, got: " + page.$("shareMsg").textContent);
  assert(page.$("shareBtn").textContent === "Copy link", "button in English");
  page.$("langPt").click();
  page.$("playBtn").click();               // the person presses play
  assert(!page.audio.paused && page.audio.currentTime === 30, "plays from 0:30");
  page.audio.currentTime = 45; page.audio.pause();
  assert(stored(storage)[keyOf(shelf[0])].pos === 45,
    "once played, the new place is the saved one");
  /* Pasting a new link into the same tab applies it; a plain page
     anchor and the hash the copy fallback set never fight the user. */
  page.location.hash = "#shelfTitle";
  (page.winListeners.hashchange || []).forEach((f) => f());
  assert(page.audio.src === shelf[0].file, "skip anchor ignored");
  page.location.hash = "#faixa=" + shelf[1].id + "&t=12";
  (page.winListeners.hashchange || []).forEach((f) => f());
  assert(page.audio.src === shelf[1].file && page.audio.paused,
    "pasted link loads paused");
  assert(stored(storage)[keyOf(shelf[0])].pos === 45, "outgoing place kept");
  /* The person's own seek ends the protection too. */
  metadata(page, shelf[1].duration_seconds);
  const seek = page.$("seek"); seek.value = "500";
  seek.fire("input", { target: seek });
  seek.fire("change", { target: seek });     // release commits the seek (cycle 75)
  (page.winListeners.pagehide || []).forEach((f) => f());
  assert(Math.abs(stored(storage)[keyOf(shelf[1])].pos
    - shelf[1].duration_seconds / 2) < 1, "seeked place is saved");
  /* Continue row for the very track a link loaded still resumes the
     saved place, not the link moment. */
  const page2 = await loadPage(storage, clock, null, null,
    { hash: "#faixa=" + shelf[0].id + "&t=10" });
  metadata(page2, shelf[0].duration_seconds);
  const row = continueRows(page2).find((r) =>
    r.children[0].innerHTML.includes(shelf[0].title_pt));
  assert(row, "continue row for the linked track");
  row.children[0].click();
  assert(page2.audio.currentTime === 45,
    "continue resumes 0:45, got " + page2.audio.currentTime);
} else if (scenario === "deep_link_copy") {
  const storage = makeStorage();
  const copied = [];
  const page = await loadPage(storage, clock, null, null, { navigator: {
    clipboard: { writeText: (u) => { copied.push(u); return Promise.resolve(); } } } });
  assert(page.$("shareBtn").disabled, "no track yet: control disabled");
  playFromCard(page, 0);
  page.audio.currentTime = 75.9;
  page.$("shareBtn").click();
  await new Promise((r) => setTimeout(r, 10));
  assert(copied[0] === "https://example.test/cypheraudio/#faixa="
    + shelf[0].id + "&t=75", "exact stable-id link, got " + copied[0]);
  assert(page.$("shareMsg").textContent.includes("Link copiado")
    && page.$("shareMsg").textContent.includes("1:15"),
    "visible confirmation: " + page.$("shareMsg").textContent);
  page.audio.currentTime = 0.4;
  page.$("shareBtn").click();
  await new Promise((r) => setTimeout(r, 10));
  assert(copied[1].endsWith("#faixa=" + shelf[0].id),
    "no meaningless t at the start, got " + copied[1]);
  assert(page.location.hash === "", "a successful copy does not move the page");
  /* Round trip: the copied link opened fresh lands paused at 1:15. */
  const fresh = await loadPage(makeStorage(), clock, null, null,
    { hash: "#" + copied[0].split("#")[1] });
  assert(fresh.audio.paused && fresh.audio.src === shelf[0].file, "round trip track");
  metadata(fresh, shelf[0].duration_seconds);
  assert(fresh.audio.currentTime === 75, "round trip moment");
} else if (scenario === "deep_link_fallback") {
  /* Clipboard denied, then clipboard absent: the full link is shown
     selectable and put in the address bar, and that hash never
     re-applies over the playing track. */
  for (const navigator of [
      { clipboard: { writeText: () => Promise.reject(new Error("denied")) } },
      {}]) {
    const page = await loadPage(makeStorage(), clock, null, null, { navigator });
    playFromCard(page, 0);
    page.audio.currentTime = 61;
    page.$("shareBtn").click();
    await new Promise((r) => setTimeout(r, 10));
    const url = "https://example.test/cypheraudio/#faixa=" + shelf[0].id + "&t=61";
    assert(page.$("shareMsg").textContent.includes("Copie este link: " + url),
      "full link shown, got: " + page.$("shareMsg").textContent);
    assert(page.replaced[0] === url, "address bar updated without navigating");
    page.audio.currentTime = 80;
    (page.winListeners.hashchange || []).forEach((f) => f());
    assert(!page.audio.paused && page.audio.currentTime === 80,
      "own hash never interrupts playback");
  }
  /* In the installed app the address is local: say so, never hand
     over a silently dead link. */
  const copied = [];
  const app = await loadPage(makeStorage(), clock, null, netFixture(),
    { navigator: { clipboard: {
        writeText: (u) => { copied.push(u); return Promise.resolve(); } } } });
  playFromCard(app, 0);
  app.audio.currentTime = 20;
  app.$("shareBtn").click();
  await new Promise((r) => setTimeout(r, 10));
  assert(copied[0].startsWith("http://127.0.0.1:8765/site/#faixa="), "local link");
  assert(app.$("shareMsg").textContent.includes("só deste aparelho")
    && app.$("shareMsg").textContent.includes("site do VOX"),
    "local limit said plainly: " + app.$("shareMsg").textContent);
  /* A network work: the control is omitted, not offered broken. */
  app.document.querySelectorAll("[data-net-listen]")[0].click();
  assert(app.$("shareBtn").hidden, "no copy control for a loopback work");
} else if (scenario === "deep_link_invalid") {
  const cases = [
    ["#faixa=nao-existe&t=30", "unknown"],
    ["#faixa=", "unknown"],
    ["#faixa=%E0%A4%A", "unknown"],
    ["#faixa=" + encodeURIComponent('<img src=x onerror=alert(1)>'), "unknown"],
    ["#faixa=" + shelf[0].id + "&t=999999999", "beyond"],
    ["#faixa=" + shelf[0].id + "&t=" + Math.ceil(shelf[0].duration_seconds), "beyond"],
    ["#faixa=" + shelf[0].id + "&t=-5", "bad"],
    ["#faixa=" + shelf[0].id + "&t=12abc", "bad"],
    ["#faixa=" + shelf[0].id + "&t=", "bad"],
  ];
  for (const [hash, kind] of cases) {
    const storage = makeStorage();
    storage.setItem(RESUME_KEY, JSON.stringify({
      [keyOf(shelf[0])]: { pos: 90, dur: shelf[0].duration_seconds, at: clock.now } }));
    const page = await loadPage(storage, clock, null, null, { hash });
    const msg = page.$("shareMsg").textContent;
    assert(page.audio.paused, hash + ": never plays by itself");
    assert(!page.$("shelf").allHtml().includes("onerror"),
      hash + ": hash never reaches innerHTML");
    if (kind === "unknown") {
      assert(!page.audio.src, hash + ": no silent wrong track");
      assert(msg.includes("não está nesta prateleira"), hash + " message: " + msg);
      assert(page.$("shelf").querySelectorAll("[data-author]").length > 0,
        hash + ": normal shelf still there");
    } else {
      assert(page.audio.src === shelf[0].file, hash + ": right track");
      metadata(page, shelf[0].duration_seconds);
      assert(page.audio.currentTime === 0, hash + ": left at the start");
      assert(msg.includes(kind === "beyond" ? "passava do fim" : "não deu para entender"),
        hash + " message: " + msg);
      (page.winListeners.pagehide || []).forEach((f) => f());
      assert(stored(storage)[keyOf(shelf[0])].pos === 90,
        hash + ": saved place survives");
    }
  }
  /* A bare track link and a decimal moment both work. */
  let page = await loadPage(makeStorage(), clock, null, null,
    { hash: "#faixa=" + shelf[2].id });
  assert(page.audio.src === shelf[2].file
    && page.$("shareMsg").textContent.includes("aperte o play para ouvir"),
    "bare track link");
  page = await loadPage(makeStorage(), clock, null, null,
    { hash: "#faixa=" + shelf[2].id + "&t=30.9" });
  metadata(page, shelf[2].duration_seconds);
  assert(page.audio.currentTime === 30, "decimal moment floored");
  page.$("langEn").click();
  page.location.hash = "#faixa=nao-existe";
  (page.winListeners.hashchange || []).forEach((f) => f());
  assert(page.$("shareMsg").textContent.includes("not on this shelf"),
    "unknown in English: " + page.$("shareMsg").textContent);
} else if (scenario === "auto_advance_start") {
  /* A track that ends by itself must hand over to the NEXT track from
     its beginning -- landing in the middle because that track had a
     saved place sounds like the player skipped half the music. The
     person's own taps (card, Continue) keep resuming exactly. */
  const seed = () => {
    const storage = makeStorage();
    storage.setItem(RESUME_KEY, JSON.stringify({
      [keyOf(shelf[1])]: { pos: 60, dur: shelf[1].duration_seconds, at: clock.now } }));
    return storage;
  };
  let page = await loadPage(seed(), clock);
  playFromCard(page, 0);                     // Bach queue: 0, 1, 2
  page.audio.currentTime = shelf[0].duration_seconds;
  page.audio.fire("ended");                  // ends by itself
  assert(page.audio.src === shelf[1].file, "next track followed, got " + page.audio.src);
  metadata(page, shelf[1].duration_seconds);
  assert(page.audio.currentTime === 0,
    "auto-advance starts at 0, not the saved 60s, got " + page.audio.currentTime);
  assert(!page.audio.paused, "and it is playing");
  /* The person's own card tap still resumes. */
  page = await loadPage(seed(), clock);
  playFromCard(page, 1);
  assert(page.audio.currentTime === 60,
    "card tap resumes at the saved 60s, got " + page.audio.currentTime);
  /* And Continue listening still resumes. */
  page = await loadPage(seed(), clock);
  continueRows(page)[0].children[0].click();
  metadata(page, shelf[1].duration_seconds);
  assert(page.audio.currentTime === 60,
    "Continue resumes at the saved 60s, got " + page.audio.currentTime);
} else if (scenario === "download_names") {
  /* A downloaded track must be findable in a downloads folder:
     composer and title in the person's language, never the shelf
     slug, sanitized for real filesystems, extension kept. */
  let page = await loadPage(makeStorage(), clock);
  playFromCard(page, 0);
  const cardNames = [...page.$("shelf").allHtml().matchAll(/ download="([^"]+)"/g)]
    .map((m) => m[1]);
  assert(cardNames.length >= 3, "every card names its download, got " + cardNames.length);
  assert(cardNames[0] === "Johann Sebastian Bach - Variações Goldberg, BWV 988 — Ária.ogg",
    "readable Portuguese card name, got " + cardNames[0]);
  assert(!cardNames.some((n) => n.includes("bach-goldberg")), "no slug leaks through");
  assert(page.$("downloadNow").getAttribute("download") === cardNames[0],
    "player download carries the same name, got "
    + page.$("downloadNow").getAttribute("download"));
  page.$("langEn").click();
  assert(page.$("downloadNow").getAttribute("download")
      === "Johann Sebastian Bach - Goldberg Variations, BWV 988 — Aria.ogg",
    "English page, English title, got "
    + page.$("downloadNow").getAttribute("download"));
  /* Hostile/awkward metadata: filesystem-illegal characters, a
     different extension and a title far longer than any filesystem. */
  const data = JSON.parse(JSON.stringify(shelf));
  data[0].file = "audio/qualquer-coisa.mp3";
  data[0].title_pt = 'Obra: parte 1/2 <ao vivo> "raro"? *final* | teste\\fim...   ';
  data[1].title_pt = "Título " + "muito longo ".repeat(60);
  page = await loadPage(makeStorage(), clock, data);
  playFromCard(page, 0);
  const nasty = page.$("downloadNow").getAttribute("download") || "";
  assert(nasty.startsWith("Johann Sebastian Bach - Obra"), "composer first: " + nasty);
  assert(nasty.endsWith(".mp3"), "real extension kept: " + nasty);
  assert(!/[<>:"\/\\|?*\x00-\x1f]/.test(nasty), "no filesystem-illegal character: " + nasty);
  assert(!/[. ]\.mp3$/.test(nasty), "no trailing dots or spaces before the extension: " + nasty);
  const names = [...page.$("shelf").allHtml().matchAll(/ download="([^"]+)"/g)].map((m) => m[1]);
  const long = names.find((n) => n.includes("Título"));
  assert(long && long.length <= 190 && long.endsWith(".ogg"),
    "long title capped with extension intact: " + (long || "").length + " " + long);
} else if (scenario === "player_audio_error") {
  /* The audio error used to land in the shelf section at the top of
     the page while the player is fixed at the bottom: scrolled down
     (the normal case) the failure was silent, and the message never
     cleared or followed the language. It lives in the player now. */
  const page = await loadPage(makeStorage(), clock);
  playFromCard(page, 0);
  assert(page.$("playerError").hidden, "no error while the music is fine");
  page.audio.fire("error");
  assert(!page.$("playerError").hidden, "error visible in the player itself");
  /* A shelf card was tapped, so the advice is the shelf's own
     (cycle 15): reload or pick another track, never "download it
     again" -- a shelf track is not a downloadable network work. */
  assert(page.$("playerError").textContent.includes("Não consegui tocar esta faixa"),
    "plain Portuguese: " + page.$("playerError").textContent);
  assert(page.$("playerError").textContent.includes("escolha outra faixa")
    && !page.$("playerError").textContent.includes("baixar de novo"),
    "says what to do next, without inventing a redownload");
  page.$("langEn").click();
  assert(page.$("playerError").textContent.includes("I could not play this track")
    && !page.$("playerError").textContent.includes("downloading it again"),
    "the visible error follows the language: " + page.$("playerError").textContent);
  page.$("langPt").click();
  playFromCard(page, 1);                     // another track, playing fine
  assert(page.$("playerError").hidden && page.$("playerError").textContent === "",
    "a track that plays clears the old error");
  /* Switching tracks quickly rejects the pending play() with
     AbortError: that is the person changing their mind, not a
     broken file, and must never flash an error. */
  page.audio.paused = true;
  page.audio.play = () => Promise.reject(
    Object.assign(new Error("interrupted"), { name: "AbortError" }));
  page.$("playBtn").click();
  await new Promise((r) => setTimeout(r, 10));
  assert(page.$("playerError").hidden, "AbortError is not an audio error");
  page.audio.play = () => Promise.reject(
    Object.assign(new Error("no source"), { name: "NotSupportedError" }));
  page.$("playBtn").click();
  await new Promise((r) => setTimeout(r, 10));
  assert(!page.$("playerError").hidden
    && page.$("playerError").textContent.includes("Não consegui tocar"),
    "a real play() failure still shows");
} else {
  console.error("unknown scenario: " + scenario);
  process.exit(2);
}
console.log("PASS " + scenario + " " + checks);
