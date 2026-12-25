"""Cycle 78 (front B): the new backend refusal codes speak the
person's language in the interface.

Front A is adding stable codes to the refusals that until now only
rode along as Portuguese words (invalid work/curator, unknown
action, the add-audio gates, the transcript gates, the upload gates,
sync with the network off, directory files, the manifest shelf
cap). This file proves the interface half only, running the real
functions from site/app.js in Node against stubs, in the pattern of
the shelf-name / sync-policy harnesses:

- every new code is registered in NET_ERROR_KEYS under exactly the
  agreed key name;
- every new key exists in both dictionaries (PT and EN);
- for each code, netErrorState({codigo, message: <backend PT>})
  produces keyed state (never the raw words), netMsgText speaks the
  exact backend Portuguese while lang=pt and the exact English
  while lang=en, and switching the language rewords the same state
  in both directions;
- an unknown code still keeps the backend's own words.

Emulation, labelled: Node stubs, no browser, no live backend here --
front A's backend tests own the codes on the wire itself.
"""
import json, re, shutil, subprocess, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order

CASES = {
  "work_invalid": {
    "key": "redeErrWorkInvalid",
    "pt": "Obra inválida.",
    "en": "Invalid work."
  },
  "curator_invalid": {
    "key": "redeErrCuratorInvalid",
    "pt": "Curador inválido.",
    "en": "Invalid curator."
  },
  "action_unknown": {
    "key": "redeErrActionUnknown",
    "pt": "Ação desconhecida.",
    "en": "Unknown action."
  },
  "audio_empty": {
    "key": "redeErrAudioEmpty",
    "pt": "O arquivo de áudio está vazio.",
    "en": "The audio file is empty."
  },
  "audio_not_audio": {
    "key": "redeErrAudioNotAudio",
    "pt": "Esse arquivo não parece um áudio válido (formatos aceitos: MP3, OGG, WAV, FLAC, M4A, AAC ou WebM). Confira se você escolheu o arquivo certo e tente de novo.",
    "en": "This file does not look like valid audio (accepted formats: MP3, OGG, WAV, FLAC, M4A, AAC or WebM). Check that you chose the right file and try again."
  },
  "audio_changed_reading": {
    "key": "redeErrAudioChangedReading",
    "pt": "O arquivo mudou enquanto era lido; tente de novo.",
    "en": "The file changed while it was being read; try again."
  },
  "audio_changed_storing": {
    "key": "redeErrAudioChangedStoring",
    "pt": "O arquivo mudou enquanto era guardado; nada foi guardado. Tente de novo.",
    "en": "The file changed while it was being saved; nothing was saved. Try again."
  },
  "manifest_fields_invalid": {
    "key": "redeErrManifestFields",
    "pt": "Os dados desse áudio não são válidos: título, autor ou licença longos demais ou com caracteres que não dá para guardar. Encurte e tente de novo.",
    "en": "This audio's details are not valid: title, author or license too long or with characters that cannot be stored. Shorten them and try again."
  },
  "add_no_space": {
    "key": "redeErrAddNoSpace",
    "pt": "Não há espaço reservado para este áudio na prateleira da rede (o limite é de 2 GB, contando os blocos e a cópia que toca). Nada foi guardado. Remova obras baixadas que você não quer guardar e tente de novo.",
    "en": "There is no room reserved for this audio on the network shelf (the limit is 2 GB, counting the blocks and the copy that plays). Nothing was saved. Remove downloaded works you do not want to keep and try again."
  },
  "missing_fields": {
    "key": "redeErrMissingFields",
    "pt": "Preencha título, autor e licença do áudio.",
    "en": "Fill in the audio's title, author and license."
  },
  "transcript_empty": {
    "key": "redeErrTranscriptEmpty",
    "pt": "A transcrição escolhida está vazia. Nada foi guardado: corrija a transcrição ou retire-a e tente de novo — o áudio escolhido continua o mesmo.",
    "en": "The chosen transcript is empty. Nothing was saved: fix the transcript or remove it and try again — the chosen audio stays the same."
  },
  "transcript_too_large": {
    "key": "redeErrTranscriptTooLarge",
    "pt": "A transcrição é grande demais para um capítulo (o limite é de 4 MB de texto, dias de fala). Nada foi guardado: corrija a transcrição ou retire-a e tente de novo — o áudio escolhido continua o mesmo.",
    "en": "The transcript is too large for one chapter (the limit is 4 MB of text, days of speech). Nothing was saved: fix the transcript or remove it and try again — the chosen audio stays the same."
  },
  "transcript_not_text": {
    "key": "redeErrTranscriptNotText",
    "pt": "Não consegui ler a transcrição como texto: aceito UTF-8 e o Windows-1252 que os programas de legenda costumam salvar, mas esse arquivo não é nenhum dos dois (pode estar danificado, ou nem ser texto). Salve o .vtt ou .srt em UTF-8 e tente de novo. Nada foi guardado: corrija a transcrição ou retire-a e tente de novo — o áudio escolhido continua o mesmo.",
    "en": "I could not read the transcript as text: I accept UTF-8 and the Windows-1252 that subtitle programs usually save, but this file is neither (it may be damaged, or not text at all). Save the .vtt or .srt in UTF-8 and try again. Nothing was saved: fix the transcript or remove it and try again — the chosen audio stays the same."
  },
  "transcript_malformed": {
    "key": "redeErrTranscriptMalformed",
    "pt": "Esse arquivo não é uma transcrição válida: aceito WebVTT (.vtt, começando com WEBVTT) ou SRT (.srt, com os tempos de cada fala, o fim nunca antes do começo). Um texto comum, sem tempos, não serve aqui. Nada foi guardado: corrija a transcrição ou retire-a e tente de novo — o áudio escolhido continua o mesmo.",
    "en": "This file is not a valid transcript: I accept WebVTT (.vtt, starting with WEBVTT) or SRT (.srt, with the times of each line, the end never before the start). Plain text, without times, does not work here. Nothing was saved: fix the transcript or remove it and try again — the chosen audio stays the same."
  },
  "transcript_no_cues": {
    "key": "redeErrTranscriptNoCues",
    "pt": "A transcrição não tem nenhuma fala com texto dentro dela. Nada foi guardado: corrija a transcrição ou retire-a e tente de novo — o áudio escolhido continua o mesmo.",
    "en": "The transcript has no line with any text in it. Nothing was saved: fix the transcript or remove it and try again — the chosen audio stays the same."
  },
  "upload_transcript_size_invalid": {
    "key": "redeErrUploadTranscriptSize",
    "pt": "O tamanho declarado da transcrição não é um número válido; nada foi guardado. Tente de novo.",
    "en": "The declared transcript size is not a valid number; nothing was saved. Try again."
  },
  "upload_transcript_too_large": {
    "key": "redeErrUploadTranscriptTooLarge",
    "pt": "A transcrição é grande demais para um capítulo (o limite é de 4 MB de texto, dias de fala). Nada foi guardado.",
    "en": "The transcript is too large for one chapter (the limit is 4 MB of text, days of speech). Nothing was saved."
  },
  "upload_transcript_no_audio": {
    "key": "redeErrUploadTranscriptNoAudio",
    "pt": "A transcrição declarada não deixa áudio nenhum no envio; nada foi guardado. Tente de novo.",
    "en": "The declared transcript leaves no audio in the upload; nothing was saved. Try again."
  },
  "upload_size_invalid": {
    "key": "redeErrUploadSize",
    "pt": "O arquivo de áudio é grande demais ou está vazio.",
    "en": "The audio file is too large or is empty."
  },
  "upload_transcript_interrupted": {
    "key": "redeErrUploadTranscriptInterrupted",
    "pt": "O envio da transcrição foi interrompido; nada foi guardado. Tente de novo.",
    "en": "The transcript upload was interrupted; nothing was saved. Try again."
  },
  "upload_no_space": {
    "key": "redeErrUploadNoSpace",
    "pt": "Não há espaço reservado para receber este áudio na prateleira da rede (o limite é de 2 GB). Nada foi guardado. Remova obras baixadas que você não quer guardar e tente de novo.",
    "en": "There is no room reserved to receive this audio on the network shelf (the limit is 2 GB). Nothing was saved. Remove downloaded works you do not want to keep and try again."
  },
  "upload_interrupted": {
    "key": "redeErrUploadInterrupted",
    "pt": "O envio do áudio foi interrompido; tente de novo.",
    "en": "The audio upload was interrupted; try again."
  },
  "network_off_sync": {
    "key": "redeErrNetworkOffSync",
    "pt": "A rede está desligada. Ligue “Conectar à rede” para sincronizar.",
    "en": "The network is off. Turn on “Connect to the network” to sync."
  },
  "directory_not_json": {
    "key": "redeErrDirectoryNotJson",
    "pt": "Esse arquivo de diretório não é um JSON válido.",
    "en": "This directory file is not valid JSON."
  },
  "directory_invalid": {
    "key": "redeErrDirectoryInvalid",
    "pt": "Arquivo de diretório inválido.",
    "en": "Invalid directory file."
  },
  "manifest_no_space": {
    "key": "redeErrManifestNoSpace",
    "pt": "Não há espaço reservado para esta obra na prateleira da rede (o limite é de 2 GB). Remova obras baixadas que você não quer guardar e tente de novo.",
    "en": "There is no room reserved for this work on the network shelf (the limit is 2 GB). Remove downloaded works you do not want to keep and try again."
  }
}


