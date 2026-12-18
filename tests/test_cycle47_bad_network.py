"""A bad network tells the truth, in time (cycle 47, hidden clients).

Executed first against the published tree: the shelf worker held a
hung fetch for the browser's whole patience with the kept page in
hand (8,003 ms for an 8 s hang), a 503 was handed to the person
beside that same copy, and a slow cache write added its whole
2,000 ms to every online answer; offline was invisible on the
shelf; and a stalled track promised "a few seconds" forever while
the sleep timer burned through the silence.

Here the real workers and the real player functions run in Node
(emulation, labelled: no real browser, no weak radio). The shelf
scenario lives in tests/site_pwa_harness.mjs with the other worker
proofs; the offline player's navigation and the player's words run
below.
"""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = (ROOT / "site/app.js").read_text(encoding="utf-8")
NODE = unittest.skipUnless(shutil.which("node"), "node not available")


def run(script):
    p = subprocess.run(["node", "-e", script], capture_output=True,
                       text=True, timeout=60, cwd=ROOT)
    assert p.returncode == 0, p.stdout + p.stderr
    return p.stdout


def fn(name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, APP, re.S)
    assert m, name
    return m.group(0)


def strings():
    """The real words, both languages, taken out of the real file."""
    out = {"pt": {}, "en": {}}
    for key in ("loadingAudio", "audioStalled", "offlineNote",
                "sleepDone"):
        found = re.findall(r'%s: "([^"]*)"' % key, APP)
        assert len(found) == 2, (key, found)
        out["pt"][key], out["en"][key] = found
    return out


STUBS = """
const must = (c, m) => { if (!c) { console.error(m); process.exit(1); } };
const els = { playerLoading: { textContent: "", hidden: true },
              offlineNote: { textContent: "", hidden: true },
              sleepMsg: { textContent: "" } };
const $ = (id) => els[id] || null;
const syncPlayerSpace = () => {};
let lang = "pt", current = 0, netPlay = null;
let IS_LOCAL_PAGE = false;
let navigator = { onLine: true };
const audio = { paused: false, pause() { this.paused = true; } };
let audioLoading = false, audioLoadingTimer = null;
let audioWaiting = false, audioStalled = false, audioStallTimer = null;
let timers = [], nextTimer = 1;
global.setTimeout = (f, ms) => {
  const id = nextTimer++; timers.push({ id, f, ms }); return id; };
global.clearTimeout = (id) => { timers = timers.filter((t) => t.id !== id); };
const fireMs = (ms) => { const due = timers.filter((t) => t.ms === ms);
  timers = timers.filter((t) => t.ms !== ms); due.forEach((t) => t.f()); };
"""


def code():
    return ("const STR = " + json.dumps(strings(), ensure_ascii=False)
            + ";\n" + STUBS + "\n".join(fn(n) for n in (
                "renderPlayerLoading", "setAudioLoading",
                "renderOfflineNote")))


@NODE
class ShelfWorkerDeadline(unittest.TestCase):
    def test_hung_gateway_slow_flash_and_first_visit(self):
        p = subprocess.run(
            ["node", "tests/site_pwa_harness.mjs", "deadline"],
            capture_output=True, text=True, timeout=60, cwd=ROOT)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("PASS deadline", p.stdout)

    def test_the_real_deadline_is_three_seconds_both_workers(self):
        for name in ("site/sw.js", "web/sw.js"):
            self.assertIn("NETWORK_DEADLINE_MS = 3000",
                          (ROOT / name).read_text(encoding="utf-8"), name)


@NODE
class OfflinePlayerNavigation(unittest.TestCase):
    def test_hung_503_404_and_nothing_kept(self):
        run(r"""
const { readFileSync } = require("node:fs");
const vm = require("node:vm");
const must = (c, m) => { if (!c) { console.error(m); process.exit(1); } };
const response = (body, status = 200) => ({ body, status,
  ok: status >= 200 && status < 300, type: "basic",
  clone() { return response(body, status); } });
function worker(kept) {
  const state = { listeners: {}, delay: 0, answer: response("net"),
                  puts: [] };
  const entries = new Map(kept ? [["index.html", response("player")]]
                               : []);
  const sandbox = { URL, Promise, console, setTimeout, clearTimeout,
    caches: { open: async () => ({
                match: async (k) => entries.get(String(k)),
                put: async (k) => { state.puts.push(String(k)); },
                addAll: async () => {} }),
              keys: async () => [], delete: async () => true,
              match: async (k) => entries.get(String(k)) },
    fetch: async () => { if (state.delay) await new Promise(
        (d) => setTimeout(d, state.delay)); return state.answer; } };
  sandbox.self = { location: { origin: "https://vox.example" },
    addEventListener: (n, f) => { state.listeners[n] = f; },
    skipWaiting: () => {}, clients: { claim: () => {} } };
  vm.createContext(sandbox);
  vm.runInContext(readFileSync("web/sw.js", "utf8"), sandbox);
  sandbox.NETWORK_DEADLINE_MS = 40;
  const ask = () => { let answered;
    state.listeners.fetch({ request: { method: "GET", mode: "navigate",
      url: "https://vox.example/web/" },
      respondWith: (p) => { answered = p; }, waitUntil: () => {} });
    return answered; };
  return { state, ask };
}
(async () => {
  const w = worker(true);
  w.state.delay = 250; w.state.answer = response("late");
  let start = Date.now();
  must((await w.ask()).body === "player" && Date.now() - start < 200,
       "hung navigation opens the kept player");
  w.state.delay = 0;
  for (const s of [502, 503, 504]) {
    w.state.answer = response("err", s);
    must((await w.ask()).body === "player", s + " serves the player");
  }
  w.state.answer = response("err", 404);
  must((await w.ask()).status === 404, "404 stays the network's");
  w.state.answer = response("fresh");
  must((await w.ask()).body === "fresh", "in time, the network wins");
  must(w.state.puts.length === 0,
       "a navigation is still never put in the cache");
  const fresh = worker(false);
  fresh.state.delay = 150; fresh.state.answer = response("first");
  start = Date.now();
  must((await fresh.ask()).body === "first" && Date.now() - start >= 100,
       "nothing kept: the first visit waits whole");
})();
""")


