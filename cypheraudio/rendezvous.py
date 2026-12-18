"""Meeting point ("ponto de encontro") anyone can run.

A meeting point is a small, replaceable carrier -- not an authority
and not a server of ours. It does two things for shelves that opt in:

* carries signed, expiring announcements (``POST /announce``,
  ``GET /announcements``) so nodes can find each other; it cannot
  forge or repoint an announcement, because each one is signed by
  the shelf's own key and verified on arrival and again by readers;
* relays fetches (``/relay/*``) for nodes behind carrier-grade NAT
  that cannot accept inbound connections: the serving node polls
  outbound for requests, answers with the same bytes its direct
  server would give, and the requester verifies hashes/signatures
  end to end, so the relay can withhold but never substitute.

Everything is in memory, capped, rate-limited, and forgotten on
restart; shelves re-announce every sync round. Run several, run
your own, or run none -- same-network discovery, the public
distributed hash table, and manual addresses keep working without
any meeting point. Put it behind HTTPS when the path to it should
not see announcement metadata.

Usage: ``python3 -m cypheraudio rendezvous --host 0.0.0.0 --port 8772``
"""

from __future__ import annotations

import base64
import hashlib
import http.server
import json
import re
import secrets
import threading
import time
import urllib.parse

from .manifest import canonical_json
from .network import (address_allowed, record_announcement_mark,
                      validate_announcement)
from .node import BoundedThreadingHTTPServer, HeaderDeadlineMixin
from .signing import verify

__all__ = ["make_rendezvous_server", "serve_rendezvous"]

MAX_ANNOUNCEMENTS = 1000
MAX_BODY_BYTES = 64 * 1024
MAX_RELAY_BODY_BYTES = 4 * 1024 * 1024 + 1024 * 1024  # b64 headroom
MAX_QUEUE_PER_NODE = 32
MAX_PENDING = 512
RATE_PER_MINUTE = 600
# Long-poll/fetch waits hold connections, so the cap is generous --
# but it is a hard cap: beyond it sockets close without a thread.
MAX_CONNECTIONS = 256
POLL_WAIT_SECONDS = 25
FETCH_WAIT_SECONDS = 30
# A relay proof is accepted this far either side of the meeting
# point's clock (cheap devices drift). Freshness alone is not
# single use, though: polling drains a shelf's queue, so one
# captured poll proof replayed inside the window stole every
# fetch queued for that shelf -- the shelf never saw them, the
# requesters timed out, and the replayer learned which chunks
# people asked for. Current nodes therefore sign a random nonce
# into each poll and the nonce is spent on first use, before the
# long wait, so a replay racing the genuine poll loses too.
RELAY_PROOF_WINDOW_SECONDS = 300
# Spent nonces live at most until their proof could no longer be
# accepted (<= 600 s for a clock at the window's edge). The cap
# fails closed -- a full registry refuses new nonce polls rather
# than forgetting an unexpired nonce and quietly re-opening the
# replay -- so a Sybil flood can delay nonce polling here, never
# downgrade it. Rate and connection caps bound how fast anyone
# can fill it: each entry costs a valid signature and a poll.
MAX_USED_POLL_NONCES = 65536
# Once an identity polls with a nonce here, legacy (nonce-less)
# proofs for it are refused for this long after its last nonce
# poll: a proof captured before the node upgraded, or squeezed
# out of it by a fake refusal in flight, cannot be replayed at a
# meeting point that has already seen the node do better. The
# honest cost: downgrading VOX under the same identity waits out
# this hour (or a meeting-point restart) before legacy polls
# work again here. In memory like everything in this file.
NONCE_PIN_SECONDS = 3600
MAX_NONCE_PINS = 4096
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_HEX32 = re.compile(r"^[0-9a-f]{32}$")
_RELAY_PATH = re.compile(
    r"^(/health|/vox/(announcement|catalog|catalogs|peers)"
    r"|/chunks/[0-9a-f]{64}|/manifests/[0-9a-f]{64}"
    r"|/vox/have/[0-9a-f]{64})$")


