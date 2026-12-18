"""Cycle 40: third-party input has a ceiling, search does no redo.

A few kilobytes of ``[[[[...`` make ``json.loads`` raise
``RecursionError``, which none of the ``except ValueError`` guards
caught. Reproduced before the fix on every real path below: one LAN
datagram killed discovery for the session, a deep ``config.json``
stopped the app opening, a deep directory file answered 500, the
meeting point dropped the connection, and the launcher crashed on
its own state file or a foreign server. Depth is invalid input.

Also: ``probe_file`` read any file whole with no cap of its own, a
WAV of 500,000 empty chunks cost a measured 320 ms in 4 MB and
scaled with the file, and transcript search folded every cue
through a per-character ``unicodedata.combining`` call.
"""

import http.server
import io
import json
import random
import struct
import tempfile
import threading
import unicodedata
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from cypheraudio import audio_probe, network as net, transcript
from cypheraudio.player import PlayerState
from cypheraudio.scheduler import ResumableDownloader

DEEP = "[" * 20000 + "]" * 20000
DEEP_DICT = '{"a":' * 10000 + "1" + "}" * 10000


def make_service(data, **kw):
    return net.NetworkService(data, enable_lan=False, enable_dht=False,
                              enable_upnp=False, **kw)


class DeepJsonTests(unittest.TestCase):
    def test_deep_state_file_opens_quarantined_not_crashed(self):
        with tempfile.TemporaryDirectory() as data:
            root = Path(data) / "network"
            root.mkdir(parents=True)
            (root / "config.json").write_text(DEEP)
            service = make_service(data)
            self.assertFalse(service.config["enabled"])
            self.assertTrue(list(root.glob("config.json*.corrompido")))

    def test_lan_loop_survives_a_deep_datagram_and_answers_next(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            service.config["enabled"] = True
            sent = []
            packets = [DEEP.encode(),
                       json.dumps({"format": "cypheraudio-lan/1",
                                   "type": "query"}).encode()]

            class Fake:
                def setsockopt(self, *a): pass
                def bind(self, *a): pass
                def settimeout(self, *a): pass
                def close(self): pass
                def sendto(self, payload, addr): sent.append(payload)
                def recvfrom(self, n):
                    if packets:
                        return packets.pop(0), ("192.168.0.9", 9999)
                    service._stop.set()
                    raise TimeoutError

            service._lan_loop(sock=Fake())
            self.assertEqual(len(sent), 1)  # the query after it lived

    def test_directory_shelf_and_proof_refuse_cleanly(self):
        with tempfile.TemporaryDirectory() as data:
            data = Path(data)
            (data / "app" / "site").mkdir(parents=True)
            (data / "app" / "site" / "shelf.json").write_text(DEEP)
            service = make_service(data / "d", app_root=data / "app")
            with self.assertRaises(net.NetworkError):
                service.import_directory(DEEP_DICT)
            self.assertEqual(service.seed_starter_shelf(), 0)
            (data / ".0.proof.json").write_text(DEEP)
            self.assertIsNone(service._read_audio_proof(data, 0, "x"))
            # Honest input still works.
            result = service.import_directory(
                '{"format": "cypheraudio-directory/1"}')
            self.assertIsInstance(result, dict)

    def test_local_api_deep_body_is_400_not_500(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            body = DEEP_DICT.encode()

            class Handler:
                path = "/api/rede/ligar"
                command = "POST"
                headers = {"Host": "127.0.0.1", "X-VOX": "1",
                           "Content-Length": str(len(body))}

                def __init__(self):
                    self.rfile = io.BytesIO(body)
                    self.wfile = io.BytesIO()
                    self.code = None

                def send_response(self, code): self.code = code
                def send_header(self, *a): pass
                def end_headers(self): pass

            handler = Handler()
            self.assertTrue(net.handle_local_api(service, handler))
            self.assertEqual(handler.code, 400)

    def test_meeting_point_answers_400_not_a_drop(self):
        from cypheraudio.rendezvous import make_rendezvous_server
        server = make_rendezvous_server("127.0.0.1", 0)
        threading.Thread(target=server.serve_forever,
                         daemon=True).start()
        try:
            request = urllib.request.Request(
                f"http://127.0.0.1:{server.server_address[1]}/announce",
                data=DEEP_DICT.encode(),
                headers={"Content-Type": "application/json"})
            with self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(request, timeout=5)
            self.assertEqual(caught.exception.code, 400)
        finally:
            server.shutdown()

    def test_player_and_scheduler_state_refuse_as_value_error(self):
        with tempfile.TemporaryDirectory() as data:
            data = Path(data)
            (data / "p.json").write_text(DEEP)
            with self.assertRaises(ValueError):
                PlayerState.load(data / "p.json")
            (data / "s.json").write_text(DEEP)

            class Store:
                def has(self, h): return False
                def put_verified(self, h, d): pass

            with self.assertRaises(ValueError):
                ResumableDownloader(data / "s.json", lambda h: b"", Store())

    def test_launcher_survives_deep_state_and_foreign_server(self):
        from cypheraudio import winlauncher
        with tempfile.TemporaryDirectory() as data:
            data = Path(data)
            (data / winlauncher.STATE_NAME).write_text(DEEP)
            self.assertIsNone(winlauncher.find_running_player(
                data, probe=lambda u: False, ports=(),
                identity=lambda u: None))

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                body = DEEP.encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a): pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            self.assertIsNone(winlauncher.probe_identity(
                f"http://127.0.0.1:{server.server_address[1]}/"))
        finally:
            server.shutdown()


def wav(extra=b"", before=b""):
    fmt = b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, 8000, 16000, 2, 16)
    dat = b"data" + struct.pack("<I", 16000) + bytes(16000)
    body = b"WAVE" + before + fmt + dat + extra
    return b"RIFF" + struct.pack("<I", len(body)) + body


