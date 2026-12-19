"""Slice 20: release packaging, launchers, single file, site shelf."""
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(name):
    spec = importlib.util.spec_from_file_location(
        name, ROOT / "packaging" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


build_release = load("build_release")
launch_vox = load("launch_vox")


class TestReproducibleBuild(unittest.TestCase):
    def test_build_twice_byte_identical_and_checksums_verify(self):
        with tempfile.TemporaryDirectory() as a, \
                tempfile.TemporaryDirectory() as b:
            first = build_release.build(Path(a))
            second = build_release.build(Path(b))
            self.assertEqual([p.name for p in first],
                             [p.name for p in second])
            for p, q in zip(first, second):
                self.assertEqual(p.read_bytes(), q.read_bytes(), p.name)
            sums = (Path(a) / "SHA256SUMS.txt").read_text().splitlines()
            self.assertEqual(len(sums), 3)
            for line in sums:
                digest, name = line.split("  ")
                actual = hashlib.sha256(
                    (Path(a) / name).read_bytes()).hexdigest()
                self.assertEqual(digest, actual, name)

    def test_archive_allowlist_and_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            build_release.build(Path(d))
            zpath = next(Path(d).glob("*.zip"))
            with zipfile.ZipFile(zpath) as z:
                names = z.namelist()
                prefix = names[0].split("/")[0]
                rel = {n[len(prefix) + 1:] for n in names}
                for required in ("packaging/VOX-Windows.bat",
                                 "packaging/VOX-Linux-mac.sh",
                                 "packaging/VOX.html",
                                 "packaging/build_release.py",
                                 "packaging/launch_vox.py",
                                 "docs/release.md", "docs/release.pt-BR.md",
                                 "docs/announcement-v1.0.md",
                                 "README.md", "README.pt-BR.md",
                                 "web/index.html", "site/index.html",
                                 "site/shelf.json", "RELEASE-MANIFEST.json"):
                    self.assertIn(required, rel)
                for name in rel:
                    self.assertNotIn(".git/", name)
                    self.assertNotIn("__pycache__", name)
                    self.assertFalse(name.startswith("node-data/"), name)
                    self.assertFalse(name.startswith("site/audio/"), name)
                    self.assertFalse(name.startswith("data/"), name)
                manifest = json.loads(z.read(f"{prefix}/RELEASE-MANIFEST.json"))
                for name, digest in manifest["files"].items():
                    actual = hashlib.sha256(
                        z.read(f"{prefix}/{name}")).hexdigest()
                    self.assertEqual(digest, actual, name)
            tpath = next(Path(d).glob("*.tar.gz"))
            with tarfile.open(tpath) as t:
                members = t.getmembers()
                self.assertTrue(all(m.mtime == 0 and m.uid == 0
                                    for m in members))


class TestSingleFileAndLaunchers(unittest.TestCase):
    def test_single_file_no_external_refs_and_matches_committed(self):
        blob = build_release.single_file_player()
        self.assertEqual(blob, (ROOT / "packaging/VOX.html").read_bytes())
        text = blob.decode("utf-8")
        self.assertNotIn('src="app.js"', text)
        self.assertNotIn('href="style.css"', text)
        self.assertNotRegex(text, r'(?:src|href)="https?://')
        self.assertIn("connect-src 'none'", text)
        self.assertIn("<style>", text)
        self.assertIn("<script>", text)

    def test_windows_bat_double_click_shape(self):
        raw = (ROOT / "packaging/VOX-Windows.bat").read_bytes()
        self.assertIn(b"\r\n", raw)  # CRLF for cmd.exe
        text = raw.decode("ascii")
        for needle in ("py -3", "python", "python3", "launch_vox.py",
                       "pause", "VOX.html"):
            self.assertIn(needle, text)
        self.assertNotIn("runas", text.lower())  # no admin elevation

    def test_launcher_binds_localhost_and_picks_shelf(self):
        server = launch_vox.make_server(port=0)
        try:
            self.assertEqual(server.server_address[0], "127.0.0.1")
        finally:
            server.server_close()
        self.assertEqual(launch_vox.start_page(), "/site/")
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(launch_vox.start_page(Path(d)), "/web/")


class TestSiteShelf(unittest.TestCase):
    def test_zero_external_requests_in_site_code(self):
        for name in ("index.html", "app.js", "style.css"):
            text = (ROOT / "site" / name).read_text(encoding="utf-8")
            # Exact exceptions only, each as a whole quoted URL: the
            # official site (a plain <a> inside the installed app,
            # plus the page's own share-preview address and icon) and
            # the trust footer's four links -- source, manual in both
            # languages, MIT license. A link the person may choose to
            # open in a new tab is never fetched, and the fetch-target
            # checks below still bind every request this page makes.
            # Quoted and whole, so no other path under those addresses
            # rides in; test_cycle57_trust_footer enumerates the set.
            for url in (
                "https://scorpioncodebr.github.io/cypheraudio/",
                "https://scorpioncodebr.github.io/cypheraudio/"
                "icon-512.png",
                "https://github.com/ScorpionCodeBr/cypheraudio",
                "https://github.com/ScorpionCodeBr/cypheraudio/"
                "blob/main/docs/manual.pt-BR.md",
                "https://github.com/ScorpionCodeBr/cypheraudio/"
                "blob/main/docs/manual.md",
                "https://github.com/ScorpionCodeBr/cypheraudio/"
                "blob/main/LICENSE",
            ):
                text = text.replace(f'"{url}"', '""')
            self.assertNotRegex(text, r"https?://", name)
            self.assertNotIn("@import", text, name)
        js = (ROOT / "site/app.js").read_text(encoding="utf-8")
        # Zero external requests: the shelf, plus the installed
        # app's same-origin loopback API (network section, hidden
        # and never probed on the public site).
        for target in re.findall(r'fetch\("([^"]+)"\)', js):
            self.assertTrue(
                target == "shelf.json"
                or target.startswith("/api/rede/"), target)

    def test_shelf_only_full_public_domain_or_cc0_and_hashes_match(self):
        tracks = json.loads((ROOT / "site/shelf.json").read_text())
        self.assertGreaterEqual(len(tracks), 30)
        for t in tracks:
            self.assertIn(t["license"], ("CC0", "Public domain"), t["id"])
            path = ROOT / "site" / t["file"]
            self.assertTrue(path.is_file(), t["file"])
            self.assertEqual(path.stat().st_size, t["bytes"], t["id"])
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(digest, t["sha256"], t["id"])

    @unittest.skipUnless(shutil.which("node"), "node not available")
    def test_in_page_play_harness_runs_real_app_js(self):
        out = subprocess.run(
            ["node", str(ROOT / "packaging/verify_site.mjs")],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        result = json.loads(out.stdout.strip().splitlines()[-1])
        self.assertTrue(result["ok"])
        self.assertEqual(result["fetches"], ["shelf.json"])
        self.assertEqual(result["playCalls"], 2)
        self.assertEqual(result["authors"], 11)
        self.assertEqual(result["vivaldiTracks"], 4)
        self.assertEqual(result["categories"],
                         ["Música clássica", "Música brasileira antiga"])


if __name__ == "__main__":
    unittest.main()
