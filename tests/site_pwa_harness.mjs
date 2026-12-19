// Behaviour harness for the public shelf's offline shell: runs the
// real site/sw.js, and the real registration script taken out of
// site/index.html, in a fresh VM against fake caches, a fake network
// and fake events (emulation, labelled as such -- no real browser, so
// install prompts and update timing are not proven here). The fakes
// are independent of the worker: the network decides what it answers,
// the cache only stores what it is handed, and every assertion is on
// what a page would actually receive.
// Usage: node tests/site_pwa_harness.mjs <scenario>
// Prints "PASS <scenario> <checks>" or exits non-zero with the failure.
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const swJs = readFileSync(join(root, "site/sw.js"), "utf8");
const html = readFileSync(join(root, "site/index.html"), "utf8");
// A subpath on a shared origin, like the real publication: nothing
// may assume a root, and the neighbours have caches of their own.
const SCOPE = "https://shelves.example/cypheraudio/";
// No icon-512.png (cycle 57): the page never renders the manifest's
// install icon, so the shell neither fetches nor answers it.
const SHELL = ["index.html", "app.js", "style.css", "shelf.json",
  "icon.svg", "icon-192.png", "manifest.webmanifest"];
let checks = 0;
const assert = (cond, msg) => {
  checks++;
  if (!cond) { console.error("FAIL:", msg); process.exit(1); }
};

const response = (body, status = 200) => ({
  body, status, ok: status >= 200 && status < 300,
  clone() { return response(body, status); },
});

function makeWorker() {
  const state = {
    online: true, answers: new Map(), calls: [], failPut: false,
    store: new Map(), listeners: {}, delays: new Map(),
    putDelay: 0, waits: [],
  };
  const cacheOf = (name) => {
    if (!state.store.has(name)) state.store.set(name, new Map());
    const entries = state.store.get(name);
    return {
      put: async (key, res) => {
        if (state.putDelay) await new Promise(
          (done) => setTimeout(done, state.putDelay));
        if (state.failPut) throw new Error("quota");
        entries.set(String(key), res);
      },
      match: async (key) => entries.get(String(key)),
      delete: async (key) => entries.delete(String(key)),
    };
  };
  const sandbox = {
    URL, Promise, console, setTimeout, clearTimeout,
    caches: {
      open: async (name) => cacheOf(name),
      keys: async () => [...state.store.keys()],
      delete: async (name) => state.store.delete(name),
      // Deliberately present and poisoned: searching every cache on
      // a shared origin is the mistake this worker must not make.
      match: async () => response("ANOTHER PROJECT'S CACHE"),
    },
    fetch: async (input, init) => {
      const url = typeof input === "string" ? input : input.url;
      state.calls.push({ url, init });
      if (!state.online) throw new TypeError("offline");
      const delay = state.delays.get(url) || 0;
      if (delay) await new Promise((done) => setTimeout(done, delay));
      return state.answers.get(url) || response("net:" + url);
    },
  };
  sandbox.self = {
    registration: { scope: SCOPE },
    addEventListener: (name, fn) => { state.listeners[name] = fn; },
  };
  vm.createContext(sandbox);
  vm.runInContext(swJs, sandbox, { filename: "site/sw.js" });

  const fire = async (name, event = {}) => {
    let waited = null;
    state.listeners[name]({ ...event, waitUntil: (p) => { waited = p; } });
    if (waited) await waited;
  };
  // Returns undefined when the worker does not answer at all, which
  // in a browser means the request goes to the network untouched.
  const ask = (url, { method = "GET", mode = "cors", range = null } = {}) => {
    let answered;
    state.listeners.fetch({
      request: { url, method, mode,
                 headers: { get: (k) => (k === "range" ? range : null) } },
      respondWith: (p) => { answered = p; },
      waitUntil: (p) => { state.waits.push(p); },
    });
    return answered;
  };
  const kept = (name = "vox-shelf-v1") => state.store.get(name) || new Map();
  const settle = async () => {
    while (state.waits.length) await state.waits.shift();
  };
  return { state, fire, ask, kept, settle, sandbox };
}

