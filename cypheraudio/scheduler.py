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


def _validate_hash(value: Any) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError("chunk hash must be a non-empty string")
    return value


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
    if isinstance(position_fraction, bool) or not isinstance(
        position_fraction, (int, float)
    ):
        raise ValueError("position_fraction must be a number from 0.0 to 1.0")
    fraction = float(position_fraction)
    if not math.isfinite(fraction) or not 0.0 <= fraction <= 1.0:
        raise ValueError("position_fraction must be from 0.0 to 1.0")
    if not isinstance(chapter_chunks, (list, tuple)):
        raise ValueError("chapter_chunks must be a list of chapters")
    if not isinstance(have, (set, frozenset)):
        raise ValueError("have must be a set of chunk hashes already present")
    for held in have:
        _validate_hash(held)

    chapters: list[list[str]] = []
    for chapter in chapter_chunks:
        if not isinstance(chapter, (list, tuple)):
            raise ValueError("each chapter must be a list of chunk hashes")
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
        """Record that ``nbytes`` bytes arrived over ``seconds`` seconds."""
        for name, value in (("nbytes", nbytes), ("seconds", seconds)):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{name} must be a number")
            if not math.isfinite(float(value)):
                raise ValueError(f"{name} must be finite")
        if nbytes < 0:
            raise ValueError("nbytes must not be negative")
        if seconds <= 0:
            raise ValueError("seconds must be greater than zero")
        sample_kbps = float(nbytes) * 8.0 / float(seconds) / 1000.0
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
        for name, value in (
            ("bitrate_kbps", bitrate_kbps),
            ("buffer_seconds", buffer_seconds),
        ):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{name} must be a number")
            if not math.isfinite(float(value)):
                raise ValueError(f"{name} must be finite")
        if bitrate_kbps <= 0:
            raise ValueError("bitrate_kbps must be greater than zero")
        if buffer_seconds < 0:
            raise ValueError("buffer_seconds must not be negative")
        if self._kbps is None:
            return False
        safety_target = _HEADROOM * float(bitrate_kbps)
        if self._kbps >= safety_target:
            return True
        needed_buffer = _BUFFER_HORIZON_SECONDS * (1.0 - self._kbps / safety_target)
        return float(buffer_seconds) >= needed_buffer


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

    Failure handling: a failed attempt (``OSError`` from the fetch, or
    ``ValueError`` from verification) increments the chunk's attempt count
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
        self._pending: list[str] = []
        self._done: list[str] = []
        self._failed: list[str] = []
        self._attempts: dict[str, int] = {}
        if self._state_path.exists():
            self._load()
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
        for chunk in hashes:
            _validate_hash(chunk)
            if chunk in self._pending or chunk in self._done:
                continue
            if chunk in self._failed:
                self._failed.remove(chunk)
                self._attempts.pop(chunk, None)
            if self._store.has(chunk):
                self._done.append(chunk)
                self._attempts.pop(chunk, None)
            else:
                self._pending.append(chunk)
        self._persist()

    def pending(self) -> list[str]:
        """Return the queued chunk hashes, in download order (a copy)."""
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
        if not self._pending:
            return None
        chunk = self._pending[0]

        if self._store.has(chunk):
            self._pending.pop(0)
            self._done.append(chunk)
            self._attempts.pop(chunk, None)
            self._persist()
            return chunk

        try:
            data = self._fetch_fn(chunk)
            if not isinstance(data, (bytes, bytearray, memoryview)):
                raise ValueError("fetch_fn must return bytes")
            self._store.put_verified(chunk, bytes(data))
        except (OSError, ValueError):
            self._record_failure(chunk)
            self._persist()
            return None

        self._pending.pop(0)
        self._done.append(chunk)
        self._attempts.pop(chunk, None)
        self._persist()
        return chunk

    def progress(self) -> dict[str, int]:
        """Return counts: ``total``, ``done``, ``pending``, and ``failed``."""
        return {
            "total": len(self._done) + len(self._pending) + len(self._failed),
            "done": len(self._done),
            "pending": len(self._pending),
            "failed": len(self._failed),
        }

    # -- internals ------------------------------------------------------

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
        parent = self._state_path.parent
        parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            dir=str(parent), prefix=self._state_path.name + ".", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(state, handle, sort_keys=True, separators=(",", ":"))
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
            raw = self._state_path.read_text(encoding="utf-8")
            state = json.loads(raw)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(
                f"download state at {self._state_path} is unreadable; "
                "refusing to discard it silently"
            ) from exc
        if not isinstance(state, dict) or state.get("version") != _STATE_VERSION:
            raise ValueError("download state has an unsupported format")
        for key in ("pending", "done", "failed"):
            value = state.get(key)
            if not isinstance(value, list):
                raise ValueError(f"download state field {key!r} must be a list")
            for chunk in value:
                _validate_hash(chunk)
            if len(set(value)) != len(value):
                raise ValueError(f"download state field {key!r} has duplicates")
        attempts = state.get("attempts")
        if not isinstance(attempts, dict):
            raise ValueError("download state field 'attempts' must be an object")
        for chunk, count in attempts.items():
            _validate_hash(chunk)
            if isinstance(count, bool) or not isinstance(count, int) or count < 0:
                raise ValueError("attempt counts must be non-negative integers")
        tracked = state["pending"] + state["done"] + state["failed"]
        if len(set(tracked)) != len(tracked):
            raise ValueError("a chunk appears in more than one download state list")
        self._pending = list(state["pending"])
        self._done = list(state["done"])
        self._failed = list(state["failed"])
        self._attempts = dict(attempts)
