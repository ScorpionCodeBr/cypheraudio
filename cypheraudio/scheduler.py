"""Play-while-downloading scheduler and resumable downloads.

Audio replicates per chapter in verifiable chunks.  When a listener presses
play on a weak link, the chunks that matter are the ones just ahead of the
playhead, not the beginning of the work.  This module decides the download
order, estimates whether the link can sustain playback, and downloads chunks
one at a time with state persisted after every step, so a cheap phone that
loses power or connectivity resumes exactly where it left off.

Standard library only.  Invalid input raises ``ValueError`` with a
plain-language message.
"""

from __future__ import annotations

import json
import math
import os
import tempfile
import threading
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any

__all__ = ["priority_order", "BandwidthEstimator", "ResumableDownloader"]

#: A chunk is given up on (marked failed) after this many failed attempts.
MAX_ATTEMPTS = 3

#: Exponential moving average weight for the newest bandwidth sample.
_EMA_ALPHA = 0.3

#: Playback is only called sustainable with this much throughput headroom,
#: unless the buffer covers the shortfall (see ``BandwidthEstimator``).
_HEADROOM = 1.25

#: Horizon, in seconds of playback, that the buffer must cover.
_BUFFER_HORIZON_SECONDS = 60.0

_STATE_VERSION = 1

# Hard caps for untrusted input/persisted state, far above real works
# (50k chunks at the default 256 KiB is a ~12 GiB work; a hash is 64 hex
# chars for SHA-256, 128 even for SHA-512).  They keep crafted state from
# exhausting a cheap phone and keep every persisted file loadable again.
MAX_HASH_CHARS = 128
MAX_TRACKED_CHUNKS = 50_000
MAX_STATE_BYTES = 16 * 1024 * 1024
#: Chunks are capped at 4 MiB system-wide (see cypheraudio.chunks); a fetch
#: returning more is rejected before the bytes reach the store.
MAX_CHUNK_BYTES = 4 * 1024 * 1024
#: 10 Tbit/s in kbit/s: beyond any real link, and low enough that the EMA
#: can never overflow or be poisoned by one absurd sample.
MAX_KBPS = 1e10
_MAX_PRIORITY_CHAPTERS = 100_000
_MAX_PRIORITY_CHUNKS = 1_000_000

_BIDI_CONTROLS = frozenset(
    "\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
)
_STATE_FIELDS = frozenset({"version", "pending", "done", "failed", "attempts"})


def _validate_hash(value: Any) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError("chunk hash must be a non-empty string")
    if len(value) > MAX_HASH_CHARS:
        raise ValueError(
            f"chunk hash must be at most {MAX_HASH_CHARS} characters"
        )
    for char in value:
        code = ord(char)
        if code < 0x20 or 0x7F <= code <= 0x9F or char in _BIDI_CONTROLS:
            raise ValueError("chunk hash must not contain control characters")
    return value


