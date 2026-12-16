"""Volunteer node: hash-checked chunk and manifest storage and serving.

A node is deliberately boring. It stores opaque chunks addressed by their
SHA-256 hash and work manifests addressed by their work id (also a SHA-256
hash), and it serves them over plain HTTP to whoever asks. It needs no
account and holds no authority: every byte it serves can be checked by the
receiver against the hash it asked for, so a lying or corrupted node can
waste your time but cannot silently change a work.

Storage layout under the node root::

    chunks/<64 lowercase hex chars>
    manifests/<64 lowercase hex chars>.json

Identifiers are accepted only in that exact form. Anything else -- path
separators, ``..``, uppercase, other lengths -- raises ``ValueError``
before it ever touches the filesystem, which makes directory traversal
impossible by construction rather than by filtering.

Corruption policy: :meth:`NodeStore.get_chunk` re-verifies the hash of
what is on disk and raises ``ValueError`` if it no longer matches its
name. Returning the bad bytes (or pretending the chunk is absent) would
hide disk corruption; raising lets the caller drop the chunk and fetch a
clean copy from another node. The HTTP layer reports that case as 500.
"""

from __future__ import annotations

import hashlib
import http.server
import json
import os
import re
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

__all__ = [
    "MAX_CHUNK_BYTES",
    "MAX_MANIFEST_BYTES",
    "NodeStore",
    "fetch_chunk",
    "fetch_manifest",
    "make_server",
    "node_health",
]

# Upload caps. The default chunk size is 256 KiB, so 4 MiB leaves generous
# headroom while keeping a cheap phone safe from a hostile or buggy peer.
MAX_CHUNK_BYTES = 4 * 1024 * 1024
MAX_MANIFEST_BYTES = 1 * 1024 * 1024

# Client-side read caps: larger than the upload caps so a node that stored
# a bigger chunk locally can still serve it, but bounded so a hostile
# server cannot exhaust memory on a small device.
_MAX_FETCH_CHUNK_BYTES = 64 * 1024 * 1024
_MAX_FETCH_MANIFEST_BYTES = 8 * 1024 * 1024

_ID_RE = re.compile(r"^[0-9a-f]{64}$")


def _validate_id(value: object, kind: str) -> str:
    """Return ``value`` if it is a 64-char lowercase hex id, else raise."""
    if not isinstance(value, str) or not _ID_RE.match(value):
        raise ValueError(
            f"invalid {kind}: expected 64 lowercase hex characters, "
            f"got {value!r}"
        )
    return value


def _canonical_json(obj: object) -> bytes:
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def _atomic_write(path: Path, data: bytes) -> None:
    """Write ``data`` to ``path`` atomically (same-directory temp + rename)."""
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


