"""Cycle 80: the network work card says how long a download has
left, measured -- "ritmo medido no download" (named queue since
cycle 47).

The progress line already said "Baixando blocos verificados: X/Y ·
P%", but nothing about time. This file proves the interface half,
running the real functions from site/app.js in Node against stubs,
in the pattern of the recent cycle harnesses (the Node program
rides in a temporary FILE, never `node -e` with the whole app --
lesson of cycles 74/78/79):

- samples live in memory only (dlRateSamples), are fed by
  noteDownloadSamples from netStatus.downloads, are capped (12 per
  work, nothing older than 120 s, 64 works) and vanish with the
  download (finished/error/cancelled or gone from the status);
- downloadEtaSeconds returns a number only when the measurement
  earns it: an earlier sample with fewer blocks, at least 10 s of
  measured interval, progress within the last 20 s, and a result
  between 45 s and 6 h -- stalled, source_waiting, cancelling,
  done=0, total=0 and out-of-range paces all stay silent;
- the suffix speaks both languages through STR redeEta + fmtLong,
  and the redeDownloading / redeSourceWaiting wordings themselves
  are byte for byte what they were before this cycle.

Emulation, labelled: Node stubs, no browser, no live backend here.
"""
import re, shutil, subprocess, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order

# The pre-cycle wordings, byte for byte (guard: this cycle appends
# a suffix beside them, it never rewords them).
DOWNLOADING_PT = 'redeDownloading: (d, t) => t > 0 ? "Baixando blocos verificados: " + d + "/" + t + " · " + (d >= t ? 100 : Math.max(0, Math.floor(100 * d / t))) + "%" : "Procurando quem guarda esta obra… pode levar um pouco se ninguém estiver ligado."'
DOWNLOADING_EN = 'redeDownloading: (d, t) => t > 0 ? "Downloading verified blocks: " + d + "/" + t + " · " + (d >= t ? 100 : Math.max(0, Math.floor(100 * d / t))) + "%" : "Looking for whoever holds this work… it can take a while if nobody is on."'
SOURCE_WAITING_PT = 'redeSourceWaiting: (d, t) => "O aparelho que tem esta obra pediu uma pausa curta, para não sobrecarregar a conexão dele — continuo sozinho quando ele liberar, sem você fazer nada." + (t > 0 ? " Blocos verificados: " + d + "/" + t + " · " + (d >= t ? 100 : Math.max(0, Math.floor(100 * d / t))) + "%" + "." : "") + " Você pode cancelar quando quiser."'
SOURCE_WAITING_EN = 'redeSourceWaiting: (d, t) => "The device that has this work asked for a short pause, so its connection is not overloaded — I will carry on by myself when it frees up, with nothing for you to do." + (t > 0 ? " Verified blocks: " + d + "/" + t + " · " + (d >= t ? 100 : Math.max(0, Math.floor(100 * d / t))) + "%" + "." : "") + " You can cancel whenever you like."'


class StaticContract(unittest.TestCase):
    def test_progress_wordings_unchanged_byte_for_byte(self):
        for wording in (DOWNLOADING_PT, DOWNLOADING_EN,
                        SOURCE_WAITING_PT, SOURCE_WAITING_EN):
            self.assertIn(wording, APP)

    def test_eta_key_in_both_languages_exact(self):
        self.assertIn(
            'redeEta: (m) => " · no ritmo de agora, falta cerca de " + m,',
            APP)
        self.assertIn(
            'redeEta: (m) => " · at the current pace, about " + m + " left",',
            APP)

    def test_every_progress_line_carries_the_suffix(self):
        # Definition + the in-place updater + waitingAskCard +
        # netWorkCard: every site that builds the downloading line.
        self.assertEqual(APP.count("downloadEtaSuffix("), 4)
        self.assertEqual(APP.count("d.redeDownloading(dl.done, dl.total)"), 3)
        # renderNetwork feeds the samples from the status it drew.
        self.assertIn("noteDownloadSamples(st.downloads);", APP)


