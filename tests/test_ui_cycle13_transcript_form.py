"""Three hidden-client queue items, reproduced on 1.6.9 before the fix.

(1) A transcript passage past the end of the audio clamped to the
last second in silence, as if that were the passage; and the site
clock had no hours (``fmt(7530)`` was ``"125:30"`` while the offline
player already said ``"2:05:30"``). (2) The add-audio form kept the
old file, transcript, title and license after a success, and never
suggested the chosen file's name as the title. (3) The browser
accepted a one-digit WebVTT hour (``1:02:03.000`` -> 3723) that the
app refuses -- discovered only after the whole upload -- plus
crafted fields and jumps past thirty days the app also refuses.

The real functions run in Node against small stubs (emulation,
labelled: no real browser here); the timestamp oracle is the app's
own parser, never the browser code judging itself.
"""

import re
import shutil
import subprocess
import unittest
from pathlib import Path

from cypheraudio.transcript import parse_vtt

ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order
WEB = (ROOT / "web/app.js").read_text(encoding="utf-8")
SINGLE = (ROOT / "packaging/VOX.html").read_text(encoding="utf-8")
NODE = unittest.skipUnless(shutil.which("node"), "node not available")


def fn(source, name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, source, re.S)
    assert m, name
    return m.group(0)


def run_node(script):
    proc = subprocess.run(["node", "-e", script], capture_output=True,
                          text=True, timeout=60)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return proc.stdout


@NODE
class HoursInTheClock(unittest.TestCase):
    def test_hours_once_there_are_hours(self):
        out = run_node(fn(APP, "fmt") + """
const cases = [[0,"0:00"],[65,"1:05"],[3599,"59:59"],[3600,"1:00:00"],
  [3725,"1:02:05"],[7530,"2:05:30"],[86399,"23:59:59"],[-5,"0:00"],
  [NaN,"0:00"],[Infinity,"0:00"]];
for (const [s, want] of cases) {
  if (fmt(s) !== want) { console.error(s, fmt(s), want); process.exit(1); }
}
console.log("ok");""")
        self.assertIn("ok", out)


class BrowserMatchesTheAppGate(unittest.TestCase):
    TOKENS = ["1:02:03.000", "01:02:03.000", "125:30.000", "02:05:30.000",
              "5:30.000", "02:125:30.000", "125:60.000", "9999999:00.000",
              "721:00:00.000", "720:00:00.000", "00:00:05.500"]

    @NODE
    def test_every_token_agrees_with_the_server_parser(self):
        want = {}
        for token in self.TOKENS:
            try:
                cue = parse_vtt(f"WEBVTT\n\n{token} --> {token}\nfala\n")[0]
                want[token] = cue.start
            except ValueError:
                want[token] = None
        # The reproduced divergence itself, pinned: the app refuses
        # the one-digit hour, so the browser must refuse it up front.
        self.assertIsNone(want["1:02:03.000"])
        self.assertEqual(want["01:02:03.000"], 3723.0)
        import json
        run_node(fn(APP, "vttSeconds") + """
const want = %s;
for (const [token, expected] of Object.entries(want)) {
  const got = vttSeconds(token);
  if (got !== expected) {
    console.error(token, got, expected); process.exit(1);
  }
}""" % json.dumps(want))


STUBS = """
let placeUnloaded = false;  /* cycle 58: a loaded player here */
let lang = "pt";
const STR = { pt: { transcriptBeyondEnd: (at, dur) =>
  "alem " + at + " de " + dur } };
const els = {};
const $ = (id) => (els[id] ||= { hidden: true, textContent: "",
  value: "", selectedIndex: 2, files: [], checked: false, disabled: false });
let pendingStart = null, pendingBeyondEnd = null;
const audio = { readyState: 1, duration: 3600, currentTime: 100,
  paused: true, listeners: {},
  addEventListener(e, f) { (this.listeners[e] ||= []).push(f); },
  removeEventListener(e, f) {
    this.listeners[e] = (this.listeners[e] || []).filter((x) => x !== f); },
  play() { this.paused = false; this.plays = (this.plays || 0) + 1;
           return Promise.resolve(); },
  pause() { this.paused = true; } };
const showAudioError = () => {};
let transcriptState, netPlay, switched = null;
const playNetChapter = (ch, at, beyond) => {
  switched = { ch, at, beyond }; netPlay.chapter = ch;
  audio.paused = false; return true; };
const must = (c, m) => { if (!c) { console.error(m); process.exit(1); } };
"""


