"""Hidden clients, cycle 18: the player must not lie about its work.

Reproduced live first (real Chromium at 360px, local app, real
MP3/M4A/AAC works added through the real route): (1) a network work
that ended stayed on screen with nothing behind it, so tapping Play
-- replay, to any person -- silently started the first shelf track;
(2) a work removed while playing kept sounding from the buffer and
pausing it resurrected a resume place for a work no longer here;
(3) on the only/last chapter the next button stayed lit, announced
"next track" and did nothing; the seek bar called an audiobook a
song; (4) AAC, accepted by the backend and named in the manual, was
missing from both file pickers' accept lists.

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

def strings():
    m = re.search(r'const SITE_URL = "[^"]+";\nconst STR = \{.*?\n\};', APP, re.S)
    assert m
    # cycle 84: rede* words live in net.js (NET_STR),
    # merged into STR in load order, as net.js does.
    return (m.group(0) + "\n" + re.search(r"const NET_STR = \{.*?\n\};", APP, re.S).group(0)
            + "\nfor (const l of Object.keys(NET_STR))" " Object.assign(STR[l], NET_STR[l]);")

def run(script):
    p = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stdout + p.stderr

STUBS = """
let lang="pt", netPlay=null, current=-1, tracks=[], pendingStart=null, pendingFraction=null, resumeDismissed=null, unplayedLink=false;
let playbackGeneration=0, audioFormatRefused=null, audioTapNeeded=false;
const must=(c,m)=>{if(!c){console.error(m);process.exit(1);}};
class El{constructor(){this.a={};this.disabled=false;this.textContent="";this.value="";}
 setAttribute(k,v){this.a[k]=v;} getAttribute(k){return this.a[k];}}
const els={}; const $=(id)=>(els[id] ||= new El());
let paused=0, saved=0, forgot=0;
const audio={currentTime:40,duration:125,pause(){paused++;},removeAttribute(){this.src="";}};
const fmt=(s)=>"0:00", syncTranscript=()=>{}, updateNow=()=>{}, setPlayingUI=()=>{};
const clearAudioError=()=>{audioTapNeeded=false; audioFormatRefused=null;};
const netResumeKey=(id)=>"net:"+id, trackKey=(t)=>t.sha256||t.id, saveNetPlace=()=>{saved++;}, forgetResume=()=>{forgot++;};
const RESUME_END_SECONDS=5;
"""

@NODE
class StepButtonsTellTheTruth(unittest.TestCase):
    def test_chapter_labels_and_dead_next_disabled(self):
        run(STUBS + strings() + fn("renderStepControls") + """
for (const L of ["pt","en"]) { lang=L;
  netPlay={chapter:0,chapters:1}; renderStepControls();
  must($("nextBtn").disabled===true, L+" only chapter: next disabled");
  must($("prevBtn").disabled===false, L+" previous restarts, stays live");
  must($("nextBtn").a["aria-label"]===STR[L].nextChapter, L+" chapter, not track");
  must($("prevBtn").a["aria-label"]===STR[L].prevChapter, L+" prev chapter");
  netPlay={chapter:0,chapters:3}; renderStepControls();
  must($("nextBtn").disabled===false, L+" chapters ahead: next live");
  netPlay={chapter:2,chapters:3}; renderStepControls();
  must($("nextBtn").disabled===true, L+" last chapter: next disabled");
  netPlay=null; current=0; renderStepControls();
  must($("nextBtn").disabled===false && $("nextBtn").a["aria-label"]===STR[L].next,
       L+" shelf keeps track labels");
  current=-1; renderStepControls();  /* cycle 23: nothing chosen */
  must($("nextBtn").disabled && $("prevBtn").disabled,
       L+" empty player offers no dead steps");
  must(!/música|track/i.test(STR[L].seek), L+" seek is not a song: "+STR[L].seek);
}
""")

@NODE
class FinishedAndRemoved(unittest.TestCase):
    def test_finished_never_saves_a_resume(self):
        run(STUBS + fn("recordPosition") + """
netPlay={work_id:"w",chapter:0,chapters:1,finished:true};
recordPosition();
must(saved===0 && forgot===0, "finished state writes no resume");
netPlay.finished=false; recordPosition();
must(saved===1, "stepping back in saves again");
""")
    def test_stop_only_the_work_being_played(self):
        run(STUBS + fn("stopNetPlayback") + """
netPlay={work_id:"w",chapter:0,chapters:1}; current=3; audioTapNeeded=true;
stopNetPlayback("other");
must(netPlay && paused===0, "another work does not stop this one");
stopNetPlayback("w");
must(netPlay===null && current===-1 && paused===1, "removed work stops");
must(audioTapNeeded===false, "no stale ready line over an empty player");
must($("curTime").textContent==="0:00" && $("seek").value==="0", "clock cleared");
""")
    def test_wiring(self):
        # Ended keeps the work as a finished state; Play replays it.
        ended = APP[APP.index('audio.addEventListener("ended"'):]
        ended = ended[:ended.index("\n});")]
        self.assertIn("netPlay.finished = true", ended)
        self.assertNotIn("netPlay = null", ended)
        self.assertIn("if (netPlay && netPlay.finished) { playNetChapter(0, 0); return; }", APP)
        # Both remove and block stop playback before forgetting.
        self.assertEqual(APP.count("stopNetPlayback(workId);"), 2)
        self.assertIn("no ghost clock", APP)

class AacIsPickable(unittest.TestCase):
    def test_both_pickers_and_web_advice(self):
        pages = [("site/index.html",
                  (ROOT / "site/index.html").read_text(encoding="utf-8")
                  + "\n" + (ROOT / "site/net.js").read_text(
                      encoding="utf-8")),  # cycle 86: #rede is net.js's injected template, in load order
                 ("web/index.html",
                  (ROOT / "web/index.html").read_text(encoding="utf-8"))]
        for f, t in pages:
            accepts = re.findall(r'accept="([^"]*audio[^"]*)"', t)
            self.assertTrue(accepts, f)
            for a in accepts:
                self.assertIn(".aac", a, f + " " + a)
                self.assertIn(".webm", a, f + " " + a)
        web = (ROOT / "web/app.js").read_text(encoding="utf-8")
        self.assertIn("M4A, AAC ou WebM", web); self.assertIn("M4A, AAC, or WebM", web)
        self.assertIn("cypheraudio-vox-v11", (ROOT / "web/sw.js").read_text())

if __name__ == "__main__":
    unittest.main()