class NodeStore:
    """On-disk store for verified chunks and manifests.

    ``root`` is created (with ``chunks/`` and ``manifests/`` inside it)
    if it does not exist yet.
    """

    def __init__(self, root: str | os.PathLike[str]) -> None:
        self.root = Path(root)
        self._chunks_dir = self.root / "chunks"
        self._manifests_dir = self.root / "manifests"
        self._chunks_dir.mkdir(parents=True, exist_ok=True)
        self._manifests_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    # -- chunks ---------------------------------------------------------

    def _chunk_path(self, hash: str) -> Path:  # noqa: A002 - spec name
        return self._chunks_dir / _validate_id(hash, "chunk hash")

    def put_chunk(self, hash: str, data: bytes) -> str:  # noqa: A002
        """Store ``data`` under ``hash`` after verifying it matches.

        Raises ``ValueError`` if ``hash`` is not a 64-char lowercase hex
        string or if ``sha256(data)`` does not equal it. Returns ``hash``.
        Storing the same chunk again is harmless and idempotent.
        """
        path = self._chunk_path(hash)
        if not isinstance(data, (bytes, bytearray, memoryview)):
            raise ValueError("chunk data must be bytes")
        data = bytes(data)
        if len(data) > MAX_CHUNK_BYTES:
            raise ValueError(
                f"chunk is {len(data)} bytes; the limit is "
                f"{MAX_CHUNK_BYTES} bytes per chunk"
            )
        actual = hashlib.sha256(data).hexdigest()
        if actual != hash:
            raise ValueError(
                f"chunk hash mismatch: data hashes to {actual}, not {hash}"
            )
        with self._lock:
            _atomic_write(path, data)
        return hash

    def get_chunk(self, hash: str) -> bytes | None:  # noqa: A002
        """Return the chunk bytes, or ``None`` if the node does not have it.

        The bytes on disk are re-verified against ``hash``; if they no
        longer match (disk corruption, tampering), ``ValueError`` is
        raised instead of returning bad bytes or hiding the problem
        behind ``None``.
        """
        path = self._chunk_path(hash)
        try:
            data = path.read_bytes()
        except FileNotFoundError:
            return None
        if hashlib.sha256(data).hexdigest() != hash:
            raise ValueError(
                f"stored chunk {hash} is corrupted: its bytes no longer "
                "hash to its name; drop it and fetch a clean copy"
            )
        return data

    def has_chunk(self, hash: str) -> bool:  # noqa: A002
        """True if a chunk file exists under ``hash`` (not re-verified)."""
        return self._chunk_path(hash).is_file()

    def chunk_hashes(self) -> list[str]:
        """Sorted hashes of all chunks present (foreign files ignored)."""
        return sorted(
            entry.name
            for entry in self._chunks_dir.iterdir()
            if entry.is_file() and _ID_RE.match(entry.name)
        )

    # -- manifests ------------------------------------------------------

    def _manifest_path(self, work_id: str) -> Path:
        return self._manifests_dir / (_validate_id(work_id, "work id") + ".json")

    def put_manifest(self, work_id: str, manifest: dict) -> str:
        """Store ``manifest`` (a JSON object) as canonical JSON.

        Raises ``ValueError`` for an invalid work id or a manifest that
        is not a dict. Returns ``work_id``.
        """
        path = self._manifest_path(work_id)
        if not isinstance(manifest, dict):
            raise ValueError("manifest must be a JSON object (dict)")
        with self._lock:
            _atomic_write(path, _canonical_json(manifest))
        return work_id

    def get_manifest(self, work_id: str) -> dict | None:
        """Return the stored manifest dict, or ``None`` if absent.

        Raises ``ValueError`` if the stored file is not a JSON object
        (corruption), rather than returning something unusable.
        """
        path = self._manifest_path(work_id)
        try:
            raw = path.read_bytes()
        except FileNotFoundError:
            return None
        try:
            manifest = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(
                f"stored manifest {work_id} is corrupted: not valid JSON"
            ) from exc
        if not isinstance(manifest, dict):
            raise ValueError(
                f"stored manifest {work_id} is corrupted: not a JSON object"
            )
        return manifest

    def manifest_ids(self) -> list[str]:
        """Sorted work ids of all manifests present (foreign files ignored)."""
        ids = []
        for entry in self._manifests_dir.iterdir():
            if entry.is_file() and entry.name.endswith(".json"):
                stem = entry.name[: -len(".json")]
                if _ID_RE.match(stem):
                    ids.append(stem)
        return sorted(ids)


# ---------------------------------------------------------------------------
# HTTP server
# ---------------------------------------------------------------------------


