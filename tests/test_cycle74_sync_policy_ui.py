"""Cycle 74: the person chooses the sync policy on screen (front B).

The backend (front A) exposes ``sync_policy`` in the network status
and accepts ``POST /api/rede/politica-sync`` with ``{"politica": ...}``;
refusals arrive as stable codes (sync_policy_not_object,
sync_policy_language, sync_policy_limit, sync_policy_order,
sync_policy_disk). This file proves the interface half only, running
the real functions from site/app.js in Node against stubs, in the
pattern of the shelf-name harnesses:

- saving builds the exact body (languages trimmed/lowercased without
  duplicates, empty sizes become null, MB becomes bytes);
- MB on screen is the app's own MB: fmtBytes divides by 1024, so the
  form converts with 1024*1024 (MiB labelled "MB", as everywhere);
- the response fills the form back with what the backend kept;
- a coded refusal speaks beside the form, in the person's language,
  and a language switch rewords it; an unknown code keeps the
  backend's own words;
- an older backend (no sync_policy in the status) hides the form;
- typing during the 5-second poll is never overwritten;
- an invalid size is refused locally and nothing is sent.

Emulation, labelled: Node stubs, no browser, no live backend here --
front A's endpoint tests own the wire itself.
"""
import re, shutil, subprocess, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order
HTML = (ROOT / "site/index.html").read_text(encoding="utf-8")
PAGE = (HTML + "\n" + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 86: the page in load order -- the #rede section is net.js's injected template now, so section assertions read index + net.js

KEYS = ("redeSyncPolTitle", "redeSyncPolText", "redeSyncPolLangLabel",
        "redeSyncPolMaxWorkLabel", "redeSyncPolMaxTotalLabel",
        "redeSyncPolOrderLabel", "redeSyncPolOrderSmallest",
        "redeSyncPolOrderFewest", "redeSyncPolOrderId", "redeSyncPolBtn",
        "redeSyncPolDone", "redeSyncPolErrInvalid",
        "redeSyncPolErrNotObject", "redeSyncPolErrLanguage",
        "redeSyncPolErrLimit", "redeSyncPolErrOrder",
        "redeSyncPolErrDisk")
CODES = ("sync_policy_not_object", "sync_policy_language",
         "sync_policy_limit", "sync_policy_order", "sync_policy_disk")


class StaticContract(unittest.TestCase):
    def test_form_lives_beside_the_shelf_name_form(self):
        shelf = PAGE.index('id="redeShelfBox"')
        pol = PAGE.index('id="redeSyncPolBox"')
        self.assertGreater(pol, shelf)
        for token in ('id="redeSyncPolLangInput"',
                      'id="redeSyncPolMaxWorkInput"',
                      'id="redeSyncPolMaxTotalInput"',
                      'id="redeSyncPolOrderInput"',
                      'id="redeSyncPolBtn"', 'id="redeSyncPolMsg"',
                      'value="smallest_first"', 'value="fewest_chapters"',
                      'value="work_id"'):
            self.assertIn(token, PAGE)
        # The honest sentence rides the markup in Portuguese; the
        # dictionary rewords it (checked below in both languages).
        self.assertIn("download automático", PAGE)
        self.assertIn("pede pelo nome baixa sempre", PAGE)
        self.assertIn("neste aparelho", PAGE)

    def test_every_new_word_exists_in_both_languages(self):
        for key in KEYS:
            # PT dictionary, EN dictionary, and a use (data-i18n in
            # the markup or a netFormMsg/netErrorState key in code).
            self.assertGreaterEqual(APP.count(key), 2, key)
        for key in ("redeSyncPolTitle", "redeSyncPolText",
                    "redeSyncPolLangLabel", "redeSyncPolMaxWorkLabel",
                    "redeSyncPolMaxTotalLabel", "redeSyncPolOrderLabel",
                    "redeSyncPolOrderSmallest", "redeSyncPolOrderFewest",
                    "redeSyncPolOrderId", "redeSyncPolBtn"):
            self.assertIn('data-i18n="%s"' % key, PAGE, key)

    def test_honest_sentence_in_both_languages(self):
        self.assertIn("só para o download automático", APP)
        self.assertIn("pede pelo nome baixa sempre", APP)
        self.assertIn("only to the automatic downloading", APP)
        self.assertIn("ask for by name always downloads", APP)
        self.assertIn("on this device only", APP)

    def test_error_codes_map_to_words(self):
        keys = re.search(r"const NET_ERROR_KEYS = \{.*?\n\};", APP, re.S)
        self.assertIsNotNone(keys)
        for code in CODES:
            self.assertIn(code + ":", keys.group(0), code)

    def test_fixed_wire_contract(self):
        self.assertIn('"/api/rede/politica-sync"', APP)
        self.assertIn("{ politica: policy }", APP)
        self.assertIn('"sync_policy" in st', APP)


def _fn(name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, APP, re.S)
    assert m, name
    return m.group(0)


@unittest.skipUnless(shutil.which("node"), "node not available")
class Interface(unittest.TestCase):
    def test_policy_form_end_to_end(self):
        strings = re.search(
            r'const SITE_URL = "[^"]+";\nconst STR = \{.*?\n\};',
            APP, re.S).group(0)
        strings += ("\n" + re.search(r"const NET_STR = \{.*?\n\};", APP, re.S).group(0)
                    + "\nfor (const l of Object.keys(NET_STR))" " Object.assign(STR[l], NET_STR[l]);")  # cycle 84: rede* words live in net.js (NET_STR), merged in load order
        form_msgs = re.search(r"const NET_FORM_MSGS = \{.*?\};",
                              APP, re.S).group(0)
        err_keys = re.search(r"const NET_ERROR_KEYS = \{.*?\n\};",
                             APP, re.S).group(0)
        pol_consts = re.search(
            r"let netSyncPolDirty = false;.*?SYNC_POL_ORDERS = \[[^\]]*\];",
            APP, re.S).group(0)
        program = strings + "\n" + form_msgs + "\n" + err_keys + r"""
let lang = "pt";
const must = (c, m) => { if (!c) { console.error(m); process.exit(1); } };
class El { constructor() { this.hidden = false; this.disabled = false;
  this.textContent = ""; this.value = ""; this.a = {}; }
  setAttribute(k, v) { this.a[k] = v; } getAttribute(k) { return this.a[k]; } }
const els = {}; const $ = (id) => (els[id] ||= new El());
const curatorName = (s) => s; const splitReasonText = () => "";
const renderBundleListen = () => {};
const netFormState = {};
let netRefreshCalls = 0;
const netRefresh = async () => { netRefreshCalls += 1; };
let fetchCalls = [];
let fetchReply = null;
globalThis.fetch = async (path, opts) => {
  fetchCalls.push({ path, body: JSON.parse(opts.body) });
  return fetchReply;
};
const okReply = (data) => ({ ok: true, status: 200,
  json: async () => data });
""" + pol_consts + "\n" + "\n".join(_fn(n) for n in (
            "fmtBytes", "syncPolBytesToMbText", "syncPolMbFieldToBytes",
            "syncPolLanguagesFromText", "fillSyncPolicyForm",
            "renderSyncPolicyForm", "buildSyncPolicyFromForm",
            "saveSyncPolicy", "netMsgText", "renderNetFormMsgs",
            "netFormMsg", "netErrorState", "netFormError",
            "netApi")) + r"""
(async () => {
  /* fmtBytes is the app's own ruler: 1024-based, labelled MB. The
     form must convert with the same divisor or it would lie. */
  must(fmtBytes(50 * 1024 * 1024).includes("50"), "fmtBytes ruler");
  must(syncPolBytesToMbText(50 * 1024 * 1024) === "50", "exact MB");
  must(syncPolBytesToMbText(2621440) === "2.5", "one decimal");
  must(syncPolBytesToMbText(null) === "", "null is empty");
  must(syncPolBytesToMbText(0) === "0", "zero stays zero");

  /* An older backend hides the form, like the shelf name's. */
  renderSyncPolicyForm({ shelf_name: "x" });
  must($("redeSyncPolBox").hidden === true, "old backend hides");

  /* Status fills the fields. */
  renderSyncPolicyForm({ sync_policy: { languages: ["pt", "en"],
    max_work_bytes: 52428800, max_total_bytes: null,
    order: "fewest_chapters" } });
  must($("redeSyncPolBox").hidden === false, "shown");
  must($("redeSyncPolLangInput").value === "pt, en", "langs filled");
  must($("redeSyncPolMaxWorkInput").value === "50", "work filled");
  must($("redeSyncPolMaxTotalInput").value === "", "null stays empty");
  must($("redeSyncPolOrderInput").value === "fewest_chapters", "order");

  /* Typing survives the 5-second poll. */
  netSyncPolDirty = true;
  $("redeSyncPolLangInput").value = "digitando";
  $("redeSyncPolMaxWorkInput").value = "7";
  renderSyncPolicyForm({ sync_policy: { languages: ["pt"],
    max_work_bytes: 1048576, max_total_bytes: 1048576,
    order: "work_id" } });
  must($("redeSyncPolLangInput").value === "digitando", "poll keeps typing");
  must($("redeSyncPolMaxWorkInput").value === "7", "poll keeps size");
  netSyncPolDirty = false;

  /* Saving builds the exact body: languages normalized, MB->bytes
     with the app's divisor, empty -> null. */
  $("redeSyncPolLangInput").value = " PT, pt-BR ,pt , EN ";
  $("redeSyncPolMaxWorkInput").value = "50";
  $("redeSyncPolMaxTotalInput").value = "";
  $("redeSyncPolOrderInput").value = "fewest_chapters";
  fetchReply = okReply({ ok: true, sync_policy: {
    languages: ["pt"], max_work_bytes: 1048576,
    max_total_bytes: 2621440, order: "work_id" },
    status: {} });
  const saved = await saveSyncPolicy();
  must(saved === true, "saved");
  must(fetchCalls.length === 1, "one call");
  must(fetchCalls[0].path === "/api/rede/politica-sync", "endpoint");
  const sent = fetchCalls[0].body.politica;
  must(JSON.stringify(sent.languages) === '["pt","pt-br","en"]',
       "languages normalized: " + JSON.stringify(sent.languages));
  must(sent.max_work_bytes === 52428800, "MB to bytes");
  must(sent.max_total_bytes === null, "empty is null");
  must(sent.order === "fewest_chapters", "order sent");
  /* The response fills back what the backend kept. */
  must($("redeSyncPolLangInput").value === "pt", "refilled langs");
  must($("redeSyncPolMaxWorkInput").value === "1", "refilled work");
  must($("redeSyncPolMaxTotalInput").value === "2.5", "refilled total");
  must($("redeSyncPolOrderInput").value === "work_id", "refilled order");
  must($("redeSyncPolMsg").textContent.includes("neste aparelho"),
       "done word beside the form");
  must(netRefreshCalls >= 1, "status refreshed after save");

  /* A coded refusal speaks the person's language beside the form,
     and the language switch rewords the same state. */
  fetchReply = { ok: false, status: 400, json: async () => ({
    erro: "palavras do backend", codigo: "sync_policy_limit",
    parametros: [] }) };
  const refused = await saveSyncPolicy();
  must(refused === false, "refused");
  must($("redeSyncPolMsg").textContent.includes("limites"),
       "PT refusal: " + $("redeSyncPolMsg").textContent);
  lang = "en"; renderNetFormMsgs();
  must($("redeSyncPolMsg").textContent.includes("limits is not a valid"),
       "EN refusal: " + $("redeSyncPolMsg").textContent);
  lang = "pt"; renderNetFormMsgs();

  /* Every new code has words; an unknown code keeps the server's. */
  for (const code of ["sync_policy_not_object", "sync_policy_language",
                      "sync_policy_limit", "sync_policy_order",
                      "sync_policy_disk"]) {
    const err = new Error("palavras do backend"); err.codigo = code;
    must(netMsgText(netErrorState(err)) !== "palavras do backend",
         "coded " + code);
  }
  const unknown = new Error("palavras do backend");
  unknown.codigo = "future_code";
  must(netMsgText(netErrorState(unknown)) === "palavras do backend",
       "unknown code keeps server words");

  /* Invalid sizes are refused locally: nothing is sent. */
  const before = fetchCalls.length;
  for (const bad of ["abc", "-5", "1e5", "999999999999999999999999"]) {
    $("redeSyncPolMaxWorkInput").value = bad;
    must(await saveSyncPolicy() === false, "invalid " + bad);
    must($("redeSyncPolMsg").textContent.includes("Confira os tamanhos"),
         "local refusal beside the form");
  }
  must(fetchCalls.length === before, "nothing sent for invalid sizes");
  console.log("ok");
})().catch((e) => { console.error(e); process.exit(1); });
"""
        # Cycle 79: the program rides in a temp file, not ``node -e``
        # -- the grown STR dictionary pushed this harness past the OS
        # argument limit (131072 bytes; measured 133040) without any
        # behaviour changing. Same fix as cycles 74/78.
        with tempfile.NamedTemporaryFile(
                "w", suffix=".js", delete=False, encoding="utf-8") as fh:
            fh.write(program)
            program_path = fh.name
        out = subprocess.run(["node", program_path], capture_output=True,
                             text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr + out.stdout)


if __name__ == "__main__":
    unittest.main()
