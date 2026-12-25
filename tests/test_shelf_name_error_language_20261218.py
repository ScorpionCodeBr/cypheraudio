"""The shelf-name refusal speaks the person's language (cycle 34).

Reproduced on the 1.6.25 tree before the fix, running the real
checker: every refusal (not text, over 64 characters, invisible
characters, the automatic shape) was Portuguese words with no code,
and the interface showed those words verbatim even in English.

Contract: the backend keeps sending its Portuguese ``erro`` (an
older interface sees exactly what it saw) and adds a stable
``codigo`` plus numeric ``parametros``; the interface turns a known
code into keyed state, so it speaks PT or EN and a language switch
rewords a refusal already on screen. An unknown code, or an older
local app that sends none, keeps the backend's own words.
"""
import json, re, shutil, subprocess, tempfile, threading, unittest
import urllib.error, urllib.request
from pathlib import Path
from unittest import mock

from cypheraudio.network import NetworkService

ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order


def svc(data):
    return NetworkService(data, node_port=0, lan_port=0,
                          sync_interval=3600, enable_dht=False,
                          enable_upnp=False, enable_lan=False,
                          seed_starter=False)


class Endpoint(unittest.TestCase):
    def test_every_shelf_refusal_carries_a_code_and_the_old_words(self):
        from cypheraudio.winlauncher import make_player_server
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as root:
            Path(root, "index.html").write_text("CypherAudio VOX")
            service = svc(data); service.set_shelf_name("Nome bom")
            server = make_player_server(Path(root), "127.0.0.1", 0,
                                        network_service=service)
            threading.Thread(target=server.serve_forever,
                             daemon=True).start()
            url = (f"http://127.0.0.1:{server.server_address[1]}"
                   "/api/rede/nome-prateleira")

            def refuse(raw):
                req = urllib.request.Request(
                    url, method="POST", data=raw,
                    headers={"Content-Type": "application/json",
                             "X-VOX": "1"})
                with self.assertRaises(urllib.error.HTTPError) as c:
                    urllib.request.urlopen(req, timeout=5)
                self.assertEqual(c.exception.code, 400)
                return json.loads(c.exception.read())

            try:
                cases = [
                    ({}, "shelf_name_not_text", []),
                    ({"nome": 123}, "shelf_name_not_text", []),
                    ({"nome": "x" * 65}, "shelf_name_too_long", [64]),
                    ({"nome": "a\u200bb"}, "shelf_name_invisible", []),
                    ({"nome": "VOX shelf deadbeef"},
                     "shelf_name_generated", []),
                ]
                for payload, code, params in cases:
                    body = refuse(json.dumps(payload).encode())
                    self.assertEqual(body["codigo"], code, payload)
                    self.assertEqual(body["parametros"], params)
                    # The older interface's field, unchanged in kind.
                    self.assertIn("Nada foi mudado", body["erro"])
                    self.assertEqual(service.curator_name(), "Nome bom")
                # A disk that refuses: coded too, old name still stands.
                with mock.patch.object(service, "_save_config",
                                       side_effect=OSError("full")):
                    body = refuse(json.dumps(
                        {"nome": "Outro nome"}).encode())
                self.assertEqual(body["codigo"], "shelf_name_disk")
                self.assertIn("disco", body["erro"])
                self.assertEqual(service.curator_name(), "Nome bom")
                # The shared parser (a paste past the cap lands here).
                body = refuse(b"")
                self.assertEqual(body["codigo"], "invalid_request")
                self.assertEqual(body["erro"], "Pedido inválido.")
                # Valid still valid: 64 emoji, nothing weakened.
                req = urllib.request.Request(
                    url, method="POST",
                    data=json.dumps(
                        {"nome": "\U0001f3a7" * 64}).encode(),
                    headers={"Content-Type": "application/json",
                             "X-VOX": "1"})
                out = json.loads(urllib.request.urlopen(req, timeout=5).read())
                self.assertEqual(len(out["shelf_name"]), 64)
            finally:
                server.shutdown(); server.server_close()


def _fn(name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, APP, re.S)
    assert m, name
    return m.group(0)


@unittest.skipUnless(shutil.which("node"), "node not available")
class Interface(unittest.TestCase):
    def test_codes_speak_both_languages_and_unknowns_keep_words(self):
        strings = re.search(
            r'const SITE_URL = "[^"]+";\nconst STR = \{.*?\n\};',
            APP, re.S).group(0)
        strings += ("\n" + re.search(r"const NET_STR = \{.*?\n\};", APP, re.S).group(0)
                    + "\nfor (const l of Object.keys(NET_STR))" " Object.assign(STR[l], NET_STR[l]);")  # cycle 84: rede* words live in net.js (NET_STR), merged in load order
        keys = re.search(r"const NET_ERROR_KEYS = \{.*?\n\};",
                         APP, re.S).group(0)
        program = strings + "\n" + keys + """
let lang = "en";
const curatorName = (s) => s; const splitReasonText = () => "";
const must = (c, m) => { if (!c) { console.error(m); process.exit(1); } };
""" + _fn("netMsgText") + "\n" + _fn("netErrorState") + "\n" \
            + _fn("netApi") + """
(async () => {
  const en = {
    shelf_name_not_text: "needs to be text",
    shelf_name_too_long: "limit is 64 characters",
    shelf_name_invisible: "invisible or control",
    shelf_name_generated: "automatic name",
    shelf_name_disk: "save the name to disk",
    invalid_request: "Invalid request",
  };
  for (const [code, needle] of Object.entries(en)) {
    const err = new Error("palavras do backend");
    err.codigo = code; err.parametros = [64];
    const state = netErrorState(err);
    must(netMsgText(state).includes(needle), code + " EN: " + netMsgText(state));
    must(!netMsgText(state).includes("Nada foi mudado"), code + " leaked PT");
    lang = "pt"; /* the same state, reworded by the switch */
    must(netMsgText(state).includes("Nada foi mudado")
         || netMsgText(state).includes("tente de novo"), code + " PT");
    lang = "en";
  }
  /* Unknown, absent and prototype codes keep the backend's words. */
  for (const code of ["future_code", undefined, "__proto__", "constructor"]) {
    const err = new Error("palavras do backend"); err.codigo = code;
    must(netMsgText(netErrorState(err)) === "palavras do backend",
         "fallback " + code);
  }
  /* Only numeric parameters ride; a string never reaches the words. */
  const odd = new Error("x"); odd.codigo = "shelf_name_too_long";
  odd.parametros = ["<b>9</b>"];
  must(netMsgText(netErrorState(odd)).includes("64 characters"), "params");
  /* netApi itself carries the code off the wire. */
  globalThis.fetch = async () => ({ ok: false, status: 400,
    json: async () => ({ erro: "palavras", codigo: "shelf_name_disk",
                         parametros: [] }) });
  let caught = null;
  try { await netApi("/api/rede/nome-prateleira", { nome: "x" }); }
  catch (e) { caught = e; }
  must(caught && caught.codigo === "shelf_name_disk", "netApi code");
  must(netMsgText(netErrorState(caught)).includes("disk"), "netApi words");
  console.log("ok");
})();
"""
        out = subprocess.run(["node", "-e", program], capture_output=True,
                             text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr + out.stdout)


if __name__ == "__main__":
    unittest.main()
