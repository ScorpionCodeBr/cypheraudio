"""Opt-in network for VOX: automatic mesh sync of signed catalogs.

Until now the installed app was a local player: the node could serve
chunks and fetch a work when an operator typed an address, but nothing
announced, discovered, or synchronized by itself. This module is the
mesh the user switches on with "Conectar à rede" -- off by default,
never switched on by an update, no account, no personal data.

How the mesh converges (gossip, not all-to-all):

* Every node that opts in holds an Ed25519 identity generated locally.
  It publishes a signed, expiring **announcement** ("this shelf is
  reachable at these addresses until this time") and a signed
  **catalog** of its own works (metadata only; audio moves per chunk,
  hash-verified, only on demand or for followed curators).
* Periodically (and on switch-on, and on the "sincronizar agora"
  button) a node syncs with several known peers in rotation -- a
  bounded handful per round, least-recently-synced first. From each
  peer it learns that peer's announcement and catalog, the
  third-party catalogs that peer knows, and the announcements that
  peer knows. Learned catalogs and announcements are re-served
  onward, so a work announced by A reaches C through B even after A
  switches off; C can then download the audio from whoever is online
  holding the chunks (B, if B pinned/downloaded it). The catalog can
  converge while the audio itself waits for a holder to come back.
* Propagation is bounded so it cannot become a flood: catalogs must
  be signed and fresh, newer replaces older per curator (no
  rollback), counts/entries/bytes are capped, blocked curators are
  dropped and never re-served, new curators land in a deferred
  "aguardando sua confiança" group (visible, downloadable, never
  auto-downloaded), and serving is rate-, concurrency- and
  bandwidth-capped.

Discovery has no owner and no indispensable point:

* same-network discovery by UDP broadcast (works on home Wi-Fi with
  zero infrastructure);
* a public distributed hash table bootstrap (several replaceable
  public bootstrap addresses in config below; any subset may be down
  or removed -- discovery degrades, nothing breaks);
* meeting points ("pontos de encontro"): simple HTTP services anyone
  can run (see :mod:`cypheraudio.rendezvous`) that carry signed
  announcements and can relay chunk fetches for nodes behind carrier
  NAT. None is configured by default and none is ours; the user may
  add several, and each is replaceable;
* manual reserve paths: type a peer address, or import/export a
  directory file of announcements and catalogs.

Reachability, honestly: a node behind a home router tries to ask the
router to forward its port (UPnP, best effort). Behind carrier-grade
NAT no inbound connection is possible at all; then a meeting point
relay is the path, and without one the node can still download and
sync catalogs outbound, it just cannot be dialed. Content integrity
never depends on any of this: chunks and manifests are verified by
hash, catalogs and announcements by signature, whoever carried them.

Safety: announcements/catalogs from the open network may not point
at loopback/private/reserved addresses (a hostile announcement must
not turn your node into a probe of your own LAN); private addresses
are accepted only from same-network discovery or from an address
the user typed by hand. An imported directory file is untrusted
content, not the user's typing: nothing in it becomes a trusted
manual peer and private/loopback addresses inside it are refused,
exactly as in gossip. Own announcements handed to peers, meeting
points, or directory files carry public addresses only; the home
address travels solely in same-network discovery. The node serves
only its shelf --
no uploads are accepted from peers -- and nothing in an announcement
or catalog carries a local path or personal data.
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import http.client
import ipaddress
import json
import math
import os
import re
import secrets
import shutil
import socket
import ssl
from .safety import (
    CONTENT_DENYLIST_FILE,
    CONTENT_FILTER_FILE,
    AdmissionLedger,
    AdmissionPolicy,
    ContentDenylist,
    ContentFilter,
    SafetyError,
)
import struct
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from .bundle import MAX_BUNDLE_TOTAL_BYTES
from .catalog import CatalogEntry, SignedCatalog
from .chunks import DEFAULT_CHUNK_SIZE
from .manifest import (Chapter, WorkManifest, _require_display_string,
                       canonical_json)
from .node import (MAX_CHUNK_BYTES, MAX_MANIFEST_BYTES,
                   BoundedThreadingHTTPServer,
                   HeaderDeadlineMixin, NodeStore, _DeadlineSocket,
                   fetch_chunk, fetch_manifest)
from .signing import generate_keypair, public_from_private, sign, verify
from .sync_policy import VALID_ORDERS as _SYNC_POLICY_ORDERS
from .transcript import (MAX_TRANSCRIPT_BYTES, WebVTTError,
                         checked_transcript)

__all__ = [
    "NetworkService",
    "NetworkError",
    "make_announcement",
    "validate_announcement",
    "address_allowed",
    "handle_local_api",
]

# -- tunables (sane defaults for a cheap machine on a home link) ------
DEFAULT_NODE_PORT = 8770
DEFAULT_LAN_PORT = 8771
SYNC_INTERVAL_SECONDS = 300          # periodic mesh round
PEERS_PER_ROUND = 8                  # bounded fan-out, round-robin
ANNOUNCEMENT_LIFETIME = 3600         # re-announced every round
MAX_ANNOUNCEMENT_LIFETIME = 7 * 24 * 3600
MAX_ANNOUNCEMENT_MARKS = 2000        # replay high-water marks kept
MAX_CLOCK_SKEW = 3600
# A wrong device clock used to empty the network in silence: 61
# minutes off and every honest announcement was refused (from the
# future, or already expired) with no word anywhere. The window
# above does not move -- refusals stay refusals -- but refusals that
# are valid in everything except time become evidence, and enough
# agreeing evidence names the clock on screen. Hard to earn on
# purpose: at least three distinct signed identities, through at
# least two distinct delivery channels, agreeing on roughly one
# moment, so one lying peer minting identities never accuses the
# person's clock alone. Evidence decays on a monotonic clock (the
# wall clock is the suspect) and is re-judged against the current
# wall clock at every status, so a corrected clock stops being
# accused. Signature checks for refused announcements are budgeted
# (the time check used to refuse them for free), per channel and in
# total, so a flood cannot turn the explanation into a cost.
CLOCK_DIAGNOSIS_IDENTITIES = 3
CLOCK_DIAGNOSIS_SOURCES = 2
CLOCK_EVIDENCE_WINDOW_SECONDS = 1800.0   # monotonic, then forgotten
CLOCK_EVIDENCE_MAX = 128                 # entries kept, oldest first
CLOCK_EVIDENCE_PER_SOURCE = 8
CLOCK_CHECK_WINDOW_SECONDS = 300.0
CLOCK_CHECKS_PER_WINDOW = 64             # signature checks, total
CLOCK_CHECKS_PER_SOURCE = 8
CLOCK_MAX_OFFSET_SECONDS = 50 * 365 * 86400  # dead battery, not absurd
MAX_ADDRESSES = 8
MAX_KNOWN_PEERS = 200
MAX_KNOWN_CATALOGS = 200
MAX_CATALOG_ENTRIES = 2000           # accepted from the network
MAX_CATALOG_BYTES = 2 * 1024 * 1024
MAX_CATALOG_AGE_DAYS = 365
MAX_WORK_BYTES = 4 * 1024 * 1024 * 1024
MAX_STORE_BYTES = 2 * 1024 * 1024 * 1024     # network shelf disk cap
AUTO_DOWNLOAD_BYTES_PER_ROUND = 256 * 1024 * 1024
# Wall budgets, so a sync is never a hostage. Per-request deadlines
# alone still multiplied: four dripping relay fetches a peer, eight
# peers, discovery before them, was ~75 minutes of gossip, and the
# automatic downloads of followed curators rode the same lock for
# hours -- the periodic round and the person's button answered
# "running" the whole time. Now one gossip round (discovery inside
# it, discovery itself capped first so it cannot eat the peers)
# ends by the clock, one peer gets at most half the round, and a
# peer the clock cut keeps its turn spent (rotation moves on) but
# earns no failure. Peers never reached keep their old stamp, so
# they are first next round. Automatic downloads run after the
# gossip lock is released, under their own lock: a session starts
# no new work past its wall, one work that makes no verified
# progress for its wall is deferred (a busy source's pause and
# every verified block renew it, so a slow real download is never
# cut for being slow), and a work that failed waits, doubling,
# before the automatic path asks again. A download the person
# asked for has none of these walls.
SYNC_WALL_SECONDS = 180.0
SYNC_DISCOVERY_WALL_SECONDS = 60.0
SYNC_PEER_WALL_SECONDS = 90.0
AUTO_SESSION_WALL_SECONDS = 1800.0
AUTO_NO_PROGRESS_SECONDS = 180.0
AUTO_RETRY_MIN_SECONDS = 900.0
AUTO_RETRY_MAX_SECONDS = 6 * 3600.0
# A download the person asked for, remembered across closing the
# app (see _clean_download_intents): at most this many asks are
# kept, one runs at a time, and a transient drop waits these
# seconds before the next try -- the last wait is the ceiling, so
# a work nobody serves is asked for at most every six hours, never
# in a hot loop, and never forgotten either.
MAX_DOWNLOAD_INTENTS = 200
INTENT_RETRY_SECONDS = (30, 120, 600, 1800, 3600, 10800, 21600)
_INTENT_ERROR_CODES = frozenset({
    "network", "source_busy", "network_off", "no_space",
    "blocked", "invalid"})
# Endings a retry cannot mend by itself: the ask stands, named on
# the card, until the person taps again (space freed, work
# unblocked) or cancels it. Never a silent drop, never a loop.
_INTENT_STOPPED_CODES = frozenset({"no_space", "blocked", "invalid"})
# The person's listening places, in the app's own data directory
# (see _clean_listener_places): browser storage is per origin, so
# the launcher landing on a neighbouring port made the whole
# memory look lost. A hundred places, like the interface keeps,
# plus tombstones so a stale browser copy cannot resurrect a
# place taken out on another port. Local only: never in the
# status, a catalog, a bundle or any sync.
MAX_LISTENER_PLACES = 100
MAX_LISTENER_GONE = 200
MAX_LISTENER_MEMORY_BYTES = 512 * 1024
# Measured chapter durations/formats, persisted across restarts
# (cycle 107): the cache key is the chapter fingerprint -- a hash
# of the chapter's own chunk hashes plus its size -- so a saved
# measurement can only ever describe those exact bytes, never a
# manifest's word. Without this, every restart re-probed the
# shelf at 8 chapters per poll: a 180-chapter book took ~23 polls
# to show its lengths again. Caps keep a hostile or bloated file
# from growing the node's data without bound.
CHAPTER_DURATIONS_FILE = "chapter-durations.json"
MAX_CHAPTER_DURATIONS = 20000
MAX_CHAPTER_DURATIONS_BYTES = 4 * 1024 * 1024
MAX_UPLOAD_BYTES = 1024 * 1024 * 1024        # add-audio cap
# A bundle file on the wire: the format cap on its contents plus
# room for zip headers and deflate expansion, so a bundle this
# app itself exported at the edge is never refused for its coat.
MAX_BUNDLE_FILE_BYTES = MAX_BUNDLE_TOTAL_BYTES + 4 * 1024 * 1024
# Splitting one long added file into parts that play while the rest
# downloads (see split_long_plan): duration decides, bytes only set
# a low floor. A heavy line here (16 MiB, until cycle 34) punished
# exactly the central case -- speech well compressed: an hour of
# Opus at 24 kbit/s is 10.3 MiB and went in whole, so a weak link
# waited for all of it before the first second, while a fat MP3 of
# the same hour split. Measured: part overhead is a few hundred
# bytes, parts are about ten minutes (tail never under two, never
# much past 12 MiB), and under 2 MiB the whole file is about a
# minute even at 256 kbit/s, so splitting would save less than its
# own ceremony. Above the floor, over 25 counted minutes splits.
SPLIT_MIN_SECONDS = 1500.0
SPLIT_MIN_BYTES = 2 * 1024 * 1024
SPLIT_PART_SECONDS = 600.0
SPLIT_PART_BYTES = 12 * 1024 * 1024
SPLIT_TAIL_SECONDS = 120.0
SERVE_MAX_CONCURRENT = 16
SERVE_MAX_CONNECTIONS = 32           # simultaneous sockets, hard cap
SERVE_RATE_PER_MINUTE = 240          # requests per source address
SERVE_BYTES_PER_SECOND = 4 * 1024 * 1024     # aggregate upload pacing
FETCH_TIMEOUT = 15.0
# One "Details" tap: at most PEERS_PER_ROUND holders, thirty
# seconds of wall for the whole tap, relays inside the same wall.
# The download may wait minutes in the background; a person who
# tapped a card may not. A declared duration is shown only when
# physics allows it (see _declared_seconds).
DETAILS_WALL_SECONDS = 30.0
DETAILS_DESCRIPTION_CHARS = 1200
DETAILS_CHAPTERS_SHOWN = 200
DETAILS_SESSION_MAX = 64  # session-only manifests, oldest out
# A failure at least this slow cools a source for one download attempt;
# a fast 404 never does (_fetch_chunk_anywhere).
SLOW_SOURCE_SECONDS = 2.0
# A source that answered 429/503 asked for a pause; it is not
# absent.  Our own cap makes this the central case, not an edge:
# 240 requests a minute at 256 KiB a block is ~60 MiB, so a long
# work from one peer always meets it.  The client waits -- the
# server's Retry-After when it is a sane number, a doubling
# backoff otherwise -- and asks the same source again.  Bounds are
# per block (a big work legitimately pauses many times, once per
# minute of blocks), so a source busy forever costs at most nine
# asks and eight minutes of cancellable waiting for one block,
# then an honest busy ending; optional words never wait at all.
SOURCE_BUSY_MIN_WAIT_SECONDS = 1.0
SOURCE_BUSY_BACKOFF_SECONDS = 5.0
SOURCE_BUSY_MAX_WAIT_SECONDS = 90.0
SOURCE_BUSY_TOTAL_SECONDS = 480.0
SOURCE_BUSY_MAX_WAITS = 8
# A meeting point whose /health names no run is running old
# code; remember that per point for an hour, then probe again
# in case it upgraded.
RELAY_LEGACY_PROBE_SECONDS = 3600.0
# Per-round ingest budget: one sync round (or one directory import)
# may only introduce so much new material, however many peers spam
# catalogs at it. Without this, a round could verify/store hundreds
# of 2 MiB catalogs and freeze the interface on a cheap machine.
MAX_NEW_CURATORS_PER_ROUND = 20
MAX_CATALOG_ENTRIES_PER_ROUND = 5000
MAX_CATALOG_BYTES_PER_ROUND = 8 * 1024 * 1024
MAX_ANNOUNCEMENTS_PER_ROUND = 100
# A shelf name the person chose: a label on a card, not an essay.
# Catalogs from peers may carry up to the format's 256; what this
# node signs for itself stays short enough to read on a cheap phone.
MAX_SHELF_NAME_CHARS = 64

# Public bootstrap addresses of the global distributed hash table used
# for ownerless discovery. These are addresses, not dependencies:
# several are listed, none is indispensable, any may be replaced or
# removed in config, and the mesh keeps working through same-network
# discovery, meeting points, and manual addresses without them.
DEFAULT_BOOTSTRAP = [
    ["router.bittorrent.com", 6881],
    ["dht.transmissionbt.com", 6881],
    ["router.utorrent.com", 6881],
    ["dht.libtorrent.org", 25401],
]
_DHT_INFOHASH = hashlib.sha1(b"cypheraudio-vox-network-v1").digest()

_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_ANNOUNCEMENT_FORMAT = "cypheraudio-announcement/1"


def _segment_chunks(handle, segments):
    """Stream one part's segments (header bytes, file ranges) as
    store-sized chunks, never holding the part in memory."""
    pending = bytearray()
    for segment in segments:
        if isinstance(segment, bytes):
            pending += segment
        else:
            offset, length = segment
            handle.seek(offset)
            while length > 0:
                piece = handle.read(min(length, DEFAULT_CHUNK_SIZE))
                if not piece:
                    break
                length -= len(piece)
                pending += piece
                while len(pending) >= DEFAULT_CHUNK_SIZE:
                    yield bytes(pending[:DEFAULT_CHUNK_SIZE])
                    del pending[:DEFAULT_CHUNK_SIZE]
        while len(pending) >= DEFAULT_CHUNK_SIZE:
            yield bytes(pending[:DEFAULT_CHUNK_SIZE])
            del pending[:DEFAULT_CHUNK_SIZE]
    if pending:
        yield bytes(pending)


def _declared_seconds(seconds: float, size_bytes: int) -> float | None:
    """A manifest's own length, only when physics allows it.

    Whoever created the work froze this number into its hash, so no
    curator or relay can change it -- but it can be born estimated,
    guessed, or lied about. Between a second and 366 days, and an
    implied bitrate between 4 kbit/s and 10 Mbit/s (200 MB in 20 h
    passes, in 200 h does not; 24-bit WAV passes), it is a declared
    approximation worth showing as one. Outside, None: the screen
    says it does not match instead of repeating the impossible.
    """
    if not (1.0 <= seconds <= 366 * 86400) or size_bytes <= 0:
        return None
    if not (4000 <= size_bytes * 8 / seconds <= 10_000_000):
        return None
    return round(float(seconds), 3)


def _declared_fields(manifest) -> dict:
    """What the hash-proven manifest says, for a card.

    New names on purpose: ``duration_seconds`` and
    ``transcript_chapters`` are the measured/proven grade and are
    never reused for a declaration. Sizes here are the manifest's,
    charged against the real chunks at download -- a catalog entry
    that lied about them stops being repeated once this exists.
    """
    if manifest is None:
        return {"manifest_known": False, "description": "",
                "declared_duration_seconds": None,
                "declared_duration_mismatch": False,
                "declared_transcript_chapters": 0,
                "manifest_size_bytes": None,
                "manifest_chapter_count": None}
    seconds = _declared_seconds(manifest.total_duration_seconds,
                                manifest.total_size_bytes)
    return {
        "manifest_known": True,
        "description": manifest.description[:DETAILS_DESCRIPTION_CHARS]
        + ("…" if len(manifest.description)
           > DETAILS_DESCRIPTION_CHARS else ""),
        "declared_duration_seconds": seconds,
        "declared_duration_mismatch": seconds is None,
        "declared_transcript_chapters": sum(
            1 for c in manifest.chapters if c.transcript_hash),
        "manifest_size_bytes": manifest.total_size_bytes,
        "manifest_chapter_count": len(manifest.chapters),
    }


class NetworkError(Exception):
    """A network problem with a message a person can act on (PT).

    ``code`` is an optional stable identifier (with ``params``) for
    refusals the interface rewords in the person's own language;
    the Portuguese message always rides along, so an older
    interface that knows no codes still shows exactly what it
    showed before. Codes are a contract: never rename one.
    """

    def __init__(self, message: str, code: str | None = None,
                 params: tuple = ()):
        super().__init__(message)
        self.code = code
        self.params = params


class _DownloadCancelled(Exception):
    """The user cancelled this download; internal control flow only.

    Deliberately not a NetworkError: cancelling is the person's own
    choice, not a failure, so it must never land in ``last_error``
    or wear an error line on the card.
    """


class _SyncBudgetSpent(Exception):
    """The round's clock ended this peer; not the peer's failure.

    Carries the new works already ingested, so cutting a peer
    between fetches never loses what did arrive.
    """

    def __init__(self, new_works: int = 0):
        super().__init__("sync wall budget spent")
        self.new_works = new_works


class _AutoBudgetSpent(Exception):
    """An automatic download made no verified progress in time.

    Internal control flow, like a cancel: the blocks here stay,
    the card says it continues by itself later, and nothing is
    marked downloaded, pinned, or failed in the person's name.
    """


def _wall_timeout(deadline: float | None, normal: float) -> float | None:
    """Socket timeout that also ends by ``deadline``, or None.

    One request's total deadline is four socket timeouts (see
    ``_http_request``), so a quarter of what remains is the timeout
    whose whole request still fits the wall. Under a second left is
    no honest room to ask at all.
    """
    if deadline is None:
        return normal
    remaining = deadline - time.monotonic()
    if remaining < 1.0:
        return None
    return min(normal, remaining / 4.0)


class _DiskReservation:
    """Shelf room claimed before writing, in one shared account.

    Every writer that consumes the shelf disk cap -- a download's
    audio and transcript chunks, a fetched manifest, local ingest
    (add-audio and starter seeding), chapter materialization and
    the upload temporary -- reserves its room here first, atomically
    against the bytes on disk plus every other reservation still in
    flight. Measuring the disk alone was the old hole: two writers
    that each fitted on their own measurement overflowed the cap
    together, because neither could see the other coming.

    ``landing(delta)`` wraps one real write: on success the reserved
    bytes become disk bytes in the account, on failure they stay
    reserved for the caller to release. Releasing (leaving the
    ``with``) returns whatever never landed, so a cancel, a refusal
    or a dead disk never haunts the shelf with room nobody holds.
    The lock is only ever held for the accounting, never for the
    writing, so a slow download holds room without holding anyone
    else up; a disk scan that ran during a write simply drops the
    cached total instead of double-counting what it may have seen.
    In-process, like the per-work locks: a second process on the
    same data folder is outside this account.
    """

    def __init__(self, service, amount: int):
        self._service = service
        self.remaining = max(0, int(amount))

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.release()
        return False

    @contextlib.contextmanager
    def landing(self, delta: int):
        """Account one write of ``delta`` net shelf bytes.

        A write can still be larger than the room claimed for it --
        a chunk counted as already held was removed between the
        measurement and the write, say. The difference is claimed
        from the same account before the write runs, or the write
        refuses: no path lands unreserved bytes.
        """
        service = self._service
        if int(delta) > self.remaining and \
                not service._extend_disk(self, int(delta)):
            raise NetworkError(
                "Não há espaço reservado para esta obra na "
                "prateleira da rede (o limite é de 2 GB). Remova "
                "obras baixadas que você não quer guardar e tente "
                "de novo.", code="reserve_no_space")
        with service._disk_lock:
            generation = service._disk_scan_generation
        yield
        with service._disk_lock:
            taken = min(self.remaining, max(int(delta), 0))
            self.remaining -= taken
            service._disk_reserved -= taken
            if service._disk_used_cache is not None:
                if generation != service._disk_scan_generation:
                    service._disk_used_cache = None
                else:
                    service._disk_used_cache += int(delta)

    def release(self) -> None:
        with self._service._disk_lock:
            self._service._disk_reserved -= self.remaining
            self.remaining = 0

    def trim(self, amount: int) -> None:
        """Hand back whatever this reservation holds past ``amount``.

        A download claims blocks plus the playable copy up front;
        blocks shared between chapters leave slack once the audio
        is in, and that slack belongs to the shelf (the words
        sweep, another writer) before materialization, not after.
        """
        with self._service._disk_lock:
            excess = self.remaining - max(0, int(amount))
            if excess > 0:
                self._service._disk_reserved -= excess
                self.remaining -= excess


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------

def _now() -> int:
    return int(time.time())


def _bytes_words_pt(count: int) -> str:
    """A shelf size a person can act on, in Portuguese words.

    The interface rewords coded refusals with its own formatter;
    this is for the Portuguese message that always rides along,
    so an older interface still names the sizes instead of a
    bare "no room".
    """
    size = float(max(0, int(count)))
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            text = str(int(size)) if unit == "B" \
                else f"{size:.1f}".replace(".", ",")
            return f"{text} {unit}"
        size /= 1024
    return f"{size:.1f} GB".replace(".", ",")


def _iso_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _catalog_digest(data: object) -> str | None:
    """SHA-256 of a catalog dict as sorted JSON, or None.

    Deliberately not ``canonical_json``: that normalizes (NFC,
    integral floats) at a cost close to the signature check this
    digest exists to skip, and normalization is the opposite of
    what an identity check wants -- a copy that differs in any
    representation should miss and be verified in full.
    """
    try:
        raw = json.dumps(data, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=False).encode("utf-8")
    except (TypeError, ValueError, RecursionError):
        return None
    return hashlib.sha256(raw).hexdigest()


def _parse_iso(text: object) -> int | None:
    if not isinstance(text, str) or not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return int(parsed.timestamp())


def _atomic_write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Unique per call: a shared "<name>.tmp" let two threads saving
    # the same file truncate and rename each other's half-written
    # JSON, which is how a healthy state file became a corrupt one.
    tmp = path.with_name(
        f".{path.name}.{os.getpid()}-{threading.get_ident()}-"
        f"{secrets.token_hex(6)}.tmp")
    try:
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1),
                       encoding="utf-8")
        # State, identity, listening places: this person's, not
        # every local account's (a no-op where ACLs already rule).
        with contextlib.suppress(OSError):
            tmp.chmod(0o600)
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _quarantine(path: Path) -> None:
    """Move an unreadable state file aside, never delete it.

    The bytes may be the only copy of something the user cares
    about (an identity, a shelf list), so they stay next to the
    fresh file as ``<name>.corrompido`` instead of being silently
    overwritten by the next save.
    """
    try:
        target = path.with_name(path.name + ".corrompido")
        if target.exists():
            target = path.with_name(
                f"{path.name}.{int(time.time())}.corrompido")
        os.replace(path, target)
    except OSError:
        pass


def _loads(text):
    """``json.loads`` where hostile nesting is a plain refusal.

    A few kilobytes of ``[[[[...`` make the decoder raise
    ``RecursionError``, which no ``except ValueError`` here caught:
    one LAN datagram killed discovery for the session, a deep
    state file stopped the app opening, a deep directory file
    answered 500. Depth is invalid input, like any bad JSON.
    """
    try:
        return json.loads(text)
    except RecursionError:
        raise ValueError("JSON nested too deeply") from None


def _read_json(path: Path, default):
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return default
    except UnicodeDecodeError:
        _quarantine(path)
        return default
    try:
        return _loads(text)
    except ValueError:
        _quarantine(path)
        return default


def _read_json_typed(path: Path, kind: type, default):
    """JSON of one expected top-level type; anything else is
    quarantined and replaced by the default, so a truncated or
    hand-mangled state file can never keep the service from
    starting."""
    data = _read_json(path, None)
    if data is None:
        return default
    if not isinstance(data, kind):
        _quarantine(path)
        return default
    return data


# The exact shapes a node generates for itself (curator_name below,
# the blocked-curator fallback, and their English rewordings in the
# interface). A chosen name may never wear one: "Prateleira VOX
# deadbeef" typed by hand would read as another key's own shelf.
_GENERATED_SHELF_NAME = re.compile(
    r"^(prateleira vox|vox shelf) ([0-9a-f]{8}|local)$"
    r"|^(curador|curator) [0-9a-f]{12}…$", re.IGNORECASE)
# Joiners and variation selectors a display field may legitimately
# carry (Persian, Indic, emoji) -- and exactly what can dress a
# generated name so the exact shape misses while the screen reads
# the same words.
_NAME_INVISIBLES = re.compile("[\u200c\u200d\ufe00-\ufe0f"
                              "\U000e0100-\U000e01ef]")


def _generated_shelf_name(name: str) -> str | None:
    """The generated shape ``name`` wears once disguises are folded,
    or ``None``.  Detection only -- the signed catalog and a chosen
    name are never rewritten by this.  HTML collapses a double space
    and a joiner shows nothing, so "Prateleira VOX  deadbeef", a
    no-break space, a trailing space or joiner, fullwidth letters
    (NFKC) and "..." for the ellipsis all read on screen as another
    key's generated name and must be caught as one.  A name that
    folds to anything else -- extra words, a code of another length
    -- is a chosen name and stays one."""
    folded = " ".join(_NAME_INVISIBLES.sub(
        "", unicodedata.normalize("NFKC", name)).split())
    if folded.endswith("..."):
        folded = folded[:-3] + "…"
    return folded if _GENERATED_SHELF_NAME.match(folded) else None


def _checked_shelf_name(value: object) -> str:
    """The chosen shelf name, normalized, or ``""`` for the default.

    Empty (or only spaces) means "no chosen name", never an error.
    Anything else must pass the catalog's own display rules --
    bounded, no control, bidi or invisible characters -- so this
    node can never sign a catalog its peers would refuse, and the
    name a peer reads is the name that was typed, whitespace runs
    collapsed and accents composed. Angle brackets stay legal
    ("A <3 música"); every surface escapes or sets text, so a name
    is words, never markup. Raises :class:`NetworkError` in plain
    Portuguese with a stable code the interface rewords in the
    person's language; the caller changes nothing on a refusal.
    """
    if not isinstance(value, str):
        raise NetworkError(
            "O nome da prateleira precisa ser um texto. "
            "Nada foi mudado.", code="shelf_name_not_text")
    name = " ".join(unicodedata.normalize("NFC", value).split())
    if not name:
        return ""
    if len(name) > MAX_SHELF_NAME_CHARS:
        raise NetworkError(
            f"Esse nome é longo demais: o limite é de "
            f"{MAX_SHELF_NAME_CHARS} caracteres, para caber no card "
            f"de qualquer celular. Nada foi mudado.",
            code="shelf_name_too_long", params=(MAX_SHELF_NAME_CHARS,))
    try:
        _require_display_string(name, "shelf_name", MAX_SHELF_NAME_CHARS)
    except ValueError:
        raise NetworkError(
            "Esse nome tem caracteres invisíveis ou de controle, "
            "que podem disfarçar o que as outras pessoas leem. "
            "Escreva o nome só com letras, números e sinais "
            "visíveis. Nada foi mudado.",
            code="shelf_name_invisible") from None
    if _generated_shelf_name(name):
        raise NetworkError(
            "Esse é o formato do nome automático de uma prateleira "
            "(o código da chave), então ele não pode ser escolhido "
            "à mão — pareceria a prateleira de outra chave. "
            "Escolha um nome seu. Nada foi mudado.",
            code="shelf_name_generated")
    return name


# -- selective sync policy (cycle 74) -------------------------------------
# The declarative policy from sync_policy.py, persisted here so the
# automatic download path honours it, not only the CLI sync-plan.
_SYNC_POLICY_DEFAULT: dict = {
    "languages": [], "max_work_bytes": None,
    "max_total_bytes": None, "order": "smallest_first"}
_SYNC_POLICY_LIMIT_MAX = 2 ** 62


def _checked_sync_policy(value: object) -> dict:
    """A normalized sync policy, or a coded refusal (PT, plain).

    Unknown keys are ignored on purpose (forward compatibility: a
    newer interface may send a field this version does not know,
    and ignoring it beats refusing the whole choice). Missing keys
    fall back to the default for that field. Raises NetworkError
    with a stable code; the caller changes nothing on a refusal.
    """
    if not isinstance(value, dict):
        raise NetworkError(
            "A política de sincronização precisa ser um conjunto "
            "de escolhas. Nada foi mudado.",
            code="sync_policy_not_object")
    languages_raw = value.get("languages", [])
    if not isinstance(languages_raw, (list, tuple)):
        raise NetworkError(
            "Os idiomas da política precisam ser uma lista de "
            "textos, como [\"pt\"]. Nada foi mudado.",
            code="sync_policy_language")
    languages: list[str] = []
    seen: set[str] = set()
    for item in languages_raw:
        if not isinstance(item, str):
            raise NetworkError(
                "Cada idioma da política precisa ser um texto, "
                "como \"pt\". Nada foi mudado.",
                code="sync_policy_language")
        lang = item.strip().lower()
        if not lang or len(lang) > 64 or lang in seen:
            raise NetworkError(
                "Os idiomas da política não podem ficar vazios, "
                "passar de 64 caracteres nem se repetir. "
                "Nada foi mudado.", code="sync_policy_language")
        seen.add(lang)
        languages.append(lang)
    if len(languages) > 32:
        raise NetworkError(
            "A política aceita no máximo 32 idiomas. "
            "Nada foi mudado.", code="sync_policy_language")
    normalized: dict = {"languages": languages}
    for field in ("max_work_bytes", "max_total_bytes"):
        limit = value.get(field, None)
        if limit is not None and (
                isinstance(limit, bool) or not isinstance(limit, int)
                or not 0 <= limit <= _SYNC_POLICY_LIMIT_MAX):
            raise NetworkError(
                "Os limites da política precisam ser um número "
                "inteiro de bytes (ou nenhum). Nada foi mudado.",
                code="sync_policy_limit", params=(field,))
        normalized[field] = limit
    order = value.get("order", "smallest_first")
    if order not in _SYNC_POLICY_ORDERS:
        raise NetworkError(
            "A ordem da política não é uma das conhecidas. "
            "Nada foi mudado.", code="sync_policy_order")
    normalized["order"] = order
    return normalized


def _sanitized_sync_policy(value: object) -> dict:
    """The stored policy for service start: whole-or-default.

    A corrupt or hand-mangled policy on disk falls back entirely
    to the default -- never half-applied, never signed, and never
    a reason the service cannot open."""
    if value is None:
        return {"languages": [], "max_work_bytes": None,
                "max_total_bytes": None, "order": "smallest_first"}
    try:
        return _checked_sync_policy(value)
    except NetworkError:
        return {"languages": [], "max_work_bytes": None,
                "max_total_bytes": None, "order": "smallest_first"}


def _apply_sync_policy(candidates: list, policy: dict) -> list:
    """Filter/reorder auto-download candidates per ``policy``.

    Semantics mirror sync_policy.select_works exactly: language
    filter, per-work cap, deterministic order, then a total budget
    where an over-budget work is skipped and later smaller works
    may still fit (continue, not break). O(n log n): one pass plus
    one sort, no per-work scan of the candidate list.

    Decision of this slice (cycle 74): a policy exactly equal to
    the declared default returns the candidates untouched, so a
    shelf that never chose a policy keeps today's network_works()
    order byte for byte. Any non-default field activates the whole
    policy, including its deterministic order -- that order is the
    library contract since the sync-policy cycle.
    """
    if policy == _SYNC_POLICY_DEFAULT:
        return list(candidates)
    accepted = {lang.strip().lower() for lang in policy["languages"]}
    kept: list = []
    for work in candidates:
        lang = str(work.get("language") or "").strip().lower()
        if accepted and lang not in accepted:
            continue
        size = work.get("total_size_bytes") or 0
        if policy["max_work_bytes"] is not None \
                and size > policy["max_work_bytes"]:
            continue
        kept.append(work)
    if policy["order"] == "fewest_chapters":
        kept.sort(key=lambda w: (w.get("chapter_count") or 0,
                                 w.get("total_size_bytes") or 0,
                                 w["work_id"]))
    elif policy["order"] == "work_id":
        kept.sort(key=lambda w: w["work_id"])
    else:  # smallest_first
        kept.sort(key=lambda w: (w.get("total_size_bytes") or 0,
                                 w["work_id"]))
    if policy["max_total_bytes"] is not None:
        selected: list = []
        total = 0
        for work in kept:
            size = work.get("total_size_bytes") or 0
            if total + size > policy["max_total_bytes"]:
                continue
            selected.append(work)
            total += size
        kept = selected
    return kept


def _display_curator_name(name: str, public_key: str) -> str:
    """A remote curator name as shown, never as signed.

    The generated shapes are refused for a chosen name on an honest
    node, but a hostile client can sign another key's generated
    name into its own catalog; shown as-is, its card would read as
    that other shelf. So a generated shape whose code is not this
    key's own becomes this key's generated name, and a remote name
    longer than a chosen one may be is cut for the screen (64 plus
    an ellipsis). The signed catalog re-served to peers is never
    rewritten -- this is display only."""
    generated = _generated_shelf_name(name)
    if generated:
        code = re.search(r"[0-9a-f]{8,12}", generated.lower())
        if not code or not public_key.lower().startswith(code.group(0)):
            return "Prateleira VOX " + public_key[:8]
    if len(name) > MAX_SHELF_NAME_CHARS:
        return name[:MAX_SHELF_NAME_CHARS] + "…"
    return name


def _clean_int(value: object, *, low: int = 0,
               high: int = 2 ** 53) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value if low <= value <= high else None


def _clean_hex_list(value: object, cap: int) -> list[str]:
    if not isinstance(value, list):
        return []
    seen: dict[str, None] = {}
    for item in value:
        if isinstance(item, str) and _HEX64.match(item):
            seen.setdefault(item, None)
            if len(seen) >= cap:
                break
    return list(seen)


def _clean_str_list(value: object, cap: int,
                    max_len: int = 500) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value
            if isinstance(item, str) and 0 < len(item) <= max_len][:cap]


def _clean_time_map(value: object, cap: int = 20000) -> dict[str, int]:
    if not isinstance(value, dict):
        return {}
    cleaned: dict[str, int] = {}
    for key, item in value.items():
        stamp = _clean_int(item)
        if isinstance(key, str) and _HEX64.match(key) \
                and stamp is not None:
            cleaned[key] = stamp
            if len(cleaned) >= cap:
                break
    return cleaned


def _intent_order(item: tuple) -> tuple:
    """Queue order: when asked, then the tap's own sequence.

    ``asked_at`` is whole seconds, and six taps land inside one
    second on any machine; the persisted sequence is what keeps
    the queue in the order the person actually tapped.
    """
    work_id, intent = item
    return (intent["asked_at"], intent["seq"], work_id)


def _trim_download_intents(intents: dict) -> dict:
    """The intent cap: oldest paused asks leave first.

    A paused ask is the one the person set aside; a wanted one
    leaves only when nothing paused remains (a state file carrying
    more wanted asks than the cap was not written by this app).
    """
    excess = len(intents) - MAX_DOWNLOAD_INTENTS
    if excess <= 0:
        return intents
    # Sorted once: dropping one at a time re-scanned the whole
    # table per excess ask, which a hostile file made quadratic.
    leaving = sorted((i for i in intents.items()
                      if i[1]["state"] == "paused"), key=_intent_order) \
        + sorted((i for i in intents.items()
                  if i[1]["state"] != "paused"), key=_intent_order)
    for work_id, _intent in leaving[:excess]:
        del intents[work_id]
    return intents


def _clean_intent_source(value: object, moment: int) -> dict | None:
    """The portrait of an ask's source, or None; never the ask.

    Captured by this backend at the tap (see
    ``_capture_intent_source``) so an ask whose catalog entry
    later vanishes still has a name, and read back here as
    untrusted local state like everything else in the file. A
    portrait that is not a dict, names a kind outside the enum,
    carries a wrong-typed field, a curator that is not a key, an
    empty title or a string the display rules refuse (controls,
    bidi, surrogates) is dropped whole -- losing the portrait is
    a shame, losing the person's ask over a display field would
    be a defect, and a half-kept portrait could name one work
    with another's curator. What is merely too big is cut or
    clamped, not refused: strings to the caps the catalog and
    the curator name already use, sizes and chapters to their
    declared ranges, and ``captured_at`` to now, the same clamp
    ``asked_at`` gets, so a wrong clock never shows a future
    date. Extra fields are dropped. At most about a kilobyte per
    ask, about 200 KB at the intent cap; local only, never in a
    catalog, an announcement, a bundle or any sync.
    """
    if not isinstance(value, dict) \
            or value.get("kind") not in ("manifest", "catalog"):
        return None
    curator = value.get("curator")
    if not isinstance(curator, str) \
            or (curator and not _HEX64.match(curator)):
        return None
    cleaned = {"kind": value["kind"]}
    for field, cap in (("title", 300), ("author", 300),
                       ("language", 64), ("license", 120),
                       ("curator_name", 200)):
        text = value.get(field)
        if not isinstance(text, str):
            return None
        try:
            cleaned[field] = _require_display_string(
                text[:cap], field, cap,
                allow_empty=field != "title")
        except ValueError:
            return None
    for field, high in (("total_size_bytes", MAX_WORK_BYTES),
                        ("chapter_count", 10000),
                        ("captured_at", moment)):
        number = value.get(field)
        if isinstance(number, bool) or not isinstance(number, int):
            return None
        cleaned[field] = min(max(number, 0), high)
    cleaned["curator"] = curator
    # One field order on disk, whatever order a hand edit used.
    return {field: cleaned[field] for field in (
        "kind", "title", "author", "language", "license",
        "total_size_bytes", "chapter_count", "curator",
        "curator_name", "captured_at")}


def _clean_download_intents(value: object,
                            now: int | None = None) -> dict[str, dict]:
    """Persisted download asks, sanitized like untrusted input.

    Local state can be truncated, hand-edited or written by a
    future version, and a wanted ask dials the network by itself,
    so nothing here is guessed at: a work id that is not a hash, a
    state or origin outside the enums, a missing or wrong-typed
    number drops the ask instead of resurrecting a ghost. Times a
    wrong clock wrote are clamped, not obeyed -- an ask stamped
    next year is still the person's ask, and a retry stamped next
    year waits the six-hour ceiling, not the year. At most a
    thousand entries are even looked at, so a hostile or corrupted
    giant file costs a bounded moment at start, never a freeze.
    """
    if not isinstance(value, dict):
        return {}
    moment = _now() if now is None else now
    cleaned: dict[str, dict] = {}
    for index, (key, item) in enumerate(value.items()):
        if index >= 1000:
            break
        if not isinstance(key, str) or not _HEX64.match(key) \
                or not isinstance(item, dict):
            continue
        state = item.get("state")
        origin = item.get("origin")
        asked = _clean_int(item.get("asked_at"))
        attempts = _clean_int(item.get("attempts"), high=10 ** 6)
        stalls = _clean_int(item.get("stalls"), high=10 ** 4)
        seq = _clean_int(item.get("seq"))
        if state not in ("wanted", "paused") \
                or origin not in ("person", "listen") \
                or asked is None or attempts is None \
                or stalls is None or seq is None:
            continue
        next_try = item.get("next_try_at")
        if next_try is not None:
            next_try = _clean_int(next_try)
            if next_try is None:
                continue
            next_try = min(next_try,
                           moment + INTENT_RETRY_SECONDS[-1])
        code = item.get("last_error_code")
        cleaned[key] = {
            "state": state, "origin": origin,
            "asked_at": min(asked, moment), "attempts": attempts,
            "stalls": stalls, "seq": seq, "next_try_at": next_try,
            "last_error_code": code
            if code in _INTENT_ERROR_CODES else None,
            "evict_ok": item.get("evict_ok") is True}
        source = _clean_intent_source(item.get("source"), moment)
        if source is not None:
            cleaned[key]["source"] = source
    cleaned = _trim_download_intents(cleaned)
    if any(i["seq"] > 10 ** 9 for i in cleaned.values()):
        # A sequence near 2**53 was never counted out by taps:
        # renumber in queue order, so the next tap stays a small
        # exact integer everywhere and no ask is dropped for it.
        for number, (_wid, intent) in enumerate(
                sorted(cleaned.items(), key=_intent_order), 1):
            intent["seq"] = number
    return cleaned


def _listener_key(key: object) -> bool:
    # Surrogates too: one in a hand-edited file loaded fine, then
    # every answer and every save died encoding it -- poisoned.
    return (isinstance(key, str) and 0 < len(key) <= 200
            and key not in ("__proto__", "constructor", "prototype")
            and not any(ord(c) < 0x20 or ord(c) == 0x7F
                        or 0xD800 <= ord(c) <= 0xDFFF for c in key))


def _listener_text(value: object) -> str:
    """A place's title/author under the catalog's display rules."""
    if not isinstance(value, str):
        return ""
    try:
        return _require_display_string(value[:300], "place", 300,
                                       allow_empty=True)
    except ValueError:
        return ""


def _clean_listener_places(value: object,
                           now_ms: int | None = None) -> dict[str, dict]:
    """Listening places, sanitized exactly as the interface does.

    The file and the loopback route are untrusted input: a hand
    edit, a hostile local page that somehow got the header, or a
    future version must never plant a ghost row or freeze the
    start. At most a thousand entries are even looked at, extra
    fields are dropped, numbers must be real and in the ranges a
    player writes (a day of clock skew, no more), and the hundred
    newest stay -- the same cap and rules as ``loadResume``.
    """
    if not isinstance(value, dict):
        return {}
    moment = int(time.time() * 1000) if now_ms is None else now_ms
    cleaned: dict[str, dict] = {}
    for index, (key, item) in enumerate(value.items()):
        if index >= 1000:
            break
        if not _listener_key(key) or not isinstance(item, dict):
            continue
        numbers = []
        for field in ("pos", "dur"):
            n = item.get(field)
            # Range alone, never isfinite: NaN/inf fail it, and a
            # 4,000-digit int made isfinite raise OverflowError --
            # in the file, that stopped the whole service starting.
            if isinstance(n, bool) or not isinstance(n, (int, float)) \
                    or not 0 <= n <= 86400:
                n = None
            numbers.append(n)
        pos, dur = numbers
        at = _clean_int(item.get("at"), high=moment + 86400000)
        if pos is None or dur is None or at is None:
            continue
        if key.startswith("net:"):
            chapter = _clean_int(item.get("chapter"), high=9999)
            chapters = _clean_int(item.get("chapters"), low=1, high=10000)
            if not _HEX64.match(key[4:]) or chapter is None \
                    or chapters is None or chapter >= chapters \
                    or (pos < 5 and chapter == 0):
                continue
            cleaned[key] = {
                "pos": pos, "dur": dur, "at": at, "chapter": chapter,
                "chapters": chapters,
                "title": _listener_text(item.get("title")),
                "author": _listener_text(item.get("author"))}
        elif pos >= 5:
            cleaned[key] = {"pos": pos, "dur": dur, "at": at}
    return dict(sorted(cleaned.items(),
                       key=lambda kv: (-kv[1]["at"], kv[0])
                       )[:MAX_LISTENER_PLACES])


def _clean_listener_gone(value: object,
                         now_ms: int | None = None) -> dict[str, int]:
    """Deletion tombstones: key -> when it was taken out (ms)."""
    if not isinstance(value, dict):
        return {}
    moment = int(time.time() * 1000) if now_ms is None else now_ms
    cleaned: dict[str, int] = {}
    for index, (key, item) in enumerate(value.items()):
        if index >= 1000:
            break
        # A place a skewed clock dated a day ahead, taken out now,
        # carries a tombstone just past it: two days, no more.
        at = _clean_int(item, high=moment + 172800000)
        if _listener_key(key) and at is not None:
            cleaned[key] = at
    return dict(sorted(cleaned.items(), key=lambda kv: (-kv[1], kv[0])
                       )[:MAX_LISTENER_GONE])


def _merge_listener(places: dict, gone: dict,
                    new_places: dict, new_gone: dict) -> None:
    """Per work the newest word wins; a tombstone at or after a
    place beats it, a tie keeps what is already held."""
    for key in set(new_places) | set(new_gone):
        place = places.get(key)
        if key in new_places and (place is None or
                new_places[key]["at"] > place["at"]):
            place = new_places[key]
        stamp = max(gone.get(key, -1), new_gone.get(key, -1))
        if stamp >= 0 and (place is None or stamp >= place["at"]):
            places.pop(key, None)
            gone[key] = stamp
        elif place is not None:
            places[key] = place
            gone.pop(key, None)


def _capped_listener(places: dict, gone: dict) -> tuple[dict, dict]:
    return (dict(sorted(places.items(),
                        key=lambda kv: (-kv[1]["at"], kv[0])
                        )[:MAX_LISTENER_PLACES]),
            dict(sorted(gone.items(), key=lambda kv: (-kv[1], kv[0])
                        )[:MAX_LISTENER_GONE]))


def _read_listener_memory(path: Path) -> tuple[dict, dict]:
    """The file, cleaned; over the byte cap is corruption,
    quarantined unread, deep or broken JSON the same way."""
    try:
        oversized = path.stat().st_size > MAX_LISTENER_MEMORY_BYTES
    except OSError:
        oversized = False
    if oversized:
        _quarantine(path)
        return {}, {}
    memory = _read_json_typed(path, dict, {})
    places = _clean_listener_places(memory.get("places"))
    gone = _clean_listener_gone(memory.get("gone"))
    for key in list(gone):
        if key in places and gone[key] < places[key]["at"]:
            del gone[key]
        else:
            places.pop(key, None)
    return places, gone


_DURATION_FORMAT = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")


def _clean_chapter_durations(raw) -> dict:
    """Persisted measurements, cleaned entry by entry.

    Only the exact shape the probe writes survives: a 64-hex
    fingerprint, seconds finite and inside a generous bound (or
    None -- a chapter whose format is proven but whose length is
    not), a real bool for estimated, and a short format word.
    Anything else is dropped, never trusted and never fatal.
    """
    cleaned: dict[str, tuple] = {}
    if not isinstance(raw, dict):
        return cleaned
    for key, value in raw.items():
        if len(cleaned) >= MAX_CHAPTER_DURATIONS:
            break
        if not isinstance(key, str) or not _HEX64.match(key):
            continue
        if not isinstance(value, (list, tuple)) or len(value) != 3:
            continue
        seconds, estimated, measured_format = value
        if seconds is not None:
            if isinstance(seconds, bool) \
                    or not isinstance(seconds, (int, float)) \
                    or not math.isfinite(seconds) \
                    or not 0 < seconds <= 10 ** 7:
                continue
            seconds = float(seconds)
        if not isinstance(estimated, bool):
            continue
        if measured_format is not None and (
                not isinstance(measured_format, str)
                or not _DURATION_FORMAT.match(measured_format)):
            continue
        cleaned[key] = (seconds, estimated, measured_format)
    return cleaned


def _read_chapter_durations(path: Path) -> dict:
    """The persisted measurements; over the byte cap is
    corruption, quarantined unread, broken JSON the same way
    (``_read_json_typed`` quarantines it), so a damaged cache
    costs one re-measure, never the node's start."""
    try:
        oversized = path.stat().st_size > MAX_CHAPTER_DURATIONS_BYTES
    except OSError:
        oversized = False
    if oversized:
        _quarantine(path)
        return {}
    return _clean_chapter_durations(_read_json_typed(path, dict, {}))


def _is_global_ip(text: str) -> bool | None:
    """True/False for an IP literal, None if ``text`` is a hostname."""
    try:
        addr = ipaddress.ip_address(text)
    except ValueError:
        return None
    return bool(addr.is_global)


def address_allowed(address: object, *, allow_private: bool = False,
                    resolve: bool = False) -> bool:
    """Whether a peer/meeting-point address may be dialed.

    http(s) only, no credentials, no query/fragment. Loopback,
    private, link-local, reserved and multicast literals are refused
    unless ``allow_private`` (same-network discovery, or an address
    the user typed). With ``resolve``, a hostname must resolve only
    to global addresses -- an announcement must not smuggle a LAN
    target behind a public-looking name. (Resolution is checked at
    ingest and again at dial time by the caller; a name that flips
    between the two is a documented residual, and content stays
    hash/signature-verified regardless.)
    """
    if not isinstance(address, str) or not address or len(address) > 500:
        return False
    if any(ord(c) <= 0x20 or ord(c) == 0x7F for c in address):
        return False
    try:
        parts = urllib.parse.urlsplit(address)
        _ = parts.port
    except ValueError:
        return False
    if parts.scheme not in ("http", "https"):
        return False
    if not parts.hostname or parts.username or parts.password:
        return False
    if parts.query or parts.fragment:
        return False
    global_ip = _is_global_ip(parts.hostname)
    if global_ip is not None:
        return global_ip or allow_private
    if parts.hostname.lower() in ("localhost",) or \
            parts.hostname.lower().endswith(".local"):
        return allow_private
    if resolve and not allow_private:
        try:
            infos = socket.getaddrinfo(parts.hostname, parts.port or 80,
                                       proto=socket.IPPROTO_TCP)
        except OSError:
            return False
        for info in infos:
            ip = info[4][0]
            if _is_global_ip(ip) is not True:
                return False
    return True


def _normalize_address(address: str) -> str:
    return address.rstrip("/")


# ---------------------------------------------------------------------------
# announcements: signed, expiring "my shelf is reachable here"
# ---------------------------------------------------------------------------

def make_announcement(private_hex: str, addresses: list[str], *,
                      relay: str = "", works: int = 0,
                      lifetime: int = ANNOUNCEMENT_LIFETIME,
                      now: int | None = None) -> dict:
    created = _now() if now is None else int(now)
    payload = {
        "format": _ANNOUNCEMENT_FORMAT,
        "public_key": public_from_private(private_hex),
        "addresses": list(addresses)[:MAX_ADDRESSES],
        "relay": relay or "",
        "works": int(works),
        "created_at": created,
        "expires_at": created + int(lifetime),
    }
    payload["signature"] = sign(private_hex, canonical_json(payload))
    return payload


def validate_announcement(data: object, *, now: int | None = None,
                          allow_private: bool = False,
                          allow_private_relay: bool = False,
                          allow_private_addresses=()
                          ) -> dict | None:
    """Return the announcement if well-formed, fresh and signed.

    Anything else returns None: a hostile or stale announcement is
    dropped, never half-trusted. Addresses are filtered to dialable
    ones under the caller's private-address policy; an announcement
    left with no address and no relay is useless and dropped.
    """
    if not isinstance(data, dict):
        return None
    if set(data) != {"format", "public_key", "addresses", "relay",
                     "works", "created_at", "expires_at", "signature"}:
        return None
    if data["format"] != _ANNOUNCEMENT_FORMAT:
        return None
    public_key = data["public_key"]
    if not isinstance(public_key, str) or not _HEX64.match(public_key):
        return None
    created, expires = data["created_at"], data["expires_at"]
    if isinstance(created, bool) or isinstance(expires, bool) or \
            not isinstance(created, int) or not isinstance(expires, int):
        return None
    moment = _now() if now is None else int(now)
    if created > moment + MAX_CLOCK_SKEW or expires <= moment:
        return None
    if expires - created <= 0 or \
            expires - created > MAX_ANNOUNCEMENT_LIFETIME:
        return None
    if isinstance(data["works"], bool) or \
            not isinstance(data["works"], int) or \
            not 0 <= data["works"] <= 1_000_000:
        return None
    if not isinstance(data["addresses"], list) or \
            len(data["addresses"]) > MAX_ADDRESSES:
        return None
    relay = data["relay"]
    if not isinstance(relay, str) or \
            (relay and not address_allowed(
                relay,
                allow_private=allow_private or allow_private_relay)):
        return None
    # The signed payload is never mutated: filtering happens when
    # dialing or re-serving, or the signature would stop verifying.
    # Here we only require at least one dialable address (or a relay)
    # under the caller's policy.
    exact_private = {_normalize_address(a)
                     for a in allow_private_addresses
                     if isinstance(a, str) and a}
    dialable = [address for address in data["addresses"]
                if address_allowed(
                    address,
                    allow_private=allow_private or (
                        isinstance(address, str)
                        and _normalize_address(address)
                        in exact_private))]
    if not dialable and not relay:
        return None
    signature = data["signature"]
    if not isinstance(signature, str) or len(signature) != 128:
        return None
    payload = {key: data[key] for key in data if key != "signature"}
    try:
        if not verify(public_key, canonical_json(payload), signature):
            return None
    except Exception:
        return None
    cleaned = dict(payload)
    cleaned["signature"] = signature
    return cleaned


def record_announcement_mark(marks: dict[str, int], announcement: dict,
                             *, now: int | None = None) -> bool:
    """Replay gate: is this announcement new enough to accept?

    ``marks`` is the caller's high-water mark per identity -- the
    ``created_at`` of the newest announcement ever accepted from
    it. Expiry alone never stopped a replay: anyone who had seen
    an announcement could send it again inside its validity
    window (an hour for an honest node, up to
    ``MAX_ANNOUNCEMENT_LIFETIME`` for one signed that way) and
    resurrect a dead address, overwrite the newer relay state, or
    repoint a meeting point at where a shelf used to be. So,
    exactly as catalogs already refused rollback, an announcement
    strictly older than the mark is refused and the mark moves
    only forward.

    Equal timestamps are accepted on purpose: one round signs
    several flavors (direct, one per meeting point, same-network)
    often inside the same second, and ``created_at`` has
    one-second grain. The price is declared: within one second,
    last writer wins, and a node whose fast clock is corrected
    looks older than its own mark until its clock reaches the
    mark again -- at most ``MAX_CLOCK_SKEW``, because nothing
    further in the future was ever accepted. A mark is forgotten
    once every announcement it could refuse is necessarily
    expired (mark + the maximum lifetime), and the table is
    capped, oldest marks first, so invented identities cannot
    grow it without bound. The wire format is unchanged: older
    nodes still talk to newer ones, they just do not get this
    protection themselves. The caller holds whatever lock guards
    ``marks`` and persists it if it wants the gate across restarts.
    """
    moment = _now() if now is None else int(now)
    for key in [key for key, mark in marks.items()
                if mark + MAX_ANNOUNCEMENT_LIFETIME <= moment]:
        del marks[key]
    public_key = announcement["public_key"]
    created = announcement["created_at"]
    if created < marks.get(public_key, 0):
        return False
    marks[public_key] = max(created, marks.get(public_key, 0))
    while len(marks) > MAX_ANNOUNCEMENT_MARKS:
        del marks[min(marks, key=marks.get)]
    return True


# ---------------------------------------------------------------------------
# bounded HTTP client (peer answers are untrusted input)
# ---------------------------------------------------------------------------

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


class _HttpStatusError(OSError):
    """A peer/meeting-point refusal, status and pause kept.

    The words stay ``HTTP <status>``, exactly what callers always
    saw; what is new is that 429/503 no longer loses the
    Retry-After and the bounded refusal body on the floor.
    """

    def __init__(self, status: int, retry_after=None, body: bytes = b""):
        super().__init__(f"HTTP {status}")
        self.status = status
        self.retry_after = retry_after
        self.body = body[:512]


def _busy_delay(exc: Exception, seen: int) -> float | None:
    """Seconds to wait for a busy source, or None if not busy.

    Busy is 429, or 503 from a shelf that is on (a shelf switched
    off says so, and that is absence, not a pause).  404, 504,
    timeouts and refused connections are never busy.  Retry-After
    counts only as a plain count of seconds: a date would trust
    the stranger's clock, and negative, garbled or absurd values
    fall back to our own doubling backoff.  Every answer is
    clamped, so no header can make this client hammer or hang.
    """
    if isinstance(exc, _HttpStatusError):
        status, raw, body = exc.status, exc.retry_after, exc.body
    elif isinstance(exc, urllib.error.HTTPError):
        status = exc.code
        raw = exc.headers.get("Retry-After") if exc.headers else None
        try:
            body = exc.read(512)
        except Exception:
            body = b""
    else:
        return None
    if status not in (429, 503) or b"network off" in body:
        return None
    text = raw.strip() if isinstance(raw, str) else ""
    delay = float(text) if re.fullmatch(r"\d{1,10}", text) else \
        SOURCE_BUSY_BACKOFF_SECONDS * 2 ** min(seen, 6)
    return min(SOURCE_BUSY_MAX_WAIT_SECONDS,
               max(SOURCE_BUSY_MIN_WAIT_SECONDS, delay))


def _http_request(method: str, address: str, path: str, *,
                  body: bytes | None, headers: dict, cap: int,
                  timeout: float, stop=None) -> bytes:
    """One peer/meeting-point request under a total deadline.

    A socket timeout alone is only an inactivity timeout: a peer
    dripping one byte just inside it held a sync round (and the
    sync lock) forever. Here connect, TLS, headers and body share
    one monotonic deadline of four socket timeouts -- room for a
    slow legitimate link, none for a drip -- enforced on every
    recv by the same deadline socket the chunk fetcher uses.
    ``stop`` (the service switch-off event, when the caller has
    one) is checked before dialing and between body reads.
    Redirects are never followed: the address that was checked
    against policy is the only address dialed.
    """
    if stop is not None and stop.is_set():
        raise OSError("rede desligada")
    timeout = float(timeout)
    if timeout <= 0:
        raise ValueError("timeout inválido")
    parts = urllib.parse.urlsplit(_normalize_address(address))
    if parts.scheme not in ("http", "https") or not parts.hostname \
            or parts.username or parts.password:
        raise ValueError("endereço inválido")
    port = parts.port or (443 if parts.scheme == "https" else 80)
    deadline = time.monotonic() + 4.0 * timeout
    sock = socket.create_connection((parts.hostname, port),
                                    timeout=timeout)
    try:
        if parts.scheme == "https":
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("tempo esgotado falando com o par")
            sock.settimeout(min(timeout, remaining))
            sock = ssl.create_default_context().wrap_socket(
                sock, server_hostname=parts.hostname)
        connection = http.client.HTTPConnection(
            parts.hostname, port, timeout=timeout)
        connection.sock = _DeadlineSocket(sock, deadline, timeout)
        sock = None  # owned by the connection now
        try:
            target = parts.path.rstrip("/") + path
            connection.request(method, target or "/", body=body,
                               headers={**headers,
                                        "Connection": "close"})
            response = connection.getresponse()
            if not 200 <= response.status < 300:
                try:
                    refusal = response.read1(512)
                except Exception:
                    refusal = b""
                raise _HttpStatusError(
                    response.status,
                    response.headers.get("Retry-After"), refusal)
            pieces: list[bytes] = []
            total = 0
            while True:
                if stop is not None and stop.is_set():
                    raise OSError("rede desligada")
                if time.monotonic() >= deadline:
                    raise TimeoutError(
                        "o outro aparelho responde devagar demais; "
                        "desisti por agora")
                piece = response.read1(min(65536, cap + 1 - total))
                if not piece:
                    break
                pieces.append(piece)
                total += len(piece)
                if total > cap:
                    raise ValueError("resposta grande demais; recusada")
            return b"".join(pieces)
        finally:
            connection.close()
    finally:
        if sock is not None:
            sock.close()


def _http_get(address: str, path: str, *, cap: int,
              timeout: float = FETCH_TIMEOUT, stop=None) -> bytes:
    return _http_request(
        "GET", address, path, body=None, cap=cap, timeout=timeout,
        stop=stop,
        headers={"User-Agent": "CypherAudioNode",
                 "Accept-Encoding": "identity"})


def _http_get_json(address: str, path: str, *, cap: int,
                   timeout: float = FETCH_TIMEOUT, stop=None):
    body = _http_get(address, path, cap=cap, timeout=timeout, stop=stop)
    return _loads(body.decode("utf-8"))


def _http_post_json(address: str, path: str, payload: object, *,
                    cap: int = 65536,
                    timeout: float = FETCH_TIMEOUT, stop=None):
    body = _http_request(
        "POST", address, path,
        body=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        cap=cap, timeout=timeout, stop=stop,
        headers={"User-Agent": "CypherAudioNode",
                 "Content-Type": "application/json",
                 "Accept-Encoding": "identity"})
    return _loads(body.decode("utf-8")) if body else {}


def _relay_respond_payload(private_hex: str, public_key: str,
                           request_id: str, status: int, body: bytes,
                           proof_version: int) -> dict:
    """A signed relay answer in the proof version the point speaks.

    Version 2 signs the status alongside the request id and the
    body digest; version 1 is the exact legacy shape, for a
    meeting point whose poll already proved it runs old code.
    No nonce here on purpose: the request id is 128 random bits,
    the first answer wins, and the entry is dropped on delivery,
    so a captured answer cannot be replayed anywhere it was not
    already the genuine answer.
    """
    ts = _now()
    digest = hashlib.sha256(body).hexdigest()
    payload = {
        "public_key": public_key, "id": request_id,
        "status": status,
        "body_b64": base64.b64encode(body).decode(),
        "ts": ts,
    }
    if proof_version == 2:
        payload["proof_version"] = 2
        message = (f"vox-relay-respond/2:{request_id}:{status}:"
                   f"{digest}:{ts}")
    else:
        message = f"vox-relay-respond:{request_id}:{digest}:{ts}"
    payload["signature"] = sign(private_hex, message.encode())
    return payload


# ---------------------------------------------------------------------------
# public distributed hash table bootstrap (ownerless discovery)
# ---------------------------------------------------------------------------

def _bencode(value) -> bytes:
    if isinstance(value, int):
        return b"i" + str(value).encode() + b"e"
    if isinstance(value, bytes):
        return str(len(value)).encode() + b":" + value
    if isinstance(value, list):
        return b"l" + b"".join(_bencode(item) for item in value) + b"e"
    if isinstance(value, dict):
        items = sorted(value.items())
        return b"d" + b"".join(_bencode(k) + _bencode(v)
                               for k, v in items) + b"e"
    raise TypeError(type(value).__name__)


def _bdecode(data: bytes, _depth: int = 0):
    """Bounded bencode decode; ValueError on anything malformed."""
    if _depth > 20 or len(data) > 65536:
        raise ValueError("bencode too large/deep")

    def parse(pos: int, depth: int):
        if pos >= len(data) or depth > 20:
            raise ValueError("bencode truncated")
        token = data[pos:pos + 1]
        if token == b"i":
            end = data.index(b"e", pos)
            return int(data[pos + 1:end]), end + 1
        if token == b"l":
            items, pos = [], pos + 1
            while data[pos:pos + 1] != b"e":
                item, pos = parse(pos, depth + 1)
                items.append(item)
                if len(items) > 1000:
                    raise ValueError("bencode list too long")
            return items, pos + 1
        if token == b"d":
            items, pos = {}, pos + 1
            while data[pos:pos + 1] != b"e":
                key, pos = parse(pos, depth + 1)
                if not isinstance(key, bytes):
                    raise ValueError("bencode key not bytes")
                value, pos = parse(pos, depth + 1)
                items[key] = value
                if len(items) > 1000:
                    raise ValueError("bencode dict too long")
            return items, pos + 1
        if token.isdigit():
            colon = data.index(b":", pos)
            length = int(data[pos:colon])
            if length < 0 or length > 65536:
                raise ValueError("bencode string too long")
            start = colon + 1
            if start + length > len(data):
                raise ValueError("bencode truncated")
            return data[start:start + length], start + length
        raise ValueError("bencode malformed")

    value, pos = parse(0, _depth)
    if pos != len(data):
        raise ValueError("bencode trailing bytes")
    return value


def dht_discover(bootstrap: list, node_id: bytes, node_port: int, *,
                 timeout: float = 3.0, max_queries: int = 24,
                 announce: bool = True, sock=None,
                 deadline: float | None = None) -> list[str]:
    """Find VOX peers through the public DHT; announce ourselves.

    Best effort by design: every failure (no UDP, bootstrap down,
    hostile answers) returns what was found so far, possibly empty.
    Returned addresses are ``http://<global-ip>:<port>`` candidates;
    the caller still verifies the signed announcement at each one
    before trusting or syncing anything.
    """
    own_sock = sock is None
    if own_sock:
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        except OSError:
            return []
    peers: list[str] = []
    seen_peers: set[str] = set()
    queue: list[tuple[str, int]] = []
    for entry in bootstrap or []:
        try:
            host, port = entry[0], int(entry[1])
            ip = socket.gethostbyname(str(host))
            queue.append((ip, port))
        except (OSError, ValueError, IndexError, TypeError):
            continue
    queried: set[tuple[str, int]] = set()
    tokens: list[tuple[str, int, bytes]] = []
    try:
        sock.settimeout(timeout)
        while queue and len(queried) < max_queries:
            if deadline is not None and time.monotonic() >= deadline:
                break  # discovery's wall; name lookups stay outside it
            target = queue.pop(0)
            if target in queried:
                continue
            queried.add(target)
            query = _bencode({
                b"t": b"vx", b"y": b"q", b"q": b"get_peers",
                b"a": {b"id": node_id, b"info_hash": _DHT_INFOHASH},
            })
            try:
                sock.sendto(query, target)
                data, _addr = sock.recvfrom(65536)
                reply = _bdecode(data)
            except (OSError, ValueError):
                continue
            if not isinstance(reply, dict):
                continue
            body = reply.get(b"r")
            if not isinstance(body, dict):
                continue
            token = body.get(b"token")
            if isinstance(token, bytes) and token:
                tokens.append((target[0], target[1], token))
            values = body.get(b"values")
            if isinstance(values, list):
                for compact in values[:100]:
                    if not isinstance(compact, bytes) or len(compact) != 6:
                        continue
                    ip = socket.inet_ntoa(compact[:4])
                    port = struct.unpack(">H", compact[4:])[0]
                    if not port or _is_global_ip(ip) is not True:
                        continue
                    address = f"http://{ip}:{port}"
                    if address not in seen_peers:
                        seen_peers.add(address)
                        peers.append(address)
            nodes = body.get(b"nodes")
            if isinstance(nodes, bytes):
                for offset in range(0, len(nodes) - 25, 26):
                    compact = nodes[offset + 20:offset + 26]
                    ip = socket.inet_ntoa(compact[:4])
                    port = struct.unpack(">H", compact[4:])[0]
                    if port and _is_global_ip(ip) is True and \
                            (ip, port) not in queried:
                        queue.append((ip, port))
        if announce and node_port:
            for ip, port, token in tokens[:16]:
                message = _bencode({
                    b"t": b"vx", b"y": b"q", b"q": b"announce_peer",
                    b"a": {b"id": node_id, b"info_hash": _DHT_INFOHASH,
                           b"port": int(node_port),
                           b"implied_port": 0, b"token": token},
                })
                try:
                    sock.sendto(message, (ip, port))
                except OSError:
                    pass
    finally:
        if own_sock:
            sock.close()
    return peers


# ---------------------------------------------------------------------------
# router port forwarding (UPnP, best effort, no vendor names)
# ---------------------------------------------------------------------------

def _is_router_ip(text: str) -> bool:
    """A plausible home-router address: a private IP literal.

    Loopback, link-local, multicast, reserved, and public addresses
    are not the gateway description we may fetch or POST SOAP to.
    """
    try:
        addr = ipaddress.ip_address(text)
    except ValueError:
        return False
    return bool(addr.is_private and not addr.is_loopback
                and not addr.is_link_local and not addr.is_multicast
                and not addr.is_reserved and not addr.is_unspecified)


def _upnp_parse_location(response: bytes,
                         source_ip: str | None = None) -> str | None:
    """Location of the router description, origin-validated.

    SSDP answers arrive by UDP from anyone on the network, so the
    answer is only trusted when it comes from the very machine the
    LOCATION names, and that machine is a private-address router.
    Without this, any LAN device (or a spoofed packet) could point
    the node at an arbitrary URL and have it fetch/POST there.
    """
    for line in response.decode("utf-8", "replace").splitlines():
        if line.lower().startswith("location:"):
            location = line.split(":", 1)[1].strip()
            if not address_allowed(location, allow_private=True):
                return None
            host = urllib.parse.urlsplit(location).hostname or ""
            if not _is_router_ip(host):
                return None
            if source_ip is not None and host != source_ip:
                return None
            return location
    return None


def _upnp_control_url(device_xml: str, base: str) -> str | None:
    base_host = urllib.parse.urlsplit(base).hostname
    for service in ("WANIPConnection", "WANPPPConnection"):
        marker = device_xml.find(service)
        if marker < 0:
            continue
        match = re.search(r"<controlURL>([^<]+)</controlURL>",
                          device_xml[marker:marker + 4000])
        if match:
            control = urllib.parse.urljoin(base, match.group(1).strip())
            # The control endpoint must stay on the router itself;
            # a description pointing SOAP at a third machine is
            # refused, never POSTed to.
            if urllib.parse.urlsplit(control).hostname != base_host:
                return None
            if not address_allowed(control, allow_private=True):
                return None
            return control
    return None


def _upnp_soap(control_url: str, action: str, args: dict,
               timeout: float = 4.0) -> str:
    service = "urn:schemas-upnp-org:service:WANIPConnection:1"
    inner = "".join(f"<{k}>{v}</{k}>" for k, v in args.items())
    body = ('<?xml version="1.0"?>'
            '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"'
            ' s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
            f'<s:Body><u:{action} xmlns:u="{service}">{inner}'
            f"</u:{action}></s:Body></s:Envelope>").encode("utf-8")
    request = urllib.request.Request(
        control_url, data=body, method="POST",
        headers={"Content-Type": 'text/xml; charset="utf-8"',
                 "SOAPAction": f'"{service}#{action}"'})
    with _OPENER.open(request, timeout=timeout) as response:
        return response.read(65536).decode("utf-8", "replace")


def upnp_unmap_port(control_url: str, node_port: int, *,
                    timeout: float = 2.0) -> bool:
    """Remove a mapping made by :func:`upnp_map_port_detailed`.

    Switching the network off must close the hole it opened in the
    router, not leave it forwarding for the lease duration. Best
    effort: a router that does not answer keeps the lease expiry as
    the backstop, and that is reported by the False return.
    """
    host = urllib.parse.urlsplit(control_url or "").hostname or ""
    if not _is_router_ip(host):
        return False
    try:
        _upnp_soap(control_url, "DeletePortMapping", {
            "NewRemoteHost": "", "NewExternalPort": int(node_port),
            "NewProtocol": "TCP",
        }, timeout=timeout)
        return True
    except Exception:
        return False


def upnp_map_port_detailed(node_port: int, *, timeout: float = 3.0,
                           ssdp_target: tuple[str, int] =
                           ("239.255.255.250", 1900),
                           local_ip: str | None = None):
    """Map ``node_port``; return (public address, control URL, port)
    or None. The control URL is kept so switching off can delete
    exactly this mapping again."""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(timeout)
        search = (
            "M-SEARCH * HTTP/1.1\r\n"
            f"HOST: {ssdp_target[0]}:{ssdp_target[1]}\r\n"
            'MAN: "ssdp:discover"\r\nMX: 2\r\n'
            "ST: urn:schemas-upnp-org:device:InternetGatewayDevice:1\r\n"
            "\r\n").encode("utf-8")
        sock.sendto(search, ssdp_target)
        location = None
        attempts = 0
        while location is None and attempts < 16:
            data, addr = sock.recvfrom(8192)
            attempts += 1
            location = _upnp_parse_location(data, source_ip=addr[0])
        sock.close()
        if location is None:
            return None
        with _OPENER.open(location, timeout=timeout) as response:
            device_xml = response.read(262144).decode("utf-8", "replace")
        control = _upnp_control_url(device_xml, location)
        if not control:
            return None
        if local_ip is None:
            probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            probe.connect(("8.8.8.8", 80))
            local_ip = probe.getsockname()[0]
            probe.close()
        _upnp_soap(control, "AddPortMapping", {
            "NewRemoteHost": "", "NewExternalPort": node_port,
            "NewProtocol": "TCP", "NewInternalPort": node_port,
            "NewInternalClient": local_ip, "NewEnabled": 1,
            "NewPortMappingDescription": "VOX",
            "NewLeaseDuration": 86400,
        }, timeout=timeout)
        reply = _upnp_soap(control, "GetExternalIPAddress", {},
                           timeout=timeout)
        match = re.search(r"<NewExternalIPAddress>([^<]+)"
                          r"</NewExternalIPAddress>", reply)
        if not match:
            return None
        external = match.group(1).strip()
        if _is_global_ip(external) is not True:
            # Mapping was created but is not publicly usable; remove
            # it again instead of leaving a dangling forward.
            upnp_unmap_port(control, node_port, timeout=timeout)
            return None
        return (f"http://{external}:{node_port}", control,
                int(node_port))
    except Exception:
        return None


def upnp_map_port(node_port: int, *, timeout: float = 3.0,
                  ssdp_target: tuple[str, int] = ("239.255.255.250", 1900),
                  local_ip: str | None = None) -> str | None:
    """Ask the home router to forward ``node_port``; return public
    address (``http://<external-ip>:<port>``) or None. Best effort:
    many routers have this off, and carrier NAT defeats it entirely;
    failure only means "not directly dialable", never an error."""
    detailed = upnp_map_port_detailed(
        node_port, timeout=timeout, ssdp_target=ssdp_target,
        local_ip=local_ip)
    return detailed[0] if detailed else None


def local_addresses(node_port: int) -> list[str]:
    """This machine's LAN addresses for the node port (announced so
    same-network peers can dial; filtered by policy at receivers)."""
    found: list[str] = []
    try:
        infos = socket.getaddrinfo(socket.gethostname(), node_port,
                                   socket.AF_INET,
                                   socket.SOCK_STREAM)
        for info in infos:
            ip = info[4][0]
            if _is_global_ip(ip) is False and \
                    not ipaddress.ip_address(ip).is_loopback:
                address = f"http://{ip}:{node_port}"
                if address not in found:
                    found.append(address)
    except OSError:
        pass
    if not found:
        try:
            probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            probe.connect(("8.8.8.8", 80))
            ip = probe.getsockname()[0]
            probe.close()
            if not ipaddress.ip_address(ip).is_loopback:
                found.append(f"http://{ip}:{node_port}")
        except OSError:
            pass
    return found


# ---------------------------------------------------------------------------
# the service
# ---------------------------------------------------------------------------

_DEFAULT_CONFIG = {
    "enabled": False,
    "manual_peers": [],
    "meeting_points": [],
    "followed": [],
    "blocked_curators": [],
    # Works known to belong to a blocked curator, remembered after
    # their catalog is dropped so already-downloaded works stay
    # hidden and unserved until the curator is unblocked.
    "blocked_curator_works": {},
    # Display names of blocked curators, kept so the interface can
    # still name them -- and offer the way back -- after their
    # catalog is dropped. Blocking must never be a one-way door.
    "blocked_curator_names": {},
    "blocked_works": [],
    "pinned": [],
    # The shelf name the person chose, "" for the generated one.
    # Signed into the own catalog only; the key stays the identity.
    "shelf_name": "",
    # Selective sync policy for automatic downloads (cycle 74);
    # the default means "no policy chosen" and changes nothing.
    "sync_policy": {"languages": [], "max_work_bytes": None,
                    "max_total_bytes": None,
                    "order": "smallest_first"},
    "bootstrap": DEFAULT_BOOTSTRAP,
}


class NetworkService:
    """One node's opt-in mesh presence. Thread-safe; UI-facing.

    ``data_dir`` holds everything under ``network/``; ``app_root``
    locates the starter shelf (``site/shelf.json`` + audio) seeded
    into the shelf when the user first connects. Nothing here touches
    the network until :meth:`set_enabled` (or a persisted enabled
    choice at app start) -- constructing the service is offline.
    """

    def _load_safety(self, loader, filename, empty_factory):
        """Load a local safety control; quarantine a corrupt file.

        A truncated or hand-mangled denylist/filter file used to make
        the whole service fail to construct (cycle 105). The corrupt
        bytes are kept beside the original as ``<name>.corrupt`` for
        inspection and the control starts empty -- the person can
        re-ban/re-filter, and the node opens.
        """
        try:
            return loader()
        except SafetyError:
            corrupt = self.root / filename
            try:
                os.replace(corrupt, corrupt.with_name(filename + ".corrupt"))
            except OSError:
                pass
            try:
                return loader()  # the file is gone now: an empty control
            except SafetyError:
                return empty_factory()

    def __init__(self, data_dir, app_root=None, *,
                 node_port: int = DEFAULT_NODE_PORT,
                 lan_port: int = DEFAULT_LAN_PORT,
                 sync_interval: float = SYNC_INTERVAL_SECONDS,
                 enable_lan: bool = True,
                 enable_dht: bool = True,
                 enable_upnp: bool = True,
                 seed_starter: bool = True):
        self.data_dir = Path(data_dir)
        self.root = self.data_dir / "network"
        self.root.mkdir(parents=True, exist_ok=True)
        self.app_root = Path(app_root) if app_root else None
        self.node_port = int(node_port)
        self.lan_port = int(lan_port)
        self.sync_interval = float(sync_interval)
        self.enable_lan = enable_lan
        self.enable_dht = enable_dht
        self.enable_upnp = enable_upnp
        self.seed_starter = seed_starter

        self.store = NodeStore(self.root / "node")
        self.audio_dir = self.root / "audio"
        self.audio_dir.mkdir(parents=True, exist_ok=True)
        # Local anti-spam admission ledger, fail-closed illegal/unwanted
        # content hash denylist, and metadata filter (see safety.py).
        # A corrupt safety file must never brick the node (cycle 105):
        # it is quarantined next to the original and the control starts
        # empty, the same saneamento the rest of the local state gets.
        self.admission_ledger = AdmissionLedger(path=self.root)
        self.content_denylist = self._load_safety(
            lambda: ContentDenylist(path=self.root),
            CONTENT_DENYLIST_FILE, ContentDenylist)
        self.content_filter = self._load_safety(
            lambda: ContentFilter.load(self.root),
            CONTENT_FILTER_FILE, ContentFilter)

        self._lock = threading.RLock()
        self._sync_lock = threading.Lock()
        # The person's places have their own lock: a pause saving
        # a place must never wait behind a sync round.
        self._memory_lock = threading.Lock()
        self._listener_places: dict[str, dict] = {}
        self._listener_gone: dict[str, int] = {}
        # Wrong-clock evidence (see CLOCK_DIAGNOSIS_IDENTITIES):
        # memory only, never persisted -- a restart re-earns it.
        self._clock_lock = threading.Lock()
        self._clock_evidence: list[dict] = []
        self._clock_checks: list[tuple[float, str]] = []
        # Per-work materialization locks and the stat signatures of
        # chapter files whose bytes this process has already proven
        # against the manifest (see _materialize_chapters).
        self._materialize_locks: dict[str, threading.Lock] = {}
        self._materialize_locks_guard = threading.Lock()
        # The one shelf disk account (see _DiskReservation): bytes
        # reserved by writers in flight, the last scanned disk total
        # kept current by every accounted write (a shelf scan per
        # chunk or chapter would freeze a cheap machine), and a
        # generation so a scan during a write is never trusted to
        # have seen exactly that write. Deletions drop the cache;
        # a refusal re-scans before it refuses, so room freed
        # outside the account is never denied.
        self._disk_lock = threading.RLock()
        self._disk_reserved = 0
        self._disk_used_cache: int | None = None
        self._disk_scan_generation = 0
        # The work the player last asked a chapter of (see
        # chapter_file): in-process, never a pin -- eviction spares
        # it while this program runs, and nothing about listening
        # is written down or announced.
        self._playing_work = ""
        self._verified_audio: dict[tuple[str, int], tuple] = {}
        # Transcript hash -> stat signature of the chunk file whose
        # bytes this process has already proven against that hash,
        # so the status poll does not re-hash every transcript.
        self._verified_transcripts: dict[str, tuple] = {}
        # Proven chunks / chapter heads, so the status poll never
        # re-hashes a partial work; a fresh process re-verifies.
        self._verified_chunks: dict[str, tuple] = {}
        self._chapter_head_ok: dict[str, bool] = {}
        # Measured durations/formats survive a restart (cycle
        # 107): the file is keyed by the chapter fingerprint, a
        # hash of the very bytes measured, so a stale entry can
        # only describe other bytes by colliding with SHA-256.
        # Saves are coalesced like the admission ledger's (cycle
        # 105) and flushed when the app closes (see stop()).
        self._chapter_durations: dict[str, tuple] = \
            _read_chapter_durations(self.root / CHAPTER_DURATIONS_FILE)
        self._durations_dirty = 0
        self._durations_saved_at = 0.0
        self._stop = threading.Event()
        self._server = None
        self._threads: list[threading.Thread] = []
        self._identity: dict | None = None
        self._public_address: str | None = None
        self._upnp_mapping: tuple[str, int] | None = None
        self._runtime_generation = 0
        self._seeding = False
        self._downloads: dict[str, dict] = {}
        self._downloading: set[str] = set()
        # Bundle previews a person may consent to: token -> (expiry,
        # file sha256, work id, eviction ids named). Session-only and
        # few; an import carrying one may evict only what was named.
        self._bundle_previews: dict[str, tuple] = {}
        # One cancel signal per download in flight, created when the
        # download registers and dropped when it ends, so a stale
        # signal can never cancel a later attempt at the same work.
        self._download_cancel: dict[str, threading.Event] = {}
        # The room each download in flight holds -- missing blocks
        # plus the playable copy, claimed before the first block.
        # A chapter asked for mid-download materializes inside
        # this same room: asking the account again would refuse
        # the early chapter for bytes its own download is holding.
        self._download_room: dict[str, _DiskReservation] = {}
        # Source memory per attempt, the cancel signal's lifetime.
        self._attempt_sources: dict[str, dict] = {}
        # Works the user cancelled by hand this session. A followed
        # curator's automatic download must not undo that choice at
        # the next sync; asking for the work by name clears it, and
        # it is session-only on purpose -- removal and blocking are
        # the lasting ways to say no, cancel is "not now".
        self._auto_download_declined: set[str] = set()
        # One automatic session at a time, never the gossip lock:
        # sync answers while followed audio travels. Works the
        # automatic path failed or deferred, session-only:
        # work id -> (monotonic time it may be asked again, count).
        self._auto_lock = threading.Lock()
        self._auto_retry: dict[str, tuple[float, int]] = {}
        # The person's own asks (persisted below, see
        # _clean_download_intents) and their one coordinator: at
        # most one manual download runs, the rest wait their turn
        # in tap order, and the wake signal cuts a retry sleep
        # short when a new tap, the switch or a round changes what
        # is due. The active id is set before the download
        # registers itself, so the card never shows a gap.
        self._download_intents: dict[str, dict] = {}
        self._intent_next_seq = 1
        self._intent_active: str | None = None
        self._intent_worker = False
        self._intent_wake = threading.Event()
        self._round_budget: dict | None = None
        self._defer_saves = 0
        self._dirty_saves: set[str] = set()
        self._catalog_cache: dict[str, tuple[dict, SignedCatalog]] = {}
        # Manifests are immutable by hash; the file signature in the
        # key means a removal or corruption is never cached away.
        self._manifest_cache: dict[str, tuple[tuple, WorkManifest]] = {}
        # Details a full shelf could not store, this session only,
        # and the taps already in flight (one per work).
        self._details_manifests: dict[str, WorkManifest] = {}
        self._details_inflight: set[str] = set()
        self._my_catalog_cache: tuple | None = None
        self._relay_cache: dict[str, tuple[float, bool]] = {}
        # meeting point -> monotonic time to probe nonce proofs again
        self._relay_legacy_until: dict[str, float] = {}
        # meeting point -> its current run name, signed into polls
        self._relay_point_ids: dict[str, str] = {}
        self._blocked_chunk_cache: tuple | None = None
        self.last_import: dict | None = None
        self._serve_semaphore = threading.BoundedSemaphore(
            SERVE_MAX_CONCURRENT)
        self._rate: dict[str, list[float]] = {}
        self._bandwidth_lock = threading.Lock()
        self._bandwidth_next = 0.0

        # Local state is untrusted input too: a truncated write, a
        # hand edit, or a future version must never keep the service
        # from starting, and a wrong-typed field (``"pinned": {}``,
        # ``"first_seen": [1]``) must not crash status() on every
        # poll. Unreadable or wrong-shaped files are quarantined as
        # ``.corrompido``; fields are type-checked and capped, and
        # what does not check out is dropped, never guessed at.
        config = _read_json_typed(self.root / "config.json", dict, {})
        self.config = dict(_DEFAULT_CONFIG)
        # Opt-in means opt-in: anything but an explicit True is off,
        # so a corrupt or future config can never switch the network
        # on by itself.
        self.config["enabled"] = config.get("enabled") is True
        self.config["manual_peers"] = _clean_str_list(
            config.get("manual_peers"), 200)
        self.config["meeting_points"] = _clean_str_list(
            config.get("meeting_points"), 50)
        for field in ("followed", "blocked_curators"):
            self.config[field] = _clean_hex_list(config.get(field), 2000)
        for field in ("blocked_works", "pinned"):
            self.config[field] = _clean_hex_list(config.get(field), 20000)
        works_map = config.get("blocked_curator_works")
        self.config["blocked_curator_works"] = {
            key: _clean_hex_list(value, 5000)
            for key, value in list(works_map.items())[:2000]
            if isinstance(key, str) and _HEX64.match(key)
        } if isinstance(works_map, dict) else {}
        names_map = config.get("blocked_curator_names")
        self.config["blocked_curator_names"] = {
            key: value[:200]
            for key, value in list(names_map.items())[:2000]
            if isinstance(key, str) and _HEX64.match(key)
            and isinstance(value, str)
        } if isinstance(names_map, dict) else {}
        try:
            self.config["shelf_name"] = _checked_shelf_name(
                config.get("shelf_name") or "")
        except NetworkError:
            # A hand-mangled name never keeps the service from
            # starting, and never gets signed: the generated name
            # stands until the person chooses a valid one again.
            self.config["shelf_name"] = ""
        # Same rule as the shelf name: a corrupt policy on disk
        # falls back whole to the default and never keeps the
        # service from starting (see _sanitized_sync_policy).
        self.config["sync_policy"] = _sanitized_sync_policy(
            config.get("sync_policy"))
        bootstrap = config.get("bootstrap")
        if isinstance(bootstrap, list):
            self.config["bootstrap"] = [
                [item[0], item[1]] for item in bootstrap[:20]
                if isinstance(item, list) and len(item) == 2
                and isinstance(item[0], str) and 0 < len(item[0]) <= 255
                and _clean_int(item[1], low=1, high=65535) is not None]

        peers = _read_json_typed(self.root / "peers.json", dict, {})
        self.peers: dict[str, dict] = {}
        # Private-address trust is re-derived on every load, never
        # taken from the file: only an address the user typed (still
        # in manual_peers) or one learned by same-network discovery
        # may be dialed privately. A peer record claiming "manual"
        # for an address the user never typed -- the redirect a
        # hostile announcement once planted -- is demoted here, so
        # an already-poisoned peers.json heals itself at startup.
        typed = {_normalize_address(a)
                 for a in self.config["manual_peers"]}
        for address, record in list(peers.items())[:1000]:
            if not isinstance(address, str) or len(address) > 600 \
                    or not isinstance(record, dict):
                continue
            public_key = record.get("public_key")
            announcement = record.get("announcement")
            clean = {
                "address": record.get("address")
                if isinstance(record.get("address"), str)
                and len(record["address"]) <= 500 else "",
                "public_key": public_key if isinstance(public_key, str)
                and _HEX64.match(public_key) else "",
                "source": record.get("source")[:30]
                if isinstance(record.get("source"), str) else "gossip",
                "allow_private": record.get("allow_private") is True,
                "announcement": announcement
                if isinstance(announcement, dict) else None,
            }
            for field in ("last_seen", "failures", "last_sync",
                          "last_ok"):
                clean[field] = _clean_int(record.get(field)) or 0
            is_typed = _normalize_address(address) in typed
            if clean["source"] == "manual" and not is_typed:
                clean["source"] = "gossip"
            if not is_typed and clean["source"] != "lan":
                clean["allow_private"] = False
            self.peers[address] = clean
        catalogs = _read_json_typed(self.root / "catalogs.json", dict, {})
        # Shape only here, deliberately: signatures were verified at
        # ingest, recipients re-verify before trusting, and
        # re-verifying up to 200 stored catalogs in pure Python at
        # every start would freeze a cheap machine for seconds. A
        # catalog whose shape no longer checks out is dropped.
        self.catalogs: dict[str, dict] = {
            key: value
            for key, value in list(catalogs.items())[:MAX_KNOWN_CATALOGS]
            if isinstance(key, str) and _HEX64.match(key)
            and isinstance(value, dict)
            and value.get("public_key") == key
            and isinstance(value.get("entries"), list)
            and len(value["entries"]) <= MAX_CATALOG_ENTRIES}
        own = _read_json_typed(self.root / "own.json", list, [])
        self.own_work_ids: set[str] = set(_clean_hex_list(own, 20000))
        state = _read_json_typed(self.root / "state.json", dict, {})
        self.last_sync_at = _clean_int(state.get("last_sync_at"))
        self.new_works_last_sync = _clean_int(
            state.get("new_works_last_sync"), high=10 ** 6) or 0
        # How many devices actually answered the last round: the
        # stamp alone only proves a round ended, and a person behind
        # a closed NAT read "last sync at 16:12" as success. None in
        # state written before this field -- unknown, never zero.
        self.last_sync_peers = _clean_int(
            state.get("last_sync_peers"), high=10 ** 6)
        self.first_seen = _clean_time_map(state.get("first_seen"))
        self.downloaded_at = _clean_time_map(state.get("downloaded_at"))
        # Works the user removed on purpose. Automatic paths -- the
        # starter shelf seeded at every connect, followed-curator
        # auto-download -- must never bring them back; only the
        # user asking again (download, add the audio) clears one.
        self.removed_works: set[str] = set(
            _clean_hex_list(state.get("removed_works"), 20000))
        # Works that arrived as a bundle by hand: their own honest
        # group, never dressed as a followed curator's.
        self.bundle_works: set[str] = set(
            _clean_hex_list(state.get("bundle_works"), 20000))
        # Works the person asked for and has not got yet. Only a
        # tap ever writes one: blocks already on disk from before
        # this field existed are never promoted into an ask, so
        # consent is never inferred from bytes.
        self._download_intents = _clean_download_intents(
            state.get("download_intent"))
        # Monotonic across cancels and closings, never derived
        # from the asks still standing: a cancelled ask retapped
        # before its old thread noticed once reused the same
        # sequence, so the old ending wrote into the new ask.
        # State written before this field derives it once, here.
        self._intent_next_seq = max(
            _clean_int(state.get("intent_next_seq"),
                       high=10 ** 9) or 1,
            max((i["seq"] for i in
                 self._download_intents.values()), default=0) + 1)
        # Starter track fingerprint -> work id, so a known track is
        # skipped without re-reading and re-hashing its audio.
        seeded = state.get("seeded_starter")
        self.seeded_starter: dict[str, str] = {
            key: value for key, value in list(seeded.items())[:5000]
            if isinstance(key, str) and _HEX64.match(key)
            and isinstance(value, str) and _HEX64.match(value)
        } if isinstance(seeded, dict) else {}
        # Replay high-water marks (see record_announcement_mark),
        # kept apart from the peer records so pruning a peer at the
        # known-peers cap does not make its dead address
        # replayable again. A mark further in the future than the
        # accepted clock skew was never earned by a real
        # announcement, so a hand-mangled file cannot lock an
        # identity out for longer than that skew. Stored peer
        # announcements seed the table too: a shelf written by a
        # version without marks must not accept, on its first
        # fixed run, an announcement older than the one it holds.
        horizon = _now() + MAX_CLOCK_SKEW
        self._announcement_marks: dict[str, int] = {
            key: mark for key, mark in _clean_time_map(
                state.get("announcement_marks"),
                cap=MAX_ANNOUNCEMENT_MARKS).items()
            if mark <= horizon}
        for record in self.peers.values():
            announcement = record.get("announcement")
            if not isinstance(announcement, dict):
                continue
            key = announcement.get("public_key")
            created = _clean_int(announcement.get("created_at"))
            if isinstance(key, str) and _HEX64.match(key) \
                    and created is not None and created <= horizon:
                self._announcement_marks[key] = max(
                    created, self._announcement_marks.get(key, 0))
        # Listening places, their own file in the data directory
        # (not state.json: a place saved every few seconds must
        # not rewrite the sync state, and nothing about listening
        # rides a file other paths read).
        self._listener_places, self._listener_gone = \
            _read_listener_memory(self.data_dir
                                  / "listener-memory.json")
        self.last_error: str | None = None
        # Kept apart from last_error: a successful sync round clears
        # that one, and must not silently erase "your switch choice
        # could not be written to disk".
        self._choice_warning: str | None = None

    # -- persistence ----------------------------------------------------

    def _save_config(self) -> None:
        # Serializing under the lock: json.dumps of a dict another
        # thread is mutating raises RuntimeError mid-save. The lock
        # is re-entrant, so callers already holding it are fine.
        with self._lock:
            _atomic_write_json(self.root / "config.json", self.config)

    def _save_peers(self) -> None:
        if self._defer_saves:
            self._dirty_saves.add("peers")
            return
        with self._lock:
            _atomic_write_json(self.root / "peers.json", self.peers)

    def _save_catalogs(self) -> None:
        if self._defer_saves:
            self._dirty_saves.add("catalogs")
            return
        with self._lock:
            _atomic_write_json(self.root / "catalogs.json", self.catalogs)

    def _save_own(self) -> None:
        with self._lock:
            _atomic_write_json(self.root / "own.json",
                               sorted(self.own_work_ids))

    def _save_state(self, *, force: bool = False) -> None:
        if self._defer_saves and not force:
            self._dirty_saves.add("state")
            return
        # A person's ask, pause or cancel is forced through a
        # sync round's deferred saves: answering 200 for a choice
        # still only in memory, for as long as the round lasts,
        # lost it to any closing in between. The write carries
        # the whole current state, so the dirty mark is spent.
        self._dirty_saves.discard("state")
        with self._lock:
            _atomic_write_json(self.root / "state.json", {
                "last_sync_at": self.last_sync_at,
                "new_works_last_sync": self.new_works_last_sync,
                "last_sync_peers": self.last_sync_peers,
                "first_seen": self.first_seen,
                "downloaded_at": self.downloaded_at,
                "removed_works": sorted(self.removed_works),
                "bundle_works": sorted(self.bundle_works),
                "seeded_starter": self.seeded_starter,
                "announcement_marks": self._announcement_marks,
                "download_intent": self._download_intents,
                "intent_next_seq": self._intent_next_seq,
            })

    def _save_chapter_durations(self) -> None:
        """Best effort: a refusing disk loses the cache, never
        the measurement in memory and never the caller."""
        try:
            _atomic_write_json(
                self.root / CHAPTER_DURATIONS_FILE,
                {key: list(value) for key, value
                 in self._chapter_durations.items()})
        except OSError:
            return
        self._durations_dirty = 0
        self._durations_saved_at = time.monotonic()

    def _note_duration_measured(self) -> None:
        """Coalesced persistence (cycle 107): at most one write
        per 64 new measurements or 30 s, plus the flush in
        stop(). A crash can lose the last window of measurements
        -- they are re-measured next start, which is the whole
        cost; nothing here is bookkeeping anyone relies on."""
        self._durations_dirty += 1
        if self._durations_dirty >= 64 or \
                time.monotonic() - self._durations_saved_at >= 30:
            self._save_chapter_durations()

    def _save_state_best_effort(self) -> None:
        """The queue's own bookkeeping, never its death: a disk
        that refuses the attempts count must not kill the one
        coordinator (whose leaving re-kicked it at once, a hot
        loop of threads); the in-memory clock still bounds it."""
        try:
            self._save_state(force=True)
        except OSError:
            pass

    def _flush_saves(self) -> None:
        dirty, self._dirty_saves = self._dirty_saves, set()
        if "peers" in dirty:
            with self._lock:
                _atomic_write_json(self.root / "peers.json", self.peers)
        if "catalogs" in dirty:
            with self._lock:
                _atomic_write_json(self.root / "catalogs.json",
                                   self.catalogs)
        if "state" in dirty:
            self._save_state(force=True)

    # -- the person's listening memory ----------------------------------

    def _listener_now(self) -> tuple[dict, dict, tuple[dict, dict]]:
        """Memory merged with the file, under the lock, plus the
        file as read. Single-instance is an aid, never a gate:
        two launches can share the data directory, and the second
        one's whole-file write used to erase the first one's
        places (reproduced). Re-reading first makes each write a
        merge; only writes in the same instant can still race."""
        places = {k: dict(v) for k, v in self._listener_places.items()}
        gone = dict(self._listener_gone)
        disk = _read_listener_memory(self.data_dir
                                     / "listener-memory.json")
        _merge_listener(places, gone, disk[0], disk[1])
        return *_capped_listener(places, gone), disk

    def listener_memory(self) -> dict:
        with self._memory_lock:
            places, gone, _disk = self._listener_now()
            self._listener_places, self._listener_gone = places, gone
            return {"places": {k: dict(v) for k, v in places.items()},
                    "gone": dict(gone)}

    def update_listener_memory(self, payload: object) -> dict:
        """One write from the interface, answered with the whole memory.

        Two shapes, never mixed. ``merge`` is a browser copy
        arriving (the migration, or a stale port): per work the
        newest word wins, a tombstone at or after a place beats
        it, a tie keeps what the app already holds -- so sending
        the same copy again changes nothing and writes no disk.
        ``set``/``delete`` are the person's current listening,
        delete last, a stale retry never outvoting a newer word.
        Everything is cleaned
        and capped first; the disk is written atomically, and
        only when something really changed.
        """
        # Strict shapes: {"set": "junk"} or merge beside set used
        # to answer 200 with the place silently dropped, and the
        # interface rightly believed it saved.
        shapes = [k for k in ("merge", "set", "delete")
                  if isinstance(payload, dict) and k in payload]
        if not shapes or ("merge" in shapes and len(shapes) > 1) \
                or any(not isinstance(payload[k], dict) for k in shapes) \
                or ("merge" in shapes and any(
                    k in payload["merge"]
                    and not isinstance(payload["merge"][k], dict)
                    for k in ("places", "gone"))):
            raise NetworkError("Pedido inválido.", code="invalid_request")
        with self._memory_lock:
            places, gone, disk = self._listener_now()
            if "merge" in payload:
                _merge_listener(
                    places, gone,
                    _clean_listener_places(payload["merge"].get("places")),
                    _clean_listener_gone(payload["merge"].get("gone")))
            else:
                # Current listening, but a retried flush from a tab
                # left behind is not current: a word older than the
                # one held loses, unless the held stamp is still in
                # the future (a corrected clock must not freeze a
                # work for a day). Same machine, same clock.
                moment = int(time.time() * 1000)
                for key, entry in _clean_listener_places(
                        payload.get("set")).items():
                    held = max(places.get(key, {}).get("at", -1),
                               gone.get(key, -1))
                    if entry["at"] < held <= moment:
                        continue
                    places[key] = entry
                    gone.pop(key, None)
                for key, stamp in _clean_listener_gone(
                        payload.get("delete")).items():
                    if stamp < places.get(key, {}).get("at", -1) <= moment:
                        continue
                    places.pop(key, None)
                    gone[key] = max(stamp, gone.get(key, stamp))
            places, gone = _capped_listener(places, gone)
            if (places, gone) != disk:
                try:
                    _atomic_write_json(
                        self.data_dir / "listener-memory.json",
                        {"places": places, "gone": gone})
                except OSError:
                    # Plain words, never a local path; memory is
                    # untouched, the interface keeps its copy and
                    # tries again.
                    raise NetworkError(
                        "Não consegui guardar onde você parou neste "
                        "aparelho agora; a cópia do navegador ficou "
                        "e o VOX tenta de novo.",
                        code="memory_write_failed") from None
            self._listener_places, self._listener_gone = places, gone
            return {"places": {k: dict(v) for k, v in places.items()},
                    "gone": dict(gone)}

    # -- snapshots --------------------------------------------------------
    # Sync mutates peers/catalogs/own under the lock on its own
    # thread while the interface and peer requests read them on
    # theirs. Iterating the live dicts raised "dictionary changed
    # size during iteration" mid-sync and dropped the connection.
    # Every reader takes a snapshot under the lock and works on
    # that, outside it; stored catalogs are replaced wholesale on
    # ingest and peer records are copied, so a snapshot cannot be
    # mutated under the reader.

    def _catalogs_snapshot(self) -> list[tuple[str, dict]]:
        with self._lock:
            return list(self.catalogs.items())

    def _peers_snapshot(self) -> list[dict]:
        with self._lock:
            return [dict(record) for record in self.peers.values()]

    def _ingest_budget(self):
        """Context manager: cap one round's ingest + batch its saves.

        A sync round or directory import runs inside this: new
        curators, catalog entries, catalog bytes, and announcements
        are budgeted, and peers/catalogs/state are written once at
        the end instead of after every single item (rewriting a
        multi-megabyte catalogs file per spam catalog was the UI
        freeze). Nested use keeps the outer budget.
        """
        service = self

        class _Budget:
            def __enter__(self):
                self.outer = service._round_budget
                if self.outer is None:
                    service._round_budget = {
                        "new_curators": 0, "entries": 0,
                        "bytes": 0, "announcements": 0}
                service._defer_saves += 1
                return service

            def __exit__(self, *exc):
                service._defer_saves -= 1
                if self.outer is None:
                    service._round_budget = None
                if service._defer_saves == 0:
                    service._flush_saves()
                return False

        return _Budget()

    # -- identity ---------------------------------------------------------

    def ensure_identity(self) -> dict:
        with self._lock:
            if self._identity:
                return self._identity
            stored = _read_json(self.root / "identity.json", None)
            if isinstance(stored, dict) and \
                    isinstance(stored.get("private_key"), str):
                try:
                    public = public_from_private(stored["private_key"])
                    self._identity = {
                        "private_key": stored["private_key"],
                        "public_key": public,
                    }
                    return self._identity
                except Exception:
                    pass
            private_hex, public_hex = generate_keypair()
            self._identity = {"private_key": private_hex,
                              "public_key": public_hex}
            path = self.root / "identity.json"
            _atomic_write_json(path, self._identity)
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
            return self._identity

    @property
    def public_key(self) -> str | None:
        stored = _read_json(self.root / "identity.json", None)
        if isinstance(stored, dict) and \
                isinstance(stored.get("public_key"), str):
            return stored["public_key"]
        return self._identity["public_key"] if self._identity else None

    def curator_name(self) -> str:
        chosen = self.config.get("shelf_name") or ""
        if chosen:
            return chosen
        key = self.public_key or ""
        return "Prateleira VOX " + (key[:8] if key else "local")

    def set_shelf_name(self, name: object) -> str:
        """Choose (or, empty, un-choose) this shelf's display name.

        A label, never an identity: the key does not move, follow
        and block stay keyed by it, and anyone may pick the same
        words -- the interface shows the key fragment where that
        choice is made. The name rides only the signed own catalog
        (announcements carry no name, so their format and every
        older peer stay untouched); the catalog cache key carries
        it, so the next catalog anyone fetches already says it,
        signed by the same key. Works with the network off and
        touches no network: choosing a name never switches
        anything on. A disk that refuses the save refuses the
        change whole, never half.
        """
        checked = _checked_shelf_name(name)
        with self._lock:
            before = self.config.get("shelf_name") or ""
            if checked == before:
                return checked
            self.config["shelf_name"] = checked
            try:
                self._save_config()
            except OSError:
                self.config["shelf_name"] = before
                raise NetworkError(
                    "Não consegui guardar o nome no disco (talvez "
                    "ele esteja cheio). O nome de antes continua "
                    "valendo; tente de novo.",
                    code="shelf_name_disk") from None
            self._my_catalog_cache = None
        return checked

    def sync_policy_dict(self) -> dict:
        """The current sync policy, normalized, as a fresh copy."""
        with self._lock:
            return _sanitized_sync_policy(self.config.get("sync_policy"))

    def set_sync_policy(self, value: object) -> dict:
        """Persist the selective sync policy for automatic downloads.

        Unknown keys in ``value`` are ignored (forward
        compatibility). The policy applies from the next automatic
        round onward; it never starts a sync by itself and never
        touches a download the person asked for by name. A disk
        that refuses the save refuses the change whole.
        """
        checked = _checked_sync_policy(value)
        with self._lock:
            before = self.config.get("sync_policy")
            before_copy = _sanitized_sync_policy(before)
            if checked == before_copy:
                return {"languages": list(checked["languages"]),
                        "max_work_bytes": checked["max_work_bytes"],
                        "max_total_bytes": checked["max_total_bytes"],
                        "order": checked["order"]}
            self.config["sync_policy"] = checked
            try:
                self._save_config()
            except OSError:
                self.config["sync_policy"] = before
                raise NetworkError(
                    "Não consegui guardar a política no disco "
                    "(talvez ele esteja cheio). A política de "
                    "antes continua valendo; tente de novo.",
                    code="sync_policy_disk") from None
        return {"languages": list(checked["languages"]),
                "max_work_bytes": checked["max_work_bytes"],
                "max_total_bytes": checked["max_total_bytes"],
                "order": checked["order"]}

    # -- own shelf ---------------------------------------------------------

    def _manifest_of(self, work_id: str) -> WorkManifest | None:
        # Every poll used to reread and revalidate every local
        # manifest (up to 1 MiB each once details are kept). The
        # content is immutable by hash, so the file's own signature
        # is a sound key: gone or changed on disk, gone from here.
        if not _HEX64.match(work_id or ""):
            return None
        try:
            info = (self.root / "node" / "manifests"
                    / f"{work_id}.json").stat()
            signature = (info.st_ino, info.st_size, info.st_mtime_ns,
                         info.st_ctime_ns)
        except OSError:
            self._manifest_cache.pop(work_id, None)
            return None
        cached = self._manifest_cache.get(work_id)
        if cached and cached[0] == signature:
            return cached[1]
        try:
            raw = self.store.get_manifest(work_id)
        except (ValueError, OSError):
            self._manifest_cache.pop(work_id, None)
            return None
        if raw is None:
            return None
        try:
            manifest = WorkManifest.from_dict(raw)
        except (ValueError, TypeError):
            return None
        if len(self._manifest_cache) >= 512:
            self._manifest_cache.clear()
        self._manifest_cache[work_id] = (signature, manifest)
        return manifest

    def work_complete(self, work_id: str) -> bool:
        manifest = self._manifest_of(work_id)
        if manifest is None:
            return False
        return all(self.store.has_chunk(chunk)
                   for chapter in manifest.chapters
                   for chunk in chapter.chunk_hashes)

    def my_catalog(self) -> SignedCatalog:
        identity = self.ensure_identity()
        with self._lock:
            own = sorted(self.own_work_ids)
        direct_blocked = self._direct_blocked_ids()
        cache_key = (identity["public_key"], tuple(own),
                     tuple(sorted(direct_blocked)),
                     self.curator_name())
        cached = self._my_catalog_cache
        if cached and cached[0] == cache_key and \
                time.monotonic() - cached[1] < 60:
            return cached[2]
        entries = []
        for work_id in own:
            if work_id in direct_blocked:
                continue  # a direct block is never announced
            manifest = self._manifest_of(work_id)
            if manifest is None:
                continue
            entries.append(CatalogEntry(
                work_id=work_id, title=manifest.title,
                author=manifest.author, language=manifest.language,
                license=manifest.license,
                total_size_bytes=manifest.total_size_bytes,
                chapter_count=len(manifest.chapters),
                manifest_hash=work_id))
        catalog = SignedCatalog(
            curator_name=self.curator_name(),
            public_key=identity["public_key"], entries=entries,
            issued_at=_iso_now())
        catalog.sign(identity["private_key"])
        self._my_catalog_cache = (cache_key, time.monotonic(), catalog)
        return catalog

    def my_addresses(self) -> list[str]:
        port = self.actual_node_port()
        addresses = local_addresses(port)
        if self._public_address:
            public = self._public_address.rsplit(":", 1)[0] + f":{port}"
            if public not in addresses:
                addresses.append(public)
        return addresses[:MAX_ADDRESSES]

    def actual_node_port(self) -> int:
        if self._server is not None:
            return int(self._server.server_address[1])
        return self.node_port

    def my_announcement(self, relay: str = "",
                        public_only: bool = True) -> dict:
        identity = self.ensure_identity()
        addresses = self.my_addresses()
        if public_only:
            # Announcements handed to peers, meeting points, or a
            # directory file travel far; the home-network address
            # stays home. Only same-network discovery passes
            # public_only=False, where the receiver is by definition
            # on that same network.
            addresses = [a for a in addresses if address_allowed(a)]
        return make_announcement(
            identity["private_key"], addresses, relay=relay,
            works=len(self.own_work_ids))

    @staticmethod
    def _audio_head_ok(head: bytes, total_size: int | None = None,
                       mp3_only: bool = False) -> bool:
        """True when the first bytes are a playable audio format.

        Detection is by content, never by file name: a text file
        renamed to .wav is refused here, visibly, instead of being
        catalogued and then failing silently in the player. The head
        is not the file: ``total_size`` is the real size the window
        came from, so an MP3 chain cut mid-frame by the window is
        judged as a window, strictly inside it -- never as a whole
        file that ends broken, which refused nearly every real MP3
        chapter. A window proves format sanity, never the tail;
        the hash proves the bytes, and a broken tail shows at play.
        Behind a skipped ID3v2 tag only MP3 may pass (``mp3_only``):
        the file is served as MP3, so a WAV or container hiding
        behind cover art would be catalogued into a player that
        cannot play it -- and a small tag never allowed it either.
        """
        from .audio_probe import probe_bytes
        # No shallow shortcuts: a bare ftyp or two ADTS sync bytes
        # used to catalogue junk, photos, and DRM as works that never
        # play. M4A must walk its boxes and AAC its frame chain in
        # the probe, exactly like every other format.
        try:
            found = probe_bytes(head, total_size=total_size).format
            return found == "mp3" if mp3_only else found != "unknown"
        except Exception:
            return False

    @staticmethod
    def _audio_window(read_at, total: int, limit: int):
        """``(window, total, audio_bytes, id3_tag)`` for a gate.

        An ID3v2 tag with embedded cover art routinely outgrows the
        whole window, so the window skips the tag instead of growing:
        when little or no audio shows behind it, the same bounded
        read starts where the audio does. ``read_at(offset, count)``
        is a file seek or a chunk slice; nothing here ever reads the
        tag itself into memory. A tag claiming the whole file leaves
        no audio and is refused by the gate; a malformed tag is left
        for the probe to refuse.
        """
        from .audio_probe import id3v2_length
        head = read_at(0, limit)
        tag = id3v2_length(head[:10]) if head[:3] == b"ID3" else None
        if not tag or tag < 0:
            return head, total, total, False
        if tag >= total:
            return b"", total, 0, True
        if tag + 4096 > len(head):
            return read_at(tag, limit), total - tag, total - tag, True
        return head, total, total - tag, True

    @classmethod
    def _file_audio_window(cls, path: Path, total: int, limit: int):
        with path.open("rb") as handle:
            def read_at(offset, count):
                handle.seek(offset)
                return handle.read(count)
            return cls._audio_window(read_at, total, limit)

    @staticmethod
    def _checked_transcript(data: bytes) -> bytes:
        """The WebVTT bytes a work may be born with, or a refusal a
        person can act on. A .vtt is kept byte for byte; a .srt --
        the file a person usually actually has -- is converted to
        WebVTT here, before any hash exists, so the manifest proves
        the converted transcript that is stored. The interface
        checks the common mistakes before sending anything; this is
        the gate that counts, and it runs before a single byte is
        stored, so a bad transcript never leaves a half-added work
        behind."""
        try:
            stored, _kind = checked_transcript(data)
        except WebVTTError as exc:
            words = {
                "empty": "A transcrição escolhida está vazia.",
                "too_large": "A transcrição é grande demais para um "
                             "capítulo (o limite é de 4 MB de texto, "
                             "dias de fala).",
                "not_utf8": "Não consegui ler a transcrição como "
                            "texto: aceito UTF-8 e o Windows-1252 "
                            "que os programas de legenda costumam "
                            "salvar, mas esse arquivo não é nenhum "
                            "dos dois (pode estar danificado, ou "
                            "nem ser texto). Salve o .vtt ou .srt "
                            "em UTF-8 e tente de novo.",
                "malformed": "Esse arquivo não é uma transcrição "
                             "válida: aceito WebVTT (.vtt, começando "
                             "com WEBVTT) ou SRT (.srt, com os tempos "
                             "de cada fala, o fim nunca antes do "
                             "começo). Um texto comum, sem tempos, "
                             "não serve aqui.",
                "no_cues": "A transcrição não tem nenhuma fala com "
                           "texto dentro dela.",
            }[exc.reason]
            code = {
                "empty": "transcript_empty",
                "too_large": "transcript_too_large",
                "not_utf8": "transcript_not_text",
                "malformed": "transcript_malformed",
                "no_cues": "transcript_no_cues",
            }[exc.reason]
            raise NetworkError(
                words + " Nada foi guardado: corrija a transcrição "
                "ou retire-a e tente de novo — o áudio escolhido "
                "continua o mesmo.", code=code) from None
        return stored

    def _ingest_audio_file(self, path: Path, *, title: str, author: str,
                           license_text: str, language: str,
                           duration: float | None,
                           created_at: str,
                           validate_audio: bool = False,
                           user_added: bool = False,
                           transcript: bytes | None = None,
                           split_long: bool = False,
                           split_outcome: dict | None = None,
                           _reservation: _DiskReservation | None = None):
        """Chunk an audio file into the store as an own work.

        Nothing is written until the manifest is known to be valid
        and the shelf disk cap is known to hold the result: the
        file is hashed first, so an invalid title or a full shelf
        refuses visibly instead of leaving orphan chunks behind or
        an own work the player can never materialize. For audio
        the user adds by hand the cap also reserves the playable
        copy ``add_audio`` writes right after, and unpinned
        downloads may be pruned to make room, exactly as a
        download would; automatic starter seeding never prunes
        anything and simply skips a track that does not fit.

        ``transcript`` is already-checked WebVTT, and only ever
        arrives at creation: whole, its hash and exact bytes; split
        into parts, each part's own cut and rebased words -- into the
        manifest and the chunk store, billed to the same disk cap,
        so the work is born
        provable and replicable exactly like one downloaded with a
        transcript. There is deliberately no way to attach one to
        an existing work -- that would change the work's identity
        under everyone already holding it; adding the audio again
        with the text is a new work, and the old one stays.
        """
        from .audio_probe import probe_bytes
        size = path.stat().st_size
        if size <= 0:
            raise NetworkError("O arquivo de áudio está vazio.",
                       code="audio_empty")
        # Probe only a window, past any cover-art tag: reading a
        # whole (up to 1 GiB) upload into memory just to learn its
        # format would freeze a cheap machine.
        head, head_total, audio_bytes, id3_tag = self._file_audio_window(
            path, size, 1024 * 1024)
        if validate_audio and not self._audio_head_ok(
                head, head_total, mp3_only=id3_tag):
            raise NetworkError(
                "Esse arquivo não parece um áudio válido (formatos "
                "aceitos: MP3, OGG, WAV, FLAC, M4A, AAC ou WebM). "
                "Confira "
                "se você escolheu o arquivo certo e tente de novo.",
                code="audio_not_audio")
        if duration is None or duration <= 0:
            try:
                info = probe_bytes(head, total_size=head_total)
                if id3_tag and info.format != "mp3":
                    raise ValueError("not MP3 behind its ID3 tag")
                duration = info.duration_seconds
                if not duration and not id3_tag \
                        and info.format in ("ogg", "m4a"):
                    # The clock the window missed: the Ogg final
                    # granule, the moov a recorder left at the end,
                    # read by offset -- exact, not an estimate.
                    from .audio_probe import duration_from_tail
                    with path.open("rb") as handle:
                        def read_at(offset, count):
                            handle.seek(offset)
                            return handle.read(count)
                        duration = duration_from_tail(read_at, size, head)
                if not duration and info.bitrate_kbps:
                    # The window measured the bitrate, so speech at
                    # 32 kbit/s is no longer born four times shorter
                    # than it plays. Still an estimate -- a VBR or
                    # Ogg window average, tag already excluded -- and
                    # the manifest has no "estimated" field to say so;
                    # playback uses the real file either way.
                    duration = audio_bytes * 8 \
                        / (info.bitrate_kbps * 1000)
            except Exception:
                duration = None
        if not duration or duration <= 0:
            # Only what the window cannot measure (an M4A whose
            # moov sits past it, a FLAC with no sample count):
            # display-only ~128 kbit/s.
            duration = max(1.0, size * 8 / 128000)
        # One long file may be born as parts instead (opt-in, only
        # what the person adds by hand -- never the starter shelf,
        # whose deterministic ids every install must keep).  A
        # transcript is cut with the parts and rebased to each
        # part's real clock (see split_transcript); only words that
        # cannot be cut safely keep the file whole, under the old
        # ``transcript_attached`` reason.  Any other doubt keeps the
        # file whole under its real reason, below.
        plan, reason, split_words = None, "whole_by_choice", None
        if split_long and user_added:
            from .audio_probe import split_long_plan
            try:
                with path.open("rb") as handle:
                    def read_at(offset, count):
                        handle.seek(offset)
                        return handle.read(count)
                    plan, reason = split_long_plan(
                        read_at, size,
                        min_seconds=SPLIT_MIN_SECONDS,
                        min_bytes=SPLIT_MIN_BYTES,
                        part_seconds=SPLIT_PART_SECONDS,
                        part_bytes=SPLIT_PART_BYTES,
                        tail_seconds=SPLIT_TAIL_SECONDS)
            except OSError:
                plan, reason = None, "unsafe"
            if plan and transcript is not None:
                from .transcript import split_transcript
                try:
                    split_words = split_transcript(
                        transcript,
                        [seconds for _seg, seconds in plan])
                except ValueError:
                    split_words = None
                if split_words is None:
                    plan, reason = None, "transcript_attached"
        word_parts = (split_words or [None] * len(plan)) if plan \
            else [transcript]
        if split_outcome is not None:
            # transcript_parts: chapters born carrying words (0
            # without a transcript, 1 whole with one), so the form
            # can say the words were cut too, never guess.
            split_outcome.update(
                requested=bool(split_long),
                parts=len(plan) if plan else 1, reason=reason,
                transcript_parts=sum(w is not None
                                     for w in word_parts))
        pieces = plan or [(((0, size),), float(duration))]
        # First pass hashes without writing: chunk identities,
        # their real sizes, and the manifest are all known before
        # a single byte lands in the store.
        chunk_sizes: dict[str, int] = {}
        hashed = []  # (hashes, bytes) per piece
        with path.open("rb") as handle:
            for segments, _seconds in pieces:
                hashes, piece_bytes = [], 0
                for chunk in _segment_chunks(handle, segments):
                    digest = hashlib.sha256(chunk).hexdigest()
                    hashes.append(digest)
                    chunk_sizes[digest] = len(chunk)
                    piece_bytes += len(chunk)
                expected = sum(len(x) if isinstance(x, bytes) else x[1]
                               for x in segments)
                if piece_bytes != expected or not hashes:
                    raise NetworkError(
                        "O arquivo mudou enquanto era lido; "
                        "tente de novo.", code="audio_changed_reading")
                hashed.append((hashes, piece_bytes))
        stored_size = sum(n for _h, n in hashed)
        lang = language.strip() or "pt-BR"
        if plan:
            # Parts, not the author's chapters: neutral ids and a
            # numbered title, starts counted in samples so they
            # touch without overlapping.  Ordinary chapters in the
            # current schema, so an old node downloads them in
            # order and plays part one while the rest arrives.
            chapters, start_at = [], 0.0
            for index, ((_seg, seconds), (hashes, nbytes), words) \
                    in enumerate(zip(pieces, hashed, word_parts), 1):
                suffix = f" — {index}/{len(pieces)}"
                chapters.append(Chapter(
                    id=f"parte-{index}",
                    title=title.strip()[:1024 - len(suffix)] + suffix,
                    start_seconds=start_at,
                    duration_seconds=float(seconds),
                    chunk_hashes=hashes, size_bytes=nbytes,
                    language=lang,
                    transcript_hash=hashlib.sha256(words).hexdigest()
                    if words is not None else None))
                start_at += float(seconds)
        else:
            chapters = [Chapter(
                id="capitulo-1", title=title.strip(), start_seconds=0,
                duration_seconds=float(duration),
                chunk_hashes=hashed[0][0],
                size_bytes=size, language=lang,
                transcript_hash=hashlib.sha256(transcript).hexdigest()
                if transcript is not None else None)]
        manifest = WorkManifest(
            title=title.strip(), author=author.strip(),
            language=lang, license=license_text.strip(),
            chapters=chapters, created_at=created_at)
        try:
            manifest.validate()
        except ValueError:
            raise NetworkError(
                "Os dados desse áudio não são válidos: título, autor "
                "ou licença longos demais ou com caracteres que não "
                "dá para guardar. Encurte e tente de novo.",
                code="manifest_fields_invalid")
        work_id = manifest.work_id
        # Real new bytes only: chunks already held (the same audio
        # added again, a shared chapter) cost nothing.
        needed = sum(length for digest, length in chunk_sizes.items()
                     if not self.store.has_chunk(digest))
        # Every part's words billed to the same cap, once per hash:
        # two parts whose words render alike are one chunk, and a
        # transcript that is also an audio chunk was counted above.
        transcript_chunks = {
            hashlib.sha256(words).hexdigest(): words
            for words in word_parts if words is not None}
        transcript_existed = {digest for digest in transcript_chunks
                              if self.store.has_chunk(digest)}
        for digest, words in transcript_chunks.items():
            if digest in chunk_sizes:
                continue
            try:
                held = (self.root / "node" / "chunks"
                        / digest).stat().st_size
            except OSError:
                held = 0
            needed += max(0, len(words) - held)
        manifest_bytes = len(canonical_json(manifest.to_dict()))
        try:
            manifest_held = (self.root / "node" / "manifests"
                             / f"{work_id}.json").stat().st_size
        except OSError:
            manifest_held = 0
        if self._manifest_of(work_id) is None:
            needed += max(0, manifest_bytes - manifest_held)
        if user_added:
            # Reserve the playable copy too, minus the chapter
            # files the rebuild replaces (a re-add, or a stale
            # copy): exactly the net room materialization can
            # still need, so the reservation handed to it holds.
            held = 0
            for index in range(len(pieces)):
                for ext in self._AUDIO_EXTENSIONS:
                    try:
                        held += (self.audio_dir / work_id
                                 / f"{index}{ext}").stat().st_size
                    except OSError:
                        pass
            needed += max(0, stored_size - held)
            self._prune_unpinned(needed=needed - (
                _reservation.remaining if _reservation else 0))
        # One shared account, claimed before a byte is written: a
        # download or another add in flight already holds its room
        # here, so this add can never pass a measurement that only
        # holds one of them. The caller releases what is left --
        # for an add by hand that includes the playable copy's room,
        # held across materialization instead of re-measured.
        # A room already held counts toward the total: the upload
        # temporary's bytes are the playable copy's room once the
        # temporary is gone, so the shelf never has to hold the
        # audio three times at once to accept it.
        reservation = _reservation
        if reservation is None:
            reservation = self._reserve_disk(needed)
        elif not self._extend_disk(reservation, needed):
            reservation = None
        if reservation is None:
            raise NetworkError(
                "Não há espaço reservado para este áudio na "
                "prateleira da rede (o limite é de 2 GB, contando "
                "os blocos e a cópia que toca). Nada foi guardado. "
                "Remova obras baixadas que você não quer guardar e "
                "tente de novo.", code="add_no_space")
        written: list[str] = []
        try:
            with path.open("rb") as handle:
                stream = (chunk for segments, _s in pieces
                          for chunk in _segment_chunks(handle, segments))
                for digest in (h for hashes, _n in hashed
                               for h in hashes):
                    chunk = next(stream, b"")
                    if hashlib.sha256(chunk).hexdigest() != digest:
                        raise NetworkError(
                            "O arquivo mudou enquanto era guardado; "
                            "nada foi guardado. Tente de novo.",
                            code="audio_changed_storing")
                    if digest not in written and \
                            not self.store.has_chunk(digest):
                        with reservation.landing(len(chunk)):
                            self.store.put_chunk(digest, chunk)
                        written.append(digest)
            for digest, words in transcript_chunks.items():
                # Always the exact bytes in hand, never trust in a
                # file that merely sits under the hash: a corrupted
                # held copy is healed, a good one rewritten alike.
                try:
                    held = (self.root / "node" / "chunks"
                            / digest).stat().st_size
                except OSError:
                    held = 0
                with reservation.landing(len(words) - held):
                    self.store.put_chunk(digest, words)
                if digest not in transcript_existed and \
                        digest not in written:
                    written.append(digest)
            with reservation.landing(manifest_bytes - manifest_held):
                self.store.put_manifest(work_id, manifest.to_dict())
        except BaseException:
            # A failed add leaves no partial material behind;
            # chunks another work references are spared.
            self._cleanup_fetched(work_id, written)
            reservation.release()
            raise
        with self._lock:
            self.own_work_ids.add(work_id)
            self.first_seen.setdefault(work_id, _now())
            self._save_own()
            self._save_state()
        return work_id, reservation

    def add_audio(self, path, *, title: str, author: str,
                  license_text: str, language: str = "pt-BR",
                  transcript: bytes | None = None,
                  split_long: bool = False,
                  split_outcome: dict | None = None) -> str:
        """Add the user's own audio to their shelf (announced when
        the network is on; stored locally either way).

        ``transcript`` is optional WebVTT or SRT bytes for the work
        created here (cut with its parts when it splits), checked
        before the audio is even
        hashed: a bad transcript refuses plainly and stores
        nothing, and an SRT is converted to WebVTT before the hash
        exists. The hash then proves the stored WebVTT bytes
        forever -- never that the text matches the audio, which
        only the person adding both knows.
        """
        work_id, reservation = self._add_audio_ingest(
            path, title=title, author=author,
            license_text=license_text, language=language,
            transcript=transcript, split_long=split_long,
            split_outcome=split_outcome)
        with reservation:
            self.materialize(work_id, _reservation=reservation)
        return work_id

    def _add_audio_ingest(self, path, *, title: str, author: str,
                          license_text: str, language: str = "pt-BR",
                          transcript: bytes | None = None,
                          split_long: bool = False,
                          split_outcome: dict | None = None,
                          _reservation: _DiskReservation | None = None):
        """Store an added work, holding its playable copy's room.

        Split from materialization so the upload route can delete
        its temporary -- itself counted against the cap -- before
        the playable copy is written, instead of the shelf having
        to hold the audio three times at once. The reservation
        returned still holds that copy's room; the caller releases
        it after materializing, whatever happens.
        """
        if not title.strip() or not author.strip() or \
                not license_text.strip():
            raise NetworkError(
                "Preencha título, autor e licença do áudio.",
                code="missing_fields")
        if transcript is not None:
            transcript = self._checked_transcript(transcript)
        work_id, reservation = self._ingest_audio_file(
            Path(path), title=title, author=author,
            license_text=license_text, language=language,
            duration=None, created_at=_iso_now(),
            validate_audio=True, user_added=True,
            transcript=transcript, split_long=split_long,
            split_outcome=split_outcome, _reservation=_reservation)
        # The user adding it by hand outranks an earlier removal.
        self._clear_removed(work_id)
        return work_id, reservation

    def _clear_removed(self, work_id: str) -> None:
        with self._lock:
            if work_id in self.removed_works:
                self.removed_works.discard(work_id)
                self._save_state()

    def seed_starter_shelf(self) -> int:
        """Seed the bundled starter shelf as own works (idempotent).

        Deterministic manifests (no creation date) mean every install
        announces the same starter work ids, so the mesh deduplicates
        them instead of flooding catalogs with copies.

        Two things this must never do again, both once real: bring
        back a starter work the user removed (this runs at every
        connect, so removal lasted exactly until the next start),
        and re-read and re-hash every bundled track on every start
        (seconds of disk work on a cheap machine for a shelf that
        had not changed). A track is fingerprinted from the shelf
        file alone -- its declared audio hash plus the metadata the
        manifest is built from -- and a fingerprint already seeded
        (still held, or removed on purpose) is skipped without
        opening the audio at all. Only a track with no declared
        hash, or one whose copy vanished without a removal on
        record, is read again; the bundled shelf declares a hash
        for every track.
        """
        if self.app_root is None:
            return 0
        shelf_path = self.app_root / "site" / "shelf.json"
        try:
            shelf = _loads(shelf_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return 0
        seeded = 0
        learned = False
        for track in shelf if isinstance(shelf, list) else []:
            try:
                if not isinstance(track, dict):
                    continue
                title = track.get("title_pt") or track.get("title_en") \
                    or track["id"]
                author = track.get("composer") or "Autor desconhecido"
                license_text = track.get("license") \
                    or "Domínio público"
                duration = float(track.get("duration_seconds") or 0)

                def fingerprint(audio_hash: str) -> str:
                    return hashlib.sha256(canonical_json({
                        "sha256": audio_hash, "title": title,
                        "author": author, "license": license_text,
                        "duration": duration})).hexdigest()

                def settled(key: str) -> bool:
                    with self._lock:
                        known = self.seeded_starter.get(key)
                        if known is None:
                            return False
                        if known in self.removed_works:
                            return True
                        return known in self.own_work_ids and \
                            self._manifest_of(known) is not None

                declared = track.get("sha256")
                key = None
                if isinstance(declared, str) and _HEX64.match(declared):
                    key = fingerprint(declared)
                    if settled(key):
                        continue
                audio = self.app_root / "site" / track["file"]
                if not audio.is_file():
                    continue
                hasher = hashlib.sha256()
                with audio.open("rb") as handle:
                    while True:
                        piece = handle.read(262144)
                        if not piece:
                            break
                        hasher.update(piece)
                data_hash = hasher.hexdigest()
                if declared and data_hash != declared:
                    continue
                if key is None:
                    key = fingerprint(data_hash)
                    if settled(key):
                        continue
                with self._lock:
                    before = len(self.own_work_ids)
                work_id, reservation = self._ingest_audio_file(
                    audio, title=title, author=author,
                    license_text=license_text, language="pt-BR",
                    duration=duration, created_at="")
                reservation.release()
                with self._lock:
                    self.seeded_starter[key] = work_id
                    learned = True
                    removed = work_id in self.removed_works
                if removed:
                    # Removed before any fingerprint was on record
                    # (seeded by an older version, removed, then
                    # this): the work id is only known after hashing
                    # the chunks, so undo the ingest instead of
                    # resurrecting what the user threw away. The
                    # fingerprint above makes the next start skip
                    # the track without reading it.
                    self.remove_work(work_id)
                    continue
                with self._lock:
                    if len(self.own_work_ids) > before:
                        seeded += 1
            except Exception:
                continue
        if learned:
            self._save_state()
        return seeded

    # -- policy: trust, block, pin ---------------------------------------

    def curator_trust(self, public_key: str) -> str:
        if public_key and public_key == self.public_key:
            return "own"
        if public_key in self.config["blocked_curators"]:
            return "blocked"
        if public_key in self.config["followed"]:
            return "followed"
        return "new"

    def _direct_blocked_ids(self) -> set[str]:
        """Works the user blocked by name ("Bloquear obra").

        A direct block wins always -- over any curator catalog,
        followed or not, and over a downloaded copy: the work
        leaves the list, is not served, is not announced onward,
        and downloading it is refused. Nothing rescues it.
        """
        return {w for w in self.config.get("blocked_works") or []
                if isinstance(w, str)} | set(self.content_denylist.all_ids())

    def _blocked_work_ids(self) -> set[str]:
        """Works that must stay hidden and unserved: works the user
        blocked directly plus works of blocked curators (remembered
        after their catalog is dropped, so an already-downloaded
        work does not stay visible/served after blocking). Only the
        curator-derived part spares the user's own works."""
        blocked = self._direct_blocked_ids()
        curator_blocked: set[str] = set()
        for public_key in self.config.get("blocked_curators") or []:
            works = (self.config.get("blocked_curator_works")
                     or {}).get(public_key) or []
            curator_blocked.update(
                w for w in works if isinstance(w, str))
        with self._lock:
            own = set(self.own_work_ids)
        return blocked | (curator_blocked - own)

    def set_curator_trust(self, public_key: str, action: str) -> None:
        if not _HEX64.match(public_key or ""):
            raise NetworkError("Curador inválido.", code="curator_invalid")
        with self._lock:
            followed = set(self.config["followed"])
            blocked = set(self.config["blocked_curators"])
            blocked_works = dict(
                self.config.get("blocked_curator_works") or {})
            if action == "seguir":
                followed.add(public_key)
                blocked.discard(public_key)
                blocked_works.pop(public_key, None)
            elif action == "bloquear":
                blocked.add(public_key)
                followed.discard(public_key)
                # Remember this curator's works before dropping the
                # catalog: downloaded copies must be hidden and stop
                # being served, not just disappear from the catalog.
                known = set(blocked_works.get(public_key) or [])
                catalog = self.catalogs.get(public_key) or {}
                for entry in catalog.get("entries") or []:
                    if isinstance(entry, dict) and \
                            isinstance(entry.get("work_id"), str):
                        known.add(entry["work_id"])
                blocked_works[public_key] = sorted(known)
                parsed = self._catalog_parsed(public_key, catalog) \
                    if catalog else None
                if parsed is not None:
                    self.config["blocked_curator_names"][public_key] = \
                        parsed.curator_name[:200]
                self.catalogs.pop(public_key, None)
                self._catalog_cache.pop(public_key, None)
                # Like blocking a work by name: a download of one
                # of these works in flight stops cooperatively
                # instead of finishing what was just refused.
                for work_id in known:
                    signal = self._download_cancel.get(work_id)
                    if signal is not None:
                        signal.set()
                self._save_catalogs()
            elif action == "desbloquear":
                blocked.discard(public_key)
                followed.discard(public_key)
                blocked_works.pop(public_key, None)
                self.config["blocked_curator_names"].pop(public_key, None)
            else:
                raise NetworkError("Ação desconhecida.", code="action_unknown")
            self.config["followed"] = sorted(followed)
            self.config["blocked_curators"] = sorted(blocked)
            self.config["blocked_curator_works"] = blocked_works
            self._blocked_chunk_cache = None
            self._save_config()

    def set_pinned(self, work_id: str, pinned: bool) -> None:
        with self._lock:
            pins = set(self.config["pinned"])
            if pinned:
                pins.add(work_id)
            else:
                pins.discard(work_id)
            self.config["pinned"] = sorted(pins)
            self._save_config()

    def block_work(self, work_id: str) -> None:
        if not _HEX64.match(work_id or ""):
            raise NetworkError("Obra inválida.", code="work_invalid")
        with self._lock:
            blocked = set(self.config["blocked_works"])
            blocked.add(work_id)
            self.config["blocked_works"] = sorted(blocked)
            self._blocked_chunk_cache = None
            # Blocking outranks an earlier ask: the intent leaves
            # with the block, and a download in flight is asked to
            # stop cooperatively instead of finishing a work the
            # person just refused.
            self._download_intents.pop(work_id, None)
            signal = self._download_cancel.get(work_id)
            if signal is not None:
                signal.set()
            self._save_config()
            self._save_state(force=True)

    def unblock_work(self, work_id: str) -> None:
        """The way back: a blocked work returns to the catalog."""
        if not _HEX64.match(work_id or ""):
            raise NetworkError("Obra inválida.", code="work_invalid")
        with self._lock:
            blocked = set(self.config["blocked_works"])
            blocked.discard(work_id)
            self.config["blocked_works"] = sorted(blocked)
            self._blocked_chunk_cache = None
            self._save_config()

    def ban_content(self, work_id: str, reason: str = "illegal",
                    note: str = "") -> dict:
        """Ban ``work_id`` locally (fail-closed) and purge local audio/manifest."""
        added = self.content_denylist.deny(work_id, reason=reason, note=note)
        self.block_work(work_id)
        purged_audio = False
        audio_path = self.audio_dir / work_id
        if audio_path.exists():
            shutil.rmtree(audio_path, ignore_errors=True)
            purged_audio = True
        manifest_path = self.store.root / "manifests" / f"{work_id}.json"
        purged_manifest = False
        if manifest_path.exists():
            try:
                manifest_path.unlink()
                purged_manifest = True
            except OSError:
                pass
        return {
            "work_id": work_id,
            "reason": reason,
            "newly_banned": added,
            "purged_audio": purged_audio,
            "purged_manifest": purged_manifest,
        }

    def set_content_filter(self, content_filter: ContentFilter) -> None:
        self.content_filter = content_filter
        content_filter.save(self.root)

    def set_admission_policy(self, policy: AdmissionPolicy) -> None:
        self.admission_ledger.policy = policy

    def _blocked_works_view(self) -> list[dict]:
        """Blocked works with the best name still known locally."""
        view = []
        catalogs = [raw for _key, raw in self._catalogs_snapshot()]
        for work_id in list(self.config["blocked_works"]):
            if not isinstance(work_id, str):
                continue
            title = author = ""
            manifest = self._manifest_of(work_id)
            if manifest:
                title, author = manifest.title, manifest.author
            else:
                for raw in catalogs:
                    for entry in raw.get("entries") or []:
                        if isinstance(entry, dict) and \
                                entry.get("work_id") == work_id:
                            title = str(entry.get("title") or "")[:300]
                            author = str(entry.get("author") or "")[:300]
                            break
                    if title:
                        break
            view.append({"work_id": work_id,
                         "title": title or f"Obra {work_id[:12]}…",
                         "author": author})
        return view

    def remove_work(self, work_id: str, *,
                    _tombstone: bool = True,
                    _unless_protected: bool = False) -> bool:
        """Remove a local work and garbage-collect unshared chunks.

        A removal the user asked for is remembered, so automatic
        paths (starter seeding at every connect, followed-curator
        auto-download) never bring the work back. Automatic
        eviction to make disk room passes ``_tombstone=False``:
        pruning is housekeeping, not a decision about the work.

        Removal and materialization of the same work take the same
        per-work lock, so deleting a work while a chapter is being
        rebuilt for the player waits for the rebuild instead of
        unlinking its temporary file under it (a crashed request)
        or letting the rebuild recreate the folder afterwards
        (the removed audio quietly back on disk). The user's
        decision is persisted before any byte is deleted, and the
        deletion itself is best-effort per file: a stray folder or
        a locked file in the audio directory used to abort the
        removal half-way, manifest gone but the tombstone never
        saved, so the work returned as own on the next start.
        Leftover unreferenced bytes, if any, are collected by the
        next removal's sweep.
        """
        if not _HEX64.match(work_id or ""):
            raise NetworkError("Obra inválida.", code="work_invalid")
        with self._materialize_lock(work_id), self._lock:
            if _unless_protected and (
                    work_id == self._playing_work
                    or work_id in self.config["pinned"]
                    or work_id in self.own_work_ids
                    or work_id in self._download_intents
                    or work_id in self._downloading):
                # Eviction re-asked under the locks: a tap to play,
                # pin or download that landed after the plan wins
                # over the plan. A removal the person asked for by
                # name never comes through this door.
                return False
            self.own_work_ids.discard(work_id)
            self.bundle_works.discard(work_id)
            # Removal is the person's last word on the work; an
            # eviction never reaches here for an asked-for work
            # (protected above), so this only ever ends an ask
            # the person themselves withdrew.
            self._download_intents.pop(work_id, None)
            signal = self._download_cancel.get(work_id)
            if signal is not None:
                # A download in flight (an eviction never reaches
                # one: busy is protected above) stops instead of
                # pinning back what the person just removed.
                signal.set()
            self.downloaded_at.pop(work_id, None)
            if _tombstone:
                self.removed_works.add(work_id)
            pins = set(self.config["pinned"])
            pins.discard(work_id)
            self.config["pinned"] = sorted(pins)
            self._save_own()
            self._save_config()
            self._save_state(force=_tombstone)
            manifest_path = self.root / "node" / "manifests" / \
                f"{work_id}.json"
            try:
                manifest_path.unlink(missing_ok=True)
            except OSError:
                pass
            shutil.rmtree(self.audio_dir / work_id, ignore_errors=True)
            for key in [k for k in self._verified_audio
                        if k[0] == work_id]:
                self._verified_audio.pop(key, None)
            referenced: set[str] = set()
            for other_id in self.store.manifest_ids():
                manifest = self._manifest_of(other_id)
                if manifest:
                    for chapter in manifest.chapters:
                        referenced.update(chapter.chunk_hashes)
                        if chapter.transcript_hash:
                            referenced.add(chapter.transcript_hash)
            for chunk in self.store.chunk_hashes():
                if chunk not in referenced:
                    try:
                        (self.root / "node" / "chunks"
                         / chunk).unlink(missing_ok=True)
                    except OSError:
                        pass
            self._blocked_chunk_cache = None
            self._disk_forget_cache()
            return True

    # -- device-to-device bundles (a door in the installed app) --------
    # The format and its verification live in bundle.py; this is only
    # the shelf side. Neither direction touches the network switch,
    # announces anything, or carries this node's identity: an exported
    # bundle holds no catalog, key or shelf name, and a catalog riding
    # an imported one is verified by bundle.py and then left out --
    # only the work the person chose enters, pinned like a download
    # they asked for, never as their own curation.

    @staticmethod
    def _bundle_error(code: str) -> NetworkError:
        words = {
            "bundle_invalid":
                "Esse arquivo não passou na conferência de pacote do "
                "VOX: ele pode estar danificado, adulterado, "
                "incompleto ou nem ser um pacote do VOX. Nada foi "
                "guardado.",
            "bundle_too_large":
                "Grande demais para um pacote: um pacote do VOX leva "
                "até cerca de 512 MB por obra. Nada foi mudado.",
            "bundle_blocked":
                "Esta obra está bloqueada por você neste aparelho. "
                "Desbloqueie primeiro, se quiser mesmo ficar com ela.",
            "bundle_no_space":
                "Não há espaço reservado para esta obra na "
                "prateleira da rede (o limite é de 2 GB, contando os "
                "blocos e a cópia que toca). Nada foi guardado. "
                "Remova obras baixadas que você não quer guardar e "
                "tente de novo.",
            "bundle_not_audio":
                "O áudio dentro do pacote não parece um áudio "
                "válido, então nada foi guardado.",
            "bundle_incomplete":
                "Não deu para fazer o pacote desta obra: ela não "
                "está completa e verificada neste aparelho (falta "
                "áudio, ou algo não conferiu), ou não "
                "cabe no formato de pacote. Nenhum arquivo foi "
                "criado.",
            "bundle_unknown": "Obra desconhecida neste aparelho.",
            "bundle_busy":
                "Esta obra está baixando agora. Aguarde terminar e "
                "tente de novo.",
            "bundle_changed":
                "A prateleira mudou desde a prévia (ou o arquivo não "
                "é o mesmo), então nada foi guardado nem removido. "
                "Escolha o pacote de novo para ver uma prévia nova "
                "antes de importar.",
            "bundle_disk":
                "Não consegui guardar isso neste aparelho. Confira "
                "se há espaço livre no disco e tente de novo.",
            "bundle_needs_preview":
                "Esta obra só cabe se obras que você não fixou "
                "saírem, e o VOX não remove nada sem você ver os "
                "nomes antes. Nada foi guardado nem removido. "
                "Recarregue a página (ou atualize o aplicativo), "
                "escolha o pacote de novo e decida na prévia.",
        }
        return NetworkError(words[code], code=code)

    def export_bundle(self, work_id: str):
        """One complete local work as a verified bundle file.

        Returns ``(temporary path, download name, missing
        transcripts)``; the caller sends it and deletes it. Every
        chunk is re-hashed on read, so incomplete or corrupted audio
        refuses here. A declared transcript not held is counted, not
        a refusal: the importer already says the lack aloud, and
        refusing broke the hand-to-hand chain at the second hop.
        """
        from .bundle import export_bundle as write_bundle
        if not _HEX64.match(work_id or ""):
            raise self._bundle_error("bundle_unknown")
        if work_id in self._serving_blocked_ids():
            raise self._bundle_error("bundle_blocked")
        if work_id in self._downloading:
            raise self._bundle_error("bundle_busy")
        manifest = self._manifest_of(work_id)
        if manifest is None:
            raise self._bundle_error("bundle_unknown")
        if manifest.total_size_bytes > MAX_BUNDLE_TOTAL_BYTES:
            raise self._bundle_error("bundle_too_large")
        chunks: dict[str, bytes] = {}
        transcripts: dict[str, str] = {}
        missing = 0
        try:
            for chapter in manifest.chapters:
                for chunk_hash in chapter.chunk_hashes:
                    if chunk_hash not in chunks:
                        data = self.store.get_chunk(chunk_hash)
                        if data is None:
                            raise self._bundle_error("bundle_incomplete")
                        chunks[chunk_hash] = data
                if chapter.transcript_hash:
                    words = self.store.get_chunk(chapter.transcript_hash)
                    if words is None:
                        missing += 1  # optional; counted aloud
                    else:
                        transcripts[chapter.id] = words.decode("utf-8")
        except (ValueError, OSError, UnicodeDecodeError):
            raise self._bundle_error("bundle_incomplete") from None
        tmp = self.root / f".bundle-{secrets.token_hex(6)}.zip"
        try:
            write_bundle(tmp, manifest.to_dict(), chunks,
                         transcripts=transcripts or None)
        except ValueError as exc:
            tmp.unlink(missing_ok=True)
            raise self._bundle_error(
                "bundle_too_large" if "exceeds the cap" in str(exc)
                else "bundle_incomplete") from None
        except OSError:
            tmp.unlink(missing_ok=True)
            raise self._bundle_error("bundle_disk") from None
        # A name a person recognises, from hostile words made safe:
        # accents folded, only plain letters, digits and dashes, our
        # own prefix (never a reserved system name), the work's code.
        slug = re.sub(r"[^A-Za-z0-9]+", "-", unicodedata.normalize(
            "NFKD", manifest.title).encode("ascii", "ignore")
            .decode()).strip("-")[:60].strip("-") or "obra"
        return tmp, f"vox-{slug}-{work_id[:8]}.zip", missing

    def _register_imported(self, work_id: str) -> None:
        self._clear_removed(work_id)  # asking by hand outranks removal
        with self._lock:
            if work_id not in self.own_work_ids:
                self.downloaded_at[work_id] = _now()
                self.bundle_works.add(work_id)
                pins = set(self.config["pinned"]); pins.add(work_id)
                self.config["pinned"] = sorted(pins)
            self.first_seen.setdefault(work_id, _now())
            self._save_config(); self._save_state()

    @classmethod
    def _bundle_read(cls, read, path):
        try:
            return read(path)
        except ValueError as exc:
            raise cls._bundle_error(
                "bundle_too_large"
                if "exceeds the cap" in str(exc)
                or "larger than" in str(exc)
                or "implausibly large" in str(exc)
                else "bundle_invalid") from None
        except OSError:
            raise cls._bundle_error("bundle_disk") from None

    def _bundle_room(self, manifest, sizes: dict) -> tuple:
        """Shelf bytes this work still needs: chunks and transcripts
        not held, the manifest, and the playable copy not yet here.
        One measure for the preview and the import, so the number a
        person consented to is the number the import asks for."""
        def held(path_) -> int:
            try:
                return path_.stat().st_size
            except OSError:
                return 0

        deltas = {h: n - held(self.root / "node" / "chunks" / h)
                  for h, n in sizes.items()}
        # The identity once: work_id rehashes the whole manifest,
        # so reading it per chapter and extension made a 180-part
        # book quadratic -- minutes before a preview said a word.
        work_id = manifest.work_id
        manifest_delta = len(canonical_json(manifest.to_dict())) - held(
            self.root / "node" / "manifests"
            / f"{work_id}.json")
        copy_held = sum(
            held(self.audio_dir / work_id / f"{i}{ext}")
            for i in range(len(manifest.chapters))
            for ext in self._AUDIO_EXTENSIONS)
        needed = sum(max(0, d) for d in deltas.values()) \
            + max(0, manifest_delta) \
            + max(0, manifest.total_size_bytes - copy_held)
        return needed, deltas, manifest_delta

    def preview_bundle_file(self, path, file_sha256: str) -> dict:
        """Say what importing this bundle would do, storing nothing.

        Structure, caps, manifest, signature and size truth are
        proven from headers (bundle.py); chunk hashes and real audio
        are not -- the import still proves those before shelving, and
        the interface says so. The eviction plan is the import's own
        simulation, and the token returned binds this exact file
        (by sha256) to exactly the works named here: an import
        carrying it evicts a subset of those, or refuses and asks
        for a fresh preview. No prune, no reservation, no write.
        """
        from .bundle import bundle_preview
        info = self._bundle_read(bundle_preview, path)
        manifest = WorkManifest.from_dict(info["manifest"])
        work_id = manifest.work_id
        if work_id in self._serving_blocked_ids():
            raise self._bundle_error("bundle_blocked")
        if work_id in self._downloading:
            raise self._bundle_error("bundle_busy")
        if len(canonical_json(manifest.to_dict())) > MAX_MANIFEST_BYTES:
            raise self._bundle_error("bundle_invalid")
        sizes = dict(info["chunk_sizes"])
        carried = 0
        for chapter in manifest.chapters:
            if chapter.id in info["transcript_sizes"]:
                sizes[chapter.transcript_hash] = \
                    info["transcript_sizes"][chapter.id]
                carried += 1
        missing = sum(
            1 for c in manifest.chapters if c.transcript_hash
            and c.transcript_hash not in sizes
            and not self._transcript_verified(c.transcript_hash))
        existed = self._manifest_of(work_id) is not None
        held = {}
        for chunk_hash, size in sizes.items():
            try:
                held[chunk_hash] = (self.root / "node" / "chunks"
                                    / chunk_hash).stat().st_size
            except OSError:
                held[chunk_hash] = 0
        # Sizes alone called a same-size corrupted copy "already
        # complete", and its consent (no evictions) could then
        # refuse forever on a full shelf; the duplicate claim is
        # re-hashed, like the import's own. Only this branch pays.
        whole = existed and all(held[h] == n for h, n in sizes.items())
        if whole:
            try:
                whole = all(self.store.get_chunk(h) is not None
                            for h in sizes)
            except (ValueError, OSError):
                whole = False
        state = "already" if whole else (
            "partial" if existed or any(held.values()) else "new")
        if whole:
            needed, ids, fits = 0, [], True
        else:
            needed = self._bundle_room(manifest, sizes)[0]
            ids, fits, needed = self._plan_unpinned(
                needed, keep=work_id, incoming=held)
        evictions = []
        for other in ids:
            other_manifest = self._manifest_of(other)
            evictions.append({
                "work_id": other,
                "title": other_manifest.title if other_manifest else "",
                "author": other_manifest.author if other_manifest else ""})
        token = ""
        if fits:
            now = time.monotonic()
            with self._lock:
                self._bundle_previews = {
                    t: v for t, v in self._bundle_previews.items()
                    if v[0] > now}
                while len(self._bundle_previews) >= 8:
                    self._bundle_previews.pop(
                        next(iter(self._bundle_previews)))
                token = secrets.token_hex(16)
                self._bundle_previews[token] = (
                    now + 1800, file_sha256, work_id, tuple(ids))
        return {"token": token, "work_id": work_id,
                "title": manifest.title, "author": manifest.author,
                "chapters": len(manifest.chapters),
                "total_size_bytes": manifest.total_size_bytes,
                "file_bytes": info["bytes"], "needed_bytes": needed,
                "transcripts": carried, "missing_transcripts": missing,
                "state": state, "fits": fits, "evictions": evictions}

    def import_bundle_file(self, path, *,
                           _reservation: _DiskReservation | None = None,
                           _preview: tuple | None = None,
                           _refuse_eviction: bool = False
                           ) -> dict:
        """Verify a received bundle whole, then shelve its work.

        Nothing is written until bundle.py has proven hashes,
        manifest, transcripts and any signed catalog, the audio
        heads read as real audio (the download gate), and the shelf
        cap holds the chunks plus the playable copy. A work already
        here complete and verified is said so, not rewritten; a
        partial or corrupted one is completed from the bundle. A
        declared transcript the bundle does not carry is counted
        and told, never silently dropped. ``_reservation`` is the
        upload route's temporary and its room: the file goes once
        verified in memory, its room becoming the work's.
        """
        from .bundle import import_bundle as read_bundle
        consent = None
        if _preview is not None:
            # The token is spent whatever happens: a refusal asks for
            # a fresh preview, never a replay against a moved shelf.
            token, file_sha256 = _preview
            with self._lock:
                consent = self._bundle_previews.pop(token, None)
            if consent is None or consent[0] <= time.monotonic() \
                    or consent[1] != file_sha256:
                raise self._bundle_error("bundle_changed")
        result = self._bundle_read(read_bundle, path)
        if _reservation is not None:
            Path(path).unlink(missing_ok=True)
        manifest = WorkManifest.from_dict(result["manifest"])
        work_id = manifest.work_id
        if consent is not None and consent[2] != work_id:
            raise self._bundle_error("bundle_changed")
        if work_id in self._serving_blocked_ids():
            raise self._bundle_error("bundle_blocked")
        if work_id in self._downloading:
            raise self._bundle_error("bundle_busy")
        manifest_raw = canonical_json(manifest.to_dict())
        if len(manifest_raw) > MAX_MANIFEST_BYTES:
            raise self._bundle_error("bundle_invalid")
        chunks = dict(result["chunks"])
        words = {c.transcript_hash: result["transcripts"][c.id].encode()
                 for c in manifest.chapters
                 if c.id in result["transcripts"]}
        for chapter in manifest.chapters:
            parts = [chunks[h] for h in chapter.chunk_hashes]

            def read_at(offset, count, parts=parts):
                out, pos = bytearray(), 0
                for part in parts:
                    if pos + len(part) > offset and len(out) < count:
                        start = max(0, offset - pos)
                        out += part[start:start + count - len(out)]
                    pos += len(part)
                return bytes(out)

            # The ingest window, not the download's smaller one: a
            # work this app accepted must never be refused its own
            # bundle for a cover tag or a late box.
            head, total, _audio, tag = self._audio_window(
                read_at, chapter.size_bytes, 1024 * 1024)
            if not self._audio_head_ok(head, total, mp3_only=tag):
                raise self._bundle_error("bundle_not_audio")
        missing_words = sum(
            1 for c in manifest.chapters if c.transcript_hash
            and c.transcript_hash not in words
            and not self._transcript_verified(c.transcript_hash))
        answer = {"work_id": work_id, "title": manifest.title,
                  "author": manifest.author,
                  "chapters": len(manifest.chapters),
                  "missing_transcripts": missing_words}
        existed = self._manifest_of(work_id) is not None
        stored = {**chunks, **words}
        if existed:
            try:
                whole = all(self.store.get_chunk(h) is not None
                            for h in stored)
            except (ValueError, OSError):
                whole = False
            if whole:
                self._register_imported(work_id)
                return {**answer, "state": "already"}

        sizes = {h: len(d) for h, d in stored.items()}
        needed, deltas, manifest_delta = self._bundle_room(
            manifest, sizes)
        evicted: list[str] = []
        if consent is not None:
            # The heart of the consent: plan against the shelf as it
            # stands now, and evict only a subset of what the preview
            # named. A shelf that moved -- more room wanted, another
            # work in the way, no fit at all -- refuses whole, having
            # removed nothing, and asks for a fresh preview.
            held_now = {h: sizes[h] - deltas[h] for h in sizes}
            ids, fits, _after = self._plan_unpinned(
                needed, keep=work_id, incoming=held_now)
            if not fits or not set(ids) <= set(consent[3]):
                raise self._bundle_error("bundle_changed")
            evicted = [other for other in ids if self.remove_work(
                other, _tombstone=False, _unless_protected=True)]
            # An eviction may have swept a chunk this work was
            # counting as held; ask for the room as it stands now.
            needed, deltas, manifest_delta = self._bundle_room(
                manifest, sizes)
        elif _refuse_eviction:
            # The HTTP door without a consent token (an older
            # interface in cache): it may shelve what fits as the
            # shelf stands, never evict unnamed works to do it.
            ids, fits, _after = self._plan_unpinned(needed, keep=work_id)
            if ids:
                raise self._bundle_error("bundle_needs_preview")
            if not fits:
                raise self._bundle_error("bundle_no_space")
        else:
            self._prune_unpinned(
                needed - (_reservation.remaining if _reservation else 0),
                keep=work_id)
        reservation = _reservation or self._reserve_disk(needed)
        if _reservation is not None and \
                not self._extend_disk(_reservation, needed):
            reservation = None
        if reservation is None:
            raise self._bundle_error("bundle_no_space")
        written: list[str] = []
        try:
            for chunk_hash, data in stored.items():
                fresh = not self.store.has_chunk(chunk_hash)
                with reservation.landing(deltas[chunk_hash]):
                    self.store.put_chunk(chunk_hash, data)
                if fresh:
                    written.append(chunk_hash)
            with reservation.landing(manifest_delta):
                self.store.put_manifest(work_id, manifest.to_dict())
            self.materialize(work_id, _reservation=reservation)
        except Exception as exc:
            # No half-shelved work: what this import wrote goes back
            # (chunks another work references are spared), a work
            # that was already here keeps what it had.
            if not existed:
                (self.root / "node" / "manifests"
                 / f"{work_id}.json").unlink(missing_ok=True)
                shutil.rmtree(self.audio_dir / work_id,
                              ignore_errors=True)
            self._cleanup_fetched(work_id, written)
            self._disk_forget_cache()
            if isinstance(exc, NetworkError) and exc.code:
                raise
            raise self._bundle_error(
                "bundle_no_space" if isinstance(exc, NetworkError)
                else "bundle_disk") from None
        finally:
            if _reservation is None:
                reservation.release()
        self._register_imported(work_id)
        return {**answer, "evicted": evicted,
                "state": "completed" if existed else "imported"}

    # -- ingest: announcements and catalogs (the gossip) ------------------

    def _relay_usable(self, relay: str) -> bool:
        """A relay may be dialed when it is publicly addressed or is
        a meeting point the user configured themselves. A hostile
        announcement naming a LAN relay is ignored, never dialed --
        including a public-looking name that resolves into the LAN
        (checked with resolution, cached briefly so a fetch loop
        does not hammer DNS)."""
        if not relay:
            return False
        if relay in self.config["meeting_points"]:
            return True
        if not address_allowed(relay):
            return False
        now = time.monotonic()
        cached = self._relay_cache.get(relay)
        if cached and now - cached[0] < 300:
            return cached[1]
        usable = address_allowed(relay, resolve=True)
        if len(self._relay_cache) > 1000:
            self._relay_cache = {}
        self._relay_cache[relay] = (now, usable)
        return usable

    def _note_clock_refusal(self, data: object, witness: str | None,
                            **policy) -> None:
        """Keep one time-only refusal as wrong-clock evidence.

        Only an announcement the real validator accepts at its own
        moment -- signature, lifetime and address policy included --
        counts, and only through a named live channel. Checks are
        budgeted before the signature is touched, so a flood of
        future-dated forgeries costs the budget, never the flood.
        """
        if not witness or not isinstance(data, dict):
            return
        witness = str(witness)[:300]
        key, created, expires = (data.get("public_key"),
                                 data.get("created_at"),
                                 data.get("expires_at"))
        if not isinstance(key, str) or not _HEX64.match(key) \
                or key == (self._identity or {}).get("public_key") \
                or isinstance(created, bool) \
                or isinstance(expires, bool) \
                or not isinstance(created, int) \
                or not isinstance(expires, int):
            return
        now = _now()
        if abs(created - now) > CLOCK_MAX_OFFSET_SECONDS:
            return
        if created > now + MAX_CLOCK_SKEW:
            direction = "behind"   # theirs is future: ours is slow
        elif expires <= now:
            direction = "ahead"    # theirs expired: ours is fast
        else:
            return  # refused for another reason, not the clock
        if key in self.config["blocked_curators"]:
            return
        mono = time.monotonic()
        with self._clock_lock:
            self._clock_evidence = [
                e for e in self._clock_evidence
                if mono - e["seen"] <= CLOCK_EVIDENCE_WINDOW_SECONDS]
            if any(e["key"] == key and e["witness"] == witness
                   and e["direction"] == direction
                   for e in self._clock_evidence) \
                    or sum(e["witness"] == witness
                           for e in self._clock_evidence) \
                    >= CLOCK_EVIDENCE_PER_SOURCE:
                return
            self._clock_checks = [
                c for c in self._clock_checks
                if mono - c[0] <= CLOCK_CHECK_WINDOW_SECONDS]
            if len(self._clock_checks) >= CLOCK_CHECKS_PER_WINDOW \
                    or sum(c[1] == witness
                           for c in self._clock_checks) \
                    >= CLOCK_CHECKS_PER_SOURCE:
                return
            self._clock_checks.append((mono, witness))
        # The signature check, outside the lock, by the one real
        # validator at the announcement's own moment.
        if validate_announcement(data, now=created, **policy) is None:
            return
        with self._clock_lock:
            self._clock_evidence.append({
                "direction": direction, "key": key,
                "witness": witness, "created": created,
                "expires": expires, "seen": mono})
            self._clock_evidence.sort(key=lambda e: e["seen"])
            del self._clock_evidence[:-CLOCK_EVIDENCE_MAX]

    def _clock_diagnosis(self, *, now: int | None = None,
                         mono: float | None = None) -> dict | None:
        """The earned wrong-clock verdict, or None.

        Per direction, a cluster of announcements created within
        one maximum lifetime of each other (honest nodes re-sign
        hourly; three liars at three moments are not one clock)
        must hold enough distinct identities through enough
        distinct channels. Evidence is re-judged against the
        current wall clock, so fixing the clock ends the accusation
        at the next status, and both directions at once -- which no
        single wrong clock explains -- say nothing. Counts only:
        no key ever rides to the interface.
        """
        moment = _now() if now is None else int(now)
        mono = time.monotonic() if mono is None else mono
        with self._clock_lock:
            self._clock_evidence = [
                e for e in self._clock_evidence
                if mono - e["seen"] <= CLOCK_EVIDENCE_WINDOW_SECONDS]
            evidence = list(self._clock_evidence)
        verdicts = []
        for direction in ("behind", "ahead"):
            live = sorted(
                (e for e in evidence if e["direction"] == direction
                 and (e["created"] > moment + MAX_CLOCK_SKEW
                      if direction == "behind"
                      else e["expires"] <= moment)),
                key=lambda e: e["created"])
            best = None
            for first in live:
                cluster = [e for e in live if first["created"]
                           <= e["created"] <= first["created"]
                           + MAX_ANNOUNCEMENT_LIFETIME]
                identities = {e["key"] for e in cluster}
                sources = {e["witness"] for e in cluster}
                if len(identities) >= CLOCK_DIAGNOSIS_IDENTITIES \
                        and len(sources) >= CLOCK_DIAGNOSIS_SOURCES \
                        and (best is None
                             or len(identities) > best["identities"]):
                    best = {"direction": direction,
                            "identities": len(identities),
                            "sources": len(sources)}
            if best:
                verdicts.append(best)
        return verdicts[0] if len(verdicts) == 1 else None

    def ingest_announcement(self, data: object, *, source: str,
                            allow_private: bool = False,
                            source_ip: str | None = None,
                            private_address: str | None = None,
                            witness: str | None = None) -> bool:
        """Ingest one signed announcement under the private policy.

        ``allow_private`` is only for same-network discovery, where
        ``source_ip`` also pins every address to the sender itself.
        ``private_address`` is the one exact address already trusted
        privately -- the address the user typed, or the LAN address
        discovery found -- when syncing with that peer: its signed
        announcement may confirm that exact address and may add
        public addresses, but it may not redirect this node to any
        other private/loopback address. Extra addresses never
        inherit manual trust or ``allow_private``. ``witness``
        names the live channel that delivered it (the peer, meeting
        point or same-network address asked), for wrong-clock
        evidence only; without one -- a directory file may honestly
        be old -- a time refusal accuses nobody.
        """
        budget = self._round_budget
        if budget is not None:
            if budget["announcements"] >= \
                    MAX_ANNOUNCEMENTS_PER_ROUND:
                return False
            budget["announcements"] += 1
        relay_hint = data.get("relay") if isinstance(data, dict) else ""
        announcement = validate_announcement(
            data, allow_private=allow_private,
            allow_private_relay=bool(
                relay_hint
                and relay_hint in self.config["meeting_points"]),
            allow_private_addresses=(
                [private_address] if private_address else []))
        if announcement is None:
            self._note_clock_refusal(
                data, witness, allow_private=allow_private,
                allow_private_relay=bool(
                    relay_hint
                    and relay_hint in self.config["meeting_points"]),
                allow_private_addresses=(
                    [private_address] if private_address else []))
            return False
        public_key = announcement["public_key"]
        if public_key == self.public_key:
            return False
        if self.curator_trust(public_key) == "blocked":
            return False
        exact_private = _normalize_address(private_address) \
            if private_address else None
        typed = {_normalize_address(a)
                 for a in self.config.get("manual_peers") or []
                 if isinstance(a, str)}

        def private_ok(address: str) -> bool:
            return bool(allow_private
                        or _normalize_address(address) == exact_private
                        or _normalize_address(address) in typed)

        addresses = [a for a in announcement["addresses"]
                      if address_allowed(
                          a, allow_private=private_ok(a))]
        if source_ip is not None:
            # Same-network announcements must name the sender itself:
            # a LAN packet may not point us at a third machine.
            addresses = [a for a in addresses
                         if urllib.parse.urlsplit(a).hostname
                         == source_ip]
            if not addresses and not announcement["relay"]:
                return False
        with self._lock:
            # Replay gate, before anything mutates: an announcement
            # older than the newest ever accepted from this identity
            # may not resurrect a dead address, overwrite newer
            # relay state, or freshen last_seen. Only an announcement
            # that reaches acceptance moves the mark -- a blocked
            # curator or a same-network packet naming someone else
            # returned above and leaves no trace.
            mark_before = self._announcement_marks.get(public_key)
            if not record_announcement_mark(
                    self._announcement_marks, announcement):
                return False
            for address in addresses:
                existing = self.peers.get(address)
                is_typed = _normalize_address(address) in typed
                if existing and existing.get("public_key") and \
                        existing["public_key"] != public_key:
                    # Address changed hands; the signed announcement
                    # is the fresher claim, but keep manual trust
                    # for the exact address the user typed.
                    if is_typed:
                        continue
                record = existing or {}
                if is_typed:
                    record_source = "manual"
                elif record.get("source") == "lan" and \
                        record.get("allow_private"):
                    record_source = "lan"
                elif source == "manual":
                    # Learned from a manual peer's announcement is
                    # gossip, not something the user typed.
                    record_source = "gossip"
                else:
                    record_source = source
                record.update({
                    "address": address,
                    "public_key": public_key,
                    "source": record_source,
                    "allow_private": bool(
                        private_ok(address)
                        or (record_source == "lan"
                            and record.get("allow_private"))),
                    "last_seen": _now(),
                    "announcement": announcement,
                })
                record.setdefault("failures", 0)
                record.setdefault("last_sync", 0)
                record.setdefault("last_ok", 0)
                self.peers[address] = record
            if not addresses and announcement["relay"]:
                key = f"relay:{public_key}"
                self.peers[key] = {
                    "address": "", "public_key": public_key,
                    "source": "gossip" if source == "manual" else source,
                    "allow_private": bool(allow_private),
                    "last_seen": _now(), "announcement": announcement,
                    "failures": 0, "last_sync": 0, "last_ok": 0,
                }
            self._prune_peers()
            self._save_peers()
            if self._announcement_marks.get(public_key) != mark_before:
                self._save_state()
        return True

    def _prune_peers(self) -> None:
        if len(self.peers) <= MAX_KNOWN_PEERS:
            return
        ranked = sorted(
            self.peers.items(),
            key=lambda item: (item[1].get("source") == "manual",
                              item[1].get("last_seen") or 0))
        for address, _record in ranked[:len(self.peers)
                                         - MAX_KNOWN_PEERS]:
            del self.peers[address]

    def _announcements_to_reshare(self) -> list[dict]:
        """Known announcements that may travel onward.

        Only ones whose every address (and relay) is publicly
        dialable, unmutated -- the signature covers the address
        list, and a home-network address learned at home must not
        leak to the world or turn distant nodes into probes of that
        network. And only the newest known per identity: local
        records for an old address are kept (the flavors of an
        identity are never retired on a guess), but re-serving a
        superseded announcement next to its replacement was this
        node doing the replay itself. When the newest known is a
        same-network announcement, nothing for that identity
        travels until a public one at least as new is learned --
        in practice the next direct sync, which fetches a fresh
        public announcement first. One announcement stored under
        several addresses travels once.
        """
        with self._lock:
            marks = dict(self._announcement_marks)
        carried: list[dict] = []
        seen: set[str] = set()
        for record in self._peers_snapshot():
            announcement = record.get("announcement")
            if not announcement or not validate_announcement(
                    announcement, allow_private=True):
                continue
            if announcement["created_at"] < marks.get(
                    announcement["public_key"], 0):
                continue
            relay = announcement.get("relay") or ""
            if not all(address_allowed(a)
                       for a in announcement["addresses"]) or \
                    (relay and not address_allowed(relay)):
                continue
            if announcement["signature"] in seen:
                continue
            seen.add(announcement["signature"])
            carried.append(announcement)
        return carried

    def ingest_catalog(self, data: object, *, source: str) -> int:
        """Accept a signed catalog under policy; return new-work count.

        Blocked curators are dropped (and therefore never re-served);
        new curators are stored as deferred; oversize, unsigned,
        stale, or rolled-back catalogs are refused. Stored catalogs
        are exactly what this node re-serves onward -- that re-serving
        is the transitive propagation that converges the mesh.
        """
        if not isinstance(data, dict):
            return 0
        # The catalog already held, offered again: every sync round
        # re-carries the mesh's catalogs, and re-parsing, re-verifying
        # a pure-Python signature, replacing the stored dict (busting
        # the parsed cache), rewriting it to disk and charging the
        # round budget for material that is not new could starve a
        # genuinely new catalog out of the round. Skipped only on a
        # hash, never on a claim: same curator, signature and entry
        # count, and the sorted-JSON SHA-256 of the whole incoming
        # dict equal to the stored one's -- the catalog verified at
        # its first ingest. The stored dict is kept untouched and the
        # incoming copy never adopted, so a representation quirk
        # (10.0 for 10, a differently normalized accent) can at
        # worst miss the hash and take the full path below. Callers cap the bytes this hashes (one catalog,
        # a bounded bundle, a bounded directory file).
        hint = data.get("public_key")
        held = self.catalogs.get(hint) if isinstance(hint, str) else None
        if held is not None and held.get("signature") \
                and data.get("signature") == held.get("signature") \
                and isinstance(data.get("entries"), list) \
                and len(data["entries"]) == len(held.get("entries") or []):
            digest = _catalog_digest(data)
            if digest is not None and digest == _catalog_digest(held):
                return 0
        # Round budget is charged on attempt, before parsing or
        # signature verification, so spam costs the spammer's slot
        # in the budget rather than this machine's CPU unboundedly.
        budget = self._round_budget
        entries_hint = data.get("entries")
        entry_count = len(entries_hint) \
            if isinstance(entries_hint, list) else 0
        public_hint = data.get("public_key")
        is_new_curator = isinstance(public_hint, str) and \
            public_hint not in self.catalogs and \
            self.curator_trust(public_hint) == "new"
        if budget is not None:
            if is_new_curator and budget["new_curators"] >= \
                    MAX_NEW_CURATORS_PER_ROUND:
                return 0
            if budget["entries"] + entry_count > \
                    MAX_CATALOG_ENTRIES_PER_ROUND:
                return 0
        try:
            raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        except (TypeError, ValueError):
            return 0
        if len(raw) > MAX_CATALOG_BYTES:
            return 0
        if budget is not None:
            if budget["bytes"] + len(raw) > \
                    MAX_CATALOG_BYTES_PER_ROUND:
                return 0
            budget["bytes"] += len(raw)
            budget["entries"] += entry_count
        try:
            catalog = SignedCatalog.from_dict(data)
        except (ValueError, TypeError):
            return 0
        if len(catalog.entries) > MAX_CATALOG_ENTRIES:
            return 0
        if catalog.public_key == self.public_key:
            return 0
        if self.curator_trust(catalog.public_key) == "blocked":
            return 0
        issued = _parse_iso(catalog.issued_at)
        if issued is None or issued > _now() + MAX_CLOCK_SKEW:
            return 0
        if issued < _now() - MAX_CATALOG_AGE_DAYS * 86400:
            return 0
        if any(entry.total_size_bytes > MAX_WORK_BYTES
               for entry in catalog.entries):
            return 0
        if not catalog.verify():
            return 0
        with self._lock:
            existing = self.catalogs.get(catalog.public_key)
            if existing:
                existing_issued = _parse_iso(existing.get("issued_at"))
                if existing_issued is not None and \
                        issued < existing_issued:
                    return 0  # rollback: never replace newer with older
            if catalog.public_key not in self.catalogs and \
                    len(self.catalogs) >= MAX_KNOWN_CATALOGS:
                # Keep followed curators; evict the stalest deferred.
                evictable = [
                    (key, _parse_iso(value.get("issued_at")) or 0)
                    for key, value in self.catalogs.items()
                    if self.curator_trust(key) == "new"]
                if not evictable:
                    return 0
                evictable.sort(key=lambda item: item[1])
                del self.catalogs[evictable[0][0]]
                self._catalog_cache.pop(evictable[0][0], None)
            if budget is not None and is_new_curator:
                budget["new_curators"] += 1
            self.catalogs[catalog.public_key] = catalog.to_dict()
            self._catalog_cache.pop(catalog.public_key, None)
            new_works = 0
            blocked_works = self._direct_blocked_ids()
            followed_keys = frozenset(
                k.strip().lower()
                for k in (self.config.get("followed_curators") or [])
                if isinstance(k, str) and k.strip())
            # One directory listing instead of a manifest load per
            # entry: spam catalogs must not turn ingest into disk
            # work proportional to their entry count.
            local_manifests = set(self.store.manifest_ids())
            for entry in catalog.entries:
                if entry.work_id in blocked_works:
                    continue
                if self.content_filter.match_reason(
                    title=getattr(entry, "title", ""),
                    author=getattr(entry, "author", ""),
                    tags=getattr(entry, "tags", ()) or (),
                    description=getattr(entry, "description", ""),
                ) is not None:
                    continue
                if entry.work_id not in self.first_seen:
                    admitted, _reason = self.admission_ledger.admit(
                        catalog.public_key, extra_exempt=followed_keys)
                    if not admitted:
                        continue
                    self.first_seen[entry.work_id] = _now()
                    if entry.work_id not in local_manifests or \
                            not self.work_complete(entry.work_id):
                        new_works += 1
            if len(self.first_seen) > 20000:
                oldest = sorted(self.first_seen.items(),
                                key=lambda item: item[1])[:5000]
                for work_id, _ts in oldest:
                    del self.first_seen[work_id]
            self.admission_ledger.flush()
            self._save_catalogs()
            self._save_state()
            return new_works

    # -- manual reserve paths ----------------------------------------------

    def add_manual_peer(self, address: str) -> None:
        address = _normalize_address((address or "").strip())
        if address and "://" not in address:
            address = "http://" + address
        if not address_allowed(address, allow_private=True):
            raise NetworkError(
                "Endereço inválido. Use algo como "
                "http://192.168.0.10:8770 ou http://exemplo.org:8770.",
                code="address_invalid")
        with self._lock:
            manual = list(self.config["manual_peers"])
            if address not in manual:
                manual.append(address)
                self.config["manual_peers"] = manual[-50:]
                self._save_config()
            record = self.peers.get(address) or {}
            record.update({"address": address, "source": "manual",
                           "allow_private": True, "last_seen": _now()})
            record.setdefault("public_key", "")
            record.setdefault("failures", 0)
            record.setdefault("last_sync", 0)
            record.setdefault("last_ok", 0)
            self.peers[address] = record
            self._save_peers()

    def add_meeting_point(self, address: str) -> None:
        address = _normalize_address((address or "").strip())
        if address and "://" not in address:
            address = "http://" + address
        if not address_allowed(address, allow_private=True):
            raise NetworkError(
                "Endereço do ponto de encontro inválido. Use algo "
                "como https://exemplo.org:8772.",
                code="rendezvous_invalid")
        with self._lock:
            points = list(self.config["meeting_points"])
            if address not in points:
                points.append(address)
                self.config["meeting_points"] = points[-20:]
                self._save_config()

    def export_directory(self) -> dict:
        """A directory file: my announcement + catalogs I know.

        Anyone can carry this file to another machine (pen drive,
        e-mail, chat) and import it there -- the reserve path when
        no discovery channel is available.
        """
        announcements = []
        if self.public_key:
            announcements.append(self.my_announcement())
        # A directory file travels: only publicly dialable, newest
        # known announcements go into it (see
        # _announcements_to_reshare).
        announcements.extend(self._announcements_to_reshare())
        catalogs = []
        if self.public_key:
            catalogs.append(self.my_catalog().to_dict())
        # A catalog naming a directly blocked work is not carried
        # onward (it is signed; the entry cannot be edited out).
        catalogs.extend(
            catalog for _key, catalog in self._catalogs_snapshot()
            if not self._announces_direct_blocked(catalog))
        return {"format": "cypheraudio-directory/1",
                "announcements": announcements[:MAX_KNOWN_PEERS],
                "catalogs": catalogs[:MAX_KNOWN_CATALOGS]}

    def import_directory(self, text: str) -> dict:
        try:
            data = _loads(text)
        except (ValueError, TypeError):
            raise NetworkError(
                "Esse arquivo de diretório não é um JSON válido.",
                code="directory_not_json")
        if not isinstance(data, dict):
            raise NetworkError("Arquivo de diretório inválido.",
                       code="directory_invalid")
        announcements = data.get("announcements") or []
        catalogs = data.get("catalogs") or []
        peers = data.get("peers") or []
        if not isinstance(announcements, list) or \
                not isinstance(catalogs, list) or \
                not isinstance(peers, list):
            raise NetworkError("Arquivo de diretório inválido.",
                       code="directory_invalid")
        accepted_announcements = 0
        new_works = 0
        accepted_catalogs = 0
        # Same per-round budget as gossip: a hostile directory file
        # cannot make the interface verify/store unbounded catalogs.
        with self._ingest_budget():
            for item in announcements[:MAX_KNOWN_PEERS]:
                # A directory is user-carried but still untrusted
                # content: private addresses inside it are refused;
                # typing a LAN address by hand is the explicit path.
                if self.ingest_announcement(item, source="directory"):
                    accepted_announcements += 1
            for item in catalogs[:MAX_KNOWN_CATALOGS]:
                before = len(self.catalogs)
                new_works += self.ingest_catalog(
                    item, source="directory")
                if len(self.catalogs) >= before and \
                        isinstance(item, dict) and \
                        item.get("public_key") in self.catalogs:
                    accepted_catalogs += 1
            for address in peers[:50]:
                if not isinstance(address, str):
                    continue
                address = _normalize_address(address.strip())
                # Imported peers are NOT manual peers: the file is
                # not the user typing. Private/loopback literals are
                # refused, and allow_private stays False so a
                # public-looking name that resolves into the home
                # network is still refused at dial time. Only an
                # address typed by hand earns manual trust.
                if not address_allowed(address):
                    continue
                with self._lock:
                    existing = self.peers.get(address)
                    if existing and \
                            existing.get("source") == "manual":
                        continue
                    record = existing or {}
                    record.update({
                        "address": address, "source": "directory",
                        "allow_private": False,
                        "last_seen": _now()})
                    record.setdefault("public_key", "")
                    record.setdefault("failures", 0)
                    record.setdefault("last_sync", 0)
                    record.setdefault("last_ok", 0)
                    self.peers[address] = record
                    self._prune_peers()
                    self._save_peers()
        result = {"announcements": accepted_announcements,
                  "catalogs": accepted_catalogs,
                  "new_works": new_works}
        self.last_import = result
        return result

    def import_directory_async(self, text: str) -> None:
        """Import off the interface path; result lands in status."""
        def run():
            try:
                self.import_directory(text)
                if self.config["enabled"]:
                    self.sync_async()
            except NetworkError as exc:
                self.last_error = str(exc)
            except Exception:
                self.last_error = (
                    "Não consegui importar esse arquivo de diretório. "
                    "Confira se ele é um diretório do VOX e tente "
                    "de novo.")
        threading.Thread(target=run, daemon=True,
                         name="vox-import").start()

    # -- what this node re-serves (propagation payloads) -------------------

    def catalogs_payload(self) -> dict:
        """Own catalog + known third-party catalogs, byte-bounded.

        Blocked curators are absent by construction (never stored).
        A catalog naming a directly blocked work is not re-served
        either: it is signed, so the entry cannot be edited out,
        and a direct block means this node stops announcing it.
        Newest first so a bounded response carries the freshest mesh
        state; the receiver applies its own trust policy.
        """
        catalogs = [self.my_catalog().to_dict()]
        known = sorted(
            (catalog for _key, catalog in self._catalogs_snapshot()
             if not self._announces_direct_blocked(catalog)),
            key=lambda c: _parse_iso(c.get("issued_at")) or 0,
            reverse=True)
        budget = 3 * 1024 * 1024
        used = len(json.dumps(catalogs[0]).encode("utf-8"))
        for catalog in known[:40]:
            size = len(json.dumps(catalog).encode("utf-8"))
            if used + size > budget:
                continue
            catalogs.append(catalog)
            used += size
        return {"catalogs": catalogs}

    def peers_payload(self) -> dict:
        announcements = [self.my_announcement()]
        # Re-serve only publicly dialable, newest known
        # announcements (see _announcements_to_reshare).
        announcements.extend(self._announcements_to_reshare())
        return {"announcements": announcements[:100]}

    # -- discovery ----------------------------------------------------------

    def _discover_meeting_points(self, deadline=None) -> None:
        for point in list(self.config["meeting_points"]):
            if self._stop.is_set() or not self.config["enabled"]:
                return
            timeout = _wall_timeout(deadline, 8)
            if timeout is None:
                return  # discovery's wall: the peers keep theirs
            try:
                _http_post_json(point, "/announce",
                                {"announcement": self.my_announcement(
                                    relay=point, public_only=True)},
                                timeout=timeout, stop=self._stop)
                timeout = _wall_timeout(deadline, 8)
                if timeout is None:
                    return
                data = _http_get_json(point, "/announcements",
                                      cap=1024 * 1024, timeout=timeout,
                                      stop=self._stop)
                for item in (data.get("announcements") or [])[:200]:
                    self.ingest_announcement(item, source="meeting",
                                             witness=point)
            except Exception:
                continue

    def _discover_dht(self, deadline=None) -> None:
        if not self.enable_dht:
            return
        identity = self.ensure_identity()
        node_id = hashlib.sha1(
            bytes.fromhex(identity["public_key"])).digest()
        candidates = dht_discover(
            self.config.get("bootstrap") or DEFAULT_BOOTSTRAP,
            node_id, self.actual_node_port(),
            timeout=1.5, max_queries=16, deadline=deadline)
        for address in candidates[:32]:
            if self._stop.is_set() or not self.config["enabled"]:
                return
            if address in self.peers:
                continue
            timeout = _wall_timeout(deadline, 6)
            if timeout is None:
                return
            try:
                data = _http_get_json(address, "/vox/announcement",
                                      cap=65536, timeout=timeout,
                                      stop=self._stop)
                self.ingest_announcement(data, source="dht",
                                         witness=address)
            except Exception:
                continue

    def _lan_query(self, target: tuple[str, int] | None = None) -> None:
        if not self.enable_lan:
            return
        message = json.dumps({
            "format": "cypheraudio-lan/1", "type": "query",
            # Same-network only: this is the one place the home
            # address is announced, to receivers on that network.
            "announcement": self.my_announcement(public_only=False),
        }).encode("utf-8")
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.settimeout(2)
            sock.sendto(message, target or ("255.255.255.255",
                                            self.lan_port))
            sock.close()
        except OSError:
            pass

    def _lan_loop(self, sock=None, generation: int | None = None) -> None:
        try:
            sock = sock or socket.socket(socket.AF_INET,
                                         socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if hasattr(socket, "SO_REUSEPORT"):
                try:
                    sock.setsockopt(socket.SOL_SOCKET,
                                    socket.SO_REUSEPORT, 1)
                except OSError:
                    pass
            sock.bind(("0.0.0.0", self.lan_port))
            sock.settimeout(1.0)
        except OSError:
            return
        seen: dict[str, list[float]] = {}
        while not self._stop.is_set() and self.config["enabled"] and \
                (generation is None
                 or generation == self._runtime_generation):
            try:
                data, addr = sock.recvfrom(65536)
            except (socket.timeout, TimeoutError):
                continue
            except OSError:
                break
            now = time.monotonic()
            bucket = [t for t in seen.get(addr[0], [])
                      if now - t < 60]
            if len(bucket) >= 30:
                continue
            bucket.append(now)
            seen[addr[0]] = bucket
            try:
                message = _loads(data.decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                continue
            if not isinstance(message, dict) or \
                    message.get("format") != "cypheraudio-lan/1":
                continue
            announcement = message.get("announcement")
            if isinstance(announcement, dict) and \
                    announcement.get("public_key") == self.public_key:
                continue
            self.ingest_announcement(
                announcement, source="lan", allow_private=True,
                source_ip=addr[0], witness=f"lan:{addr[0]}")
            if message.get("type") == "query":
                reply = json.dumps({
                    "format": "cypheraudio-lan/1", "type": "announce",
                    "announcement": self.my_announcement(
                        public_only=False),
                }).encode("utf-8")
                try:
                    sock.sendto(reply, addr)
                except OSError:
                    pass
        sock.close()

    # -- sync round (gossip with several peers, round-robin) ---------------

    def _relay_get_json(self, relay: str, public_key: str, path: str,
                        cap: int, timeout: float = 35):
        body = _http_get(relay, f"/relay/fetch/{public_key}{path}",
                         cap=cap, timeout=timeout, stop=self._stop)
        return _loads(body.decode("utf-8"))

    def _sync_peer(self, record: dict, deadline=None) -> int:
        """Sync catalogs/announcements with one peer; new-work count.

        Direct when the peer is dialable; through its meeting-point
        relay when it is not (carrier NAT) -- the catalogs and
        announcements are signed either way.
        """
        address = record.get("address") or ""
        announcement = record.get("announcement") or {}
        relay = announcement.get("relay") or ""
        if not self._relay_usable(relay):
            relay = ""
        public_key = record.get("public_key") or ""
        new_works = 0

        def bounded(ask, normal):
            # The wall, between and inside fetches: no room left is
            # the budget ending this peer, and a fetch the shrunken
            # timeout killed at the wall is the budget too, never a
            # failure the peer is backed off for. What already
            # arrived rides the exception.
            timeout = _wall_timeout(deadline, normal)
            if timeout is None:
                raise _SyncBudgetSpent(new_works)
            try:
                return ask(timeout)
            except Exception:
                if deadline is not None and \
                        time.monotonic() >= deadline:
                    raise _SyncBudgetSpent(new_works)
                raise

        if address:
            if not address_allowed(
                    address,
                    allow_private=bool(record.get("allow_private")),
                    resolve=True):
                raise NetworkError("endereço recusado pela política")

            def fetch(path, cap, timeout=8):
                return bounded(
                    lambda wall: _http_get_json(
                        address, path, cap=cap, timeout=wall), timeout)
        elif relay and public_key:
            def fetch(path, cap, timeout=8):
                # A relay answer legitimately takes longer than a
                # direct one; its normal timeout stays 35, and the
                # wall is what bounds the sum of the four fetches.
                return bounded(
                    lambda wall: self._relay_get_json(
                        relay, public_key, path, cap, timeout=wall), 35)
        else:
            return 0
        if public_key and \
                self.curator_trust(public_key) == "blocked":
            return 0
        # Switching off stops the round at the next step, not only
        # between peers: no further fetch or ingest after that.
        fresh = fetch("/vox/announcement", 65536)
        if self._stop.is_set() or not self.config["enabled"]:
            return new_works
        # Only the exact address already trusted privately (typed
        # by the user, or found by LAN discovery) keeps that trust;
        # other addresses in its announcement must be public.
        self.ingest_announcement(
            fresh, source=record.get("source") or "gossip",
            private_address=address
            if record.get("allow_private") else None,
            # The channel asked, never the identity claimed: a
            # relay is one channel however many keys ride it.
            witness=address or relay or None)
        catalog = fetch("/vox/catalog", MAX_CATALOG_BYTES)
        if self._stop.is_set() or not self.config["enabled"]:
            return new_works
        new_works += self.ingest_catalog(catalog, source="peer")
        bundle = fetch("/vox/catalogs", 4 * 1024 * 1024, timeout=10)
        if self._stop.is_set() or not self.config["enabled"]:
            return new_works
        for item in (bundle.get("catalogs") or [])[:40]:
            new_works += self.ingest_catalog(item, source="gossip")
        peers = fetch("/vox/peers", 1024 * 1024)
        if self._stop.is_set() or not self.config["enabled"]:
            return new_works
        for item in (peers.get("announcements") or [])[:100]:
            self.ingest_announcement(
                item, source="gossip",
                witness=address or relay or None)
        return new_works

    def sync_now(self) -> dict:
        """One mesh round: discovery + gossip with several peers.

        Bounded fan-out (``PEERS_PER_ROUND``), least-recently-synced
        first, so over successive rounds the catalog converges with
        the whole reachable mesh without all-to-all traffic. The
        gossip ends by its wall budget (see ``SYNC_WALL_SECONDS``)
        and the stamp is written then; followed audio travels
        afterwards, outside this lock, so the next round and the
        person's button are never its hostage.
        """
        if not self.config["enabled"]:
            return {"enabled": False, "peers": 0, "new_works": 0}
        # Every round also re-asks the person's queue: a retry that
        # came due while no coordinator stood starts here.
        self._kick_download_intents()
        if not self._sync_lock.acquire(blocking=False):
            return {"running": True, "peers": 0, "new_works": 0}
        try:
            with self._ingest_budget():
                self.ensure_identity()
                self._lan_query()
                started = time.monotonic()
                wall = started + SYNC_WALL_SECONDS
                discovery = min(
                    wall, started + SYNC_DISCOVERY_WALL_SECONDS)
                self._discover_meeting_points(deadline=discovery)
                self._discover_dht(deadline=discovery)
                with self._lock:
                    candidates = [
                        r for r in self.peers.values()
                        if (r.get("address")
                            or (r.get("announcement") or {}).get("relay"))
                        and self.curator_trust(
                            r.get("public_key") or "") != "blocked"]
                    # Fair rotation: least-recently-synced first for
                    # everyone. Manual peers used to sort first every
                    # round, so a handful of dead manual addresses
                    # filled every slot and starved gossip forever.
                    # Peers that keep failing also back off (1 min,
                    # doubling to 1 h) so live peers get the slots;
                    # manual only breaks ties.
                    moment = _now()

                    def rotation_key(record):
                        failures = int(record.get("failures") or 0)
                        backoff = min(3600, 60 * 2 ** min(failures - 1, 6)) \
                            if failures else 0
                        due = (record.get("last_sync") or 0) + backoff \
                            <= moment
                        return (not due, record.get("last_sync") or 0,
                                record.get("source") != "manual")

                    candidates.sort(key=rotation_key)
                    selected = candidates[:PEERS_PER_ROUND]
                    keys = {id(record): key
                            for key, record in self.peers.items()}
                synced = 0
                new_works = 0
                for record in selected:
                    if self._stop.is_set() or not self.config["enabled"]:
                        break
                    if time.monotonic() >= wall:
                        # Never reached: the old stamp stays, so this
                        # peer is first in the rotation next round,
                        # not forever behind whoever drips.
                        break
                    try:
                        new_works += self._sync_peer(
                            record,
                            deadline=min(wall, time.monotonic()
                                         + SYNC_PEER_WALL_SECONDS))
                        synced += 1
                        with self._lock:
                            current = self.peers.get(keys.get(id(record)))
                            if current is not None:
                                current["last_sync"] = _now()
                                current["last_ok"] = _now()
                                current["failures"] = 0
                    except _SyncBudgetSpent as spent:
                        # The clock cut this peer, not the peer: what
                        # arrived counts, its turn is spent so the
                        # rotation moves on, and no failure or backoff
                        # is earned. Not counted as answered either:
                        # a round it did not finish is not a sync.
                        new_works += spent.new_works
                        with self._lock:
                            current = self.peers.get(keys.get(id(record)))
                            if current is not None:
                                current["last_sync"] = _now()
                    except Exception:
                        with self._lock:
                            current = self.peers.get(keys.get(id(record)))
                            if current is not None:
                                current["last_sync"] = _now()
                                current["failures"] = \
                                    int(current.get("failures") or 0) + 1
                    with self._lock:
                        self._save_peers()
                with self._lock:
                    self.last_sync_at = _now()
                    self.new_works_last_sync = new_works
                    self.last_sync_peers = synced
                    self.last_error = None
                    self._save_state()
        finally:
            self._sync_lock.release()
        # Followed audio, after the gossip lock and its stamp: hours
        # of it can no longer answer "running" to a sync, and its
        # own lock (inside) keeps two sessions from one catalog.
        auto = self._auto_download_followed()
        return {"enabled": True, "peers": synced,
                "new_works": new_works, "auto_downloaded": auto}

    def sync_async(self) -> None:
        threading.Thread(target=self._sync_guarded, daemon=True,
                         name="vox-sync").start()

    def _sync_guarded(self) -> None:
        try:
            self.sync_now()
        except Exception as exc:  # surfaced in status, never silent
            self.last_error = f"A sincronização falhou: {exc}"

    def _auto_download_followed(self) -> int:
        """Audio for followed curators only, byte-capped per session.

        Outside the gossip lock, one session at a time. A session
        starts no new work past its wall -- a followed catalog of
        hundreds of works nobody reachable holds used to be walked
        whole, every work paying its sources' deadlines, every
        round -- and a work that failed or was deferred waits,
        doubling to hours, so the next session reaches the works
        behind it instead of repaying the same dead ones. Asking
        for a work by name is never made to wait by any of this.
        """
        if not self._auto_lock.acquire(blocking=False):
            return 0
        try:
            return self._auto_session()
        finally:
            self._auto_lock.release()

    def _auto_session(self) -> int:
        budget = AUTO_DOWNLOAD_BYTES_PER_ROUND
        downloaded = 0
        wall = time.monotonic() + AUTO_SESSION_WALL_SECONDS
        with self._lock:
            removed = set(self.removed_works)
        # First collect the candidates that already passed today's
        # filters, then let the person's sync policy (cycle 74)
        # filter/reorder/budget them BEFORE any download starts.
        # The live checks inside the loop below (declined/asked/
        # retry, the real-byte round budget, the wall, the manual
        # queue) are unchanged and still apply per work.
        candidates = [
            work for work in self.network_works()
            if work["trust"] == "followed" and not work["local"]
            and work["work_id"] not in removed]
        candidates = _apply_sync_policy(
            candidates, self.sync_policy_dict())
        for work in candidates:
            if self._manual_queue_busy():
                # The person's queue first: the automatic path
                # starts nothing new while an ask runs or waits its
                # turn. An ask waiting out a long retry, paused or
                # stopped for space blocks nobody, and an automatic
                # download already in flight is never cut.
                break
            if budget <= 0 or self._stop.is_set() or \
                    not self.config["enabled"] or \
                    time.monotonic() >= wall:
                break
            # Removed on purpose stays removed, however often a
            # followed curator keeps announcing it: that filter
            # (and trust/local) already ran when the candidates
            # above were collected.
            # The hash-proven manifest, when here, outranks a
            # catalog word that may lie or err by megabytes.
            size = work.get("manifest_size_bytes") \
                or work["total_size_bytes"]
            if size > budget:
                continue
            with self._lock:
                # Checked live, not from the round's snapshot: a
                # work cancelled by hand while this round was
                # already walking the catalog must not be restarted
                # by the very sync the person just said no to.
                declined = work["work_id"] in \
                    self._auto_download_declined
                asked = work["work_id"] in self._download_intents
                retry = self._auto_retry.get(work["work_id"])
            if declined or asked or \
                    (retry and retry[0] > time.monotonic()):
                # An ask standing in any state is the person's to
                # carry: the automatic path once undid a pause,
                # and retried a no-space ask with eviction allowed,
                # spending consent nobody gave it.
                continue
            try:
                result = self.download_work(work["work_id"],
                                            _automatic=True)
                arrived = self._manifest_of(work["work_id"]) or \
                    self._details_manifests.get(work["work_id"])
                budget -= arrived.total_size_bytes if arrived else size
                ending = result if isinstance(result, dict) else {}
                if ending.get("deferred"):
                    self._auto_wait(work["work_id"])
                elif not ending.get("cancelled"):
                    downloaded += 1
                    with self._lock:
                        self._auto_retry.pop(work["work_id"], None)
            except NetworkError:
                # A failure consumes its wait, if not the byte
                # budget: the same unreachable work is not repaid
                # next round, and works behind it get their turn.
                self._auto_wait(work["work_id"])
                continue
        return downloaded

    def _auto_wait(self, work_id: str) -> None:
        with self._lock:
            _until, count = self._auto_retry.get(work_id, (0.0, 0))
            delay = min(AUTO_RETRY_MAX_SECONDS,
                        AUTO_RETRY_MIN_SECONDS * 2 ** min(count, 6))
            self._auto_retry[work_id] = (
                time.monotonic() + delay, count + 1)

    # -- works listing -------------------------------------------------------

    def _catalog_parsed(self, public_key: str,
                        raw: dict) -> SignedCatalog | None:
        """Parsed catalog, cached by identity of the stored dict.

        ``status()`` runs on every interface poll; re-parsing up to
        200 catalogs (thousands of entries) each time is exactly
        how curator spam froze the interface. The stored dict is
        replaced wholesale on ingest, so identity is a sound key --
        the dict itself is kept, not its id(), which a new dict
        could reuse after the old one is freed.
        """
        cached = self._catalog_cache.get(public_key)
        if cached and cached[0] is raw:
            return cached[1]
        try:
            catalog = SignedCatalog.from_dict(raw)
        except (ValueError, TypeError):
            return None
        self._catalog_cache[public_key] = (raw, catalog)
        return catalog

    def _serving_blocked_ids(self) -> set[str]:
        """Blocked works that must not be shown or served.

        Two different blocks, two different strengths. A work the
        user blocked directly stays blocked no matter whose
        catalog offers it -- applying the curator rule to it once
        made a downloaded, directly-blocked work reappear as
        "followed" and keep being served. Only a curator-derived
        block is rescued by another, non-blocked curator offering
        the same work: blocking one curator must not censor a work
        the user can legitimately get from someone else.
        """
        direct = self._direct_blocked_ids()
        blocked = self._blocked_work_ids()
        if blocked == direct:
            return blocked
        for public_key, raw in self._catalogs_snapshot():
            if self.curator_trust(public_key) == "blocked":
                continue
            for entry in raw.get("entries") or []:
                if isinstance(entry, dict) and \
                        entry.get("work_id") not in direct:
                    blocked.discard(entry.get("work_id"))
        return blocked

    def _announces_direct_blocked(self, catalog: object) -> bool:
        """True when a signed catalog names a directly blocked work.

        Catalogs travel signed and unmutated, so a blocked entry
        cannot be edited out; the only way not to announce the
        work onward is not to re-serve that catalog at all while
        the block stands.
        """
        direct = self._direct_blocked_ids()
        if not direct or not isinstance(catalog, dict):
            return False
        return any(isinstance(entry, dict)
                   and entry.get("work_id") in direct
                   for entry in catalog.get("entries") or [])

    def network_works(self) -> list[dict]:
        """Catalog view: own + followed + deferred-new works."""
        blocked_works = set(self.config["blocked_works"])
        hidden = self._serving_blocked_ids()
        pinned = set(self.config["pinned"])
        with self._lock:
            own_ids = set(self.own_work_ids)
            downloading_ids = set(self._downloading)
            downloaded_ids = list(self.downloaded_at)
            first_seen = dict(self.first_seen)
        catalogs = self._catalogs_snapshot()
        works: dict[str, dict] = {}
        # One snapshot of what is on disk; per-entry manifest loads
        # and chunk stats made this O(catalog spam) in disk work.
        local_manifests = set(self.store.manifest_ids())
        local_chunks = set(self.store.chunk_hashes())
        manifest_cache: dict[str, WorkManifest | None] = {}

        def local_manifest(work_id: str) -> WorkManifest | None:
            if work_id not in manifest_cache:
                manifest_cache[work_id] = (
                    self._manifest_of(work_id)
                    if work_id in local_manifests else
                    self._details_manifests.get(work_id))
            return manifest_cache[work_id]

        def is_local(work_id: str) -> bool:
            manifest = local_manifest(work_id)
            if manifest is None:
                return False
            return all(chunk in local_chunks
                       for chapter in manifest.chapters
                       for chunk in chapter.chunk_hashes)

        def transcript_chapters(work_id: str) -> list[int]:
            # Chapters whose declared transcript is on this device
            # and proven against the manifest hash, so the interface
            # only offers a transcript that will really open. A work
            # known only from a catalog has no local manifest, so it
            # honestly lists none; a corrupted transcript chunk is
            # not listed either (presence by name proves nothing).
            manifest = local_manifest(work_id)
            if manifest is None:
                return []
            return [index
                    for index, chapter in enumerate(manifest.chapters)
                    if chapter.transcript_hash
                    and chapter.transcript_hash in local_chunks
                    and self._transcript_verified(
                        chapter.transcript_hash)]

        def playable_chapters(work_id: str) -> list[int]:
            # Playable while the rest downloads (see
            # _chapter_playable). Wholly here keeps the old "local"
            # promise without re-hashing a full shelf per poll.
            manifest = local_manifest(work_id)
            if manifest is None:
                return []
            if is_local(work_id):
                return list(range(len(manifest.chapters)))
            return [index for index, chapter
                    in enumerate(manifest.chapters)
                    if self._chapter_playable(chapter, local_chunks)]

        def blocks_held(work_id: str) -> dict:
            # A partial download, counted only while it stands
            # still. Closing the app used to erase every trace of
            # hours on a bad connection: the blocks stayed on disk
            # but the card said "available on the network", and no
            # door removed them, so abandoned partials could lock
            # the shelf for good. Same count the download itself
            # keeps (distinct audio blocks of the hash-proven
            # manifest here, presence in this poll's one snapshot
            # -- no new enumeration, no rehash). Never a number
            # while downloading: the works list is in the interface
            # repaint key, and the moving count already rides the
            # download line updated in place.
            manifest = (local_manifest(work_id)
                        if work_id in local_manifests
                        and work_id not in downloading_ids else None)
            if manifest is None:
                return {"chunks_held": None, "chunks_total": None}
            wanted = {chunk for chapter in manifest.chapters
                      for chunk in chapter.chunk_hashes}
            return {"chunks_held": len(wanted & local_chunks),
                    "chunks_total": len(wanted)}

        def split_parts(work_id: str) -> bool:
            # Derived, never a manifest field: sequential parte-N
            # ids are a split file, so the interface can say "parts"
            # instead of pretending the author wrote sixty chapters.
            manifest = local_manifest(work_id)
            return bool(manifest and len(manifest.chapters) >= 2
                        and all(c.id == f"parte-{i}" for i, c in
                                enumerate(manifest.chapters, 1)))

        def declared(work_id: str) -> dict:
            return _declared_fields(local_manifest(work_id))

        probe_budget = [8]  # new chapters measured per poll

        def durations(work_id: str) -> dict:
            # Measured here or unknown (a catalog names no
            # duration); a total only when every chapter is known.
            manifest = local_manifest(work_id)
            measured = [self._chapter_duration(
                            chapter, local_chunks, probe_budget)
                        for chapter in manifest.chapters] \
                if manifest else []
            known = [s for s, _e, _f in measured if s]
            return {
                "duration_seconds": round(sum(known), 3)
                if known and len(known) == len(measured) else None,
                "duration_estimated": any(e for s, e, _f in measured
                                          if s),
                "chapter_durations": [s for s, _e, _f in measured],
                # Measured from the local bytes in the same probe,
                # never the manifest (it names no codec) and never
                # a peer: null until this device holds and has
                # measured the chapter, so the player guesses
                # nothing and an older app simply sends no field.
                "chapter_formats": [f for _s, _e, f in measured],
            }

        own_manifests = {}
        for work_id in own_ids:
            if work_id in hidden:
                continue  # directly blocked: hidden even when own
            manifest = self._manifest_of(work_id)
            if manifest:
                own_manifests[work_id] = manifest
                manifest_cache[work_id] = manifest
        for work_id, manifest in own_manifests.items():
            works[work_id] = {
                "work_id": work_id, "title": manifest.title,
                "author": manifest.author, "language": manifest.language,
                "license": manifest.license,
                "total_size_bytes": manifest.total_size_bytes,
                "chapter_count": len(manifest.chapters),
                "curator": self.public_key or "",
                "curator_name": self.curator_name(), "trust": "own",
                "local": is_local(work_id),
                "transcript_chapters": transcript_chapters(work_id),
                "playable_chapters": playable_chapters(work_id),
                    "split_parts": split_parts(work_id),
                **blocks_held(work_id),
                **durations(work_id), **declared(work_id),
                "pinned": work_id in pinned or True,
                "first_seen": first_seen.get(work_id),
            }
        for public_key, raw in catalogs:
            trust = self.curator_trust(public_key)
            if trust == "blocked":
                continue
            catalog = self._catalog_parsed(public_key, raw)
            if catalog is None:
                continue
            # Every accepted entry is visible. The anti-abuse bounds
            # live at ingest (at most MAX_CATALOG_ENTRIES signed
            # entries per catalog, MAX_KNOWN_CATALOGS catalogs,
            # MAX_CATALOG_BYTES each, per-round budgets); a second,
            # smaller slice here used to make works past the 500th
            # of a legitimate catalog vanish without a word, even
            # for a curator the user chose to follow.
            for entry in catalog.entries:
                if entry.work_id in blocked_works:
                    continue
                if entry.work_id in works:
                    continue
                proven = local_manifest(entry.work_id)
                # A signed entry can lie; the hash-proven manifest,
                # once here, is the work's own word for what it is.
                works[entry.work_id] = {
                    "work_id": entry.work_id,
                    "title": proven.title if proven else entry.title,
                    "author": proven.author if proven else entry.author,
                    "language": proven.language if proven
                    else entry.language,
                    "license": proven.license if proven else entry.license,
                    "total_size_bytes": entry.total_size_bytes,
                    "chapter_count": entry.chapter_count,
                    "curator": public_key,
                    "curator_name": _display_curator_name(
                        catalog.curator_name, public_key),
                    "trust": trust,
                    "local": is_local(entry.work_id),
                    "transcript_chapters":
                        transcript_chapters(entry.work_id),
                    "playable_chapters":
                        playable_chapters(entry.work_id),
                    "split_parts": split_parts(entry.work_id),
                    **blocks_held(entry.work_id),
                    **durations(entry.work_id),
                    **declared(entry.work_id),
                    "pinned": entry.work_id in pinned,
                    "first_seen": first_seen.get(entry.work_id),
                }
        # Downloaded works whose catalog aged out stay visible/local,
        # unless their curator was blocked after the download.
        for work_id in downloaded_ids:
            if work_id in works or work_id in hidden:
                continue
            manifest = self._manifest_of(work_id)
            if manifest:
                manifest_cache[work_id] = manifest
                works[work_id] = {
                    "work_id": work_id, "title": manifest.title,
                    "author": manifest.author,
                    "language": manifest.language,
                    "license": manifest.license,
                    "total_size_bytes": manifest.total_size_bytes,
                    "chapter_count": len(manifest.chapters),
                    "curator": "", "curator_name": "",
                    "trust": "bundle"
                    if work_id in self.bundle_works else "followed",
                    "local": is_local(work_id),
                    "transcript_chapters":
                        transcript_chapters(work_id),
                    "playable_chapters": playable_chapters(work_id),
                    "split_parts": split_parts(work_id),
                    **blocks_held(work_id),
                    **durations(work_id), **declared(work_id),
                    "pinned": work_id in pinned,
                    "first_seen": first_seen.get(work_id),
                }
        order = {"own": 0, "bundle": 1, "followed": 2, "new": 3}
        return sorted(works.values(),
                      key=lambda w: (order.get(w["trust"], 3),
                                     w["author"].casefold(),
                                     w["title"].casefold()))

    # -- download: verified, resumable, multi-peer, relay fallback ---------

    def _catalog_entries_for(self, wanted: set[str], *,
                             skip_blocked: bool = False) -> dict:
        """Current catalog entries for just these ids, one pass.

        ``work_id -> (curator key, catalog, entry)``, the first
        entry each id has in the catalogs this device holds now,
        parsed through the same cache the poll uses. One pass
        over every catalog indexing only the ids asked for, never
        a search per id: two hundred waiting asks against two
        hundred catalogs is the classic quadratic a poll must not
        grow. A blocked curator's entry is skipped when the
        caller says so (a tap captures no portrait from a catalog
        the person refused); kept otherwise, because an entry
        that still exists but is excluded from the list by a
        block is evidence the card should name, not an absence
        to pretend -- though a non-blocked curator offering the
        same work later in the pass wins over the blocked hit.
        """
        found: dict[str, tuple] = {}
        if not wanted:
            return found
        for public_key, raw in self._catalogs_snapshot():
            blocked = self.curator_trust(public_key) == "blocked"
            if blocked and skip_blocked:
                continue
            catalog = self._catalog_parsed(public_key, raw)
            if catalog is None:
                continue
            for entry in catalog.entries:
                if entry.work_id not in wanted:
                    continue
                held = found.get(entry.work_id)
                if held is None or (not blocked and self.curator_trust(
                        held[0]) == "blocked"):
                    found[entry.work_id] = (public_key, catalog, entry)
            if skip_blocked and len(found) == len(wanted):
                break
        return found

    def _peer_addresses_for(self, work_id: str) -> list[dict]:
        """Peer records to try for a work: curator first, then mesh."""
        curator = ""
        for public_key, raw in self._catalogs_snapshot():
            entries = raw.get("entries") or []
            if any(isinstance(e, dict) and e.get("work_id") == work_id
                   for e in entries):
                curator = public_key
                break
        if not curator:
            # The catalogs no longer say; the portrait saved at
            # the tap still names whose shelf it was. An ordering
            # hint only, and only while that curator is not
            # blocked: no new trust, bytes verified by hash as
            # always, every non-blocked peer still a candidate.
            with self._lock:
                source = (self._download_intents.get(work_id)
                          or {}).get("source") or {}
            hint = source.get("curator") or ""
            if hint and self.curator_trust(hint) != "blocked":
                curator = hint
        records = [r for r in self._peers_snapshot()
                   if r.get("address")
                   and self.curator_trust(
                       r.get("public_key") or "") != "blocked"]
        records.sort(key=lambda r: (
            r.get("public_key") != curator,
            int(r.get("failures") or 0),
            -(r.get("last_ok") or 0)))
        return records

    def _relay_targets_for(self, work_id: str) -> list[tuple[str, str]]:
        """(relay, public_key) pairs that might carry this work."""
        targets: list[tuple[str, str]] = []
        curator = ""
        for public_key, raw in self._catalogs_snapshot():
            entries = raw.get("entries") or []
            if any(isinstance(e, dict) and e.get("work_id") == work_id
                   for e in entries):
                curator = public_key
                break
        records = self._peers_snapshot()
        records.sort(key=lambda r: r.get("public_key") != curator)
        for record in records:
            announcement = record.get("announcement") or {}
            relay = announcement.get("relay") or ""
            public_key = record.get("public_key") or ""
            if public_key and \
                    self.curator_trust(public_key) == "blocked":
                continue
            if relay and self._relay_usable(relay) and public_key and \
                    (relay, public_key) not in targets:
                targets.append((relay, public_key))
        return targets

    def _store_fetched_manifest(self, work_id: str,
                                manifest: WorkManifest) -> None:
        """Store a fetched manifest, billed to the shelf cap.

        Manifests were the one writer never billed at all: small
        each, but a shelf at the cap kept growing one work at a
        time. A refusal is the person's to see, in Portuguese,
        never a peer failure to retry against the next address.
        """
        size = len(canonical_json(manifest.to_dict()))
        try:
            held = (self.root / "node" / "manifests"
                    / f"{work_id}.json").stat().st_size
        except OSError:
            held = 0
        self._prune_unpinned(needed=max(0, size - held))
        reservation = self._reserve_disk(max(0, size - held))
        if reservation is None:
            raise NetworkError(
                "Não há espaço reservado para esta obra na "
                "prateleira da rede (o limite é de 2 GB). Remova "
                "obras baixadas que você não quer guardar e tente "
                "de novo.", code="manifest_no_space")
        with reservation:
            with reservation.landing(size - held):
                self.store.put_manifest(work_id, manifest.to_dict())

    def work_details(self, work_id: str) -> dict:
        """The hash-proven manifest behind one tap, before any audio.

        No catalog field was added for this: an old node silently
        drops a whole curator over one unknown key, and the manifest
        already travels, bound to the work id itself, for kilobytes.
        Budgeted like a tap, not a download -- curator first, at most
        ``PEERS_PER_ROUND`` holders dialed, ``DETAILS_WALL_SECONDS``
        of wall for everything, relays inside it -- and stored only
        if it fits without pruning: curiosity never deletes audio.
        A full shelf keeps it for the session and promises no more.
        Already here answers offline; off, blocked, nobody serving
        and answers that fail their hash each say so, with a stable
        code the interface rewords. Nothing is fetched without the
        tap, so interest is revealed to at most those holders, only
        when the person asked.
        """
        if not _HEX64.match(work_id or ""):
            raise NetworkError("Obra inválida.", code="work_invalid")
        if work_id in self._serving_blocked_ids():
            raise NetworkError(
                "Esta obra está bloqueada por você.",
                code="details_blocked")
        local = self._manifest_of(work_id)
        if local is not None:
            return self._details_payload(local, stored=True)
        held = self._details_manifests.get(work_id)
        if held is not None:
            return self._details_payload(held, stored=False)
        if not self.config["enabled"]:
            raise NetworkError(
                "A rede está desligada. Ligue \u201cConectar à "
                "rede\u201d para buscar os detalhes desta obra.",
                code="details_off")
        with self._lock:
            if work_id in self._details_inflight:
                raise NetworkError(
                    "Os detalhes desta obra já estão sendo buscados; "
                    "aguarde um instante.", code="details_busy")
            self._details_inflight.add(work_id)
        try:
            deadline = time.monotonic() + DETAILS_WALL_SECONDS
            refused = False
            dialed = 0
            for record in self._peer_addresses_for(work_id):
                remaining = deadline - time.monotonic()
                if dialed >= PEERS_PER_ROUND or remaining <= 0:
                    break
                address = record["address"]
                if not address_allowed(
                        address,
                        allow_private=bool(record.get("allow_private")),
                        resolve=True):
                    continue
                dialed += 1
                try:
                    # The read deadline is four socket timeouts, so
                    # a quarter of what is left can never outlive
                    # the tap; three seconds keeps dead holders from
                    # eating the whole wall one at a time.
                    raw = fetch_manifest(
                        address, work_id,
                        timeout=max(0.2, min(3.0, remaining / 4)))
                    manifest = WorkManifest.from_dict(raw)
                    if manifest.work_id != work_id:
                        refused = True
                        continue
                except ValueError:
                    refused = True  # substituted, oversize, hostile
                    continue
                except Exception:
                    continue
                return self._keep_details(work_id, manifest)
            # Relays carry the same count cap as direct holders:
            # fast refusals must not reveal this work id to every
            # relay known, and enumerating them (DNS included)
            # never starts after the tap's wall already fell.
            relay_targets = (self._relay_targets_for(work_id)
                             if deadline - time.monotonic() > 0 else [])
            relayed = 0
            for relay, public_key in relay_targets:
                remaining = deadline - time.monotonic()
                if relayed >= PEERS_PER_ROUND or remaining <= 0:
                    break
                relayed += 1
                try:
                    body = _http_get(
                        relay, f"/relay/fetch/{public_key}"
                               f"/manifests/{work_id}",
                        cap=1024 * 1024,
                        # Four socket timeouts of deadline here too.
                        timeout=max(0.2, min(8.0, remaining / 4)),
                        stop=self._stop)
                    manifest = WorkManifest.from_dict(
                        _loads(body.decode("utf-8")))
                    if manifest.work_id != work_id:
                        refused = True
                        continue
                except ValueError:
                    refused = True
                    continue
                except Exception:
                    continue
                return self._keep_details(work_id, manifest)
            if refused:
                raise NetworkError(
                    "Quem respondeu mandou detalhes que não conferem "
                    "com o código desta obra, então nada foi guardado. "
                    "Tente de novo mais tarde.", code="details_refused")
            raise NetworkError(
                "Ninguém que guarda esta obra respondeu agora — o "
                "download também esperaria. Tente de novo mais tarde "
                "ou peça para a pessoa ligar o VOX dela.",
                code="details_unavailable")
        finally:
            with self._lock:
                self._details_inflight.discard(work_id)

    def _keep_details(self, work_id: str,
                      manifest: WorkManifest) -> dict:
        # Stored only if it fits as things stand -- _prune_unpinned
        # is the download's right, never a details tap's. Stored,
        # the download reuses it and this node serves it onward.
        size = len(canonical_json(manifest.to_dict()))
        reservation = self._reserve_disk(size)
        if reservation is None:
            # Session curiosity is bounded too: at most
            # DETAILS_SESSION_MAX manifests, oldest out first.
            while len(self._details_manifests) >= DETAILS_SESSION_MAX:
                self._details_manifests.pop(
                    next(iter(self._details_manifests)))
            self._details_manifests[work_id] = manifest
            return self._details_payload(manifest, stored=False)
        with reservation:
            with reservation.landing(size):
                self.store.put_manifest(work_id, manifest.to_dict())
        return self._details_payload(manifest, stored=True)

    @staticmethod
    def _details_payload(manifest: WorkManifest, *, stored: bool) -> dict:
        chapters = manifest.chapters[:DETAILS_CHAPTERS_SHOWN]
        return {
            **_declared_fields(manifest),
            "work_id": manifest.work_id, "stored": stored,
            "chapters_truncated":
                len(manifest.chapters) > len(chapters),
            "chapters": [{
                "title": c.title, "size_bytes": c.size_bytes,
                "declared_duration_seconds": _declared_seconds(
                    c.duration_seconds, c.size_bytes),
                "transcript_declared": bool(c.transcript_hash),
            } for c in chapters],
        }

    def _wait_for_source(self, work_id: str, seconds: float) -> None:
        """One cancellable pause, said on the card while it lasts."""
        with self._lock:
            state = self._downloads.get(work_id)
            if state is not None:
                state["source_waiting"] = True
        try:
            deadline = time.monotonic() + seconds
            while True:
                self._raise_if_cancelled(work_id)
                if self._stop.is_set():
                    raise NetworkError(
                        "A rede foi desligada e o download parou. "
                        "O que já baixou ficou guardado; ligue a "
                        "rede e baixe de novo para continuar de "
                        "onde parou.", code="download_network_off")
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return
                signal = self._download_cancel.get(work_id)
                (signal or self._stop).wait(min(0.25, remaining))
        finally:
            with self._lock:
                state = self._downloads.get(work_id)
                if state is not None:
                    state["source_waiting"] = False

    def _ask_sources(self, work_id: str, order: list, ask, *,
                     wait: bool = True, on_failure=None):
        """Ask sources in order; a busy one is waited out, bounded.

        Returns ``(key, result, busy_seen)``, key None when nobody
        served.  A source that asked for a pause stays pending
        until its own pause ends -- never re-asked early because a
        neighbour's shorter pause ended first, and never holding a
        free source behind it.  Waits and total waiting are capped
        (see SOURCE_BUSY_*); a wait the budget cannot finish is not
        started.  ``wait=False`` (optional words) records the busy
        answer and moves on at once.
        """
        pending, ready, refusals = list(order), {}, {}
        waits, waited, busy_seen = 0, 0.0, False
        # An automatic download rides inside a sync round: one
        # pause per block, then the next round resumes it -- a
        # source busy forever must not hold the round hostage.
        # A download the person asked for gets the full budget.
        attempt = self._attempt_sources.get(work_id) or {}
        max_waits = 1 if attempt.get("automatic") \
            else SOURCE_BUSY_MAX_WAITS

        def spent() -> bool:
            # Automatic only: no verified progress inside its wall.
            # Checked before asking, so one request already in
            # flight may finish past it -- the bound is the wall
            # plus that one request, never a catalog of them.
            deadline = attempt.get("deadline")
            return bool(deadline) and time.monotonic() >= deadline

        while pending:
            if spent():
                if attempt.get("optional"):
                    # Words never defer the audio they ride beside.
                    return None, None, busy_seen
                raise _AutoBudgetSpent()
            now = time.monotonic()
            due = [k for k in pending if ready.get(k, 0.0) <= now]
            if not due:
                delay = min(ready[k] for k in pending) - now
                if waits >= max_waits or \
                        waited + delay > SOURCE_BUSY_TOTAL_SECONDS:
                    break
                self._wait_for_source(work_id, delay)
                waits += 1
                waited += delay
                if attempt.get("deadline"):
                    # A pause a source asked for is not silence:
                    # waiting it out never spends the progress wall.
                    attempt["deadline"] += delay
                continue
            for key in due:
                self._raise_if_cancelled(work_id)
                if self._stop.is_set() or \
                        not self.config["enabled"]:
                    # The one dialing gate, re-asked before every
                    # source: every caller is a download (manifest,
                    # audio, words), none is offline by design, and
                    # switching off -- or closing, enabled still on
                    # with _stop set -- between sources means the
                    # next one is never dialed. Words read this as
                    # the optional refusal they already handle.
                    raise NetworkError(
                        "A rede foi desligada e o download parou. "
                        "O que já baixou ficou guardado; ligue a "
                        "rede e baixe de novo para continuar de "
                        "onde parou.", code="download_network_off")
                if spent():
                    if attempt.get("optional"):
                        return None, None, busy_seen
                    raise _AutoBudgetSpent()
                started = time.monotonic()
                try:
                    return key, ask(key), busy_seen
                except _DownloadCancelled:
                    raise
                except Exception as exc:
                    delay = _busy_delay(exc, refusals.get(key, 0))
                    if on_failure is not None:
                        on_failure(key, delay is not None,
                                   time.monotonic() - started)
                    if delay is None or not wait:
                        busy_seen |= delay is not None
                        pending.remove(key)
                    else:
                        busy_seen = True
                        refusals[key] = refusals.get(key, 0) + 1
                        ready[key] = time.monotonic() + delay
        return None, None, busy_seen

    @staticmethod
    def _source_busy_error() -> NetworkError:
        return NetworkError(
            "O aparelho que tem esta obra pediu para esperar um "
            "pouco e continuou ocupado, então parei por agora. "
            "O que já baixou ficou guardado; tente de novo mais "
            "tarde e continua de onde parou.",
            code="download_source_busy")

    def _fetch_manifest_anywhere(self, work_id: str) -> WorkManifest:
        local = self._manifest_of(work_id)
        if local is not None:
            return local
        sources: dict[tuple, tuple] = {}
        for record in self._peer_addresses_for(work_id):
            address = record["address"]
            if address_allowed(
                    address,
                    allow_private=bool(record.get("allow_private")),
                    resolve=True):
                sources.setdefault(("peer", address), (address, ""))
        for relay, public_key in self._relay_targets_for(work_id):
            sources.setdefault(("relay", relay, public_key),
                               (relay, public_key))

        def ask(key):
            address, public_key = sources[key]
            if key[0] == "relay":
                raw = _loads(_http_get(
                    address, f"/relay/fetch/{public_key}"
                             f"/manifests/{work_id}",
                    cap=1024 * 1024, timeout=35,
                    stop=self._stop).decode("utf-8"))
            else:
                raw = fetch_manifest(address, work_id,
                                     timeout=FETCH_TIMEOUT)
            manifest = WorkManifest.from_dict(raw)
            if manifest.work_id != work_id:
                raise ValueError("manifest is not this work")
            return manifest

        _key, manifest, busy = self._ask_sources(
            work_id, list(sources), ask)
        if manifest is not None:
            # A disk refusal is the person's to see, never a peer
            # failure retried against the next address.
            self._store_fetched_manifest(work_id, manifest)
            return manifest
        if busy:
            raise self._source_busy_error()
        raise NetworkError(
            "Nenhum aparelho ligado está servindo esta obra agora. "
            "O catálogo dela já chegou até você; o áudio baixa quando "
            "alguém que o guarda estiver online. Tente de novo mais "
            "tarde ou peça para a pessoa ligar o VOX dela.",
            code="download_no_source_catalog")

    def _fetch_chunk_anywhere(self, chunk_hash: str, work_id: str,
                              records: list[dict]) -> bytes:
        # One attempt remembers its sources, relays included:
        # hash-verified servers first (most recent first), fresh
        # in plain order, slow failures last. Optional words skip
        # the slow; required audio never does, one may be the only
        # holder. Fast failure cools nobody. No attempt, no memory:
        # directs, then relays, caller's list untouched. A source
        # that asked for a pause (429/503) is waited out inside
        # _ask_sources and asked again for this same block --
        # verified blocks are never re-asked, because the download
        # only ever asks for what is missing.
        self._raise_if_cancelled(work_id)
        attempt = self._attempt_sources.get(work_id)
        sources: dict[tuple, list] = {}
        for record in records:
            address = record["address"]
            known = sources.setdefault(("peer", address),
                                       [address, "", False])
            known[2] |= bool(record.get("allow_private"))
        # Fresh every call, so a relay appearing mid-download
        # counts; duplicates are asked once, and a broken relay
        # list never blocks a direct peer that would have served.
        try:
            relays = self._relay_targets_for(work_id)
        except Exception:
            relays = []
        for relay, public_key in relays:
            sources.setdefault(("relay", relay, public_key),
                               [relay, public_key, False])
        proven = attempt["proven"] if attempt else []
        slow = attempt["slow"] if attempt else set()
        order = ([key for key in proven
                  if key in sources and key not in slow]
                 + [key for key in sources
                    if key not in proven and key not in slow]
                 + ([] if attempt and attempt["optional"] else
                    [key for key in sources if key in slow]))

        def ask(key):
            address, public_key, private = sources[key]
            if key[0] == "relay":
                body = _http_get(
                    address, f"/relay/fetch/{public_key}"
                             f"/chunks/{chunk_hash}",
                    cap=4 * 1024 * 1024, timeout=35,
                    stop=self._stop)
                if hashlib.sha256(body).hexdigest() != chunk_hash:
                    raise ValueError("relay bytes fail their hash")
                return body
            # Checked only when dialed (it may resolve a name),
            # never for every peer on every chunk.
            if not address_allowed(address, allow_private=private,
                                   resolve=True):
                raise ValueError("address not allowed")
            return fetch_chunk(address, chunk_hash,
                               timeout=FETCH_TIMEOUT)

        def failed(key, busy, elapsed):
            # A pause is not slowness: the busy source answered.
            if attempt is not None and not busy and \
                    elapsed >= SLOW_SOURCE_SECONDS:
                slow.add(key)

        key, body, busy = self._ask_sources(
            work_id, order, ask,
            wait=not (attempt and attempt["optional"]),
            on_failure=failed)
        if key is None:
            if busy:
                raise self._source_busy_error()
            raise NetworkError(
                "Nenhum aparelho ligado está servindo esta obra "
                "agora. O que já baixou ficou guardado e a próxima "
                "tentativa continua de onde parou.",
                code="download_no_source_partial")
        if attempt is not None:
            slow.discard(key)
            if key in proven:
                proven.remove(key)
            proven.insert(0, key)
        return body

    def _disk_used_bytes(self) -> int:
        """Real bytes this shelf occupies: chunks/manifests plus the
        materialized chapter files the player reads.

        Dot-files beside the chapters are not shelf bytes: a
        materialization temporary is the chapter in progress,
        already counted as its writer's reservation, and a proof
        sidecar is bounded metadata like the catalogs and state
        outside this cap. A scan also refreshes the shared account,
        and holds the account lock while it walks: a scan that
        started before a write landed and finished after it would
        otherwise cache a total missing that write, and the next
        reservation would approve room that is not there. Writers
        already writing finish their file; their landing sees the
        new generation and drops the cache instead of trusting it.
        """
        with self._disk_lock:
            total = self.store.stored_bytes()
            try:
                for path in self.audio_dir.rglob("*"):
                    if path.is_file() \
                            and not path.name.startswith("."):
                        try:
                            total += path.stat().st_size
                        except OSError:
                            pass
            except OSError:
                pass
            self._disk_used_cache = total
            self._disk_scan_generation += 1
            return total

    def _reserve_disk(self, needed: int) -> _DiskReservation | None:
        """Claim ``needed`` shelf bytes, or None if they do not fit.

        Atomic against the disk plus every reservation in flight,
        so concurrent writers can never each pass a measurement
        that only holds one of them. The cached disk total is kept
        current by accounted writes; before refusing, the disk is
        scanned again, so room freed outside the account (a removal
        by hand, another tool) is given back instead of denied.
        """
        needed = max(0, int(needed))
        with self._disk_lock:
            if needed:
                scanned = self._disk_used_cache is None
                used = self._disk_used_bytes() if scanned \
                    else self._disk_used_cache
                if used + self._disk_reserved + needed \
                        > MAX_STORE_BYTES and not scanned:
                    used = self._disk_used_bytes()
                if used + self._disk_reserved + needed \
                        > MAX_STORE_BYTES:
                    return None
                self._disk_reserved += needed
            return _DiskReservation(self, needed)

    def _extend_disk(self, reservation: _DiskReservation,
                     needed: int) -> bool:
        """Top a held reservation up to ``needed``, if the room fits.

        An add by hand hands materialization the room it reserved
        for the playable copy; only a chapter that needs more than
        that (a stray file beside it, say) asks the account again,
        for the difference alone.
        """
        extra = max(0, int(needed)) - reservation.remaining
        if extra <= 0:
            return True
        more = self._reserve_disk(extra)
        if more is None:
            return False
        with self._disk_lock:
            reservation.remaining += more.remaining
            more.remaining = 0
        return True

    def _disk_effective_bytes(self) -> int:
        """Disk bytes plus room writers in flight already hold."""
        with self._disk_lock:
            used = self._disk_used_cache
            if used is None:
                used = self._disk_used_bytes()
            return used + self._disk_reserved

    def _disk_status(self) -> dict:
        """Used, held and limit, for the person deciding.

        The cap's own measure, from its own account: stored blocks
        and manifests plus the playable copies (about twice the
        audio a card badge shows), the room writers in flight hold
        named apart from bytes really on disk, and the limit
        itself. Catalogs, state and proof sidecars are bounded
        metadata outside this cap, so they are outside these
        numbers too. The cached total the account keeps current
        answers the poll; a scan happens once when there is no
        total yet (start, a deletion), never per poll.
        """
        with self._disk_lock:
            used = self._disk_used_cache
            if used is None:
                used = self._disk_used_bytes()
            return {"used_bytes": used,
                    "reserved_bytes": self._disk_reserved,
                    "limit_bytes": MAX_STORE_BYTES}

    def _playable_copy_room(self, manifest) -> int:
        """Net shelf bytes materializing this work can still need.

        Per chapter, never the total minus everything held: a
        stale oversize file beside one chapter must not pay for
        another chapter that is missing whole. A chapter already
        here at its true size asks nothing; one a rebuild replaces
        asks only its growth, exactly as materialization bills it.
        """
        # The identity once, outside the loop (see _bundle_room):
        # per chapter and extension it rehashed the whole manifest,
        # so a big book paid minutes before its first byte.
        work_id = manifest.work_id
        room = 0
        for index, chapter in enumerate(manifest.chapters):
            held = 0
            for ext in self._AUDIO_EXTENSIONS:
                try:
                    held += (self.audio_dir / work_id
                             / f"{index}{ext}").stat().st_size
                except OSError:
                    pass
            room += max(0, chapter.size_bytes - held)
        return room

    def _disk_forget_cache(self) -> None:
        """Drop the cached disk total after bytes were deleted."""
        with self._disk_lock:
            self._disk_used_cache = None

    def _cleanup_fetched(self, work_id: str,
                         fetched: list[str]) -> None:
        """Remove chunks fetched in an aborted attempt.

        Chunks another local work also references stay; only the
        partial material of the aborted work goes, so a lying or
        oversize manifest cannot leave the disk filled behind it.
        """
        if not fetched:
            return
        referenced: set[str] = set()
        for other_id in self.store.manifest_ids():
            if other_id == work_id:
                continue
            manifest = self._manifest_of(other_id)
            if manifest:
                for chapter in manifest.chapters:
                    referenced.update(chapter.chunk_hashes)
                    if chapter.transcript_hash:
                        referenced.add(chapter.transcript_hash)
        for chunk_hash in fetched:
            if chunk_hash not in referenced:
                (self.root / "node" / "chunks"
                 / chunk_hash).unlink(missing_ok=True)
        self._blocked_chunk_cache = None
        self._disk_forget_cache()

    def _raise_if_cancelled(self, work_id: str) -> None:
        signal = self._download_cancel.get(work_id)
        if signal is not None and signal.is_set():
            raise _DownloadCancelled()

    def _auto_progress(self, work_id: str) -> None:
        attempt = self._attempt_sources.get(work_id)
        if attempt is not None and attempt.get("deadline"):
            attempt["deadline"] = time.monotonic() \
                + AUTO_NO_PROGRESS_SECONDS

    def cancel_download(self, work_id: str) -> dict:
        """Ask a download in flight to stop; clean no-op otherwise.

        Cooperative, never a killed thread: the download checks its
        own signal between chunks, between peers, before writing a
        chunk that just arrived, and before materializing, so no
        half-written state is possible. The one request already in
        flight finishes or times out first -- the state says
        "cancelling" until the download really stops, then
        "cancelled", never an error and never a work faked complete.

        Cancelling keeps every chunk already verified (the resume
        semantics an interrupted download always had), writes no
        tombstone, and touches nothing else: a work already complete
        or pinned stays exactly as it was, another work's download
        never notices, and the same work can be downloaded again by
        name at any time. What it does refuse is the automatic path
        undoing the choice: a followed curator's work cancelled by
        hand is not auto-downloaded again this session.

        A remembered ask is cancelled the same way whether it is
        running, queued, paused or waiting out a retry: the intent
        is deleted first, under the lock, so an attempt ending at
        that very moment finds nothing to update and can never
        resurrect it -- cancel always wins the race.
        """
        if not _HEX64.match(work_id or ""):
            raise NetworkError("Obra inválida.", code="work_invalid")
        with self._lock:
            asked = self._download_intents.pop(work_id, None)
            signal = self._download_cancel.get(work_id)
            running = work_id in self._downloading \
                and signal is not None
            if not running and asked is None:
                return {"work_id": work_id, "cancelling": False}
            if running:
                signal.set()
                state = self._downloads.get(work_id)
                if state is not None:
                    state["cancelling"] = True
            self._auto_download_declined.add(work_id)
            if asked is not None:
                self._save_state(force=True)
        self._intent_wake.set()
        answer = {"work_id": work_id, "cancelling": running}
        if asked is not None:
            answer["intent_removed"] = True
        return answer

    def pause_download(self, work_id: str) -> dict:
        """Set a remembered ask aside; the blocks and ask stay.

        Pausing is not cancelling: nothing is declined for the
        automatic path, no tombstone is written, and tapping
        download again resumes the same ask. A download in flight
        stops cooperatively through its own signal -- the intent
        is marked paused first, under the lock, so the attempt
        ending at that moment reads "paused", never an error to
        retry. A work nobody asked for answers cleanly.
        """
        if not _HEX64.match(work_id or ""):
            raise NetworkError("Obra inválida.", code="work_invalid")
        with self._lock:
            intent = self._download_intents.get(work_id)
            if intent is None:
                return {"work_id": work_id, "paused": False}
            intent["state"] = "paused"
            intent["next_try_at"] = None
            signal = self._download_cancel.get(work_id)
            running = work_id in self._downloading \
                and signal is not None
            if running:
                signal.set()
            self._save_state(force=True)
        self._intent_wake.set()
        return {"work_id": work_id, "paused": True,
                "stopping": running}

    def download_work(self, work_id: str, *,
                      _automatic: bool = False,
                      _allow_eviction: bool = True,
                      _intent_seq: int | None = None) -> dict:
        """Download (or resume) a work, verifying every chunk.

        Chunks already held are skipped, so an interrupted download
        resumes; each missing chunk is tried against the sources
        this attempt proved first, then fresh peers and relays,
        slow ones last, so the origin switching off mid-download
        is survivable whenever another holder is online.

        The disk cap is enforced on real bytes as they are written,
        never on the manifest's declared size alone: a manifest
        that declares 10 bytes and delivers gigabytes aborts, its
        partial chunks are cleaned up, and the error is plain
        Portuguese. Whatever happens -- cap, disk full, corrupt
        chunk, network switched off -- the download state always
        leaves "downloading" (``finally`` semantics), so the
        interface can never stick on "baixando". A download the
        user cancels (``cancel_download``) stops cooperatively and
        returns ``{"cancelled": True}`` instead of raising: the
        verified chunks stay for resume, nothing is pinned, and the
        work is never presented as complete.
        """
        if not _HEX64.match(work_id or ""):
            raise NetworkError("Obra inválida.", code="work_invalid")

        def ask_still_stands() -> None:
            # An attempt the queue started runs only for the exact
            # ask it was started for: cancelled, paused, removed or
            # replaced by a newer tap in the meantime, it stops
            # before touching anything -- before clearing a
            # removal, before dialing, before registering.
            if _intent_seq is None:
                return
            with self._lock:
                intent = self._download_intents.get(work_id)
                if intent is None or intent["seq"] != _intent_seq \
                        or intent["state"] != "wanted":
                    raise _DownloadCancelled()

        ask_still_stands()
        if work_id in self._serving_blocked_ids():
            raise NetworkError("Esta obra está bloqueada por você.",
                               code="download_blocked")
        if _automatic:
            with self._lock:
                refused = work_id in self.removed_works or \
                    work_id in self._auto_download_declined
            if refused:
                # Removed or cancelled while the round was walking:
                # the person's word, re-asked at this door, not
                # only in the round's snapshot.
                raise NetworkError("Obra recusada neste aparelho.",
                                   code="work_refused_here")
        else:
            # Asking for it by name outranks an earlier removal.
            self._clear_removed(work_id)
        with self._lock:
            if work_id in self._downloading:
                raise NetworkError(
                    "Esta obra já está baixando; aguarde terminar.",
                    code="download_busy")
            ask_still_stands()  # re-asked under the same lock
            if _automatic and work_id in self._download_intents:
                # Asked for while the round was walking here: the
                # person's queue carries it, with their consent.
                raise NetworkError("Obra pedida neste aparelho.",
                                   code="work_asked_here")
            self._downloading.add(work_id)
            self._download_cancel[work_id] = threading.Event()
            self._attempt_sources[work_id] = {
                "proven": [], "slow": set(), "optional": False,
                "automatic": _automatic,
                # The no-progress wall, automatic downloads only: a
                # work the person asked for waits as long as they do.
                "deadline": time.monotonic()
                + AUTO_NO_PROGRESS_SECONDS if _automatic else None}
            if not _automatic:
                self._auto_retry.pop(work_id, None)
            # A download that really starts outranks an earlier
            # cancel. The automatic path skips declined works before
            # calling, so this only ever clears a person's own
            # renewed ask -- and only once registration succeeded,
            # never for a refused second download of the same work.
            self._auto_download_declined.discard(work_id)
            self._downloads[work_id] = {
                "done": 0, "total": 0, "error": None,
                "finished": False, "cancelling": False,
                "cancelled": False, "source_waiting": False,
                "deferred": False}
        fetched: list[str] = []
        cancelled = False
        deferred = False
        reservation = None
        try:
            if not self.config["enabled"] and \
                    not self.work_complete(work_id):
                raise NetworkError(
                    "A rede está desligada. Ligue “Conectar à rede” "
                    "para baixar esta obra.",
                    code="download_network_off")
            manifest = self._fetch_manifest_anywhere(work_id)
            self._auto_progress(work_id)
            # A cancel tapped while the manifest was travelling
            # stops here, before a single chunk is asked for.
            self._raise_if_cancelled(work_id)
            if manifest.total_size_bytes > MAX_WORK_BYTES:
                raise NetworkError(
                    "Esta obra é grande demais para baixar.",
                    code="download_invalid")
            for chapter in manifest.chapters:
                if chapter.size_bytes > \
                        len(chapter.chunk_hashes) * MAX_CHUNK_BYTES:
                    raise NetworkError(
                        "O tamanho anunciado desta obra não confere "
                        "com os blocos dela; o download foi recusado.",
                        code="download_invalid")
            wanted = list(dict.fromkeys(
                chunk for chapter in manifest.chapters
                for chunk in chapter.chunk_hashes))
            records = self._peer_addresses_for(work_id)
            done = sum(1 for chunk in wanted
                       if self.store.has_chunk(chunk))
            with self._lock:
                self._downloads[work_id].update(
                    {"done": done, "total": len(wanted)})
            # Real audio bytes already held for this work count
            # against its declared size from the start.
            audio_seen = 0
            existing_sizes: dict[str, int] = {}
            for chunk_hash in wanted:
                path = self.root / "node" / "chunks" / chunk_hash
                try:
                    existing_sizes[chunk_hash] = path.stat().st_size
                    audio_seen += existing_sizes[chunk_hash]
                except OSError:
                    pass
            # Two different endings, never one sentence blaming
            # both: a manifest whose blocks outgrow its declared
            # size is refused as untrue, and a shelf without room
            # is refused as full, with the sizes named.
            space_error = NetworkError(
                "O tamanho anunciado desta obra não confere com "
                "os blocos recebidos, então o download foi "
                "recusado. A obra continua no catálogo.",
                code="download_invalid")
            if audio_seen > manifest.total_size_bytes:
                self._cleanup_fetched(
                    work_id, [c for c in wanted
                              if c in existing_sizes])
                raise space_error
            # Everything this download will ever hold, claimed in
            # the shared account before the first block is asked
            # for: the missing blocks (the real bytes below can
            # never pass the declared size, so the bound holds)
            # AND the playable copy not yet here. Reserving the
            # blocks alone was the old ending -- a work that fitted
            # by blocks downloaded whole, on somebody's weak
            # connection, and died materializing, accusing a size
            # that was true. The manifest is already stored (and
            # billed) by the fetch above; transcripts are optional
            # words of unknown size and still claim their own room
            # when they arrive, so they can never be the reason the
            # audio fails. A resume asks only for what is missing,
            # plus the copy. If it cannot fit even after the
            # unpinned works that may leave, nothing is evicted and
            # not one byte is downloaded: the refusal comes first,
            # naming the sizes. Released in the finally, whatever
            # ends the download -- cancel included.
            needed = manifest.total_size_bytes - audio_seen \
                + self._playable_copy_room(manifest)

            def no_room() -> NetworkError:
                free = max(0, MAX_STORE_BYTES
                           - self._disk_effective_bytes())
                return NetworkError(
                    "Esta obra não cabe na prateleira da rede "
                    "agora: ela precisa de "
                    f"{_bytes_words_pt(needed)} livres, contando "
                    "os blocos e a cópia que toca, e há "
                    f"{_bytes_words_pt(free)} livres (o limite é "
                    "de 2 GB). Nada foi baixado. Remova obras "
                    "baixadas que você não quer guardar e tente "
                    "de novo.",
                    code="download_no_space",
                    params=(needed, free))

            ids, fits, _after = self._plan_unpinned(
                needed, keep=work_id)
            if not fits or (ids and not _allow_eviction):
                # A retry nobody tapped for evicts nothing new: the
                # consent the first attempt carried does not stretch
                # to works that arrived since. The refusal names the
                # sizes and the ask stands stopped, so the person
                # decides with the card in front of them.
                raise no_room()
            for other in ids:
                self.remove_work(other, _tombstone=False,
                                 _unless_protected=True)
            reservation = self._reserve_disk(needed)
            if reservation is None:
                # The plan fitted, but a work protected mid-prune
                # or a writer that landed first took the room:
                # still refused before the first block, never
                # after the last one.
                raise no_room()
            with self._lock:
                self._download_room[work_id] = reservation
            # A chapter's words arrive when that chapter closes,
            # not after the whole work: whoever can already listen
            # can already search. Transcripts ride as chunks,
            # verified by hash, each claiming its real room in the
            # same account when it arrives -- never the room the
            # blocks and the playable copy reserved, so words can
            # never be why the audio fails; one that does not fit,
            # or that
            # nobody serves yet, is left for the closing sweep
            # below, which asks again. A corrupted local copy is
            # healed like a corrupted audio chunk, never trusted
            # by name; a shared transcript is asked once per sweep.
            words_tried: set[str] = set()

            def fetch_words(chapter) -> None:
                text = chapter.transcript_hash
                if not text or text in words_tried or \
                        self._transcript_verified(text) or \
                        self._stop.is_set() or \
                        not self.config["enabled"]:
                    # Off, a whole work materializes from disk and
                    # dials nothing for its missing words.
                    return
                words_tried.add(text)
                self._raise_if_cancelled(work_id)
                # Optional: absent words never repay hung timeouts.
                attempt = self._attempt_sources.get(work_id)
                if attempt is not None:
                    attempt["optional"] = True
                try:
                    data = self._fetch_chunk_anywhere(
                        text, work_id, records)
                except NetworkError:
                    return
                finally:
                    if attempt is not None:
                        attempt["optional"] = False
                self._raise_if_cancelled(work_id)
                path = self.root / "node" / "chunks" / text
                try:
                    held = path.stat().st_size
                except OSError:
                    held = None
                delta = len(data) - (held or 0)
                room = self._reserve_disk(delta)
                if room is None:
                    return
                with room:
                    with room.landing(delta):
                        self.store.put_chunk(text, data)
                if held is None:
                    fetched.append(text)

            # Which chapters each chunk can close, counted once:
            # shared audio closes every chapter naming it.
            missing = [len(set(c.chunk_hashes))
                       for c in manifest.chapters]
            closes: dict[str, list[int]] = {}
            for index, chapter in enumerate(manifest.chapters):
                for chunk in set(chapter.chunk_hashes):
                    closes.setdefault(chunk, []).append(index)

            def chunk_here(chunk_hash: str) -> None:
                for index in closes.get(chunk_hash, ()):
                    missing[index] -= 1
                    if not missing[index]:
                        fetch_words(manifest.chapters[index])

            for chunk_hash in wanted:
                self._raise_if_cancelled(work_id)
                if self.store.has_chunk(chunk_hash):
                    try:
                        if self.store.get_chunk(chunk_hash) is not None:
                            chunk_here(chunk_hash)
                            continue
                    except ValueError:
                        pass  # corrupted local copy: refetch replaces
                if self._stop.is_set() or \
                        not self.config["enabled"]:
                    raise NetworkError(
                        "A rede foi desligada e o download parou. "
                        "O que já baixou ficou guardado; ligue a "
                        "rede e baixe de novo para continuar de "
                        "onde parou.", code="download_network_off")
                attempt = self._attempt_sources.get(work_id) or {}
                if attempt.get("deadline") and \
                        time.monotonic() >= attempt["deadline"]:
                    raise _AutoBudgetSpent()
                data = self._fetch_chunk_anywhere(
                    chunk_hash, work_id, records)
                # Cancelled while this chunk was in flight: it was
                # allowed to arrive, but nothing is written after
                # the person's choice -- resume asks for it again.
                self._raise_if_cancelled(work_id)
                # Cap on real bytes, before writing: the declared
                # size binds here, and the reservation above already
                # bound the 2 GiB shelf limit for exactly these bytes.
                replacing = chunk_hash in existing_sizes
                replaced_bytes = existing_sizes.get(chunk_hash, 0)
                if audio_seen - replaced_bytes + len(data) > \
                        manifest.total_size_bytes:
                    self._cleanup_fetched(work_id, fetched)
                    fetched = []
                    raise space_error
                with reservation.landing(len(data) - replaced_bytes):
                    self.store.put_chunk(chunk_hash, data)
                if not replacing:
                    fetched.append(chunk_hash)
                audio_seen += len(data) - replaced_bytes
                existing_sizes[chunk_hash] = len(data)
                done += 1
                # A verified block is progress, however slow the
                # link: the automatic wall starts again from here.
                self._auto_progress(work_id)
                with self._lock:
                    self._downloads[work_id]["done"] = done
                chunk_here(chunk_hash)
            # The audio is in; slack it did not need (chunks shared
            # between chapters) goes back before anything else
            # asks, but the playable copy's room stays held --
            # that holding is the promise that materialization
            # below cannot fail for shelf space.
            reservation.trim(self._playable_copy_room(manifest))
            # The closing sweep asks once more for any words that
            # did not fit beside the audio reservation or that
            # nobody served when their chapter closed -- a peer
            # that came online during a long download still counts.
            # Slowness forgotten once here (proven stay): failing
            # slowly again re-cools, so each hung source is repaid
            # at most once in this sweep.
            words_tried.clear()
            attempt = self._attempt_sources.get(work_id)
            if attempt is not None:
                attempt["slow"].clear()
            for chapter in manifest.chapters:
                self._raise_if_cancelled(work_id)
                fetch_words(chapter)
            # Last gate: a cancel that landed with the final chunk
            # still wins over materializing and pinning the work.
            self._raise_if_cancelled(work_id)
            paths = self.materialize(work_id, _reservation=reservation)
            # Invalid audio must fail visibly here, not silently in
            # the player later.
            for path in paths:
                head, head_total, _audio, id3_tag = self._file_audio_window(
                    path, path.stat().st_size, 65536)
                if not self._audio_head_ok(head, head_total,
                                           mp3_only=id3_tag):
                    for materialized in paths:
                        materialized.unlink(missing_ok=True)
                    self._disk_forget_cache()
                    raise NetworkError(
                        "O áudio baixado não parece um áudio válido "
                        "e foi recusado. A obra continua no "
                        "catálogo; tente baixar de novo mais tarde.",
                        code="download_invalid")
            # Cancelled, paused, blocked or removed while the
            # copy was being built: that word still wins over
            # pinning and answering the ask below.
            self._raise_if_cancelled(work_id)
        except _DownloadCancelled:
            cancelled = True
        except _AutoBudgetSpent:
            # No verified progress inside the automatic wall. Not
            # an error and not the person's cancel: the blocks here
            # stay, the card says it continues by itself, and the
            # automatic path waits before asking again.
            signal = self._download_cancel.get(work_id)
            cancelled = bool(signal is not None and signal.is_set())
            deferred = not cancelled
        except NetworkError as exc:
            signal = self._download_cancel.get(work_id)
            if signal is not None and signal.is_set():
                # The request in flight failed after the person
                # already cancelled (a peer timed out, nobody else
                # holds the chunk): their choice is the ending that
                # counts, not an error line for a download they
                # stopped on purpose.
                cancelled = True
            else:
                with self._lock:
                    # The code and its numbers ride beside the
                    # Portuguese words, so the card can say this
                    # refusal in the person's own language.
                    self._downloads[work_id].update(
                        {"error": str(exc), "finished": True,
                         "error_code": exc.code,
                         "error_params": list(exc.params)})
                raise
        except OSError:
            message = (
                "Não consegui guardar esta obra neste aparelho. "
                "Confira se há espaço livre no disco e tente de "
                "novo; o que já baixou ficou guardado.")
            with self._lock:
                self._downloads[work_id].update(
                    {"error": message, "finished": True})
            raise NetworkError(message, code="download_disk")
        except Exception:
            message = (
                "Não consegui baixar esta obra agora. O que já "
                "baixou ficou guardado; tente de novo mais tarde.")
            with self._lock:
                self._downloads[work_id].update(
                    {"error": message, "finished": True})
            raise NetworkError(message, code="download_failed")
        finally:
            if reservation is not None:
                reservation.release()
            with self._lock:
                self._downloading.discard(work_id)
                self._download_room.pop(work_id, None)
                self._download_cancel.pop(work_id, None)
                self._attempt_sources.pop(work_id, None)
                if cancelled:
                    # The final word the poll keeps showing: stopped
                    # by choice, verified chunks kept, no error, and
                    # nothing below -- no pin, no downloaded mark --
                    # ever runs for a work that did not arrive.
                    self._downloads[work_id].update(
                        {"error": None, "finished": True,
                         "cancelling": False, "cancelled": True})
                elif deferred:
                    self._downloads[work_id].update(
                        {"error": None, "finished": True,
                         "cancelling": False, "deferred": True})
        if cancelled or deferred:
            with self._lock:
                state = dict(self._downloads[work_id])
            if cancelled:  # the exact ending callers already know
                return {"work_id": work_id, "cancelled": True,
                        "chunks": state["done"],
                        "total": state["total"]}
            return {"work_id": work_id, "deferred": True,
                    "chunks": state["done"], "total": state["total"]}
        with self._lock:
            # Here, whole and verified: the ask is answered, whoever
            # carried it -- the person's queue or a direct call
            # (the automatic round never carries an asked work).
            self._download_intents.pop(work_id, None)
            self.downloaded_at[work_id] = _now()
            if not _automatic:
                # Pinning is the person's gesture: asked for by
                # name, it stays until they say otherwise. A work
                # that arrived by itself from a followed curator
                # is born unpinned -- the oldest such works make
                # room first, instead of filling the shelf with
                # untouchables nobody chose. One already pinned
                # stays pinned; nothing here unpins.
                pins = set(self.config["pinned"])
                pins.add(work_id)
                self.config["pinned"] = sorted(pins)
            self._downloads[work_id].update(
                {"error": None, "finished": True})
            self._save_config()
            self._save_state(force=True)
        return {"work_id": work_id, "chunks": len(wanted),
                "title": manifest.title}

    # -- the person's remembered asks --------------------------------------
    # Closing the app used to erase a download's intention, state
    # and explanation, one transient drop ended a manual download
    # for good, and six taps opened six threads that killed each
    # other on a weak connection. An ask is now persisted before
    # any thread starts, one manual download runs at a time in tap
    # order, and a drop schedules the next try instead of handing
    # the person a duty to watch the card. The automatic curator
    # path keeps its own regime and writes no intent; the person's
    # ask outranks it.

    def _capture_intent_source(self, work_id: str) -> dict | None:
        """The source portrait for a tap, from this device's truth.

        The client sends only a work id, as it always did; a
        portrait accepted from the client would let any local
        page name an ask whatever it liked. The hash-proven local
        manifest speaks first, then the first current catalog
        entry, a blocked curator's catalog skipped; neither, no
        portrait, and the ask stands all the same -- a title is
        never invented. A manifest names no curator, so when a
        current entry also offers the work its curator rides
        along as the ordering hint it is, and an own work names
        this shelf; the words stay the manifest's either way. The
        curator name is the display form, so a signed name
        spoofing another shelf's generated shape is not what the
        waiting card later shows. One human tap, off the poll:
        a manifest look and one catalog pass that stops at the
        first entry. Run through the same cleaning the file gets,
        so what is written is exactly what a restart reads back.
        """
        manifest = self._manifest_of(work_id)
        hit = self._catalog_entries_for(
            {work_id}, skip_blocked=True).get(work_id)
        curator, curator_name = "", ""
        if hit is not None:
            curator = hit[0]
            curator_name = _display_curator_name(
                hit[1].curator_name, curator)
        if manifest is not None:
            with self._lock:
                own = work_id in self.own_work_ids
            if not curator and own:
                curator = self.public_key or ""
                curator_name = self.curator_name() if curator else ""
            portrait = {
                "kind": "manifest", "title": manifest.title,
                "author": manifest.author,
                "language": manifest.language,
                "license": manifest.license,
                "total_size_bytes": manifest.total_size_bytes,
                "chapter_count": len(manifest.chapters)}
        elif hit is not None:
            entry = hit[2]
            portrait = {
                "kind": "catalog", "title": entry.title,
                "author": entry.author, "language": entry.language,
                "license": entry.license,
                "total_size_bytes": entry.total_size_bytes,
                "chapter_count": entry.chapter_count}
        else:
            return None
        if not _HEX64.match(curator or ""):
            curator, curator_name = "", ""  # no key, no hint
        moment = _now()
        return _clean_intent_source(
            {**portrait, "curator": curator,
             "curator_name": curator_name, "captured_at": moment},
            moment)

    def download_async(self, work_id: str,
                       origin: str = "person") -> None:
        """Remember the ask first, then let the queue carry it.

        Tapping again is the same door: a paused ask resumes at
        the back of the queue (a new ask, honestly stamped), a
        stopped or retry-waiting one is tried now, and the tap
        renews the first attempt's consent to make shelf room.
        With the network off nothing dials: the ask waits, and
        switching the network on is the consent that starts it.
        A work already whole on disk needs no network and no ask.
        """
        if not _HEX64.match(work_id or ""):
            raise NetworkError("Obra inválida.", code="work_invalid")
        origin = "listen" if origin == "listen" else "person"
        if work_id in self._serving_blocked_ids():
            raise NetworkError("Esta obra está bloqueada por você.",
                               code="download_blocked")
        if not self.config["enabled"] and self.work_complete(work_id):
            def run_local():
                try:
                    self.download_work(work_id)
                except Exception as exc:
                    self.last_error = str(exc)
            threading.Thread(target=run_local, daemon=True,
                             name="vox-download").start()
            return
        # The portrait, while the source is still here to take it
        # from: outside the lock, because it reads a manifest and
        # the catalog snapshot. A tap that finds nothing now keeps
        # whatever portrait an earlier tap saved, below.
        portrait = self._capture_intent_source(work_id)
        with self._lock:
            intent = self._download_intents.get(work_id)
            if intent is not None and intent["state"] == "wanted" \
                    and (work_id == self._intent_active
                         or work_id in self._downloading):
                return  # already running; the tap changes nothing
            if intent is None:
                if len(self._download_intents) >= MAX_DOWNLOAD_INTENTS:
                    paused = [item for item in
                              self._download_intents.items()
                              if item[1]["state"] == "paused"]
                    if not paused:
                        raise NetworkError(
                            "Você já tem 200 obras esperando "
                            "download. Cancele alguma da fila e "
                            "tente de novo.",
                            code="download_queue_full")
                    del self._download_intents[
                        min(paused, key=_intent_order)[0]]
                seq, self._intent_next_seq = self._intent_next_seq, \
                    self._intent_next_seq + 1
                intent = {"state": "wanted", "origin": origin,
                          "asked_at": _now(), "attempts": 0,
                          "stalls": 0, "seq": seq, "next_try_at": None,
                          "last_error_code": None, "evict_ok": True}
                self._download_intents[work_id] = intent
            else:
                if intent["state"] == "paused":
                    intent["asked_at"] = _now()
                    intent["seq"], self._intent_next_seq = \
                        self._intent_next_seq, \
                        self._intent_next_seq + 1
                intent.update({"state": "wanted", "origin": origin,
                               "next_try_at": None, "stalls": 0,
                               "last_error_code": None,
                               "evict_ok": True})
            if portrait is not None:
                # A new ask, or a tap again that found the source:
                # the fresh portrait wins. Finding nothing never
                # erases the saved one -- that absence is exactly
                # what the portrait exists for.
                intent["source"] = portrait
            # Asking by name outranks an earlier removal or cancel.
            self.removed_works.discard(work_id)
            self._auto_download_declined.discard(work_id)
            self._save_state(force=True)
        self._kick_download_intents()

    @staticmethod
    def _intent_eligible(intent: dict, now: int) -> bool:
        return intent["state"] == "wanted" \
            and intent["last_error_code"] not in _INTENT_STOPPED_CODES \
            and (intent["next_try_at"] is None
                 or intent["next_try_at"] <= now)

    def _manual_queue_busy(self) -> bool:
        with self._lock:
            return self._intent_active is not None or any(
                self._intent_eligible(intent, _now())
                for intent in self._download_intents.values())

    def _kick_download_intents(self) -> None:
        """Start the one coordinator, only when there is work."""
        self._intent_wake.set()
        if not self.config["enabled"] or self._stop.is_set():
            return
        with self._lock:
            now = _now()
            due = any(
                self._intent_eligible(intent, now)
                or (intent["state"] == "wanted"
                    and intent["last_error_code"]
                    not in _INTENT_STOPPED_CODES
                    and (intent["next_try_at"] or 0) > now)
                for intent in self._download_intents.values())
            if not due or self._intent_worker:
                return
            self._intent_worker = True
        threading.Thread(target=self._intent_loop, daemon=True,
                         name="vox-download-queue").start()

    def _intent_loop(self) -> None:
        clean = True
        try:
            while True:
                self._intent_wake.clear()
                if not self.config["enabled"] or self._stop.is_set():
                    # Off, or the app closing with the choice still
                    # on: the asks stand persisted for the next start.
                    return
                now = _now()
                with self._lock:
                    ready = sorted(
                        (item for item in
                         self._download_intents.items()
                         if self._intent_eligible(item[1], now)),
                        key=_intent_order)
                    if not ready:
                        future = [i["next_try_at"] for i in
                                  self._download_intents.values()
                                  if i["state"] == "wanted"
                                  and i["last_error_code"]
                                  not in _INTENT_STOPPED_CODES
                                  and (i["next_try_at"] or 0) > now]
                        if not future:
                            return
                        wait = min(60.0, max(0.05, min(future) - now))
                        picked = None
                    else:
                        work_id, intent = ready[0]
                        intent["attempts"] += 1
                        intent["next_try_at"] = None
                        evict, intent["evict_ok"] = \
                            intent["evict_ok"], False
                        self._intent_active = work_id
                        self._save_state_best_effort()
                        picked = (work_id, intent["seq"], evict)
                if picked is None:
                    # A tap, the switch or a round wakes this early;
                    # the minute ceiling keeps a moved clock honest.
                    self._intent_wake.wait(wait)
                    continue
                try:
                    self._run_download_intent(*picked)
                finally:
                    with self._lock:
                        if self._intent_active == picked[0]:
                            self._intent_active = None
        except OSError:
            # Never re-kicked below: a refusing disk once spun
            # thread after thread with no wait at all. The next
            # tap, switch or sync round kicks a fresh coordinator,
            # so no legitimate wake is lost for good.
            clean = False
        finally:
            with self._lock:
                self._intent_worker = False
                self._intent_active = None
            # A tap that landed while this thread was leaving saw a
            # worker still standing; ask once more, now that it is
            # gone. Nothing due, nothing spawned.
            if clean:
                self._kick_download_intents()

    def _held_progress(self, work_id: str) -> tuple:
        manifest = self._manifest_of(work_id)
        if manifest is None:
            return (0, 0)
        wanted = {chunk for chapter in manifest.chapters
                  for chunk in chapter.chunk_hashes}
        return (1, sum(1 for chunk in wanted
                       if self.store.has_chunk(chunk)))

    def _run_download_intent(self, work_id: str, seq: int,
                             evict: bool) -> None:
        """One attempt; every ending is read against the live ask.

        A fresh ``download_work`` call is also what re-reads the
        direct peers (``_peer_addresses_for`` runs inside it), so
        whoever switched their VOX on during the wait is asked on
        the next try, never frozen out by the first attempt's list.
        Cancel, pause and removal edit the intent under the lock
        first, so an ending that finds its ask gone, paused or
        replaced by a newer tap updates nothing at all.
        """
        before = self._held_progress(work_id)
        try:
            result = self.download_work(
                work_id, _allow_eviction=evict, _intent_seq=seq)
        except _DownloadCancelled:
            return
        except NetworkError as exc:
            self._intent_failed(work_id, seq, exc.code, before,
                                evict=evict)
            return
        except Exception:
            self._intent_failed(work_id, seq, None, before)
            return
        with self._lock:
            intent = self._download_intents.get(work_id)
            if intent is None or intent["seq"] != seq:
                return
            if intent["state"] == "paused":
                # Stopped through the cancel signal, but never
                # cancelled: the card must not wear that word.
                state = self._downloads.get(work_id)
                if state is not None:
                    state.update({"cancelled": False,
                                  "cancelling": False,
                                  "error": None, "finished": True})
                return
            if isinstance(result, dict) and (
                    result.get("cancelled")
                    or result.get("deferred")):
                # A signal nobody here sent still must not spin:
                # wait like a transient drop.
                self._intent_failed(work_id, seq, None, before)
                return
            self._download_intents.pop(work_id, None)
            self._save_state_best_effort()

    def _intent_failed(self, work_id: str, seq: int,
                       code: str | None, before: tuple,
                       evict: bool = False) -> None:
        mapped = {"download_no_space": "no_space",
                  "download_disk": "no_space",
                  "download_blocked": "blocked",
                  "download_invalid": "invalid",
                  "download_network_off": "network_off",
                  "download_source_busy": "source_busy"}.get(
                      code or "", "network")
        progressed = self._held_progress(work_id) > before
        with self._lock:
            intent = self._download_intents.get(work_id)
            if intent is None or intent["seq"] != seq \
                    or intent["state"] != "wanted":
                return  # cancel and pause always win this race
            if evict and (code == "download_busy" or (
                    mapped == "network_off" and not progressed)):
                # Refused at the door or switched off before any
                # progress: the attempt the consent was for never
                # ran, so the consent stands for the real one.
                intent["evict_ok"] = True
            intent["last_error_code"] = mapped
            if mapped in _INTENT_STOPPED_CODES \
                    or mapped == "network_off":
                # Stopped and said, or simply waiting for the
                # switch: no retry clock either way.
                intent["next_try_at"] = None
            elif code == "download_busy":
                # The automatic path holds the same work; ask again
                # shortly without earning a stall.
                intent["last_error_code"] = "network"
                intent["next_try_at"] = _now() + INTENT_RETRY_SECONDS[0]
            else:
                if progressed:
                    # Verified progress, however slow the link: the
                    # wait starts over from the shortest.
                    intent["stalls"] = 0
                delay = INTENT_RETRY_SECONDS[min(
                    intent["stalls"], len(INTENT_RETRY_SECONDS) - 1)]
                intent["stalls"] += 1
                intent["next_try_at"] = _now() + delay
            self._save_state_best_effort()

    def _download_intents_view(self) -> dict:
        """The asks as the interface reads them, reasons included."""
        now = _now()
        enabled = bool(self.config["enabled"])
        with self._lock:
            intents = {key: dict(value) for key, value in
                       self._download_intents.items()}
            running = set(self._downloading)
            if self._intent_active:
                running.add(self._intent_active)
        # A place only for an ask that can actually be picked:
        # a stopped or retry-waiting one holding a number made
        # every place behind it a lie.
        queued = [work_id for work_id, _intent in sorted(
            (item for item in intents.items()
             if self._intent_eligible(item[1], now)
             and item[0] not in running), key=_intent_order)]
        places = {work_id: index + 1
                  for index, work_id in enumerate(queued)}
        view = {}
        for work_id, intent in sorted(intents.items(),
                                      key=_intent_order):
            active = work_id in running
            if intent["state"] == "paused":
                reason = "paused"
            elif active and (intent["next_try_at"] or 0) <= now:
                # A future next try means the attempt already ended;
                # the active flag clears a breath later, and that
                # breath must not blank the retry the card owes.
                reason = None
            elif intent["last_error_code"] == "no_space":
                # Before the switch: switching on mends nothing
                # here, and the card must not promise it does.
                reason = "no_space"
            elif intent["last_error_code"] in _INTENT_STOPPED_CODES:
                reason = None  # stopped, and the code says why
            elif not enabled:
                reason = "network_off"
            elif (intent["next_try_at"] or 0) > now:
                reason = "retry"
            else:
                reason = "queue"
            view[work_id] = {
                "state": intent["state"], "origin": intent["origin"],
                "asked_at": intent["asked_at"],
                "attempts": intent["attempts"],
                "next_try_at": intent["next_try_at"],
                "last_error_code": intent["last_error_code"],
                "queue_position": places.get(work_id),
                "active": active, "waiting_reason": reason}
        return view

    def _waiting_asks_view(self, works: list[dict]) -> list[dict]:
        """Asks with no card in ``works``, named as well as possible.

        An ask normally rides its work's card; it loses the card
        when a newer catalog edition drops the entry, a deferred
        catalog is evicted at the known-catalog cap, the curator
        is blocked after the tap (the block drops the catalog and
        deliberately not the ask), or the state file carries a
        legacy ask with no work at all. The ask stayed alive
        through all of that -- counting at the cap, retrying on
        its clock -- with no door to pause or cancel it. This is
        identity and reason only, in queue order; state, place and
        next try stay in ``download_intents``, never duplicated.

        The name resolves by evidence, strongest first: the
        hash-proven local manifest (a partial whose catalog went,
        a download whose curator was then blocked), a current
        catalog entry still standing even where a block excludes
        it from the list, the portrait saved at the tap, and last
        the same reserve the blocked list shows, ``Obra <12
        hex>…``, with ``name_from`` saying ``"fallback"`` so the
        interface can word it in its own language instead of
        trusting that string. ``saved_kind`` names the portrait
        held, if any, whatever spoke for the name, so the card can
        say a catalog portrait is the name as it stood when asked.
        ``why_hidden`` is a closed enum, never free text:
        ``curator_blocked`` when a currently blocked curator's
        remembered works, the standing entry or the portrait say
        so; ``unknown`` only for a legacy ask with no portrait and
        no trace; ``not_in_catalogs`` for the rest. A work blocked
        by name is not a fourth case here: blocking it ends the
        ask and a tap on it is refused, so only a hand-edited file
        can pair the two, and it lands in ``not_in_catalogs`` with
        the download door still refusing it by code.

        Cost per poll: the id set of the works already built and a
        scan of at most two hundred asks when nothing is missing,
        which is the common case. Something missing adds one
        catalog pass indexing only the missing ids (see
        ``_catalog_entries_for``) and a manifest look per missing
        ask, cached like every other. No block count in this first
        version, declared: ``network_works`` counts blocks over
        its own one disk snapshot, and re-enumerating chunks per
        poll for this card is exactly the freeze that snapshot
        exists to prevent.
        """
        shown = {work["work_id"] for work in works}
        with self._lock:
            missing = sorted(
                ((work_id, dict(intent)) for work_id, intent
                 in self._download_intents.items()
                 if work_id not in shown), key=_intent_order)
            own_ids = set(self.own_work_ids)
        if not missing:
            return []
        entries = self._catalog_entries_for(
            {work_id for work_id, _intent in missing})
        blocked_by: dict[str, str] = {}
        remembered = self.config.get("blocked_curator_works") or {}
        for key in self.config.get("blocked_curators") or []:
            for work_id in remembered.get(key) or []:
                if isinstance(work_id, str):
                    blocked_by.setdefault(work_id, key)
        view = []
        for work_id, intent in missing:
            manifest = self._manifest_of(work_id)
            hit = entries.get(work_id)
            source = intent.get("source") or None
            pairs = []
            if hit is not None:
                pairs.append((hit[0], _display_curator_name(
                    hit[1].curator_name, hit[0])))
            if source is not None:
                pairs.append((source["curator"],
                              source["curator_name"]))
            if work_id in blocked_by:
                key = blocked_by[work_id]
                pairs.append((key, _display_curator_name(
                    self.config["blocked_curator_names"].get(key)
                    or f"Curador {key[:12]}…", key)))
            if manifest is not None and work_id in own_ids \
                    and self.public_key:
                pairs.append((self.public_key, self.curator_name()))
            curator, curator_name = next(
                (pair for pair in pairs if pair[0]), ("", ""))
            if manifest is not None:
                name_from = "manifest"
                fields = (manifest.title, manifest.author,
                          manifest.language, manifest.license,
                          manifest.total_size_bytes,
                          len(manifest.chapters))
            elif hit is not None:
                name_from = "catalog"
                entry = hit[2]
                fields = (entry.title, entry.author, entry.language,
                          entry.license, entry.total_size_bytes,
                          entry.chapter_count)
            elif source is not None:
                name_from = "saved"
                fields = (source["title"], source["author"],
                          source["language"], source["license"],
                          source["total_size_bytes"],
                          source["chapter_count"])
            else:
                name_from = "fallback"
                fields = (f"Obra {work_id[:12]}…", "", "", "", 0, 0)
            if work_id in blocked_by or (
                    hit is not None
                    and self.curator_trust(hit[0]) == "blocked") or (
                    source is not None and source["curator"]
                    and self.curator_trust(source["curator"])
                    == "blocked"):
                why = "curator_blocked"
            elif manifest is None and hit is None and source is None:
                why = "unknown"
            else:
                why = "not_in_catalogs"
            title, author, language, license_, total, chapters = fields
            view.append({
                "work_id": work_id, "title": title, "author": author,
                "language": language, "license": license_,
                "total_size_bytes": total, "chapter_count": chapters,
                "curator": curator, "curator_name": curator_name,
                "why_hidden": why, "name_from": name_from,
                "saved_kind": source["kind"] if source else ""})
        return view

    def _plan_unpinned(self, needed: int, keep: str = "",
                       incoming: dict | None = None) -> tuple:
        """Which unpinned downloads would leave for ``needed`` bytes.

        A simulation of the prune, removing nothing: oldest first,
        pinned, own, busy, the work playing and ``keep`` never
        candidates; each removal
        frees its manifest, its playable copy, and every chunk no
        remaining work references (the first removal also sweeps
        orphans, exactly as remove_work does). ``incoming`` maps the
        arriving work's chunk hashes to the bytes already held, so a
        chunk an eviction would sweep is charged back to the room
        wanted. Returns ``(ids, fits, needed_after)``.
        """
        effective = self._disk_effective_bytes()
        if effective + needed <= MAX_STORE_BYTES:
            return [], True, needed
        pinned = set(self.config["pinned"])
        with self._lock:
            downloaded = dict(self.downloaded_at)
            own = set(self.own_work_ids)
            # Asked-for works are busy even standing still: making
            # room by evicting the partial the person is waiting
            # on would spend their weak connection twice.
            busy = set(self._downloading) | set(self._download_intents)
            playing = self._playing_work
        candidates = [work_id for _ts, work_id in sorted(
            (ts, work_id) for work_id, ts in downloaded.items()
            if work_id not in pinned and work_id not in own
            and work_id not in busy and work_id != keep
            and work_id != playing)]
        refs: dict[str, int] = {}
        manifests = {}
        for work_id in self.store.manifest_ids():
            manifest = manifests[work_id] = self._manifest_of(work_id)
            if manifest:
                for chunk_hash in {h for c in manifest.chapters
                                   for h in c.chunk_hashes} | {
                        c.transcript_hash for c in manifest.chapters
                        if c.transcript_hash}:
                    refs[chunk_hash] = refs.get(chunk_hash, 0) + 1
        chunks = {}
        for chunk_hash in self.store.chunk_hashes():
            try:
                chunks[chunk_hash] = (self.root / "node" / "chunks"
                                      / chunk_hash).stat().st_size
            except OSError:
                pass
        incoming = incoming or {}
        freed, ids, swept = 0, [], set()
        needed_after = needed
        for work_id in candidates:
            ids.append(work_id)
            manifest = manifests.pop(work_id, None)
            if manifest:
                for chunk_hash in {h for c in manifest.chapters
                                   for h in c.chunk_hashes} | {
                        c.transcript_hash for c in manifest.chapters
                        if c.transcript_hash}:
                    refs[chunk_hash] -= 1
            try:
                freed += (self.root / "node" / "manifests"
                          / f"{work_id}.json").stat().st_size
            except OSError:
                pass
            folder = self.audio_dir / work_id
            if folder.is_dir():
                for path_ in folder.rglob("*"):
                    if path_.is_file() and not path_.name.startswith("."):
                        try:
                            freed += path_.stat().st_size
                        except OSError:
                            pass
            for chunk_hash, size in list(chunks.items()):
                if not refs.get(chunk_hash):
                    freed += size
                    swept.add(chunk_hash)
                    del chunks[chunk_hash]
            needed_after = needed + sum(
                incoming[h] for h in swept if h in incoming)
            if effective - freed + needed_after <= MAX_STORE_BYTES:
                return ids, True, needed_after
        return ids, False, needed_after

    def _prune_unpinned(self, needed: int, keep: str = "") -> None:
        # Real shelf bytes (chunks plus the playable copies) plus the
        # room writers in flight already hold, the same measure the
        # cap is enforced with; the plan is shared with the bundle
        # preview, so what was named is what leaves.
        ids, _fits, _after = self._plan_unpinned(needed, keep=keep)
        for work_id in ids:
            self.remove_work(work_id, _tombstone=False,
                             _unless_protected=True)

    # -- materialize for the player -------------------------------------------

    @staticmethod
    def _sniff_extension(data: bytes) -> str:
        if data[:4] == b"OggS":
            return ".ogg"
        if data[:4] == b"RIFF":
            return ".wav"
        if data[:4] == b"fLaC":
            return ".flac"
        if data[:3] == b"ID3" or (
                len(data) >= 4 and data[0] == 0xFF
                and (data[1] & 0xE0) == 0xE0
                and (data[1] >> 3) & 3 != 1      # reserved version
                and (data[1] >> 1) & 3 != 0      # a layer: not ADTS
                and (data[2] >> 4) not in (0, 15)
                and (data[2] >> 2) & 3 != 3):
            # Any real frame, not three memorized ones: a tagless
            # part two can start FF FA (CRC) or another layer, and
            # used to be born ".audio" no player would open.
            return ".mp3"
        if len(data) > 8 and data[4:8] == b"ftyp":
            return ".m4a"
        if len(data) >= 2 and data[0] == 0xFF and \
                (data[1] & 0xF6) == 0xF0:
            return ".aac"
        if data[:4] == b"\x1a\x45\xdf\xa3":
            return ".webm"
        return ".audio"

    # Extensions _sniff_extension can produce; only these names are
    # ever considered chapter audio, so a stray file in the folder
    # can neither be served nor force a rewrite on every request
    # (a short "0.audio" sorting before the real "0.wav" used to do
    # exactly that).
    _AUDIO_EXTENSIONS = (".ogg", ".wav", ".flac", ".mp3", ".m4a",
                         ".aac", ".webm", ".audio")

    def _materialize_lock(self, work_id: str) -> threading.Lock:
        with self._materialize_locks_guard:
            return self._materialize_locks.setdefault(
                work_id, threading.Lock())

    @staticmethod
    def _chapter_fingerprint(chapter) -> str:
        """Identity of what the manifest says this chapter is."""
        return hashlib.sha256(
            ("\n".join(chapter.chunk_hashes)
             + f":{chapter.size_bytes}").encode()).hexdigest()

    @staticmethod
    def _stat_signature(info) -> tuple:
        return (info.st_ino, info.st_size, info.st_mtime_ns,
                info.st_ctime_ns)

    def _verify_chapter_bytes(self, path: Path, chapter,
                              proof_digest: str | None) -> str | None:
        """Full integrity check of a materialized chapter.

        Returns the whole-file SHA-256 when the bytes are proven
        good, else ``None``. The strong path needs no trust in any
        sidecar: the file is streamed once and each segment is
        hashed against the manifest's own chunk hashes (segment
        lengths come from the stored chunk files, whose bytes are
        not read). Only when a chunk is missing locally does the
        digest recorded at materialization time -- computed then
        from hash-verified chunks -- stand in. Size alone proves
        nothing: a same-size corrupted or swapped file used to be
        served as the work.
        """
        boundaries: list[int] | None = []
        for chunk_hash in chapter.chunk_hashes:
            try:
                boundaries.append(
                    (self.root / "node" / "chunks" / chunk_hash)
                    .stat().st_size)
            except OSError:
                boundaries = None
                break
        if boundaries is not None and \
                sum(boundaries) != chapter.size_bytes:
            boundaries = None
        if boundaries is None and proof_digest is None:
            return None
        whole = hashlib.sha256()
        try:
            with path.open("rb") as handle:
                if boundaries is None:
                    while piece := handle.read(262144):
                        whole.update(piece)
                    digest = whole.hexdigest()
                    return digest if digest == proof_digest else None
                for chunk_hash, length in zip(chapter.chunk_hashes,
                                              boundaries):
                    segment = hashlib.sha256()
                    remaining = length
                    while remaining > 0:
                        piece = handle.read(min(262144, remaining))
                        if not piece:
                            return None
                        segment.update(piece)
                        whole.update(piece)
                        remaining -= len(piece)
                    if segment.hexdigest() != chunk_hash:
                        return None
                if handle.read(1):
                    return None  # longer than the manifest says
        except OSError:
            return None
        return whole.hexdigest()

    @staticmethod
    def _read_audio_proof(out_dir: Path, index: int,
                          fingerprint: str) -> dict | None:
        try:
            raw = (out_dir / f".{index}.proof.json").read_bytes()
            proof = _loads(raw.decode("utf-8"))
        except (OSError, ValueError, UnicodeDecodeError):
            return None
        if not isinstance(proof, dict) or \
                proof.get("fingerprint") != fingerprint or \
                not _HEX64.match(str(proof.get("sha256") or "")):
            return None
        return proof

    def _remember_verified(self, work_id: str, index: int,
                           fingerprint: str, path: Path,
                           digest: str) -> None:
        """Record the proof on disk and the cheap in-process check.

        The sidecar carries only the manifest fingerprint and the
        whole-file digest proven just now -- deliberately no stat
        data, so a fresh process always re-verifies the bytes once
        (silent disk corruption does not move timestamps) and only
        then trusts the stat signature for later requests.
        """
        proof_path = path.parent / f".{index}.proof.json"
        try:
            tmp = path.parent / \
                f".{index}.{secrets.token_hex(6)}.proof.tmp"
            tmp.write_text(json.dumps({
                "version": 1, "fingerprint": fingerprint,
                "file": path.name, "sha256": digest}), encoding="utf-8")
            os.replace(tmp, proof_path)
        except OSError:
            pass  # next process re-verifies against the chunks anyway
        try:
            signature = self._stat_signature(path.stat())
        except OSError:
            return
        self._verified_audio[(work_id, index)] = (
            fingerprint, path.name, signature)

    def materialize(self, work_id: str, *,
                    _reservation: _DiskReservation | None = None
                    ) -> list[Path]:
        """Write every chapter audio file from verified chunks."""
        return self._materialize_chapters(work_id, None,
                                          _reservation=_reservation)

    def _materialize_chapters(self, work_id: str,
                              indexes: tuple[int, ...] | None, *,
                              _reservation: _DiskReservation | None = None
                              ) -> list[Path]:
        """Materialize (or re-prove) chapter audio for the player.

        Integrity: an existing file is never trusted by size. The
        first access in a process streams it once against the
        manifest's chunk hashes; later requests pay one ``stat``
        and re-verify only if the signature moved. Bytes that fail
        are rebuilt from the hash-verified chunks, never served.

        Concurrency: one lock per work, a unique temporary name and
        an atomic rename, so parallel Range requests during a
        rebuild wait for the finished file instead of truncating a
        shared ``.tmp``, reading a partial chapter or crashing on
        a rename the other thread already did. The lock is
        in-process; a second process on the same data folder still
        gets atomic renames, never a half-written chapter.

        Cost: a proven chapter never scans the shelf or asks the
        disk account anything, a rebuild claims its net room from
        the shared account (cached total, no scan per chapter), and
        playing one chapter touches only that chapter. The per-work
        lock never met another work's rebuild, which is how two
        rebuilds that each fitted overflowed the cap together; the
        reservation is what they share now.
        """
        manifest = self._manifest_of(work_id)
        if manifest is None:
            raise NetworkError("Obra desconhecida neste aparelho.",
                                   code="work_unknown")
        if indexes is None:
            indexes = tuple(range(len(manifest.chapters)))
        indexes = tuple(i for i in indexes
                        if 0 <= i < len(manifest.chapters))
        out_dir = self.audio_dir / work_id
        paths: list[Path] = []
        with self._materialize_lock(work_id):
            # Removal takes this same lock, so a work deleted while
            # this request waited is gone for good here: never
            # rebuild its folder from the stale manifest above.
            manifest = self._manifest_of(work_id)
            if manifest is None:
                raise NetworkError("Obra desconhecida neste aparelho.",
                                       code="work_unknown")
            indexes = tuple(i for i in indexes
                            if i < len(manifest.chapters))
            out_dir.mkdir(parents=True, exist_ok=True)
            for index in indexes:
                chapter = manifest.chapters[index]
                fingerprint = self._chapter_fingerprint(chapter)
                cached = self._verified_audio.get((work_id, index))
                if cached is not None and cached[0] == fingerprint:
                    candidate = out_dir / cached[1]
                    try:
                        if self._stat_signature(candidate.stat()) == \
                                cached[2]:
                            paths.append(candidate)
                            continue
                    except OSError:
                        pass
                    self._verified_audio.pop((work_id, index), None)
                proof = self._read_audio_proof(out_dir, index,
                                               fingerprint)
                names = [f"{index}{ext}"
                         for ext in self._AUDIO_EXTENSIONS]
                if proof is not None and proof.get("file") in names:
                    names.remove(proof["file"])
                    names.insert(0, proof["file"])
                proven: Path | None = None
                stale_bytes = 0
                for name in names:
                    candidate = out_dir / name
                    try:
                        info = candidate.stat()
                    except OSError:
                        continue
                    if not candidate.is_file():
                        continue
                    stale_bytes += info.st_size
                    if proven is not None or \
                            info.st_size != chapter.size_bytes:
                        continue
                    digest = self._verify_chapter_bytes(
                        candidate, chapter,
                        proof["sha256"] if proof is not None
                        and proof.get("file") == name else None)
                    if digest is not None:
                        proven = candidate
                        stale_bytes -= info.st_size
                        self._remember_verified(
                            work_id, index, fingerprint, candidate,
                            digest)
                if proven is not None:
                    # Siblings from an older format or a stray copy
                    # are not this chapter; leaving them used to
                    # shadow the real file on every request.
                    for name in names:
                        if name != proven.name:
                            try:
                                (out_dir / name).unlink(missing_ok=True)
                            except OSError:
                                pass
                    if stale_bytes:
                        self._disk_forget_cache()
                    paths.append(proven)
                    continue
                # Files this rebuild replaces must not count against
                # the cap twice, or a nearly full shelf could never
                # repair a chapter it already holds: the room claimed
                # is the net growth, before a byte is written.
                net_bytes = chapter.size_bytes - stale_bytes
                # A chapter asked for while its work downloads
                # lands in the room that download already holds
                # for the playable copy; asking the account again
                # would refuse the early chapter on a tight shelf
                # for bytes reserved in its own name.
                room = _reservation or self._download_room.get(work_id)
                own_room = room is None
                if own_room:
                    room = self._reserve_disk(net_bytes)
                elif not self._extend_disk(room, net_bytes):
                    room = None
                if room is None:
                    raise NetworkError(
                        "Não há espaço na prateleira da rede para a "
                        "cópia que toca desta obra (o limite é de "
                        "2 GB). Remova obras baixadas que você não "
                        "quer guardar e tente de novo.",
                        code="playable_no_space")
                tmp = out_dir / f".{index}.{secrets.token_hex(6)}.tmp"
                written = 0
                head = b""
                whole = hashlib.sha256()
                try:
                    with tmp.open("wb") as handle:
                        for chunk_hash in chapter.chunk_hashes:
                            # get_chunk re-hashes the stored bytes, so
                            # only manifest-true chunks are written.
                            data = self.store.get_chunk(chunk_hash)
                            if data is None:
                                raise NetworkError(
                                    "Esta obra ainda não baixou por "
                                    "completo.", code="work_not_complete")
                            if not head:
                                head = data[:16]
                            if written + len(data) > \
                                    chapter.size_bytes:
                                raise NetworkError(
                                    "O tamanho anunciado desta obra "
                                    "não confere com os blocos dela; "
                                    "ele foi recusado.",
                                    code="work_size_mismatch")
                            handle.write(data)
                            whole.update(data)
                            written += len(data)
                        handle.flush()
                        os.fsync(handle.fileno())
                    if written != chapter.size_bytes:
                        raise NetworkError(
                            "O áudio baixado não confere com o tamanho "
                            "anunciado; ele foi recusado.",
                            code="audio_size_mismatch")
                except BaseException:
                    tmp.unlink(missing_ok=True)
                    if own_room:
                        room.release()
                    raise
                path = out_dir / \
                    f"{index}{self._sniff_extension(head)}"
                try:
                    with room.landing(net_bytes):
                        os.replace(tmp, path)
                        for name in names:
                            if name != path.name:
                                try:
                                    (out_dir / name).unlink(
                                        missing_ok=True)
                                except OSError:
                                    pass
                except BaseException:
                    # A failed rename must not leak the room or the
                    # temporary: the shelf would refuse writers
                    # for bytes nobody holds until a restart.
                    tmp.unlink(missing_ok=True)
                    if own_room:
                        room.release()
                    raise
                if own_room:
                    room.release()
                self._remember_verified(work_id, index, fingerprint,
                                        path, whole.hexdigest())
                paths.append(path)
        return paths

    def chapter_file(self, work_id: str, index: int) -> Path | None:
        if not _HEX64.match(work_id or "") or index < 0 or index > 10000:
            return None
        if work_id in self._serving_blocked_ids():
            return None
        with self._lock:
            # The player asked for this work: from here on eviction
            # spares it in this process, buffered chapter and long
            # pause included -- the browser may ask nothing more
            # for an hour. The last work asked for, only; playing
            # another hands the shelter over, and no pin is faked
            # in the person's name (an unpin stays an unpin).
            before = self._playing_work
            self._playing_work = work_id
        try:
            # Only the chapter being played: a seek must not verify
            # or rebuild a whole audiobook first.
            paths = self._materialize_chapters(work_id, (index,))
        except (NetworkError, ValueError, OSError):
            paths = []
        if not paths:
            # A chapter that did not play -- still travelling,
            # damaged, no room -- hands the shelter back: a failed
            # tap must not leave the work actually playing evictable.
            with self._lock:
                if self._playing_work == work_id:
                    self._playing_work = before
            return None
        return paths[0]

    def _verified_chunk_size(self, chunk_hash: str) -> int | None:
        """Size of a stored chunk proven against its hash, or None.

        Presence by name proves nothing: hashed once per process,
        then the stat signature (identical around the read) is
        trusted, as in ``_transcript_verified``.
        """
        if not _HEX64.match(chunk_hash or ""):
            return None
        path = self.root / "node" / "chunks" / chunk_hash
        try:
            signature = self._stat_signature(path.stat())
        except OSError:
            self._verified_chunks.pop(chunk_hash, None)
            return None
        cached = self._verified_chunks.get(chunk_hash)
        if cached is not None and cached[0] == signature:
            return cached[1]
        try:
            data = self.store.get_chunk(chunk_hash)
        except (ValueError, OSError):
            data = None
        if data is None:
            self._verified_chunks.pop(chunk_hash, None)
            return None
        try:
            if self._stat_signature(path.stat()) == signature:
                if len(self._verified_chunks) >= 20000:
                    self._verified_chunks.clear()
                self._verified_chunks[chunk_hash] = (signature, len(data))
        except OSError:
            pass
        return len(data)

    def _chapter_reader(self, chapter, sizes):
        """``read_at`` over chunks the store re-proves by hash."""
        def read_at(offset, count):
            end = min(chapter.size_bytes, offset + count)
            pieces, position = [], 0
            for chunk_hash, chunk_size in zip(chapter.chunk_hashes,
                                              sizes):
                if position + chunk_size > offset and position < end:
                    data = self.store.get_chunk(chunk_hash)
                    if data is None or len(data) != chunk_size:
                        raise OSError("proven chunk moved")
                    pieces.append(data[max(0, offset - position):
                                       end - position])
                position += chunk_size
            return b"".join(pieces)
        return read_at

    def _chapter_duration(self, chapter, local_chunks: set,
                          budget: list) -> tuple:
        """``(seconds, estimated, format)`` measured from the audio
        held here, ``(None, False, None)`` when unknown. The format
        is the same probe's proven container and codec
        (``"ogg-opus"``, ``"mp2"`` -- Layer II is not MP3 --
        ``"m4a"`` with no codec word, because the probe walks that
        container only and ALAC would wear an AAC promise), so the
        player can ask the browser before a dead src calls a whole
        chapter invalid; it rides this cache and this budget, and
        a chapter whose length proves nothing still names its
        format. Never the
        manifest's word -- a curator can declare any length, and
        an unmeasurable upload was born with a display guess. The
        1 MiB window ingest probes, from hash-proven chunks, once
        per fingerprint, cached in memory and persisted across
        restarts (cycle 107 -- the fingerprint is a hash of the
        measured bytes themselves, so a saved value cannot drift
        onto different audio): a poll never re-probes
        or re-hashes audio. Exact from sample counts (WAV, FLAC, a
        chapter held whole), from the Ogg final granule, and from
        the M4A mvhd wherever the moov sits -- the tail read by
        offset from the same proven chunks, bounded, never the
        whole chapter in memory; a longer MP3/AAC, or a tail that
        proves nothing, is the real size at the window's bitrate,
        said estimated, never a 128 kbit/s invention. Missing or
        mismatched chunks
        are not cached, the chapter may still arrive whole. A
        poll measures only ``budget`` new chapters, so a big shelf
        fills in over polls instead of freezing the first answer.
        """
        from .audio_probe import probe_bytes
        if not chapter.chunk_hashes or any(
                c not in local_chunks for c in chapter.chunk_hashes):
            return None, False, None
        fingerprint = self._chapter_fingerprint(chapter)
        if fingerprint in self._chapter_durations:
            return self._chapter_durations[fingerprint]
        if budget[0] <= 0:
            return None, False, None
        budget[0] -= 1
        try:
            sizes = [(self.root / "node" / "chunks" / c).stat().st_size
                     for c in chapter.chunk_hashes]
            if sum(sizes) != chapter.size_bytes:
                return None, False, None
            reader = self._chapter_reader(chapter, sizes)
            head, head_total, audio, id3_tag = self._audio_window(
                reader, chapter.size_bytes, 1024 * 1024)
            info = probe_bytes(head, total_size=head_total)
            exact = None
            if not info.duration_seconds and not id3_tag \
                    and info.format in ("ogg", "m4a"):
                from .audio_probe import duration_from_tail
                exact = duration_from_tail(
                    reader, chapter.size_bytes, head)
        except (ValueError, OSError):
            return None, False, None
        seconds, estimated, measured_format = None, False, None
        if not (id3_tag and info.format != "mp3"):
            if info.format == "mp3":
                measured_format = info.codec  # the proven layer
            elif info.format in ("ogg", "webm") and info.codec:
                measured_format = f"{info.format}-{info.codec}"
            elif info.format != "unknown":
                measured_format = info.format
            if exact:
                seconds = round(exact, 3)
            elif info.duration_seconds:
                seconds = round(info.duration_seconds, 3)
                estimated = info.estimated
            elif info.bitrate_kbps and audio:
                seconds = round(audio * 8
                                / (info.bitrate_kbps * 1000), 3)
                estimated = True
        result = (seconds, estimated, measured_format)
        if len(self._chapter_durations) >= MAX_CHAPTER_DURATIONS:
            self._chapter_durations.clear()
        self._chapter_durations[fingerprint] = result
        self._note_duration_measured()
        return result

    def _chapter_playable(self, chapter, local_chunks: set) -> bool:
        """True only when this chapter can really play right now.

        Every named chunk proven against its hash, proven sizes
        adding up to the declared size, first bytes real audio --
        the finished-download gate, so verified text is never
        promised as listening. Serving re-verifies again.
        """
        if not chapter.chunk_hashes or \
                any(c not in local_chunks for c in chapter.chunk_hashes):
            return False
        sizes = [self._verified_chunk_size(c)
                 for c in chapter.chunk_hashes]
        if any(size is None for size in sizes) or \
                sum(sizes) != chapter.size_bytes:
            return False
        fingerprint = self._chapter_fingerprint(chapter)
        ok = self._chapter_head_ok.get(fingerprint)
        if ok is None:
            # Content-addressed: the fingerprint names the hashes, so
            # the window can never change under this cache. The same
            # 64 KiB a finished download probes, sliced out of only
            # the chunks that hold it -- a cover-art tag is skipped by
            # offset, never joined into memory on a status poll, and
            # tiny chunks join up to the window and no further.
            try:
                head, head_total, _audio, id3_tag = self._audio_window(
                    self._chapter_reader(chapter, sizes),
                    chapter.size_bytes, 65536)
            except (ValueError, OSError):
                return False
            ok = self._audio_head_ok(head, head_total, mp3_only=id3_tag)
            if len(self._chapter_head_ok) >= 20000:
                self._chapter_head_ok.clear()
            self._chapter_head_ok[fingerprint] = ok
        return ok

    def _transcript_verified(self, transcript_hash: str) -> bool:
        """True when the stored transcript chunk proves its hash.

        The bytes are hashed once per process -- a fresh process
        always re-verifies, since silent disk corruption does not
        move timestamps -- and only then is the stat signature
        trusted for later status polls, the same model as verified
        chapter audio. The signature must be identical before and
        after the read, so a file swapped mid-check is never cached
        as proven. Serving itself never uses this cache: every
        transcript answer re-verifies the bytes it sends.
        """
        if not _HEX64.match(transcript_hash or ""):
            return False
        path = self.root / "node" / "chunks" / transcript_hash
        try:
            signature = self._stat_signature(path.stat())
        except OSError:
            self._verified_transcripts.pop(transcript_hash, None)
            return False
        if self._verified_transcripts.get(transcript_hash) == signature:
            return True
        try:
            # get_chunk re-hashes the bytes and refuses corruption
            # or an oversize file instead of returning either.
            data = self.store.get_chunk(transcript_hash)
        except (ValueError, OSError):
            data = None
        if data is None:
            self._verified_transcripts.pop(transcript_hash, None)
            return False
        try:
            if self._stat_signature(path.stat()) == signature:
                if len(self._verified_transcripts) >= 20000:
                    self._verified_transcripts.clear()
                self._verified_transcripts[transcript_hash] = signature
        except OSError:
            pass  # proven just now; the next poll simply re-checks
        return True

    def transcript_bytes(self, work_id: str,
                         index: int) -> bytes | None:
        """Verified WebVTT bytes for one chapter, or ``None``.

        A chapter's ``transcript_hash`` is the SHA-256 of its WebVTT
        bytes, stored and replicated as an ordinary chunk, so the
        store's own re-verification on read is the whole proof:
        bytes that no longer hash to what the manifest declared are
        never served. Unknown, blocked, undeclared, not downloaded
        and corrupted all answer ``None`` -- the interface gets one
        honest "not available here", never unverified text and
        never a local path. The work id and the hash come from the
        validated manifest, never from the request, so no request
        can name a file.
        """
        if not _HEX64.match(work_id or "") \
                or not isinstance(index, int) \
                or isinstance(index, bool) or index < 0:
            return None
        if work_id in self._serving_blocked_ids():
            return None
        manifest = self._manifest_of(work_id)
        if manifest is None or index >= len(manifest.chapters):
            return None
        transcript_hash = manifest.chapters[index].transcript_hash
        if not transcript_hash:
            return None
        try:
            return self.store.get_chunk(transcript_hash)
        except (ValueError, OSError):
            return None

    # -- serving the shelf (rate/concurrency/bandwidth capped) --------------

    def _rate_ok(self, source_ip: str) -> bool:
        return self._rate_wait(source_ip) is None

    def _rate_wait(self, source_ip: str) -> int | None:
        """None inside the cap, else seconds until a slot frees.

        The cap is exactly what it always was; the refusal only
        learns to name its own pause (when the oldest request in
        the sliding minute expires), so an honest client waits
        once instead of guessing -- or hammering.
        """
        now = time.monotonic()
        with self._lock:
            bucket = [t for t in self._rate.get(source_ip, [])
                      if now - t < 60]
            if len(bucket) >= SERVE_RATE_PER_MINUTE:
                self._rate[source_ip] = bucket
                return max(1, int(60 - (now - min(bucket))) + 1)
            bucket.append(now)
            self._rate[source_ip] = bucket
            if len(self._rate) > 10000:
                self._rate = {source_ip: bucket}
            return None

    def _pace(self, byte_count: int) -> None:
        """Aggregate upload pacing: a shelf must not saturate the
        home link or cook a cheap machine."""
        with self._bandwidth_lock:
            now = time.monotonic()
            start = max(now, self._bandwidth_next)
            self._bandwidth_next = start + \
                byte_count / SERVE_BYTES_PER_SECOND
            delay = start - now
        if delay > 0:
            # Interruptible: switching the network off must not
            # leave an upload pacing itself out for seconds after.
            self._stop.wait(min(delay, 10.0))

    def _blocked_chunk_hashes(self) -> set[str]:
        """Chunks belonging only to blocked works (never served).

        A chunk shared with an allowed work stays servable. Cached
        against the blocked set + manifest list, both cheap to
        compare, so serving does not rescan manifests per chunk.
        """
        blocked = self._serving_blocked_ids()
        if not blocked:
            return set()
        manifest_ids = tuple(self.store.manifest_ids())
        cache_key = (tuple(sorted(blocked)), manifest_ids)
        cached = self._blocked_chunk_cache
        if cached and cached[0] == cache_key:
            return cached[1]
        blocked_chunks: set[str] = set()
        allowed_chunks: set[str] = set()
        for work_id in manifest_ids:
            manifest = self._manifest_of(work_id)
            if manifest is None:
                continue
            target = blocked_chunks if work_id in blocked \
                else allowed_chunks
            for chapter in manifest.chapters:
                target.update(chapter.chunk_hashes)
                if chapter.transcript_hash:
                    target.add(chapter.transcript_hash)
        result = blocked_chunks - allowed_chunks
        self._blocked_chunk_cache = (cache_key, result)
        return result

    def serve_bytes(self, path: str) -> tuple[int, bytes, str]:
        """Answer one peer request path from the shelf.

        Shared by the direct HTTP server and the relay client, so a
        relayed fetch gets exactly the same bytes (and the requester
        verifies hashes/signatures either way). No uploads, no
        directory listing, no local paths in any answer.
        """
        if path == "/health":
            body = {"status": "ok",
                    "chunks": len(self.store.chunk_hashes()),
                    "manifests": len(self.store.manifest_ids())}
            return 200, canonical_json(body), "application/json"
        if path == "/vox/announcement":
            return 200, canonical_json(self.my_announcement()), \
                "application/json"
        if path == "/vox/catalog":
            return 200, canonical_json(
                self.my_catalog().to_dict()), "application/json"
        if path == "/vox/catalogs":
            return 200, canonical_json(self.catalogs_payload()), \
                "application/json"
        if path == "/vox/peers":
            return 200, canonical_json(self.peers_payload()), \
                "application/json"
        if path.startswith("/chunks/"):
            chunk_hash = path[len("/chunks/"):]
            if not _HEX64.match(chunk_hash) or \
                    chunk_hash in self._blocked_chunk_hashes():
                return 404, b'{"error":"not found"}', "application/json"
            try:
                data = self.store.get_chunk(chunk_hash)
            except (ValueError, OSError):
                return 500, b'{"error":"corrupted"}', "application/json"
            if data is None:
                return 404, b'{"error":"not found"}', "application/json"
            return 200, data, "application/octet-stream"
        if path.startswith("/manifests/"):
            work_id = path[len("/manifests/"):]
            if not _HEX64.match(work_id) or \
                    work_id in self._serving_blocked_ids():
                return 404, b'{"error":"not found"}', "application/json"
            try:
                manifest = self.store.get_manifest(work_id)
            except (ValueError, OSError):
                return 500, b'{"error":"corrupted"}', "application/json"
            if manifest is None:
                return 404, b'{"error":"not found"}', "application/json"
            return 200, canonical_json(manifest), "application/json"
        if path.startswith("/vox/have/"):
            work_id = path[len("/vox/have/"):]
            have = bool(_HEX64.match(work_id)) and \
                work_id not in self._serving_blocked_ids() and \
                self._manifest_of(work_id) is not None
            complete = have and self.work_complete(work_id)
            return 200, canonical_json(
                {"have": have, "complete": complete}), \
                "application/json"
        return 404, b'{"error":"not found"}', "application/json"

    def make_node_server(self):
        import http.server
        service = self

        class Handler(HeaderDeadlineMixin,
                      http.server.BaseHTTPRequestHandler):
            server_version = "CypherAudioNode"
            sys_version = ""
            protocol_version = "HTTP/1.1"
            timeout = 10

            def version_string(self):
                return "CypherAudioNode"

            def log_message(self, format, *args):  # noqa: A002
                pass

            def _answer(self, head_only=False):
                if not service.config["enabled"]:
                    body = b'{"error":"network off"}'
                    self._send(503, body, "application/json", head_only)
                    return
                pause = service._rate_wait(self.client_address[0])
                if pause is not None:
                    self._send(429, b'{"error":"too many requests"}',
                               "application/json", head_only,
                               retry_after=pause)
                    return
                if not service._serve_semaphore.acquire(
                        blocking=False):
                    self._send(503, b'{"error":"busy"}',
                               "application/json", head_only,
                               retry_after=5)
                    return
                try:
                    path = urllib.parse.urlsplit(self.path).path
                    status, body, content_type = \
                        service.serve_bytes(path)
                    if status == 200 and len(body) > 65536:
                        service._pace(len(body))
                    if not service.config["enabled"]:
                        self._send(503, b'{"error":"network off"}',
                                   "application/json", head_only)
                        return
                    self._send(status, body, content_type, head_only)
                except (OSError, ValueError):
                    pass
                except Exception:
                    # Last resort: a bug in one answer must be a 500,
                    # never a silently dropped connection.
                    try:
                        self._send(500, b'{"error":"internal"}',
                                   "application/json", head_only)
                    except OSError:
                        pass
                finally:
                    service._serve_semaphore.release()

            def _send(self, status, body, content_type, head_only,
                      retry_after=None):
                self.send_response(status)
                if retry_after is not None:
                    self.send_header("Retry-After", str(retry_after))
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if body and not head_only:
                    self.wfile.write(body)

            def do_GET(self):
                self._answer()

            def do_HEAD(self):
                self._answer(head_only=True)

            def _refuse(self):
                # The shelf is read-only for peers: no uploads, so a
                # hostile peer cannot fill this disk.
                self.close_connection = True
                self._send(405, b'{"error":"method not allowed"}',
                           "application/json", False)

            do_POST = _refuse
            do_PUT = _refuse
            do_DELETE = _refuse
            do_PATCH = _refuse

        last_error: OSError | None = None
        ports = [self.node_port] + [self.node_port + offset
                                    for offset in range(1, 10)] \
            if self.node_port else [0]
        for port in ports:
            try:
                return BoundedThreadingHTTPServer(
                    ("0.0.0.0", port), Handler,
                    max_connections=SERVE_MAX_CONNECTIONS)
            except OSError as exc:
                last_error = exc
                continue
        raise NetworkError(
            "Não consegui abrir a porta da rede "
            f"({self.node_port}). Outro programa pode estar usando "
            "as portas vizinhas; feche-o e tente de novo.",
            code="node_port_busy", params=(self.node_port,)) \
            from last_error

    # -- relay client (meeting point carries fetches for NATted nodes) ------

    def _relay_poll(self, point: str, private_hex: str,
                    public_key: str) -> tuple[dict, int]:
        """One relay poll; returns (data, proof version used).

        The current proof signs a fresh random nonce that the
        meeting point spends on first use, so a poll captured in
        flight (relays are plain HTTP unless their owner puts
        HTTPS in front, and the proof rides in the address) cannot
        be replayed to drain this shelf's queue and starve its
        requesters. A nonce is required rather than remembering
        signatures: signatures are deterministic, and a busy
        shelf legitimately polls twice inside one second, which
        used to mean the identical proof twice.

        The point's own run name (its ``point_id`` at /health) is
        signed in as well, so a captured poll fits no other
        meeting point and not even this one after a restart. A
        point running old code names no run; only that -- never a
        mere refusal, which a busy registry or a drifted clock
        also produces -- earns the legacy proof, remembered per
        point for an hour and then probed again. The honest
        limits: at a legacy point this shelf stays replayable
        inside the freshness window, and an active attacker in
        flight on plain HTTP who edits the /health answer can
        still make a current point look legacy -- a point that
        has seen a nonce poll from this identity refuses legacy
        ones, and HTTPS removes the position entirely.
        """
        def attempt(point_id: str | None) -> dict:
            ts = _now()
            fields = {"public_key": public_key, "ts": ts}
            if point_id is not None:
                nonce = secrets.token_hex(16)
                fields["nonce"] = nonce
                message = (f"vox-relay-poll/2:{point_id}:"
                           f"{public_key}:{ts}:{nonce}")
            else:
                message = f"vox-relay-poll:{public_key}:{ts}"
            fields["signature"] = sign(private_hex, message.encode())
            query = urllib.parse.urlencode(fields)
            return _http_get_json(
                point, f"/relay/poll?{query}", cap=262144,
                timeout=35, stop=self._stop)

        def refused(exc: OSError) -> bool:
            # _http_request reports a non-2xx answer exactly so.
            return str(exc) == "HTTP 403"

        def run_name() -> str | None:
            health = _http_get_json(point, "/health", cap=4096,
                                    timeout=8, stop=self._stop)
            name = health.get("point_id") \
                if isinstance(health, dict) else None
            if isinstance(name, str) and \
                    re.fullmatch(r"[0-9a-f]{32}", name):
                if len(self._relay_point_ids) > 1000:
                    self._relay_point_ids = {}
                self._relay_point_ids[point] = name
                return name
            self._relay_point_ids.pop(point, None)
            return None

        def legacy() -> tuple[dict, int]:
            data = attempt(None)
            if len(self._relay_legacy_until) > 1000:
                self._relay_legacy_until = {}
            self._relay_legacy_until[point] = \
                time.monotonic() + RELAY_LEGACY_PROBE_SECONDS
            return data, 1

        if time.monotonic() < self._relay_legacy_until.get(point, 0.0):
            try:
                return attempt(None), 1
            except OSError as exc:
                if not refused(exc):
                    raise
                # It changed under us (upgraded, replaced): probe
                # properly again instead of waiting out the hour.
                self._relay_legacy_until.pop(point, None)
        point_id = self._relay_point_ids.get(point) or run_name()
        if point_id is None:
            return legacy()
        try:
            return attempt(point_id), 2
        except OSError as exc:
            if not refused(exc):
                raise
            # A restart renames the run; learn the new name once
            # and retry. The same name refusing is a real refusal
            # (drifted clock, say) and is never downgraded around.
            fresh = run_name()
            if fresh is None:
                return legacy()
            if fresh == point_id:
                raise
            return attempt(fresh), 2

    def _relay_loop(self, point: str,
                    generation: int | None = None) -> None:
        identity = self.ensure_identity()
        private_hex = identity["private_key"]
        public_key = identity["public_key"]

        def alive() -> bool:
            return not self._stop.is_set() and \
                self.config["enabled"] and \
                (generation is None
                 or generation == self._runtime_generation)

        while alive():
            try:
                _http_post_json(point, "/announce", {
                    "announcement": self.my_announcement(
                        relay=point, public_only=True)},
                    timeout=8, stop=self._stop)
                data, proof_version = self._relay_poll(
                    point, private_hex, public_key)
                # The poll may have blocked while the user switched
                # off: serve nothing that arrived after that.
                if not alive():
                    return
                for request in (data.get("requests") or [])[:32]:
                    if not alive():
                        return
                    path = request.get("path") or ""
                    request_id = request.get("id") or ""
                    if not isinstance(path, str) or \
                            not isinstance(request_id, str):
                        continue
                    status, body, _type = self.serve_bytes(path)
                    if len(body) > 4 * 1024 * 1024:
                        status, body = 413, b'{"error":"too large"}'
                    _http_post_json(
                        point, "/relay/respond",
                        _relay_respond_payload(
                            private_hex, public_key, request_id,
                            status, body, proof_version),
                        timeout=15, stop=self._stop)
            except Exception:
                self._stop.wait(10)

    # -- lifecycle -------------------------------------------------------------

    def _persist_choice(self) -> None:
        """Save the switch position, best effort, never wedging it.

        A full disk must not leave the network running after the
        user switched it off, nor a half-started runtime that
        refuses every later switch-on. The choice takes effect in
        this session either way; if it could not be written, that
        is said plainly instead of raised.
        """
        try:
            self._save_config()
            self._choice_warning = None
        except OSError:
            self._choice_warning = (
                "Não consegui guardar esta escolha no disco "
                "(talvez ele esteja cheio). Ela vale agora, mas ao "
                "abrir o VOX de novo confira o interruptor da rede.")

    def set_enabled(self, enabled: bool) -> dict:
        """The opt-in switch. Persisted; off stops announce/serve/sync.

        Order matters on a bad disk. Off: stop everything first,
        then persist -- saving first once left the server serving
        with the switch showing off, and the wedged runtime then
        swallowed the next switch-on. On: bind first, persist
        after, so a port that cannot be opened never leaves a
        persisted "on" with nothing running.
        """
        if enabled:
            self.ensure_identity()
            with self._lock:
                self.config["enabled"] = True
            try:
                self._start_runtime()
            except BaseException:
                with self._lock:
                    self.config["enabled"] = False
                self._stop.set()
                raise
            self._persist_choice()
            self._kick_download_intents()
            self.sync_async()
        else:
            with self._lock:
                self.config["enabled"] = False
            self._stop_runtime()
            self._persist_choice()
        return self.status()

    def start_if_enabled(self) -> None:
        """App start: resume only a choice the user already made."""
        if self.config["enabled"]:
            self.ensure_identity()
            self._start_runtime()
            self._kick_download_intents()
            self.sync_async()

    def _start_runtime(self) -> None:
        with self._lock:
            if self._server is not None:
                return
            self._runtime_generation += 1
            generation = self._runtime_generation
            self._stop.clear()
            self._server = self.make_node_server()
            server = self._server
        thread = threading.Thread(target=server.serve_forever,
                                  daemon=True, name="vox-node")
        thread.start()
        self._threads.append(thread)
        if self.enable_lan:
            lan = threading.Thread(
                target=self._lan_loop, kwargs={
                    "generation": generation},
                daemon=True, name="vox-lan")
            lan.start()
            self._threads.append(lan)
        periodic = threading.Thread(
            target=self._periodic_loop, args=(generation,),
            daemon=True, name="vox-periodic")
        periodic.start()
        self._threads.append(periodic)
        for point in list(self.config["meeting_points"]):
            relay = threading.Thread(
                target=self._relay_loop, args=(point, generation),
                daemon=True, name="vox-relay")
            relay.start()
            self._threads.append(relay)
        if self.seed_starter and not self._seeding:
            self._seeding = True

            def seed():
                try:
                    self.seed_starter_shelf()
                finally:
                    self._seeding = False
            threading.Thread(target=seed, daemon=True,
                             name="vox-seed").start()
        if self.enable_upnp:
            def map_port():
                detailed = upnp_map_port_detailed(
                    self.actual_node_port())
                if not detailed:
                    return
                address, control, port = detailed
                if generation != self._runtime_generation or \
                        not self.config["enabled"]:
                    # Switched off while mapping: close the hole
                    # again instead of leaving it behind.
                    upnp_unmap_port(control, port)
                    return
                self._public_address = address
                self._upnp_mapping = (control, port)
            threading.Thread(target=map_port, daemon=True,
                             name="vox-upnp").start()

    def _periodic_loop(self, generation: int | None = None) -> None:
        while not self._stop.wait(self.sync_interval):
            if not self.config["enabled"] or \
                    (generation is not None
                     and generation != self._runtime_generation):
                return
            # Its own thread: a round whose followed audio travels
            # for hours must not stop the clock that starts rounds.
            # The gossip and automatic locks bound what overlaps.
            self.sync_async()

    def _stop_runtime(self) -> None:
        """Stop everything now: flag first (sync/download/relay/
        serving check it at every step), then close the server and
        remove the router mapping this runtime opened."""
        self._stop.set()
        self._intent_wake.set()
        with self._lock:
            self._runtime_generation += 1
            server, self._server = self._server, None
            mapping, self._upnp_mapping = self._upnp_mapping, None
            self._public_address = None
        if server is not None:
            server.shutdown()
            server.server_close()
        if mapping is not None:
            upnp_unmap_port(mapping[0], mapping[1])

    def stop(self) -> None:
        """App closing: stop runtime, keep the persisted choice."""
        self._stop_runtime()
        try:
            # Saves a sync round was still deferring land now;
            # a refusing disk never wedges the closing itself.
            self._flush_saves()
        except OSError:
            pass
        if self._durations_dirty:
            # The coalesced duration cache lands too (cycle 107);
            # _save_chapter_durations already swallows OSError.
            self._save_chapter_durations()

    # -- status for the interface ----------------------------------------------

    def status(self) -> dict:
        enabled = bool(self.config["enabled"])
        works = self.network_works()
        curators: dict[str, dict] = {}
        for work in works:
            key = work["curator"]
            if not key:
                continue
            entry = curators.setdefault(key, {
                "public_key": key, "name": work["curator_name"],
                "trust": work["trust"], "works": 0})
            entry["works"] += 1
        # Blocked curators stay listed, named, with the way back:
        # their catalog is gone, so without this the block was
        # irreversible from the interface.
        for key in self.config["blocked_curators"]:
            if isinstance(key, str) and key not in curators:
                curators[key] = {
                    "public_key": key,
                    "name": _display_curator_name(
                        self.config["blocked_curator_names"].get(key)
                        or f"Curador {key[:12]}…", key),
                    "trust": "blocked",
                    "works": len(self.config["blocked_curator_works"]
                                 .get(key) or [])}
        fresh_after = _now() - max(2 * self.sync_interval, 900)
        peers = self._peers_snapshot()
        with self._lock:
            own_count = len(self.own_work_ids)
            downloads = {key: dict(value)
                         for key, value in self._downloads.items()}
        peers_online = sum(
            1 for record in peers
            if (_clean_int(record.get("last_ok")) or 0) >= fresh_after
            or (_clean_int((record.get("announcement") or {})
                           .get("expires_at")
                           if isinstance(record.get("announcement"),
                                         dict) else None) or 0)
            > _now())
        return {
            "enabled": enabled,
            "connected": enabled and self._server is not None,
            "seeding": self._seeding,
            "peers_online": peers_online,
            "peers_known": len(peers),
            "last_sync_at": self.last_sync_at,
            "new_works_last_sync": self.new_works_last_sync,
            "last_sync_peers": self.last_sync_peers,
            # The gossip lock is the truth: followed audio travels
            # outside it and says so on its own card, so this never
            # claims a sync that is really a download.
            "syncing": self._sync_lock.locked(),
            # Earned wrong-clock verdict or None (counts only); the
            # acceptance windows never moved for it.
            "clock_diagnosis": self._clock_diagnosis(),
            "own_works": own_count,
            "network_works_count": sum(
                1 for w in works if w["trust"] != "own"),
            "my_addresses": self.my_addresses() if enabled else [],
            "public_key": self.public_key,
            "curator_name": self.curator_name(),
            "shelf_name": self.config.get("shelf_name") or "",
            "sync_policy": self.sync_policy_dict(),
            "manual_peers": list(self.config["manual_peers"]),
            "meeting_points": list(self.config["meeting_points"]),
            "works": works,
            "curators": sorted(curators.values(),
                               key=lambda c: c["name"].casefold()),
            "blocked_works": self._blocked_works_view(),
            "downloads": downloads,
            "download_intents": self._download_intents_view(),
            # Asks whose work left the list above: identity and
            # reason for their own card, empty in the common case.
            # An older interface simply never reads the field.
            "waiting_asks": self._waiting_asks_view(works),
            "last_import": self.last_import,
            "last_error": self.last_error or self._choice_warning,
            # The interface offers bundles only when the local app
            # says it has the door; an older app shows neither form.
            "bundles": True,
            "bundle_preview": True,
            # Same rule: no Details button an older app cannot serve.
            "work_details": True,
            "bundle_max_bytes": MAX_BUNDLE_TOTAL_BYTES,
            "shelf_disk": self._disk_status(),
            "sync_interval_seconds": self.sync_interval,
            "peers_per_round": PEERS_PER_ROUND,
        }


# ---------------------------------------------------------------------------
# local API for the installed app's interface (loopback only)
# ---------------------------------------------------------------------------

_AUDIO_TYPES = {
    ".ogg": "audio/ogg", ".mp3": "audio/mpeg", ".wav": "audio/wav",
    ".flac": "audio/flac", ".m4a": "audio/mp4", ".aac": "audio/aac",
    ".webm": "audio/webm",
    ".audio": "application/octet-stream",
}
# Digit-capped like the player server: an unbounded \d* fed int()
# a thousands-of-digits Range. 18 digits covers any real file.
_RANGE_RE = re.compile(r"^bytes=(\d{0,18})-(\d{0,18})$")
_RANGE_MAX_LENGTH = 64
# Chapter indexes are plain decimal, digit-capped like Range: a sign,
# a dot, spaces or thousands of digits are a malformed request, not
# a chapter. Five digits cover every manifest the format allows.
_CHAPTER_INDEX_RE = re.compile(r"[0-9]{1,5}")


def _api_send(handler, status: int, payload: object) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(body)



def _drain_unread_body(handler, bound: int = 8 * 1024 * 1024) -> None:
    """Read a bounded part of a body this handler will not use.

    Answering a refusal without reading the body and then closing
    makes TCP reset the connection while the caller is still
    sending, so the caller sees a broken pipe and never the plain
    refusal. Past the bound the connection simply closes, which a
    hostile giant upload deserves anyway. The whole drain gets a
    short total grace (2 s) through the header-deadline slot the
    server's deadline reader already honours on every recv: a
    sender still sending is drained, a declared length nobody is
    actually sending (a hostile header naming a gigabyte over a
    two-byte body) stops the drain at the grace instead of holding
    the refusal hostage until some far per-read timeout -- the
    refusal itself is the answer, promptly. A handler without that
    machinery keeps its ordinary per-read timeout, as before.
    """
    try:
        length = int(handler.headers.get("Content-Length") or 0)
    except (TypeError, ValueError):
        length = 0
    remaining = min(max(length, 0), bound)
    has_deadline = hasattr(handler, "_header_deadline")
    old_deadline = getattr(handler, "_header_deadline", None)
    if has_deadline:
        handler._header_deadline = time.monotonic() + 2.0
    try:
        with contextlib.suppress(OSError):
            while remaining > 0:
                chunk = handler.rfile.read(min(remaining, 65536))
                if not chunk:
                    break
                remaining -= len(chunk)
    finally:
        if has_deadline:
            handler._header_deadline = old_deadline
    handler.close_connection = True


def _api_refuse(handler, status: int, message: str) -> None:
    """A gate refusal the caller can actually read.

    Refusing before the request body is read and then closing the
    socket makes TCP reset the connection, and the 403 is lost with
    it -- the caller sees a broken pipe, never the plain refusal
    (reproduced with a half-megabyte bundle). Drain a bounded part
    of the unread body first (see _drain_unread_body).
    """
    _drain_unread_body(handler)
    _api_send(handler, status, {"erro": message})


def _api_read_json(handler, cap: int = 4 * 1024 * 1024) -> dict:
    length = int(handler.headers.get("Content-Length") or 0)
    if length <= 0:
        raise NetworkError("Pedido inválido.", code="invalid_request")
    if length > cap:
        # Same broken-pipe trap as the gate refusals, one layer
        # down: raising here without reading the body lost the 400
        # whenever the caller was still sending (a ~600 KB body
        # over the listener-memory cap, sent slowly, broke the
        # sender's pipe on the CI runner while loopback-fast local
        # runs finished sending first -- cycle 83). Drain the
        # bounded body, then refuse in plain words.
        _drain_unread_body(handler)
        raise NetworkError("Pedido inválido.", code="invalid_request")
    raw = handler.rfile.read(length)
    data = _loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise NetworkError("Pedido inválido.", code="invalid_request")
    return data


def handle_local_api(service: NetworkService, handler) -> bool:
    """Serve ``/api/rede/*`` on the loopback player server.

    Returns True when the path was an API path. Mutations require the
    ``X-VOX`` header (a cross-site form cannot set it, so a random
    website in the user's browser cannot switch the network on) and
    a loopback Host. Errors are Portuguese and actionable.
    """
    parsed = urllib.parse.urlsplit(handler.path)
    path = parsed.path
    if not path.startswith("/api/rede/"):
        return False
    host = (handler.headers.get("Host") or "").lower()
    # As the player handler parses it: split(":") alone made the
    # IPv6 spellings below dead letters ("[::1]:8766" -> "[").
    host = host.split("]", 1)[0] + "]" if host.startswith("[") \
        else host.split(":", 1)[0]
    if host not in ("127.0.0.1", "localhost", "[::1]", "::1"):
        _api_refuse(handler, 403, "Acesso recusado.")
        return True
    try:
        if handler.command == "GET" and path == "/api/rede/status":
            _api_send(handler, 200, service.status())
            return True
        if handler.command == "GET" and path == "/api/rede/memoria":
            # The person's places are private: the read carries
            # the same gate as every mutation (loopback Host
            # above, X-VOX here), so a random website can neither
            # read nor write them -- a cross-site fetch cannot set
            # the header without a preflight this server never
            # answers, and no CORS word is ever sent.
            if handler.headers.get("X-VOX") != "1":
                _api_refuse(handler, 403, "Acesso recusado.")
                return True
            _api_send(handler, 200, service.listener_memory())
            return True
        if handler.command == "GET" and \
                path == "/api/rede/exportar-diretorio":
            body = json.dumps(service.export_directory(),
                              ensure_ascii=False, indent=1).encode()
            handler.send_response(200)
            handler.send_header("Content-Type", "application/json")
            handler.send_header(
                "Content-Disposition",
                'attachment; filename="vox-diretorio.json"')
            handler.send_header("Content-Length", str(len(body)))
            handler.end_headers()
            handler.wfile.write(body)
            return True
        if handler.command == "GET" and \
                path.startswith("/api/rede/audio/"):
            parts = path.split("/")
            if len(parts) != 6:
                _api_send(handler, 404, {"erro": "Obra não encontrada."})
                return True
            work_id, index_text = parts[4], parts[5]
            try:
                index = int(index_text)
            except ValueError:
                _api_send(handler, 404, {"erro": "Capítulo inválido."})
                return True
            audio_path = service.chapter_file(work_id, index)
            if audio_path is None:
                _api_send(handler, 404, {
                    "erro": "Este capítulo ainda não está completo "
                            "e verificado neste aparelho, então nada "
                            "dele foi tocado. Baixe a obra da rede e "
                            "aguarde este capítulo chegar."})
                return True
            _serve_audio_file(handler, audio_path)
            return True
        if handler.command == "GET" and \
                path.startswith("/api/rede/transcricao/"):
            parts = path.split("/")
            if len(parts) != 6 or not _HEX64.match(parts[4]) \
                    or not _CHAPTER_INDEX_RE.fullmatch(parts[5]):
                _api_send(handler, 404,
                          {"erro": "Transcrição não encontrada."})
                return True
            body = service.transcript_bytes(parts[4], int(parts[5]))
            if body is None:
                _api_send(handler, 404, {
                    "erro": "A transcrição deste capítulo não está "
                            "disponível neste aparelho: ela pode não "
                            "existir para esta obra, ainda não ter "
                            "baixado, ou o arquivo guardado não ter "
                            "passado na conferência. Baixe a obra da "
                            "rede e tente de novo."})
                return True
            handler.send_response(200)
            handler.send_header("Content-Type",
                                "text/vtt; charset=utf-8")
            handler.send_header("Content-Length", str(len(body)))
            handler.send_header("Cache-Control", "no-store")
            # Hash-verified is not the same as well-formed: a
            # curator's bytes must stay transcript text, never be
            # sniffed into a page on this loopback origin.
            handler.send_header("X-Content-Type-Options", "nosniff")
            handler.end_headers()
            handler.wfile.write(body)
            return True
        if handler.command != "POST":
            _api_refuse(handler, 405, "Método não permitido.")
            return True
        if handler.headers.get("X-VOX") != "1":
            _api_refuse(handler, 403, "Acesso recusado.")
            return True
        if path == "/api/rede/memoria":
            # Same gate as every mutation, its own small byte cap:
            # a hundred places are far under it, and a giant or
            # deep body is a plain refusal, never a freeze.
            _api_send(handler, 200, service.update_listener_memory(
                _api_read_json(handler, cap=MAX_LISTENER_MEMORY_BYTES)))
            return True
        if path == "/api/rede/adicionar-audio":
            query = urllib.parse.parse_qs(parsed.query)
            title = (query.get("titulo") or [""])[0][:500]
            author = (query.get("autor") or [""])[0][:500]
            license_text = (query.get("licenca") or [""])[0][:500]
            language = (query.get("idioma") or ["pt-BR"])[0][:50]
            # Opt-in only, exactly "1": absent is the whole file,
            # byte for byte, as every older interface sends it.
            split_long = (query.get("dividir") or ["0"])[0] == "1"
            split_outcome: dict = {}
            length = int(handler.headers.get("Content-Length") or 0)
            # An optional transcript rides FIRST in the same body,
            # its byte count declared here, the audio after it: one
            # request, so the browser's real sent percentage covers
            # the whole thing, and no staged half-upload can linger.
            # Absent (or zero) is the old raw-audio upload, unchanged.
            declared = (query.get("transcricao_bytes") or ["0"])[0]
            if not re.fullmatch(r"[0-9]{1,7}", declared):
                raise NetworkError(
                    "O tamanho declarado da transcrição não é um "
                    "número válido; nada foi guardado. Tente de novo.",
                    code="upload_transcript_size_invalid")
            transcript_length = int(declared)
            if transcript_length > MAX_TRANSCRIPT_BYTES:
                raise NetworkError(
                    "A transcrição é grande demais para um capítulo "
                    "(o limite é de 4 MB de texto, dias de fala). "
                    "Nada foi guardado.",
                    code="upload_transcript_too_large")
            if transcript_length and transcript_length >= length:
                raise NetworkError(
                    "A transcrição declarada não deixa áudio nenhum "
                    "no envio; nada foi guardado. Tente de novo.",
                    code="upload_transcript_no_audio")
            if length - transcript_length <= 0 or \
                    length - transcript_length > MAX_UPLOAD_BYTES:
                raise NetworkError(
                    "O arquivo de áudio é grande demais ou está vazio.",
                    code="upload_size_invalid")
            transcript = None
            if transcript_length:
                pieces = []
                remaining = transcript_length
                while remaining > 0:
                    piece = handler.rfile.read(min(remaining, 262144))
                    if not piece:
                        break
                    pieces.append(piece)
                    remaining -= len(piece)
                if remaining > 0:
                    raise NetworkError(
                        "O envio da transcrição foi interrompido; "
                        "nada foi guardado. Tente de novo.",
                        code="upload_transcript_interrupted")
                transcript = b"".join(pieces)
            tmp = service.root / f".upload-{os.getpid()}-" \
                f"{threading.get_ident()}.tmp"
            remaining = length - transcript_length
            # The temporary counts against the shelf cap while it
            # exists -- up to a gigabyte sat outside it before, so
            # an upload in progress could lose its place to a later
            # writer, and two uploads could overflow the disk the
            # cap promises to bound. Unpinned downloads make room
            # first, exactly as the add itself would ask; the room
            # held here then becomes the playable copy's room.
            service._prune_unpinned(needed=remaining)
            room = service._reserve_disk(remaining)
            if room is None:
                raise NetworkError(
                    "Não há espaço reservado para receber este áudio "
                    "na prateleira da rede (o limite é de 2 GB). "
                    "Nada foi guardado. Remova obras baixadas que "
                    "você não quer guardar e tente de novo.",
                    code="upload_no_space")
            try:
                # The cleanup covers the read loop too: a person
                # cancelling mid-upload can reset the connection
                # rather than end it cleanly, and that used to leave
                # the temporary file behind for good.
                with tmp.open("wb") as handle:
                    while remaining > 0:
                        piece = handler.rfile.read(min(remaining, 262144))
                        if not piece:
                            break
                        handle.write(piece)
                        remaining -= len(piece)
                if remaining > 0:
                    raise NetworkError(
                        "O envio do áudio foi interrompido; tente "
                        "de novo.", code="upload_interrupted")
                work_id, room = service._add_audio_ingest(
                    tmp, title=title, author=author,
                    license_text=license_text, language=language,
                    transcript=transcript, split_long=split_long,
                    split_outcome=split_outcome, _reservation=room)
                # Stored and verified: the temporary goes before
                # the playable copy is written into its room.
                tmp.unlink(missing_ok=True)
                service.materialize(work_id, _reservation=room)
            finally:
                tmp.unlink(missing_ok=True)
                room.release()
            _api_send(handler, 200, {"ok": True, "work_id": work_id,
                                     "split": split_outcome,
                                     "status": service.status()})
            return True
        if path in ("/api/rede/importar-pacote",
                    "/api/rede/previa-pacote"):
            # Same gate as every mutation (loopback Host, X-VOX), the
            # raw bundle as the body. A preview -- and an import
            # carrying its token -- never prunes or reserves to
            # receive: the preview must answer on a full shelf, and
            # the consented import may evict only what was named, so
            # the temporary (bounded by the file cap, deleted either
            # way) sits outside the shelf account until the import
            # itself asks for the work's room. A tokenless import --
            # an older interface in cache -- gets the same temporary
            # and a hard limit: it shelves only what fits without
            # evicting anyone, and otherwise refuses asking for the
            # preview, so no interface removes unnamed works. The
            # file cap is the format's contents
            # cap plus its zip coat; what is inside is bundle.py's to
            # prove, before a byte is shelved.
            length = int(handler.headers.get("Content-Length") or 0)
            if length <= 0:
                raise service._bundle_error("bundle_invalid")
            if length > MAX_BUNDLE_FILE_BYTES:
                raise service._bundle_error("bundle_too_large")
            token = (urllib.parse.parse_qs(parsed.query)
                     .get("previa") or [""])[0][:64]
            previewing = path.endswith("previa-pacote")
            tmp = service.root / f".pacote-{secrets.token_hex(6)}.tmp"
            try:
                remaining, digest = length, hashlib.sha256()
                with tmp.open("wb") as handle:
                    while remaining > 0:
                        piece = handler.rfile.read(min(remaining, 262144))
                        if not piece:
                            break
                        handle.write(piece)
                        digest.update(piece)
                        remaining -= len(piece)
                if remaining > 0:
                    raise service._bundle_error("bundle_invalid")
                if previewing:
                    _api_send(handler, 200, {"ok": True, "preview":
                        service.preview_bundle_file(
                            tmp, digest.hexdigest())})
                    return True
                result = service.import_bundle_file(
                    tmp,
                    _preview=(token, digest.hexdigest())
                    if token else None,
                    _refuse_eviction=not token)
            finally:
                tmp.unlink(missing_ok=True)
            _api_send(handler, 200, {"ok": True, "result": result,
                                     "status": service.status()})
            return True
        data = _api_read_json(handler)
        if path == "/api/rede/ligar":
            status = service.set_enabled(data.get("ligado") is True)
            _api_send(handler, 200, {"ok": True, "status": status})
        elif path == "/api/rede/sincronizar":
            if not service.config["enabled"]:
                raise NetworkError(
                    "A rede está desligada. Ligue “Conectar à rede” "
                    "para sincronizar.", code="network_off_sync")
            service.sync_async()
            _api_send(handler, 200, {"ok": True,
                                     "status": service.status()})
        elif path == "/api/rede/par":
            service.add_manual_peer(str(data.get("endereco") or ""))
            if service.config["enabled"]:
                service.sync_async()
            _api_send(handler, 200, {"ok": True,
                                     "status": service.status()})
        elif path == "/api/rede/ponto-encontro":
            service.add_meeting_point(str(data.get("endereco") or ""))
            if service.config["enabled"]:
                service.sync_async()
            _api_send(handler, 200, {"ok": True,
                                     "status": service.status()})
        elif path == "/api/rede/diretorio":
            # Heavy work (signature checks, ingest) runs off the
            # interface path; only the JSON shape is checked here so
            # a wrong file still errors immediately and visibly.
            text = str(data.get("texto") or "")
            try:
                parsed = _loads(text)
            except ValueError:
                raise NetworkError(
                    "Esse arquivo de diretório não é um JSON válido.",
                    code="directory_not_json")
            if not isinstance(parsed, dict):
                raise NetworkError(
                    "Arquivo de diretório inválido.",
                    code="directory_invalid")
            service.import_directory_async(text)
            _api_send(handler, 200, {
                "ok": True, "result": {"queued": True},
                "status": service.status()})
        elif path == "/api/rede/nome-prateleira":
            # Same gate as every mutation (loopback Host, X-VOX).
            # The raw value goes to the checker, so a missing or
            # non-text name is a refusal, never a silent clearing;
            # only an empty text the person sent un-chooses.
            chosen = service.set_shelf_name(data.get("nome"))
            if service.config["enabled"]:
                service.sync_async()
            _api_send(handler, 200, {"ok": True, "shelf_name": chosen,
                                     "status": service.status()})
        elif path == "/api/rede/politica-sync":
            # Same gate as every mutation (loopback Host, X-VOX).
            # The body may carry {"politica": {...}} or the flat
            # fields directly. This does NOT start a sync: the
            # policy applies from the next automatic round onward.
            if isinstance(data.get("politica"), dict):
                policy_value = data.get("politica")
            elif "politica" in data:
                policy_value = data.get("politica")
            else:
                policy_value = {
                    key: data[key]
                    for key in ("languages", "max_work_bytes",
                                "max_total_bytes", "order")
                    if key in data}
            applied = service.set_sync_policy(policy_value)
            _api_send(handler, 200, {"ok": True,
                                     "sync_policy": applied,
                                     "status": service.status()})
        elif path == "/api/rede/curador":
            service.set_curator_trust(
                str(data.get("public_key") or ""),
                str(data.get("acao") or ""))
            _api_send(handler, 200, {"ok": True,
                                     "status": service.status()})
        elif path == "/api/rede/baixar":
            # The ask is remembered before anything dials, network
            # off included: it waits on the card, and switching the
            # network on is the consent that starts it. ``origin``
            # is the listening door naming itself; anything else is
            # the person's plain tap.
            service.download_async(
                str(data.get("work_id") or ""),
                origin="listen" if data.get("origin") == "listen"
                else "person")
            _api_send(handler, 200, {"ok": True,
                                     "status": service.status()})
        elif path == "/api/rede/detalhes":
            # One tap, one bounded manifest fetch, answered beside
            # the card. The server is threaded and the tap carries
            # its own wall, so the poll never waits on it; refusals
            # ride the same coded NetworkError path as everything.
            details = service.work_details(
                str(data.get("work_id") or ""))
            _api_send(handler, 200, {"ok": True, "details": details,
                                     "status": service.status()})
        elif path == "/api/rede/cancelar-download":
            # Same gate as every mutation (loopback Host, X-VOX) and
            # the same work-id validation as downloading. Cancelling
            # a work that is not downloading answers cleanly with
            # cancelling=False; it never deletes or tombstones.
            result = service.cancel_download(
                str(data.get("work_id") or ""))
            _api_send(handler, 200, {"ok": True, "result": result,
                                     "status": service.status()})
        elif path == "/api/rede/pausar-download":
            # Same gate as every mutation (loopback Host, X-VOX):
            # the ask and its blocks stay, nothing is declined, and
            # baixar again is the way back.
            result = service.pause_download(
                str(data.get("work_id") or ""))
            _api_send(handler, 200, {"ok": True, "result": result,
                                     "status": service.status()})
        elif path == "/api/rede/fixar":
            service.set_pinned(str(data.get("work_id") or ""),
                               data.get("fixado") is True)
            _api_send(handler, 200, {"ok": True,
                                     "status": service.status()})
        elif path == "/api/rede/bloquear-obra":
            service.block_work(str(data.get("work_id") or ""))
            _api_send(handler, 200, {"ok": True,
                                     "status": service.status()})
        elif path == "/api/rede/desbloquear-obra":
            service.unblock_work(str(data.get("work_id") or ""))
            _api_send(handler, 200, {"ok": True,
                                     "status": service.status()})
        elif path == "/api/rede/remover":
            service.remove_work(str(data.get("work_id") or ""))
            _api_send(handler, 200, {"ok": True,
                                     "status": service.status()})
        elif path == "/api/rede/exportar-pacote":
            # A POST under the mutation gate, not a bare link: building
            # a bundle is real work a random site must not trigger, and
            # a refusal must reach the card as words, never download
            # as a broken file. The interface saves the answer itself.
            tmp, name, missing = service.export_bundle(
                str(data.get("work_id") or ""))
            try:
                size = tmp.stat().st_size
                handler.send_response(200)
                handler.send_header("Content-Type", "application/zip")
                handler.send_header(
                    "Content-Disposition",
                    f'attachment; filename="{name}"')
                handler.send_header("Content-Length", str(size))
                handler.send_header("Cache-Control", "no-store")
                handler.send_header("X-VOX-Missing-Transcripts",
                                    str(missing))
                handler.send_header("X-Content-Type-Options", "nosniff")
                handler.end_headers()
                with tmp.open("rb") as handle:
                    while True:
                        piece = handle.read(262144)
                        if not piece:
                            break
                        handler.wfile.write(piece)
            except OSError:
                pass  # the person stopped the download; nothing kept
            finally:
                tmp.unlink(missing_ok=True)
        else:
            _api_send(handler, 404, {"erro": "Pedido desconhecido."})
        return True
    except NetworkError as exc:
        try:
            payload = {"erro": str(exc)}
            if exc.code:  # the interface may reword it; PT stays
                payload["codigo"] = exc.code
                payload["parametros"] = list(exc.params)
            _api_send(handler, 400, payload)
        except OSError:
            pass  # the client is already gone (a canceled upload)
        return True
    except (ValueError, TypeError, OSError) as exc:
        try:
            _api_send(handler, 400, {
                "erro": f"Não consegui completar isso agora ({exc})."})
        except OSError:
            pass  # the client is already gone
        return True
    except Exception:
        # Last resort: whatever went wrong inside, the interface
        # gets a Portuguese answer it can show, never a dropped
        # connection that looks like the app died.
        try:
            _api_send(handler, 500, {
                "erro": "Algo deu errado aqui dentro do VOX. "
                        "Tente de novo; se continuar, feche e abra "
                        "o aplicativo."})
        except OSError:
            pass
        return True


def _serve_audio_file(handler, path: Path) -> None:
    """Local chapter audio with Range, so seeking works in-player.

    The file is opened first and measured through that handle, so a
    chapter repaired by atomic rename between the integrity check
    and this request can never pair one file's size with another
    file's bytes.
    """
    content_type = _AUDIO_TYPES.get(path.suffix.lower(),
                                    "application/octet-stream")
    with path.open("rb") as handle:
        size = os.fstat(handle.fileno()).st_size
        start, end, status = 0, size - 1, 200
        range_header = handler.headers.get("Range")
        if range_header:
            if len(range_header) > _RANGE_MAX_LENGTH:
                # Abuse, not a seek: a clean 400 instead of feeding
                # thousands of digits to int().
                _api_send(handler, 400, {"erro": "Pedido inválido."})
                return
            match = _RANGE_RE.match(range_header.strip())
            # An unparseable or empty range ("bytes=-", multi-range)
            # is ignored and the whole chapter is served, which is
            # what HTTP asks for and what players recover from.
            if match and any(match.groups()):
                start_text, end_text = match.groups()
                if start_text:
                    start = int(start_text)
                    end = int(end_text) if end_text else size - 1
                else:  # suffix range: last N bytes
                    start = max(0, size - int(end_text))
                    end = size - 1
                if start >= size or end < start:
                    handler.send_response(416)
                    handler.send_header("Content-Range",
                                        f"bytes */{size}")
                    handler.send_header("Content-Length", "0")
                    handler.end_headers()
                    return
                end = min(end, size - 1)
                status = 206
        length = max(0, end - start + 1) if size else 0
        handler.send_response(status)
        handler.send_header("Content-Type", content_type)
        handler.send_header("Accept-Ranges", "bytes")
        if status == 206:
            handler.send_header("Content-Range",
                                f"bytes {start}-{end}/{size}")
        handler.send_header("Content-Length", str(length))
        handler.end_headers()
        handle.seek(start)
        remaining = length
        while remaining > 0:
            piece = handle.read(min(65536, remaining))
            if not piece:
                break
            handler.wfile.write(piece)
            remaining -= len(piece)
