// Behaviour harness for the searchable transcript of a network work:
// runs the real site/app.js in a fresh VM context against a stub DOM
// (emulation, labelled as such -- no real browser), tapping the same
// controls a person taps. The local API is the contract the backend
// exposes: status work entries carry "transcript_chapters" (sorted
// 0-based chapter indexes whose verified transcript is on this
// device) and GET /api/rede/transcricao/<work>/<chapter> answers
// WebVTT, or a Portuguese 404 when absent.
// Usage: node tests/ui_transcript_harness.mjs <scenario>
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
    this._text = ""; this.hidden = false; this.value = "";
    this.attrs = {}; this.listeners = {}; this.className = ""; this.id = "";
    this.options = []; this.files = []; this.style = {}; this.disabled = false;
    this.dataset = {}; this.offsetTop = 0; this.offsetHeight = 44;
    this.clientHeight = 132; this.scrollTop = 0;
    let html = "";
    Object.defineProperty(this, "innerHTML", {
      get: () => html,
      set: (v) => { html = v; this._version = (this._version || 0) + 1;
                    if (v === "") this.children = []; },
    });
    // A browser's textContent replaces the children when written and
    // gathers theirs when read; the stub does the same, so a cue built
    // from spans reads back whole and markup can never sneak in.
    Object.defineProperty(this, "textContent", {
      get: () => this._text + this.children.map((c) => c.textContent).join(""),
      set: (v) => { this._text = String(v == null ? "" : v); this.children = []; },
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
  append(...cs) { cs.forEach((c) => this.children.push(c)); }
  replaceChildren(...cs) { this._text = ""; this.children = cs; }
  click() { (this.listeners.click || []).slice().forEach((f) => f({})); }
  fire(ev, arg) {
    (this.listeners[ev] || []).slice()
      .forEach((f) => f(arg || { target: this }));
  }
  allHtml() {
    return [this.innerHTML, ...this.children.map((c) => c.allHtml())].join("\n");
  }
  querySelector(sel) {
    // Real children only: the chip box brings its active chip inside
    // its own scroll, and a rebuilt chip is refound for focus.
    const attr = /^\[([a-z-]+)="([^"]*)"\]$/.exec(sel);
    return this.children.find((c) => attr
      ? c.attrs[attr[1]] === attr[2]
      : sel.split(".").filter(Boolean)
          .every((k) => c.className.split(" ").includes(k))) || null;
  }
  querySelectorAll(sel) {
    this._cache ||= new Map();
    const key = sel + "|" + (this._version || 0) + "|" + this.allHtml();
    if (this._cache.has(key)) return this._cache.get(key);
    const m = /^\[([a-z-]+)\]$/.exec(sel);
    const attr = m ? m[1] : null;
    const out = [];
    if (attr) {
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
  const ctx = {
    document, window, navigator: {}, console,
    /* Cycle 40: searches wait 150ms for a typing pause. The harness
       clock runs the timer at once, and typeSearch settles, so the
       scenarios assert the same drawn result a person sees. */
    setTimeout: (fn) => setTimeout(fn, 0), clearTimeout,
    localStorage: makeStorage(),
    fetch: (url, init) => {
      const u = String(url);
      if (u === "shelf.json") {
        return Promise.resolve({ ok: true,
          json: () => Promise.resolve(shelf) });
      }
      if (u === "/api/rede/memoria") {
        /* Cycle 52: a silent/older app; not a transcript fetch. */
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
  return { byId, audio, intervals, document,
           $: (id) => document.getElementById(id),
           buttons: (attr) => document.querySelectorAll("[" + attr + "]") };
}

const reply = (ok, data) => Promise.resolve(
  { ok, status: ok ? 200 : 400, json: () => Promise.resolve(data) });
const vttReply = (text) => Promise.resolve(
  { ok: true, status: 200, text: () => Promise.resolve(text),
    json: () => Promise.reject(new Error("not json")) });
const absent = () => Promise.resolve(
  { ok: false, status: 404,
    text: () => Promise.resolve("Esta transcrição não está neste aparelho.") });
const work = (id, extra) => ({
  work_id: id, title: "Obra " + id, author: "Autora " + id,
  trust: "followed", local: true, pinned: false, chapter_count: 1,
  total_size_bytes: 1024 * 1024, license: "CC0", curator_name: "",
  ...extra });
const statusOf = (works) => ({
  enabled: true, peers_online: 1, last_error: "", downloads: {},
  works, curators: [], blocked_works: [],
});
const listen = (page, id) => {
  const b = page.buttons("data-net-listen")
    .find((x) => x.getAttribute("data-net-listen") === id);
  assert(b, "listen button exists for " + id);
  b.click();
};
const typeSearch = async (page, text) => {
  const input = page.$("transcriptSearch");
  input.value = text;
  input.fire("input", { target: input });
  await settle(); /* the typing pause the search waits for */
};
const scenario = process.argv[2];

const VTT_AULA_0 = [
  "WEBVTT - Aula",
  "",
  "NOTE comentário que não é trecho",
  "",
  "00:00.000 --> 00:04.000",
  "<v Maria>Bem-vinda ao coração do Brasil.</v>",
  "",
  "2",
  "00:04.000 --> 00:09.500",
  "Não é só música: é história viva.",
  "",
  "01:05.500 --> 01:12.000 align:start position:0%",
  "O trecho do rio &lt;img src=x onerror=alert(1)&gt; aparece aqui.",
  "",
  "01:12.000 --> 01:20.000",
  "<script>alert(2)</script> Fim do capítulo.",
  "",
].join("\n");
const VTT_AULA_2 = [
  "WEBVTT", "",
  "00:10.000 --> 00:15.000",
  "O terceiro capítulo começa no porto.", "",
  "00:30.250 --> 00:36.000",
  "A resposta final mora aqui.", "",
].join("\n");

if (scenario === "transcript_flow") {
  const status = statusOf([
    work("aula", { chapter_count: 3, transcript_chapters: [0, 2] }),
  ]);
  const fetched = [];
  const api = (url) => {
    if (url === "/api/rede/status") {
      return reply(true, JSON.parse(JSON.stringify(status)));
    }
    fetched.push(url);
    if (url === "/api/rede/transcricao/aula/0") return vttReply(VTT_AULA_0);
    if (url === "/api/rede/transcricao/aula/2") return vttReply(VTT_AULA_2);
    return absent();
  };
  const page = await loadSite({ api });
  const { $, audio } = page;

  assert($("transcriptBtn").hidden, "nothing loaded: no transcript control");
  listen(page, "aula");
  assert(audio.src === "/api/rede/audio/aula/0", "chapter 1 is playing");
  assert(!$("transcriptBtn").hidden,
         "a work with a local transcript shows the control");
  assert($("transcriptBtn").textContent.includes("Transcrição"),
         "the control says Transcrição in Portuguese");
  assert($("transcriptPanel").hidden, "the panel starts closed");
  assert(fetched.length === 0, "no transcript is fetched before the tap");

  $("transcriptBtn").click();
  await settle();
  assert(fetched.join() === "/api/rede/transcricao/aula/0",
         "opening fetches the playing chapter, got " + fetched.join());
  assert(!$("transcriptPanel").hidden, "the panel opens");
  assert($("transcriptBtn").getAttribute("aria-expanded") === "true",
         "the control announces the open panel");
  assert($("transcriptSub").textContent.includes("Capítulo 1 de 3"),
         "the panel names the chapter: " + $("transcriptSub").textContent);
  let cues = $("transcriptList").children;
  assert(cues.length === 4, "four cues listed, NOTE skipped: " + cues.length);
  assert(cues[0].textContent.includes("0:00")
         && cues[0].textContent.includes("Maria")
         && cues[0].textContent.includes("coração do Brasil"),
         "first cue carries time, speaker and words");
  assert(cues[2].textContent.includes("1:05"), "timestamps read as times");
  // Untrusted words are words: the escaped tag stays literal text in
  // spans, nothing was ever written as markup.
  assert(cues[2].textContent.includes("<img src=x onerror=alert(1)>"),
         "an escaped tag reads as literal text");
  assert(cues.every((c) => c.allHtml().trim() === ""
         && c.children.every((s) => s.tagName === "SPAN")),
         "cues are built with textContent only, never innerHTML");
  assert($("transcriptChapters").children.length === 2,
         "both transcribed chapters are offered, the bare one is not");

  await typeSearch(page, "coracao");
  cues = $("transcriptList").children;
  assert(cues.length === 1 && cues[0].textContent.includes("coração"),
         "searching coracao finds coração");
  await typeSearch(page, "NAO historia");
  cues = $("transcriptList").children;
  assert(cues.length === 1 && cues[0].textContent.includes("história viva"),
         "accent-folded words combine");
  await typeSearch(page, "zzz-inexistente");
  assert($("transcriptList").children.length === 0
         && $("transcriptStatus").textContent.includes("Nenhum trecho"),
         "an empty search says so in place");
  await typeSearch(page, "");
  cues = $("transcriptList").children;
  assert(cues.length === 4, "clearing the search brings the chapter back");

  audio.duration = 600; audio.readyState = 1;
  cues[2].click();
  assert(audio.currentTime === 65.5 && !audio.paused,
         "tapping a cue hears it from there: " + audio.currentTime);
  audio.fire("timeupdate");
  assert(cues[2].classList.contains("is-active")
         && cues[2].getAttribute("aria-current") === "true",
         "the cue being heard is marked");
  audio.currentTime = 5; audio.fire("timeupdate");
  assert(cues[1].classList.contains("is-active")
         && !cues[2].classList.contains("is-active"),
         "the mark follows the audio");
  audio.pause();
  cues[0].click();
  assert(audio.currentTime === 0 && !audio.paused,
         "a cue tapped while paused starts playing");

  // The other transcribed chapter: read it first, tap a cue, and the
  // player changes chapter and lands on that second.
  $("transcriptChapters").children[1].click();
  await settle();
  assert(fetched.includes("/api/rede/transcricao/aula/2"),
         "the chip fetches that chapter");
  assert($("transcriptSub").textContent.includes("Capítulo 3 de 3")
         && $("transcriptSub").textContent.includes("ouvindo o capítulo 1"),
         "reading elsewhere is stated: " + $("transcriptSub").textContent);
  cues = $("transcriptList").children;
  assert(cues.length === 2, "chapter 3 cues listed");
  cues[1].click();
  assert(audio.src === "/api/rede/audio/aula/2",
         "a cue in another chapter switches the chapter");
  audio.duration = 600; audio.readyState = 1; audio.fire("loadedmetadata");
  assert(audio.currentTime === 30.25,
         "and lands on the cue once metadata exists: " + audio.currentTime);
  assert(fetched.filter((u) => u.endsWith("/2")).length === 1,
         "the open chapter is not refetched under the reader");

  // Previous into the chapter without a transcript: the panel keeps
  // the chapter being read and says what is playing. Previous again
  // into a transcribed chapter: the panel follows the audio.
  audio.currentTime = 0; $("prevBtn").click();
  await settle();
  assert(audio.src === "/api/rede/audio/aula/1", "chapter 2 playing");
  assert(!$("transcriptPanel").hidden
         && $("transcriptList").children.length === 2
         && $("transcriptSub").textContent.includes("ouvindo o capítulo 2"),
         "a bare chapter never throws the reading away");
  audio.currentTime = 0; $("prevBtn").click();
  await settle();
  assert(audio.src === "/api/rede/audio/aula/0"
         && $("transcriptList").children.length === 4,
         "a transcribed chapter brings the panel along");

  // The 5-second poll must not rebuild the list under a search.
  await typeSearch(page, "rio");
  const kept = $("transcriptList").children[0];
  page.intervals[0]();
  await settle();
  assert($("transcriptList").children[0] === kept
         && $("transcriptSearch").value === "rio",
         "the poll keeps the search and its nodes standing");
  await typeSearch(page, "");

  $("langEn").click();
  assert($("transcriptBtn").textContent.includes("Transcript")
         && $("transcriptTitle").textContent.includes("Transcript")
         && $("transcriptSub").textContent.includes("Chapter 1 of 3"),
         "the panel follows the page language");
  $("langPt").click();
  assert($("transcriptBtn").textContent.includes("Transcrição"),
         "and back to Portuguese");

  $("transcriptClose").click();
  assert($("transcriptPanel").hidden
         && $("transcriptBtn").getAttribute("aria-expanded") === "false",
         "closing closes");
  $("playShelfBtn").click();
  assert($("transcriptBtn").hidden && $("transcriptPanel").hidden,
         "a shelf track promises no transcript it does not have");
  console.log("PASS transcript_flow " + checks);
} else if (scenario === "transcript_degrade_error") {
  const status = statusOf([
    work("antiga"),                                   // old backend: no field
    work("vazia", { transcript_chapters: [] }),
    work("invalida", { chapter_count: 2,
                       transcript_chapters: [99, -1, 1.5, "0", null] }),
    work("tardia", { chapter_count: 3, transcript_chapters: [1, 2] }),
  ]);
  let tardiaHere = false;
  const fetched = [];
  const api = (url) => {
    if (url === "/api/rede/status") {
      return reply(true, JSON.parse(JSON.stringify(status)));
    }
    fetched.push(url);
    if (url === "/api/rede/transcricao/tardia/1") {
      return tardiaHere ? vttReply(VTT_AULA_2) : absent();
    }
    if (url === "/api/rede/transcricao/tardia/2") {
      return vttReply("isto não é WebVTT de jeito nenhum");
    }
    return absent();
  };
  const page = await loadSite({ api });
  const { $, audio } = page;

  listen(page, "antiga");
  assert($("transcriptBtn").hidden,
         "an old backend without the field shows nothing, breaks nothing");
  // The transcript arrives on a later sync while the work plays.
  status.works[0].transcript_chapters = [0];
  page.intervals[0]();
  await settle();
  assert(!$("transcriptBtn").hidden,
         "a transcript that arrives while playing appears by itself");
  listen(page, "vazia");
  assert($("transcriptBtn").hidden, "an empty list promises nothing");
  listen(page, "invalida");
  assert($("transcriptBtn").hidden,
         "indexes outside the work are never offered");

  // Playing chapter 1, transcripts only later: the control still
  // shows and opens the first transcribed chapter, saying so.
  listen(page, "tardia");
  assert(audio.src === "/api/rede/audio/tardia/0"
         && !$("transcriptBtn").hidden,
         "a later transcript is still reachable");
  $("transcriptBtn").click();
  await settle();
  assert(fetched.includes("/api/rede/transcricao/tardia/1"),
         "it opens the first transcribed chapter");
  assert(!$("transcriptError").hidden
         && $("transcriptError").textContent.includes("Não consegui")
         && $("transcriptList").children.length === 0,
         "a 404 is an honest error in the panel, not silence");
  assert(!$("transcriptRetry").hidden, "with a way to try again");
  tardiaHere = true;
  $("transcriptRetry").click();
  await settle();
  assert($("transcriptError").hidden
         && $("transcriptList").children.length === 2,
         "trying again after it arrives just works");
  assert($("transcriptSub").textContent.includes("Capítulo 2 de 3")
         && $("transcriptSub").textContent.includes("ouvindo o capítulo 1"),
         "and the panel says which chapter is which");

  $("transcriptChapters").children[1].click();
  await settle();
  assert(!$("transcriptError").hidden
         && $("transcriptError").textContent.includes("formato"),
         "a transcript that is not WebVTT is named as such");
  console.log("PASS transcript_degrade_error " + checks);
} else if (scenario === "transcript_long") {
  // An hour of speech is thousands of cues; a cheap phone gets a
  // bounded list and a search over the whole chapter, never a freeze.
  const stamp = (s) => String(Math.floor(s / 60)).padStart(2, "0") + ":"
    + String(s % 60).padStart(2, "0") + ".000";
  const blocks = ["WEBVTT", ""];
  for (let i = 0; i < 1100; i++) {
    blocks.push(stamp(i * 3) + " --> " + stamp(i * 3 + 3),
                i === 1099 ? "A agulha no palheiro." : "Trecho número " + i + ".",
                "");
  }
  const status = statusOf([
    work("longa", { transcript_chapters: [0] }),
  ]);
  const api = (url) => url === "/api/rede/status"
    ? reply(true, JSON.parse(JSON.stringify(status)))
    : vttReply(blocks.join("\n"));
  const page = await loadSite({ api });
  const { $ } = page;
  listen(page, "longa");
  $("transcriptBtn").click();
  await settle();
  assert($("transcriptList").children.length === 250,  /* cycle 40: measured, was 1,000 */
         "the list is bounded: " + $("transcriptList").children.length);
  assert($("transcriptStatus").textContent.includes("1100")
         && $("transcriptStatus").textContent.includes("busque"),
         "and says how to reach the rest: " + $("transcriptStatus").textContent);
  await typeSearch(page, "agulha");
  const cues = $("transcriptList").children;
  assert(cues.length === 1 && cues[0].textContent.includes("agulha"),
         "the search covers cues beyond the bounded list");
  console.log("PASS transcript_long " + checks);
} else if (scenario === "transcript_window") {
  // Cycle 77: without a search, a chapter longer than the drawn cap
  // shows a window of 250 cues around the passage being heard, so
  // listening past cue 250 keeps the heard passage drawn and marked.
  const stamp = (s) => String(Math.floor(s / 60)).padStart(2, "0") + ":"
    + String(s % 60).padStart(2, "0") + ".000";
  const blocks = ["WEBVTT", ""];
  for (let i = 0; i < 900; i++) {
    blocks.push(stamp(i * 3) + " --> " + stamp(i * 3 + 3),
                "Trecho número " + i + ".", "");
  }
  const status = statusOf([
    work("longa900", { transcript_chapters: [0] }),
  ]);
  const api = (url) => url === "/api/rede/status"
    ? reply(true, JSON.parse(JSON.stringify(status)))
    : vttReply(blocks.join("\n"));
  const openAt = async (seconds) => {
    const page = await loadSite({ api });
    listen(page, "longa900");
    page.audio.currentTime = seconds;
    page.$("transcriptBtn").click();
    await settle();
    return page;
  };
  const texts = (page) => page.$("transcriptList").children
    .map((c) => c.textContent);
  const activeRow = (page) => page.$("transcriptList").children
    .find((c) => c.getAttribute("aria-current") === "true");

  // (a) Position at cue ~600 before opening: the drawn window holds
  // that cue (re-anchored ~60 cues back), cue 0 is not drawn, and
  // the status line names the shown interval honestly.
  {
    const page = await openAt(600 * 3 + 1);
    const { $ } = page;
    const rows = texts(page);
    assert(rows.length === 250, "window draws the cap: " + rows.length);
    assert(rows.some((t) => t.includes("número 540.")),
           "window starts 60 cues before the active one");
    assert(rows.some((t) => t.includes("número 600.")),
           "the cue being heard is drawn");
    assert(!rows.some((t) => t.includes("número 0.")),
           "cue 0 is outside the window and not drawn");
    assert($("transcriptStatus").textContent
             .includes("trechos 541–790 de 900")
           && $("transcriptStatus").textContent.includes("acompanha"),
           "status names the window: " + $("transcriptStatus").textContent);
    const active = activeRow(page);
    assert(active && active.textContent.includes("número 600.")
           && active.classList.contains("is-active"),
           "the heard cue is marked inside the window");
  }

  // (b) Position at the start: the window is the first 250, as before.
  {
    const page = await openAt(1);
    const { $ } = page;
    const rows = texts(page);
    assert(rows.length === 250 && rows[0].includes("número 0.")
           && rows.some((t) => t.includes("número 249."))
           && !rows.some((t) => t.includes("número 250.")),
           "the opening window is cues 1-250");
    assert($("transcriptStatus").textContent
             .includes("trechos 1–250 de 900"),
           "status names the first window: "
             + $("transcriptStatus").textContent);
  }

  // (c) Listening crosses the window's edge: the window moves once,
  // the new active cue is marked, and further ticks inside the new
  // window redraw nothing.
  {
    const page = await openAt(1);
    const { $, audio } = page;
    audio.currentTime = 250 * 3 + 1;
    audio.fire("timeupdate");
    const rows = texts(page);
    assert(rows.some((t) => t.includes("número 250."))
           && !rows.some((t) => t.includes("número 0.")),
           "crossing the edge moved the window");
    assert($("transcriptStatus").textContent
             .includes("trechos 191–440 de 900"),
           "status follows the moved window: "
             + $("transcriptStatus").textContent);
    const active = activeRow(page);
    assert(active && active.textContent.includes("número 250."),
           "the cue that crossed the edge is marked aria-current");
    assert($("transcriptList").scrollTop
             === Math.max(0, active.offsetTop
                            - $("transcriptList").clientHeight / 3),
           "the list itself scrolled to the active cue");
    const kept = $("transcriptList").children[0];
    audio.currentTime = 251 * 3 + 1;
    audio.fire("timeupdate");
    assert($("transcriptList").children[0] === kept,
           "a tick inside the window redraws nothing");
    const now = activeRow(page);
    assert(now && now.textContent.includes("número 251."),
           "the mark still follows inside the window");
    $("langEn").click();
    assert($("transcriptStatus").textContent
             .includes("Showing passages 191–440 of 900"),
           "the window line speaks English too: "
             + $("transcriptStatus").textContent);
  }
  console.log("PASS transcript_window " + checks);
} else {
  console.error("unknown scenario " + scenario);
  process.exit(2);
}
