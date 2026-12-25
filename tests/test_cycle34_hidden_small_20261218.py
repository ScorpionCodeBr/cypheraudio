"""Cycle 34 hidden clients, findings 2, 4 and 6.

(2) The download and phone cards sat some nine phone screens down
the public page with zero links to them (measured in Chromium at
360x740: phone card at 9.2 screens, linksToBaixar=0). One visible
hero link now leads there, public page only by construction: the
payload builder strips it with the section it swaps, and a raw
local copy hides it with the rest of the pitch.

(4) The split line punished exactly speech well compressed: with a
16 MiB weight line an hour of Opus at 24 kbit/s (10.3 MiB) and a
real 30-minute 24 kbit/s Opus file (5,538,825 bytes, ffmpeg) went
in whole, while a fat MP3 of the same hour split. Duration decides
now, down to a 2 MiB floor (about a minute whole even at
256 kbit/s; measured part overhead a few hundred bytes, parts
about ten minutes). The form reads the chosen file's own clock, so
a song never sees the box; an unreadable clock asks the backend,
whose counted samples have the last word.

(6) Another key's generated name dressed with a double space,
no-break space, joiner or trailing space passed the exact-shape
display check and read on screen as that shelf (HTML collapses the
space). Detection folds disguises only -- the signed catalog is
never rewritten, and a chosen name that folds to anything else
stays chosen.
"""

