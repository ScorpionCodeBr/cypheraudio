"""Cycle 85 (F3, measured in cycle 84): the catalog no longer waits
for the script.

The chain to the first sound used to be strictly serial: HTML ->
style.css -> app.js (download AND parse of the whole script) -> only
then fetch("shelf.json") inside loadShelf(). The catalog (52,251 B,
~10 kB gzip) could not start travelling before the heaviest link had
finished. A fetch preload in the <head> starts the catalog transfer
in parallel with the script; loadShelf's own fetch reuses the
preloaded response because it requests the same relative URL with
default options (mode "cors", credentials "same-origin"), which is
the pairing crossorigin="anonymous" declares for a same-origin
preload. The preload changes nothing about validation: the JSON
still goes through cleanShelfTracks before a single track is shown.
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PRELOAD = ('<link rel="preload" href="shelf.json" as="fetch" '
           'crossorigin="anonymous">')


def read(*parts):
    return ROOT.joinpath(*parts).read_text(encoding="utf-8")


class TestShelfPreload(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = read("site", "index.html")
        cls.js = read("site", "app.js")

    def test_preload_is_present_exactly_once(self):
        self.assertEqual(self.html.count(PRELOAD), 1)

    def test_preload_lives_in_the_head_before_the_script(self):
        head = self.html.split("</head>", 1)[0]
        self.assertIn(PRELOAD, head)
        # The script tag is at the end of <body>; the preload must be
        # discovered long before it.
        self.assertLess(self.html.index(PRELOAD),
                        self.html.index('<script src="app.js">'))

    def test_preload_is_relative_and_adds_no_external_url(self):
        self.assertNotIn("http", PRELOAD)
        self.assertNotIn('href="//', PRELOAD)

    def test_loadshelf_still_fetches_the_same_url_unadorned(self):
        # The pairing only works while loadShelf asks for the plain
        # relative URL with default fetch options: no credentials or
        # mode override may creep in without updating the preload.
        self.assertIn('fetch("shelf.json")', self.js)
        self.assertNotRegex(
            self.js, r'fetch\("shelf\.json",\s*\{')

    def test_validation_still_guards_the_catalog(self):
        # Preloading moves bytes, not trust: the fetched JSON still
        # passes cleanShelfTracks before tracks are rendered.
        self.assertIn("tracks = cleanShelfTracks(data);", self.js)


if __name__ == "__main__":
    unittest.main()
