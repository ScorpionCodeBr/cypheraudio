"""Hidden clients, cycle 18 lows, closed in cycle 19.

Reproduced on the 1.6.14 tree before the fix, running the real
functions: (1) removing the work being heard returned the player
words to "choose" but left the removed author's initials ("MA") in
the cover, the download link live and the work on the lock screen;
(2) the seek bar was 32px tall, the one control in the bar under a
finger, while the offline player already gives it 48px; (3) almost
every network card wore a "1 chapter" badge -- one chapter is not
chapters, the rule the shelf card, the player and the offline
player already keep; (4) a node's generated shelf name is signed
into its catalog in Portuguese, so an English page showed
"Prateleira VOX abcd1234" bare under the badges, reading as a second
author -- and your own work showed your own key fragment. The empty
player also still called everything a song.

Emulation, labelled: the real functions in Node against small stubs,
CSS read as shipped. No browser was run for this front.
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
    # Cycle 74: the program rides in a temp file, not ``node -e`` --
    # the grown STR dictionary pushed two harnesses past the OS
    # argument limit (131072 bytes) without any behaviour changing.
    import tempfile
    with tempfile.NamedTemporaryFile(
            "w", suffix=".js", delete=False, encoding="utf-8") as fh:
        fh.write(script)
        path = fh.name
    p = subprocess.run(["node", path], capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stdout + p.stderr

STUBS = """
let lang="pt", netPlay=null, netStatus={downloads:{}}, netQuery="",
    current=-1, tracks=[];
const must=(c,m)=>{if(!c){console.error(m);process.exit(1);}};
class El{constructor(){this._h="";this.hidden=false;this.textContent="";this.a={};}
 set innerHTML(v){this._h=v;} get innerHTML(){return this._h;}
 setAttribute(k,v){this.a[k]=v;}}
const els={}; const $=(id)=>(els[id] ||= new El());
const document={createElement:()=>new El()};
const netListenWaiting=new Set();
const netUi=()=>false; /* cycle 81: no net.js in this extraction */
const netCardMsgHtml=()=>"", renderStepControls=()=>{}, syncTranscript=()=>{}, syncChapterList=()=>{},
  updateShareControl=()=>{}, title=(t)=>t.title, performer=()=>"",
  downloadName=()=>"x.ogg";
const lightFile=()=>"", sizedWords=(w)=>w; /* no light version here */
class MediaMetadata{constructor(o){Object.assign(this,o);}}
const lock={metadata:{title:"ghost"},playbackState:"playing"};
Object.defineProperty(globalThis,"navigator",
  {value:{mediaSession:lock},configurable:true});
"""
CODE = lambda *names: STUBS + strings() + "\n".join(fn(n) for n in names)

@NODE
class EmptyPlayerIsEmpty(unittest.TestCase):
    def test_no_ghost_initials_download_or_lock_screen(self):
        run(CODE("esc", "named", "setText", "initials", "curatorName", "mediaSession",
                 "updateMediaMetadata", "updateNow") + """
for (const L of ["pt","en"]) { lang=L;
  netPlay=null; current=-1; tracks=[];
  $("playerInitials").textContent="MA";
  $("downloadNow").hidden=false; $("nowSub").textContent="Maria Alves";
  lock.metadata={title:"Removed work"}; lock.playbackState="playing";
  updateNow();
  must($("playerInitials").textContent==="\\u266a", L+" cover cleared");
  must($("downloadNow").hidden===true, L+" no download of nothing");
  must($("nowSub").textContent==="", L+" no author left");
  must(lock.metadata===null && lock.playbackState==="none",
       L+" lock screen cleared");
  must($("nowTitle").textContent===STR[L].choose, L+" choose words");
  must(!/música|song/i.test(STR[L].choose),
       L+" an audiobook is not a song: "+STR[L].choose);
  /* A real track still fills everything back in. */
  tracks=[{title:"Aula",composer:"Maria Alves",file:"a.ogg"}]; current=0;
  updateNow();
  must($("playerInitials").textContent==="MA", L+" initials return");
  must($("downloadNow").hidden===false, L+" download returns");
  must(lock.metadata && lock.metadata.title==="Aula", L+" lock returns");
}
""")

@NODE
class CardSaysOnlyNews(unittest.TestCase):
    def test_chapters_from_two_and_curator_named_honestly(self):
        run(CODE("esc", "named", "setText", "fmt", "initials", "licenseWord", "curatorName",
                 "fmtBytes", "chaptersOf", "playableOf", "fold", "matchesNetQuery", "netQueryMatches",
                 "splitReasonText", "netMsgText", "chapterRanges", "partialHeldOf", "saneWhen", "firstSeenWhen", "arrivedWords",
                            "downloadIntentOf", "intentTryWhen", "intentLineOf", "netWorkCard") + """