async function installAndOffline() {
  const w = makeWorker();
  for (const name of SHELL) w.state.answers.set(SCOPE + name, response("v1:" + name));
  await w.fire("install");
  assert([...w.kept().keys()].sort().join(" ") ===
         SHELL.map((n) => SCOPE + n).sort().join(" "),
         "install keeps exactly the shell, under the scope: " +
         [...w.kept().keys()].join(","));
  assert(w.state.calls.every((c) => !/\/audio\/|\/download\/|\.exe/.test(c.url)),
         "install never fetches audio or the installer");
  assert(w.state.calls.every((c) => !c.url.endsWith("icon-512.png")),
         "nor the install icon the page never shows");
  assert(w.state.calls.every((c) => !c.init || !c.init.cache),
         "install reuses the HTTP cache the visit just paid for, " +
         "never a forced reload of the whole shell");

  w.state.online = false;
  for (const spelling of [SCOPE, SCOPE + "index.html",
                          SCOPE + "?from=a-shared-link"]) {
    const page = await w.ask(spelling, { mode: "navigate" });
    assert(page.body === "v1:index.html",
           "offline navigation " + spelling + " opens the shelf");
  }
  for (const name of ["app.js", "style.css", "shelf.json", "icon.svg"]) {
    const got = await w.ask(SCOPE + name);
    assert(got.body === "v1:" + name, "offline " + name + " is the kept copy");
  }

  // A flaky install must not abort the worker, and what was never
  // kept stays an honest network error instead of a neighbour's page.
  const flaky = makeWorker();
  flaky.state.answers.set(SCOPE + "shelf.json", response("gone", 404));
  await flaky.fire("install");
  assert(flaky.kept().has(SCOPE + "index.html") &&
         !flaky.kept().has(SCOPE + "shelf.json"),
         "one failed file neither aborts install nor gets kept");
  flaky.state.online = false;
  let refused = false;
  try { await flaky.ask(SCOPE + "shelf.json"); } catch { refused = true; }
  assert(refused, "nothing kept means a network error, not another cache");
}

async function networkFirst() {
  const w = makeWorker();
  for (const name of SHELL) w.state.answers.set(SCOPE + name, response("old:" + name));
  await w.fire("install");

  // The site changed. Online, the page must get the new script --
  // never the kept one -- and the kept one must be replaced.
  w.state.answers.set(SCOPE + "app.js", response("new:app.js"));
  const got = await w.ask(SCOPE + "app.js");
  assert(got.body === "new:app.js", "online load is the network's answer");
  assert(w.kept().get(SCOPE + "app.js").body === "new:app.js",
         "the kept copy was replaced, no version bump needed");
  w.state.online = false;
  assert((await w.ask(SCOPE + "app.js")).body === "new:app.js",
         "offline afterwards is the new copy, not the old");
  w.state.online = true;

  // An error status is still the network answering: it reaches the
  // page as itself, and it never overwrites the kept copy.
  for (const status of [404, 500]) {
    w.state.answers.set(SCOPE + "shelf.json", response("err", status));
    const answer = await w.ask(SCOPE + "shelf.json");
    assert(answer.status === status && answer.body === "err",
           status + " is not masked by a stale catalog");
    assert(w.kept().get(SCOPE + "shelf.json").body === "old:shelf.json",
           status + " was not kept");
  }

  // A redirect is served, never kept under the name it left.
  const moved = response("elsewhere"); moved.redirected = true;
  w.state.answers.set(SCOPE + "style.css", moved);
  assert((await w.ask(SCOPE + "style.css")).body === "elsewhere" &&
         w.kept().get(SCOPE + "style.css").body === "old:style.css",
         "redirected answer not kept");

  // A full disk on a cheap phone is not an outage.
  w.state.failPut = true;
  w.state.answers.set(SCOPE + "style.css", response("new:style.css"));
  assert((await w.ask(SCOPE + "style.css")).body === "new:style.css",
         "a refused cache write still serves the page");
  w.state.failPut = false;

  // A query string can neither poison nor miss the one entry.
  w.state.answers.set(SCOPE + "app.js?x=1", response("newer:app.js"));
  assert((await w.ask(SCOPE + "app.js?x=1")).body === "newer:app.js",
         "query spelling still goes to the network first");
  assert(!w.kept().has(SCOPE + "app.js?x=1") &&
         w.kept().get(SCOPE + "app.js").body === "newer:app.js",
         "one entry per file, whatever the query");
}

