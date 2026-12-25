"""Cycle 79 (front B): the next batch of backend refusal codes
speaks the person's language in the interface.

Front A is adding stable codes to the refusals that until now only
rode along as Portuguese words (the shelf reserve, the download
endings with no source / failure / disk / already-running, the
address and meeting-point forms, the work-state refusals, the size
mismatches and the busy node port). This file proves the interface
half only, running the real functions from site/app.js in Node
against stubs, in the pattern of the cycle-78 harness:

- every new code is registered in NET_ERROR_KEYS under exactly the
  agreed key name;
- every new key exists in both dictionaries (PT and EN);
- form codes go through netErrorState/netMsgText and speak the
  exact backend Portuguese while lang=pt and the exact English
  while lang=en, and switching the language rewords the same state;
- download codes (download_*) go through netDownloadErrorText with
  empty params and speak both languages;
- node_port_busy is a function of its numeric parameter: the port
  number shows in both languages;
- an unknown code still keeps the backend's own words.

Emulation, labelled: Node stubs, no browser, no live backend here --
front A's backend tests own the codes on the wire itself.
"""
import json, re, shutil, subprocess, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order

FORM_CASES = {
  "reserve_no_space": {
    "key": "redeErrReserveNoSpace",
    "pt": "Não há espaço reservado para esta obra na prateleira da rede (o limite é de 2 GB). Remova obras baixadas que você não quer guardar e tente de novo.",
    "en": "There is no room reserved for this work on the network shelf (the limit is 2 GB). Remove downloaded works you do not want to keep and try again."
  },
  "work_refused_here": {
    "key": "redeErrWorkRefusedHere",
    "pt": "Obra recusada neste aparelho.",
    "en": "Work refused on this device."
  },
  "work_asked_here": {
    "key": "redeErrWorkAskedHere",
    "pt": "Obra pedida neste aparelho.",
    "en": "Work already asked for on this device."
  },
  "work_unknown": {
    "key": "redeErrWorkUnknown",
    "pt": "Obra desconhecida neste aparelho.",
    "en": "Unknown work on this device."
  },
  "playable_no_space": {
    "key": "redeErrPlayableNoSpace",
    "pt": "Não há espaço na prateleira da rede para a cópia que toca desta obra (o limite é de 2 GB). Remova obras baixadas que você não quer guardar e tente de novo.",
    "en": "There is no room on the network shelf for the copy of this work that plays (the limit is 2 GB). Remove downloaded works you do not want to keep and try again."
  },
  "work_not_complete": {
    "key": "redeErrWorkNotComplete",
    "pt": "Esta obra ainda não baixou por completo.",
    "en": "This work has not finished downloading yet."
  },
  "work_size_mismatch": {
    "key": "redeErrWorkSizeMismatch",
    "pt": "O tamanho anunciado desta obra não confere com os blocos dela; ele foi recusado.",
    "en": "This work's announced size does not match its blocks; it was refused."
  },
  "audio_size_mismatch": {
    "key": "redeErrAudioSizeMismatch",
    "pt": "O áudio baixado não confere com o tamanho anunciado; ele foi recusado.",
    "en": "The downloaded audio does not match the announced size; it was refused."
  }
}

