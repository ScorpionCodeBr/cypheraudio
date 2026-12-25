// Behaviour harness for adding a transcript with a local work:
// runs the real site/app.js in a fresh VM context against a stub DOM
// (emulation, labelled as such -- no real browser), tapping the same
// controls a person taps. Blob and TextDecoder are the runtime's
// real ones, so the exact bytes that would be sent are read back.
// Usage: node tests/ui_add_transcript_harness.mjs <scenario>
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
    abort() { this.aborts = (this.aborts || 0) + 1; }
  }
  const ctx = {
    document, window, navigator: {}, console,
    localStorage: makeStorage(),
    XMLHttpRequest: FakeXhr, Blob, TextDecoder,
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

if (scenario === "add_transcript") {
  const status = { enabled: false, peers_online: 0, downloads: {},
                   blocked_works: [], works: [], curators: [],
                   last_error: "" };
  const api = (url) => {
    if (url === "/api/rede/status") {
      return reply(true, JSON.parse(JSON.stringify(status)));
    }
    throw new Error("the upload must not go through fetch: " + url);
  };
  const page = await loadSite({ api });
  const $ = page.$;
  const audioBytes = new TextEncoder().encode("RIFF-audio-de-verdade");
  const audio = new Blob([audioBytes], { type: "audio/wav" });
  const vtt = "WEBVTT\r\n\r\n00:00.000 --> 00:02.000\r\n"
    + "Olá, conhecimento que ninguém pode calar.\r\n";
  const vttBytes = new TextEncoder().encode(vtt);
  const fill = (transcript) => {
    $("redeAddFile").files = [audio];
    $("redeAddTitleInput").value = "Aula";
    $("redeAddAuthorInput").value = "Autora";
    $("redeAddLicenseInput").value = "CC0";
    $("redeAddTranscriptFile").files = transcript ? [transcript] : [];
  };
  const msg = () => $("redeAddMsg").textContent;

  // 1. The common mistakes cost a plain word beside the form, never
  // a whole audio upload: a backwards .srt, plain text, a header
  // with no speech, a broken timing among good cues, and a file too
  // large to be one chapter. (A good .srt is welcome: step 6b.)
  for (const [name, file, word] of [
    ["backwards srt",
     new Blob(["1\n00:00:05,000 --> 00:00:02,000\nLegenda.\n"]), "SRT"],
    ["plain text", new Blob(["palavras sem tempos\n"]), "SRT"],
    ["srt no words",
     new Blob(["1\n00:00:01,000 --> 00:00:02,000\n\n"]), "SRT"],
    ["header only", new Blob(["WEBVTT\n"]), "WebVTT"],
    ["broken cue", new Blob([vtt + "\nquando --> depois\nFala.\n"]),
     "WebVTT"],
    ["backwards cue",
     new Blob(["WEBVTT\n\n00:05.000 --> 00:01.000\nFala.\n"]), "WebVTT"],
    ["empty", new Blob([]), "WebVTT"],
    ["too large", { size: 4 * 1024 * 1024 + 1,
                    arrayBuffer: () => { throw new Error("read!"); } },
     "4 MB"],
  ]) {
    fill(file);
    $("redeAddBtn").click();
    await settle();
    assert(page.xhrs.length === 0, name + ": nothing was sent");
    assert(msg().includes(word) && msg().includes("Nada foi enviado"),
           name + ": a plain word beside the form: " + msg());
    assert(msg().includes("o áudio escolhido continua aqui"),
           name + ": the chosen audio is not lost");
    assert($("redeAddBtn").disabled === false,
           name + ": the button is free again");
    assert($("redeAddFile").files[0] === audio
           && $("redeAddTitleInput").value === "Aula",
           name + ": every choice still in the form");
  }

  // 2. Damaged UTF-8 is caught here too, not after the upload:
  // many sound accents and one truncated character is damage, not
  // Windows-1252 (a real Windows-1252 file is welcome -- the
  // encoding test proves it against the backend oracle).
  fill(new Blob([new Uint8Array(
    [...new TextEncoder().encode(
      "WEBVTT\n\n00:00.000 --> 00:01.000\n"
      + "cora\u00e7\u00e3o a\u00e7\u00e3o li\u00e7\u00e3o manh\u00e3 "), 0xc3])]));
  $("redeAddBtn").click();
  await settle();
  assert(page.xhrs.length === 0 && msg().includes("UTF-8"),
         "broken UTF-8 refused before sending: " + msg());

  // 3. A good .vtt rides first in the same request, its byte count
  // declared, the audio after it -- the exact bytes chosen, CRLF
  // and accents included.
  fill(new Blob([vttBytes], { type: "text/vtt" }));
  $("redeAddBtn").click();
  await settle();
  assert(page.xhrs.length === 1, "one upload request");
  const xhr = page.xhrs[0];
  assert(xhr.url.includes("&transcricao_bytes=" + vttBytes.length),
         "the byte count is declared: " + xhr.url);
  const sent = new Uint8Array(await xhr.body.arrayBuffer());
  const wanted = new Uint8Array(vttBytes.length + audioBytes.length);
  wanted.set(vttBytes); wanted.set(audioBytes, vttBytes.length);
  assert(sent.length === wanted.length
         && sent.every((b, i) => b === wanted[i]),
         "transcript first, then the audio, byte for byte");
  assert($("redeAddBtn").disabled === true, "button held while sending");
  xhr.status = 200;
  xhr.responseText = JSON.stringify({ ok: true, work_id: "x".repeat(64) });
  xhr.onload();
  await settle();
  assert(msg().includes("Áudio e transcrição colocados"),
         "success names the transcript too: " + msg());
  assert($("redeAddBtn").disabled === false, "button free again");

  // 4. The app's own gate is stricter than this mirror: its refusal
  // is shown in its own words, and nothing stays stuck.
  fill(new Blob([vttBytes], { type: "text/vtt" }));
  $("redeAddBtn").click();
  await settle();
  const refused = page.xhrs[1];
  refused.status = 400;
  refused.responseText = JSON.stringify({ erro:
    "Esse arquivo não é uma transcrição WebVTT válida. Nada foi guardado." });
  refused.onload();
  await settle();
  assert(msg().includes("Nada foi guardado"),
         "the backend refusal in its own words: " + msg());
  assert($("redeAddBtn").disabled === false
         && $("redeAddProgress").hidden === true, "nothing stuck");

  // 5. No transcript is the old upload, unchanged and immediate:
  // the audio file itself, no declared count, no waiting.
  fill(null);
  $("redeAddBtn").click();
  assert(page.xhrs.length === 3, "sent at once, as before");
  assert(page.xhrs[2].body === audio
         && !page.xhrs[2].url.includes("transcricao_bytes"),
         "the raw audio, exactly as before");
  page.xhrs[2].status = 200;
  page.xhrs[2].responseText = JSON.stringify({ ok: true });
  page.xhrs[2].onload();
  await settle();
  assert(msg().includes("Áudio colocado na sua prateleira"),
         "the plain success stays plain: " + msg());

  // 6. The crossing: cancelling an upload that carries a
  // transcript aborts that same single request, with the honest
  // word for the phase, and the form is usable again at once.
  fill(new Blob([vttBytes], { type: "text/vtt" }));
  $("redeAddBtn").click();
  await settle();
  const canceled = page.xhrs[3];
  assert(canceled.url.includes("transcricao_bytes="),
         "the canceled request is the one carrying the transcript");
  canceled.upload.onprogress(
    { lengthComputable: true, loaded: 10, total: 100 });
  $("redeAddCancel").click();
  assert(canceled.aborts === 1, "the tap aborts the combined request");
  canceled.onabort();
  await settle();
  assert(msg().includes("Envio cancelado"),
         "the sending-phase word, not a generic failure: " + msg());
  assert($("redeAddBtn").disabled === false
         && $("redeAddProgress").hidden === true,
         "nothing stuck after cancelling with a transcript");

  // 6b. A real .srt, the file a person usually has: BOM, CRLF, a
  // wrong index, one-digit hours, tags, positioning and a missing
  // blank line pass the mirror, ride first exactly as chosen (the
  // app converts, never the page), and the success says so.
  const srt = "\uFEFF7\r\n0:00:01,5 --> 0:00:03,500 X1:10 X2:600\r\n"
    + "<i>O coração</i> aprende\r\nsegunda linha\r\n"
    + "2\r\n00:04,000 --> 00:05,000\r\nColada, sem linha em branco.\r\n";
  const srtBytes = new TextEncoder().encode(srt);
  fill(new Blob([srtBytes], { type: "application/x-subrip" }));
  $("redeAddBtn").click();
  await settle();
  assert(page.xhrs.length === 5, "the .srt was sent: " + msg());
  const srtXhr = page.xhrs[4];
  assert(srtXhr.url.includes("&transcricao_bytes=" + srtBytes.length),
         "its real byte count declared: " + srtXhr.url);
  const srtSent = new Uint8Array(await srtXhr.body.arrayBuffer());
  const srtWanted = new Uint8Array(srtBytes.length + audioBytes.length);
  srtWanted.set(srtBytes); srtWanted.set(audioBytes, srtBytes.length);
  assert(srtSent.every((b, i) => b === srtWanted[i]),
         "the chosen .srt bytes first, then the audio, byte for byte");
  srtXhr.status = 200;
  srtXhr.responseText = JSON.stringify({ ok: true, work_id: "y".repeat(64) });
  srtXhr.onload();
  await settle();
  assert(msg().includes("convertido para WebVTT")
         && msg().includes("hash prova"),
         "the success names the conversion honestly: " + msg());
  assert($("redeAddBtn").disabled === false, "button free again");

  // 7. The same refusal in English, beside the same form.
  $("langEn").click();
  fill(new Blob(["1\n00:00:05,000 --> 00:00:02,000\nSubtitle.\n"]));
  $("redeAddBtn").click();
  await settle();
  assert(page.xhrs.length === 5, "still nothing sent in English");
  assert(msg().includes("Nothing was sent")
         && msg().includes("still here"),
         "the refusal follows the page language: " + msg());
} else {
  console.error("unknown scenario", scenario);
  process.exit(2);
}
console.log("PASS", scenario, checks);
