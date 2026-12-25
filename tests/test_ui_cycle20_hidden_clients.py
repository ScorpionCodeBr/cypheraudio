"""Hidden clients, cycle 20: slow connections, dismissals, keyboards.

Reproduced first in a real Chromium at 360px against the local app
(real shelf, a real 90s work with a transcript added through the
backend; XSS in title/transcript stayed words, corrupt storage
stayed empty): (1) before metadata -- a resume or deep link still
loading on a slow connection -- dragging the seek bar threw the
pending 2:00 away and landed at 0:00, and +30s/-15s were silently
ignored; (2) "Tirar da lista" on the work paused in the player was
undone by pagehide, so closing the app put it straight back;
(3) Space was stolen from the focused button (on "Mais" it started
the music), Ctrl+arrow sought, the seek bar told a screen reader
"200" instead of the time, and Escape from the transcript dropped
focus on the body; (4) a chosen 1.5x speed reopened at 1x, while
the offline player already kept it.

The real functions run in Node against small stubs (emulation,
labelled); the live Chromium run is the browser proof.
"""
import re, shutil, subprocess, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order
NODE = unittest.skipUnless(shutil.which("node"), "node not available")

def fn(name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, APP, re.S)
    assert m, name
    return m.group(0)

def run(script):
    p = subprocess.run(["node", "-e", script], capture_output=True,
                       text=True, timeout=60)
    assert p.returncode == 0, p.stdout + p.stderr

STUBS = """
let lang="pt", netPlay=null, current=0, unplayedLink=false;
let playbackGeneration=0, audioFormatRefused=null, audioTapNeeded=false;
let tracks=[{id:"a",sha256:"h1",duration_seconds:300,file:"a.ogg"}];
let pendingStart=null, pendingBeyondEnd=null, pendingFraction=null,
    resumeDismissed=null, lastResumeSave=0;
const RESUME_KEY="k", RESUME_MIN_SECONDS=5, RESUME_END_SECONDS=10,
      RESUME_MAX_ENTRIES=100;
const must=(c,m)=>{if(!c){console.error(m);process.exit(1);}};
class El{constructor(){this.a={};this.value="";this.hidden=false;this.focused=0;}
 setAttribute(k,v){this.a[k]=v;} focus(){this.focused++;}}
const els={}; const $=(id)=>(els[id] ||= new El());
const bag={};
const localStorage={getItem:(k)=>bag[k] ?? null,setItem:(k,v)=>{bag[k]=String(v);}};
const listeners={};
const audio={currentTime:0,duration:NaN,readyState:0,paused:true,playbackRate:1,
 addEventListener:(n,f)=>{(listeners[n] ||= []).push(f);},
 removeEventListener:(n,f)=>{listeners[n]=(listeners[n]||[]).filter(x=>x!==f);}};
const fire=(n)=>[...(listeners[n]||[])].forEach(f=>f());
const clearLinkHold=()=>{unplayedLink=false;};
const netResumeKey=(id)=>"net:"+id;
let transcriptState=null; const renderTranscript=()=>{};
"""
CODE = lambda *n: STUBS + "\n".join(fn(x) for x in n)
PLAYER = ("fmt","resumeStorage","trackKey","loadResume","storeResume",
          "forgetResume","saveNetPlace","recordPosition","seekWhenReady",
          "knownDuration","renderSeekAria","skipBy","seekToFraction")

