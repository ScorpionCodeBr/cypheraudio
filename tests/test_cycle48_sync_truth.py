"""Sync in sight, an honest last round, a poll with a deadline.

Cycle 48 hidden clients, executed against the published tree: the
"last sync" stamp was written even when nobody answered (and erased
the earlier error), at a bare HH:MM that made yesterday look like
today; a round that can run for tens of minutes showed nothing on
screen, while a failed first round claimed "syncing" forever; and
one status fetch that never answered froze that tab's poll for good,
while a transient error accused the install of being incomplete.

The real service runs below (empty round, a real loopback peer that
answers, a round held open); the real interface functions run in
Node (emulation, labelled: no real browser, no live network).
"""
import json
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from tests.test_network import make_service

ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order
NODE = unittest.skipUnless(shutil.which("node"), "node not available")


class BackendTruth(unittest.TestCase):
    def test_empty_round_persists_zero_answers_and_reloads(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            service.config["enabled"] = True
            self.assertIsNone(service.status()["last_sync_peers"])
            self.assertFalse(service.status()["syncing"])
            result = service.sync_now()
            self.assertEqual(result["peers"], 0)
            status = service.status()
            self.assertTrue(status["last_sync_at"])
            self.assertEqual(status["last_sync_peers"], 0)
            again = make_service(data)
            self.assertEqual(again.status()["last_sync_peers"], 0)

    def test_old_state_without_the_field_is_unknown_never_zero(self):
        with tempfile.TemporaryDirectory() as data:
            root = Path(data)
            service = make_service(data)
            state = json.loads((root / "state.json").read_text()) \
                if (root / "state.json").exists() else {}
            state.update({"last_sync_at": 1766000000})
            state.pop("last_sync_peers", None)
            (root / "state.json").write_text(json.dumps(state))
            old = make_service(data)
            self.assertIsNone(old.status()["last_sync_peers"])
            # Mangled values are unknown too, not a count.
            state["last_sync_peers"] = "many"
            (root / "state.json").write_text(json.dumps(state))
            self.assertIsNone(make_service(data).status()["last_sync_peers"])
            del service

    def test_round_in_sight_while_it_runs_and_second_still_running(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            service.config["enabled"] = True
            entered, release = threading.Event(), threading.Event()

            def slow_discovery():
                entered.set()
                release.wait(10)

            with mock.patch.object(service, "_lan_query", slow_discovery):
                thread = threading.Thread(target=service.sync_now)
                thread.start()
                try:
                    self.assertTrue(entered.wait(10))
                    self.assertTrue(service.status()["syncing"])
                    self.assertTrue(service.sync_now()["running"])
                finally:
                    release.set()
                    thread.join(10)
            self.assertFalse(service.status()["syncing"])

    def test_a_peer_that_answers_is_counted(self):
        with tempfile.TemporaryDirectory() as da, \
                tempfile.TemporaryDirectory() as db:
            a, b = make_service(da), make_service(db)
            a.set_enabled(True)
            b.set_enabled(True)
            try:
                b.add_manual_peer(f"http://127.0.0.1:{a.actual_node_port()}")
                # A loaded shared VM can time one loopback round out;
                # the claim is that an answering peer is counted, so
                # ask again, bounded, and count the round that lands.
                result = {"peers": 0}
                for _ in range(4):
                    result = b.sync_now()
                    if result["peers"] >= 1:
                        break
                self.assertGreaterEqual(result["peers"], 1)
                self.assertEqual(b.status()["last_sync_peers"],
                                 result["peers"])
            finally:
                a.set_enabled(False)
                b.set_enabled(False)


def fn(name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, APP, re.S)
    assert m, name
    return m.group(0)


def run(script):
    p = subprocess.run(["node", "-e", script], capture_output=True,
                       text=True, timeout=60, cwd=ROOT)
    assert p.returncode == 0, p.stdout + p.stderr
    return p.stdout


def code():
    strings = re.search(r"const SITE_URL = [^\n]+\n", APP).group(0) \
        + re.search(r"const STR = \{.*?\n\};", APP, re.S).group(0) \
        + "\n" + re.search(r"const NET_STR = \{.*?\n\};", APP,
                           re.S).group(0) \
        + "\nfor (const l of Object.keys(NET_STR))" \
        " Object.assign(STR[l], NET_STR[l]);"
    # cycle 84: rede* words live in net.js (NET_STR), merged in load order
    button = re.search(
        r"  const syncBtn = .*?\n  const last = syncLine\(st\);\n",
        APP, re.S).group(0)
    return strings + """
const must = (c, m) => { if (!c) { console.error(m); process.exit(1); } };
let lang = "pt";
const els = {};
const $ = (id) => els[id] || (els[id] = { textContent: "", hidden: false,
  disabled: false, setAttribute() {} });
function netMsg(t) { $("redeMsg").textContent = t || ""; }
function paintButton(st) { const d = STR[lang];
""" + button + "  return last;\n}\n" + "\n".join(
        fn(n) for n in ("syncWhen", "syncLine"))


@NODE
class InterfaceTruth(unittest.TestCase):
    def test_words_today_yesterday_old_zero_and_never(self):
        out = run(code() + """
const now = Math.floor(Date.now() / 1000);
const day = 86400;
let s = syncLine({ last_sync_at: now, last_sync_peers: 0, syncing: false });
must(s.includes("última rodada às ") && s.includes("nenhum aparelho respondeu"), s);
s = syncLine({ last_sync_at: now - day, last_sync_peers: 2, syncing: false });
must(s.includes("última sincronização ontem às "), s);
s = syncLine({ last_sync_at: now - 7 * day, syncing: false });
must(/última sincronização em \\d/.test(s) && !s.includes("nenhum"), s);
s = syncLine({ last_sync_at: null, syncing: false });
must(s.includes("ainda não sincronizou") && !s.includes("sincronizando…"), s);
s = syncLine({ last_sync_at: null, syncing: true });
must(s.includes("ainda não sincronizou") && s.includes("pode levar minutos"), s);
s = syncLine({ last_sync_at: null });   /* older app: today's words */
must(s === " · sincronizando…", s);
s = syncLine({ last_sync_at: now, last_sync_peers: 1, syncing: true });
must(s.includes("o que já chegou já está na lista"), s);
lang = "en";
s = syncLine({ last_sync_at: now - day, last_sync_peers: 0, syncing: false });
must(s.includes("last round yesterday at ") && s.includes("no device answered"), s);
s = syncLine({ last_sync_at: null, syncing: false });
must(s.includes("has not synced"), s);
console.log("PASS words");
""")
        self.assertIn("PASS words", out)

    def test_button_disabled_only_while_the_round_runs(self):
        out = run(code() + """
paintButton({ enabled: true, syncing: true, last_sync_at: null });
must(els.redeSync.disabled === true
     && els.redeSync.textContent === "Sincronizando…", "running");
paintButton({ enabled: true, syncing: false, last_sync_at: null });
must(els.redeSync.disabled === false
     && els.redeSync.textContent === "Sincronizar agora", "done");
paintButton({ enabled: true, last_sync_at: null });  /* older app */
must(els.redeSync.disabled === false, "old app never disabled");
lang = "en";
paintButton({ enabled: true, syncing: true, last_sync_at: null });
must(els.redeSync.textContent === "Syncing…", "en");
console.log("PASS button");
""")
        self.assertIn("PASS button", out)

    def test_hung_status_frees_the_poll_and_a_hiccup_keeps_the_screen(self):
        # The real deadline stays generous; the harness runs at scale.
        self.assertIn("const NET_STATUS_DEADLINE_MS = 15000;", APP)
        stubs = """
const NET_LOCAL = true, NET_STATUS_DEADLINE_MS = 40;
let netStatus = null, netPlay = null, chapterWaiting = null;
let netRefreshFlight = null, netRefreshAgain = false, netStaleMsg = false;
const syncTranscript = () => {}, syncChapterList = () => {};
const renderNetwork = () => { els.redeStatus.textContent = "TELA BOA"; };
const renderContinue = () => {}, scrollToNetworkAnchor = () => {};
const restorePlace = () => {};  /* cycle 58: the opening place */
let mode = "fail";
const good = { ok: true, json: async () => ({ enabled: true, works: [] }) };
global.fetch = (url, opts) => {
  if (mode === "good") return Promise.resolve(good);
  if (mode === "fail") return Promise.reject(new Error("down"));
  return new Promise((_, reject) => {          /* hung: only abort ends it */
    opts.signal.addEventListener("abort", () => reject(new Error("aborted")));
  });
};
"""
        out = run(code() + stubs + fn("netRefresh") + """
(async () => {
  await netRefresh();                       /* first failure: old words */
  must(els.redeStatus.textContent === STR.pt.redeUnavailable, "first");
  must(els.redeToggle.disabled === true, "first disables");
  mode = "good"; els.redeToggle.disabled = false;
  await netRefresh();
  must(els.redeStatus.textContent === "TELA BOA", "good");
  mode = "fail"; await netRefresh();        /* hiccup after success */
  must(els.redeStatus.textContent === "TELA BOA", "screen kept");
  must(els.redeToggle.disabled === false, "toggle kept");
  must(els.redeMsg.textContent === STR.pt.redeStale, "stale line");
  mode = "hung";
  const t0 = Date.now(); await netRefresh();
  must(Date.now() - t0 < 2000, "deadline freed the flight");
  mode = "good"; await netRefresh();        /* the next poll really runs */
  must(els.redeMsg.textContent === "", "success clears our line");
  mode = "fail"; await netRefresh();
  els.redeMsg.textContent = "erro de sync"; /* somebody else's word */
  mode = "good"; await netRefresh();
  must(els.redeMsg.textContent === "erro de sync", "not ours to erase");
  console.log("PASS poll");
})();
""")
        self.assertIn("PASS poll", out)


if __name__ == "__main__":
    unittest.main()