JUNK = b"JUNK" + struct.pack("<I", 0)


class ProbeCapTests(unittest.TestCase):
    def test_probe_file_refuses_past_its_declared_cap(self):
        with tempfile.TemporaryDirectory() as data:
            path = Path(data) / "a.wav"
            path.write_bytes(wav())
            self.assertEqual(audio_probe.probe_file(path).format, "wav")
            with mock.patch.object(audio_probe, "MAX_PROBE_FILE_BYTES",
                                   1024):
                with self.assertRaises(ValueError):
                    audio_probe.probe_file(path)

    def test_wav_chunk_flood_refused_and_honest_files_kept(self):
        self.assertEqual(audio_probe.probe_bytes(wav()).format, "wav")
        self.assertEqual(
            audio_probe.probe_bytes(wav(before=JUNK * 100)).format, "wav")
        # Exactly at the cap (fmt + data + 4094) still plays.
        self.assertEqual(
            audio_probe.probe_bytes(wav(extra=JUNK * 4094)).format, "wav")
        # Past it, unseen is not trusted -- including a second data
        # chunk hiding behind the flood, refused before and after.
        self.assertEqual(
            audio_probe.probe_bytes(wav(extra=JUNK * 5000)).format,
            "unknown")
        second = b"data" + struct.pack("<I", 4) + bytes(4)
        self.assertEqual(
            audio_probe.probe_bytes(
                wav(extra=JUNK * 5000 + second)).format, "unknown")
        self.assertEqual(
            audio_probe.probe_bytes(
                b"RIFF" + struct.pack("<I", 0) + b"WAVE"
                + JUNK * 500000).format, "unknown")


def old_fold(value):
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


class FoldEquivalenceTests(unittest.TestCase):
    def test_same_fold_as_the_original_everywhere_sampled(self):
        # The premise, checked: no combining mark below U+0300.
        self.assertFalse(any(unicodedata.combining(chr(c))
                             for c in range(0x300)))
        rng = random.Random(40)
        samples = ["".join(chr(rng.choice(
            [rng.randint(0, 0x2FFF), rng.randint(0x1F000, 0x1FAFF),
             rng.randint(0xA000, 0xD7FF)])) for _ in range(60))
            for _ in range(2000)]
        samples += ["ΣΊΣΥΦΟΣ", "ﬀ ﬁ ǅ ǆ İ ı ſ", "한글テスト",
                    "e\u0301\u0327 a\u0300\u0301", "\u0345\u0313x",
                    "O coração da nação não se cala", "plain ASCII", ""]
        for sample in samples:
            self.assertEqual(transcript._fold(sample), old_fold(sample))

    def test_search_answers_unchanged(self):
        cues = [transcript.Cue(start=i * 2.0, end=i * 2 + 1.5,
                               text=f"Coração {i} atenção à lição",
                               speaker="") for i in range(50)]
        self.assertEqual(len(transcript.search(cues, "coracao")), 50)
        self.assertEqual(
            [r["cue_index"] for r in transcript.search(cues, "LIÇÃO 49")],
            [49])


if __name__ == "__main__":
    unittest.main()
