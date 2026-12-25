"""A bad connection's blocks stay visible, continuable, removable.

Cycle 50 hidden clients (synthetic, labelled; no live network):
closing the app erased every trace of a partial download -- the
blocks stayed on disk, the card said "available on the network",
and no door removed them, so abandoned partials could lock the
2 GB shelf for good (H1 visible half + H2). The playable line
spelled 179 numbers, and a download counted blocks with no
percent. Real service and real interface functions run below
(Node emulation, no browser).
"""
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_network import make_service, write_tone

ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order
NODE = unittest.skipUnless(shutil.which("node"), "node not available")


def two_works_same_audio(tmp):
    """Two real works over one audio: every block is shared."""
    source = make_service(Path(tmp) / "a")
    audio = write_tone(Path(tmp) / "tone.wav", seconds=60)
    ids = [source.add_audio(audio, title=t, author="Autora",
                            license_text="Domínio público")
           for t in ("Obra Um", "Obra Dois")]
    return source, ids


def plant(service, source, work_id, chunks=()):
    manifests = service.root / "node" / "manifests"
    store = service.root / "node" / "chunks"
    manifests.mkdir(parents=True, exist_ok=True)
    store.mkdir(parents=True, exist_ok=True)
    shutil.copy(source.root / "node" / "manifests" / f"{work_id}.json",
                manifests / f"{work_id}.json")
    for chunk in chunks:
        shutil.copy(source.root / "node" / "chunks" / chunk,
                    store / chunk)
    # Visible through the kept-works door; the same blocks_held
    # feeds all three card shapes (asserted below).
    service.downloaded_at[work_id] = 1