def _fn(name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, APP, re.S)
    assert m, name
    return m.group(0)


@unittest.skipUnless(shutil.which("node"), "node not available")
class MeasuredPace(unittest.TestCase):
    def _run(self, body):
        strings = re.search(
            r'const SITE_URL = "[^"]+";\nconst STR = \{.*?\n\};',
            APP, re.S).group(0)
        strings += ("\n" + re.search(r"const NET_STR = \{.*?\n\};", APP, re.S).group(0)
                    + "\nfor (const l of Object.keys(NET_STR))" " Object.assign(STR[l], NET_STR[l]);")  # cycle 84: rede* words live in net.js (NET_STR), merged in load order
        program = (strings + "\nlet lang = \"pt\";\n"
                   + _fn("fmtLong") + "\n"
                   + "const dlRateSamples = new Map();\n"
                   + _fn("noteDownloadSamples") + "\n"
                   + _fn("downloadEtaSeconds") + "\n"
                   + _fn("downloadEtaSuffix") + r"""
const must = (c, m) => { if (!c) { console.error(m); process.exit(1); } };
/* One standing status, as renderNetwork sees it: every feed updates
   the same downloads map, or each note would forget the others. */
const all = {};
const feed = (id, done, total, t, extra) => {
  const dl = Object.assign({ done: done, total: total }, extra || {});
  all[id] = dl;
  noteDownloadSamples(all, t);
  return dl;
};
""" + body)
        with tempfile.NamedTemporaryFile(
                "w", suffix=".js", encoding="utf-8",
                delete=False) as fh:
            fh.write(program)
            path = fh.name
        try:
            out = subprocess.run(["node", path], capture_output=True,
                                 text=True, timeout=30)
        finally:
            Path(path).unlink(missing_ok=True)
        self.assertEqual(out.returncode, 0, out.stderr + out.stdout)

    def test_stable_pace_speaks_both_languages_with_the_minutes(self):
        self._run(r"""
dlRateSamples.clear();
/* 1 block a second, measured over 20 s: 300 blocks left = 5 min. */
feed("w", 10, 330, 0);
feed("w", 20, 330, 10000);
const dl = feed("w", 30, 330, 20000);
const eta = downloadEtaSeconds("w", dl, 20000);
must(eta === 300, "eta: " + eta);
lang = "pt";
must(downloadEtaSuffix("w", dl, STR[lang], 20000)
     === " · no ritmo de agora, falta cerca de 5 min",
     "PT suffix: " + downloadEtaSuffix("w", dl, STR[lang], 20000));
must(STR[lang].redeDownloading(dl.done, dl.total)
     + downloadEtaSuffix("w", dl, STR[lang], 20000)
     === "Baixando blocos verificados: 30/330 · 9%"
         + " · no ritmo de agora, falta cerca de 5 min", "PT line");
lang = "en";
must(downloadEtaSuffix("w", dl, STR[lang], 20000)
     === " · at the current pace, about 5 min left",
     "EN suffix: " + downloadEtaSuffix("w", dl, STR[lang], 20000));
console.log("ok");
""")

    def test_stalled_download_loses_the_estimate(self):
        self._run(r"""
dlRateSamples.clear();
feed("w", 10, 330, 0);
feed("w", 20, 330, 10000);
feed("w", 30, 330, 20000);
/* The polls keep coming, the blocks do not. */
feed("w", 30, 330, 30000);
const dl = feed("w", 30, 330, 41000);
must(downloadEtaSeconds("w", dl, 41000) === null, "stalled eta");
must(downloadEtaSuffix("w", dl, STR[lang], 41000) === "", "stalled suffix");
console.log("ok");
""")

    def test_source_waiting_and_friends_never_get_a_suffix(self):
        self._run(r"""
dlRateSamples.clear();
feed("w", 10, 330, 0);
feed("w", 20, 330, 10000);
feed("w", 30, 330, 20000);
for (const extra of [{ source_waiting: true }, { cancelling: true },
                     { cancelled: true }, { finished: true },
                     { error: "x" }]) {
  const dl = Object.assign({ done: 30, total: 330 }, extra);
  must(downloadEtaSeconds("w", dl, 20000) === null,
       "eta for " + JSON.stringify(extra));
  must(downloadEtaSuffix("w", dl, STR[lang], 20000) === "",
       "suffix for " + JSON.stringify(extra));
}
console.log("ok");
""")

    def test_no_blocks_or_no_total_no_estimate(self):
        self._run(r"""
dlRateSamples.clear();
feed("w", 0, 330, 0);
feed("w", 0, 330, 20000);
must(downloadEtaSeconds("w", { done: 0, total: 330 }, 20000) === null,
     "done=0");
must(downloadEtaSeconds("w", { done: 5, total: 0 }, 20000) === null,
     "total=0");
must(downloadEtaSeconds("never-seen", { done: 5, total: 9 }, 20000)
     === null, "no samples at all");
console.log("ok");
""")

    def test_out_of_range_paces_stay_silent(self):
        self._run(r"""
dlRateSamples.clear();
/* Too fast: 10 blocks a second, 20 left -- about 2 s, beneath the
   45 s floor where a guess would only flicker. */
feed("fast", 10, 130, 0);
feed("fast", 110, 130, 10000);
must(downloadEtaSeconds("fast", { done: 110, total: 130 }, 10000)
     === null, "eta under 45 s");
/* Too slow: a block every 10 s and a hundred thousand to go --
   days away, past the 6 h ceiling. */
feed("slow", 10, 100010, 0);
feed("slow", 11, 100010, 10000);
must(downloadEtaSeconds("slow", { done: 11, total: 100010 }, 10000)
     === null, "eta over 6 h");
/* Too short an interval: 5 s of pace proves nothing. */
feed("brief", 10, 330, 0);
feed("brief", 20, 330, 5000);
must(downloadEtaSeconds("brief", { done: 20, total: 330 }, 5000)
     === null, "interval under 10 s");
console.log("ok");
""")

    def test_samples_are_capped_pruned_and_forgotten(self):
        self._run(r"""
dlRateSamples.clear();
/* At most 12 samples per work, however chatty the polls are. */
for (let i = 0; i < 20; i++) feed("w", i + 1, 999, i * 1000);
must(dlRateSamples.get("w").length === 12,
     "cap 12: " + dlRateSamples.get("w").length);
/* Nothing older than 120 s rides along. */
dlRateSamples.clear();
feed("w", 1, 999, 0);
feed("w", 2, 999, 200000);
must(dlRateSamples.get("w").length === 1,
     "prune 120 s: " + JSON.stringify(dlRateSamples.get("w")));
must(dlRateSamples.get("w")[0].t === 200000, "the old sample went");
/* Finished, gone from the status: forgotten either way. */
feed("w", 3, 999, 201000);
noteDownloadSamples({ w: { done: 999, total: 999, finished: true } },
                    202000);
must(!dlRateSamples.has("w"), "finished forgotten");
feed("v", 1, 9, 0);
noteDownloadSamples({}, 1000);
must(!dlRateSamples.has("v"), "vanished forgotten");
/* At most 64 works tracked; the oldest is the one dropped. One
   status carrying 70 downloads at once, as a poll would. */
dlRateSamples.clear();
const many = {};
for (let i = 0; i < 70; i++) many["id" + i] = { done: 1, total: 9 };
noteDownloadSamples(many, 0);
must(dlRateSamples.size === 64, "cap 64: " + dlRateSamples.size);
must(!dlRateSamples.has("id0"), "oldest id dropped");
must(dlRateSamples.has("id69"), "newest id kept");
console.log("ok");
""")


if __name__ == "__main__":
    unittest.main()