@NODE
class OfflineLine(unittest.TestCase):
    def test_only_public_only_false_nothing_disabled(self):
        run(code() + """
renderOfflineNote();
must(els.offlineNote.hidden, "online says nothing");
navigator.onLine = false; renderOfflineNote();
must(!els.offlineNote.hidden
     && els.offlineNote.textContent.includes("sem internet")
     && els.offlineNote.textContent.includes("VOX instalado"),
     "offline is named, with the roads that still play");
must(els.offlineNote.disabled === undefined, "nothing disabled");
lang = "en"; renderOfflineNote();
must(els.offlineNote.textContent.includes("offline"), "English too");
lang = "pt";
navigator.onLine = true; renderOfflineNote();
must(els.offlineNote.hidden && els.offlineNote.textContent === "",
     "back online, the line steps aside");
navigator.onLine = false; IS_LOCAL_PAGE = true; renderOfflineNote();
must(els.offlineNote.hidden, "installed or local: the audio is here");
IS_LOCAL_PAGE = false; navigator.onLine = undefined; renderOfflineNote();
must(els.offlineNote.hidden, "only the proven false side speaks");
""")

    def test_the_line_is_on_the_page_and_listens(self):
        html = (ROOT / "site/index.html").read_text(encoding="utf-8")
        self.assertIn('id="offlineNote"', html)
        self.assertIn('addEventListener("offline", renderOfflineNote)',
                      APP)
        self.assertIn('addEventListener("online", renderOfflineNote)',
                      APP)


@NODE
class StallEscalatesTheTruth(unittest.TestCase):
    def test_short_wait_twelve_seconds_sound_clears(self):
        run(code() + """
setAudioLoading(true);
must(audioWaiting && !audioLoading, "grace first, no flash");
fireMs(350);
must(els.playerLoading.textContent === STR.pt.loadingAudio,
     "a short wait keeps the short words");
must(timers.some((t) => t.ms === 12000), "the twelve seconds are armed");
setAudioLoading(true);  // waiting again must not restart the clock
must(timers.filter((t) => t.ms === 12000).length === 1,
     "one unbroken wait, one clock");
fireMs(12000);
must(els.playerLoading.textContent === STR.pt.audioStalled
     && els.playerLoading.textContent.includes("Seu lugar está guardado"),
     "the truth, the kept place, the remedy");
lang = "en"; renderPlayerLoading();
must(els.playerLoading.textContent === STR.en.audioStalled, "English too");
lang = "pt";
setAudioLoading(false);  // playing / canplay / pause / error
must(!audioWaiting && !audioStalled && els.playerLoading.hidden
     && !timers.length, "sound ends it whole");
setAudioLoading(true); fireMs(350);
must(els.playerLoading.textContent === STR.pt.loadingAudio,
     "a new wait starts honest and short again");
""")

    def test_sleep_never_burns_buffering_silence(self):
        sleep = fn("sleepTick")
        run(code() + """
let sleepRemaining = 900, sleepLastTick = 0, sleepDoneShown = false;
let nowMs = 0;
const performance = { now: () => nowMs };
const disarmSleep = () => { sleepRemaining = null; };
const renderSleep = () => {};
""" + sleep + """
setAudioLoading(true);            // waiting, grace included
nowMs = 600000; sleepTick();
must(sleepRemaining === 900, "ten stalled minutes burn nothing");
fireMs(12000); nowMs = 900000; sleepTick();
must(sleepRemaining === 900, "stalled is frozen too");
setAudioLoading(false);           // sound
nowMs = 960000; sleepTick();
must(sleepRemaining === 840, "listening counts again: " + sleepRemaining);
audio.paused = true; nowMs = 1200000; sleepTick();
must(sleepRemaining === 840, "a hand pause still freezes");
""")

    def test_the_src_is_never_reloaded_by_itself(self):
        body = fn("setAudioLoading")
        self.assertNotIn(".src", body)
        self.assertNotIn("load()", body)


if __name__ == "__main__":
    unittest.main()