DOWNLOAD_CASES = {
  "download_no_source_catalog": {
    "key": "redeDownloadErrNoSourceCatalog",
    "pt": "Nenhum aparelho ligado está servindo esta obra agora. O catálogo dela já chegou até você; o áudio baixa quando alguém que o guarda estiver online. Tente de novo mais tarde ou peça para a pessoa ligar o VOX dela.",
    "en": "No device that is on is serving this work right now. Its catalog already reached you; the audio downloads when someone who keeps it is online. Try again later or ask the person to turn on their VOX."
  },
  "download_no_source_partial": {
    "key": "redeDownloadErrNoSourcePartial",
    "pt": "Nenhum aparelho ligado está servindo esta obra agora. O que já baixou ficou guardado e a próxima tentativa continua de onde parou.",
    "en": "No device that is on is serving this work right now. What already downloaded stays stored and the next try continues where it stopped."
  },
  "download_failed": {
    "key": "redeDownloadErrFailed",
    "pt": "Não consegui baixar esta obra agora. O que já baixou ficou guardado; tente de novo mais tarde.",
    "en": "I could not download this work right now. What already downloaded stays stored; try again later."
  },
  "download_disk": {
    "key": "redeDownloadErrDisk",
    "pt": "Não consegui guardar esta obra neste aparelho. Confira se há espaço livre no disco e tente de novo; o que já baixou ficou guardado.",
    "en": "I could not save this work on this device. Check there is free space on the disk and try again; what already downloaded stays stored."
  },
  "download_busy": {
    "key": "redeDownloadErrAlready",
    "pt": "Esta obra já está baixando; aguarde terminar.",
    "en": "This work is already downloading; wait for it to finish."
  }
}

PORT_CASE = {
  "code": "node_port_busy",
  "key": "redeErrNodePortBusy",
  "port": 8770,
  "pt": "Não consegui abrir a porta da rede ({p}). Outro programa pode estar usando as portas vizinhas; feche-o e tente de novo.",
  "en": "I could not open the network port ({p}). Another program may be using the neighbouring ports; close it and try again."
}

ALL_KEYS = {code: spec["key"]
            for code, spec in list(FORM_CASES.items())
            + list(DOWNLOAD_CASES.items())}
ALL_KEYS[PORT_CASE["code"]] = PORT_CASE["key"]


class StaticContract(unittest.TestCase):
    def test_codes_map_to_exactly_the_agreed_keys(self):
        keys = re.search(r"const NET_ERROR_KEYS = \{.*?\n\};", APP, re.S)
        self.assertIsNotNone(keys)
        for code, key in ALL_KEYS.items():
            self.assertIn(code + ': "' + key + '"', keys.group(0), code)

    def test_every_new_key_exists_in_both_languages(self):
        for spec in list(FORM_CASES.values()) + list(DOWNLOAD_CASES.values()):
            self.assertGreaterEqual(APP.count(spec["key"] + ":"), 2,
                                    spec["key"])
            self.assertIn(spec["pt"], APP, spec["key"])
            self.assertIn(spec["en"], APP, spec["key"])
        self.assertGreaterEqual(APP.count(PORT_CASE["key"] + ":"), 2,
                                PORT_CASE["key"])
        for template in (PORT_CASE["pt"], PORT_CASE["en"]):
            head, tail = template.split("{p}")
            self.assertIn(head, APP, PORT_CASE["key"])
            self.assertIn(tail, APP, PORT_CASE["key"])


def _fn(name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, APP, re.S)
    assert m, name
    return m.group(0)


