"""Adversarial tests for the volunteer node protocol (cypheraudio/node.py).

Every test asserts the SECURE behavior described in docs/spec-v1.md and
docs/security.md: a node is a source of bytes, never an authority; chunks
AND manifests are identified by their SHA-256 content hash, so no peer --
and no unauthenticated writer -- can silently substitute a work; hostile
input is refused with ValueError / a 4xx JSON response, never a crash, a
dropped connection, a desynchronised keep-alive stream, or an unbounded
wait. Loopback and in-process only.
"""

import hashlib
import http.client
import http.server
import json
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path

from cypheraudio.node import (
    MAX_CHUNK_BYTES,
    MAX_MANIFEST_BYTES,
    NodeStore,
    fetch_chunk,
    fetch_manifest,
    make_server,
    node_health,
)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(obj) -> bytes:
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def work_id_for(manifest: dict) -> str:
    """A work id is the SHA-256 of the canonical-JSON manifest."""
    return sha(canonical(manifest))


REAL_MANIFEST = {"title": "Real Work", "chapters": [{"index": 0}], "lang": "pt-BR"}
EVIL_MANIFEST = {"title": "Substituted Work", "chapters": [{"index": 0}], "lang": "pt-BR"}


class StoreAdversarialTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "node"
        self.store = NodeStore(self.root)

    # -- manifest identity: the core anti-substitution property ---------

    def test_put_manifest_rejects_id_that_does_not_match_content(self):
        with self.assertRaises(ValueError):
            self.store.put_manifest(work_id_for(REAL_MANIFEST), EVIL_MANIFEST)
        self.assertIsNone(self.store.get_manifest(work_id_for(REAL_MANIFEST)))

    def test_put_manifest_cannot_overwrite_existing_work(self):
        wid = work_id_for(REAL_MANIFEST)
        self.store.put_manifest(wid, REAL_MANIFEST)
        with self.assertRaises(ValueError):
            self.store.put_manifest(wid, EVIL_MANIFEST)
        self.assertEqual(self.store.get_manifest(wid), REAL_MANIFEST)

    def test_put_manifest_replay_of_same_content_is_idempotent(self):
        wid = work_id_for(REAL_MANIFEST)
        self.store.put_manifest(wid, REAL_MANIFEST)
        self.store.put_manifest(wid, dict(REAL_MANIFEST))
        self.assertEqual(self.store.get_manifest(wid), REAL_MANIFEST)

    # -- hostile manifest values -----------------------------------------

    def test_put_manifest_rejects_oversize(self):
        big = {"title": "A" * (MAX_MANIFEST_BYTES + 10)}
        with self.assertRaises(ValueError):
            self.store.put_manifest(work_id_for(big), big)
        self.assertEqual(self.store.manifest_ids(), [])

    def test_put_manifest_rejects_nonfinite_and_unserializable_as_value_error(self):
        for label, manifest in [
            ("nan", {"x": float("nan")}),
            ("inf", {"x": float("inf")}),
            ("-inf", {"x": float("-inf")}),
            ("set", {"x": {1, 2}}),
            ("bytes", {"x": b"raw"}),
        ]:
            with self.subTest(label=label):
                # For nan/inf the id below is the hash of the canonical
                # form, so identity checking alone cannot save us: the
                # value itself is not valid JSON and must be refused.
                try:
                    wid = work_id_for(manifest)
                except (TypeError, ValueError):
                    wid = sha(label.encode())
                with self.assertRaises(ValueError):
                    self.store.put_manifest(wid, manifest)
        self.assertEqual(self.store.manifest_ids(), [])

    def test_put_manifest_deeply_nested_is_value_error_not_recursion_crash(self):
        nested: dict = {"leaf": 1}
        for _ in range(20000):
            nested = {"a": nested}
        with self.assertRaises(ValueError):
            self.store.put_manifest(sha(b"nested"), nested)

    def test_get_manifest_refuses_oversize_file_on_disk(self):
        big = {"title": "A" * (MAX_MANIFEST_BYTES + 10)}
        wid = work_id_for(big)  # identity is correct; size alone must refuse
        (self.root / "manifests" / (wid + ".json")).write_bytes(canonical(big))
        with self.assertRaises(ValueError):
            self.store.get_manifest(wid)

    def test_invalid_id_error_does_not_echo_unbounded_input(self):
        huge = "A" * 100000
        with self.assertRaises(ValueError) as caught:
            self.store.put_chunk(huge, b"x")
        self.assertLess(len(str(caught.exception)), 300)
        with self.assertRaises(ValueError) as caught:
            fetch_chunk("http://127.0.0.1:1", huge)
        self.assertLess(len(str(caught.exception)), 300)


class ServerAdversarialTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "node"
        self.store = NodeStore(self.root)
        self.server = make_server(self.store, host="127.0.0.1", port=0)
        self.port = self.server.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(
            target=lambda: self.server.serve_forever(poll_interval=0.02),
            daemon=True,
        )
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request(method, path, body=body, headers=headers or {})
        response = conn.getresponse()
        payload = response.read()
        result = (response.status, dict(response.getheaders()), payload)
        conn.close()
        return result

    def raw_exchange(self, data: bytes, wait: float = 1.0):
        """Send raw bytes; return (response_bytes, connection_closed)."""
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=5)
        try:
            sock.sendall(data)
            sock.settimeout(0.2)
            out = b""
            closed = False
            deadline = time.monotonic() + wait
            while time.monotonic() < deadline:
                try:
                    chunk = sock.recv(65536)
                except socket.timeout:
                    continue
                except ConnectionResetError:
                    closed = True
                    break
                if not chunk:
                    closed = True
                    break
                out += chunk
            return out, closed
        finally:
            sock.close()

    @staticmethod
    def put_chunk_request(data: bytes) -> bytes:
        return (
            f"PUT /chunks/{sha(data)} HTTP/1.1\r\nHost: x\r\n"
            f"Content-Length: {len(data)}\r\nConnection: close\r\n\r\n"
        ).encode() + data

    def assert_health_ok(self):
        status, _, _ = self.request("GET", "/health")
        self.assertEqual(status, 200)

    # -- unauthenticated writes cannot poison or delete ------------------

    def test_unauthenticated_put_cannot_overwrite_manifest(self):
        wid = work_id_for(REAL_MANIFEST)
        self.store.put_manifest(wid, REAL_MANIFEST)
        status, _, _ = self.request(
            "PUT", f"/manifests/{wid}", body=canonical(EVIL_MANIFEST)
        )
        self.assertEqual(status, 400)
        self.assertEqual(self.store.get_manifest(wid), REAL_MANIFEST)
        # And a fresh id cannot be claimed for content that is not its hash.
        other = sha(b"some other work")
        status, _, _ = self.request(
            "PUT", f"/manifests/{other}", body=canonical(EVIL_MANIFEST)
        )
        self.assertEqual(status, 400)
        self.assertIsNone(self.store.get_manifest(other))

    def test_unauthenticated_writes_cannot_replace_or_delete_chunk(self):
        data = b"the real chapter audio"
        self.store.put_chunk(sha(data), data)
        status, _, _ = self.request(
            "PUT", f"/chunks/{sha(data)}", body=b"substituted audio!!"
        )
        self.assertEqual(status, 400)
        status, _, _ = self.request("DELETE", f"/chunks/{sha(data)}")
        self.assertIn(status, (404, 405))
        self.assertEqual(self.store.get_chunk(sha(data)), data)

    # -- request smuggling / keep-alive desync ---------------------------

    def test_smuggled_put_inside_unconsumed_body_is_not_executed(self):
        # A body the handler does not consume must not be reparsed as the
        # next request on the keep-alive connection.
        cases = []
        data_a = b"smuggled via POST body"
        put_a = self.put_chunk_request(data_a)
        cases.append((
            "POST body",
            b"POST /health HTTP/1.1\r\nHost: x\r\n"
            + f"Content-Length: {len(put_a)}\r\n\r\n".encode() + put_a,
            data_a,
        ))
        data_b = b"smuggled via GET body"
        put_b = self.put_chunk_request(data_b)
        cases.append((
            "GET body",
            b"GET /health HTTP/1.1\r\nHost: x\r\n"
            + f"Content-Length: {len(put_b)}\r\n\r\n".encode() + put_b,
            data_b,
        ))
        data_c = b"smuggled after invalid-id PUT"
        put_c = self.put_chunk_request(data_c)
        cases.append((
            "invalid-id PUT body",
            b"PUT /chunks/not-a-hash HTTP/1.1\r\nHost: x\r\n"
            + f"Content-Length: {len(put_c)}\r\n\r\n".encode() + put_c,
            data_c,
        ))
        for label, payload, data in cases:
            with self.subTest(label=label):
                self.raw_exchange(payload, wait=0.8)
                self.assertFalse(
                    self.store.has_chunk(sha(data)),
                    f"{label}: smuggled PUT was executed",
                )
        self.assert_health_ok()

    def test_chunked_transfer_encoding_does_not_desync_connection(self):
        data = b"smuggled after chunked PUT"
        payload = (
            b"PUT /chunks/" + sha(b"x").encode() + b" HTTP/1.1\r\nHost: x\r\n"
            b"Transfer-Encoding: chunked\r\n\r\n"
        ) + self.put_chunk_request(data)
        _, closed = self.raw_exchange(payload, wait=0.8)
        self.assertFalse(self.store.has_chunk(sha(data)))
        self.assertTrue(closed, "connection must close after unconsumed body")

    def test_duplicate_content_length_is_rejected(self):
        data = b"duplicate length data"
        payload = (
            f"PUT /chunks/{sha(data)} HTTP/1.1\r\nHost: x\r\n"
            f"Content-Length: {len(data)}\r\nContent-Length: 999\r\n"
            "Connection: close\r\n\r\n"
        ).encode() + data
        response, _ = self.raw_exchange(payload)
        self.assertIn(b" 400 ", response.split(b"\r\n")[0] + b" ")
        self.assertFalse(self.store.has_chunk(sha(data)))

    def test_noncanonical_content_length_is_rejected(self):
        # RFC 9110: Content-Length is 1*DIGIT. Python's int() also accepts
        # "1_0" and "+10" -- a parser differential a proxy would read
        # differently, i.e. a smuggling primitive.
        data = b"0123456789"
        for value in ("1_0", "+10", "10.0", "0x10"):
            with self.subTest(value=value):
                payload = (
                    f"PUT /chunks/{sha(data)} HTTP/1.1\r\nHost: x\r\n"
                    f"Content-Length: {value}\r\nConnection: close\r\n\r\n"
                ).encode() + data
                response, _ = self.raw_exchange(payload)
                self.assertIn(b" 400 ", response.split(b"\r\n")[0] + b" ")
                self.assertFalse(self.store.has_chunk(sha(data)))

    def test_oversized_declared_body_413_and_pipelined_request_ignored(self):
        data = b"pipelined after oversize"
        payload = (
            f"PUT /chunks/{sha(b'big')} HTTP/1.1\r\nHost: x\r\n"
            f"Content-Length: {MAX_CHUNK_BYTES + 1}\r\n\r\n"
        ).encode() + self.put_chunk_request(data)
        response, closed = self.raw_exchange(payload, wait=0.8)
        self.assertIn(b" 413 ", response.split(b"\r\n")[0] + b" ")
        self.assertTrue(closed)
        self.assertFalse(self.store.has_chunk(sha(data)))

    # -- hostile manifest bodies must 400, never crash the handler -------

    def test_hostile_manifest_bodies_are_400_and_server_survives(self):
        wid = sha(b"victim work")
        bodies = [
            ("deeply nested", b'{"a":' * 20000 + b"1" + b"}" * 20000),
            ("huge integer", b'{"n":' + b"9" * 5000 + b"}"),
            ("NaN", b'{"x": NaN}'),
            ("Infinity", b'{"x": Infinity}'),
            ("duplicate keys, second wins nowhere", b'{"title":"a","title":"b"}'),
        ]
        for label, body in bodies:
            with self.subTest(label=label):
                response, _ = self.raw_exchange(
                    f"PUT /manifests/{wid} HTTP/1.1\r\nHost: x\r\n"
                    f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n"
                    .encode() + body
                )
                self.assertIn(
                    b" 400 ", response.split(b"\r\n")[0] + b" ",
                    f"{label}: expected a 400 response, got {response[:80]!r}",
                )
                self.assertIsNone(self.store.get_manifest(wid))
        self.assert_health_ok()

    # -- slow-loris -------------------------------------------------------

    def test_partial_request_connection_is_closed_by_server(self):
        # Send headers but never the terminating blank line. The server
        # must give up on its own (bounded inactivity), not hold the
        # thread/socket forever for every slow-loris connection.
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=5)
        try:
            sock.sendall(b"GET /health HTTP/1.1\r\nHost: x\r\n")
            sock.settimeout(0.5)
            deadline = time.monotonic() + 7
            closed = False
            while time.monotonic() < deadline:
                try:
                    chunk = sock.recv(4096)
                except socket.timeout:
                    continue
                except ConnectionResetError:
                    closed = True
                    break
                if not chunk:
                    closed = True
                    break
            self.assertTrue(
                closed, "server held a partial-request connection > 7s"
            )
        finally:
            sock.close()
        self.assert_health_ok()

    # -- traversal, unknown routes, method tricks, info leaks ------------

    def test_traversal_and_unknown_routes_serve_nothing(self):
        secret = Path(self.tmp.name) / "secret.txt"
        secret.write_text("do not serve")
        for path in [
            "/chunks/../../secret.txt",
            "/chunks/%2e%2e%2f%2e%2e%2fsecret.txt",
            "/chunks/..%2f..%2fsecret.txt",
            "/manifests/../../secret.txt",
            "/chunks/" + "a" * 64 + "/extra",
            "/chunks/" + "A" * 64,          # uppercase is not canonical
            "/catalog",
            "/catalogs",
            "/peers",
            "/admin",
            "/.git/config",
        ]:
            with self.subTest(path=path):
                response, _ = self.raw_exchange(
                    f"GET {path} HTTP/1.1\r\nHost: x\r\n"
                    "Connection: close\r\n\r\n".encode()
                )
                status_line = response.split(b"\r\n")[0]
                self.assertTrue(
                    b" 404 " in status_line + b" "
                    or b" 400 " in status_line + b" ",
                    status_line,
                )
                self.assertNotIn(b"do not serve", response)

    def test_unknown_methods_get_json_404_or_405_not_html_501(self):
        for method in ("TRACE", "CONNECT", "PROPFIND", "BREW"):
            with self.subTest(method=method):
                response, _ = self.raw_exchange(
                    f"{method} /health HTTP/1.1\r\nHost: x\r\n"
                    "Connection: close\r\n\r\n".encode()
                )
                status_line = response.split(b"\r\n")[0]
                self.assertTrue(
                    b" 404 " in status_line + b" "
                    or b" 405 " in status_line + b" ",
                    status_line,
                )
                self.assertNotIn(b"<html", response.lower())

    def test_server_header_does_not_leak_runtime_version(self):
        _, headers, _ = self.request("GET", "/health")
        self.assertNotIn("Python", headers.get("Server", ""))

    def test_oversized_headers_rejected_and_server_survives(self):
        response, _ = self.raw_exchange(
            b"GET /health HTTP/1.1\r\nHost: x\r\nX-Big: " + b"A" * 200000
            + b"\r\nConnection: close\r\n\r\n"
        )
        status_line = response.split(b"\r\n")[0]
        self.assertTrue(
            any(code in status_line for code in (b"400", b"414", b"431")),
            status_line,
        )
        self.assert_health_ok()

    def test_directory_in_place_of_chunk_or_manifest_is_500_json(self):
        # Corrupt/hostile on-disk layout must produce an error response,
        # not an uncaught exception and a silently dropped connection.
        chunk_id = sha(b"dir chunk")
        (self.root / "chunks" / chunk_id).mkdir()
        manifest_id = sha(b"dir manifest")
        (self.root / "manifests" / (manifest_id + ".json")).mkdir()
        for path in (f"/chunks/{chunk_id}", f"/manifests/{manifest_id}"):
            with self.subTest(path=path):
                response, _ = self.raw_exchange(
                    f"GET {path} HTTP/1.1\r\nHost: x\r\n"
                    "Connection: close\r\n\r\n".encode()
                )
                self.assertIn(
                    b" 500 ", response.split(b"\r\n")[0] + b" ",
                    f"expected 500 JSON, got {response[:80]!r}",
                )
                self.assertNotIn(str(self.root).encode(), response)
        self.assert_health_ok()


