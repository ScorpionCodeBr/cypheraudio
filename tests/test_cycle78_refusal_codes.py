"""Cycle 78, front A: stable codes for refusals that had none.

Every refusal named in the cycle-78 list now raises
``NetworkError(message, code=...)`` with the Portuguese message
byte for byte what it was before -- the code is an addition, never
a rewording, and no refusal here carries params. Each test drives
the refusal through the cheapest real path (a direct service call
or the local API route) and pins both halves of the contract:
``exc.code`` (or the route's ``codigo`` field) and the exact old
message.
"""

import io
import json
import math
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

from cypheraudio import network as net
from cypheraudio.manifest import Chapter, WorkManifest
from cypheraudio.network import NetworkError, NetworkService
from cypheraudio.transcript import MAX_TRANSCRIPT_BYTES

SUFFIX = (" Nada foi guardado: corrija a transcrição ou retire-a "
          "e tente de novo — o áudio escolhido continua o mesmo.")
KEY = "ab" * 32
BAD_ID = "isto-nao-e-um-hash"


def make_service(data_dir):
    return NetworkService(
        data_dir, node_port=0, lan_port=0, sync_interval=3600,
        enable_dht=False, enable_upnp=False, enable_lan=False,
        seed_starter=False)


def write_tone(path, seconds=1):
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(b"".join(
            struct.pack("<h", int(8000 * math.sin(i * 440 / 8000)))
            for i in range(8000 * seconds)))
    return path


class RefusalCase(unittest.TestCase):
    def assert_refusal(self, fn, code, message):
        with self.assertRaises(NetworkError) as caught:
            fn()
        self.assertEqual(caught.exception.code, code)
        self.assertEqual(str(caught.exception), message)
        self.assertEqual(caught.exception.params, ())