class _MeetingPoint:
    def __init__(self, clock=time.time):
        # Wall clock only, and only so a test can move expiry and
        # proof windows forward instead of sleeping through them
        # (a real one-second window flaked under load: the POST
        # could arrive after the announcement it carried had
        # already expired). The default is the clock this file
        # always used; waits and rate limits stay monotonic, so a
        # moved wall clock can never stretch or shorten a wait.
        self._clock = clock
        self.lock = threading.Lock()
        self.condition = threading.Condition(self.lock)
        self.announcements: dict[str, dict] = {}
        # Replay high-water marks, kept past an announcement's own
        # expiry: a short-lived new announcement expiring must not
        # make room for a long-lived older one to be replayed.
        # In memory like everything here; a restart forgets them
        # with the announcements themselves.
        self.announcement_marks: dict[str, int] = {}
        self.queues: dict[str, list[dict]] = {}
        self.pending: dict[str, dict] = {}
        self.rate: dict[str, list[float]] = {}
        # This run's name, signed into every nonce poll (served at
        # /health). Without it a poll captured at one meeting
        # point was a fresh, unspent proof at every other point
        # the shelf polls, renewable with each new poll; with it,
        # a restart also retires every captured proof, because
        # the new run has a new name and no spent-nonce memory
        # is needed to refuse the old one's.
        self.point_id = secrets.token_hex(16)
        # (public_key, nonce) -> last second its proof is accepted
        self.used_poll_nonces: dict[tuple[str, str], int] = {}
        # public_key -> legacy proofs refused until this second
        self.nonce_pins: dict[str, int] = {}

    def now(self) -> int:
        return int(self._clock())

    def rate_ok(self, source: str) -> bool:
        return self.rate_wait(source) is None

    def rate_wait(self, source: str) -> int | None:
        """None inside the cap, else seconds until a slot frees.

        The cap never moves; the refusal names its own pause, so
        an honest client waits once instead of guessing.
        """
        now = time.monotonic()
        with self.lock:
            bucket = [t for t in self.rate.get(source, [])
                      if now - t < 60]
            if len(bucket) >= RATE_PER_MINUTE:
                self.rate[source] = bucket
                return max(1, int(60 - (now - min(bucket))) + 1)
            bucket.append(now)
            self.rate[source] = bucket
            if len(self.rate) > 10000:
                self.rate = {source: bucket}
            return None

    def announce(self, data: object) -> bool:
        announcement = validate_announcement(
            data, now=self.now(), allow_private_relay=True)
        if announcement is None:
            return False
        # Announcements carried here travel to strangers: a home
        # address inside one would leak and could turn readers
        # into probes of that LAN. The signed payload cannot be
        # edited, so such announcements are refused whole. (The
        # relay may be this meeting point itself, which the node
        # configured; readers apply their own relay policy.)
        if not all(address_allowed(a)
                   for a in announcement["addresses"]):
            return False
        with self.lock:
            if len(self.announcements) >= MAX_ANNOUNCEMENTS and \
                    announcement["public_key"] not in self.announcements:
                self._prune_locked()
                if len(self.announcements) >= MAX_ANNOUNCEMENTS:
                    return False
            # Anyone may POST here, so without this gate a captured
            # announcement replayed inside its validity window
            # replaced the current one and pointed every reader at
            # where the shelf used to be.
            if not record_announcement_mark(
                    self.announcement_marks, announcement):
                return False
            self.announcements[announcement["public_key"]] = announcement
            return True

    def _prune_locked(self) -> None:
        now = self.now()
        expired = [key for key, value in self.announcements.items()
                   if value["expires_at"] <= now]
        for key in expired:
            del self.announcements[key]

    def list_announcements(self) -> list[dict]:
        with self.lock:
            self._prune_locked()
            return list(self.announcements.values())[:200]

    def queue_fetch(self, public_key: str, path: str) -> dict | None:
        with self.condition:
            if len(self.pending) >= MAX_PENDING:
                return None
            queue = self.queues.setdefault(public_key, [])
            if len(queue) >= MAX_QUEUE_PER_NODE:
                return None
            request_id = secrets.token_hex(16)
            entry = {"id": request_id, "path": path,
                     "public_key": public_key, "result": None,
                     "created": time.monotonic()}
            queue.append({"id": request_id, "path": path})
            self.pending[request_id] = entry
            self.condition.notify_all()
            return entry

    def claim_poll_nonce(self, public_key: str, nonce: str,
                         ts: int) -> str:
        """Spend one verified poll nonce: "ok", "replay" or "full".

        Called only after the signature verified, and before the
        poll waits, so the genuine poll and a replay of it can
        never both be inside. The entry is kept through the last
        second the proof itself would be accepted
        (``ts + RELAY_PROOF_WINDOW_SECONDS``); after that the
        proof is stale on its own and the nonce means nothing.
        """
        now = self.now()
        with self.lock:
            key = (public_key, nonce)
            spent_until = self.used_poll_nonces.get(key)
            if spent_until is not None and spent_until >= now:
                return "replay"
            if spent_until is None and \
                    len(self.used_poll_nonces) >= MAX_USED_POLL_NONCES:
                self.used_poll_nonces = {
                    item: until
                    for item, until in self.used_poll_nonces.items()
                    if until >= now}
                if len(self.used_poll_nonces) >= MAX_USED_POLL_NONCES:
                    return "full"
            self.used_poll_nonces[key] = \
                ts + RELAY_PROOF_WINDOW_SECONDS
            self._pin_nonce_locked(public_key, now)
            return "ok"

    def _pin_nonce_locked(self, public_key: str, now: int) -> None:
        if public_key not in self.nonce_pins and \
                len(self.nonce_pins) >= MAX_NONCE_PINS:
            self.nonce_pins = {
                item: until for item, until in self.nonce_pins.items()
                if until >= now}
            if len(self.nonce_pins) >= MAX_NONCE_PINS:
                # Pinning is the extra guard, single use is the
                # load-bearing one: a flood of identities may go
                # unpinned, but no nonce is ever spent twice.
                return
        self.nonce_pins[public_key] = now + NONCE_PIN_SECONDS

    def legacy_poll_allowed(self, public_key: str) -> bool:
        with self.lock:
            return self.nonce_pins.get(public_key, 0) < self.now()

    def poll(self, public_key: str, wait: float) -> list[dict]:
        deadline = time.monotonic() + wait
        with self.condition:
            while True:
                queue = self.queues.get(public_key) or []
                if queue:
                    self.queues[public_key] = []
                    return queue[:32]
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return []
                self.condition.wait(timeout=remaining)

    def respond(self, public_key: str, request_id: str, status: int,
                body: bytes) -> bool:
        with self.condition:
            entry = self.pending.get(request_id)
            if entry is None or entry["public_key"] != public_key:
                return False
            # First answer wins. Request ids are 128 random bits
            # and the entry is dropped on delivery, so a captured
            # respond proof cannot be replayed at another request
            # or after this one -- but until the waiter woke, a
            # second respond used to overwrite the genuine result.
            if entry["result"] is not None:
                return False
            entry["result"] = (status, body)
            self.condition.notify_all()
            return True

    def wait_result(self, entry: dict,
                    wait: float) -> tuple[int, bytes] | None:
        deadline = time.monotonic() + wait
        with self.condition:
            while entry["result"] is None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    self.pending.pop(entry["id"], None)
                    return None
                self.condition.wait(timeout=remaining)
            result = entry["result"]
            self.pending.pop(entry["id"], None)
            return result