@unittest.skipUnless(shutil.which("node"), "node not available")
class Interface(unittest.TestCase):
    def _program(self, body):
        strings = re.search(
            r'const SITE_URL = "[^"]+";\nconst STR = \{.*?\n\};',
            APP, re.S).group(0)
        strings += ("\n" + re.search(r"const NET_STR = \{.*?\n\};", APP, re.S).group(0)
                    + "\nfor (const l of Object.keys(NET_STR))" " Object.assign(STR[l], NET_STR[l]);")  # cycle 84: rede* words live in net.js (NET_STR), merged in load order
        err_keys = re.search(r"const NET_ERROR_KEYS = \{.*?\n\};",
                             APP, re.S).group(0)
        return (strings + "\n" + err_keys + r"""
let lang = "pt";
const curatorName = (s) => s; const splitReasonText = () => "";
const must = (c, m) => { if (!c) { console.error(m); process.exit(1); } };
""" + _fn("netMsgText") + "\n" + _fn("netErrorState") + "\n"
                + _fn("netDownloadErrorText") + "\n" + body)

    def _run(self, body):
        out = subprocess.run(["node", "-e", self._program(body)],
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr + out.stdout)

    def test_form_codes_speak_pt_and_en_and_switch_rewords(self):
        self._run(r"""
const CASES = """ + json.dumps(FORM_CASES, ensure_ascii=False) + r""";
for (const [code, spec] of Object.entries(CASES)) {
  const state = netErrorState({ codigo: code, message: spec.pt });
  must(state.key === spec.key, code + " key: " + JSON.stringify(state));
  must(state.text == null, code + " must be keyed, not raw words");
  lang = "pt";
  must(netMsgText(state) === spec.pt,
       code + " PT: " + netMsgText(state));
  lang = "en"; /* the same state, reworded by the switch */
  must(netMsgText(state) === spec.en,
       code + " EN: " + netMsgText(state));
  lang = "pt"; /* and back again */
  must(netMsgText(state) === spec.pt, code + " PT again");
}
/* An unknown code keeps the backend's own words, as before. */
const unknown = netErrorState({ codigo: "future_code",
                                message: "palavras do backend" });
must(netMsgText(unknown) === "palavras do backend", "unknown fallback");
console.log("ok");
""")

    def test_download_codes_speak_pt_and_en(self):
        self._run(r"""
const CASES = """ + json.dumps(DOWNLOAD_CASES, ensure_ascii=False) + r""";
for (const [code, spec] of Object.entries(CASES)) {
  const dl = { error_code: code, error_params: [],
               error: "palavras do backend" };
  lang = "pt";
  must(netDownloadErrorText(dl) === spec.pt,
       code + " PT: " + netDownloadErrorText(dl));
  lang = "en";
  must(netDownloadErrorText(dl) === spec.en,
       code + " EN: " + netDownloadErrorText(dl));
}
/* An unknown download code keeps the backend's own words. */
lang = "pt";
must(netDownloadErrorText({ error_code: "future_code",
                            error_params: [],
                            error: "palavras do backend" })
     === "palavras do backend", "unknown download fallback");
console.log("ok");
""")

    def test_address_codes_stay_unregistered_by_decision(self):
        # Cycle 79, integrator: address_invalid and rendezvous_invalid
        # are coded by the backend but deliberately NOT registered in
        # the interface -- their sentences name example addresses, and
        # the shell's zero-external gate (test_cycle57_trust_footer,
        # test_packaging) pins every absolute URL the shell may
        # contain. Unregistered, netErrorState keeps the backend's own
        # Portuguese words, examples whole and exact, in both
        # languages. Registering them here would break those gates.
        self._run(r"""
for (const code of ["address_invalid", "rendezvous_invalid"]) {
  must(!(code in NET_ERROR_KEYS), code + " must stay unregistered");
  const state = netErrorState({ codigo: code,
                                message: "palavras do backend" });
  lang = "pt";
  must(netMsgText(state) === "palavras do backend", code + " PT fallback");
  lang = "en";
  must(netMsgText(state) === "palavras do backend", code + " EN fallback");
}
console.log("ok");
""")

    def test_node_port_busy_names_the_port_in_both_languages(self):
        self._run(r"""
const SPEC = """ + json.dumps(PORT_CASE, ensure_ascii=False) + r""";
const pt = SPEC.pt.replace("{p}", String(SPEC.port));
const en = SPEC.en.replace("{p}", String(SPEC.port));
const state = netErrorState({ codigo: SPEC.code, message: pt,
                              parametros: [SPEC.port] });
must(state.key === SPEC.key, "key: " + JSON.stringify(state));
must(state.text == null, "must be keyed, not raw words");
lang = "pt";
must(netMsgText(state) === pt, "PT: " + netMsgText(state));
must(netMsgText(state).includes(String(SPEC.port)), "PT has the port");
lang = "en"; /* the same state, reworded by the switch */
must(netMsgText(state) === en, "EN: " + netMsgText(state));
must(netMsgText(state).includes(String(SPEC.port)), "EN has the port");
lang = "pt"; /* and back again */
must(netMsgText(state) === pt, "PT again");
console.log("ok");
""")


if __name__ == "__main__":
    unittest.main()