class RoguePeerTest(unittest.TestCase):
    """Client side: a lying / hostile node must not substitute or hang us."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.servers = []

    def rogue(self, handler) -> str:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        server.daemon_threads = True
        threading.Thread(
            target=lambda: server.serve_forever(poll_interval=0.02), daemon=True
        ).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_address[1]}"

    @staticmethod
    def body_handler(body: bytes, content_type="application/json"):
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                try:
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        return Handler

    def test_fetch_manifest_rejects_substituted_manifest(self):
        # The peer answers a request for the real work with a different
        # manifest (different chunk hashes inside). Hash identity must
        # catch this exactly as it catches substituted chunk bytes.
        base = self.rogue(self.body_handler(canonical(EVIL_MANIFEST)))
        with self.assertRaises(ValueError):
            fetch_manifest(base, work_id_for(REAL_MANIFEST), timeout=2)

    def test_fetch_manifest_rejects_hostile_json_as_value_error(self):
        nan_manifest = {"x": float("nan")}
        cases = [
            ("deeply nested", b'{"a":' * 20000 + b"1" + b"}" * 20000, sha(b"n")),
            ("huge integer", b'{"n":' + b"9" * 5000 + b"}", sha(b"h")),
            # id matches the canonical (invalid-JSON) form: still refuse.
            ("NaN", canonical(nan_manifest), work_id_for(nan_manifest)),
        ]
        for label, body, wid in cases:
            with self.subTest(label=label):
                base = self.rogue(self.body_handler(body))
                with self.assertRaises(ValueError):
                    fetch_manifest(base, wid, timeout=2)

    def test_fetch_rejects_non_http_base_urls(self):
        # A node address is untrusted input (catalogs, peers). file://
        # must never turn fetch into a local-file read.
        secret = b"local secret bytes"
        chunks = Path(self.tmp.name) / "chunks"
        chunks.mkdir()
        (chunks / sha(secret)).write_bytes(secret)
        for base in (f"file://{self.tmp.name}", "ftp://127.0.0.1:9"):
            with self.subTest(base=base):
                with self.assertRaises(ValueError):
                    fetch_chunk(base, sha(secret), timeout=2)
                with self.assertRaises(ValueError):
                    fetch_manifest(base, sha(b"w"), timeout=2)
                with self.assertRaises(ValueError):
                    node_health(base, timeout=2)

    def test_fetch_does_not_follow_redirect_to_another_origin(self):
        hits = []

        class Target(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                hits.append(self.path)
                body = canonical(REAL_MANIFEST)
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        target_base = self.rogue(Target)

        class Redirector(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                self.send_response(302)
                self.send_header(
                    "Location",
                    target_base + "/manifests/" + work_id_for(REAL_MANIFEST),
                )
                self.send_header("Content-Length", "0")
                self.end_headers()

        base = self.rogue(Redirector)
        with self.assertRaises((ValueError, OSError)):
            fetch_manifest(base, work_id_for(REAL_MANIFEST), timeout=2)
        self.assertEqual(hits, [], "redirect target must not be contacted")

    def test_fetch_manifest_oversized_response_is_refused(self):
        body = b'{"title":"' + b"A" * (9 * 1024 * 1024) + b'"}'
        base = self.rogue(self.body_handler(body))
        with self.assertRaises(ValueError):
            fetch_manifest(base, sha(b"big"), timeout=5)

    def test_slow_drip_response_headers_hit_total_deadline(self):
        # One header byte every 0.3s with a 0.5s socket timeout: each
        # recv succeeds, so a per-read timeout never fires. The total
        # deadline must cover connect + headers, not just the body.
        stop = threading.Event()
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port = listener.getsockname()[1]
        self.addCleanup(listener.close)
        self.addCleanup(stop.set)

        def drip():
            try:
                conn, _ = listener.accept()
            except OSError:
                return
            with conn:
                conn.recv(4096)
                try:
                    for byte in b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}":
                        if stop.is_set():
                            return
                        conn.sendall(bytes([byte]))
                        time.sleep(0.3)
                except OSError:
                    pass

        threading.Thread(target=drip, daemon=True).start()
        outcome = {}

        def do_fetch():
            started = time.monotonic()
            try:
                fetch_chunk(f"http://127.0.0.1:{port}", sha(b"{}"), timeout=0.5)
                outcome["result"] = "returned"
            except Exception as exc:  # noqa: BLE001 - record type for assert
                outcome["result"] = type(exc).__name__
            outcome["elapsed"] = time.monotonic() - started

        worker = threading.Thread(target=do_fetch, daemon=True)
        worker.start()
        worker.join(4.5)
        self.assertFalse(
            worker.is_alive(),
            "fetch still hanging on dripped headers after 4.5s "
            "(timeout=0.5, total deadline should be ~2s)",
        )
        self.assertNotEqual(outcome.get("result"), "returned")

    def test_slow_drip_body_hits_total_deadline(self):
        stop = threading.Event()
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port = listener.getsockname()[1]
        self.addCleanup(listener.close)
        self.addCleanup(stop.set)

        def drip():
            try:
                conn, _ = listener.accept()
            except OSError:
                return
            with conn:
                conn.recv(4096)
                try:
                    conn.sendall(
                        b"HTTP/1.1 200 OK\r\nContent-Length: 100000\r\n\r\n"
                    )
                    while not stop.is_set():
                        conn.sendall(b"x")
                        time.sleep(0.3)
                except OSError:
                    pass

        threading.Thread(target=drip, daemon=True).start()
        started = time.monotonic()
        with self.assertRaises((ValueError, OSError)):
            fetch_chunk(f"http://127.0.0.1:{port}", sha(b"x"), timeout=0.5)
        self.assertLess(time.monotonic() - started, 3.5)


if __name__ == "__main__":
    unittest.main()
