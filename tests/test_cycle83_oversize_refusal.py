"""Cycle 83: an over-cap JSON body refused slowly is still a refusal.

_api_read_json raised on Content-Length > cap without reading a
byte. The handler then sent the 400 and closed while the caller
was still sending, TCP reset the connection, and the caller saw a
broken pipe instead of the plain refusal -- the recurring CI
failure of test_cycle52_listener_memory's giant-body case (a
~600 KB body over the 512 KiB listener-memory cap): loopback-fast
local runs finished sending before the answer, the slower CI
runner did not. Reproduced deterministically here by drip-feeding
the body over a raw socket: on the old code the send breaks with
BrokenPipeError; the refusal must arrive whole and readable.
"""
import json
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path

from tests.test_cycle52_listener_memory import place
from tests.test_network import make_service


def drip_post(port, path, body, chunk=16384, pause=0.02):
    head = (f"POST {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
            "X-VOX: 1\r\nContent-Type: application/json\r\n"
            f"Content-Length: {len(body)}\r\n"
            "Connection: close\r\n\r\n").encode()
    sock = socket.create_connection(("127.0.0.1", port), timeout=10)
    send_error = None
    try:
        sock.sendall(head)
        for i in range(0, len(body), chunk):
            sock.sendall(body[i:i + chunk])
            time.sleep(pause)
    except OSError as exc:  # the old code breaks the sender's pipe
        send_error = exc
    response = b""
    try:
        while True:
            piece = sock.recv(65536)
            if not piece:
                break
            response += piece
    except OSError:
        pass
    sock.close()
    return send_error, response


class OversizeRefusalIsReadable(unittest.TestCase):
    def setUp(self):
        from cypheraudio.winlauncher import make_player_server
        self.data = tempfile.TemporaryDirectory()
        self.root = tempfile.TemporaryDirectory()
        Path(self.root.name, "index.html").write_text("CypherAudio VOX")
        self.service = make_service(self.data.name)
        self.server = make_player_server(
            Path(self.root.name), "127.0.0.1", 0,
            network_service=self.service)
        threading.Thread(target=self.server.serve_forever,
                         daemon=True).start()
        self.port = self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.data.cleanup()
        self.root.cleanup()

    def test_oversize_memory_body_dripped_gets_a_plain_400(self):
        body = json.dumps(
            {"set": {"a": place()},
             "enchimento": "x" * 600_000}).encode()
        self.assertGreater(len(body), 512 * 1024)  # over the cap
        send_error, response = drip_post(
            self.port, "/api/rede/memoria", body)
        self.assertIsNone(send_error,
                          "the sender must finish and read the refusal")
        status_line = response.split(b"\r\n", 1)[0]
        self.assertIn(b"400", status_line)
        self.assertIn("Pedido inválido".encode(),
                      response.split(b"\r\n\r\n", 1)[1])
        self.assertEqual(self.service.listener_memory()["places"], {})

    def test_declared_giant_length_nobody_sends_is_refused_fast(self):
        # The drain must not wait for a body that is not coming:
        # a hostile header declares a gigabyte, two bytes arrive,
        # and the plain refusal must land well inside the caller's
        # own patience -- the grace, not the declared length, rules.
        import socket as _socket
        request = (
            "POST /api/rede/memoria HTTP/1.1\r\n"
            f"Host: 127.0.0.1:{self.port}\r\nX-VOX: 1\r\n"
            "Content-Length: 999999999\r\n"
            "Connection: close\r\n\r\n").encode() + b"{}"
        start = time.perf_counter()
        with _socket.create_connection(("127.0.0.1", self.port),
                                       timeout=5) as sock:
            sock.sendall(request)
            response = b""
            while True:
                piece = sock.recv(65536)
                if not piece:
                    break
                response += piece
        elapsed = time.perf_counter() - start
        self.assertIn(b" 400 ", response.split(b"\r\n", 1)[0])
        self.assertLess(elapsed, 4.0)

    def test_oversize_generic_body_dripped_gets_a_plain_400(self):
        body = json.dumps(
            {"ligado": True, "enchimento": "x" * 5_000_000}).encode()
        self.assertGreater(len(body), 4 * 1024 * 1024)  # default cap
        send_error, response = drip_post(
            self.port, "/api/rede/ligar", body, pause=0.005)
        self.assertIsNone(send_error)
        self.assertIn(b"400", response.split(b"\r\n", 1)[0])


if __name__ == "__main__":
    unittest.main()