async function neverIntercepted() {
  const w = makeWorker();
  await w.fire("install");
  const before = w.state.calls.length;
  const untouched = [
    [SCOPE + "audio/bach-goldberg-aria.ogg", {}],
    [SCOPE + "download/CypherAudio-Setup-1.6.5.exe", {}],
    [SCOPE + "download/CypherAudio-Setup-1.6.5.exe.sha256", {}],
    [SCOPE + "api/rede/status", {}],
    ["https://shelves.example/api/rede/status", {}],
    ["https://shelves.example/other-project/app.js", {}],
    ["https://shelves.example/cypheraudio-lookalike/app.js", {}],
    ["https://elsewhere.example/cypheraudio/app.js", {}],
    [SCOPE + "sw.js", {}],
    // The manifest's install icon: the browser fetches it from the
    // network when a person actually installs, never this cache.
    [SCOPE + "icon-512.png", {}],
    [SCOPE + "robots.txt", {}],
    [SCOPE + "audio/", { mode: "navigate" }],
    [SCOPE + "no-such-page.html", { mode: "navigate" }],
    [SCOPE + "app.js", { method: "POST" }],
    [SCOPE + "app.js", { range: "bytes=0-99" }],
    [SCOPE + "audio/bach-goldberg-aria.ogg", { range: "bytes=0-" }],
    // The light encoding is audio too: never the shell's cache,
    // ranged or not, however small it is.
    [SCOPE + "audio-light/bach-goldberg-aria.ogg", {}],
    [SCOPE + "audio-light/bach-goldberg-aria.ogg", { range: "bytes=0-" }],
    [SCOPE + "audio-light/", { mode: "navigate" }],
  ];
  for (const [url, options] of untouched) {
    assert(w.ask(url, options) === undefined,
           "never answered by the worker: " + url + " " +
           JSON.stringify(options));
  }
  assert(w.state.calls.length === before,
         "and the worker fetched none of them itself");
}

async function activate() {
  const w = makeWorker();
  for (const name of ["vox-shelf-v0", "vox-shelf-v1", "cypheraudio-vox-v4",
                      "another-project-v9"]) {
    w.state.store.set(name, new Map([["k", response(name)]]));
  }
  // An older worker kept the large install icon in this same cache,
  // beside a neighbour's icon of the same name in theirs.
  w.state.store.get("vox-shelf-v1").set(SCOPE + "icon-512.png", response("big"));
  w.state.store.get("vox-shelf-v1").set(SCOPE + "app.js", response("kept"));
  w.state.store.get("another-project-v9")
    .set(SCOPE + "icon-512.png", response("theirs"));
  await w.fire("activate");
  assert([...w.state.store.keys()].sort().join(" ") ===
         "another-project-v9 cypheraudio-vox-v4 vox-shelf-v1",
         "only this shelf's old cache goes; the offline player and " +
         "the neighbours on the shared origin keep theirs");
  assert(!w.kept().has(SCOPE + "icon-512.png")
         && w.kept().get(SCOPE + "app.js").body === "kept"
         && w.kept().has("k"),
         "the unserved install icon leaves, the kept shell stays whole");
  assert(w.state.store.get("another-project-v9")
           .get(SCOPE + "icon-512.png").body === "theirs",
         "and nobody else's cache is tidied for them");
}

function registrationGuard() {
  const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)]
    .map((m) => m[1]).filter((s) => s.includes("serviceWorker"));
  assert(scripts.length === 1, "exactly one registration script in the page");
  const run = (href, { supported = true } = {}) => {
    const url = new URL(href);
    const seen = { registered: [], onLoad: null };
    const sandbox = {
      console,
      navigator: supported ? { serviceWorker: { register: (path) => {
        seen.registered.push(path); return Promise.resolve();
      } } } : {},
      window: {
        location: { protocol: url.protocol, hostname: url.hostname },
        addEventListener: (name, fn) => { if (name === "load") seen.onLoad = fn; },
      },
    };
    vm.createContext(sandbox);
    vm.runInContext(scripts[0], sandbox, { filename: "index.html#offline" });
    return seen;
  };

  const publicSite = run("https://shelves.example/cypheraudio/");
  assert(publicSite.registered.length === 0 && publicSite.onLoad,
         "registration waits for load, it does not race the page");
  publicSite.onLoad();
  assert(publicSite.registered.join() === "sw.js",
         "public HTTPS registers the relative worker, subpath and all");
  // A public host that merely starts with 127 is not loopback.
  const lookalike = run("https://127.shelves.example/cypheraudio/");
  lookalike.onLoad && lookalike.onLoad();
  assert(lookalike.registered.join() === "sw.js", "127.* is a name, not 127/8");

  for (const href of [
    "http://127.0.0.1:8770/site/",       // the installed app
    "https://127.0.0.1/site/",
    "http://127.1.2.3/site/",
    "http://localhost:8770/site/",
    "https://vox.localhost/site/",
    "http://[::1]:8770/site/",
    "http://0.0.0.0:8770/site/",
    "http://shelves.example/cypheraudio/",  // public, but not secure
    "file:///home/someone/site/index.html",
  ]) {
    const seen = run(href);
    seen.onLoad && seen.onLoad();
    assert(seen.registered.length === 0, "never registered: " + href);
  }
  const old = run("https://shelves.example/cypheraudio/", { supported: false });
  assert(old.registered.length === 0 && !old.onLoad,
         "a browser without workers just gets the plain site");
}

