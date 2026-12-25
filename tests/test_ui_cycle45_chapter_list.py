"""Cycle 45: the long work gets a door to its chapters (real app.js, Node).

Hidden clients, cycle 44, top flaw: the shelf card had tappable
chapters, the forty-chapter work had only previous/next -- one loaded
chapter at a time -- and inert titles in Details. The list now lives
in the player: titles from the details route that already existed
(local manifest only, never a peer dialed unasked), numbers when
there are none, the heard chapter marked, a button only for a chapter
the backend named complete and hash-proven, a plain honest row for
one still travelling, sixty rows drawn in a window around the
listening with true totals, hostile titles through textContent only
and bounded. Synthetic works are labelled synthetic; no live network.
"""

import re
import shutil
import subprocess
import unittest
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
                       text=True, timeout=90)
    assert p.returncode == 0, p.stdout + p.stderr
    return p.stdout


STRINGS = re.search(r'const SITE_URL = "[^"]+";\nconst STR = \{.*?\n\};',
                    APP, re.S).group(0)
FORMATS = re.search(r"const AUDIO_FORMATS = \{.*?\n\};", APP, re.S).group(0)
CONSTS = re.search(r"const CHAPTER_PAGE.*?let chapterListKey = \"\";",
                   APP, re.S).group(0)

BASE = """
const must=(c,m)=>{if(!c){console.error(m);process.exit(1);}};
let lang="pt";
class El{constructor(tag){this.tag=tag||"div";this.children=[];this.attrs={};
  this.listeners={};this.textContent="";this.className="";this.hidden=false;
  this.style={};}
  set innerHTML(v){must(v==="", "markup written: "+v);this.children=[];}
  get innerHTML(){return "";}
  appendChild(c){this.children.push(c);return c;}
  setAttribute(k,v){this.attrs[k]=v;}
  addEventListener(k,f){this.listeners[k]=f;}
  focus(){this.focused=true;}}
const els={}; const $=(id)=>(els[id] ||= new El());
const document={createElement:(t)=>new El(t)};
const audio={canPlayType:(m)=>m.includes("ogg")?"":"maybe"};
let netPlay=null, netStatus=null, played=[], apiCalls=[];
const netDetailsCache={}, netDetailsBusy=new Set();
const netWorkById=(id)=>(netStatus.works||[]).find((w)=>w.work_id===id);
const playNetChapter=(c,at)=>{played.push([c,at]);
  if(netPlay) netPlay.chapter=c; return true;};
const syncPlayerSpace=()=>{};
let apiAnswer=null;
const netApi=(path,payload)=>{apiCalls.push([path,payload]);
  return apiAnswer ? Promise.resolve(apiAnswer)
                   : Promise.reject(new Error("no"));};
const rows=()=>$("chapterList").children.filter(
  (e)=>String(e.className).startsWith("chapter-row"));
const more=()=>$("chapterList").children.filter(
  (e)=>String(e.className).includes("chapter-more"));
""" + STRINGS + FORMATS + CONSTS + "".join(fn(n) for n in (
    "formatEntry", "refusedFormat", "chaptersOf", "playableOf",
    "chapterWindow", "chapterRows", "syncChapterList",
    "fetchChapterTitles", "renderChapterList", "closeChapterList"))