def _fresh_signature(public_key: str, message: str, ts: object,
                     signature: object,
                     now: int | None = None) -> bool:
    if not _HEX64.match(public_key or ""):
        return False
    if isinstance(ts, bool) or not isinstance(ts, int):
        return False
    moment = int(time.time()) if now is None else int(now)
    if abs(moment - ts) > RELAY_PROOF_WINDOW_SECONDS:
        return False
    if not isinstance(signature, str) or len(signature) != 128:
        return False
    try:
        return bool(verify(public_key, message.encode(), signature))
    except Exception:
        return False


def make_rendezvous_server(host: str = "127.0.0.1", port: int = 8772,
                           *, clock=time.time):
    """One meeting point. ``clock`` is its wall clock (tests move it;
    production never passes it, so it stays ``time.time``)."""
    point = _MeetingPoint(clock)

    class Handler(HeaderDeadlineMixin,
                  http.server.BaseHTTPRequestHandler):
        server_version = "CypherAudioMeetingPoint"
        sys_version = ""
        protocol_version = "HTTP/1.1"
        timeout = 40

        def version_string(self):
            return "CypherAudioMeetingPoint"

        def log_message(self, format, *args):  # noqa: A002
            pass

        def _send(self, status, body, content_type="application/json",
                  retry_after=None):
            self.send_response(status)
            if retry_after is not None:
                self.send_header("Retry-After", str(retry_after))
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if body:
                self.wfile.write(body)

        def _send_json(self, status, payload, retry_after=None):
            self._send(status, canonical_json(payload),
                       retry_after=retry_after)

        def _read_json(self, cap):
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0 or length > cap:
                return None
            try:
                return json.loads(self.rfile.read(length).decode())
            except (ValueError, UnicodeDecodeError, RecursionError):
                return None

        def do_GET(self):
            pause = point.rate_wait(self.client_address[0])
            if pause is not None:
                self._send_json(429, {"error": "too many requests"},
                                retry_after=pause)
                return
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path
            if path == "/health":
                self._send_json(200, {"status": "ok",
                                      "point_id": point.point_id,
                                      "announcements":
                                      len(point.list_announcements())})
            elif path == "/announcements":
                self._send_json(200, {"announcements":
                                      point.list_announcements()})
            elif path == "/relay/poll":
                query = urllib.parse.parse_qs(parsed.query)
                public_key = (query.get("public_key") or [""])[0]
                ts_text = (query.get("ts") or [""])[0]
                signature = (query.get("signature") or [""])[0]
                try:
                    ts = int(ts_text)
                except ValueError:
                    ts = 0
                nonce = (query.get("nonce") or [""])[0]
                if nonce:
                    # Current proof: this run's name and the nonce
                    # are inside the signed message, so a captured
                    # proof cannot be re-aimed at a fresh nonce,
                    # another meeting point, or this one after a
                    # restart, and stripping the nonce leaves a
                    # signature over the wrong message for the
                    # legacy check below.
                    if not _HEX32.match(nonce) or not _fresh_signature(
                            public_key,
                            f"vox-relay-poll/2:{point.point_id}:"
                            f"{public_key}:{ts}:{nonce}",
                            ts, signature, now=point.now()):
                        self._send_json(403, {"error": "bad proof"})
                        return
                    claim = point.claim_poll_nonce(
                        public_key, nonce, ts)
                    if claim == "replay":
                        self._send_json(403, {
                            "error": "proof already used"})
                        return
                    if claim == "full":
                        self._send_json(503, {"error": "relay busy"},
                                        retry_after=5)
                        return
                elif not point.legacy_poll_allowed(public_key) or \
                        not _fresh_signature(
                            public_key,
                            f"vox-relay-poll:{public_key}:{ts}",
                            ts, signature, now=point.now()):
                    # Nodes from before nonces still poll -- and
                    # stay replayable inside the window, which is
                    # why upgrading is the fix, not this branch --
                    # unless this identity already polls with a
                    # nonce here (see NONCE_PIN_SECONDS).
                    self._send_json(403, {"error": "bad proof"})
                    return
                requests = point.poll(public_key, POLL_WAIT_SECONDS)
                self._send_json(200, {"requests": requests})
            elif path.startswith("/relay/fetch/"):
                rest = path[len("/relay/fetch/"):]
                public_key, _, tail = rest.partition("/")
                target = "/" + tail
                if not _HEX64.match(public_key) or \
                        not _RELAY_PATH.match(target):
                    self._send_json(404, {"error": "not found"})
                    return
                entry = point.queue_fetch(public_key, target)
                if entry is None:
                    self._send_json(503, {"error": "relay busy"},
                                        retry_after=5)
                    return
                result = point.wait_result(entry, FETCH_WAIT_SECONDS)
                if result is None:
                    self._send_json(504, {
                        "error": "the shelf did not answer in time"})
                    return
                status, body = result
                content_type = "application/octet-stream" \
                    if target.startswith("/chunks/") \
                    else "application/json"
                self._send(status, body, content_type)
            else:
                self._send_json(404, {"error": "not found"})

        def do_POST(self):
            pause = point.rate_wait(self.client_address[0])
            if pause is not None:
                self._send_json(429, {"error": "too many requests"},
                                retry_after=pause)
                return
            path = urllib.parse.urlsplit(self.path).path
            if path == "/announce":
                data = self._read_json(MAX_BODY_BYTES)
                announcement = data.get("announcement") \
                    if isinstance(data, dict) else None
                if point.announce(announcement):
                    self._send_json(200, {"status": "ok"})
                else:
                    self._send_json(400, {
                        "error": "announcement refused"})
            elif path == "/relay/respond":
                data = self._read_json(MAX_RELAY_BODY_BYTES)
                if not isinstance(data, dict):
                    self._send_json(400, {"error": "bad body"})
                    return
                public_key = str(data.get("public_key") or "")
                request_id = str(data.get("id") or "")
                status = data.get("status")
                ts = data.get("ts")
                signature = data.get("signature")
                try:
                    body = base64.b64decode(
                        str(data.get("body_b64") or ""), validate=True)
                except (ValueError, TypeError):
                    self._send_json(400, {"error": "bad body"})
                    return
                if len(body) > 4 * 1024 * 1024 or \
                        not isinstance(status, int) or \
                        not 100 <= status <= 599:
                    self._send_json(400, {"error": "bad body"})
                    return
                digest = hashlib.sha256(body).hexdigest()
                proof_version = data.get("proof_version")
                if proof_version == 2:
                    # The status is signed too: it used to travel
                    # outside the proof, so anyone holding a
                    # genuine respond in flight could hand the
                    # requester the shelf's real bytes under a 404
                    # and make the shelf look empty. Hashes still
                    # stop substitution; this stops the lie about
                    # whether the shelf answered.
                    message = (f"vox-relay-respond/2:{request_id}:"
                               f"{status}:{digest}:{ts}")
                elif proof_version is None:
                    message = (f"vox-relay-respond:{request_id}:"
                               f"{digest}:{ts}")
                else:
                    self._send_json(403, {"error": "bad proof"})
                    return
                if not _fresh_signature(public_key, message,
                                        ts, signature,
                                        now=point.now()):
                    self._send_json(403, {"error": "bad proof"})
                    return
                if point.respond(public_key, request_id, status, body):
                    self._send_json(200, {"status": "ok"})
                else:
                    self._send_json(404, {"error": "unknown request"})
            else:
                self._send_json(404, {"error": "not found"})

    return BoundedThreadingHTTPServer(
        (host, port), Handler, max_connections=MAX_CONNECTIONS)


def serve_rendezvous(host: str = "0.0.0.0", port: int = 8772) -> int:
    server = make_rendezvous_server(host, port)
    bound_host, bound_port = server.server_address[:2]
    print(f"VOX meeting point listening on "
          f"http://{bound_host}:{bound_port}/", flush=True)
    print("It carries signed announcements and relays fetches; "
          "it holds no accounts and forgets everything on restart.",
          flush=True)
    print("Press Ctrl+C to stop.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping meeting point. Goodbye.")
    finally:
        server.server_close()
    return 0