async function deadline() {
  const w = makeWorker();
  w.sandbox.NETWORK_DEADLINE_MS = 40;  // the real 3 s, scaled
  for (const name of SHELL) w.state.answers.set(SCOPE + name, response("old:" + name));
  await w.fire("install");
  const timed = async (p) => {
    const start = Date.now(); const got = await p;
    return [got, Date.now() - start];
  };
  // Hung network, copy in hand: the copy opens at the deadline, and
  // the fetch nobody aborted still replaces it for the next visit.
  w.state.answers.set(SCOPE + "app.js", response("new:app.js"));
  w.state.delays.set(SCOPE + "app.js", 250);
  let [got, ms] = await timed(w.ask(SCOPE + "app.js"));
  assert(got.body === "old:app.js" && ms < 200,
         "hung network serves the kept copy, not a blank page: " + ms);
  await w.settle();
  assert(w.kept().get(SCOPE + "app.js").body === "new:app.js",
         "the late answer still updated the kept copy");
  w.state.delays.clear();
  // Fast network wins, exactly as before.
  w.state.answers.set(SCOPE + "app.js", response("fast:app.js"));
  assert((await w.ask(SCOPE + "app.js")).body === "fast:app.js",
         "a network in time is the answer");
  await w.settle();
  // Transient gateway errors serve the copy; 404 and 500 do not.
  for (const status of [502, 503, 504]) {
    w.state.answers.set(SCOPE + "shelf.json", response("err", status));
    assert((await w.ask(SCOPE + "shelf.json")).body === "old:shelf.json",
           status + " with a copy serves the copy");
    await w.settle();
  }
  for (const status of [404, 500]) {
    w.state.answers.set(SCOPE + "shelf.json", response("err", status));
    assert((await w.ask(SCOPE + "shelf.json")).status === status,
           status + " is still the network's answer");
    await w.settle();
  }
  // A slow flash writing the cache never holds the page.
  w.state.putDelay = 200;
  w.state.answers.set(SCOPE + "style.css", response("new:style.css"));
  [got, ms] = await timed(w.ask(SCOPE + "style.css"));
  assert(got.body === "new:style.css" && ms < 150,
         "cache.put is off the answer's path: " + ms);
  await w.settle();
  assert(w.kept().get(SCOPE + "style.css").body === "new:style.css",
         "and the copy still landed");
  w.state.putDelay = 0;
  // No copy: a slow first visit waits for the network, whole, and a
  // 503 with nothing kept is the honest answer it always was.
  const fresh = makeWorker();
  fresh.sandbox.NETWORK_DEADLINE_MS = 40;
  fresh.state.answers.set(SCOPE + "app.js", response("first:app.js"));
  fresh.state.delays.set(SCOPE + "app.js", 150);
  [got, ms] = await timed(fresh.ask(SCOPE + "app.js"));
  assert(got.body === "first:app.js" && ms >= 100,
         "no copy means no deadline: " + ms);
  await fresh.settle();
  fresh.state.delays.clear();
  fresh.state.answers.set(SCOPE + "shelf.json", response("err", 503));
  assert((await fresh.ask(SCOPE + "shelf.json")).status === 503,
         "503 with nothing kept stays 503");
  await fresh.settle();
}

const scenarios = {
  install_and_offline: installAndOffline,
  network_first: networkFirst,
  never_intercepted: neverIntercepted,
  activate,
  registration_guard: registrationGuard,
  deadline,
};
const name = process.argv[2];
if (!scenarios[name]) {
  console.error("unknown scenario", name, Object.keys(scenarios).join(" "));
  process.exit(2);
}
await scenarios[name]();
console.log(`PASS ${name} ${checks}`);