@NODE
class SlowConnectionKeepsTheIntent(unittest.TestCase):
    def test_drag_and_skips_before_metadata(self):
        run(CODE(*PLAYER) + """
/* A resume at 2:00 still loading: +30s means 2:30, not silence. */
seekWhenReady(120); skipBy(30);
must(pendingStart===150, "skip moves the pending place: "+pendingStart);
skipBy(-15); must(pendingStart===135, "and back: "+pendingStart);
audio.duration=300; audio.readyState=1; fire("loadedmetadata");
must(audio.currentTime===135, "lands skipped: "+audio.currentTime);
/* Dragging to the middle before metadata, shelf duration known. */
audio.duration=NaN; audio.readyState=0; audio.currentTime=0;
seekWhenReady(120); seekToFraction(0.5);
must(pendingStart===150, "drag is a pending seek, not a loss: "+pendingStart);
audio.duration=300; audio.readyState=1; fire("loadedmetadata");
must(audio.currentTime===150, "drag lands: "+audio.currentTime);
must($("seek").a["aria-valuetext"]==="2:30 / 5:00",
     "time, not 500: "+$("seek").a["aria-valuetext"]);
/* A network work, no duration known anywhere: fraction held,
   no save may erase anything meanwhile, a skip destroys nothing. */
netPlay={work_id:"w",chapter:0,chapters:1,title:"T",author:"A"};
audio.duration=NaN; audio.readyState=0; audio.currentTime=0;
seekToFraction(0.25);
must(pendingFraction===0.25 && pendingStart===null, "fraction held");
skipBy(30); must(pendingFraction===0.25, "skip keeps it");
recordPosition(); must(!bag.k || bag.k==="{}", "no save at 0:00");
/* Nothing loaded: skips are not ghosts. */
netPlay=null; current=-1; pendingFraction=null; audio.currentTime=0;
skipBy(30); must(audio.currentTime===0 && pendingStart===null, "empty");
""")
        self.assertIn("pendingFraction", APP[APP.index('"loadedmetadata"'):])

@NODE
class DismissalSticks(unittest.TestCase):
    def test_removed_paused_work_stays_removed_until_played(self):
        run(CODE(*PLAYER) + """
audio.duration=300; audio.readyState=4; audio.currentTime=60;
recordPosition(); must(JSON.parse(bag.k).h1.pos===60, "saved");
resumeDismissed="h1"; forgetResume("h1");
recordPosition();              /* pagehide, closing the app */
must(!JSON.parse(bag.k).h1, "not resurrected: "+bag.k);
audio.paused=false; recordPosition();
must(JSON.parse(bag.k).h1.pos===60 && resumeDismissed===null,
     "heard again, saved again");
""")

@NODE
class SpeedAndFocus(unittest.TestCase):
    def test_only_a_real_speed_is_restored(self):
        consts = "\n".join(re.findall(
            r'const SPEED_(?:KEY|OPTIONS) = [^;]+;', APP))
        self.assertEqual(consts.count("const"), 2)
        run(STUBS + consts + fn("resumeStorage") + fn("restoreSpeed") + """
bag[SPEED_KEY]="1.5"; restoreSpeed();
must(audio.playbackRate===1.5 && $("speed").value==="1.5", "1.5x kept");
for (const bad of ["3","<img>","-1",""]) {
  bag[SPEED_KEY]=bad; audio.playbackRate=1; restoreSpeed();
  must(audio.playbackRate===1, "invented speed refused: "+bad);
}
""")
    def test_transcript_focus_returns(self):
        run(CODE("closeTranscript") + """
transcriptState={open:true}; closeTranscript();
must(!transcriptState.open && $("transcriptBtn").focused===1, "focus back");
closeTranscript();
must($("transcriptBtn").focused===1, "already closed: nothing");
""")
    def test_keyboard_wiring(self):
        block = APP[APP.index("A keyboard is a way"):]
        block = block[:block.index("});")]
        self.assertIn("e.ctrlKey || e.metaKey || e.altKey", block)
        self.assertIn('tag !== "BUTTON" && tag !== "A"', block)
        self.assertIn('e.preventDefault(); skipBy(e.key === "ArrowRight" ? 30 : -15)', block)  # cycle 27: only when chosen
        self.assertIn("isContentEditable", block)
        self.assertIn('$("backBtn").addEventListener("click", () => skipBy(-15))', APP)
        self.assertNotIn("audio.duration || 0, audio.currentTime + 30", APP)

if __name__ == "__main__":
    unittest.main()
