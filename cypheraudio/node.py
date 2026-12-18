"""Volunteer node: hash-checked chunk and manifest storage and serving.

A node is deliberately boring. It stores opaque chunks addressed by their
SHA-256 hash and work manifests addressed by their work id -- also a
SHA-256 hash, of the manifest's canonical JSON -- and it serves them over
plain HTTP to whoever asks. It needs no account and holds no authority:
every byte it serves can be checked by the receiver against the hash it
asked for, so a lying or corrupted node can waste your time but cannot
silently change a work. The identity check applies to manifests exactly
as it does to chunks, on store, on serve, and on fetch: no peer and no
unauthenticated writer can substitute a different manifest under a work
id, because the id *is* the hash of the only manifest that belongs there.

Storage layout under the node root::

    chunks/<64 lowercase hex chars>
    manifests/<64 lowercase hex chars>.json

Chapter transcripts replicate through the same chunk store: a
transcript's bytes are stored as a chunk under the manifest's
``transcript_hash`` (which is their SHA-256), so ``GET
/chunks/<transcript_hash>`` serves them with the same hash check as
audio and a fetched work is complete -- audio and searchable text --
with the origin switched off.

Identifiers are accepted only in that exact form. Anything else -- path
separators, ``..``, uppercase, other lengths -- raises ``ValueError``
before it ever touches the filesystem, which makes directory traversal
impossible by construction rather than by filtering.

Corruption policy: reads re-verify what is on disk (chunk hash, manifest
identity) and raise ``ValueError`` if it no longer matches its name.
Returning the bad bytes (or pretending the item is absent) would hide
disk corruption; raising lets the caller drop it and fetch a clean copy
from another node. The HTTP layer reports that case as 500.

Hostile-input policy: sizes are capped before allocation, JSON is parsed
strictly (no NaN/Infinity, no duplicate keys, bounded nesting and
integer size), request framing is validated exactly (duplicate or
non-canonical Content-Length and chunked bodies are refused, an
unconsumed body closes the connection instead of being reparsed as the
next request), sockets time out, and the client enforces a total
deadline covering connect, headers, and body. Error messages never echo
unbounded input.
"""

from __future__ import annotations

import hashlib
import http.client
import http.server
import io
import json
import math
import os
import re
import socket
import ssl
import tempfile
import threading
import time
import urllib.error
import urllib.parse
from pathlib import Path

from .manifest import canonical_json as _manifest_canonical_json

