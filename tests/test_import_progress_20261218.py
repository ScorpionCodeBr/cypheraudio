"""Honest waits: bundle import progress and the search phase (cycle 41).

Hidden clients reproduced two mute waits in 1.6.32. A bundle import
was one frozen sentence -- no progress, no cancel -- while checking
64 MiB alone measured 1.0-2.0 s on a loaded VM (a 512 MB bundle,
tens of seconds with writing and materialising), and the add-audio
form beside it already had the honest shape. And a download still
looking for whoever holds the work said "0/0" for as long as the
manifest search took, because the backend only knows a total once
the manifest arrives.

The bar numbers only what the browser knows (bytes sent); the check
is indeterminate because the app exposes no inner phase. Cancelling
is worded by phase from the backend's own behaviour: an interrupted
body is refused and its temporary file deleted, a sent bundle may
still land. Behaviour runs the real functions in Node.
"""
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n" + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, load order
NODE = unittest.skipUnless(shutil.which("node"), "node not available")


def fn(name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, APP, re.S)
    assert m, name
    return m.group(0)


STRINGS = re.search(r'const SITE_URL = "[^"]+";\nconst STR = \{.*?\n\};',
                    APP, re.S).group(0)
STRINGS += ("\n" + re.search(r"const NET_STR = \{.*?\n\};", APP, re.S).group(0)
            + "\nfor (const l of Object.keys(NET_STR))" " Object.assign(STR[l], NET_STR[l]);")  # cycle 84: rede* words live in net.js (NET_STR), merged in load order
CAP = re.search(r"const BUNDLE_FILE_MAX_BYTES = [^;]+;", APP).group(0)

STUBS = """
let lang = "pt";
const must = (c, m) => { if (!c) { console.error(m); process.exit(1); } };
let form = [], refreshed = 0, listens = 0;
const netFormMsg = (f, key, args) => form.push([f, key, args]);
const netFormError = (f, e) => form.push([f, "erro", e.codigo, e.message]);
let netBundleImported = null;
const renderBundleListen = () => { listens += 1; };
const revealImportedNetWork = () => {};
const netRefresh = () => { refreshed += 1; return Promise.resolve(); };
const netFormState = { bundle: { key: "old" } };
const renderNetFormMsgs = () => {};
const els = {};
const $ = (id) => els[id] ||= { disabled: false, value: "x", hidden: true,
  textContent: "", attrs: {},
  setAttribute(k, v) { this.attrs[k] = v; },
  removeAttribute(k) { delete this.attrs[k]; } };
let xhrs = [];
class XMLHttpRequest {
  constructor() { this.upload = {}; this.headers = {}; xhrs.push(this); }
  open(m, path) { this.method = m; this.path = path; }
  setRequestHeader(k, v) { this.headers[k] = v; }
  send(body) { this.body = body; }
  abort() { this.aborted = true; if (this.onabort) this.onabort(); }
  answer(status, data) { this.status = status;
    this.responseText = JSON.stringify(data); this.onload(); }
}
let netBundleImporting = false;
let netBundleState = null;
let netBundleXhr = null;
let netBundleCancelled = null;
const tick = () => new Promise((r) => setTimeout(r, 10));
"""

CODE = STUBS + STRINGS + "\n" + CAP + "\n" + "\n".join(
    fn(n) for n in ("fmtBytes", "bundleRefusal", "cancelBundleImport",
                    "renderNetBundleProgress", "sendBundleFile",
                    "importNetBundle"))


def run(script):
    p = subprocess.run(["node", "-e", CODE + script], capture_output=True,
                       text=True, timeout=60)
    assert p.returncode == 0, p.stdout + p.stderr


@NODE
class SearchPhase(unittest.TestCase):
    def test_zero_total_is_the_true_phase_both_languages(self):
        run("""
must(STR.pt.redeDownloading(0, 0).startsWith("Procurando quem guarda"),
     "pt search phase");
must(STR.en.redeDownloading(0, 0).startsWith("Looking for whoever"),
     "en search phase");
must(!STR.pt.redeDownloading(0, 0).includes("0/0"), "no mute 0/0");
must(STR.pt.redeDownloading(3, 9).includes("3/9"), "blocks once known");
must(STR.en.redeDownloading(0, 9).includes("0/9"), "known total kept");
""")

    def test_both_progress_sites_use_the_one_wording(self):
        # The in-place poll update, the repainted card, and (cycle
        # 55) the waiting ask's own card: one wording, three sites.
        self.assertEqual(APP.count("d.redeDownloading(dl.done, dl.total)"), 3)


