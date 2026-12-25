"""The installed app never shows its own installer's size or hash.

Measured in the shipped 1.6.21 .exe (extracted, app/site/index.html):
the download section said CypherAudio-Setup-1.6.21.exe with 1.6.20's
27,771,209 bytes and f4e97f89... hash -- 863 bytes more than the real
27,770,346 -- because an installer's size and SHA-256 exist only
after it is built around the page. The script repainted the section,
so the wrong pins showed until it ran, and for good if it never did,
beside a download/ link that does not travel inside. Now the payload
builder swaps that section for the version being built plus the
official site (the one place exact pins can live), refuses a page it
cannot swap exactly once, and the script reads the builder's stamp.
The public site keeps exact bytes and hash, pinned here too.
"""

import hashlib
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

from cypheraudio import winpackage

ROOT = Path(__file__).resolve().parent.parent


def _payload_index(tmp_path, monkeypatch):
    """Real payload from the real tree; only the pinned interpreter
    zip is a labelled stub (its hash gate has its own test)."""
    stub = tmp_path / "embed.zip"
    with zipfile.ZipFile(stub, "w") as archive:
        for name in sorted(winpackage._REQUIRED_EMBED_ENTRIES):
            archive.writestr(name, b"stub")
    monkeypatch.setattr(winpackage, "fetch_embed_zip",
                        lambda env=None: stub)
    report = winpackage.build_payload(ROOT, tmp_path / "out")
    return report, (report.payload / "app" / "site"
                    / "index.html").read_text(encoding="utf-8")


def test_payload_page_has_version_and_site_never_pins(
        tmp_path, monkeypatch):
    report, index = _payload_index(tmp_path, monkeypatch)
    assert f'data-vox-version="{report.version}"' in index
    assert f"Você já tem o VOX {report.version}" in index
    assert "https://scorpioncodebr.github.io/cypheraudio/" in index
    assert not re.search(r"[0-9a-f]{64}", index), "no fingerprint"
    assert "download/CypherAudio-Setup" not in index
    assert "CypherAudio-Setup-" not in index
    assert not re.search(r"[\d.]+ bytes", index), "no installer size"
    assert "SmartScreen" not in index
    # The rest of the page is the real one, shelf and player intact.
    assert 'id="shelf"' in index and 'src="app.js"' in index


def test_builder_refuses_a_page_it_cannot_swap_exactly_once():
    index = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
    with pytest.raises(winpackage.WindowsPackageError):
        winpackage.installed_index("<main></main>", "1.2.3")
    section = winpackage._DOWNLOAD_SECTION.search(index).group(0)
    with pytest.raises(winpackage.WindowsPackageError):
        winpackage.installed_index(index + section, "1.2.3")
    with pytest.raises(winpackage.WindowsPackageError):
        winpackage.installed_index(index, '1"><script>x')


def test_public_site_pins_are_exact_bytes_and_hash():
    index = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
    match = re.search(r'href="(download/CypherAudio-Setup-[\d.]+\.exe)"',
                      index)
    assert match
    installer = ROOT / "site" / match.group(1)
    data = installer.read_bytes()
    exact = f"{len(data):,}".replace(",", ".") + " bytes"
    assert exact in index, f"site must print {exact}"
    digest = hashlib.sha256(data).hexdigest()
    assert digest in index
    sidecar = installer.with_name(installer.name + ".sha256")
    assert sidecar.read_text(encoding="utf-8").split()[0] == digest


def test_release_archive_page_never_pins_either():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "build_release", ROOT / "packaging" / "build_release.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    index = module.payloads(False)["site/index.html"].decode("utf-8")
    assert f'data-vox-version="{module.version()}"' in index
    assert not re.search(r"[0-9a-f]{64}", index)
    assert "download/CypherAudio-Setup" not in index


