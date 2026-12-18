"""Cycle 23 hidden clients, cheap phone first, in a real browser.

Cycle 21 was clicked in real Chromium at 360px first (remote double
tap = one request, lock-screen stop kept 1:03, the paused sleep
timer said so, a slow clipboard wrote once and its late answer kept
quiet, focus landed on the first missing field -- all held). The
personas then found, reproduced live before any fix:

1. The phone back button left VOX altogether from an author page
   (no history entry: author open, back, blank page), and the
   in-page back dropped the shelf at 358px after visiting an author
   at 3603px.
2. A track on a slow connection was five seconds of silence with a
   pause icon and 0:00, no word at all (delayed server, readyState
   0 the whole time) -- broken, to any person, not loading.
3. The version number pushed EN off a 360px phone: the button ended
   at 365px, clipped by its pill; at 320px almost none showed.
4. With nothing chosen, previous/next/-15s/+30s/seek sat lit and
   silently did nothing.
"""
import re, shutil, subprocess, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = (ROOT / "site/app.js").read_text(encoding="utf-8")
CSS = (ROOT / "site/style.css").read_text(encoding="utf-8")
HTML = (ROOT / "site/index.html").read_text(encoding="utf-8")
NODE = unittest.skipUnless(shutil.which("node"), "node not available")


def fn(name, src=APP):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, src, re.S)
    assert m, name
    return m.group(0)


def run(script):
    p = subprocess.run(["node", "-e", script], capture_output=True,
                       text=True, timeout=60)
    assert p.returncode == 0, p.stdout + p.stderr


STUBS = """
const must=(c,m)=>{if(!c){console.error(m);process.exit(1);}};
class El{constructor(){this.a={};this.hidden=false;this.disabled=false;
  this.textContent="";}
 setAttribute(k,v){this.a[k]=v;}}
const els={}; const $=(id)=>(els[id] ||= new El());
let lang="pt", view={type:"home"}, homeScrollY=null, netPlay=null,
    current=-1, audioLoading=false, audioLoadingTimer=null;
let audioWaiting=false, audioStalled=false, audioStallTimer=null; /* cycle 47 */
const audio={paused:true};
const STR={pt:{prev:"anterior",next:"próxima",
  loadingAudio:"Carregando o áudio…"},
 en:{prev:"previous",next:"next",loadingAudio:"Loading the audio…"}};
let renders=0, shelfScrolls=0, spaces=0;
const renderShelf=()=>{renders++;};
const scrollToShelf=()=>{shelfScrolls++;};
const syncPlayerSpace=()=>{spaces++;};
"""


@NODE
class BackButtonStaysInVox(unittest.TestCase):
    def test_author_is_a_history_entry_and_the_place_returns(self):
        run(STUBS + """
/* A small honest history: a stack, back/forward firing popstate
   with the entry's state, as a browser does. */
const stack=[null]; let at=0, scrolledTo=null;
const window={scrollY:3603,
 scrollTo:(o)=>{scrolledTo=o.top; window.scrollY=o.top;},
 history:{get state(){return stack[at];},
  pushState:(s)=>{stack.length=at+1; stack.push(s); at++;},
  replaceState:(s)=>{stack[at]=s;},
  back:()=>{if(at>0){at--; onVoxPopState({state:stack[at]});}},
  forward:()=>{if(at<stack.length-1){at++;
    onVoxPopState({state:stack[at]});}}}};
""" + "\n".join(fn(n) for n in
                ("openAuthor", "showHome", "goHome", "onVoxPopState")) + """
openAuthor("Antonio Vivaldi");
must(view.type==="author" && at===1, "author is an entry");
must(stack[1].homeScrollY===3603, "the shelf place is kept");
window.history.back();            /* the phone back button */
must(view.type==="home", "back stays in VOX, on the shelf");
must(scrolledTo===3603, "and where the person was: "+scrolledTo);
window.history.forward();
must(view.type==="author" && view.composer==="Antonio Vivaldi",
     "forward returns to the author");
goHome();                         /* the in-page button, same road */
must(view.type==="home" && at===0 && scrolledTo===3603,
     "button and back agree, place restored");
onVoxPopState({state:null});
must(view.type==="home", "a foreign entry changes nothing");
""")
        self.assertIn('window.addEventListener("popstate", onVoxPopState)',
                      APP)


@NODE
class LoadingSaysSo(unittest.TestCase):
    def test_grace_then_the_line_then_sound_ends_it(self):
        run(STUBS + """
let pending=null;
const setTimeout=(f,ms)=>{pending={f,ms}; return 1;};
const clearTimeout=()=>{pending=null;};
""" + fn("renderPlayerLoading") + fn("setAudioLoading") + """
current=3; audio.paused=false; setAudioLoading(true);
must($("playerLoading").hidden!==false || !audioLoading,
     "no flash on a fast start");
must(pending && pending.ms===350, "a short grace, then honesty");
{const f=pending.f; pending=null; f();}
must(audioLoading && $("playerLoading").hidden===false, "line up");
must($("playerLoading").textContent.includes("Carregando"), "in words");
lang="en"; renderPlayerLoading();
must($("playerLoading").textContent.includes("Loading"),
     "and it follows the language");
setAudioLoading(false);           /* playing / canplay / pause */
must(!audioLoading && $("playerLoading").hidden, "sound ends it");
audio.paused=true; setAudioLoading(true);
must(!pending && !audioLoading, "paused is not loading");
audio.paused=false; current=-1; setAudioLoading(true);
must(!pending, "nothing chosen, nothing loading");
""")
        for event in ("waiting", "loadstart", "playing", "canplay"):
            self.assertIn(f'audio.addEventListener("{event}"', APP)
        self.assertIn('id="playerLoading"', HTML)
        self.assertIn('role="status"', HTML.split('id="playerLoading"')[1]
                      .split(">")[0])
        # Both languages carry the line.
        self.assertEqual(APP.count("loadingAudio:"), 2)


@NODE
class EmptyPlayerOffersOnlyPlay(unittest.TestCase):
    def test_dead_controls_off_until_something_is_chosen(self):
        run(STUBS + fn("renderStepControls") + """
renderStepControls();
for(const id of ["prevBtn","nextBtn","backBtn","forwardBtn","seek"])
  must($(id).disabled, id+" off with nothing chosen");
current=2; renderStepControls();
for(const id of ["prevBtn","nextBtn","backBtn","forwardBtn","seek"])
  must(!$(id).disabled, id+" lit once a track is the player's");
current=-1; netPlay={chapter:0,chapters:1}; renderStepControls();
must(!$("seek").disabled && !$("backBtn").disabled,
     "a network work is something chosen too");
must($("nextBtn").disabled, "last chapter still says so");
""")


class LanguageNeverClipped(unittest.TestCase):
    def test_small_phone_drops_the_version_not_the_language(self):
        small = CSS.split("@media (max-width:380px)")[1].split("\n}")[0]
        self.assertIn(".app-version{display:none}", small)
        self.assertRegex(CSS, r"\.lang\{display:flex;flex:0 0 auto;")
        # The version is not lost: the download section says it in
        # full (installedTitle carries it, the link names the file).
        self.assertIn("installedTitle(version)", APP)


if __name__ == "__main__":
    unittest.main()