@NODE
class TheDoor(unittest.TestCase):
    def test_titles_current_missing_and_one_tap_home(self):
        run(BASE + """
/* Synthetic forty-chapter work, heard to chapter 12, 13-40 travelling
   except 21, titles already bought by a Details tap. */
netPlay={work_id:"w1",title:"Obra",author:"A",chapters:40,chapter:11,
  playable_chapters:[...Array(12).keys(),20],chapter_formats:[]};
netDetailsCache.w1={chapters:Array.from({length:40},
  (_,i)=>({title:"Nome "+(i+1)}))};
syncChapterList();
must(!$("chapterBtn").hidden && $("chapterBtn").textContent==="Capítulos",
  "the door stands in the player");
chapterListState.open=true; renderChapterList(true);
must(rows().length===40, "all forty, one window: "+rows().length);
must($("chapterSub").textContent.includes("Você está no capítulo 12 de 40"),
  $("chapterSub").textContent);
must(rows()[11].attrs["aria-current"]==="true" && rows()[11].tag==="div"
  && rows()[11].children[2].textContent==="você está aqui",
  "the heard chapter is marked, not a restart trap");
must(rows()[2].tag==="button" && rows()[2].children[1].textContent==="Nome 3",
  "a verified chapter is a named button");
must(rows()[12].tag==="div"
  && rows()[12].children[2].textContent.includes("ainda não está"),
  "a travelling chapter is a plain honest row, no dead button");
must(rows()[20].tag==="button", "the one verified island is tappable");
rows()[2].listeners.click();          /* chapter 12 back to 3, one tap */
must(JSON.stringify(played)==="[[2,0]]", "played "+JSON.stringify(played));
must(rows()[2].attrs["aria-current"]==="true", "and the mark followed");
/* One chapter is not chapters; a shelf track has no list at all. */
netPlay={work_id:"w2",chapters:1,chapter:0}; syncChapterList();
must($("chapterBtn").hidden && $("chapterPanel").hidden, "single hidden");
netPlay=null; syncChapterList();
must($("chapterBtn").hidden, "nothing playing, no door");
""")
        # The tap writes no place of its own (the recoverable-place
        # slice is separate; this must not make it worse).
        self.assertNotIn("saveNetPlace", fn("renderChapterList"))

    def test_numbers_parts_old_app_and_both_languages(self):
        run(BASE + """
/* An older local app: no playable field, no details route. The old
   behaviour stands, by number, and nothing is fetched. */
netStatus={works:[{work_id:"old",local:true}]};
netPlay={work_id:"old",chapters:5,chapter:0,split_parts:true};
syncChapterList(); chapterListState.open=true; syncChapterList();
must(apiCalls.length===0, "an old app is never asked for details");
must($("chapterBtn").textContent==="Partes", "parts are called parts");
must(rows()[1].tag==="button"
  && rows()[1].children[1].textContent==="Parte 2", "true numbers");
lang="en"; syncChapterList(); renderChapterList(true);
must($("chapterBtn").textContent==="Parts"
  && rows()[1].children[1].textContent==="Part 2"
  && $("chapterSub").textContent.includes("You are in part 1 of 5"),
  "english too: "+$("chapterSub").textContent);
""")

    def test_titles_only_from_a_manifest_already_here(self):
        out = run(BASE + """
(async()=>{
netStatus={work_details:true,works:[{work_id:"far",local:false,
  playable_chapters:[]}]};
netPlay={work_id:"far",chapters:9,chapter:0,playable_chapters:[]};
syncChapterList(); chapterListState.open=true; syncChapterList();
must(apiCalls.length===0, "opening the list dials nobody unasked");
netStatus.works=[{work_id:"far",local:false,playable_chapters:[0]}];
netPlay.playable_chapters=[0];
apiAnswer={details:{chapters:[{title:"Um"},{title:"Dois"}]}};
syncChapterList();
await new Promise((r)=>setTimeout(r,10));
must(apiCalls.length===1 && apiCalls[0][0]==="/api/rede/detalhes",
  "the existing route, once");
must(rows()[1].children[1].textContent==="Dois", "titles landed");
syncChapterList(); syncChapterList();
must(apiCalls.length===1, "and the poll never asks again");
console.log("titles ok");
})();
""")
        self.assertIn("titles ok", out)

    def test_hostile_titles_and_the_legal_giant_measured(self):
        out = run(BASE + """
/* Synthetic legal worst cases: 10,000 manifest chapters, all
   playable, 1,024-character hostile titles at the backend cap. */
const evil="<img src=x onerror=alert(1)>"+"x".repeat(1000);
netPlay={work_id:"big",chapters:10000,chapter:9999,
  playable_chapters:[...Array(10000).keys()],
  chapter_formats:Array(10000).fill("mp3")};
netDetailsCache.big={chapters_truncated:true,
  chapters:Array.from({length:200},()=>({title:evil}))};
let t0=performance.now();
syncChapterList(); chapterListState.open=true; renderChapterList(true);
const openMs=performance.now()-t0;
must(rows().length===40, "window at the end, not 10,000 rows: "+rows().length);
must(rows()[39].attrs["aria-current"]==="true", "around the listening");
must(more().length===1 && more()[0].textContent.includes("9961 a 10000 de 10000"),
  "true totals: "+(more()[0]||{}).textContent);
must($("chapterSub").textContent.includes("primeiros 200"),
  "bounded titles said out loud");
t0=performance.now(); more()[0].listeners.click();
const widenMs=performance.now()-t0;
must(rows().length===100, "sixty earlier, no more: "+rows().length);
t0=performance.now(); for(let i=0;i<20;i++) syncChapterList();
const pollMs=(performance.now()-t0)/20;   /* signature-guarded poll */
/* The hostile titles themselves, at the start of the work. */
netPlay.chapter=0; chapterListState.from=0; chapterListState.to=60;
t0=performance.now(); renderChapterList(true);
const evilMs=performance.now()-t0;
must(rows()[1].children[1].textContent.startsWith("<img")
  && rows()[1].children[1].textContent.length===241,
  "textContent only, bounded: "+rows()[1].children[1].textContent.length);
must(rows()[1].title.length===evil.length, "the whole title one hover away");
/* Auto-advance walks out of the window: the list follows. */
netPlay.chapter=5000; syncChapterList();
must(rows().some((r)=>r.attrs["aria-current"]==="true")
  && rows().length<=60, "the mark is never lost");
/* 1,024 chapters, the bundle cap, ordinary titles. */
netPlay={work_id:"b",chapters:1024,chapter:512,
  playable_chapters:[...Array(1024).keys()],chapter_formats:[]};
netDetailsCache.b={chapters:Array.from({length:200},
  (_,i)=>({title:"Capítulo nomeado "+i}))};
chapterListState=null; t0=performance.now();
syncChapterList(); chapterListState.open=true; renderChapterList(true);
const bundleMs=performance.now()-t0;
must(rows().length===60 && more().length===2, "both directions offered");
console.log(JSON.stringify({open10000:+openMs.toFixed(2),
  widen:+widenMs.toFixed(2), poll:+pollMs.toFixed(2),
  hostile60:+evilMs.toFixed(2), open1024:+bundleMs.toFixed(2)}));
must(openMs<1000 && evilMs<1000 && pollMs<250,
  "bounded on a loaded VM: "+[openMs,evilMs,pollMs]);
""")
        print("chapter list ms:", out.strip())

    def test_refused_format_named_and_still_reachable(self):
        run(BASE + """
netPlay={work_id:"f",chapters:3,chapter:0,playable_chapters:[0,1,2],
  chapter_formats:["mp3","ogg-vorbis","mp3"]};
syncChapterList(); chapterListState.open=true; renderChapterList(true);
must(rows()[1].tag==="button"
  && rows()[1].children[2].textContent.includes("não toca este formato"),
  "named before the tap, and the tap still reaches its file");
""")


class Wiring(unittest.TestCase):
    def test_page_css_and_callers(self):
        html = (ROOT / "site/index.html").read_text(encoding="utf-8")
        css = (ROOT / "site/style.css").read_text(encoding="utf-8")
        for bit in ('id="chapterBtn"', 'id="chapterPanel"',
                    'aria-controls="chapterPanel"', 'id="chapterList"'):
            self.assertIn(bit, html)
        self.assertIn(".chapter-words{flex:1 1 0;min-width:0;"
                      "overflow-wrap:anywhere}", css)
        self.assertIn(".chapter-row{flex-wrap:wrap", css)  # 360 px
        # Real browser: a wrapped row shrank to 48px and the next
        # row drew over its words until the rows stopped shrinking.
        self.assertIn(".chapter-row{flex:0 0 auto;", css)
        # The list is a real caller of the one chapter door, and the
        # poll, the language switch and Escape all know the sheet.
        self.assertIn("playNetChapter(row.chapter, 0)", APP)
        self.assertGreaterEqual(APP.count("syncChapterList();"), 4)
        self.assertIn("closeTranscript(); closeChapterList();", APP)
        self.assertIn('"chapterPanel"', fn("syncPlayerSpace"))


if __name__ == "__main__":
    unittest.main()