import inspect
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from cypheraudio import network as net
from cypheraudio import winpackage
from cypheraudio.audio_probe import split_long_plan

ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order
HTML = (ROOT / "site/index.html").read_text(encoding="utf-8")
PAGE = (HTML + "\n" + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 86: the page in load order -- the #rede section is net.js's injected template now
CSS = (ROOT / "site/style.css").read_text(encoding="utf-8")
NODE = unittest.skipUnless(shutil.which("node"), "node not available")


def fn(name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, APP, re.S)
    assert m, name
    return m.group(0)


class HeroDownloadLink(unittest.TestCase):
    def test_public_first_screen_links_to_download_and_phone(self):
        self.assertEqual(HTML.count('id="heroDownload"'), 1)
        link = re.search(r'<a id="heroDownload"[^>]*>([^<]*)</a>', HTML)
        self.assertTrue(link)
        self.assertIn('href="#baixar"', link.group(0))
        self.assertEqual(link.group(1), "Baixar o VOX · no celular")
        # In the hero, before the shelf it used to hide behind.
        self.assertLess(link.start(), HTML.index('id="shelfTitle"'))
        self.assertLess(link.start(), HTML.index('id="baixar"'))
        self.assertIn('heroDownload: "Baixar o VOX · no celular"', APP)
        self.assertIn(
            'heroDownload: "Download VOX · on your phone"', APP)
        self.assertIn('data-i18n="heroDownload"', link.group(0))
        # Beside play, wrapping on a phone instead of overflowing.
        self.assertRegex(CSS, r"\.hero-actions\{[^}]*display:flex;"
                              r"flex-wrap:wrap")

    def test_installed_app_never_promises_the_section_it_lacks(self):
        installed = winpackage.installed_index(HTML, "9.9.9")
        self.assertNotIn("heroDownload", installed)
        self.assertNotIn('href="#baixar"', installed)
        self.assertNotIn("no celular</a>", installed)
        self.assertIn('id="shelf"', installed)   # the page itself
        # A page whose link cannot be stripped exactly once refuses
        # to build, like the section swap beside it.
        link = re.search(r'<a id="heroDownload"[^>]*>.*?</a>',
                         HTML).group(0)
        for broken in (HTML.replace(link, ""), HTML + link):
            with self.assertRaises(winpackage.WindowsPackageError):
                winpackage.installed_index(broken, "9.9.9")
        # A raw local copy (no builder) hides it with the pitch.
        self.assertRegex(
            CSS, r"body\.installed [^{]*\.hero-download[^{]*\{display:none\}")
        # Cycle 58: a returning site visit shares the compact hero
        # but never hides the download door -- real there, dead here.
        self.assertNotRegex(CSS, r"body\.returning [^{]*\.hero-download")


# MPEG-1 Layer III, 32 kbit/s, 44,100 Hz: 104 bytes, 1,152 samples --
# speech-light, so minutes and bytes pull apart like real Opus.
FRAME = b"\xff\xfb\x10\x00" + bytes(100)


def book(minutes):
    return FRAME * int(minutes * 60 * 44100 / 1152)


def plan(data):
    return split_long_plan(lambda o, c: data[o:o + c], len(data))


class DurationDecidesTheSplit(unittest.TestCase):
    def test_light_long_speech_splits_short_and_floor_do_not(self):
        hour = book(60)
        self.assertLess(len(hour), 16 * 1024 * 1024)  # the old refusal
        parts, reason = plan(hour)
        self.assertEqual(reason, "split")
        self.assertEqual(len(parts), 6)
        sizes = [sum(len(s) if isinstance(s, bytes) else s[1]
                     for s in seg) for seg, _x in parts]
        self.assertLess(sum(sizes) - len(hour), 2048)  # overhead
        for _seg, seconds in parts:
            self.assertAlmostEqual(seconds, 600, delta=2)
        parts, reason = plan(book(26))       # just past the line
        self.assertEqual((reason, len(parts)), ("split", 3))
        self.assertGreaterEqual(min(s for _x, s in parts), 300)
        self.assertEqual(plan(book(24))[1], "too_short")
        # A heavy song is still a song: 5 minutes well over the floor.
        song = (b"\xff\xfb\x90\x00" + bytes(413)) * int(
            5 * 60 * 44100 / 1152)
        self.assertGreater(len(song), net.SPLIT_MIN_BYTES)
        self.assertEqual(plan(song)[1], "too_short")
        # The floor itself: at it, whole; it is a floor, not a weight
        # line anywhere near an hour of speech.
        self.assertEqual(net.SPLIT_MIN_BYTES, 2 * 1024 * 1024)
        self.assertEqual(plan(bytes(net.SPLIT_MIN_BYTES))[1],
                         "too_small")
        defaults = inspect.signature(split_long_plan).parameters
        self.assertEqual(defaults["min_bytes"].default,
                         net.SPLIT_MIN_BYTES)
        self.assertEqual(defaults["min_seconds"].default,
                         net.SPLIT_MIN_SECONDS)

    def test_no_current_words_cite_the_old_line(self):
        for name in ("docs/manual.md", "docs/manual.pt-BR.md",
                     "README.md", "README.pt-BR.md"):
            text = (ROOT / name).read_text(encoding="utf-8")
            self.assertNotIn("16 MiB", text, name)
            self.assertIn("2 MiB", text, name)
        # Code comments may name the old line as history; the live
        # constant is the floor the backend uses.
        self.assertIn("const SPLIT_MIN_BYTES = 2 * 1024 * 1024;", APP)
        self.assertIn("mais de 25 minutos", PAGE)
        self.assertIn("over 25 minutes", APP)

    @NODE
    def test_form_reads_the_files_own_clock(self):
        consts = re.search(
            r"const SPLIT_MIN_BYTES.*?const SPLIT_MIN_SECONDS = \d+;",
            APP, re.S).group(0)
        script = """
const must=(c,m)=>{if(!c){console.error(m);process.exit(1);}};
const els={}; const $=(id)=>(els[id] ||= {hidden:false,disabled:false,
  checked:true,files:[]});
let probe=null;
const document={createElement:()=>{probe={listeners:{},duration:NaN,
  addEventListener(n,f){this.listeners[n]=f;}}; return probe;}};
const URL={createObjectURL:()=>"blob:x",revokeObjectURL:()=>{}};
let deadlineFn=null;
const setTimeout=(f,ms)=>{deadlineFn=f; return 1;};
const clearTimeout=()=>{};
""" + consts + "\n" + fn("renderAddSplit") + "\n" \
            + fn("addSplitWanted") + """
const row=()=>$("redeAddSplitRow");
const choose=(file)=>{$("redeAddFile").files=[file];
  $("redeAddSplit").checked=true; renderAddSplit();};
/* An hour of speech, 3 MiB: hidden while the clock reads, shown
   ticked once it lands -- the old weight line never offered it. */
const speech={size:3*1024*1024}; choose(speech);
must(row().hidden,"no flicker while reading");
must(addSplitWanted(speech,null)===true,"faster than metadata still asks");
probe.duration=3600; probe.listeners.loadedmetadata();
must(!row().hidden && addSplitWanted(speech,null)===true,"long light offered");
$("redeAddSplit").checked=false;
must(addSplitWanted(speech,null)===false,"unticked keeps whole, byte for byte");
/* A fat three-minute song never sees the box and asks nothing. */
const song={size:12*1024*1024}; choose(song);
probe.duration=200; probe.listeners.loadedmetadata();
must(row().hidden && addSplitWanted(song,null)===false,"song left alone");
/* A clock the browser cannot read falls back to the backend. */
const odd={size:5*1024*1024}; choose(odd); probe.listeners.error();
must(!row().hidden && addSplitWanted(odd,null)===true,"unknown asks backend");
const inf={size:5*1024*1024}; choose(inf);
probe.duration=Infinity; probe.listeners.loadedmetadata();
must(!row().hidden,"infinite clock is no clock");
/* Under the floor, and a stale probe for a file already replaced. */
const tiny={size:SPLIT_MIN_BYTES}; choose(tiny);
must(row().hidden && addSplitWanted(tiny,null)===false,"floor is whole");
const a={size:5*1024*1024}, b={size:5*1024*1024};
choose(a); const stale=probe; choose(b);
stale.duration=100; stale.listeners.loadedmetadata();
must(addSplitWanted(b,null)===true,"replaced file's clock never judges the new one");
probe.duration=3600; probe.listeners.loadedmetadata();
must(!row().hidden,"new file judged by its own clock");
/* A clock that never answers: the deadline shows the choice, so
   the person can still untick it -- never an unseen split. */
const mute={size:5*1024*1024}; choose(mute);
must(row().hidden,"waiting on the clock");
deadlineFn();
must(!row().hidden && addSplitWanted(mute,null)===true,"deadline shows the box");
$("redeAddSplit").checked=false;
must(addSplitWanted(mute,null)===false,"and it can be unticked");
probe.duration=100; probe.listeners.loadedmetadata();
must(!row().hidden,"a late clock never overrides the deadline");
"""
        p = subprocess.run(["node", "-e", script], capture_output=True,
                           text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)


ATTACKER = "639f198c" + "a" * 56
VICTIM = "d49b4844"


class DisguisedGeneratedName(unittest.TestCase):
    def test_every_disguise_reads_as_the_signing_key(self):
        hostile = [
            f"Prateleira VOX {VICTIM}",
            f"Prateleira VOX  {VICTIM}",               # HTML collapses
            f"Prateleira\u00a0VOX\u00a0{VICTIM}",      # no-break
            f"Prateleira\u202fVOX\u3000{VICTIM}",      # narrow/ideographic
            f"Prateleira VOX {VICTIM}\u200d",          # joiner
            f"Prateleira\u200d VOX {VICTIM}",
            f"Prateleira VOX {VICTIM}\u200c\ufe0f",    # ZWNJ + selector
            f"Prateleira VOX {VICTIM} ",
            f"  Prateleira VOX {VICTIM}",
            f"Prateleira VOX {VICTIM.upper()}  ",
            "Ｐrateleira VOX ｄ49b4844",                  # fullwidth
            "Curador  d49b4844abcd…",
            "Curador d49b4844abcd… ",
            "Curador d49b4844abcd...",
            "Curator\u00a0d49b4844abcd…\u200d",
            "Prateleira VOX  local",
            f"VOX shelf\t{VICTIM}",  # catalog refuses tabs; display too
        ]
        for name in hostile:
            with self.subTest(name=repr(name)):
                self.assertEqual(net._display_curator_name(name, ATTACKER),
                                 "Prateleira VOX 639f198c")
        # Its own key, however dressed, is its own shelf.
        self.assertEqual(
            net._display_curator_name("Prateleira VOX  639f198c ",
                                      ATTACKER),
            "Prateleira VOX  639f198c ")

    def test_chosen_names_never_fall(self):
        chosen = [
            "Aulas de história", "Prateleira VOX da Maria",
            "Curador de audiolivros", "VOX shelf of classics",
            "Prateleira VOX d49b484", "Prateleira VOX d49b48445",
            "Prateleira VOX d49b4844 e amigos",
            "Família 👨\u200d👩\u200d👧 ouve junto",
            "می\u200cخواهم بشنوم", "A <3 música  boa",
            "Curador d49b4844abc…", "Vox shelf local heroes",
        ]
        for name in chosen:
            with self.subTest(name=name):
                self.assertEqual(net._display_curator_name(name, ATTACKER),
                                 name)

    def test_honest_node_refuses_the_disguise_too(self):
        for name in (f"Prateleira VOX {VICTIM}\u200d",
                     f"Prateleira\u00a0VOX {VICTIM}",
                     "Ｐrateleira VOX ｄ49b4844",
                     "Curador d49b4844abcd..."):
            with self.subTest(name=repr(name)):
                with self.assertRaises(net.NetworkError) as caught:
                    net._checked_shelf_name(name)
                self.assertEqual(caught.exception.code,
                                 "shelf_name_generated")
        self.assertEqual(net._checked_shelf_name("Aulas  de história"),
                         "Aulas de história")
        self.assertTrue(net._checked_shelf_name(
            "Família 👨\u200d👩\u200d👧"))


if __name__ == "__main__":
    unittest.main()
