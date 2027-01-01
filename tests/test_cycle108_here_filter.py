"""Cycle 108 -- the "Only on this device" filter on the network list.

The queue item named since cycle 51: a person on a cheap phone,
looking at a long network list, wants only what is already here --
their own works, a work with a verified playable chapter, a partial
download's held blocks. A catalog entry alone is NOT here.

The predicate is proven behaviourally in Node against the real
functions extracted from the shipped scripts (chaptersOf/playableOf
and netWorkHere from app.js, partialHeldOf from net.js); the wiring
(chip, binding, render key, group filter, empty words) is pinned
structurally, as in earlier UI cycles.
"""
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = (ROOT / "site" / "app.js").read_text(encoding="utf-8")
NET = (ROOT / "site" / "net.js").read_text(encoding="utf-8")


def extract(src, name):
    m = re.search(r"function " + name + r"\(", src)
    assert m, name
    i = src.index("{", m.start())
    depth = 0
    for j in range(i, len(src)):
        if src[j] == "{":
            depth += 1
        elif src[j] == "}":
            depth -= 1
            if depth == 0:
                return src[m.start():j + 1]
    raise AssertionError("unbalanced " + name)


HARNESS = r"""
const chaptersOf = %s;
const playableOf = %s;
const partialHeldOf = %s;
const netWorkHere = %s;
const cases = [
  [{local: true}, true],
  [{local: false, playable_chapters: [0], chapter_count: 3}, true],
  [{playable_chapters: [2], manifest_chapter_count: 3}, true],
  [{chunks_held: 3, chunks_total: 10}, true],
  [{}, false],
  [{playable_chapters: []}, false],
  [{playable_chapters: [7], chapter_count: 3}, false],
  [{chunks_held: 0, chunks_total: 10}, false],
  [{chunks_held: 10, chunks_total: 10}, false],
  [{chunks_held: "3", chunks_total: 10}, false],
  [{local: 0, playable_chapters: null}, false],
  [null, false],
];
let bad = 0;
cases.forEach(([w, want], i) => {
  let got;
  try { got = netWorkHere(w); } catch (e) { got = "THREW " + e; }
  if (got !== want) { bad++; console.log("case", i, "want", want, "got", got); }
});
console.log(bad === 0 ? "ALL OK" : "FAILURES " + bad);
"""


class HerePredicate(unittest.TestCase):
    def test_predicate_against_real_functions(self):
        js = HARNESS % tuple(
            extract(src, name) for src, name in [
                (APP, "chaptersOf"), (APP, "playableOf"),
                (NET, "partialHeldOf"), (APP, "netWorkHere")])
        proc = subprocess.run(["node", "-e", js], capture_output=True,
                              text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("ALL OK", proc.stdout, proc.stdout)


class Wiring(unittest.TestCase):
    def test_chip_in_injected_section(self):
        self.assertIn('id="redeHereOnly"', NET)
        self.assertIn('data-i18n="redeHereOnly"', NET)

    def test_words_pt_en(self):
        self.assertIn('redeHereOnly: "Só neste aparelho"', APP)
        self.assertIn('redeHereOnly: "Only on this device"', APP)
        self.assertIn("redeHereNone:", NET)
        self.assertEqual(NET.count("redeHereNone:"), 2)  # PT and EN

    def test_binding_toggles_and_repaints(self):
        self.assertIn('getElementById("redeHereOnly")', NET)
        self.assertIn("netOnlyHere = !netOnlyHere", NET)

    def test_render_applies_filter_and_key(self):
        self.assertIn("&& (!netOnlyHere || netWorkHere(w))", NET)
        self.assertIn("netSortRecent, netOnlyHere,", NET)
        self.assertIn("d.redeHereNone", NET)

    def test_sort_paints_chip_state(self):
        self.assertIn('$("redeHereOnly")', APP)
        self.assertIn("String(netOnlyHere)", APP)
        self.assertIn("let netOnlyHere = false", APP)


if __name__ == "__main__":
    unittest.main()