class PartialCountedOnlyStandingStill(unittest.TestCase):
    def test_exact_xy_none_while_downloading_whole_unchanged(self):
        self.assertEqual(
            (ROOT / "cypheraudio/network.py").read_text(
                encoding="utf-8").count("**blocks_held("), 3)
        with tempfile.TemporaryDirectory() as tmp:
            source, (one, _two) = two_works_same_audio(tmp)
            manifest = source._manifest_of(one)
            wanted = [c for ch in manifest.chapters
                      for c in ch.chunk_hashes]
            self.assertGreaterEqual(len(set(wanted)), 3)
            service = make_service(Path(tmp) / "b")
            plant(service, source, one, wanted[:2])
            row = {w["work_id"]: w
                   for w in service.network_works()}[one]
            self.assertFalse(row["local"])
            self.assertEqual((row["chunks_held"], row["chunks_total"]),
                             (2, len(set(wanted))))
            # While it downloads, no number rides the works list:
            # that list is in the repaint key, and the moving count
            # already lives on the progress line.
            service._downloading.add(one)
            row = {w["work_id"]: w
                   for w in service.network_works()}[one]
            self.assertIsNone(row["chunks_held"])
            self.assertIsNone(row["chunks_total"])
            service._downloading.discard(one)
            plant(service, source, one, wanted)
            row = {w["work_id"]: w
                   for w in service.network_works()}[one]
            self.assertTrue(row["local"])
            self.assertEqual(row["chunks_held"], row["chunks_total"])

    def test_removing_a_partial_frees_unshared_keeps_shared(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, (one, two) = two_works_same_audio(tmp)
            wanted = [c for ch in source._manifest_of(one).chapters
                      for c in ch.chunk_hashes]
            service = make_service(Path(tmp) / "b")
            store = service.root / "node" / "chunks"
            plant(service, source, one, wanted[:2])
            plant(service, source, two)  # references the same blocks
            self.assertTrue(service.remove_work(one))
            for chunk in wanted[:2]:
                self.assertTrue((store / chunk).exists(),
                                "a block another work uses stays")
            self.assertTrue(service.remove_work(two))
            for chunk in wanted[:2]:
                self.assertFalse((store / chunk).exists(),
                                 "unshared partial bytes really leave")


def fn(name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, APP, re.S)
    assert m, name
    return m.group(0)


@NODE
class CardWords(unittest.TestCase):
    def test_ranges_percent_and_partial_both_languages(self):
        strings = re.search(r"const STR = \{.*?\n\};", APP, re.S).group(0) \
            + "\n" + re.search(r"const NET_STR = \{.*?\n\};", APP,
                               re.S).group(0) \
            + "\nfor (const l of Object.keys(NET_STR))" \
            " Object.assign(STR[l], NET_STR[l]);"
        # cycle 84: rede* words live in net.js (NET_STR), merged in load order
        script = ("const SITE_URL='x';\n" + strings + "\n"
                  + fn("chapterRanges") + fn("partialHeldOf") + r"""
const must=(c,m)=>{if(!c){console.error(m);process.exit(1);}};
const pt=STR.pt, en=STR.en;
/* Ranges: the 785-character wall becomes one range; holes and a
   single chapter read exactly as before; six ranges spelled. */
const many=Array.from({length:179},(_,i)=>i+1);
must(chapterRanges(many,pt)==="1 a 179", chapterRanges(many,pt));
must(chapterRanges(many,en)==="1 to 179", chapterRanges(many,en));
must(chapterRanges([1,3],pt)==="1, 3", "holes unchanged");
must(chapterRanges([3],pt)==="3", "single unchanged");
must(chapterRanges([1,2,3,4,5,8,12,13,14,15,16,17,18,19,20],pt)
  ==="1 a 5, 8, 12 a 20", "mixed");
const scattered=Array.from({length:10},(_,i)=>i*2+1);
must(chapterRanges(scattered,pt)==="1, 3, 5, 7, 9, 11, e mais 4",
  chapterRanges(scattered,pt));
must(pt.redePlayableNow("3",1,9,false).includes("o capítulo 3 de 9"),
  "singular kept");
must(pt.redePlayableNow("1 a 179",179,180,false)
  .includes("os capítulos 1 a 179 de 180"), "ranges on the line");
/* Percent: floor, never 100 before whole, no invented estimate. */
must(pt.redeDownloading(37,412).includes("37/412 · 8%"),
  pt.redeDownloading(37,412));
must(pt.redeDownloading(411,412).includes("· 99%"), "never early 100");
must(pt.redeDownloading(412,412).includes("· 100%"), "whole is 100");
must(en.redeDownloading(2,8).includes("2/8 · 25%"), "en percent");
must(!pt.redeDownloading(0,0).includes("%"), "no total, no percent");
must(pt.redeDownloadCancelled(3,9).includes("(3/9 · 33%)"), "cancelled");
must(pt.redeDownloadDeferred(3,9).includes("(3/9 · 33%)"), "deferred");
must(pt.redeSourceWaiting(3,9).includes("3/9 · 33%."), "waiting");
must(!/min|hora|restam/.test(pt.redeDownloading(37,412)), "no fake ETA");
/* Partial: sane numbers only, never whole, never an older app. */
must(JSON.stringify(partialHeldOf(
  {local:false,chunks_held:37,chunks_total:412}))==="[37,412]","partial");
for (const bad of [{local:false},{local:false,chunks_held:null,
    chunks_total:null},{local:true,chunks_held:3,chunks_total:9},
    {local:false,chunks_held:0,chunks_total:9},
    {local:false,chunks_held:9,chunks_total:9},
    {local:false,chunks_held:3.5,chunks_total:9},
    {local:false,chunks_held:3,chunks_total:1e12},
    {local:false,chunks_held:"3",chunks_total:9}])
  must(partialHeldOf(bad)===null, JSON.stringify(bad));
must(pt.redePartialHeld(37,412).includes("37 de 412 blocos (8%)")
  && pt.redePartialHeld(37,412).includes("Você"), "pt partial line");
must(en.redePartialHeld(37,412).includes("37 of 412 blocks (8%)"),
  "en partial line");
must(pt.redeRemovePartialConfirm("Obra",37,412).includes("37 de 412")
  && pt.redeRemovePartialConfirm("Obra",37,412)
       .includes("outra obra usa ficam"), "confirm names the blocks");
console.log("PASS partial words");
""")
        p = subprocess.run(["node", "-"], input=script,
                           capture_output=True, text=True, timeout=60,
                           cwd=ROOT)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        # The card really wires them: line, resume label, remove
        # door, and the handler asks before deleting a partial.
        for needle in ("d.redePartialHeld(partial[0], partial[1])",
                       "partial ? d.redeResumeDownload",
                       "w.local || partial",
                       "redeRemovePartialConfirm(",
                       "chapterRanges(playable.map",
                       "!(dl && (dl.cancelled || dl.deferred))"):
            self.assertIn(needle, APP)


if __name__ == "__main__":
    unittest.main()