class WorkInvalidTest(RefusalCase):
    def test_every_work_id_gate(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            for method in (service.block_work, service.unblock_work,
                           service.remove_work, service.work_details,
                           service.cancel_download,
                           service.pause_download,
                           service.download_work,
                           service.download_async):
                with self.subTest(method=method.__name__):
                    self.assert_refusal(
                        lambda m=method: m(BAD_ID),
                        "work_invalid", "Obra inválida.")


class CuratorTrustTest(RefusalCase):
    def test_invalid_curator(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            self.assert_refusal(
                lambda: service.set_curator_trust(BAD_ID, "seguir"),
                "curator_invalid", "Curador inválido.")

    def test_unknown_action(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            self.assert_refusal(
                lambda: service.set_curator_trust(KEY, "congelar"),
                "action_unknown", "Ação desconhecida.")


class IngestTest(RefusalCase):
    def setUp(self):
        self._data = tempfile.TemporaryDirectory()
        self.service = make_service(self._data.name)
        self.wav = write_tone(Path(self._data.name) / "aula.wav")

    def tearDown(self):
        self._data.cleanup()

    def add(self, path=None, **extra):
        fields = dict(title="Aula", author="Autora",
                      license_text="CC0")
        fields.update(extra)
        return self.service.add_audio(path or self.wav, **fields)

    def test_missing_fields(self):
        self.assert_refusal(
            lambda: self.add(title="  "),
            "missing_fields",
            "Preencha título, autor e licença do áudio.")

    def test_audio_empty(self):
        empty = Path(self._data.name) / "vazio.wav"
        empty.write_bytes(b"")
        self.assert_refusal(
            lambda: self.add(empty),
            "audio_empty", "O arquivo de áudio está vazio.")

    def test_audio_not_audio(self):
        text = Path(self._data.name) / "texto.wav"
        text.write_bytes(b"isto e um texto qualquer, " * 8)
        self.assert_refusal(
            lambda: self.add(text),
            "audio_not_audio",
            "Esse arquivo não parece um áudio válido (formatos "
            "aceitos: MP3, OGG, WAV, FLAC, M4A, AAC ou WebM). "
            "Confira se você escolheu o arquivo certo e tente "
            "de novo.")

    def test_manifest_fields_invalid(self):
        self.assert_refusal(
            lambda: self.add(title="T" * 2000),
            "manifest_fields_invalid",
            "Os dados desse áudio não são válidos: título, autor "
            "ou licença longos demais ou com caracteres que não "
            "dá para guardar. Encurte e tente de novo.")

    def test_add_no_space(self):
        with mock.patch.object(self.service, "_reserve_disk",
                               return_value=None):
            self.assert_refusal(
                lambda: self.add(),
                "add_no_space",
                "Não há espaço reservado para este áudio na "
                "prateleira da rede (o limite é de 2 GB, contando "
                "os blocos e a cópia que toca). Nada foi guardado. "
                "Remova obras baixadas que você não quer guardar e "
                "tente de novo.")

    def ingest_direct(self):
        return self.service._ingest_audio_file(
            self.wav, title="Aula", author="Autora",
            license_text="CC0", language="pt-BR", duration=1.0,
            created_at="")

    def test_audio_changed_reading(self):
        data = self.wav.read_bytes()
        with mock.patch.object(
                net, "_segment_chunks",
                side_effect=[iter([data[:-10]])]):
            self.assert_refusal(
                self.ingest_direct,
                "audio_changed_reading",
                "O arquivo mudou enquanto era lido; tente de novo.")

    def test_audio_changed_storing(self):
        data = self.wav.read_bytes()
        with mock.patch.object(
                net, "_segment_chunks",
                side_effect=[iter([data]),
                             iter([bytes(len(data))])]):
            self.assert_refusal(
                self.ingest_direct,
                "audio_changed_storing",
                "O arquivo mudou enquanto era guardado; nada foi "
                "guardado. Tente de novo.")


class CheckedTranscriptTest(RefusalCase):
    def check(self, data, code, words):
        self.assert_refusal(
            lambda: NetworkService._checked_transcript(data),
            code, words + SUFFIX)

    def test_empty(self):
        self.check(b"", "transcript_empty",
                   "A transcrição escolhida está vazia.")

    def test_too_large(self):
        self.check(b"a" * (MAX_TRANSCRIPT_BYTES + 1),
                   "transcript_too_large",
                   "A transcrição é grande demais para um capítulo "
                   "(o limite é de 4 MB de texto, dias de fala).")

    def test_not_text(self):
        self.check(b"\xff\xfeW\x00E\x00", "transcript_not_text",
                   "Não consegui ler a transcrição como texto: "
                   "aceito UTF-8 e o Windows-1252 que os programas "
                   "de legenda costumam salvar, mas esse arquivo "
                   "não é nenhum dos dois (pode estar danificado, "
                   "ou nem ser texto). Salve o .vtt ou .srt em "
                   "UTF-8 e tente de novo.")

    def test_malformed(self):
        self.check("Um texto comum, sem tempos.\n".encode("utf-8"),
                   "transcript_malformed",
                   "Esse arquivo não é uma transcrição válida: "
                   "aceito WebVTT (.vtt, começando com WEBVTT) ou "
                   "SRT (.srt, com os tempos de cada fala, o fim "
                   "nunca antes do começo). Um texto comum, sem "
                   "tempos, não serve aqui.")

    def test_no_cues(self):
        self.check(b"WEBVTT\n\n", "transcript_no_cues",
                   "A transcrição não tem nenhuma fala com texto "
                   "dentro dela.")


def api_call(service, path, body=b"", declared=None, rfile=None):
    class Handler:
        command = "POST"

        def __init__(self):
            self.path = path
            self.headers = {
                "Host": "127.0.0.1", "X-VOX": "1",
                "Content-Length": str(
                    len(body) if declared is None else declared)}
            self.rfile = rfile if rfile is not None \
                else io.BytesIO(body)
            self.wfile = io.BytesIO()
            self.code = None

        def send_response(self, code):
            self.code = code

        def send_header(self, *args):
            pass

        def end_headers(self):
            pass

    handler = Handler()
    assert net.handle_local_api(service, handler)
    return handler


class RouteCase(RefusalCase):
    def assert_route_refusal(self, handler, code, message):
        self.assertEqual(handler.code, 400)
        payload = json.loads(handler.wfile.getvalue().decode("utf-8"))
        self.assertEqual(payload["codigo"], code)
        self.assertEqual(payload["erro"], message)
        self.assertEqual(payload["parametros"], [])


class UploadRouteTest(RouteCase):
    UPLOAD = ("/api/rede/adicionar-audio?titulo=Aula&autor=Autora"
              "&licenca=CC0")

    def setUp(self):
        self._data = tempfile.TemporaryDirectory()
        self._files = tempfile.TemporaryDirectory()
        self.service = make_service(self._data.name)
        self.body = write_tone(
            Path(self._files.name) / "a.wav").read_bytes()

    def tearDown(self):
        self._data.cleanup()
        self._files.cleanup()

    def test_transcript_size_invalid(self):
        handler = api_call(
            self.service, self.UPLOAD + "&transcricao_bytes=abc",
            declared=10)
        self.assert_route_refusal(
            handler, "upload_transcript_size_invalid",
            "O tamanho declarado da transcrição não é um número "
            "válido; nada foi guardado. Tente de novo.")

    def test_transcript_too_large(self):
        handler = api_call(
            self.service,
            self.UPLOAD + f"&transcricao_bytes="
                          f"{MAX_TRANSCRIPT_BYTES + 1}",
            declared=MAX_TRANSCRIPT_BYTES + 2)
        self.assert_route_refusal(
            handler, "upload_transcript_too_large",
            "A transcrição é grande demais para um capítulo "
            "(o limite é de 4 MB de texto, dias de fala). "
            "Nada foi guardado.")

    def test_transcript_no_audio(self):
        handler = api_call(
            self.service, self.UPLOAD + "&transcricao_bytes=50",
            declared=50)
        self.assert_route_refusal(
            handler, "upload_transcript_no_audio",
            "A transcrição declarada não deixa áudio nenhum no "
            "envio; nada foi guardado. Tente de novo.")

    def test_size_invalid(self):
        handler = api_call(self.service, self.UPLOAD, declared=0)
        self.assert_route_refusal(
            handler, "upload_size_invalid",
            "O arquivo de áudio é grande demais ou está vazio.")

    def test_transcript_interrupted(self):
        handler = api_call(
            self.service, self.UPLOAD + "&transcricao_bytes=10",
            body=b"12345", declared=100)
        self.assert_route_refusal(
            handler, "upload_transcript_interrupted",
            "O envio da transcrição foi interrompido; nada foi "
            "guardado. Tente de novo.")

    def test_upload_no_space(self):
        with mock.patch.object(self.service, "_reserve_disk",
                               return_value=None):
            handler = api_call(self.service, self.UPLOAD,
                               body=self.body)
        self.assert_route_refusal(
            handler, "upload_no_space",
            "Não há espaço reservado para receber este áudio na "
            "prateleira da rede (o limite é de 2 GB). Nada foi "
            "guardado. Remova obras baixadas que você não quer "
            "guardar e tente de novo.")

    def test_upload_interrupted(self):
        handler = api_call(self.service, self.UPLOAD,
                           body=self.body[:100],
                           declared=len(self.body))
        self.assert_route_refusal(
            handler, "upload_interrupted",
            "O envio do áudio foi interrompido; tente de novo.")


class SyncAndDirectoryRouteTest(RouteCase):
    def setUp(self):
        self._data = tempfile.TemporaryDirectory()
        self.service = make_service(self._data.name)

    def tearDown(self):
        self._data.cleanup()

    def post_json(self, path, payload):
        return api_call(self.service, path,
                        body=json.dumps(payload).encode("utf-8"))

    def test_network_off_sync(self):
        handler = self.post_json("/api/rede/sincronizar", {})
        self.assert_route_refusal(
            handler, "network_off_sync",
            "A rede está desligada. Ligue “Conectar à rede” "
            "para sincronizar.")

    def test_directory_not_json_route(self):
        handler = self.post_json(
            "/api/rede/diretorio", {"texto": "isto não é json {"})
        self.assert_route_refusal(
            handler, "directory_not_json",
            "Esse arquivo de diretório não é um JSON válido.")

    def test_directory_invalid_route(self):
        handler = self.post_json(
            "/api/rede/diretorio", {"texto": "[1, 2]"})
        self.assert_route_refusal(
            handler, "directory_invalid",
            "Arquivo de diretório inválido.")


class DirectoryDirectTest(RefusalCase):
    def test_not_json(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            self.assert_refusal(
                lambda: service.import_directory("não é json {"),
                "directory_not_json",
                "Esse arquivo de diretório não é um JSON válido.")

    def test_invalid_shapes(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            for text in ("[1, 2]", '{"announcements": 5}'):
                with self.subTest(text=text):
                    self.assert_refusal(
                        lambda t=text: service.import_directory(t),
                        "directory_invalid",
                        "Arquivo de diretório inválido.")


class ManifestNoSpaceTest(RefusalCase):
    def test_store_fetched_manifest(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest = WorkManifest(
                title="Aula", author="Autora", language="pt-BR",
                license="CC0",
                chapters=[Chapter(
                    id="capitulo-1", title="Aula", start_seconds=0,
                    duration_seconds=1.0, chunk_hashes=[KEY],
                    size_bytes=10, language="pt-BR")],
                created_at="")
            with mock.patch.object(service, "_reserve_disk",
                                   return_value=None):
                self.assert_refusal(
                    lambda: service._store_fetched_manifest(
                        KEY, manifest),
                    "manifest_no_space",
                    "Não há espaço reservado para esta obra na "
                    "prateleira da rede (o limite é de 2 GB). "
                    "Remova obras baixadas que você não quer "
                    "guardar e tente de novo.")


if __name__ == "__main__":
    unittest.main()
