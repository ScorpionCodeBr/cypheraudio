"""Cycle 44 hidden clients, the cheap three (real functions, Node).

1. Offline, the public shelf accused the file: the worker serves the
   page and catalog offline on purpose, the music does not come
   along, and the only word was "invalid or incomplete -- reload".
   A network error (code 2) or navigator.onLine false now speaks of
   the connection, in both languages; installed/file audio is local
   and keeps the old word, as does a format error online.
2. Hostile resume storage (5.14 MB / 60,000 keys on a shared origin,
   1.4-2.4 s per 5 s poll, executed by the hidden clients) had a
   write cap but no read cap and never self-healed while idle. Over
   256 KiB -- far above a hundred legitimate places -- is dropped
   once, unparsed.
3. The sleep timer ran on the wall clock: a clock corrected an hour
   back turned 15 minutes into 4,500 s. It is monotonic now.
"""

import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = (ROOT / "site/app.js").read_text(encoding="utf-8")
NODE = unittest.skipUnless(shutil.which("node"), "node not available")


def fn(name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, APP, re.S)
    assert m, name
    return m.group(0)


def run(script):
    p = subprocess.run(["node", "-e", script], capture_output=True,
                       text=True, timeout=60)
    assert p.returncode == 0, p.stdout + p.stderr
    return p.stdout


BASE = """
const must=(c,m)=>{if(!c){console.error(m);process.exit(1);}};
let lang="pt";
"""
STRINGS = re.search(r'const SITE_URL = "[^"]+";\nconst STR = \{.*?\n\};',
                    APP, re.S).group(0)


@NODE
class OfflineWord(unittest.TestCase):
    def test_connection_is_named_not_the_file(self):
        for local in ("false", "true"):
            run(BASE + STRINGS + f"""
const IS_LOCAL_PAGE = {local};
let netPlay = null;
const audio = {{ error: null }};
Object.defineProperty(globalThis, "navigator",
  {{ value: {{ onLine: true }}, configurable: true }});
""" + fn("audioErrorText") + """
for (const L of ["pt", "en"]) {
  lang = L;
  audio.error = { code: 2 };                    /* network error */
  must(audioErrorText() === (IS_LOCAL_PAGE ? STR[L].audioErrorShelf
                                           : STR[L].audioErrorOffline),
       L + " code 2, local=" + IS_LOCAL_PAGE);
  audio.error = null; navigator.onLine = false;
  must(audioErrorText() === (IS_LOCAL_PAGE ? STR[L].audioErrorShelf
                                           : STR[L].audioErrorOffline),
       L + " onLine false");
  navigator.onLine = true; audio.error = { code: 4 };
  must(audioErrorText() === STR[L].audioErrorShelf,
       L + " a format error online keeps the file word");
  netPlay = { trust: "own" }; audio.error = { code: 2 };
  must(audioErrorText() === STR[L].audioErrorOwn,
       L + " a local work is never called offline");
  netPlay = null;
}
must(STR.pt.audioErrorOffline.includes("você")
  && STR.pt.audioErrorOffline.includes("não está inválido"),
  "portuguese, and the file is cleared by name");
must(STR.en.audioErrorOffline.includes("not invalid"), "english too");
""")


@NODE
class ResumeReadCap(unittest.TestCase):
    def test_hostile_storage_is_dropped_once_unparsed(self):
        consts = re.search(r'const RESUME_KEY.*?RESUME_MAX_ENTRIES = \d+;',
                           APP, re.S).group(0)
        out = run(BASE + consts + """
let bag = {};
const resumeStorage = () => ({ getItem: (k) => bag[k] || null,
  setItem: (k, v) => { bag[k] = v; } });
""" + fn("loadResume") + fn("storeResume") + """
const m = {};
for (let i = 0; i < 60000; i++)
  m["junk" + i] = { pos: 60, dur: 600, at: Date.now() };
bag[RESUME_KEY] = JSON.stringify(m);
must(bag[RESUME_KEY].length > 3000000, "hostile size: "
  + bag[RESUME_KEY].length);
const t0 = performance.now();
const got = loadResume();
const ms = performance.now() - t0;
must(Object.keys(got).length === 0, "nothing hostile kept");
must(bag[RESUME_KEY] === "{}", "self-healed once, not parsed forever");
must(ms < 500, "and fast: " + ms + " ms");
/* A hundred legitimate places, titles and all, stay well under. */
const real = {};
for (let i = 0; i < 100; i++)
  real["net:" + String(i).padStart(64, "0")] = { pos: 120, dur: 600,
    at: Date.now() - i, chapter: 3, chapters: 40,
    title: "T".repeat(300), author: "A".repeat(300) };
bag[RESUME_KEY] = JSON.stringify(real);
must(bag[RESUME_KEY].length < 262144,
  "legitimate worst case under the cap: " + bag[RESUME_KEY].length);
must(Object.keys(loadResume()).length === 100, "all places read back");
console.log("hostile ms " + ms.toFixed(2));
""")
        self.assertIn("hostile ms", out)


@NODE
class MonotonicSleep(unittest.TestCase):
    def test_a_corrected_clock_cannot_stretch_the_timer(self):
        run(BASE + """
const STR = { pt: { sleepDone: "pausei", sleepLeft: "pausa em ",
  sleepPaused: (s) => "congelado " + s, sleepCancelled: "off",
  sleepSet: "set " } };
const fmt = (s) => Math.floor(s / 60) + ":"
  + String(Math.floor(s % 60)).padStart(2, "0");
const els = {}; const $ = (id) => (els[id] ||= { textContent: "", value: "" });
let sleepRemaining = null, sleepLastTick = 0, sleepTimerId = 0,
    sleepDoneShown = false;
const window = { clearInterval: () => {}, setInterval: () => 1 };
const audio = { paused: false, pause() { this.paused = true; } };
let audioWaiting=false, audioStalled=false, audioStallTimer=null; /* cycle 47 */
""" + fn("renderSleep") + fn("disarmSleep") + fn("sleepTick")
            + fn("armSleep") + """
armSleep(15);
must(sleepRemaining === 900, "fifteen minutes");
/* The wall clock jumps an hour back; monotonic time moves 1 s. */
const realNow = Date.now;
Date.now = () => realNow() - 3600000;
sleepLastTick = performance.now() - 1000;
sleepTick();
must(sleepRemaining > 898 && sleepRemaining < 900,
  "one second gone, not minus an hour: " + sleepRemaining);
Date.now = () => realNow() + 3600000;
sleepLastTick = performance.now() - 1000;
sleepTick();
must(sleepRemaining > 897 && !audio.paused,
  "and an hour forward does not pause the music: " + sleepRemaining);
""")
        self.assertNotIn("Date.now()", fn("sleepTick"))
        self.assertNotIn("Date.now()", fn("armSleep"))


if __name__ == "__main__":
    unittest.main()
