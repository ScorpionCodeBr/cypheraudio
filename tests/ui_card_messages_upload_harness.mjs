// Behaviour harness for network-card messages and honest add-audio
// upload progress: runs the real site/app.js in a fresh VM context
// against a stub DOM (emulation, labelled as such -- no real
// browser), tapping the same controls a person taps.
// Usage: node tests/ui_card_messages_upload_harness.mjs <scenario>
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
    // Recorded, not answered: the scenario fires onabort itself, as
    // the browser would, so the instant between the tap and the
    // abort event can be inspected too.
    abort() { this.aborts = (this.aborts || 0) + 1; }
  }
  const ctx = {
    document, window, navigator: {}, console,
    localStorage: makeStorage(),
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

if (scenario === "card_messages") {
  // A shelf screens long: the card a person taps is nowhere near
  // the panel at the top of the section.
  const status = {
    enabled: true, peers_online: 2, last_error: "", downloads: {},
    works: [
      work("a-remota"),
      work("b-local", { trust: "followed", local: true }),
      work("c-minha", { trust: "own", local: true }),
      work("e-baixando"),
      work("f-ouvir"),
      work("g-espera"),
    ],
    curators: [{ public_key: "k".repeat(64), name: "Curadora Teste",
                 works: 3, trust: "new" }],
    blocked_works: [{ work_id: "d-bloqueada", title: "Obra d-bloqueada",
                      author: "Autora d" }],
  };
  let curatorAttempts = 0;
  let esperaPolls = 0;
  const api = (url, init) => {
    if (url === "/api/rede/status") {
      if (status.downloads["g-espera"]) {
        esperaPolls++;
        if (esperaPolls >= 3) {
          delete status.downloads["g-espera"];
          status.works.find((w) => w.work_id === "g-espera").local = true;
        }
      }
      return reply(true, JSON.parse(JSON.stringify(status)));
    }
    const body = JSON.parse((init && init.body) || "{}");
    if (url === "/api/rede/baixar") {
      if (body.work_id === "a-remota" || body.work_id === "f-ouvir") {
        return reply(false, { erro: "A rede está desligada. Ligue "
          + "“Conectar à rede” para baixar esta obra." });
      }
      status.downloads[body.work_id] = { done: 2, total: 10 };
      return reply(true, { ok: true });
    }
    if (url === "/api/rede/fixar") {
      status.works.find((w) => w.work_id === body.work_id).pinned =
        body.fixado;
      return reply(true, { ok: true });
    }
    if (url === "/api/rede/curador") {
      curatorAttempts++;
      if (curatorAttempts === 1) {
        return reply(false, { erro: "Curador inválido." });
      }
      status.curators[0].trust = "followed";
      return reply(true, { ok: true });
    }
    if (url === "/api/rede/bloquear-obra") {
      const w = status.works.find((x) => x.work_id === body.work_id);
      status.works = status.works.filter((x) => x !== w);
      status.blocked_works.push({ work_id: w.work_id, title: w.title,
                                  author: w.author });
      return reply(true, { ok: true });
    }
    if (url === "/api/rede/desbloquear-obra") {
      status.blocked_works = status.blocked_works.filter(
        (w) => w.work_id !== body.work_id);
      return reply(true, { ok: true });
    }
    if (url === "/api/rede/remover") {
      status.works = status.works.filter(
        (w) => w.work_id !== body.work_id);
      return reply(true, { ok: true });
    }
    throw new Error("unexpected api " + url);
  };
  const page = await loadSite({ api });
  const $ = page.$;
  const obras = () => $("redeObras").allHtml();
  const curadores = () => $("redeCuradores").allHtml();
  const tap = (attr, id) => {
    const b = page.buttons(attr).find((x) => x.getAttribute(attr) === id);
    assert(!!b, "button " + attr + "=" + id + " on screen");
    b.click();
  };
  const poll = async () => { page.intervals.forEach((fn) => fn()); await settle(); };

  // 1. Download refused: the word lands on that card, not at the top.
  tap("data-net-download", "a-remota");
  await settle();
  assert(obras().includes("A rede está desligada"),
         "download error on the card: " + obras());
  assert(!$("redeMsg").textContent.includes("A rede está desligada"),
         "download error not dumped at the top");

  // 2. The 5-second poll re-renders every card and brings a general
  // sync error to the top; the card must keep its own word.
  status.last_error = "A sincronização falhou agora.";
  await poll();
  assert($("redeMsg").textContent === "A sincronização falhou agora.",
         "general error still in the top panel");
  assert(obras().includes("A rede está desligada"),
         "poll does not erase the card error before it is read");
  status.last_error = "";

  // 3. Listen on a remote work that cannot download: same card.
  tap("data-net-listen", "f-ouvir");
  await settle();
  assert(obras().split("A rede está desligada").length - 1 === 2,
         "listen error on its own card too");

  // 4. Pin success speaks on the card, survives the poll, follows EN.
  tap("data-net-pin", "b-local");
  await settle();
  assert(obras().includes("Fixada neste aparelho"),
         "pin success on the card: " + obras());
  await poll();
  assert(obras().includes("Fixada neste aparelho"),
         "pin success survives the poll");
  $("langEn").click();
  assert(obras().includes("Pinned on this device"),
         "card message follows EN");
  assert(obras().includes("A rede está desligada"),
         "a backend error keeps the backend's own words in EN");
  $("langPt").click();
  assert(obras().includes("Fixada neste aparelho"), "and back to PT");

  // 5. A download that really starts shows its progress on the card
  // and says nothing at the top.
  tap("data-net-download", "e-baixando");
  await settle();
  assert(obras().includes("Baixando blocos verificados: 2/10"),
         "download progress on the card");
  assert($("redeMsg").textContent !== "Download pedido.",
         "no download word at the top");

  // 6. Curator error beside the curator row; success replaces it.
  page.buttons("data-curator")[0].click();
  await settle();
  assert(curadores().includes("Curador inválido."),
         "curator error beside the row: " + curadores());
  assert($("redeMsg").textContent !== "Curador inválido.",
         "curator error not at the top");
  await poll();
  assert(curadores().includes("Curador inválido."),
         "poll keeps the curator error");
  page.buttons("data-curator")
    .find((b) => b.getAttribute("data-acao") === "seguir").click();
  await settle();
  assert(curadores().includes("Você agora segue"),
         "follow success beside the row: " + curadores());
  assert(!curadores().includes("Curador inválido."),
         "the old error is replaced, not stacked");

  // 7. Blocking a work: the confirmation travels with the work into
  // the blocked list, where the undo button is.
  tap("data-net-block", "a-remota");
  await settle();
  assert(curadores().includes("foi bloqueada"),
         "block confirmation with the blocked work: " + curadores());
  assert(!obras().includes("Obra a-remota"), "blocked work left the cards");

  // 8. Unblocking: the row vanishes, so the word must not vanish
  // with it -- it stays as a notice a person can read and close.
  tap("data-net-unblock", "d-bloqueada");
  await settle();
  assert($("redeAvisos").allHtml().includes("foi desbloqueada"),
         "unblock notice survives the row: " + $("redeAvisos").allHtml());
  await poll();
  assert($("redeAvisos").allHtml().includes("foi desbloqueada"),
         "poll does not erase the notice");

  // 9. Removing your own work: card gone, confirmation not gone.
  tap("data-net-remove", "c-minha");
  await settle();
  assert($("redeAvisos").allHtml().includes("saiu da sua prateleira"),
         "own-removal notice: " + $("redeAvisos").allHtml());
  // Notices can be closed, one at a time.
  const closes = page.buttons("data-net-dismiss");
  assert(closes.length === 2, "two notices, two close buttons");
  closes[0].click();
  await settle();
  assert(page.buttons("data-net-dismiss").length === 1,
         "closing one notice leaves the other");

  // 10. Listen while it downloads: the card says it is waiting, and
  // the word clears when the play actually starts.
  tap("data-net-listen", "g-espera");
  await settle(); await settle();
  assert(page.audio.src.includes("/api/rede/audio/g-espera/"),
         "play started once local: " + page.audio.src);
  assert(!obras().includes("Baixando para tocar"),
         "waiting word cleared once playing");
} else if (scenario === "upload_progress") {
  const status = { enabled: false, peers_online: 0, downloads: {},
                   blocked_works: [], works: [], curators: [],
                   last_error: "" };
  const api = (url) => {
    if (url === "/api/rede/status") {
      return reply(true, JSON.parse(JSON.stringify(status)));
    }
    throw new Error("upload must not go through fetch: " + url);
  };
  const page = await loadSite({ api });
  const $ = page.$;
  assert($("rede").hidden === false, "network section up in the app");
  assert($("redeAddProgress").hidden === true,
         "no progress bar before anything is sent");
  const fill = () => {
    $("redeAddFile").files = [{ type: "audio/mpeg", name: "aula.mp3",
                                size: 100 }];
    $("redeAddTitleInput").value = "Aula grande";
    $("redeAddAuthorInput").value = "Autora";
    $("redeAddLicenseInput").value = "CC0";
  };
  fill();
  $("redeAddBtn").click();
  assert(page.xhrs.length === 1, "one upload request");
  const xhr = page.xhrs[0];
  assert(xhr.method === "POST"
         && xhr.url.startsWith("/api/rede/adicionar-audio?"),
         "same endpoint as before: " + xhr.url);
  assert(xhr.headers["X-VOX"] === "1", "local-app header kept");
  assert($("redeAddBtn").disabled === true, "button held while sending");
  $("redeAddBtn").click();
  assert(page.xhrs.length === 1, "a second tap sends nothing twice");

  // Real browser upload progress, shown as what it is: the file
  // going to VOX on this device -- never a made-up server stage.
  xhr.upload.onprogress({ lengthComputable: true, loaded: 25, total: 100 });
  assert($("redeAddProgress").hidden === false, "progress visible");
  assert($("redeAddBar").getAttribute("value") === "25",
         "bar at the real 25%: " + $("redeAddBar").getAttribute("value"));
  assert($("redeAddProgressText").textContent.includes("25%"),
         "words at 25%: " + $("redeAddProgressText").textContent);
  $("langEn").click();
  assert($("redeAddProgressText").textContent.includes("Sending the file"),
         "progress follows EN mid-upload");
  $("langPt").click();
  xhr.upload.onprogress({ lengthComputable: true, loaded: 100, total: 100 });
  xhr.upload.onload();
  // Sent is not saved: the local app is still checking and storing,
  // and the bar must not pretend to know that percentage.
  assert($("redeAddProgressText").textContent.includes("conferindo e guardando"),
         "honest saving word: " + $("redeAddProgressText").textContent);
  assert($("redeAddBar").getAttribute("value") == null,
         "no invented percentage while the app saves");
  xhr.status = 200;
  xhr.responseText = JSON.stringify({ ok: true, work_id: "x".repeat(64) });
  xhr.onload();
  await settle();
  assert($("redeAddMsg").textContent.includes("Áudio colocado na sua prateleira"),
         "success beside the form");
  assert($("redeAddProgress").hidden === true, "progress done and gone");
  assert($("redeAddBtn").disabled === false, "button free again");

  // The backend refuses (too big): its own word, bar gone, retry free.
  fill();
  $("redeAddBtn").click();
  const refused = page.xhrs[1];
  refused.upload.onprogress({ lengthComputable: true, loaded: 40, total: 100 });
  refused.status = 400;
  refused.responseText = JSON.stringify(
    { erro: "O arquivo de áudio é grande demais ou está vazio." });
  refused.onload();
  await settle();
  assert($("redeAddMsg").textContent
           === "O arquivo de áudio é grande demais ou está vazio.",
         "backend refusal in its own words");
  assert($("redeAddProgress").hidden === true, "no stuck bar on refusal");
  assert($("redeAddBtn").disabled === false, "retry free after refusal");

  // The request itself dies: a plain word, never silence or a stuck bar.
  fill();
  $("redeAddBtn").click();
  page.xhrs[2].onerror();
  await settle();
  assert($("redeAddMsg").textContent.includes("Não consegui enviar"),
         "dead request speaks: " + $("redeAddMsg").textContent);
  assert($("redeAddProgress").hidden === true
         && $("redeAddBtn").disabled === false,
         "nothing stuck after a dead request");
} else if (scenario === "cancel_upload_sending"
           || scenario === "cancel_upload_saving") {
  // Stopping an add-audio upload, in the phase the tap lands in.
  // Sending: the backend throws an interrupted body away, so the
  // word may say so -- with the one honest edge, a file that had
  // already arrived whole at the instant of the tap. Saving: the
  // file is already with the app and an abort only stops the
  // waiting, so the word must never promise nothing was added.
  const saving = scenario === "cancel_upload_saving";
  const status = { enabled: false, peers_online: 0, downloads: {},
                   blocked_works: [], works: [], curators: [],
                   last_error: "" };
  let statusReads = 0;
  const api = (url) => {
    if (url === "/api/rede/status") {
      statusReads++;
      return reply(true, JSON.parse(JSON.stringify(status)));
    }
    throw new Error("upload must not go through fetch: " + url);
  };
  const page = await loadSite({ api });
  const $ = page.$;
  // Nothing in flight: the control is a no-op, never a crash.
  $("redeAddCancel").click();
  assert(page.xhrs.length === 0, "cancel with no upload sends nothing");
  const fill = () => {
    $("redeAddFile").files = [{ type: "audio/mpeg", name: "aula.mp3",
                                size: 100 }];
    $("redeAddTitleInput").value = "Aula grande";
    $("redeAddAuthorInput").value = "Autora";
    $("redeAddLicenseInput").value = "CC0";
  };
  fill();
  $("redeAddBtn").click();
  const xhr = page.xhrs[0];
  assert($("redeAddProgress").hidden === false
         && $("redeAddCancel").disabled === false,
         "cancel stands with the progress, live from the first byte");
  if (saving) {
    xhr.upload.onprogress({ lengthComputable: true, loaded: 100,
                            total: 100 });
    xhr.upload.onload();
    assert($("redeAddProgressText").textContent
             .includes("conferindo e guardando"),
           "in the saving phase before the tap");
  } else {
    xhr.upload.onprogress({ lengthComputable: true, loaded: 25,
                            total: 100 });
  }
  const readsBefore = statusReads;
  $("redeAddCancel").click();
  assert(xhr.aborts === 1, "the tap aborts the real request");
  assert($("redeAddCancel").disabled === true
         && $("redeAddProgressText").textContent.includes("Cancelando"),
         "immediate word, button held: "
         + $("redeAddProgressText").textContent);
  // An impatient second tap (the stub fires even a disabled button,
  // so the guard itself is what is proven) aborts nothing twice,
  // and a stray progress event cannot resurrect the upload.
  $("redeAddCancel").click();
  xhr.upload.onprogress({ lengthComputable: true, loaded: 90,
                          total: 100 });
  if (!saving) xhr.upload.onload();
  assert(xhr.aborts === 1, "double tap aborts once");
  assert($("redeAddProgressText").textContent.includes("Cancelando"),
         "stray events do not resurrect it: "
         + $("redeAddProgressText").textContent);
  xhr.onabort();
  await settle();
  const msg = $("redeAddMsg").textContent;
  if (saving) {
    assert(msg.includes("já tinha sido enviado")
           && msg.includes("pode terminar de conferir"),
           "saving word promises no undo: " + msg);
    assert(!msg.includes("nada foi adicionado")
           && !msg.includes("não entra na sua prateleira"),
           "never claims nothing was added: " + msg);
  } else {
    assert(msg.includes("Envio cancelado")
           && msg.includes("interrompido não entra na sua prateleira"),
           "sending word says what the backend does: " + msg);
    assert(msg.includes("já tivesse chegado inteiro"),
           "and names the one race it cannot rule out: " + msg);
  }
  assert(msg.includes("confira a lista"),
         "points at the list before a re-send: " + msg);
  assert($("redeAddProgress").hidden === true
         && $("redeAddBtn").disabled === false,
         "nothing stuck; the form is usable again");
  assert(statusReads > readsBefore,
         "the list is re-read, in case the file had arrived");
  // The 5-second poll keeps the word standing, and the language
  // switch re-renders it rather than freezing Portuguese.
  page.intervals.forEach((fn) => fn());
  await settle();
  assert($("redeAddMsg").textContent === msg, "poll keeps the word");
  $("langEn").click();
  const en = $("redeAddMsg").textContent;
  assert(saving ? en.includes("already been sent")
                    && en.includes("may finish checking")
                : en.includes("Upload canceled")
                    && en.includes("already arrived whole"),
         "EN parity for the same phase: " + en);
  $("langPt").click();
  // A new upload after the cancel really works, cancel live again.
  fill();
  $("redeAddBtn").click();
  assert(page.xhrs.length === 2, "a new upload goes out");
  assert($("redeAddCancel").disabled === false,
         "cancel live again for the new upload");
  const again = page.xhrs[1];
  again.upload.onload();
  again.status = 200;
  again.responseText = JSON.stringify({ ok: true,
                                        work_id: "x".repeat(64) });
  again.onload();
  await settle();
  assert($("redeAddMsg").textContent
           .includes("Áudio colocado na sua prateleira"),
         "the re-send lands: " + $("redeAddMsg").textContent);
  assert($("redeAddProgress").hidden === true
         && $("redeAddBtn").disabled === false, "and leaves no stuck bar");
} else {
  console.error("unknown scenario", scenario);
  process.exit(2);
}
console.log("PASS", scenario, checks);