@NODE
class PassagePastTheEnd(unittest.TestCase):
    def code(self):
        return STUBS + "\n".join(
            fn(APP, n) for n in ("fmt", "seekWhenReady",
                                 "tellCueBeyondEnd", "seekToCue"))

    def test_same_chapter_told_not_clamped(self):
        run_node(self.code() + """
transcriptState = { chapter: 0, error: "", notice: null };
netPlay = { chapter: 0 };
seekToCue({ start: 7530 });
must(audio.currentTime === 100, "moved: " + audio.currentTime);
must(audio.paused && !audio.plays, "sound started for a missing piece");
must(!$("transcriptError").hidden, "notice hidden");
must($("transcriptError").textContent === "alem 2:05:30 de 1:00:00",
     $("transcriptError").textContent);
// Listening already under way is left alone.
audio.paused = false; seekToCue({ start: 7530 });
must(!audio.paused && audio.currentTime === 100, "interrupted listening");
// A real passage still jumps and plays, notice cleared.
seekToCue({ start: 65 });
must(audio.currentTime === 65 && !audio.paused, "real cue broke");
must(transcriptState.notice === null, "stale notice");
// Exactly at the end is past it; a resume without a handler clamps.
audio.paused = true; audio.currentTime = 7; seekToCue({ start: 3600 });
must(audio.currentTime === 7 && audio.paused, "end itself played");
seekWhenReady(99999);
must(audio.currentTime === 3599, "quiet resume clamp lost");
""")

    def test_pending_and_other_chapter(self):
        run_node(self.code() + """
// Duration unknown at the tap: the refusal arrives with metadata,
// and sound this tap started stops again.
transcriptState = { chapter: 0, error: "", notice: null };
netPlay = { chapter: 0 };
audio.readyState = 0; audio.duration = NaN; audio.currentTime = 0;
seekToCue({ start: 7530 });
must(!audio.paused, "pending tap should try");
audio.duration = 3600; audio.readyState = 1;
(audio.listeners.loadedmetadata || []).slice().forEach((f) => f());
must(audio.currentTime === 0 && audio.paused, "pending clamp/kept playing");
must(transcriptState.notice[0] === 7530, "no notice after metadata");
// Another chapter: the handler rides along and stops the new sound.
transcriptState = { chapter: 2, error: "", notice: null };
netPlay = { chapter: 0 }; audio.paused = false;
seekToCue({ start: 7530 });
must(switched && switched.ch === 2 && switched.at === 7530
     && typeof switched.beyond === "function", "handler not carried");
switched.beyond(1800);
must(audio.paused, "chapter start pretended to be the passage");
must($("transcriptError").textContent === "alem 2:05:30 de 30:00",
     $("transcriptError").textContent);
""")

    def test_words_in_both_languages_and_offline_player(self):
        self.assertEqual(APP.count("transcriptBeyondEnd: (at, dur)"), 2)
        self.assertIn("depois do fim deste áudio", APP)
        self.assertIn("past the end of this audio", APP)
        # The notice survives a list re-render (poll/search), via the
        # same textContent element -- never markup from a cue.
        self.assertIn("st.notice ? d.transcriptBeyondEnd", APP)
        # Offline player: same refusal before any clamp, both
        # languages, and the regenerated single file carries it.
        for source in (WEB, SINGLE):
            self.assertEqual(source.count("cueBeyondEnd:"), 2)
            at = source.index("cue.start >= total")
            self.assertLess(at, source.index("setPosition(cue.start", at))
            self.assertIn("depois do fim deste áudio", source)


@NODE
class AddFormBetweenWorks(unittest.TestCase):
    def test_suggestion_typed_words_and_clear(self):
        code = STUBS + 'let addTitleSuggested = "";\n'
        code += re.search(r"const SPLIT_MIN_BYTES.*?const SPLIT_MIN_SECONDS = \d+;", APP, re.S).group(0) + "\n" + "\n".join(
            fn(APP, n) for n in ("titleFromFileName", "suggestAddTitle",
                                 "renderAddSplit", "clearAddForm"))
        run_node(code + """
suggestAddTitle({ name: "Dom_Casmurro__capitulo_1.mp3" });
must($("redeAddTitleInput").value === "Dom Casmurro capitulo 1",
     $("redeAddTitleInput").value);
// Our own suggestion may be replaced by the next file...
suggestAddTitle({ name: "Memorias.Postumas.ogg" });
must($("redeAddTitleInput").value === "Memorias.Postumas", "re-suggest");
// ...words the person typed never are.
$("redeAddTitleInput").value = "Meu título";
suggestAddTitle({ name: "outro.mp3" });
must($("redeAddTitleInput").value === "Meu título", "typed title lost");
must(titleFromFileName("sem-extensao") === "sem-extensao", "bare name");
must(titleFromFileName("x".repeat(600) + ".mp3").length === 500, "cap");
["redeAddFile","redeAddTranscriptFile","redeAddAuthorInput"]
  .forEach((id) => { $(id).value = "velho"; });
$("redeAddLicenseInput").selectedIndex = 1;  // public domain
clearAddForm();
for (const id of ["redeAddFile","redeAddTranscriptFile",
                  "redeAddTitleInput"]) {
  must($(id).value === "", id + " kept the old work");
}
// Cycle 45, hidden clients: author and license stay for the next
// file of the same shelf, and the form now says to check they fit.
must($("redeAddAuthorInput").value === "velho", "author forgotten");
must($("redeAddSplit").checked === true && $("redeAddSplitRow").hidden,
     "next file starts ticked, no box without a file");
must($("redeAddLicenseInput").selectedIndex === 1,
     "license forgotten (cycle 45: kept, with a check note)");
suggestAddTitle({ name: "Novo_audio.wav" });
must($("redeAddTitleInput").value === "Novo audio", "form not reusable");
""")

    def test_only_success_empties_it(self):
        self.assertIn('$("redeAddFile").addEventListener("change"', APP)
        send = APP[APP.index("const send = (body"):]
        send = send[:send.index("if (!transcriptFile)")]
        success, _, rest = send.partition(".catch(")
        self.assertIn("clearAddForm();", success)
        # A refusal or a cancel keeps every choice for the retry.
        self.assertNotIn("clearAddForm", rest)


if __name__ == "__main__":
    unittest.main()