class StaticContract(unittest.TestCase):
    def test_codes_map_to_exactly_the_agreed_keys(self):
        keys = re.search(r"const NET_ERROR_KEYS = \{.*?\n\};", APP, re.S)
        self.assertIsNotNone(keys)
        for code, spec in CASES.items():
            self.assertIn(code + ': "' + spec["key"] + '"',
                          keys.group(0), code)

    def test_every_new_key_exists_in_both_languages(self):
        for spec in CASES.values():
            self.assertGreaterEqual(APP.count(spec["key"] + ":"), 2,
                                    spec["key"])
            self.assertIn(spec["pt"], APP, spec["key"])
            self.assertIn(spec["en"], APP, spec["key"])


def _fn(name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, APP, re.S)
    assert m, name
    return m.group(0)


@unittest.skipUnless(shutil.which("node"), "node not available")
class Interface(unittest.TestCase):
    def test_each_code_speaks_pt_and_en_and_switch_rewords(self):
        strings = re.search(
            r'const SITE_URL = "[^"]+";\nconst STR = \{.*?\n\};',
            APP, re.S).group(0)
        strings += ("\n" + re.search(r"const NET_STR = \{.*?\n\};", APP, re.S).group(0)
                    + "\nfor (const l of Object.keys(NET_STR))" " Object.assign(STR[l], NET_STR[l]);")  # cycle 84: rede* words live in net.js (NET_STR), merged in load order
        err_keys = re.search(r"const NET_ERROR_KEYS = \{.*?\n\};",
                             APP, re.S).group(0)
        program = strings + "\n" + err_keys + r"""
let lang = "pt";
const curatorName = (s) => s; const splitReasonText = () => "";
const must = (c, m) => { if (!c) { console.error(m); process.exit(1); } };
const CASES = """ + json.dumps(CASES, ensure_ascii=False) + r""";
""" + _fn("netMsgText") + "\n" + _fn("netErrorState") + r"""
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
"""
        # By stdin, not -e: since cycle 84 the strings carry the
        # NET_STR dictionary too, past the OS argument limit
        # (the same move cycles 19/51 made for their harnesses).
        out = subprocess.run(["node", "-"], input=program,
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr + out.stdout)


if __name__ == "__main__":
    unittest.main()
