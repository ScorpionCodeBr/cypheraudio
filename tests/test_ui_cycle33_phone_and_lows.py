"""Cycle 33: the phone is told the truth, and five small lies die.

Hidden clients (cycle 32, findings 3 and 6 plus the sidecar note):
on a phone the public page offered only Windows, though the offline
shell and manifest were real -- nobody said so. The "No celular"
card now says exactly what sw.js does (page and catalog offline
after one online visit; music not downloaded needs a connection; a
download is your own file; the network lives only in the installed
app), promises no install prompt and no platform, and lives inside
the download section, which the payload builder swaps whole and the
installed app rewrites -- so it can never ride inside the app beside
a dead link. The lows: maxlength=64 counted UTF-16 units and cut
typing in silence; "46.9 KB" wore a decimal point in Portuguese;
network search could not find the key code printed on the card; a
shared #rede link landed at the top because the section is born
hidden; Get-FileHash had no copyable example. The example and the
.sha256 sidecar link are static like the pins and gated here against
the real installer file, so a release that moves one without the
others fails the suite instead of shipping stale.
"""

import hashlib
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from cypheraudio import winpackage
from cypheraudio.network import NetworkError, _checked_shelf_name

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
PAGE = (HTML + "\n" + (ROOT / "site" / "net.js").read_text(encoding="utf-8"))  # cycle 86: the page in load order -- the #rede section is net.js's injected template now
APP = ((ROOT / "site" / "app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site" / "net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, in load order
SW = (ROOT / "site" / "sw.js").read_text(encoding="utf-8")
CSS = (ROOT / "site" / "style.css").read_text(encoding="utf-8")

NEW_KEYS = ("downloadSidecarBefore", "downloadSidecarLink",
            "downloadSidecarAfter", "downloadPhoneT", "downloadPhone",
            "downloadPhoneOffline")


def fn(name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, APP, re.S)
    assert m, name
    return m.group(0)


def strings():
    # cycle 84: rede* words live in net.js (NET_STR), merged into
    # STR in load order, exactly as net.js does when it loads.
    return (re.search(r'const SITE_URL = "[^"]+";\nconst STR = \{.*?\n\};',
                      APP, re.S).group(0)
            + "\n" + re.search(r"const NET_STR = \{.*?\n\};", APP,
                                re.S).group(0)
            + "\nfor (const l of Object.keys(NET_STR))"
            " Object.assign(STR[l], NET_STR[l]);")


class PhoneCard(unittest.TestCase):
    def test_card_inside_download_section_and_sw_claims_exact(self):
        section = winpackage._DOWNLOAD_SECTION.search(HTML).group(0)
        for key in NEW_KEYS:
            self.assertIn(f'data-i18n="{key}"', section, key)
        self.assertIn("Get-FileHash", section)
        self.assertIn('id="downloadSidecar"', section)
        # What the card promises is what the worker keeps: the page
        # and shelf.json in the shell, no audio anywhere in it.
        shell = re.search(r"var SHELL = \[(.*?)\];", SW, re.S).group(1)
        names = re.findall(r'"([^"]+)"', shell)
        self.assertIn("index.html", names)
        self.assertIn("shelf.json", names)
        self.assertFalse([n for n in names
                          if n.startswith(("audio/", "download/"))], names)
        self.assertIn("a página e o catálogo abrem sem internet", HTML)
        self.assertIn("ainda não baixou precisa de internet", HTML)
        self.assertIn("só existe no aplicativo instalado", HTML)
        self.assertIn("nem todo navegador oferece isso", HTML)
        self.assertNotIn("iOS", section)
        self.assertNotIn("Android", section)

    def test_payload_page_carries_no_card_command_or_sidecar(self):
        installed = winpackage.installed_index(HTML, "9.9.9")
        for gone in ("No celular", "tela inicial", "Get-FileHash",
                     "downloadSidecar", ".exe.sha256", "USERPROFILE"):
            self.assertNotIn(gone, installed, gone)
        self.assertIn("Você já tem o VOX 9.9.9", installed)

    def test_360px_reuses_the_card_grid_and_breaks_the_command(self):
        # Same how-grid article as its neighbours (240px floor fits a
        # 360px phone); the command sits in .meta, which breaks
        # anywhere, so the long path cannot push the page sideways.
        self.assertIn("minmax(240px,1fr)", CSS)
        self.assertRegex(CSS, r"\.meta\{[^}]*word-break:break-all")
        self.assertIn('class="meta card-note hash-cmd"', HTML)


class PinsCommandSidecar(unittest.TestCase):
    def test_command_and_sidecar_match_the_real_installer(self):
        href = re.search(r'id="downloadExe"[^>]*href="([^"]+)"',
                         HTML).group(1)
        installer = ROOT / "site" / href
        self.assertTrue(installer.is_file(), href)
        # The copyable example names this exact file, quoted, in
        # Downloads -- a version bump that forgets it fails here.
        self.assertIn('Get-FileHash "$env:USERPROFILE\\Downloads\\'
                      + installer.name + '"', HTML)
        side = re.search(r'id="downloadSidecar" href="([^"]+)"',
                         HTML).group(1)
        self.assertEqual(side, href + ".sha256")
        sidecar = ROOT / "site" / side
        self.assertTrue(sidecar.is_file(), side)
        printed = re.search(r'sha256 <span class="hash">([0-9a-f]{64})',
                            HTML).group(1)
        digest = hashlib.sha256(installer.read_bytes()).hexdigest()
        self.assertEqual(printed, digest)
        self.assertEqual(
            sidecar.read_text(encoding="utf-8").split()[0], printed)
        # Same-site honesty, not a new "security verification".
        self.assertIn("não prova quem fez o VOX", HTML)
        self.assertIn("mesmo site do instalador", HTML)


class ShelfNameInput(unittest.TestCase):
    def test_no_utf16_maxlength_backend_counts_characters(self):
        tag = re.search(r'<input[^>]*id="redeShelfNameInput"[^>]*>',
                        PAGE).group(0)
        self.assertNotIn("maxlength", tag)
        # 64 emoji are 128 UTF-16 units: the old input allowed 32.
        self.assertEqual(len(_checked_shelf_name("\U0001f3a7" * 64)), 64)
        # Repeated spaces no longer eat the ceiling before the
        # backend collapses them.
        self.assertEqual(_checked_shelf_name("a" * 30 + " " * 40
                                             + "b" * 30),
                         "a" * 30 + " " + "b" * 30)
        with self.assertRaises(NetworkError) as caught:
            _checked_shelf_name("x" * 65)
        # The refusal speaks, in Portuguese (the backend's one
        # language today, declared, not hidden).
        self.assertIn("64 caracteres", str(caught.exception))
        self.assertIn("Nada foi mudado", str(caught.exception))


@unittest.skipUnless(shutil.which("node"), "node not available")
class RealFunctions(unittest.TestCase):
    def run_node(self, code):
        proc = subprocess.run(["node", "-e", code], capture_output=True,
                              text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_i18n_parity_and_static_portuguese(self):
        import json
        code = strings() + (
            "\nconsole.log(JSON.stringify(Object.fromEntries("
            f"{list(NEW_KEYS)!r}.map(k => [k, [STR.pt[k], STR.en[k]]]))));"
            .replace("'", '"'))
        proc = subprocess.run(["node", "-e", code], capture_output=True,
                              text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        got = json.loads(proc.stdout)
        for key, (pt, en) in got.items():
            self.assertTrue(pt and en and pt != en, key)
            # No-JS page says the same Portuguese the script would.
            self.assertIn(f'data-i18n="{key}">{pt}<', HTML, key)
        self.assertIn("home screen", got["downloadPhone"][1])
        self.assertIn("only in the installed app",
                      got["downloadPhoneOffline"][1])
        self.assertIn("does not prove who made VOX",
                      got["downloadSidecarAfter"][1])

    def test_bytes_key_search_and_anchor(self):
        stubs = """
let lang = "pt", netQuery = "", shelfSettled = true;
const must = (c, m) => { if (!c) { console.error(m); process.exit(1); } };
let redeEl = { hidden: false,
  getBoundingClientRect: () => ({ top: 900 }) };
const $ = (id) => (id === "rede" ? redeEl : null);
let scrolls = [];
let window = { location: { hash: "#rede" }, scrollY: 0,
  scrollTo: (o) => scrolls.push(o) };
"""
        code = stubs + strings() + "\nlet redeAnchorDone = false;\n" \
            + "\n".join(fn(n) for n in (
                "fold", "curatorName", "fmtBytes", "matchesNetQuery", "netQueryMatches",
                "scrollToNetworkAnchor")) + r"""
must(fmtBytes(48000) === "46,9 KB", "PT comma: " + fmtBytes(48000));
must(fmtBytes(512) === "512 B", "bytes stay whole");
lang = "en";
must(fmtBytes(48000) === "46.9 KB", "EN point: " + fmtBytes(48000));
lang = "pt";
const key = "639f198c" + "ab".repeat(28);
const w = { title: "Aula", author: "Maria", curator_name: "Aulas",
  curator: key, language: "pt", license: "CC0" };
for (const q of ["639f198c", "639F198C", key, key.toUpperCase(),
                 "aula 639f198c"]) {
  netQuery = q; must(matchesNetQuery(w), "key search: " + q);
}
netQuery = "deadbeef"; must(!matchesNetQuery(w), "another key, no");
netQuery = "aula"; must(matchesNetQuery(w), "words still work");
must(matchesNetQuery({ ...w, curator: undefined }),
     "a work with no key never crashes the search");

/* #rede: hidden or shelf unsettled, nothing yet; revealed, one
   landing; never twice. */
redeEl.hidden = true; scrollToNetworkAnchor();
must(scrolls.length === 0, "hidden section, no jump");
redeEl.hidden = false; shelfSettled = false; scrollToNetworkAnchor();
must(scrolls.length === 0, "shelf still loading, no jump");
shelfSettled = true; scrollToNetworkAnchor();
must(scrolls.length === 1 && scrolls[0].top === 888,
     "lands on the section: " + JSON.stringify(scrolls));
scrollToNetworkAnchor();
must(scrolls.length === 1, "once only");
"""
        self.run_node(code)

    def test_anchor_never_steals_or_touches_deep_links(self):
        base = """
let shelfSettled = true, redeAnchorDone = false;
const must = (c, m) => { if (!c) { console.error(m); process.exit(1); } };
const $ = () => ({ hidden: false,
  getBoundingClientRect: () => ({ top: 900 }) });
let scrolls = [];
"""
        for hash_, y, why in (("#rede", 600, "already scrolled"),
                              ("#faixa=abc&t=30", 0, "deep link"),
                              ("#baixar", 0, "another anchor"),
                              ("", 0, "no anchor")):
            code = base + f"""
let window = {{ location: {{ hash: {hash_!r} }}, scrollY: {y},
  scrollTo: (o) => scrolls.push(o) }};
""".replace("'", '"') + fn("scrollToNetworkAnchor") + f"""
scrollToNetworkAnchor();
must(scrolls.length === 0, "{why}");
"""
            self.run_node(code)

    def test_installed_rewrite_shows_no_card_or_dead_link(self):
        stubs = """
let lang = "pt";
const IS_LOCAL_PAGE = true, IS_LOOPBACK_PAGE = true;
const audio = { pause() {} };
const must = (c, m) => { if (!c) { console.error(m); process.exit(1); } };
class El { constructor() { this.innerHTML = "OLD"; this.textContent = "";
    this.attrs = {}; this.classList = { add() {} }; }
  getAttribute(k) { return this.attrs[k]; }
  addEventListener() {} }
const els = {}; const $ = (id) => (els[id] ||= new El());
$("baixar").attrs["data-vox-version"] = "9.9.9";
let pageVersion = null;
"""
        code = stubs + strings() + "\n".join(
            fn(n) for n in ("esc", "installedVersion",
                            "renderInstalled")) + r"""
for (const l of ["pt", "en"]) {
  lang = l; renderInstalled();
  const b = $("baixar").innerHTML;
  must(b.includes("9.9.9"), "installed section painted");
  for (const gone of ["No celular", "On your phone", "tela inicial",
                      "home screen", "Get-FileHash", ".sha256\"",
                      "download/", "USERPROFILE"])
    must(!b.includes(gone), l + " must not show " + gone + ": " + b);
}
"""
        self.run_node(code)


if __name__ == "__main__":
    unittest.main()
