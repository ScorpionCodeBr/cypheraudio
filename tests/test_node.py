"""Tests for the volunteer node (store, HTTP server, client)."""

import hashlib
import http.client
import http.server
import json
import socket
import tempfile
import threading
import unittest
import urllib.error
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


MANIFEST = {"title": "Dom Casmurro", "chapters": [{"index": 0}], "lang": "pt-BR"}
# A work id is the SHA-256 of the manifest's canonical JSON.
WORK_ID = sha(
    json.dumps(
        MANIFEST, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
)


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = NodeStore(Path(self.tmp.name) / "node")

    def test_chunk_round_trip_and_listing(self):
        data_b, data_a = b"second chapter audio", b"first chapter audio"
        self.assertEqual(self.store.put_chunk(sha(data_b), data_b), sha(data_b))
        self.store.put_chunk(sha(data_a), data_a)
        self.assertEqual(self.store.get_chunk(sha(data_a)), data_a)
        self.assertTrue(self.store.has_chunk(sha(data_b)))
        self.assertEqual(
            self.store.chunk_hashes(), sorted([sha(data_a), sha(data_b)])
        )

    def test_missing_chunk_and_manifest_are_none(self):
        self.assertIsNone(self.store.get_chunk(sha(b"absent")))
        self.assertFalse(self.store.has_chunk(sha(b"absent")))
        self.assertIsNone(self.store.get_manifest(WORK_ID))

    def test_put_chunk_rejects_hash_mismatch(self):
        with self.assertRaises(ValueError):
            self.store.put_chunk(sha(b"expected"), b"different bytes")
        self.assertFalse(self.store.has_chunk(sha(b"expected")))

    def test_get_chunk_raises_on_corrupted_file(self):
        data = b"good bytes"
        self.store.put_chunk(sha(data), data)
        chunk_file = Path(self.tmp.name) / "node" / "chunks" / sha(data)
        chunk_file.write_bytes(b"tampered bytes!")
        with self.assertRaises(ValueError):
            self.store.get_chunk(sha(data))

    def test_manifest_round_trip_is_canonical_json(self):
        self.store.put_manifest(WORK_ID, MANIFEST)
        self.assertEqual(self.store.get_manifest(WORK_ID), MANIFEST)
        self.assertEqual(self.store.manifest_ids(), [WORK_ID])
        raw = (
            Path(self.tmp.name) / "node" / "manifests" / (WORK_ID + ".json")
        ).read_bytes()
        expected = json.dumps(
            MANIFEST, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
        self.assertEqual(raw, expected)

    def test_put_manifest_rejects_non_dict(self):
        with self.assertRaises(ValueError):
            self.store.put_manifest(WORK_ID, ["not", "an", "object"])

    def test_invalid_ids_rejected_everywhere(self):
        bad_ids = [
            "../" + "a" * 61,          # traversal
            "..%2f" + "a" * 60,
            "a" * 63,                  # too short
            "a" * 65,                  # too long
            "A" * 64,                  # uppercase is not canonical
            "g" * 64,                  # not hex
            "",
            "a" * 32 + "/" + "b" * 31,
        ]
        for bad in bad_ids:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    self.store.put_chunk(bad, b"x")
                with self.assertRaises(ValueError):
                    self.store.get_chunk(bad)
                with self.assertRaises(ValueError):
                    self.store.has_chunk(bad)
                with self.assertRaises(ValueError):
                    self.store.put_manifest(bad, {})
                with self.assertRaises(ValueError):
                    self.store.get_manifest(bad)
        # Nothing escaped the store directories.
        self.assertEqual(self.store.chunk_hashes(), [])
        self.assertEqual(self.store.manifest_ids(), [])


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = NodeStore(Path(self.tmp.name) / "node")
        self.server = make_server(self.store, host="127.0.0.1", port=0)
        self.port = self.server.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=lambda: self.server.serve_forever(poll_interval=0.02), daemon=True)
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

    def raw_request(self, request_bytes: bytes) -> bytes:
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as sock:
            sock.sendall(request_bytes)
            chunks = []
            while True:
                chunk = sock.recv(65536)
                if not chunk:
                    break
                chunks.append(chunk)
                if b"\r\n\r\n" in b"".join(chunks):
                    head, _, body = b"".join(chunks).partition(b"\r\n\r\n")
                    for line in head.split(b"\r\n"):
                        if line.lower().startswith(b"content-length:"):
                            if len(body) >= int(line.split(b":")[1]):
                                return b"".join(chunks)
            return b"".join(chunks)

    def test_health_reports_counts(self):
        data = b"audio bytes"
        self.store.put_chunk(sha(data), data)
        self.store.put_manifest(WORK_ID, MANIFEST)
        status, headers, payload = self.request("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "application/json")
        self.assertEqual(
            json.loads(payload), {"status": "ok", "chunks": 1, "manifests": 1}
        )
        self.assertEqual(
            node_health(self.base), {"status": "ok", "chunks": 1, "manifests": 1}
        )

    def test_chunk_put_get_head_round_trip(self):
        data = b"chapter one audio" * 100
        digest = sha(data)
        status, _, _ = self.request("PUT", f"/chunks/{digest}", body=data)
        self.assertEqual(status, 201)
        # Second PUT of the same chunk: already held.
        status, _, _ = self.request("PUT", f"/chunks/{digest}", body=data)
        self.assertEqual(status, 200)

        status, headers, payload = self.request("GET", f"/chunks/{digest}")
        self.assertEqual(status, 200)
        self.assertEqual(payload, data)
        self.assertEqual(int(headers["Content-Length"]), len(data))

        status, headers, payload = self.request("HEAD", f"/chunks/{digest}")
        self.assertEqual(status, 200)
        self.assertEqual(payload, b"")
        self.assertEqual(int(headers["Content-Length"]), len(data))

        self.assertEqual(fetch_chunk(self.base, digest), data)

    def test_chunk_put_hash_mismatch_is_400(self):
        status, _, _ = self.request(
            "PUT", f"/chunks/{sha(b'expected')}", body=b"corrupted in transit"
        )
        self.assertEqual(status, 400)
        self.assertFalse(self.store.has_chunk(sha(b"expected")))

    def test_chunk_put_oversize_is_413(self):
        digest = sha(b"big")
        response = self.raw_request(
            f"PUT /chunks/{digest} HTTP/1.1\r\nHost: x\r\n"
            f"Content-Length: {MAX_CHUNK_BYTES + 1}\r\n"
            "Connection: close\r\n\r\n".encode()
        )
        self.assertIn(b" 413 ", response.split(b"\r\n")[0] + b" ")
        self.assertFalse(self.store.has_chunk(digest))

    def test_manifest_put_get_round_trip(self):
        body = json.dumps(MANIFEST).encode("utf-8")
        status, _, _ = self.request(
            "PUT", f"/manifests/{WORK_ID}", body=body,
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 201)
        status, _, _ = self.request("PUT", f"/manifests/{WORK_ID}", body=body)
        self.assertEqual(status, 200)

        status, headers, payload = self.request("GET", f"/manifests/{WORK_ID}")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(payload), MANIFEST)
        self.assertEqual(fetch_manifest(self.base, WORK_ID), MANIFEST)

    def test_manifest_put_rejects_bad_bodies(self):
        for body in (b"not json", b'["a", "list"]', b'"a string"', b"\xff\xfe"):
            with self.subTest(body=body):
                status, _, _ = self.request(
                    "PUT", f"/manifests/{WORK_ID}", body=body
                )
                self.assertEqual(status, 400)
        self.assertIsNone(self.store.get_manifest(WORK_ID))

    def test_manifest_put_oversize_is_413(self):
        response = self.raw_request(
            f"PUT /manifests/{WORK_ID} HTTP/1.1\r\nHost: x\r\n"
            f"Content-Length: {MAX_MANIFEST_BYTES + 1}\r\n"
            "Connection: close\r\n\r\n".encode()
        )
        self.assertIn(b" 413 ", response.split(b"\r\n")[0] + b" ")

    def test_missing_and_unknown_routes_are_404(self):
        for method, path in [
            ("GET", f"/chunks/{sha(b'absent')}"),
            ("HEAD", f"/chunks/{sha(b'absent')}"),
            ("GET", f"/manifests/{sha(b'absent')}"),
            ("GET", "/"),
            ("GET", "/chunks/"),
            ("GET", "/chunks"),
            ("GET", "/manifests/"),
            ("GET", "/admin"),
            ("POST", "/health"),
            ("DELETE", f"/chunks/{sha(b'x')}"),
        ]:
            with self.subTest(method=method, path=path):
                status, _, _ = self.request(method, path)
                self.assertEqual(status, 404)

    def test_traversal_attempts_never_serve_files(self):
        secret = Path(self.tmp.name) / "secret.txt"
        secret.write_text("do not serve")
        for path in [
            "/chunks/../../secret.txt",
            "/chunks/..%2f..%2fsecret.txt",
            "/manifests/../../secret.txt",
            "/chunks/" + "a" * 64 + "/extra",
        ]:
            with self.subTest(path=path):
                response = self.raw_request(
                    f"GET {path} HTTP/1.1\r\nHost: x\r\n"
                    "Connection: close\r\n\r\n".encode()
                )
                status_line = response.split(b"\r\n")[0]
                self.assertTrue(
                    b" 404 " in status_line + b" " or b" 400 " in status_line + b" ",
                    status_line,
                )
                self.assertNotIn(b"do not serve", response)

    def test_put_with_invalid_id_is_400(self):
        status, _, _ = self.request("PUT", "/chunks/not-a-hash", body=b"x")
        self.assertEqual(status, 400)
        status, _, _ = self.request("PUT", "/manifests/nope", body=b"{}")
        self.assertEqual(status, 400)

    def test_corrupted_stored_chunk_is_500_not_served(self):
        data = b"original"
        self.store.put_chunk(sha(data), data)
        (Path(self.tmp.name) / "node" / "chunks" / sha(data)).write_bytes(b"evil")
        status, _, payload = self.request("GET", f"/chunks/{sha(data)}")
        self.assertEqual(status, 500)
        self.assertNotEqual(payload, b"evil")

    def test_fetch_missing_chunk_raises_http_error(self):
        with self.assertRaises(urllib.error.HTTPError):
            fetch_chunk(self.base, sha(b"absent"))
        with self.assertRaises(urllib.error.HTTPError):
            fetch_manifest(self.base, sha(b"absent"))

    def test_client_rejects_invalid_ids_before_network(self):
        with self.assertRaises(ValueError):
            fetch_chunk(self.base, "../../etc/passwd")
        with self.assertRaises(ValueError):
            fetch_manifest(self.base, "not-a-hash")


class ClientVerificationTest(unittest.TestCase):
    """A rogue node serving wrong bytes must be caught by the client."""

    def test_fetch_chunk_verifies_hash(self):
        wanted = sha(b"the real chapter")

        class RogueHandler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                body = b"substituted audio"
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        rogue = http.server.ThreadingHTTPServer(("127.0.0.1", 0), RogueHandler)
        thread = threading.Thread(target=lambda: rogue.serve_forever(poll_interval=0.02), daemon=True)
        thread.start()
        self.addCleanup(rogue.server_close)
        self.addCleanup(rogue.shutdown)
        base = f"http://127.0.0.1:{rogue.server_address[1]}"
        with self.assertRaises(ValueError):
            fetch_chunk(base, wanted)


if __name__ == "__main__":
    unittest.main()
