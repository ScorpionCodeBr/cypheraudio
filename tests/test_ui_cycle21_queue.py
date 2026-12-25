"""Cycle 21 UI queue: double taps, slow clipboard, honest stop.

Each item was reproduced against the cycle-20 code before any fix,
running the real functions in Node against small stubs (emulation,
labelled): (1) two taps on a remote "Ouvir" sent two download
requests and ran two poll loops, so playback started twice;
(2) the sleep timer, frozen by a hand pause, still said "pausa em
5:00" as if the clock were running; (3) the add-audio form said a
field was missing but left focus on the button, screens away on a
phone; (4) a slow clipboard accepted a second copy tap, and its
late answer could claim "copied" over a track the person had
already left; (5) lock-screen stop zeroed the position before the
(asynchronous) pause handler could save it, so the handler then
erased the resume place it was meant to keep.
"""
import re, shutil, subprocess, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order
WEB = (ROOT / "web/app.js").read_text(encoding="utf-8")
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
let lang="pt", netPlay=null, current=0, unplayedLink=false;
let audioWaiting=false, audioStalled=false, audioStallTimer=null; /* cycle 47 */
let playbackGeneration=0, audioFormatRefused=null, audioTapNeeded=false;
let tracks=[{id:"a",sha256:"h1",duration_seconds:300,file:"a.ogg"},
            {id:"b",sha256:"h2",duration_seconds:300,file:"b.ogg"}];
let pendingStart=null, pendingFraction=null, resumeDismissed=null,
    lastResumeSave=0, shareState=null, ownHash="", shareCopying=false;
const netListenWaiting=new Set();
const netListenWaitTokens={}; /* cycle 42 */
const rememberNetWait=()=>{}, forgetNetWait=()=>{};
const RESUME_KEY="k", RESUME_MIN_SECONDS=5, RESUME_END_SECONDS=10,
      RESUME_MAX_ENTRIES=100;
const must=(c,m)=>{if(!c){console.error(m);process.exit(1);}};
class El{constructor(){this.a={};this.value="";this.hidden=false;
  this.focused=0;this.disabled=false;this.textContent="";}
 setAttribute(k,v){this.a[k]=v;} focus(){this.focused++;}}
const els={}; const $=(id)=>(els[id] ||= new El());
const bag={};
const localStorage={getItem:(k)=>bag[k] ?? null,setItem:(k,v)=>{bag[k]=String(v);}};
const audio={currentTime:0,duration:300,readyState:4,paused:true,
  playbackRate:1, pause(){this.paused=true;},
  play(){this.paused=false; return Promise.resolve();}};
const netResumeKey=(id)=>"net:"+id;
const flush=async()=>{for(let i=0;i<8;i++) await Promise.resolve();};
"""
CODE = lambda *n: STUBS + "\n".join(fn(x) for x in n)

@NODE
class RemoteListenOnce(unittest.TestCase):
    def test_double_tap_one_request_one_start(self):
        run(STUBS + """
let work={work_id:"w",local:false,chapter_count:1,title:"T",author:"A"};
let netStatus={works:[work],downloads:{}};
const netCardState={};
const netWorkById=(id)=>netStatus.works.find((w)=>w.work_id===id);
const playableOf=()=>[];
const netCardMsg=(id,key)=>{netCardState[id]={key};};
const netCardError=(id,e)=>{netCardState[id]={text:String(e.message||e)};};
let renders=0; const renderNetwork=()=>{renders++;};
const recordPosition=()=>{};
const flushResumeMemory=()=>{}; const loadResume=()=>({}); /* cycle 52 */
const netSavedPlace=()=>({chapter:0,pos:0});
let plays=0; const playNetChapter=()=>{plays++; return true;};
let api=0, release=null, failNext=false;
const netApi=()=>{api++; return failNext
  ? Promise.reject(new Error("no")) : new Promise((r)=>{release=r;});};
const netRefresh=()=>Promise.resolve();
const window={setTimeout:()=>0};
""" + fn("chaptersOf") + fn("listenNetWork") + """
(async()=>{
listenNetWork("w"); listenNetWork("w"); listenNetWork("w");
must(api===1, "one request for three taps: "+api);
must(netCardState["obra:w"].key==="redeListenWaiting", "waiting word");
work.local=true; release({}); await flush();
must(plays===1, "playback starts once: "+plays);
/* Terminal state frees the work: a later remote listen asks again,
   and a refusal frees it too instead of locking the button. */
work.local=false; netPlay=null; failNext=true;
listenNetWork("w"); await flush();
must(api===2 && netCardState["obra:w"].text==="no", "refusal shown");
failNext=false; listenNetWork("w");
must(api===3, "free after a refusal: "+api);
netStatus.works=[]; release({}); await flush();
must(netListenWaiting.size===0, "work gone: wait ends, button not held");
})();
""")
        # The card itself is honest while waiting, and the poll
        # signature knows about the wait, so no render is skipped.
        card = fn("netWorkCard")
        self.assertIn("netListenWaiting", card)
        self.assertIn("disabled", card[card.index("data-net-listen") - 200:
                                        card.index("data-net-listen") + 200])
        self.assertIn("netListenWaiting", fn("renderNetwork"))
        self.assertIn("const netListenWaiting", APP)

@NODE
class SleepWordIsHonest(unittest.TestCase):
    def test_paused_timer_says_paused_both_players(self):
        run(STUBS + """