def make_server(
    store: NodeStore, host: str = "127.0.0.1", port: int = 0
) -> http.server.ThreadingHTTPServer:
    """Build (but do not start) an HTTP server serving ``store``.

    Routes (everything else is 404; there is no directory listing):

    - ``GET /health`` -> ``{"status": "ok", "chunks": n, "manifests": m}``
    - ``GET /chunks/<hash>`` -> chunk bytes, or 404
    - ``HEAD`` on any GET route -> same headers, no body
    - ``PUT /chunks/<hash>`` -> 201 if new, 200 if already held;
      400 on hash mismatch or invalid id; 413 over 4 MiB
    - ``GET /manifests/<work_id>`` -> manifest JSON, or 404
    - ``PUT /manifests/<work_id>`` -> JSON object body, cap 1 MiB;
      201 if new, 200 if replaced; 400 on invalid JSON/id; 413 over cap

    A stored chunk/manifest found corrupted on read is reported as 500,
    never served. Call ``serve_forever()`` (usually in a thread) to run.
    """

    class NodeHandler(http.server.BaseHTTPRequestHandler):
        server_version = "CypherAudioNode/0.1"
        # HTTP/1.1 with explicit Content-Length on every response.
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            pass  # stay silent; a volunteer node is not a log farm

        # -- helpers ----------------------------------------------------

        def _send(
            self,
            status: int,
            body: bytes,
            content_type: str,
            head_only: bool = False,
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if body and not head_only:
                self.wfile.write(body)

        def _send_json(
            self, status: int, obj: dict, head_only: bool = False
        ) -> None:
            self._send(status, _canonical_json(obj), "application/json", head_only)

        def _not_found(self, head_only: bool = False) -> None:
            self._send_json(404, {"error": "not found"}, head_only)

        def _read_body(self, cap: int) -> bytes | None:
            """Read exactly Content-Length bytes, enforcing ``cap``.

            Returns the body, or ``None`` after sending 400/411/413.
            """
            raw_length = self.headers.get("Content-Length")
            if raw_length is None:
                self._send_json(411, {"error": "Content-Length required"})
                return None
            try:
                length = int(raw_length)
            except ValueError:
                self._send_json(400, {"error": "invalid Content-Length"})
                return None
            if length < 0:
                self._send_json(400, {"error": "invalid Content-Length"})
                return None
            if length > cap:
                # Do not drain an oversized body; close the connection.
                self.close_connection = True
                self._send_json(413, {"error": f"body exceeds {cap} bytes"})
                return None
            body = self.rfile.read(length) if length else b""
            if len(body) != length:
                self._send_json(400, {"error": "body shorter than Content-Length"})
                return None
            return body

        def _route(self) -> tuple[str, str | None]:
            """Split the path into (kind, id); kind is 'other' if unknown."""
            path = urllib.parse.urlsplit(self.path).path
            if path == "/health":
                return "health", None
            for prefix, kind in (("/chunks/", "chunk"), ("/manifests/", "manifest")):
                if path.startswith(prefix):
                    return kind, path[len(prefix) :]
            return "other", None

        # -- verbs ------------------------------------------------------

        def do_GET(self) -> None:
            self._handle_get(head_only=False)

        def do_HEAD(self) -> None:
            self._handle_get(head_only=True)

        def _handle_get(self, head_only: bool) -> None:
            kind, ident = self._route()
            if kind == "health":
                self._send_json(
                    200,
                    {
                        "status": "ok",
                        "chunks": len(store.chunk_hashes()),
                        "manifests": len(store.manifest_ids()),
                    },
                    head_only,
                )
            elif kind == "chunk":
                # An invalid id (including traversal attempts) is simply
                # not something this node has: 404, never a file path.
                if not _ID_RE.match(ident or ""):
                    self._not_found(head_only)
                    return
                try:
                    data = store.get_chunk(ident)  # type: ignore[arg-type]
                except ValueError:
                    self._send_json(
                        500, {"error": "stored chunk is corrupted"}, head_only
                    )
                    return
                if data is None:
                    self._not_found(head_only)
                else:
                    self._send(200, data, "application/octet-stream", head_only)
            elif kind == "manifest":
                if not _ID_RE.match(ident or ""):
                    self._not_found(head_only)
                    return
                try:
                    manifest = store.get_manifest(ident)  # type: ignore[arg-type]
                except ValueError:
                    self._send_json(
                        500, {"error": "stored manifest is corrupted"}, head_only
                    )
                    return
                if manifest is None:
                    self._not_found(head_only)
                else:
                    self._send_json(200, manifest, head_only)
            else:
                self._not_found(head_only)

        def do_PUT(self) -> None:
            kind, ident = self._route()
            if kind == "chunk":
                if not _ID_RE.match(ident or ""):
                    self._send_json(400, {"error": "invalid chunk hash"})
                    return
                body = self._read_body(MAX_CHUNK_BYTES)
                if body is None:
                    return
                existed = store.has_chunk(ident)  # type: ignore[arg-type]
                try:
                    store.put_chunk(ident, body)  # type: ignore[arg-type]
                except ValueError:
                    self._send_json(400, {"error": "chunk hash mismatch"})
                    return
                self._send_json(
                    200 if existed else 201,
                    {"status": "ok", "hash": ident, "bytes": len(body)},
                )
            elif kind == "manifest":
                if not _ID_RE.match(ident or ""):
                    self._send_json(400, {"error": "invalid work id"})
                    return
                body = self._read_body(MAX_MANIFEST_BYTES)
                if body is None:
                    return
                try:
                    manifest = json.loads(body.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    self._send_json(400, {"error": "body is not valid JSON"})
                    return
                if not isinstance(manifest, dict):
                    self._send_json(400, {"error": "manifest must be a JSON object"})
                    return
                try:
                    existed = store.get_manifest(ident) is not None  # type: ignore[arg-type]
                except ValueError:
                    existed = True  # corrupted copy being replaced
                store.put_manifest(ident, manifest)  # type: ignore[arg-type]
                self._send_json(
                    200 if existed else 201, {"status": "ok", "work_id": ident}
                )
            else:
                self._not_found()

        # Anything else is 404, not BaseHTTPRequestHandler's default 501.
        def do_POST(self) -> None:
            self._not_found()

        def do_DELETE(self) -> None:
            self._not_found()

        def do_PATCH(self) -> None:
            self._not_found()

        def do_OPTIONS(self) -> None:
            self._not_found()

    server = http.server.ThreadingHTTPServer((host, port), NodeHandler)
    server.daemon_threads = True
    return server


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------


def _get(base_url: str, path: str, timeout: float, cap: int) -> bytes:
    url = base_url.rstrip("/") + path
    request = urllib.request.Request(url, headers={"Accept": "*/*"})
    # Total deadline, not just per-read: a peer dripping one byte at a
    # time must not hold the (single-threaded) download queue forever.
    # Four socket timeouts still leaves a slow legitimate link room.
    deadline = time.monotonic() + max(4.0 * timeout, timeout)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            parts = []
            total = 0
            read_chunk = getattr(response, "read1", response.read)
            while True:
                piece = read_chunk(65536)
                if not piece:
                    break
                parts.append(piece)
                total += len(piece)
                if total > cap:
                    raise ValueError(
                        f"response from {url} exceeds {cap} bytes"
                    )
                if time.monotonic() > deadline:
                    raise OSError(
                        f"node at {base_url} is answering too slowly; "
                        "giving up for now"
                    )
            return b"".join(parts)
    except urllib.error.HTTPError:
        raise
    except urllib.error.URLError:
        raise OSError(
            f"could not reach the node at {base_url}; "
            "it may be offline or switched off"
        ) from None


def fetch_chunk(base_url: str, hash: str, timeout: float = 10) -> bytes:  # noqa: A002
    """Fetch a chunk from a node and verify it against ``hash``.

    Raises ``ValueError`` for an invalid hash or if the bytes received do
    not hash to ``hash`` -- a node can never silently substitute content.
    Network and HTTP errors (for example 404) propagate as ``OSError``
    subclasses from :mod:`urllib`.
    """
    _validate_id(hash, "chunk hash")
    body = _get(base_url, f"/chunks/{hash}", timeout, _MAX_FETCH_CHUNK_BYTES)
    actual = hashlib.sha256(body).hexdigest()
    if actual != hash:
        raise ValueError(
            f"chunk fetched from {base_url} hashes to {actual}, not {hash}; "
            "discarding it"
        )
    return body


def fetch_manifest(base_url: str, work_id: str, timeout: float = 10) -> dict:
    """Fetch a manifest dict from a node.

    Raises ``ValueError`` for an invalid work id or a response that is
    not a JSON object. HTTP errors propagate from :mod:`urllib`.
    """
    _validate_id(work_id, "work id")
    body = _get(base_url, f"/manifests/{work_id}", timeout, _MAX_FETCH_MANIFEST_BYTES)
    try:
        manifest = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"manifest from {base_url} is not valid JSON") from exc
    if not isinstance(manifest, dict):
        raise ValueError(f"manifest from {base_url} is not a JSON object")
    return manifest


def node_health(base_url: str, timeout: float = 5) -> dict:
    """Return a node's ``/health`` dict, e.g. status and store counts."""
    body = _get(base_url, "/health", timeout, _MAX_FETCH_MANIFEST_BYTES)
    try:
        health = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"health response from {base_url} is not valid JSON") from exc
    if not isinstance(health, dict):
        raise ValueError(f"health response from {base_url} is not a JSON object")
    return health