const base={work_id:"a".repeat(64),title:"Aula",author:"Maria Alves",
  license:"CC0",total_size_bytes:2048,trust:"followed",local:true,
  chapter_count:1,transcript_chapters:[],playable_chapters:[0],
  curator_name:"Prateleira VOX abcd1234"};
let html=netWorkCard(base,STR.pt).innerHTML;
must(!/capítulo/.test(html), "one file wears no chapters badge: "+html);
must(html.includes("Curadoria de Prateleira VOX abcd1234"),
     "curation said as curation: "+html);
html=netWorkCard({...base,chapter_count:2},STR.pt).innerHTML;
must(html.includes("2 capítulos"), "two is news");
    html=netWorkCard({...base,chapter_count:6,split_parts:true},STR.pt).innerHTML;
    must(html.includes("6 partes") && !/capítulos/.test(html),
         "a split file says parts: "+html);
html=netWorkCard({...base,trust:"own"},STR.pt).innerHTML;
must(!html.includes("abcd1234") && !html.includes("Curadoria"),
     "your own work shows no key fragment: "+html);
lang="en";
html=netWorkCard(base,STR.en).innerHTML;
must(html.includes("Curated by VOX shelf abcd1234"), "english: "+html);
must(!/Prateleira|capítulo/.test(html), "no Portuguese left");
must(netWorkCard({...base,chapter_count:12},STR.en).innerHTML
       .includes("12 chapters"), "english chapters");
/* Generated shapes only; a chosen name is never reworded. */
must(curatorName("Prateleira VOX local")==="local VOX shelf", "local");
must(curatorName("Curador abcd1234ef56\\u2026")==="Curator abcd1234ef56\\u2026",
     "blocked fallback");
for (const chosen of ["Prateleira Livre","Prateleira VOX da Maria",
                      "Prateleira VOX abcd123","Prateleira VOX ABCD1234",
                      "Curador Maria","Maria Alves",""])
  must(curatorName(chosen)===chosen, "chosen name untouched: "+chosen);
lang="pt";
must(curatorName("Prateleira VOX abcd1234")==="Prateleira VOX abcd1234",
     "portuguese keeps its own words");
/* Search finds the words on the card and the signed ones. */
lang="en";
for (const q of ["vox shelf abcd1234","prateleira vox","aula maria"]) {
  netQuery=q; must(matchesNetQuery(base), "search: "+q);
}
netQuery="nada disso"; must(!matchesNetQuery(base), "and still filters");
/* A curator message rewords on a language switch: state stays raw. */
const msg={key:"redeCuratorBlockedDone",args:["Prateleira VOX abcd1234"]};
must(netMsgText(msg).includes("VOX shelf abcd1234"), "message en");
lang="pt";
must(netMsgText(msg).includes("Prateleira VOX abcd1234"), "message pt");
must(netMsgText({text:"Prateleira VOX abcd1234"})
       ==="Prateleira VOX abcd1234", "backend errors keep their words");
""")

class SeekFitsAFinger(unittest.TestCase):
    def test_site_seek_matches_the_offline_player(self):
        heights = {}
        for name, path, pat in (
                ("site", "site/style.css", r"input\[type=range\]\{([^}]+)\}"),
                ("web", "web/style.css", r'input\[type="range"\]\{([^}]+)\}')):
            css = (ROOT / path).read_text(encoding="utf-8")
            m = re.search(pat, css); self.assertTrue(m, path)
            heights[name] = int(re.search(r"height:(\d+)px", m.group(1)).group(1))
        self.assertGreaterEqual(heights["site"], 44, heights)
        self.assertEqual(heights["site"], heights["web"], heights)
        # The fixed bar is measured, so growing it covers no content.
        self.assertIn("ResizeObserver(syncPlayerSpace)", APP)
        index = (ROOT / "site/index.html").read_text(encoding="utf-8")
        self.assertIn("Escolha o que você quer ouvir", index)

if __name__ == "__main__":
    unittest.main()