const STR={pt:{sleepLeft:"pausa em ",
  sleepPaused:(l)=>"temporizador pausado · faltam "+l+" de escuta"}};
let sleepRemaining=300;
""" + fn("fmt") + fn("renderSleep") + """
audio.paused=true; renderSleep();
must($("sleepLeft").textContent.includes("pausado"),
     "frozen clock named: "+$("sleepLeft").textContent);
must($("sleepLeft").textContent.includes("5:00"), "time kept");
audio.paused=false; renderSleep();
must($("sleepLeft").textContent==="pausa em 5:00", "running word");
sleepRemaining=null; renderSleep();
must($("sleepLeft").textContent==="", "off is empty");
""")
        run("""
const must=(c,m)=>{if(!c){console.error(m);process.exit(1);}};
var els={sleepLeft:{textContent:""}};
var state={sleepRemaining:300,playing:false,lang:"pt"};
function t(k){return {sleepLeft:"pausa em ",
  sleepPaused:(l)=>"temporizador pausado · faltam "+l+" de escuta"}[k];}
""" + fn("fmt", WEB) + fn("renderSleep", WEB) + """
renderSleep();
must(els.sleepLeft.textContent.includes("pausado"), "web paused word");
state.playing=true; renderSleep();
must(els.sleepLeft.textContent==="pausa em 5:00", "web running word");
""")
        for src in (APP, WEB):  # PT and EN, both players
            self.assertEqual(src.count("sleepPaused:"), 2)
            self.assertIn("de escuta", src)
            self.assertIn("of listening left", src)

@NODE
class FocusGoesToTheMissingField(unittest.TestCase):
    def test_first_missing_field_gets_focus(self):
        run(CODE("focusFirstMissingAddField") + """
must(focusFirstMissingAddField(null,"","")==="redeAddFile", "file first");
must(focusFirstMissingAddField({}, "  ".trim(), "")==="redeAddTitleInput",
     "then title");
must(focusFirstMissingAddField({},"T","")==="redeAddAuthorInput",
     "then author");
must(focusFirstMissingAddField({},"T","A")===null, "complete: nothing");
must($("redeAddFile").focused===1 && $("redeAddTitleInput").focused===1
     && $("redeAddAuthorInput").focused===1, "focus really moved");
""")
        self.assertIn("focusFirstMissingAddField(file, title, author)", APP)

@NODE
class SlowClipboard(unittest.TestCase):
    def test_one_write_and_no_late_lie(self):
        run(STUBS + """
const shareBase=()=>({base:"https://x/",local:false});
const renderShareMsg=()=>{};
const updateShareControl=()=>{$("shareBtn").disabled=shareCopying;};
const window={history:{replaceState:()=>{throw new Error("no manual");}},
              location:{}};
let writes=0, release=null;
const navigator={clipboard:{writeText:()=>{writes++;
  return new Promise((r)=>{release=r;});}}};
""" + fn("copyTrackLink") + """
(async()=>{
audio.currentTime=60;
copyTrackLink(); copyTrackLink();
must(writes===1, "one write for two taps: "+writes);
must($("shareBtn").disabled, "button held while copying");
current=1;                 /* the person moved on meanwhile */
release(); await flush();
must(shareState===null, "no copied claim over the new track");
must(!$("shareBtn").disabled, "button free again");
copyTrackLink();
must(writes===2, "a new copy is allowed: "+writes);
release(); await flush();
must(shareState && shareState.kind==="copied", "honest success");
})();
""")
        self.assertIn("shareCopying", fn("updateShareControl"))

@NODE
class StopKeepsThePlace(unittest.TestCase):
    def test_site_stop_saves_and_never_zeroes(self):
        run(STUBS + """
const handlers={};
const mediaSession=()=>({setActionHandler:(a,h)=>{handlers[a]=h;}});
const showAudioError=()=>{}, skipBy=()=>{}, stepQueue=()=>{},
      playTrack=()=>{};
let queue=[0];
""" + "\n".join(fn(x) for x in ("resumeStorage", "trackKey", "loadResume",
        "storeResume", "forgetResume", "saveNetPlace", "recordPosition",
        "initMediaSession")) + """
initMediaSession();
audio.paused=false; audio.currentTime=120;
handlers.stop();
must(audio.paused, "stopped");
must(audio.currentTime===120, "not zeroed: "+audio.currentTime);
must(JSON.parse(bag.k).h1.pos===120, "place saved: "+bag.k);
recordPosition();   /* the asynchronous pause handler, arriving late */
must(JSON.parse(bag.k).h1.pos===120, "late handler erases nothing");
""")
    def test_web_stop_is_pause_only(self):
        run("""
const must=(c,m)=>{if(!c){console.error(m);process.exit(1);}};
const handlers={};
function mediaSession(){return {setActionHandler:(a,h)=>{handlers[a]=h;}};}
let pauses=0, seeks=[];
function play(){} function pause(){pauses++;}
function setPosition(p){seeks.push(p);}
function skip(){} function chapterStarts(){return [0];}
function getPosition(){return 120;} function chapterAt(){return 0;}
function goChapter(){} function updateMediaMetadata(){}
function syncMediaPlaybackState(){}
""" + fn("initMediaSession", WEB) + """
initMediaSession(); handlers.stop();
must(pauses===1, "pause() saves the resume place");
must(seeks.length===0, "stop never seeks to zero: "+seeks);
""")

if __name__ == "__main__":
    unittest.main()