@NODE
class ImportProgress(unittest.TestCase):
    def test_real_sent_percent_then_indeterminate_check_then_listen(self):
        run("""
(async () => {
  importNetBundle({ size: 1000 });
  importNetBundle({ size: 1000 });  /* double tap: one request */
  must(xhrs.length === 1 && xhrs[0].path === "/api/rede/importar-pacote"
    && xhrs[0].headers["X-VOX"] === "1"
    && xhrs[0].headers["Content-Type"] === "application/zip", "gate");
  must($("redeBundleFile").disabled && !$("redeBundleProgress").hidden,
       "held, visible");
  must(!("value" in $("redeBundleBar").attrs), "no number before one is known");
  xhrs[0].upload.onprogress({ lengthComputable: true, loaded: 400, total: 1000 });
  must($("redeBundleBar").attrs.value === "40"
    && $("redeBundleProgressText").textContent.includes("40%"), "real percent");
  xhrs[0].upload.onload();
  must(!("value" in $("redeBundleBar").attrs)
    && $("redeBundleProgressText").textContent.includes("conferindo e guardando")
    && !$("redeBundleProgressText").textContent.includes("%"),
    "check is indeterminate, never invented");
  xhrs[0].answer(200, { result: { state: "imported", title: "Aula",
    missing_transcripts: 0, work_id: "a".repeat(64) } });
  await tick();
  must(form.at(-1)[1] === "redeBundleImported"
    && netBundleImported.work_id === "a".repeat(64) && listens === 1,
    "listen now intact");
  must($("redeBundleProgress").hidden && !$("redeBundleFile").disabled
    && $("redeBundleFile").value === "", "form usable again");
})();
""")

    def test_cancel_while_sending_and_stray_events(self):
        run("""
(async () => {
  importNetBundle({ size: 1000 });
  xhrs[0].upload.onprogress({ lengthComputable: true, loaded: 100, total: 1000 });
  cancelBundleImport();
  cancelBundleImport();  /* second tap changes nothing */
  must(xhrs[0].aborted, "aborted for real");
  xhrs[0].upload.onprogress({ lengthComputable: true, loaded: 900, total: 1000 });
  xhrs[0].upload.onload();
  await tick();
  must(form.at(-1)[1] === "redeBundleCancelledSending", "sending word");
  must(STR.pt.redeBundleCancelledSending.includes("descartado")
    && STR.pt.redeBundleCancelledSending.includes("chegado inteiro"),
    "discarded, with the tap-instant exception named");
  must(refreshed === 1 && !$("redeBundleFile").disabled, "list re-read, freed");
})();
""")

    def test_cancel_while_checking_only_stops_the_waiting(self):
        run("""
(async () => {
  importNetBundle({ size: 1000 });
  xhrs[0].upload.onload();
  cancelBundleImport();
  await tick();
  must(form.at(-1)[1] === "redeBundleCancelledChecking", "checking word");
  must(STR.pt.redeBundleCancelledChecking.includes("parou de esperar")
    && STR.pt.redeBundleCancelledChecking.includes("pode terminar")
    && !STR.pt.redeBundleCancelledChecking.includes("não entra"),
    "never promises it did not land");
  must(STR.en.redeBundleCancelledChecking.includes("stopped waiting"),
       "english too");
})();
""")

    def test_coded_refusal_and_network_failure_survive(self):
        run("""
(async () => {
  importNetBundle({ size: 99 });
  xhrs[0].answer(400, { erro: "x", codigo: "bundle_invalid",
                        parametros: [] });
  await tick();
  must(form.at(-1)[1] === "erro" && form.at(-1)[2] === "bundle_invalid",
       "coded refusal preserved");
  importNetBundle({ size: 99 });
  xhrs[1].onerror();
  await tick();
  must(form.at(-1)[1] === "erro"
    && form.at(-1)[3] === STR.pt.redeBundleSendFail, "plain failure word");
  must(!$("redeBundleFile").disabled, "freed after failure");
})();
""")

    def test_page_carries_the_progress_box(self):
        html = ((ROOT / "site/index.html").read_text(encoding="utf-8")
                + "\n" + (ROOT / "site/net.js").read_text(
                    encoding="utf-8"))  # cycle 86: #rede is net.js's injected template, in load order
        for needle in ('id="redeBundleProgress" class="rede-progress" hidden',
                       'id="redeBundleBar"', 'id="redeBundleCancel"',
                       'data-i18n="redeBundleCancel"'):
            self.assertIn(needle, html)
        self.assertIn("renderNetBundleProgress();\n  }\n  renderShelf();", APP)  # cycle 81: the call is behind the netUi() guard now


if __name__ == "__main__":
    unittest.main()
