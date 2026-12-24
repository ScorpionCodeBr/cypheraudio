"""Player-server refusals must be readable, not broken pipes (cycle 64).

Reproduced on the af5e42e tree: the /api/rede gate learned in
cycle 54 to drain an unread body before refusing, but the player
server's own refusals did not -- a bad Host, the lifecycle gate and
an unknown POST path all answered and closed with the body unread.
TCP then resets while a slow caller is still sending, and the
caller sees URLError EPIPE instead of the plain 403/404. This was
the recurring GitHub CI failure of
test_bundle_door_20261218.py::Door::test_the_same_gate_as_every_mutation
(2026-12-19 run of b91fa9e and the 2026-12-24 run of 3716fb0,
always that one test, never a fast local run): a fast loopback
sender finishes before the reset, a loaded runner does not.

Contract: every refusal of the player server first drains a
bounded part of the unread body (8 MiB, the _api_refuse bound), so
a slow sender of an ordinary body finishes sending and reads the
refusal in plain words.
"""

import http.client
import tempfile
import threading
import time
import unittest
from contextlib import contextmanager
from pathlib import Path

from cypheraudio.winlauncher import make_player_server


@contextmanager
def served():
    with tempfile.TemporaryDirectory() as root:
        Path(root, "index.html").write_text("CypherAudio VOX")
        server = make_player_server(Path(root), "127.0.0.1", 0,
                                    network_service=None)
        threading.Thread(target=server.serve_forever,
                         daemon=True).start()
        try:
            yield server.server_address[1]
        finally:
            server.shutdown()
            server.server_close()


def slow_post(port, path, headers, body_size=1024 * 1024):
    """POST a body in small pieces with pauses; return (status, error).

    ``error`` is the OSError raised while still sending, if any --
    the broken pipe this file exists to keep impossible.
    """
    body = b"x" * body_size
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    conn.putrequest("POST", path, skip_host=True)
    for name, value in headers:
        conn.putheader(name, value)
    conn.putheader("Content-Length", str(len(body)))
    conn.endheaders()
    send_error = None
    try:
        for i in range(0, len(body), 32768):
            conn.send(body[i:i + 32768])
            time.sleep(0.005)
    except OSError as exc:  # the caller must never be cut off mid-send
        send_error = exc
    status = None
    if send_error is None:
        resp = conn.getresponse()
        status = resp.status
        resp.read()
    conn.close()
    return status, send_error


class PlayerRefusalsDrain(unittest.TestCase):
    def test_bad_host_refusal_is_read_to_the_end(self):
        with served() as port:
            status, err = slow_post(
                port, "/api/rede/importar-pacote",
                [("Host", "evil.example")])
        self.assertIsNone(err)
        self.assertEqual(status, 403)

    def test_unknown_post_path_refusal_is_read_to_the_end(self):
        with served() as port:
            status, err = slow_post(
                port, "/nao-existe",
                [("Host", "127.0.0.1")])
        self.assertIsNone(err)
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