HARNESS = r"""
import { readFileSync } from "node:fs";
import { join } from "node:path";
import vm from "node:vm";
const root = process.argv[2];
const shelf = JSON.parse(readFileSync(join(root, "site/shelf.json"), "utf8"));
const appJs = readFileSync(join(root, "site/app.js"), "utf8")
  + "\n" + readFileSync(join(root, "site/net.js"), "utf8");
let checks = 0;
const assert = (c, m) => { checks++; if (!c) { console.error("FAIL:", m); process.exit(1); } };

class El {
  constructor(tag = "div") {
    this.tagName = tag.toUpperCase(); this.children = []; this.textContent = "";
    this.hidden = false; this.value = "1"; this.attrs = {}; this.listeners = {};
    this.className = ""; this.id = ""; this.options = []; this.style = {};
    let html = "";
    Object.defineProperty(this, "innerHTML", {
      get: () => html,
      set: (v) => { html = v; if (v === "") { this.children = []; this._cache = {}; } },
    });
    const set = new Set(); this._classes = set;
    this.classList = { toggle: (c, on) => (on ? set.add(c) : set.delete(c)),
                       add: (c) => set.add(c), contains: (c) => set.has(c) };
  }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return this.attrs[k]; }
  addEventListener(ev, fn) { (this.listeners[ev] ||= []).push(fn); }
  removeEventListener(ev, fn) { this.listeners[ev] = (this.listeners[ev] || []).filter((f) => f !== fn); }
  appendChild(c) { this.children.push(c); return c; }
  click() { (this.listeners.click || []).slice().forEach((f) => f({})); }
  fire(ev, arg) { (this.listeners[ev] || []).slice().forEach((f) => f(arg || { target: this })); }
  allHtml() { return [this.innerHTML, ...this.children.map((c) => c.allHtml())].join("\n"); }
  querySelectorAll(sel) {
    this._cache ||= {};
    const key = sel + "|" + this.allHtml().length + "|" + this.children.length;
    if (this._cache[key]) return this._cache[key];
    const m = /^\[(data-[a-z-]+)\]$/.exec(sel); const attr = m && m[1];
    const out = [];
    const walk = (el) => { if (el !== this) {
        if (attr && el.attrs[attr] != null) out.push(el);
        if (sel === ".card" && (el.className || "").split(/\s+/).includes("card")) out.push(el);
      } el.children.forEach(walk); };
    walk(this);
    if (attr && !out.length) {
      const re = new RegExp(attr + '="([^"]+)"', "g");
      for (const mm of this.allHtml().matchAll(re)) {
        const b = new El("button"); b.attrs[attr] = mm[1]; out.push(b);
      }
    }
    this._cache[key] = out; return out;
  }
}

async function load({ local, net, confirmAnswer, stamp }) {
  const byId = {}; const posts = []; let confirms = 0;
  const audio = new El("audio");
  audio.paused = true; audio.readyState = 0; audio.duration = NaN; audio.currentTime = 0;
  audio.play = () => { audio.paused = false; audio.fire("play"); return Promise.resolve(); };
  audio.pause = () => { audio.paused = true; };
  byId.audio = audio;
  byId.player = new El(); byId.player.offsetHeight = 177;
  byId.downloadExe = new El("a");
  /* A version that is NOT the shipped one: proves the app reads it
     from the page's installer link, so a release bump updates it. */
  byId.downloadExe.attrs.href = "download/CypherAudio-Setup-9.9.9.exe";
  if (stamp != null) { byId.baixar = new El("section");
    byId.baixar.attrs["data-vox-version"] = stamp; }
  const document = {
    documentElement: {}, activeElement: { tagName: "BODY" }, hidden: false,
    getElementById: (id) => (byId[id] ||= new El()),
    createElement: (t) => new El(t),
    querySelectorAll: (sel) => sel === ".card"
      ? (byId.shelf ? byId.shelf.querySelectorAll(".card") : [])
      : sel.startsWith("[data-")
        ? ["redeObras", "redeCuradores"].flatMap((id) => byId[id] ? byId[id].querySelectorAll(sel) : [])
        : [],
    addEventListener: () => {},
  };
  const location = local
    ? { hostname: "127.0.0.1", protocol: "http:", hash: "", href: "http://127.0.0.1:8765/site/" }
    : { hostname: "scorpioncodebr.github.io", protocol: "https:", hash: "",
        href: "https://scorpioncodebr.github.io/cypheraudio/" };
  const window = { location, history: { replaceState: () => {} },
    addEventListener: () => {}, setInterval: () => 0, setTimeout: () => 0,
    confirm: () => { confirms++; return confirmAnswer; } };
  const ctx = { document, window, navigator: {}, console, Date,
    localStorage: { getItem: () => null, setItem: () => {}, removeItem: () => {} },
    fetch: (url, opts) => {
      if (opts && opts.method === "POST") { posts.push(String(url));
        return Promise.resolve({ ok: true, json: () => Promise.resolve({}) }); }
      if (local && String(url) === "/api/rede/memoria")
        /* Cycle 52: a silent/older app; browser storage stays. */
        return Promise.resolve({ ok: false, status: 405,
          json: () => Promise.resolve({}) });
      if (String(url) === "/api/rede/status")
        return Promise.resolve({ ok: true, json: () => Promise.resolve(JSON.parse(JSON.stringify(net))) });
      assert(String(url) === "shelf.json", "fetch beyond shelf.json: " + url);
      return Promise.resolve({ ok: true, json: () => Promise.resolve(shelf) });
    } };
  vm.createContext(ctx); vm.runInContext(appJs, ctx, { filename: "site/app.js" });
  await new Promise((r) => setTimeout(r, 40));
  return { byId, audio, posts, confirms: () => confirms, $: (id) => document.getElementById(id) };
}
const search = (p, q) => { p.$("shelfSearch").fire("input", { target: { value: q } });
  return p.$("shelf").querySelectorAll(".card"); };


const net = { enabled: false, peers_online: 0, new_works_last_sync: 0,
  downloads: {}, blocked_works: [], curators: [], works: [] };
/* Installed: the builder's stamp wins over any installer link, and
   the painted section carries no size, hash or dead download. */
let p = await load({ local: true, net, stamp: "7.7.7" });
let b = p.$("baixar").innerHTML;
assert(b.includes("Você já tem o VOX 7.7.7"), "stamped version, not the link: " + b.slice(0, 120));
assert(p.$("appVersion").textContent === "7.7.7", "brand version from stamp");
assert(!/[0-9a-f]{64}/.test(b), "no fingerprint inside the app");
assert(!b.includes("download/") && !/\d+ MB/.test(b) && !b.includes("bytes"),
  "no installer size or dead link inside the app");
assert(b.includes("https://scorpioncodebr.github.io/cypheraudio/")
  && b.includes("impressão digital (SHA-256) exatos"),
  "exact pins named on the official site");
assert(b.includes("Sair do VOX"), "real exit still there");
p.$("langEn").click();
b = p.$("baixar").innerHTML;
assert(b.includes("You already have VOX 7.7.7")
  && b.includes("exact size and SHA-256 fingerprint")
  && !/[0-9a-f]{64}/.test(b), "English installed section, still no pins");
/* A forged stamp never reaches the page; the link fallback (local
   file or archive copy) answers instead. */
p = await load({ local: true, net, stamp: '7"><script>x' });
b = p.$("baixar").innerHTML;
assert(b.includes("Você já tem o VOX 9.9.9") && !b.includes("<script>x"),
  "unsafe stamp refused, link fallback used");
/* Public site: script leaves the exact static pins alone. */
p = await load({ local: false });
assert(p.$("baixar").innerHTML === "", "site download section untouched");
console.log(checks + " checks");
"""


@pytest.mark.skipif(not shutil.which("node"), reason="node absent")
def test_real_app_js_stamped_version_no_pins(tmp_path):
    harness = tmp_path / "harness.mjs"
    harness.write_text(HARNESS, encoding="utf-8")
    proc = subprocess.run(["node", str(harness), str(ROOT)],
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "checks" in proc.stdout
