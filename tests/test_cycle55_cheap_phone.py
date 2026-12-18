"""The cheap phone's first visit (cycle 55, hidden clients).

Measured on the published bytes: the service worker's install
forced ``cache: "reload"`` on the whole shell, so a first visit
paid the page and then the shell again -- about 272 KiB gzip where
about 130 would do, on exactly the expensive connection the worker
exists for. A failed ``shelf.json`` told the person to reload the
whole page to retry one small list. And the list itself had no
declared limit: unbounded is not fast.

Now install reuses the browser's HTTP cache (network-first still
replaces every entry on the next online load, so nothing stale can
settle; the cache name stays, because evicting kept entries would
bill every phone a fresh shell), the error carries a "try again"
door that fetches only the list, in both languages, and the list
is bounded before it is believed. Emulation, labelled: Node VM
harnesses against stub DOM/caches, no real phone or network; the
transfer numbers are arithmetic over measured bytes.
"""
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NODE = unittest.skipUnless(shutil.which("node"), "node not available")
SW = (ROOT / "site/sw.js").read_text(encoding="utf-8")
APP = (ROOT / "site/app.js").read_text(encoding="utf-8")
HTML = (ROOT / "site/index.html").read_text(encoding="utf-8")


@NODE
class OnlyTheListAgain(unittest.TestCase):
    def run_scenario(self, name):
        p = subprocess.run(
            ["node", "tests/ui_shelf_retry_harness.mjs", name],
            capture_output=True, text=True, timeout=120, cwd=ROOT)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("PASS " + name, p.stdout)

    def test_retry_fetches_only_the_list_in_both_languages(self):
        self.run_scenario("retry_only_the_list_pt_en")

    def test_a_hostile_or_giant_list_is_bounded(self):
        self.run_scenario("bounded_list")

    def test_the_real_shelf_survives_the_bounds_whole(self):
        self.run_scenario("real_shelf_unchanged")


class TheShellIsPaidOnce(unittest.TestCase):
    def test_install_never_forces_a_reload(self):
        self.assertNotIn('cache: "reload"', SW)
        self.assertNotIn("cache:'reload'", SW)
        # Same cache: entries did not change shape, and eviction
        # would bill every kept phone the shell again.
        self.assertIn('CACHE_NAME = "vox-shelf-v1"', SW)

    def test_the_retry_door_exists_in_the_page(self):
        self.assertIn('id="shelfRetry"', HTML)
        self.assertIn("Tentar de novo", HTML)
        self.assertNotIn("recarregue a página.\"",
                         APP.split("loadError")[1][:200])


if __name__ == "__main__":
    unittest.main()
