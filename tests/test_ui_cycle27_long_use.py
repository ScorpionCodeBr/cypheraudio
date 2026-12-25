"""Cycle 27 hidden clients: long use on a cheap phone, accessibility.

Real headless Chromium at 360px over the real shelf (network section
loopback-only, no backend answering -- labelled), revisiting cycles
23/26 with a rotated focus: hours of use, a wrong clock, keyboard
and screen-reader place-keeping. Reproduced live before any fix:

1. A clock that ran years ahead and was corrected poisoned resume
   forever: 100 future-dated rows, one real save at 2:00, and the
   store kept the 100 junk rows and nothing real.
2. The sleep timer stopped the music and explained nothing visible:
   pause() fires its event after the done word was written, and that
   handler repainted the line empty (only the hidden SR line spoke).
3. Removing the focused "Continuar ouvindo" row dropped focus to
   BODY; the transcript chapter chips rebuilt themselves the same way.
4. Left/right arrows were swallowed with nothing chosen, for a seek
   that did nothing; the offline player also ate Ctrl/Meta/Alt arrows.
5. The playing title had no live region: an automatic next track was
   silence to a screen reader.
6. Code-proven, same visit: the 5s status poll stacked requests on a
   slow server (an older answer could land last) and polled hidden
   hours in a pocket; the offline player's clock repainted the old
   second over a finger dragging the bar.

Sound paths were sound: targets >=44px (one 40px text link), no
sideways scroll, double-tap next landed once and played, seek input
held. CI has no browser, so behaviour runs the real functions in Node.
"""
import re, shutil, subprocess, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order
WEB = (ROOT / "web/app.js").read_text(encoding="utf-8")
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


BASE = """
const must=(c,m)=>{if(!c){console.error(m);process.exit(1);}};
class El{constructor(){this.a={};this.hidden=false;this.disabled=false;
  this.textContent="";this.value="";this.focused=0;}
 setAttribute(k,v){this.a[k]=v;} getAttribute(k){return this.a[k];}
 focus(o){this.focused++;}}
const els={}; const $=(id)=>(els[id] ||= new El());
const fmt=(s)=>Math.floor(s/60)+":"+String(Math.floor(s%60)).padStart(2,"0");
let lang="pt";
let audioWaiting=false, audioStalled=false, audioStallTimer=null; /* cycle 47 */
"""


@NODE
class WrongClockDoesNotPoisonResume(unittest.TestCase):
    def test_future_rows_cannot_evict_a_real_place(self):
        consts = re.search(r'const RESUME_KEY.*?RESUME_MAX_ENTRIES = \d+;',
                           APP, re.S).group(0)
        run(BASE + consts + """
let bag={};
const resumeStorage=()=>({getItem:k=>bag[k]||null,
  setItem:(k,v)=>{bag[k]=v;}});
""" + fn("loadResume") + fn("storeResume") + """
const m={}; for(let i=0;i<100;i++)
  m["junk"+i]={pos:60,dur:600,at:9999999999999};
m.skew={pos:60,dur:600,at:Date.now()+3600000};  /* an hour: a clock */
bag[RESUME_KEY]=JSON.stringify(m);
const map=loadResume(); map.real={pos:120,dur:600,at:Date.now()};
storeResume(map);
const after=JSON.parse(bag[RESUME_KEY]);
must(after.real && after.real.pos===120, "the real place survives");
must(!Object.keys(after).some(k=>k.startsWith("junk")), "junk gone");
must(after.skew, "small clock skew still counts");
""")


@NODE
class SleepTimerSaysWhyItStopped(unittest.TestCase):
    def test_done_word_survives_the_pause_event(self):
        run(BASE + """
const STR={pt:{sleepDone:"pausei",sleepLeft:"pausa em ",
  sleepPaused:s=>"congelado "+s,sleepCancelled:"off",sleepSet:"set "}};
let sleepRemaining=null,sleepLastTick=0,sleepTimerId=0,sleepDoneShown=false;
const window={clearInterval:()=>{},setInterval:()=>1};
const audio={paused:false,pause(){this.paused=true;}};
""" + fn("renderSleep") + fn("disarmSleep") + fn("sleepTick")
            + fn("armSleep") + """
armSleep(5); sleepRemaining=0.1; sleepLastTick=performance.now()-1000;  /* monotonic since cycle 44 */
sleepTick();
must(audio.paused, "stopped");
renderSleep();  /* the async pause handler, the old eraser */
must($("sleepLeft").textContent==="pausei", "why, still visible");
must($("sleepMsg").textContent==="pausei", "and spoken");
audio.paused=false; renderSleep();
must($("sleepLeft").textContent==="", "sound again: history cleared");
""")


