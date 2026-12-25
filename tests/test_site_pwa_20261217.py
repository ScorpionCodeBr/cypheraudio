"""The public shelf on a phone: an honest offline shell.

After one online visit, the shelf page and its catalog open with no
connection, and the site can be kept on the home screen. That is the
whole claim. The music is not pushed onto a cheap phone (the shelf
audio is about 122 MB), the installer never comes from a cache, and
the installed app -- this same page on loopback, already offline --
never registers a worker that could answer with an older script
after an upgrade.

Behaviour is exercised for real: tests/site_pwa_harness.mjs runs the
actual site/sw.js and the actual registration script out of
site/index.html against independent fake caches and a fake network,
under a subpath on a shared origin, as published. It is emulation,
labelled as such: no real browser here, so install prompts, update
timing and a phone's own storage eviction are not proven by this
file. Static checks below pin the manifest, the budget and the claim.
"""

import json
import re
import shutil
import struct
import subprocess
import unittest
from pathlib import Path
from urllib.parse import urljoin, urlsplit

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
SCENARIOS = ["install_and_offline", "network_first",
             "never_intercepted", "activate", "registration_guard"]
# The whole shell a phone is asked to keep. It lives close to the
# ceiling today, which is exactly why the ceiling is here: nobody
# quietly adds audio to it, and bytes are paid, never waived.
# Cycle 74: one measured 16 KiB step, from 512 KiB, when the sync
# policy gained its on-screen form in the network panel (534,344
# measured, past 524,288; the form is the app's own UI, and no
# quality cut was made to fit). Splitting the app script (the
# long-standing H5 item) remains the way back down.
# Cycle 78: one more measured 16 KiB step, to 544 KiB, when the
# backend's form refusals gained their English wordings in the
# interface (26 refusals x 2 languages; 548,612 measured, past
# 540,672). The wordings are the app's own UI; H5 remains the
# way back down.
SHELL_BUDGET = 544 * 1024
PUBLISHED = "https://shelves.example/cypheraudio/"


def shell_names():
    sw = (SITE / "sw.js").read_text(encoding="utf-8")
    block = re.search(r"var SHELL = \[(.*?)\];", sw, re.S)
    assert block, "site/sw.js lost its SHELL allowlist"
    return re.findall(r'"([^"]+)"', block.group(1))


@unittest.skipUnless(shutil.which("node"), "node not available")
class TestOfflineShellBehaviour(unittest.TestCase):
    def test_scenarios(self):
        for scenario in SCENARIOS:
            with self.subTest(scenario=scenario):
                proc = subprocess.run(
                    ["node", "tests/site_pwa_harness.mjs", scenario],
                    cwd=ROOT, capture_output=True, text=True, timeout=60)
                self.assertEqual(proc.returncode, 0,
                                 proc.stdout + proc.stderr)
                self.assertIn(f"PASS {scenario} ", proc.stdout)


class TestManifest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads(
            (SITE / "manifest.webmanifest").read_text(encoding="utf-8"))
        cls.html = (SITE / "index.html").read_text(encoding="utf-8")
        cls.css = (SITE / "style.css").read_text(encoding="utf-8")

    def test_shape_and_language(self):
        m = self.manifest
        self.assertEqual(m["name"], "CypherAudio VOX")
        self.assertEqual(m["short_name"], "VOX")
        self.assertEqual(m["lang"], "pt-BR")
        self.assertEqual(m["display"], "standalone")

    def test_every_path_is_relative_and_stays_under_the_subpath(self):
        # Published under /cypheraudio/ on a shared origin: a leading
        # slash anywhere here would point at somebody else's root.
        m = self.manifest
        paths = [m["id"], m["start_url"], m["scope"]] + \
            [icon["src"] for icon in m["icons"]]
        for path in paths:
            self.assertFalse(path.startswith(("/", "//")), path)
            self.assertNotIn("://", path)
            resolved = urljoin(PUBLISHED + "manifest.webmanifest", path)
            self.assertTrue(
                urlsplit(resolved).path.startswith("/cypheraudio"),
                f"{path} escapes the subpath: {resolved}")
        self.assertIn('<link rel="manifest" href="manifest.webmanifest">',
                      self.html)

    def test_icons_exist_at_the_sizes_promised(self):
        for icon in self.manifest["icons"]:
            path = SITE / icon["src"]
            self.assertTrue(path.is_file(), icon["src"])
            if icon["type"] != "image/png":
                continue
            blob = path.read_bytes()
            self.assertEqual(blob[:8], b"\x89PNG\r\n\x1a\n", icon["src"])
            width, height = struct.unpack(">II", blob[16:24])
            self.assertEqual(f"{width}x{height}", icon["sizes"],
                             icon["src"])
            # One mark, not two that drift: the site's PNGs are the
            # offline player's, byte for byte.
            self.assertEqual(blob, (ROOT / "web" / icon["src"]).read_bytes(),
                             f"site/{icon['src']} drifted from web/")
        sizes = {icon["sizes"] for icon in self.manifest["icons"]}
        self.assertTrue({"192x192", "512x512"} <= sizes,
                        "browsers want real PNGs, an SVG alone is not "
                        "enough everywhere")

    def test_colours_are_the_sites_own(self):
        for key in ("background_color", "theme_color"):
            self.assertIn(self.manifest[key], self.css,
                          f"{key} is not a colour the site uses")


