"""Cycle 23: the split-into-parts backend reaches the person.

The backend can be born in parts (opt-in, dividir=1), but nobody
could ask for it and nobody was told what truly happened. Contract
locked here, running the real strings and functions from site/app.js
in Node (not copies): a file over 16 MiB shows the ticked box with
the price in the same sentence; a transcript replaces it with the
plain word that the work goes in whole; dividir=1 is sent only when
the box is ticked and usable; every backend reason is said truly in
Portuguese and English, whole_by_choice is silence; a split work
says parts, never invented chapters, and a work without the flag
keeps chapters.
"""
import re, shutil, subprocess, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = (ROOT / "site/app.js").read_text(encoding="utf-8")
HTML = (ROOT / "site/index.html").read_text(encoding="utf-8")
CSS = (ROOT / "site/style.css").read_text(encoding="utf-8")
NODE = unittest.skipUnless(shutil.which("node"), "node not available")


def fn(name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, APP, re.S)
    assert m, name
    return m.group(0)


STR = re.search(r"const STR = \{.*?\n\};", APP, re.S).group(0)


@NODE
class SplitUi(unittest.TestCase):
    def run_js(self, body):
        script = """
const must=(c,m)=>{if(!c){console.error(m);process.exit(1);}};
let lang="pt"; const curatorName=(s)=>s; const SITE_URL="https://example.invalid/";
const els={}; const $=(id)=>(els[id] ||= {hidden:false,disabled:false,
  checked:true,files:[]});
""" + STR + "\nconst SPLIT_MIN_BYTES = 16 * 1024 * 1024;\n" + "\n".join(
            fn(n) for n in ("splitReasonText", "netMsgText",
                            "renderAddSplit", "addSplitWanted")) + body
        p = subprocess.run(["node", "-e", script], capture_output=True,
                           text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_box_only_for_heavy_file_and_transcript_says_whole(self):
        self.run_js("""
const big={size:16*1024*1024+1}, edge={size:16*1024*1024};
$("redeAddFile").files=[]; renderAddSplit();
must($("redeAddSplitRow").hidden,"no file, no box");
$("redeAddFile").files=[edge]; renderAddSplit();
must($("redeAddSplitRow").hidden,"exactly 16 MiB is the backend too_small line");
$("redeAddFile").files=[big]; renderAddSplit();
must(!$("redeAddSplitRow").hidden && !$("redeAddSplitLabel").hidden
  && $("redeAddSplitNote").hidden && !$("redeAddSplit").disabled,"heavy: box shown");
$("redeAddTranscriptFile").files=[{size:10}]; renderAddSplit();
must($("redeAddSplitLabel").hidden && !$("redeAddSplitNote").hidden
  && $("redeAddSplit").disabled,"transcript: note instead, box unusable");
must(STR.pt.redeAddSplitTranscript==="Com transcrição, a obra entra inteira por enquanto.","pt note");
must(/whole for now/.test(STR.en.redeAddSplitTranscript),"en note");
must(/recomendado/.test(STR.pt.redeAddSplit)
  && /não o arquivo único original/.test(STR.pt.redeAddSplit)
  && /byte a byte/.test(STR.pt.redeAddSplit),"price in the same sentence, pt");
must(/recommended/.test(STR.en.redeAddSplit)
  && /not the single original file/.test(STR.en.redeAddSplit)
  && /byte for byte/.test(STR.en.redeAddSplit),"price in the same sentence, en");
""")

    def test_dividir_only_when_ticked(self):
        self.run_js("""
const big={size:20*1024*1024}, small={size:1000};
must(addSplitWanted(big,null)===true,"ticked heavy asks");
$("redeAddSplit").checked=false;
must(addSplitWanted(big,null)===false,"unticked never asks");
$("redeAddSplit").checked=true;
must(addSplitWanted(small,null)===false,"light never asks");
must(addSplitWanted(big,{size:1})===false,"transcript never asks");
must(addSplitWanted(null,null)===false,"no file never asks");
$("redeAddSplit").disabled=true;
must(addSplitWanted(big,null)===false,"disabled never asks");
""")
        # The request itself: dividir=1 rides only on that choice.
        self.assertIn('addSplitWanted(file, transcriptFile) ? "&dividir=1" : ""', APP)
        self.assertEqual(APP.count("dividir=1"), 1)
        self.assertIn("data && data.split", APP)

    def test_every_reason_said_truly_pt_en(self):
        self.run_js("""
const cases={
 split:["Dividido em 6 partes: quem baixar começa a ouvir a primeira enquanto o resto chega.",
        "Split into 6 parts: whoever downloads it starts hearing the first while the rest arrives."],
 unsupported_format:["Este formato (Ogg, FLAC, M4A ou WebM) ainda não dá para dividir aqui; entrou inteiro, e quem baixar espera o download todo para ouvir.",
        "This format (Ogg, FLAC, M4A or WebM) cannot be split here yet; it went in whole, and whoever downloads it waits for the full download to listen."],
 unsafe:["Não deu para dividir este arquivo com segurança; entrou inteiro.",
        "This file could not be split safely; it went in whole."],
 too_short:["Curto ou leve demais para valer a divisão; entrou inteiro.",
        "Too short or too light to be worth splitting; it went in whole."],
 transcript_attached:["Com transcrição, a obra entra inteira por enquanto.",
        "With a transcript, the work goes in whole for now."]};
cases.too_small=cases.too_short;
for (const [reason,[pt,en]] of Object.entries(cases)) {
  lang="pt"; must(splitReasonText({requested:true,parts:6,reason})===pt,reason+" pt");
  lang="en"; must(splitReasonText({requested:true,parts:6,reason})===en,reason+" en");
}
lang="pt";
must(splitReasonText({requested:true,parts:1,reason:"whole_by_choice"})==="","choice is silence");
must(splitReasonText({requested:false,parts:6,reason:"split"})==="","unasked is silence");
must(splitReasonText(null)==="" && splitReasonText({requested:true,reason:"?"})==="","unknown never guessed");
const said=netMsgText({key:"redeAddDone",split:{requested:true,parts:3,reason:"split"}});
must(said.startsWith(STR.pt.redeAddDone+" Dividido em 3 partes:"),"beside the success word");
""")

    def test_parts_never_invented_chapters(self):
        self.run_js("""
must(STR.pt.redePartsWord(6)==="6 partes" && STR.en.redePartsWord(6)==="6 parts","parts word");
must(STR.pt.redePart(2,6)==="Parte 2 de 6" && STR.en.redePart(2,6)==="Part 2 of 6","player unit");
must(/a parte 1 de 6/.test(STR.pt.redePlayableNowParts([1],6,true)),"playable parts pt");
must(/part 1 of 6/.test(STR.en.redePlayableNowParts([1],6,true)),"playable parts en");
""")
        # Only the backend flag turns chapters into parts, on the
        # card badge, the playable line, the player and continue.
        for needle in ("w.split_parts ? d.redePartsWord : d.redeChaptersWord",
                       "w.split_parts ? d.redePlayableNowParts : d.redePlayableNow",
                       "netPlay.split_parts ? d.redePart : d.redeChapter",
                       "work.split_parts) ? d.redeResumePart : d.redeResumeChapter",
                       "netPlay.split_parts = !!fresh.split_parts"):
            self.assertIn(needle, APP)

    def test_markup_ticked_hidden_and_phone_sized(self):
        row = re.search(r'<div id="redeAddSplitRow" hidden>.*?</div>',
                        HTML, re.S)
        self.assertTrue(row, "row starts hidden")
        self.assertIn('type="checkbox" id="redeAddSplit" checked', row.group(0))
        self.assertIn('data-i18n="redeAddSplit"', row.group(0))
        self.assertIn('data-i18n="redeAddSplitTranscript"', row.group(0))
        self.assertIn("label.split-check{display:flex", CSS)
        self.assertIn("[hidden]{display:none!important}", CSS)


if __name__ == "__main__":
    unittest.main()