@NODE
class FocusIsNotDropped(unittest.TestCase):
    def test_continue_remove_hands_focus_on(self):
        run(BASE + fn("focusAfterContinueRemove") + """
const row=new El();
focusAfterContinueRemove({querySelector:s=>s==="[data-continue]"?row:null});
must(row.focused===1, "next row");
focusAfterContinueRemove({querySelector:()=>null});
must($("shelfSearch").focused===1, "empty list: the search, not BODY");
""")

    def test_chips_and_title_contracts(self):
        self.assertIn('data-transcript-chapter', APP)
        self.assertIn('id="nowTitle" class="now-title" aria-live="polite"',
                      HTML)


@NODE
class ArrowsStayThePages(unittest.TestCase):
    def test_site_arrows_only_seek_what_is_chosen(self):
        m = re.search(r'document\.addEventListener\("keydown", \(e\) => \{\n'
                      r'  /\* A keyboard.*?\n\}\);', APP, re.S)
        self.assertTrue(m)
        run(BASE + """
let netPlay=null,current=-1,skips=[];
const skipBy=d=>skips.push(d);
let handler; const document={activeElement:{tagName:"BODY"},
  addEventListener:(t,f)=>{handler=f;}};
""" + m.group(0) + """
const key=(k,extra={})=>{let prevented=false;
  handler({key:k,code:"",preventDefault:()=>{prevented=true;},...extra});
  return prevented;};
must(!key("ArrowRight") && !skips.length, "nothing chosen: page keeps it");
current=2;
must(key("ArrowRight") && skips[0]===30, "chosen: seek");
must(!key("ArrowRight",{ctrlKey:true}), "ctrl is the browser's");
""")

    def test_offline_modifiers_are_the_browsers(self):
        self.assertIn("if (event.ctrlKey || event.metaKey || event.altKey) return;",
                      WEB)


@NODE
class OneStatusAtATime(unittest.TestCase):
    def test_slow_poll_neither_stacks_nor_loses_the_rerun(self):
        run(BASE + """
const NET_LOCAL=true; let netStatus=null,netPlay=null;
let netRefreshFlight=null,netRefreshAgain=false;
let netStaleMsg=false; const NET_STATUS_DEADLINE_MS=15000; const netMsg=()=>{};
const STR={pt:{redeUnavailable:"sem rede"}};
const syncTranscript=()=>{},renderNetwork=()=>{},renderContinue=()=>{},scrollToNetworkAnchor=()=>{};
const restorePlace=()=>{};  /* cycle 58: the opening place */
let calls=0,release=[];
const fetch=()=>{calls++;return new Promise(r=>release.push(
  ()=>r({ok:true,json:async()=>({works:[],n:calls})})));};
""" + fn("netRefresh") + """
(async()=>{
  const a=netRefresh(), b=netRefresh(), c=netRefresh();
  must(calls===1, "three calls, one request in flight");
  release.shift()(); await new Promise(r=>setTimeout(r,10));
  must(calls===2, "exactly one queued rerun");
  release.shift()(); await Promise.all([a,b,c]);
  must(netStatus.n===2, "every caller resolves on the fresh answer");
})().catch(e=>{console.error(e);process.exit(1);});
""")

    def test_hidden_pocket_owes_no_poll(self):
        self.assertIn('!$("rede").hidden && !document.hidden', APP)
        self.assertIn('if (!document.hidden && !$("rede").hidden) netRefresh();',
                      APP)


@NODE
class DraggingFingerOwnsTheClock(unittest.TestCase):
    def test_offline_timeupdate_does_not_repaint_the_drag(self):
        run("""
const must=(c,m)=>{if(!c){console.error(m);process.exit(1);}};
class El{constructor(){this.a={};this.textContent="";this.value="";
  this.children=[];this.classList={toggle:()=>{}};}
 setAttribute(k,v){this.a[k]=v;} removeAttribute(){}}
const els={}; ["currentTime","totalTime","seekBar","chapterTitle",
  "chapterList"].forEach(id=>els[id]=new El());
const fmt=s=>Math.floor(s/60)+":"+String(Math.floor(s%60)).padStart(2,"0");
const t=k=>k; let state={seeking:true,chapters:[{seconds:600}],
  mediaChapter:0};
const getPosition=()=>30,totalDuration=()=>600,chapterAt=()=>0,
  hasChapters=()=>false,chapterTitle=()=>"",markCurrentCue=()=>{},
  updateMediaMetadata=()=>{},updateMediaPosition=()=>{};
""" + fn("renderProgress", WEB) + """
els.currentTime.textContent="8:00";  /* where the finger points */
renderProgress();
must(els.currentTime.textContent==="8:00", "drag not repainted");
state.seeking=false; renderProgress();
must(els.currentTime.textContent==="0:30", "released: the real clock");
""")


if __name__ == "__main__":
    unittest.main()
