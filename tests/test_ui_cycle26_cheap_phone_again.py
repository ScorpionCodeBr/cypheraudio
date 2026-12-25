"""Cycle 26 hidden clients, the cheap phone revisited, in a real browser.

Cycle 23's focus was clicked again in real headless Chromium at
360/320px, 740x360 sideways and desktop, plus its two named lows.
Reproduced live before any fix:

1. The empty player was a full dead console: 193px at 360px wide,
   30% of a 640px phone, fixed over the shelf, five disabled
   controls and a seek bar to nowhere. Now a 74px invitation --
   words, any message (an unknown shared link still says so,
   measured), and the play that really starts the shelf.
2. No search had a way out but holding backspace, while the
   no-results text said "clear the search". Worse, "Bach" under the
   Brazilian chip was a dead end whose text named only half the
   cause: clearing the words still hid Bach. Every field now has a
   44px clear, and the dead end has a door that drops words and
   category together.
3. Opening an author landed on the shelf title, above search and
   chips: the author's name at y=517 on 360x740, behind the player
   starting at y=520, first track wholly under it, focus lost to
   BODY. Now the author is the screen (name y=108, first track
   y=269) and focus lands on the name.
4. Sideways (740x360) the playing player took 202px, 56% of the
   height, 283px/79% with "Mais" open. One row now: 124px/34%,
   182px/51% open, title whole, targets still >=44px.
5. Found verifying the above: a long title in "Continuar ouvindo"
   made the row 582px on a 360px phone and the page scrolled
   sideways (grid track without minmax(0,1fr)).

CI has no browser, so behaviour here runs the real functions in
Node and the geometry checks pin the CSS contract measured above.
"""
import re, shutil, subprocess, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = (ROOT / "site/app.js").read_text(encoding="utf-8")
CSS = (ROOT / "site/style.css").read_text(encoding="utf-8")
HTML = (ROOT / "site/index.html").read_text(encoding="utf-8")
PAGE = (HTML + "\n" + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 86: the page in load order -- the #rede section is net.js's injected template now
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
const must=(c,m)=>{if(!c){console.error(m);process.exit(1);}};
class El{constructor(){this.a={};this.hidden=false;this.disabled=false;
  this.textContent="";this.value="";this.classes=new Set();this.focused=0;
  const s=this.classes;
  this.classList={toggle:(c,on)=>on?s.add(c):s.delete(c),
                  contains:(c)=>s.has(c)};}
 setAttribute(k,v){this.a[k]=v;} getAttribute(k){return this.a[k];}
 focus(o){this.focused++; this.focusOpts=o;}}
const els={}; const $=(id)=>(els[id] ||= new El());
let lang="pt", view={type:"home"}, query="", catFilter="all",
    homeScrollY=null, netPlay=null, current=-1, playerOpen=false;
const STR={pt:{prev:"anterior",next:"próxima",prevChapter:"cap-",
    nextChapter:"cap+",clearSearch:"Limpar a busca"},
  en:{prev:"previous",next:"next",prevChapter:"ch-",nextChapter:"ch+",
    clearSearch:"Clear the search"}};
let renders=0, mores=0;
const renderShelf=()=>{renders++;};
const renderMore=()=>{mores++;};
"""


@NODE
class EmptyPlayerIsSlim(unittest.TestCase):
    def test_empty_class_follows_what_is_chosen(self):
        run(STUBS + fn("renderStepControls") + """
playerOpen=true; renderStepControls();
must($("player").classes.has("is-empty"), "nothing chosen: slim");
must(playerOpen===false, "Mais does not stay open over an empty bar");
must($("seek").disabled && $("prevBtn").disabled, "still honestly off");
current=2; renderStepControls();
must(!$("player").classes.has("is-empty"), "a track: the whole player");
current=-1; netPlay={chapter:0,chapters:2}; renderStepControls();
must(!$("player").classes.has("is-empty"), "a network work too");
netPlay=null; renderStepControls();
must($("player").classes.has("is-empty"), "removed: slim again");
""")

    def test_slim_contract_and_no_flash(self):
        self.assertIn('class="player is-empty" id="player"', HTML)
        for needle in (".player.is-empty{flex-wrap:nowrap",
                       ".player.is-empty .ctl,.player.is-empty .seek-row",
                       ".player.is-empty .player-more{display:none}",
                       ".player.is-empty .play{width:52px;height:52px}"):
            self.assertIn(needle, CSS)
        # The play itself is never hidden: it really starts the shelf.
        self.assertNotIn(".player.is-empty .play{display:none}", CSS)


@NODE
class EverySearchHasAWayOut(unittest.TestCase):
    def fields(self):
        m = re.search(r"const SEARCH_FIELDS = .*?\];", APP, re.S)
        assert m
        return m.group(0)

    def test_clear_appears_with_words_and_hands_focus_back(self):
        run(STUBS + self.fields() + fn("renderSearchClears")
            + fn("clearSearch") + """
renderSearchClears();
must($("shelfSearchClear").hidden, "no words, no cross");
$("shelfSearch").value="bach";
let fired=0;
$("shelfSearch").dispatchEvent=(e)=>{fired++; must(e.type==="input","input");};
renderSearchClears();
must(!$("shelfSearchClear").hidden, "words: the way out is there");
must($("shelfSearchClear").a["aria-label"]==="Limpar a busca", "named");
lang="en"; renderSearchClears();
must($("shelfSearchClear").a["aria-label"]==="Clear the search", "in EN");
lang="pt";
clearSearch("shelfSearch");
must($("shelfSearch").value==="" && fired===1,
     "emptied through the field's own handler");
must($("shelfSearchClear").hidden, "and the cross goes away");
must($("shelfSearch").focused===1, "focus back to the field");
clearSearch("nao-existe");   /* a missing field is not a crash */
""")

    def test_all_three_fields_wired_outside_the_polled_lists(self):
        for input_id, clear_id in (("shelfSearch", "shelfSearchClear"),
                                   ("redeSearch", "redeSearchClear"),
                                   ("transcriptSearch",
                                    "transcriptSearchClear")):
            # Cycle 86: the network field's clear is born with the
            # section net.js injects, so it is read on PAGE (the
            # page in load order); the other two still ride HTML.
            where = PAGE if input_id == "redeSearch" else HTML
            self.assertIn('id="%s"' % clear_id, where)
            self.assertIn('"%s", "%s"' % (input_id, clear_id), APP)
        # The 5-second poll rebuilds #redeObras; the network field and
        # its clear live before it in the panel, so neither focus nor
        # words can be dropped by a refresh.
        self.assertLess(PAGE.index('id="redeSearchClear"'),
                        PAGE.index('id="redeObras"'))
        self.assertIn(".search-clear{position:absolute", CSS)
        self.assertIn("width:44px;height:44px", CSS)
        self.assertIn("::-webkit-search-cancel-button{display:none}", CSS)

    def test_dead_end_door_drops_words_and_category(self):
        run(STUBS + self.fields() + fn("renderSearchClears")
            + fn("showWholeShelf") + """
const chips=["all","classical","brazilian"].map(c=>{
  const e=new El(); e.a["data-cat"]=c;
  if(c==="brazilian") e.classes.add("is-active"); return e;});
const document={querySelectorAll:()=>chips};
const window={history:{state:{voxView:"author"},
  replaceState:(s)=>{window.history.state=s;}}};
query="Bach"; $("shelfSearch").value="Bach"; catFilter="brazilian";
view={type:"author",composer:"X"}; homeScrollY=900;
showWholeShelf();
must(query==="" && $("shelfSearch").value==="", "words gone");
must(catFilter==="all", "the chip that hid Bach gone too");
must(chips[0].classes.has("is-active")
     && !chips[2].classes.has("is-active"), "chips say so");
must(chips[0].a["aria-pressed"]==="true", "and announce it");
must(view.type==="home" && renders===1, "the whole shelf, rendered");
must(window.history.state===null, "no stale author entry");
""")
        self.assertIn("data-whole-shelf", APP)
        self.assertIn('showWholeShelf: "Ver a prateleira inteira"', APP)
        self.assertIn('showWholeShelf: "See the whole shelf"', APP)


@NODE
class AuthorIsTheScreen(unittest.TestCase):
    def test_author_lands_on_the_author_with_focus(self):
        run(STUBS + """
let scrolled=null; const title=new El();
const window={scrollY:900, scrollTo:(o)=>{scrolled=o.top;}};
const document={querySelector:(s)=>s==="[data-author-title]"?title:null};
$("shelf").getBoundingClientRect=()=>({top:330});
$("shelfTitle").getBoundingClientRect=()=>({top:-240});
""" + fn("scrollToShelf") + """
view={type:"author",composer:"Ludwig van Beethoven"};
scrollToShelf();
must(scrolled===900+330-12, "the author, not the title+tools: "+scrolled);
must(title.focused===1 && title.focusOpts.preventScroll,
     "keyboard and screen reader continue at the name");
view={type:"home"}; scrollToShelf();
must(scrolled===900-240-12, "home still lands on the shelf title");
view={type:"author",composer:"X"}; query="bach"; scrollToShelf();
must(scrolled===900-240-12, "searching is not an author landing");
""")
        self.assertIn('tabindex="-1" data-author-title="1"', APP)


class SidewaysAndSidewaysScroll(unittest.TestCase):
    def test_short_screen_one_row_targets_still_a_finger(self):
        short = CSS[CSS.index("@media (max-height:500px){"):]
        self.assertIn("@media (max-height:500px) and (min-width:561px)",
                      short)
        self.assertIn(".player-info{flex:1 1 255px}", short)
        self.assertIn(".player-center{flex:1 1 315px;order:0}", short)
        self.assertIn(".player input[type=range]{height:44px}", short)
        self.assertIn(".player.is-open .player-side{display:flex}", short)
        # Nothing in the short rules shrinks a control under 44px.
        for h in re.findall(r"(?:height|min-height):(\d+)px", short):
            self.assertGreaterEqual(int(h), 44, short)

    def test_continue_row_cannot_widen_the_page(self):
        self.assertIn(".continue-list{grid-template-columns:minmax(0,1fr)}",
                      CSS)
        self.assertIn(".continue-row{min-width:0}", CSS)


if __name__ == "__main__":
    unittest.main()