__all__ = [
    "MAX_CHUNK_BYTES",
    "MAX_MANIFEST_BYTES",
    "BoundedThreadingHTTPServer",
    "HeaderDeadlineMixin",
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

# Client-side read caps, bounded so a hostile server cannot exhaust
# memory -- or a metered link -- on a small device. A manifest read
# stops at the storable cap itself: nothing larger can ever be kept,
# so pulling 8 MiB of it first only spent someone's data plan.
_MAX_FETCH_CHUNK_BYTES = 64 * 1024 * 1024
_MAX_FETCH_MANIFEST_BYTES = MAX_MANIFEST_BYTES

# Strict-JSON bounds. A real manifest nests a handful of levels and its
# integers are sizes, indexes, and timestamps; anything beyond this is a
# parser attack, not a work.
_MAX_JSON_DEPTH = 100
_MAX_JSON_INT_DIGITS = 64
_MAX_JSON_NODES = 1_000_000

# Server inactivity timeout (seconds) and total budget for receiving a
# request line plus headers. A slow-loris connection is dropped, not held.
_SERVER_SOCKET_TIMEOUT = 5.0
_SERVER_HEADER_DEADLINE = 10.0

_ID_RE = re.compile(r"^[0-9a-f]{64}$")
_CONTENT_LENGTH_RE = re.compile(r"^[0-9]+$")


def _bounded_text(value: object, limit: int = 120) -> str:
    """A short, control-character-free rendering for error messages."""
    text = "".join(
        char if 32 <= ord(char) < 127 else "?" for char in str(value)
    )
    if len(text) > limit:
        text = text[:limit] + "..."
    return text


def _validate_id(value: object, kind: str) -> str:
    """Return ``value`` if it is a 64-char lowercase hex id, else raise.

    The offending value is never echoed: it is attacker-controlled and
    may be arbitrarily long.
    """
    if not isinstance(value, str) or not _ID_RE.match(value):
        raise ValueError(
            f"invalid {kind}: expected 64 lowercase hex characters"
        )
    return value


def _canonical_json(obj: object) -> bytes:
    """Canonical JSON bytes from the single identity definition.

    Delegates to :func:`cypheraudio.manifest.canonical_json` so a
    manifest hashes to its work id here exactly as everywhere else
    (NFC text, integral floats spelled as ints, no NaN/Infinity, no
    ambiguous non-JSON types). Any unserializable value is a ValueError.
    """
    return _manifest_canonical_json(obj)


def _validate_json_value(obj: object) -> None:
    """Reject values that are not plain, bounded JSON data.

    Iterative, so a deeply nested structure is a ValueError rather than
    a recursion crash. Non-string dict keys, tuples, sets, bytes,
    non-finite floats, and absurd integers are all refused: what is
    stored must read back as exactly the same value.
    """
    stack: list[tuple[object, int]] = [(obj, 0)]
    nodes = 0
    while stack:
        value, depth = stack.pop()
        nodes += 1
        if nodes > _MAX_JSON_NODES:
            raise ValueError("JSON value has too many elements")
        if depth > _MAX_JSON_DEPTH:
            raise ValueError("JSON value is nested too deeply")
        if value is None or isinstance(value, (bool, str)):
            continue
        if isinstance(value, int):
            # ~64 decimal digits; sizes and timestamps fit easily.
            if value.bit_length() > 212:
                raise ValueError("JSON integer is too large")
            continue
        if isinstance(value, float):
            if not math.isfinite(value):
                raise ValueError("JSON numbers must be finite")
            continue
        if isinstance(value, list):
            stack.extend((item, depth + 1) for item in value)
            continue
        if isinstance(value, dict):
            for key, item in value.items():
                if not isinstance(key, str):
                    raise ValueError("JSON object keys must be strings")
                stack.append((item, depth + 1))
            continue
        raise ValueError(
            f"value of type {type(value).__name__} is not valid JSON data"
        )


def _json_depth_exceeds(text: str, limit: int) -> bool:
    """True if bracket nesting in ``text`` exceeds ``limit``.

    String contents are ignored. This runs before the real parser so a
    nesting bomb is refused without recursing into it.
    """
    depth = 0
    in_string = False
    escaped = False
    for char in text:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char in "[{":
            depth += 1
            if depth > limit:
                return True
        elif char in "]}":
            depth = max(0, depth - 1)
    return False


def _strict_json_loads(raw: bytes) -> object:
    """Parse JSON strictly: no NaN/Infinity, duplicate keys, huge
    integers, non-finite floats, or deep nesting. Always ValueError."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("not valid UTF-8 JSON") from exc
    if _json_depth_exceeds(text, _MAX_JSON_DEPTH):
        raise ValueError("JSON is nested too deeply")

    def parse_int(token: str) -> int:
        if len(token.lstrip("-")) > _MAX_JSON_INT_DIGITS:
            raise ValueError("JSON integer is too large")
        return int(token)

    def parse_float(token: str) -> float:
        if len(token) > 128:
            raise ValueError("JSON number is too large")
        value = float(token)
        if not math.isfinite(value):
            raise ValueError("JSON numbers must be finite")
        return value

    def parse_constant(token: str) -> object:
        raise ValueError("NaN and Infinity are not valid JSON")

    def object_pairs(pairs: list[tuple[str, object]]) -> dict:
        obj: dict = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError("duplicate key in JSON object")
            obj[key] = value
        return obj

    try:
        return json.loads(
            text,
            parse_int=parse_int,
            parse_float=parse_float,
            parse_constant=parse_constant,
            object_pairs_hook=object_pairs,
        )
    except RecursionError as exc:
        raise ValueError("JSON is nested too deeply") from exc
    except ValueError:
        raise


def _manifest_bytes_and_id(manifest: dict) -> tuple[bytes, str]:
    """Validate a manifest dict; return (canonical bytes, work id)."""
    if not isinstance(manifest, dict):
        raise ValueError("manifest must be a JSON object (dict)")
    _validate_json_value(manifest)
    raw = _canonical_json(manifest)
    if len(raw) > MAX_MANIFEST_BYTES:
        raise ValueError(
            f"manifest is {len(raw)} bytes; the limit is "
            f"{MAX_MANIFEST_BYTES} bytes per manifest"
        )
    return raw, hashlib.sha256(raw).hexdigest()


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


def _read_bounded(path: Path, cap: int) -> bytes | None:
    """Read at most ``cap`` bytes; None if absent, ValueError if over.

    A directory (or other unreadable non-file) in place of the item is
    corruption, reported as ValueError like a hash mismatch.
    """
    try:
        with open(path, "rb") as handle:
            raw = handle.read(cap + 1)
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise ValueError("stored item is corrupted: not a readable file") from exc
    if len(raw) > cap:
        raise ValueError(
            f"stored item is larger than the {cap}-byte limit; "
            "treating it as corrupted"
        )
    return raw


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
        Storing the same chunk again is harmless and idempotent; no other
        content can ever be stored under this hash.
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
        behind ``None``. The read is size-bounded.
        """
        path = self._chunk_path(hash)
        data = _read_bounded(path, MAX_CHUNK_BYTES)
        if data is None:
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

        The work id must be the SHA-256 of the manifest's canonical
        JSON -- the same identity rule as chunks -- so an existing work
        can never be overwritten with different content, and a fresh id
        cannot be claimed for content that is not its hash. Re-storing
        the identical manifest is idempotent. Raises ``ValueError`` for
        an invalid work id, a non-dict or oversize manifest, invalid
        JSON values (NaN, sets, deep nesting, ...), or an identity
        mismatch. Returns ``work_id``.
        """
        path = self._manifest_path(work_id)
        raw, actual_id = _manifest_bytes_and_id(manifest)
        if actual_id != work_id:
            raise ValueError(
                f"manifest identity mismatch: manifest hashes to "
                f"{actual_id}, not {work_id}; refusing to store it "
                "under a work id that is not its own"
            )
        with self._lock:
            _atomic_write(path, raw)
        return work_id

    def get_manifest(self, work_id: str) -> dict | None:
        """Return the stored manifest dict, or ``None`` if absent.

        The read is size-bounded and the manifest's identity is
        re-verified: a stored file that is oversize, not strict JSON,
        not an object, or whose canonical hash is not ``work_id`` is
        corruption and raises ``ValueError`` rather than being served.
        """
        path = self._manifest_path(work_id)
        raw = _read_bounded(path, MAX_MANIFEST_BYTES)
        if raw is None:
            return None
        try:
            manifest = _strict_json_loads(raw)
        except ValueError as exc:
            raise ValueError(
                f"stored manifest {work_id} is corrupted: not valid JSON"
            ) from exc
        if not isinstance(manifest, dict):
            raise ValueError(
                f"stored manifest {work_id} is corrupted: not a JSON object"
            )
        _validate_json_value(manifest)
        if hashlib.sha256(_canonical_json(manifest)).hexdigest() != work_id:
            raise ValueError(
                f"stored manifest {work_id} is corrupted: its content "
                "does not hash to its work id; drop it and fetch a "
                "clean copy"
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

    def stored_bytes(self) -> int:
        """Total bytes of stored chunks and manifests (foreign ignored)."""
        total = 0
        for chunk_hash in self.chunk_hashes():
            try:
                total += self._chunk_path(chunk_hash).stat().st_size
            except OSError:
                pass
        for work_id in self.manifest_ids():
            try:
                total += self._manifest_path(work_id).stat().st_size
            except OSError:
                pass
        return total


# ---------------------------------------------------------------------------
# Deadline-enforcing socket reads (shared by server headers and client)
# ---------------------------------------------------------------------------


class _DeadlineRaw(io.RawIOBase):
    """Raw reader that enforces an absolute deadline on every recv.

    Each recv gets a socket timeout of ``min(per-read timeout, time
    left until the deadline)``, so a peer dripping one byte at a time
    -- each byte inside the per-read timeout -- still hits the total
    deadline. ``deadline`` may be a callable returning the current
    absolute deadline (or None for inactivity-timeout only).
    """

    def __init__(
        self,
        sock: socket.socket,
        deadline,
        per_read_timeout: float,
        on_close=None,
    ):
        super().__init__()
        self._sock = sock
        self._deadline = deadline
        self._per_read_timeout = per_read_timeout
        self._on_close = on_close

    def readable(self) -> bool:
        return True

    def readinto(self, buffer) -> int:  # noqa: ANN001 - io protocol
        deadline = self._deadline() if callable(self._deadline) else self._deadline
        timeout = self._per_read_timeout
        if deadline is not None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("deadline exceeded while receiving")
            timeout = min(timeout, remaining)
        self._sock.settimeout(timeout)
        try:
            return self._sock.recv_into(buffer)
        except socket.timeout as exc:
            raise TimeoutError("timed out while receiving") from exc

    def close(self) -> None:
        # The socket itself is owned by the server / client wrapper;
        # notify it so it can drop its reference.
        if not self.closed:
            super().close()
            if self._on_close is not None:
                self._on_close()


class _DeadlineSocket:
    """Socket wrapper for http.client with a total receive deadline.

    Close semantics mirror a real socket with makefile() readers:
    http.client closes the socket as soon as it sees the response will
    close, while the body is still read through the buffered reader.
    So close() only marks the wrapper closed; the underlying fd is
    released once the last reader closes too.
    """

    def __init__(
        self, sock: socket.socket, deadline: float, per_read_timeout: float
    ):
        self._sock = sock
        self._deadline = deadline
        self._per_read_timeout = per_read_timeout
        self._open_readers = 0
        self._close_requested = False
        self._underlying_closed = False

    def sendall(self, data: bytes) -> None:
        remaining = self._deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("deadline exceeded while sending")
        self._sock.settimeout(min(self._per_read_timeout, remaining))
        self._sock.sendall(data)

    def makefile(self, mode: str = "rb", buffering=None, **_kwargs):  # noqa: ANN001
        if "r" not in mode:
            return self._sock.makefile(mode, buffering=buffering or -1)
        self._open_readers += 1
        raw = _DeadlineRaw(
            self._sock,
            self._deadline,
            self._per_read_timeout,
            on_close=self._reader_closed,
        )
        size = buffering if isinstance(buffering, int) and buffering > 0 else 8192
        return io.BufferedReader(raw, buffer_size=size)

    def _reader_closed(self) -> None:
        self._open_readers -= 1
        self._maybe_close_underlying()

    def _maybe_close_underlying(self) -> None:
        if (
            self._close_requested
            and self._open_readers <= 0
            and not self._underlying_closed
        ):
            self._underlying_closed = True
            try:
                self._sock.close()
            except OSError:
                pass

    def settimeout(self, timeout: float | None) -> None:
        self._sock.settimeout(timeout)

    def close(self) -> None:
        self._close_requested = True
        self._maybe_close_underlying()


# ---------------------------------------------------------------------------
# HTTP server
# ---------------------------------------------------------------------------

MAX_SERVER_CONNECTIONS = 32


class BoundedThreadingHTTPServer(http.server.ThreadingHTTPServer):
    """Threading HTTP server with a hard simultaneous-connection cap.

    ``ThreadingHTTPServer`` alone spawns a thread per accepted
    socket with no bound, so a peer opening thousands of slow
    connections (slow-loris) exhausts threads/memory on a cheap
    machine before any handler-level rate limit runs. Here the cap
    is enforced at accept time: beyond ``max_connections`` the
    socket is closed immediately and no thread is spawned. Every
    VOX server (node, mesh shelf, meeting point, local player)
    uses this class.
    """

    daemon_threads = True
    max_connections = MAX_SERVER_CONNECTIONS

    def __init__(self, server_address, handler_class,
                 max_connections: int | None = None):
        if max_connections is not None:
            if max_connections <= 0:
                raise ValueError("max_connections must be positive")
            self.max_connections = int(max_connections)
        self._connection_semaphore = threading.BoundedSemaphore(
            self.max_connections)
        super().__init__(server_address, handler_class)

    def process_request(self, request, client_address):
        if not self._connection_semaphore.acquire(blocking=False):
            try:
                request.shutdown(socket.SHUT_RDWR)
            except (OSError, AttributeError):
                pass
            try:
                request.close()
            except (OSError, AttributeError):
                pass
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._connection_semaphore.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._connection_semaphore.release()

    def handle_error(self, request, client_address):
        # A hostile or vanished peer must not print tracebacks or
        # disturb the server; the connection is already dropped.
        pass


class HeaderDeadlineMixin:
    """Total deadline for receiving one request line + headers.

    A per-read socket timeout alone is defeated by dripping one
    byte at a time: a local flood of incomplete requests then holds
    every slot of the connection cap indefinitely and the interface
    behind it never answers again. With a total deadline each
    incomplete request is dropped within
    ``header_deadline_seconds`` and its slot returns, so the flood
    can delay the interface by at most that long, never trap it.
    The deadline covers headers only; once they are in, the body
    and the response run under the handler's ordinary inactivity
    ``timeout`` (uploads, audio streaming, long-poll relays).
    Every VOX HTTP handler mixes this in.
    """

    header_deadline_seconds = _SERVER_HEADER_DEADLINE

    def setup(self) -> None:
        super().setup()  # type: ignore[misc]
        self._header_deadline: float | None = None
        per_read = min(float(getattr(self, "timeout", None)
                             or _SERVER_SOCKET_TIMEOUT),
                       float(self.header_deadline_seconds))
        self.rfile = io.BufferedReader(
            _DeadlineRaw(
                self.connection,  # type: ignore[attr-defined]
                lambda: self._header_deadline,
                per_read,
            ),
            buffer_size=8192,
        )

    def handle(self) -> None:
        try:
            super().handle()  # type: ignore[misc]
        except (TimeoutError, ConnectionError, OSError):
            # Timed-out, reset, or vanished peer: drop the
            # connection quietly; the server keeps serving.
            self.close_connection = True  # type: ignore[attr-defined]

    def handle_one_request(self) -> None:
        self._header_deadline = (
            time.monotonic() + float(self.header_deadline_seconds))
        try:
            super().handle_one_request()  # type: ignore[misc]
        finally:
            self._header_deadline = None
            self._restore_socket_timeout()

    def parse_request(self) -> bool:
        try:
            return super().parse_request()  # type: ignore[misc]
        finally:
            # Headers are in (or the request failed); the header
            # deadline no longer applies to the body.
            self._header_deadline = None
            self._restore_socket_timeout()

    def _restore_socket_timeout(self) -> None:
        try:
            self.connection.settimeout(  # type: ignore[attr-defined]
                getattr(self, "timeout", None)
                or _SERVER_SOCKET_TIMEOUT)
        except OSError:
            pass


def make_server(
    store: NodeStore,
    host: str = "127.0.0.1",
    port: int = 0,
    max_store_bytes: int | None = None,
) -> http.server.ThreadingHTTPServer:
    """Build (but do not start) an HTTP server serving ``store``.

    Routes (everything else is a JSON 404; unknown methods are a JSON
    405; there is no directory listing):

    - ``GET /health`` -> ``{"status": "ok", "chunks": n, "manifests": m}``
    - ``GET /chunks/<hash>`` -> chunk bytes, or 404
    - ``HEAD`` on any GET route -> same headers, no body
    - ``PUT /chunks/<hash>`` -> 201 if new, 200 if already held;
      400 on hash mismatch or invalid id; 413 over 4 MiB
    - ``GET /manifests/<work_id>`` -> manifest JSON, or 404
    - ``PUT /manifests/<work_id>`` -> JSON object body whose canonical
      hash is the work id, cap 1 MiB; 201 if new, 200 if already held;
      400 on invalid JSON/id/identity; 413 over cap

    ``max_store_bytes`` bounds what unauthenticated remote uploads may
    add: a new chunk/manifest that would grow the store past the cap
    is refused with 507 (re-uploading what is already held still
    works). Without a cap, anyone who can reach the node could fill
    the volunteer's disk with distinct valid chunks, one 4 MiB PUT at
    a time. Local ingest is never capped by this; it is the operator's
    own choice.

    A stored chunk/manifest found corrupted on read is reported as a
    JSON 500, never served. Request framing is strict: duplicate or
    non-canonical Content-Length and chunked bodies are refused, and a
    body the handler does not consume closes the connection so it can
    never be reparsed as the next request. Call ``serve_forever()``
    (usually in a thread) to run.
    """
    if max_store_bytes is not None and max_store_bytes <= 0:
        raise ValueError("max_store_bytes must be positive or None")
    _budget_lock = threading.Lock()
    _budget_used = [store.stored_bytes() if max_store_bytes else 0]

    def _reserve_store_bytes(amount: int) -> bool:
        """Claim ``amount`` of the remote-upload budget, if it fits."""
        if max_store_bytes is None:
            return True
        with _budget_lock:
            if _budget_used[0] + amount > max_store_bytes:
                return False
            _budget_used[0] += amount
            return True

    def _release_store_bytes(amount: int) -> None:
        if max_store_bytes is None:
            return
        with _budget_lock:
            _budget_used[0] = max(0, _budget_used[0] - amount)

    class NodeHandler(HeaderDeadlineMixin,
                      http.server.BaseHTTPRequestHandler):
        # No version numbers: the Server header must not leak the
        # runtime or its version to whoever asks.
        server_version = "CypherAudioNode"
        sys_version = ""
        # HTTP/1.1 with explicit Content-Length on every response.
        protocol_version = "HTTP/1.1"
        # Inactivity timeout on the connection socket (slow-loris).
        timeout = _SERVER_SOCKET_TIMEOUT

        def version_string(self) -> str:
            return "CypherAudioNode"

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            pass  # stay silent; a volunteer node is not a log farm

        def send_error(self, code, message=None, explain=None) -> None:  # noqa: ANN001
            # JSON errors for everything, including unknown methods
            # (501 from the base class becomes 405) and oversized
            # headers/request lines. Nothing attacker-controlled is
            # echoed, and the connection always closes: after a parse
            # failure the stream position cannot be trusted.
            if code == 501:
                code = 405
            self.close_connection = True
            errors = {
                400: "bad request",
                404: "not found",
                405: "method not allowed",
                411: "length required",
                413: "body too large",
                414: "request target too long",
                431: "request headers too large",
            }
            try:
                self._send_json(
                    code,
                    {"error": errors.get(code, "request refused")},
                    head_only=getattr(self, "command", None) == "HEAD",
                )
            except (OSError, ValueError):
                pass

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
            if self.close_connection:
                self.send_header("Connection", "close")
            self.end_headers()
            if body and not head_only:
                self.wfile.write(body)

        def _send_json(
            self, status: int, obj: dict, head_only: bool = False
        ) -> None:
            self._send(status, _canonical_json(obj), "application/json", head_only)

        def _not_found(self, head_only: bool = False) -> None:
            self._send_json(404, {"error": "not found"}, head_only)

        def _prepare(self, consumes_body: bool, head_only: bool = False) -> bool:
            """Validate request framing before handling.

            Returns False after sending a 400 for framing this node
            refuses (duplicate/non-canonical Content-Length, chunked
            transfer encoding, or both length and chunking -- the
            classic smuggling shapes). If the handler will not consume
            a declared body, the connection is marked to close after
            the response so the body can never be reparsed as the next
            request on a keep-alive connection.
            """
            lengths = self.headers.get_all("Content-Length") or []
            encodings = self.headers.get_all("Transfer-Encoding") or []
            if len(lengths) > 1:
                self.close_connection = True
                self._send_json(
                    400, {"error": "duplicate Content-Length"}, head_only
                )
                return False
            if lengths and not _CONTENT_LENGTH_RE.match(lengths[0].strip()):
                self.close_connection = True
                self._send_json(
                    400, {"error": "invalid Content-Length"}, head_only
                )
                return False
            if encodings:
                # Chunked (or any transfer-encoded) bodies are not
                # accepted; refusing and closing keeps the stream from
                # desynchronising.
                self.close_connection = True
                self._send_json(
                    400,
                    {"error": "transfer-encoded bodies are not accepted"},
                    head_only,
                )
                return False
            if not consumes_body and lengths:
                if lengths[0].strip().lstrip("0"):
                    # A non-empty body nobody will read: close after
                    # responding rather than reparsing it.
                    self.close_connection = True
            return True

        def _read_body(self, cap: int) -> bytes | None:
            """Read exactly Content-Length bytes, enforcing ``cap``.

            Framing was validated by :meth:`_prepare`. Returns the
            body, or ``None`` after sending 400/411/413.
            """
            raw_length = self.headers.get("Content-Length")
            if raw_length is None:
                self._send_json(411, {"error": "Content-Length required"})
                return None
            digits = raw_length.strip().lstrip("0") or "0"
            # Compare as digit strings first: a length with thousands
            # of digits must not reach int() (or memory) at all.
            if len(digits) > len(str(cap)) or int(digits) > cap:
                # Do not drain an oversized body; close the connection
                # so a pipelined request inside it is never executed.
                self.close_connection = True
                self._send_json(413, {"error": f"body exceeds {cap} bytes"})
                return None
            length = int(digits)
            parts = []
            remaining = length
            while remaining:
                piece = self.rfile.read(min(remaining, 65536))
                if not piece:
                    self.close_connection = True
                    self._send_json(
                        400, {"error": "body shorter than Content-Length"}
                    )
                    return None
                parts.append(piece)
                remaining -= len(piece)
            return b"".join(parts)

        def _route(self) -> tuple[str, str | None]:
            """Split the path into (kind, id); kind is 'other' if unknown."""
            try:
                path = urllib.parse.urlsplit(self.path).path
            except ValueError:
                return "other", None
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
            if not self._prepare(consumes_body=False, head_only=head_only):
                return
            kind, ident = self._route()
            if kind == "health":
                try:
                    counts = {
                        "status": "ok",
                        "chunks": len(store.chunk_hashes()),
                        "manifests": len(store.manifest_ids()),
                    }
                except (ValueError, OSError):
                    self._send_json(
                        500, {"error": "node store is unavailable"}, head_only
                    )
                    return
                self._send_json(200, counts, head_only)
            elif kind == "chunk":
                # An invalid id (including traversal attempts) is simply
                # not something this node has: 404, never a file path.
                if not _ID_RE.match(ident or ""):
                    self._not_found(head_only)
                    return
                try:
                    data = store.get_chunk(ident)  # type: ignore[arg-type]
                except (ValueError, OSError):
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
                except (ValueError, OSError):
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
            valid_route = kind in ("chunk", "manifest") and bool(
                _ID_RE.match(ident or "")
            )
            # An invalid-route PUT does not consume its body: _prepare
            # closes the connection so the body is never reparsed.
            if not self._prepare(consumes_body=valid_route):
                return
            if kind == "chunk":
                if not valid_route:
                    self._send_json(400, {"error": "invalid chunk hash"})
                    return
                body = self._read_body(MAX_CHUNK_BYTES)
                if body is None:
                    return
                existed = store.has_chunk(ident)  # type: ignore[arg-type]
                reserved = 0 if existed else len(body)
                if reserved and not _reserve_store_bytes(reserved):
                    self._send_json(
                        507, {"error": "node storage budget is full"}
                    )
                    return
                try:
                    store.put_chunk(ident, body)  # type: ignore[arg-type]
                except ValueError:
                    _release_store_bytes(reserved)
                    self._send_json(400, {"error": "chunk hash mismatch"})
                    return
                except OSError:
                    _release_store_bytes(reserved)
                    self._send_json(500, {"error": "node store is unavailable"})
                    return
                self._send_json(
                    200 if existed else 201,
                    {"status": "ok", "hash": ident, "bytes": len(body)},
                )
            elif kind == "manifest":
                if not valid_route:
                    self._send_json(400, {"error": "invalid work id"})
                    return
                body = self._read_body(MAX_MANIFEST_BYTES)
                if body is None:
                    return
                try:
                    manifest = _strict_json_loads(body)
                except ValueError:
                    self._send_json(400, {"error": "body is not valid JSON"})
                    return
                if not isinstance(manifest, dict):
                    self._send_json(400, {"error": "manifest must be a JSON object"})
                    return
                existed = ident in store.manifest_ids()
                reserved = 0 if existed else len(body)
                if reserved and not _reserve_store_bytes(reserved):
                    self._send_json(
                        507, {"error": "node storage budget is full"}
                    )
                    return
                try:
                    # Identity is verified inside put_manifest: content
                    # that does not hash to the work id is a 400 and
                    # never overwrites the work already held.
                    store.put_manifest(ident, manifest)  # type: ignore[arg-type]
                except ValueError:
                    _release_store_bytes(reserved)
                    self._send_json(
                        400,
                        {
                            "error": "manifest does not hash to its work id "
                            "or is not valid manifest data"
                        },
                    )
                    return
                except OSError:
                    _release_store_bytes(reserved)
                    self._send_json(500, {"error": "node store is unavailable"})
                    return
                self._send_json(
                    200 if existed else 201, {"status": "ok", "work_id": ident}
                )
            else:
                self._not_found()

        # Anything else known is 404; unknown methods fall through to
        # send_error, which answers a JSON 405. Bodies are never
        # consumed here, so _prepare closes the connection after the
        # response whenever one was declared.
        def do_POST(self) -> None:
            if self._prepare(consumes_body=False):
                self._not_found()

        def do_DELETE(self) -> None:
            if self._prepare(consumes_body=False):
                self._not_found()

        def do_PATCH(self) -> None:
            if self._prepare(consumes_body=False):
                self._not_found()

        def do_OPTIONS(self) -> None:
            if self._prepare(consumes_body=False):
                self._not_found()

    return BoundedThreadingHTTPServer((host, port), NodeHandler)


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------


def _validate_timeout(timeout: float) -> float:
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        raise ValueError("timeout must be a positive number of seconds")
    value = float(timeout)
    if not math.isfinite(value) or value <= 0:
        raise ValueError("timeout must be a positive number of seconds")
    return value


def _validate_base_url(base_url: str) -> urllib.parse.SplitResult:
    """Validate a node base URL: http(s) only, no credentials, no query.

    A node address is untrusted input (catalogs, peers), so file:// and
    friends must never turn a fetch into a local-file read, and embedded
    credentials must never be sent or echoed.
    """
    if (
        not isinstance(base_url, str)
        or len(base_url) > 2048
        or any(ord(char) <= 32 or ord(char) == 127 for char in base_url)
    ):
        raise ValueError("invalid node address")
    try:
        parts = urllib.parse.urlsplit(base_url)
        port = parts.port  # raises on a malformed/out-of-range port
    except ValueError as exc:
        raise ValueError("invalid node address") from exc
    if parts.scheme not in ("http", "https"):
        raise ValueError(
            "node address must start with http:// or https://; "
            f"refusing {_bounded_text(base_url)}"
        )
    if not parts.hostname or parts.username or parts.password:
        raise ValueError("invalid node address")
    if parts.query or parts.fragment:
        raise ValueError("invalid node address")
    try:
        parts.hostname.encode("idna")
    except (UnicodeError, ValueError) as exc:
        raise ValueError("invalid node address") from exc
    _ = port
    return parts


def _origin(parts: urllib.parse.SplitResult) -> tuple[str, str, int]:
    default_port = 443 if parts.scheme == "https" else 80
    return (parts.scheme, (parts.hostname or "").lower(), parts.port or default_port)


def _get(base_url: str, path: str, timeout: float, cap: int) -> bytes:
    """GET ``path`` from a node under a total deadline.

    The deadline (four socket timeouts, leaving a slow legitimate link
    room) covers connect, response headers, redirects, and body: a
    peer dripping one byte at a time cannot hold the download queue
    forever. Redirects are followed only within the same origin; a
    cross-origin redirect is refused without contacting the target.
    """
    timeout = _validate_timeout(timeout)
    base = _validate_base_url(base_url)
    prefix = base.path.rstrip("/")
    current = urllib.parse.urlunsplit(
        (base.scheme, base.netloc, prefix + path, "", "")
    )
    initial_origin = _origin(base)
    deadline = time.monotonic() + 4.0 * timeout

    for redirect_count in range(6):
        try:
            parts = urllib.parse.urlsplit(current)
            port = parts.port
        except ValueError as exc:
            raise ValueError("invalid node address") from exc
        if (
            parts.scheme not in ("http", "https")
            or not parts.hostname
            or parts.username
            or parts.password
        ):
            raise ValueError("invalid node address")
        if _origin(parts) != initial_origin:
            raise ValueError(
                "node tried to redirect to a different origin; refusing"
            )
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise OSError(
                f"node at {_bounded_text(base_url)} is answering too "
                "slowly; giving up for now"
            )
        connect_timeout = min(timeout, remaining)
        host = parts.hostname
        effective_port = port or (443 if parts.scheme == "https" else 80)
        try:
            sock = socket.create_connection(
                (host, effective_port), timeout=connect_timeout
            )
        except OSError as exc:
            raise OSError(
                f"could not reach the node at {_bounded_text(base_url)}; "
                f"it may be offline or switched off ({type(exc).__name__})"
            ) from None
        try:
            if parts.scheme == "https":
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("deadline exceeded before TLS handshake")
                sock.settimeout(min(timeout, remaining))
                context = ssl.create_default_context()
                sock = context.wrap_socket(sock, server_hostname=host)
            connection = http.client.HTTPConnection(
                host, effective_port, timeout=timeout
            )
            connection.sock = _DeadlineSocket(sock, deadline, timeout)  # type: ignore[assignment]
            sock = None  # owned by the connection now
            try:
                request_path = urllib.parse.quote(
                    parts.path or "/",
                    safe="/%:@!$&'()*+,;=~._-",
                )
                if parts.query:
                    request_path += "?" + urllib.parse.quote(
                        parts.query, safe="/%:@!$&'()*+,;=~._-?|"
                    )
                connection.request(
                    "GET",
                    request_path,
                    headers={
                        "Accept": "*/*",
                        "Accept-Encoding": "identity",
                        "Connection": "close",
                        "User-Agent": "CypherAudioNode",
                    },
                )
                response = connection.getresponse()
                lengths = response.headers.get_all("Content-Length") or []
                encodings = response.headers.get_all("Transfer-Encoding") or []
                if len(lengths) > 1 or (lengths and encodings):
                    raise OSError(
                        f"node at {_bounded_text(base_url)} sent ambiguous "
                        "response framing; refusing it"
                    )
                if response.status in (301, 302, 303, 307, 308):
                    location = response.headers.get("Location")
                    if location is None or len(location) > 8192:
                        raise urllib.error.HTTPError(
                            _bounded_text(current, 512),
                            response.status,
                            "redirect without a usable location",
                            response.headers,
                            io.BytesIO(b""),
                        )
                    target = urllib.parse.urljoin(current, location)
                    try:
                        target_parts = urllib.parse.urlsplit(target)
                        _ = target_parts.port
                    except ValueError as exc:
                        raise ValueError(
                            "node sent an invalid redirect; refusing it"
                        ) from exc
                    if (
                        target_parts.scheme not in ("http", "https")
                        or target_parts.username
                        or target_parts.password
                        or _origin(target_parts) != initial_origin
                    ):
                        # Refused before any contact with the target.
                        raise ValueError(
                            "node tried to redirect to a different "
                            "origin; refusing"
                        )
                    if redirect_count == 5:
                        raise OSError(
                            f"node at {_bounded_text(base_url)} redirects "
                            "too many times; giving up"
                        )
                    current = target
                    continue
                if response.status != 200:
                    # Bounded error body, for callers that inspect it.
                    try:
                        error_body = response.read(65537)[:65536]
                    except (OSError, http.client.HTTPException):
                        error_body = b""
                    raise urllib.error.HTTPError(
                        _bounded_text(current, 512),
                        response.status,
                        _bounded_text(response.reason or "HTTP error", 120),
                        response.headers,
                        io.BytesIO(error_body),
                    )
                if lengths:
                    declared = lengths[0].strip()
                    if not _CONTENT_LENGTH_RE.match(declared):
                        raise OSError(
                            f"node at {_bounded_text(base_url)} sent an "
                            "invalid Content-Length; refusing it"
                        )
                    digits = declared.lstrip("0") or "0"
                    if len(digits) > len(str(cap)) or int(digits) > cap:
                        raise ValueError(
                            f"response from {_bounded_text(base_url)} "
                            f"exceeds {cap} bytes"
                        )
                parts_body = []
                total = 0
                while True:
                    piece = response.read(65536)
                    if not piece:
                        break
                    parts_body.append(piece)
                    total += len(piece)
                    if total > cap:
                        raise ValueError(
                            f"response from {_bounded_text(base_url)} "
                            f"exceeds {cap} bytes"
                        )
                return b"".join(parts_body)
            finally:
                connection.close()
        except urllib.error.HTTPError:
            raise
        except ValueError:
            raise
        except (
            TimeoutError,
            ConnectionError,
            OSError,
            http.client.HTTPException,
        ) as exc:
            if time.monotonic() >= deadline:
                raise OSError(
                    f"node at {_bounded_text(base_url)} is answering too "
                    "slowly; giving up for now"
                ) from None
            raise OSError(
                f"could not reach the node at {_bounded_text(base_url)}; "
                f"it may be offline or switched off ({type(exc).__name__})"
            ) from None
        finally:
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
    raise OSError(f"node at {_bounded_text(base_url)} redirects too many times")


def fetch_chunk(base_url: str, hash: str, timeout: float = 10) -> bytes:  # noqa: A002
    """Fetch a chunk from a node and verify it against ``hash``.

    Raises ``ValueError`` for an invalid hash, a non-http(s) node
    address, or if the bytes received do not hash to ``hash`` -- a node
    can never silently substitute content. Network and HTTP errors
    (for example 404) propagate as ``OSError`` subclasses.
    """
    _validate_id(hash, "chunk hash")
    body = _get(base_url, f"/chunks/{hash}", timeout, _MAX_FETCH_CHUNK_BYTES)
    actual = hashlib.sha256(body).hexdigest()
    if actual != hash:
        raise ValueError(
            f"chunk fetched from {_bounded_text(base_url)} hashes to "
            f"{actual}, not {hash}; discarding it"
        )
    return body


def fetch_manifest(base_url: str, work_id: str, timeout: float = 10) -> dict:
    """Fetch a manifest dict from a node and verify its identity.

    The manifest's canonical-JSON hash must equal ``work_id``, exactly
    as chunk bytes must hash to the chunk hash: a peer answering with a
    substituted manifest is caught. Raises ``ValueError`` for an
    invalid work id, a non-http(s) node address, hostile or non-object
    JSON, or an identity mismatch. HTTP errors propagate as ``OSError``
    subclasses.
    """
    _validate_id(work_id, "work id")
    body = _get(base_url, f"/manifests/{work_id}", timeout, _MAX_FETCH_MANIFEST_BYTES)
    try:
        manifest = _strict_json_loads(body)
    except ValueError as exc:
        raise ValueError(
            f"manifest from {_bounded_text(base_url)} is not valid JSON"
        ) from exc
    if not isinstance(manifest, dict):
        raise ValueError(
            f"manifest from {_bounded_text(base_url)} is not a JSON object"
        )
    _validate_json_value(manifest)
    actual_id = hashlib.sha256(_canonical_json(manifest)).hexdigest()
    if actual_id != work_id:
        raise ValueError(
            f"manifest fetched from {_bounded_text(base_url)} hashes to "
            f"{actual_id}, not {work_id}; discarding it"
        )
    return manifest


def node_health(base_url: str, timeout: float = 5) -> dict:
    """Return a node's ``/health`` dict, e.g. status and store counts."""
    body = _get(base_url, "/health", timeout, _MAX_FETCH_MANIFEST_BYTES)
    try:
        health = _strict_json_loads(body)
    except ValueError as exc:
        raise ValueError(
            f"health response from {_bounded_text(base_url)} is not valid JSON"
        ) from exc
    if not isinstance(health, dict):
        raise ValueError(
            f"health response from {_bounded_text(base_url)} is not a JSON object"
        )
    _validate_json_value(health)
    return health
