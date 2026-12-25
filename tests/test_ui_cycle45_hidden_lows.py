"""Cycle 45 hidden-client lows + integrator's chapter-list focus fix.

A bundle (or aged-out) work was one tap from gone, with words
promising a catalog it is not in; blocking forgot the saved place;
the add form forgot author/license and never said the title is
final; ArrowRight jumped 15s against the button's 30; field borders
were 1.70:1 (WCAG 1.4.11 wants 3:1). And a chapter landing
mid-download rebuilt the new chapter list under keyboard focus.
Synthetic, labelled; real app.js in Node.
"""
import importlib.util
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order
CSS = (ROOT / "site/style.css").read_text(encoding="utf-8")
NODE = unittest.skipUnless(shutil.which("node"), "node not available")


def fn(name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, APP, re.S)
    assert m, name
    return m.group(0)


def run(script):
    p = subprocess.run(["node", "-e", script], capture_output=True,
                       text=True, timeout=90)
    assert p.returncode == 0, p.stdout + p.stderr


STRINGS = re.search(r'const SITE_URL = "[^"]+";\nconst STR = \{.*?\n\};',
                    APP, re.S).group(0)
# cycle 84: rede* words live in net.js (NET_STR), merged on load
STRINGS += ("\n" + re.search(r"const NET_STR = \{.*?\n\};", APP, re.S).group(0)
            + "\nfor (const l of Object.keys(NET_STR))"
              " Object.assign(STR[l], NET_STR[l]);")
MUST = 'const must=(c,m)=>{if(!c){console.error(m);process.exit(1);}};\n'


@NODE
class Lows(unittest.TestCase):
    def test_removal_tells_where_it_could_come_back_from(self):
        run(MUST + STRINGS + fn("removalKind") + """
must(removalKind({trust:"own",curator:"k"})==="own","own");
must(removalKind({trust:"bundle",curator:""})==="local","bundle");
must(removalKind({trust:"followed",curator:""})==="local","aged out");
must(removalKind({trust:"followed",curator:"k"})==="catalog","catalog");
must(removalKind({trust:"new",curator:"k"})==="catalog","new");
for (const l of ["pt","en"]) {
  const d=STR[l];
  must(!/continua no catálogo|stays in the catalog/.test(d.redeRemovedLocal("X")),
       l+" local words still promise the catalog");
  must(d.redeRemoveLocalConfirm("X").includes("X"), l+" confirm names it");
  must(d.redeAddCheckNote.length>40, l+" check note");
}
must(STR.pt.redeRemovedLocal("X").includes("pacote original"),"way back");
""")
        block = APP[APP.index("[data-net-remove]"):APP.index("[data-net-block]")]
        self.assertIn("redeRemoveLocalConfirm", block)
        self.assertIn("redeRemovedLocal", block)
        block2 = APP[APP.index("[data-net-block]"):APP.index("[data-net-unblock]")]
        self.assertNotIn("forgetResume", block2)  # unblock finds the place
        self.assertIn('data-i18n="redeAddCheckNote"',
                      (ROOT / "site/index.html").read_text(encoding="utf-8")
                      + "\n" + (ROOT / "site/net.js").read_text(
                          encoding="utf-8"))  # cycle 86: #rede is net.js's injected template, in load order

    def test_arrow_matches_button_and_field_borders_pass_3_to_1(self):
        self.assertIn('skipBy(e.key === "ArrowRight" ? 30 : -15)', APP)
        self.assertIn("skipBy(30)", APP)

        def lum(h):
            c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            c = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4
                 for x in c]
            return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]

        def cr(a, b):
            x, y = lum(a), lum(b)
            return (max(x, y) + .05) / (min(x, y) + .05)

        lines = re.findall(r"--field-line:(#[0-9a-f]{6})", CSS)
        self.assertEqual(len(lines), 2)
        for bg in ("#ffffff", "#f6f6f9"):
            self.assertGreaterEqual(cr(lines[0], bg), 3.0, (lines[0], bg))
        for bg in ("#100c1a", "#0d0a14", "#171221"):
            self.assertGreaterEqual(cr(lines[1], bg), 3.0, (lines[1], bg))
        self.assertGreaterEqual(CSS.count("border:1px solid var(--field-line)"), 3)

    def test_chapter_list_keeps_focus_when_a_chapter_lands(self):
        spec = importlib.util.spec_from_file_location(
            "c45", ROOT / "tests/test_ui_cycle45_chapter_list.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.run(mod.BASE + """
netPlay={work_id:"w1",chapters:10,chapter:0,playable_chapters:[0,1,2],
  chapter_formats:[]};
syncChapterList(); chapterListState.open=true; renderChapterList(true);
document.activeElement=rows()[2];       /* keyboard on chapter 3 */
netPlay.playable_chapters=[0,1,2,3];    /* one lands; the poll rebuilds */
syncChapterList();
must(rows()[3].tag==="button","landed chapter tappable");
must(rows()[2].focused,"focus fell to the body on the poll");
""")