def _finite_number(value: Any, name: str) -> float:
    """float(value) for real numbers; huge ints raise ValueError, not Overflow."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    try:
        number = float(value)
    except OverflowError:
        raise ValueError(f"{name} must be a finite number") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite")
    return number


def _object_without_duplicates(pairs: list) -> dict:
    """JSON object hook: duplicate keys are ambiguous, so reject them."""
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"download state has duplicate key {key!r}")
        result[key] = value
    return result


def _reject_json_constant(name: str) -> Any:
    raise ValueError(f"download state contains non-JSON constant {name}")


def priority_order(
    chapter_chunks: list[list[str]],
    have: set[str],
    current_chapter: int = 0,
    position_fraction: float = 0.0,
) -> list[str]:
    """Return missing chunk hashes in play-while-downloading order.

    The order is:

    1. the current chapter, from the listener's position onward;
    2. the following chapters, in order;
    3. the earlier chapters, in order;
    4. the head of the current chapter, before the position (needed last:
       the listener has already heard it, but it completes the chapter for
       replay and for sharing with another device).

    Chunks already in ``have`` are omitted.  A hash that appears more than
    once (for example, identical silence in two chapters) is kept only at
    its first, highest-priority position.

    ``position_fraction`` is how far through the current chapter the
    listener is, from 0.0 (start) to 1.0 (finished).  The starting chunk is
    ``int(position_fraction * len(current_chapter_chunks))``, so 1.0 puts
    the whole current chapter in the last group.

    An empty ``chapter_chunks`` returns an empty list when
    ``current_chapter`` is 0.  Out-of-range indices or fractions raise
    ``ValueError``.
    """
    if isinstance(current_chapter, bool) or not isinstance(current_chapter, int):
        raise ValueError("current_chapter must be an integer chapter index")
    fraction = _finite_number(position_fraction, "position_fraction")
    if not 0.0 <= fraction <= 1.0:
        raise ValueError("position_fraction must be from 0.0 to 1.0")
    if not isinstance(chapter_chunks, (list, tuple)):
        raise ValueError("chapter_chunks must be a list of chapters")
    if len(chapter_chunks) > _MAX_PRIORITY_CHAPTERS:
        raise ValueError("too many chapters")
    if not isinstance(have, (set, frozenset)):
        raise ValueError("have must be a set of chunk hashes already present")
    if len(have) > _MAX_PRIORITY_CHUNKS:
        raise ValueError("too many chunk hashes already present")
    for held in have:
        _validate_hash(held)

    chapters: list[list[str]] = []
    total_chunks = 0
    for chapter in chapter_chunks:
        if not isinstance(chapter, (list, tuple)):
            raise ValueError("each chapter must be a list of chunk hashes")
        total_chunks += len(chapter)
        if total_chunks > _MAX_PRIORITY_CHUNKS:
            raise ValueError("too many chunks")
        chapters.append([_validate_hash(chunk) for chunk in chapter])

    if not chapters:
        if current_chapter != 0:
            raise ValueError("current_chapter is out of range: there are no chapters")
        return []
    if not 0 <= current_chapter < len(chapters):
        raise ValueError(
            f"current_chapter {current_chapter} is out of range for "
            f"{len(chapters)} chapter(s)"
        )

    current = chapters[current_chapter]
    start = int(fraction * len(current))

    segments: list[Sequence[str]] = [current[start:]]
    segments.extend(chapters[current_chapter + 1 :])
    segments.extend(chapters[:current_chapter])
    segments.append(current[:start])

    ordered: list[str] = []
    seen: set[str] = set()
    for segment in segments:
        for chunk in segment:
            if chunk in have or chunk in seen:
                continue
            seen.add(chunk)
            ordered.append(chunk)
    return ordered


class BandwidthEstimator:
    """Estimate link throughput from download samples.

    The estimate is an exponential moving average (EMA) with alpha 0.3:
    the first sample sets the estimate, and each later sample moves it 30%
    of the way toward that sample's rate.  Recent conditions therefore
    matter more than old ones, without one slow chunk flipping the verdict.
    """

    def __init__(self) -> None:
        self._kbps: float | None = None

    def add_sample(self, nbytes: float, seconds: float) -> None:
        """Record that ``nbytes`` bytes arrived over ``seconds`` seconds.

        A sample whose implied rate is absurd (non-finite, or above
        ``MAX_KBPS``) is rejected and leaves the estimate untouched, so one
        crafted/buggy sample can never poison the estimate forever.
        """
        byte_count = _finite_number(nbytes, "nbytes")
        elapsed = _finite_number(seconds, "seconds")
        if byte_count < 0:
            raise ValueError("nbytes must not be negative")
        if elapsed <= 0:
            raise ValueError("seconds must be greater than zero")
        # Divide before multiplying so large-but-legitimate inputs do not
        # overflow an intermediate on the way to a modest rate.
        sample_kbps = byte_count / elapsed * 8.0 / 1000.0
        if not math.isfinite(sample_kbps) or sample_kbps > MAX_KBPS:
            raise ValueError("sample implies an implausible throughput")
        if self._kbps is None:
            self._kbps = sample_kbps
        else:
            self._kbps = _EMA_ALPHA * sample_kbps + (1.0 - _EMA_ALPHA) * self._kbps

    def kbps(self) -> float | None:
        """Return the estimated throughput in kilobits per second.

        Returns ``None`` before any sample has been recorded.
        """
        return self._kbps

    def can_sustain(self, bitrate_kbps: float, buffer_seconds: float = 0.0) -> bool:
        """Return whether playback at ``bitrate_kbps`` looks sustainable.

        The rule is deliberately conservative.  Playback is sustainable
        when either:

        * the estimated throughput has 1.25x headroom over the bitrate
          (``kbps >= 1.25 * bitrate_kbps``), or
        * the already-buffered audio covers the shortfall from that
          safety target for the next 60 seconds of playback, i.e.
          ``buffer_seconds >= 60 * (1 - kbps / (1.25 * bitrate_kbps))``.

        The second branch means a listener who already holds a healthy
        buffer can keep playing through a link that is merely adequate,
        while a listener with no buffer is not told to start on a link
        that only just matches the bitrate.  With no samples yet, the
        answer is always ``False``: unknown is not sustainable.
        """
        bitrate = _finite_number(bitrate_kbps, "bitrate_kbps")
        buffer = _finite_number(buffer_seconds, "buffer_seconds")
        if bitrate <= 0:
            raise ValueError("bitrate_kbps must be greater than zero")
        if buffer < 0:
            raise ValueError("buffer_seconds must not be negative")
        if self._kbps is None:
            return False
        # Ratio form: no intermediate can overflow, whatever the inputs.
        ratio = self._kbps / bitrate
        if ratio >= _HEADROOM:
            return True
        needed_buffer = _BUFFER_HORIZON_SECONDS * (1.0 - ratio / _HEADROOM)
        return buffer >= needed_buffer


class ResumableDownloader:
    """Download chunks one at a time, persisting state after every step.

    ``fetch_fn(hash)`` returns the chunk bytes and may raise ``OSError``
    when the network or peer is unreachable.  ``store`` is any object with
    ``has(hash)`` and ``put_verified(hash, data)``; ``put_verified`` is
    expected to raise ``ValueError`` when the data does not match the hash,
    so corrupt or substituted bytes are never accepted.

    State (pending order, done, failed, and per-chunk attempt counts) is
    written as JSON to ``state_path`` atomically -- a temporary file in the
    same directory, then ``os.replace`` -- after every change.  Creating a
    new instance on the same ``state_path`` therefore resumes exactly,
    which is also how a crash or a dead battery is survived.

    Failure handling: a failed attempt (any exception from the fetch or
    from verification, or an oversized fetch) increments the attempt count
    and moves it a couple of places back in the queue, so one bad chunk
    never blocks the rest, yet the chunk the playhead needs is retried
    soon instead of after chapters the listener already heard.  After ``MAX_ATTEMPTS`` (3) failed attempts the chunk is
    marked failed and leaves the queue.  Explicitly enqueueing a failed
    chunk again requeues it with its attempt count reset.
    """

    def __init__(
        self,
        state_path: str | os.PathLike[str],
        fetch_fn: Callable[[str], bytes],
        store: Any,
    ) -> None:
        if not callable(fetch_fn):
            raise ValueError("fetch_fn must be callable")
        if not callable(getattr(store, "has", None)) or not callable(
            getattr(store, "put_verified", None)
        ):
            raise ValueError("store must provide has(hash) and put_verified(hash, data)")
        self._state_path = Path(state_path)
        self._fetch_fn = fetch_fn
        self._store = store
        # One lock around every state transition (fetch included): a UI
        # thread and a worker thread calling download_next/enqueue can
        # never lose, duplicate, or half-persist a chunk.
        self._lock = threading.RLock()
        self._pending: list[str] = []
        self._done: list[str] = []
        self._failed: list[str] = []
        self._attempts: dict[str, int] = {}
        if self._state_path.exists():
            self._load()
            self._requeue_unverified_done()
        else:
            self._persist()

    # -- public API -----------------------------------------------------

    def enqueue(self, hashes: Iterable[str]) -> None:
        """Add chunk hashes to the end of the queue, in the given order.

        Hashes already pending or done are skipped, as are duplicates
        within ``hashes`` itself.  A hash the store already holds counts as
        done without any fetch.  A previously failed hash is requeued with
        its attempt count reset, because enqueueing it again is an explicit
        request to retry.
        """
        if isinstance(hashes, (str, bytes)):
            raise ValueError("hashes must be an iterable of chunk hashes, not one hash")
        with self._lock:
            # Materialize and validate everything before mutating anything:
            # an invalid hash, an exploding generator, or a store error
            # mid-batch leaves memory and disk exactly as they were.
            batch: list[str] = []
            for chunk in hashes:
                batch.append(_validate_hash(chunk))
                if len(batch) > MAX_TRACKED_CHUNKS:
                    raise ValueError(
                        f"at most {MAX_TRACKED_CHUNKS} chunks can be tracked"
                    )
            pending_set = set(self._pending)
            done_set = set(self._done)
            failed_set = set(self._failed)
            # Plan phase (store lookups only, no mutation).  A "done" chunk
            # the store no longer holds is poisoned/evicted state: it is
            # requeued instead of leaving a permanent hole at the playhead.
            plan: list[tuple[str, str]] = []  # (action, chunk)
            seen: set[str] = set()
            tracked = len(pending_set) + len(done_set) + len(failed_set)
            for chunk in batch:
                if chunk in seen or chunk in pending_set:
                    continue
                seen.add(chunk)
                if chunk in done_set and self._store.has(chunk):
                    continue
                if chunk not in done_set and chunk not in failed_set:
                    tracked += 1
                    if tracked > MAX_TRACKED_CHUNKS:
                        raise ValueError(
                            f"at most {MAX_TRACKED_CHUNKS} chunks can be tracked"
                        )
                if self._store.has(chunk):
                    plan.append(("done", chunk))
                else:
                    plan.append(("pending", chunk))
            if not plan:
                return
            snapshot = self._snapshot()
            for action, chunk in plan:
                if chunk in failed_set:
                    self._failed.remove(chunk)
                    failed_set.discard(chunk)
                if chunk in done_set:
                    self._done.remove(chunk)
                    done_set.discard(chunk)
                self._attempts.pop(chunk, None)
                if action == "done":
                    self._done.append(chunk)
                else:
                    self._pending.append(chunk)
            self._persist_or_rollback(snapshot)

    def pending(self) -> list[str]:
        """Return the queued chunk hashes, in download order (a copy)."""
        with self._lock:
            return list(self._pending)

    def download_next(self) -> str | None:
        """Attempt the first pending chunk.

        Returns the chunk hash when it is now present in the store --
        either freshly fetched and verified, or already there (for example
        it arrived device-to-device while this queue was persisted).
        Returns ``None`` when nothing is pending, or when the attempt
        failed; a failed chunk rotates to the end of the queue, or is
        marked failed after ``MAX_ATTEMPTS`` attempts.  State is persisted
        before returning in every case.
        """
        with self._lock:
            if not self._pending:
                return None
            chunk = self._pending[0]
            snapshot = self._snapshot()

            try:
                already_held = self._store.has(chunk)
            except Exception:
                already_held = False
            if already_held:
                self._pending.pop(0)
                self._done.append(chunk)
                self._attempts.pop(chunk, None)
                self._persist_or_rollback(snapshot)
                return chunk

            try:
                data = self._fetch_fn(chunk)
                if not isinstance(data, (bytes, bytearray, memoryview)):
                    raise ValueError("fetch_fn must return bytes")
                size = data.nbytes if isinstance(data, memoryview) else len(data)
                if size > MAX_CHUNK_BYTES:
                    raise ValueError(
                        f"fetched chunk is larger than {MAX_CHUNK_BYTES} bytes"
                    )
                self._store.put_verified(chunk, bytes(data))
            except Exception:
                # Any fetch/verification failure -- OSError, ValueError, or
                # an unexpected peer/HTTP-layer exception -- counts as an
                # attempt and rotates the chunk, so one bad chunk can never
                # wedge the head of the queue forever.  (BaseException such
                # as KeyboardInterrupt still propagates.)
                self._record_failure(chunk)
                self._persist_or_rollback(snapshot)
                return None

            self._pending.pop(0)
            self._done.append(chunk)
            self._attempts.pop(chunk, None)
            self._persist_or_rollback(snapshot)
            return chunk

    def progress(self) -> dict[str, int]:
        """Return counts: ``total``, ``done``, ``pending``, and ``failed``."""
        with self._lock:
            return {
                "total": len(self._done) + len(self._pending) + len(self._failed),
                "done": len(self._done),
                "pending": len(self._pending),
                "failed": len(self._failed),
            }

    # -- internals ------------------------------------------------------

    def _snapshot(self):
        return (
            list(self._pending),
            list(self._done),
            list(self._failed),
            dict(self._attempts),
        )

    def _persist_or_rollback(self, snapshot) -> None:
        try:
            self._persist()
        except BaseException:
            (
                self._pending,
                self._done,
                self._failed,
                self._attempts,
            ) = snapshot
            raise

    def _requeue_unverified_done(self) -> None:
        """Move persisted "done" chunks the store does not hold to pending.

        Done is only ever trusted against the store itself: crafted or
        evicted state must not leave a permanent hole nothing re-fetches.
        Requeued chunks keep their relative order, ahead of the queue.
        """
        if not self._done:
            return
        verified: list[str] = []
        missing: list[str] = []
        for chunk in self._done:
            try:
                held = self._store.has(chunk)
            except Exception:
                held = False
            (verified if held else missing).append(chunk)
        if missing:
            self._done = verified
            self._pending = missing + self._pending
            self._persist()

    def _record_failure(self, chunk: str) -> None:
        attempts = self._attempts.get(chunk, 0) + 1
        self._attempts[chunk] = attempts
        self._pending.pop(0)
        if attempts >= MAX_ATTEMPTS:
            self._failed.append(chunk)
        else:
            self._pending.insert(min(2, len(self._pending)), chunk)

    def _persist(self) -> None:
        state = {
            "version": _STATE_VERSION,
            "pending": list(self._pending),
            "done": list(self._done),
            "failed": list(self._failed),
            "attempts": dict(self._attempts),
        }
        text = json.dumps(state, sort_keys=True, separators=(",", ":"))
        if len(text.encode("utf-8")) + 1 > MAX_STATE_BYTES:
            raise ValueError("download state would be too large to persist")
        parent = self._state_path.parent
        parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            dir=str(parent), prefix=self._state_path.name + ".", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(text)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, self._state_path)
        except BaseException:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise

    def _load(self) -> None:
        try:
            with self._state_path.open("rb") as handle:
                raw = handle.read(MAX_STATE_BYTES + 1)
        except OSError as exc:
            raise ValueError(
                f"download state at {self._state_path} is unreadable; "
                "refusing to discard it silently"
            ) from exc
        if len(raw) > MAX_STATE_BYTES:
            raise ValueError("download state file is too large; refusing to load it")
        try:
            state = json.loads(
                raw.decode("utf-8"),
                object_pairs_hook=_object_without_duplicates,
                parse_constant=_reject_json_constant,
            )
        except (UnicodeDecodeError, json.JSONDecodeError,
                    RecursionError) as exc:
            raise ValueError(
                f"download state at {self._state_path} is unreadable; "
                "refusing to discard it silently"
            ) from exc
        if not isinstance(state, dict) or set(state) != _STATE_FIELDS:
            raise ValueError("download state has an unsupported format")
        version = state["version"]
        if isinstance(version, bool) or not isinstance(version, int):
            raise ValueError("download state version must be an integer")
        if version != _STATE_VERSION:
            raise ValueError("download state has an unsupported format")
        lists: dict[str, list[str]] = {}
        tracked_set: set[str] = set()
        for key in ("pending", "done", "failed"):
            value = state[key]
            if not isinstance(value, list):
                raise ValueError(f"download state field {key!r} must be a list")
            if len(value) > MAX_TRACKED_CHUNKS:
                raise ValueError(f"download state field {key!r} is too large")
            chunks = [_validate_hash(chunk) for chunk in value]
            if len(set(chunks)) != len(chunks):
                raise ValueError(f"download state field {key!r} has duplicates")
            if tracked_set & set(chunks):
                raise ValueError(
                    "a chunk appears in more than one download state list"
                )
            tracked_set.update(chunks)
            lists[key] = chunks
        if len(tracked_set) > MAX_TRACKED_CHUNKS:
            raise ValueError("download state tracks too many chunks")
        attempts = state["attempts"]
        if not isinstance(attempts, dict):
            raise ValueError("download state field 'attempts' must be an object")
        if len(attempts) > MAX_TRACKED_CHUNKS:
            raise ValueError("download state field 'attempts' is too large")
        pending_set = set(lists["pending"])
        failed_set = set(lists["failed"])
        clean_attempts: dict[str, int] = {}
        for chunk, count in attempts.items():
            _validate_hash(chunk)
            if isinstance(count, bool) or not isinstance(count, int):
                raise ValueError("attempt counts must be integers")
            # Legit persisted state only ever carries attempts for a pending
            # chunk that failed 1..MAX_ATTEMPTS-1 times, or a failed chunk
            # at exactly MAX_ATTEMPTS.  Anything else is poisoning.
            if chunk in pending_set:
                if not 1 <= count < MAX_ATTEMPTS:
                    raise ValueError("attempt count for a pending chunk is invalid")
            elif chunk in failed_set:
                if count != MAX_ATTEMPTS:
                    raise ValueError("attempt count for a failed chunk is invalid")
            else:
                raise ValueError("attempt count for an untracked chunk")
            clean_attempts[chunk] = count
        for chunk in failed_set:
            if clean_attempts.get(chunk) != MAX_ATTEMPTS:
                raise ValueError("failed chunk without its attempt count")
        self._pending = lists["pending"]
        self._done = lists["done"]
        self._failed = lists["failed"]
        self._attempts = clean_attempts