class TestShellContract(unittest.TestCase):
    def test_shell_files_exist_and_fit_a_cheap_phone(self):
        names = shell_names()
        self.assertEqual(
            sorted(names),
            sorted(["index.html", "app.js", "style.css", "shelf.json",
                    "icon.svg", "icon-192.png",
                    "manifest.webmanifest"]))
        # Said plainly, not only by the exact list: no audio in either
        # encoding, no installer, and (cycle 57) not the large
        # install icon the page itself never renders -- the favicon
        # is the SVG, the touch icon the 192, both kept above.
        self.assertFalse(
            [n for n in names
             if n.startswith(("audio/", "audio-light/", "download/"))
             or n.endswith(".exe") or n == "icon-512.png"], names)
        html = (SITE / "index.html").read_text(encoding="utf-8")
        self.assertIn('<link rel="icon" href="icon.svg"', html)
        self.assertIn('<link rel="apple-touch-icon" href="icon-192.png">',
                      html)
        self.assertNotIn('href="icon-512.png"', html)
        # Out of the shell is not out of the product: the manifest
        # still declares the 512 install icon, the file still exists
        # at the size promised (checked above), and installing --
        # an online act -- fetches it from the network.
        manifest = json.loads(
            (SITE / "manifest.webmanifest").read_text(encoding="utf-8"))
        self.assertIn({"purpose": "any", "sizes": "512x512",
                       "src": "icon-512.png", "type": "image/png"},
                      manifest["icons"])
        self.assertTrue((SITE / "icon-512.png").is_file())
        total = 0
        for name in names:
            path = SITE / name
            self.assertTrue(path.is_file(), name)
            total += path.stat().st_size
        self.assertLess(total, SHELL_BUDGET,
                        f"offline shell is {total} bytes")
        # The point of the budget, said plainly.
        audio = sum(p.stat().st_size for p in (SITE / "audio").glob("*"))
        self.assertGreater(audio, 100 * total)

    def test_no_external_request_was_introduced(self):
        for name in ("sw.js", "manifest.webmanifest"):
            text = (SITE / name).read_text(encoding="utf-8")
            self.assertNotRegex(text, r"https?://", name)
            self.assertNotIn("@import", text, name)

    def test_the_claim_stays_honest(self):
        manifest = json.loads(
            (SITE / "manifest.webmanifest").read_text(encoding="utf-8"))
        # What opens offline, and what still needs a connection,
        # in the words a person deciding to install actually sees.
        self.assertIn("a página e o catálogo abrem sem internet",
                      manifest["description"])
        self.assertIn("precisa de internet ou do VOX instalado",
                      manifest["description"])
        for name in ("index.html", "sw.js", "manifest.webmanifest"):
            text = (SITE / name).read_text(encoding="utf-8").lower()
            for overclaim in ("ouça tudo offline", "tudo sem internet",
                              "música offline", "listen to everything "
                              "offline", "all the music offline"):
                self.assertNotIn(overclaim, text, f"{name}: {overclaim}")

    def test_worker_and_manifest_are_not_the_installed_apps_problem(self):
        # The installed app copies index.html without sw.js, and the
        # registration guard (exercised for real in the harness)
        # means it never asks for it. The manifest link may 404 on
        # loopback; that is a console line, not a broken page, and
        # no script here depends on it.
        html = (SITE / "index.html").read_text(encoding="utf-8")
        self.assertNotIn('src="sw.js"', html)
        self.assertIn('navigator.serviceWorker.register("sw.js")', html)


if __name__ == "__main__":
    unittest.main()
