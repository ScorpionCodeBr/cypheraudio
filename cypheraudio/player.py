"""Player core for CypherAudio (VOX): chapters, speed, resume, bookmarks.

This module is the pure playback state machine. It knows nothing about
audio files, codecs, or networks: a work is just an ordered list of chapter
durations, and the state is where the listener is inside that list. The
installable player, the command line, and the play-while-downloading
scheduler all drive this same core, so its arithmetic is exact and
testable without any hardware.

Behaviour worth knowing:

- Speed only takes the discrete steps in ``SPEED_STEPS`` (0.5x to 3.0x).
  ``set_speed`` snaps a request to the nearest step (ties go to the lower
  step) and rejects anything outside 0.5-3.0. Loading a saved state is
  more forgiving: an out-of-range saved speed is clamped into range,
  because a resume file should never lock a listener out of their book.
- ``advance`` takes *real* elapsed seconds and moves the position by
  ``elapsed * speed``, crossing chapter boundaries and stopping exactly
  at the end of the work. The sleep timer also counts real seconds; when
  it expires mid-advance, only the seconds before expiry are played and
  the player pauses (``playing`` becomes ``False``).
- ``playing`` starts ``True``: a fresh state represents an active
  listening session. ``pause()``/``play()`` flip the flag; while paused,
  ``advance`` moves nothing and the sleep timer does not count down.
  Seeking does not change ``playing``; resuming is always explicit.
- ``previous_chapter`` follows common player behaviour: more than
  ``PREVIOUS_RESTART_THRESHOLD_SECONDS`` into a chapter it restarts that
  chapter, otherwise it goes to the start of the previous chapter.
- Timestamps (``created_at``, ``updated_at``) are plain strings owned by
  the caller; this core never reads the clock, so saved state round-trips
  exactly. The interface layer stamps them.

Conventions (see docs/spec-v1.md): Python 3.10+, standard library only,
invalid input raises ``ValueError`` with a plain-language message.
"""

from __future__ import annotations

import json
import math
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional, Union

__all__ = [
    "SPEED_STEPS",
    "MIN_SPEED",
    "MAX_SPEED",
    "PREVIOUS_RESTART_THRESHOLD_SECONDS",
    "Bookmark",
    "PlayerState",
]

#: The only playback speeds the player offers, slowest to fastest.
SPEED_STEPS: tuple[float, ...] = (0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0)
MIN_SPEED = SPEED_STEPS[0]
MAX_SPEED = SPEED_STEPS[-1]

#: Pressing "previous" deeper than this into a chapter restarts the chapter
#: instead of going back one chapter.
PREVIOUS_RESTART_THRESHOLD_SECONDS = 3.0

# Hard caps for untrusted/persisted state.  They are far above any real
# work (a week-long chapter, ten thousand chapters or bookmarks) and exist
# so crafted state cannot exhaust memory, overflow duration arithmetic, or
# smuggle terminal/bidi control characters into printed identity fields.
MAX_WORK_ID_CHARS = 512
MAX_CHAPTERS = 10_000
MAX_CHAPTER_SECONDS = 7 * 24 * 60 * 60.0
MAX_BOOKMARKS = 10_000
MAX_BOOKMARK_LABEL_CHARS = 1_000
MAX_TIMESTAMP_CHARS = 256
#: A persisted sleep timer longer than a week is crafted state, not a
#: listener's timer.  ``set_sleep_timer`` itself stays permissive for a
#: live session, but such a state refuses to validate/save (and therefore
#: can never be written in a form ``load`` would refuse).
MAX_SLEEP_TIMER_SECONDS = 7 * 24 * 60 * 60.0
MAX_STATE_BYTES = 1024 * 1024

_BIDI_CONTROLS = frozenset(
    "\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
)

_BOOKMARK_FIELDS = frozenset({"chapter_index", "position_seconds", "label", "created_at"})
_STATE_FIELDS = frozenset(
    {
        "work_id",
        "chapter_durations",
        "chapter_index",
        "position_seconds",
        "speed",
        "bookmarks",
        "sleep_timer_seconds",
        "playing",
        "updated_at",
    }
)


def _is_number(value: Any) -> bool:
    """True for real int/float values; bool is not a number here."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _require_finite_number(value: Any, name: str) -> float:
    if not _is_number(value):
        raise ValueError(f"{name} must be a finite number, got {value!r}")
    try:
        number = float(value)
    except OverflowError:
        # An int beyond float range is invalid input, not a crash.
        raise ValueError(f"{name} must be a finite number, got {value!r}") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number, got {value!r}")
    return number


def _require_clean_text(value: Any, name: str, max_chars: int) -> str:
    """A stored/printed string: bounded, no control or bidi-override chars."""
    if not isinstance(value, str):
        raise ValueError(f"{name} must be a string, got {value!r}")
    if len(value) > max_chars:
        raise ValueError(f"{name} must be at most {max_chars} characters")
    for char in value:
        code = ord(char)
        if code < 0x20 or 0x7F <= code <= 0x9F or char in _BIDI_CONTROLS:
            raise ValueError(f"{name} must not contain control characters")
    return value


def _object_without_duplicates(pairs: list) -> dict:
    """JSON object hook: duplicate keys are ambiguous, so reject them."""
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"saved player state has duplicate key {key!r}")
        result[key] = value
    return result


def _reject_json_constant(name: str) -> Any:
    raise ValueError(f"saved player state contains non-JSON constant {name}")


def _snap_speed(value: float) -> float:
    """Nearest allowed speed step; an exact tie goes to the lower step."""
    return min(SPEED_STEPS, key=lambda step: (abs(step - value), step))


@dataclass
class Bookmark:
    """A marked place inside a work: chapter, offset in it, and a label."""

    chapter_index: int
    position_seconds: float
    label: str = ""
    created_at: str = ""

    def __post_init__(self) -> None:
        self.position_seconds = _require_finite_number(
            self.position_seconds, "bookmark position_seconds"
        )
        self.validate()

    def validate(self) -> None:
        """Raise ``ValueError`` if the bookmark cannot point anywhere real.

        This checks the bookmark on its own; ``PlayerState.validate`` also
        checks that it lands inside that state's chapters.
        """
        if isinstance(self.chapter_index, bool) or not isinstance(self.chapter_index, int):
            raise ValueError(
                f"bookmark chapter_index must be an integer, got {self.chapter_index!r}"
            )
        if not 0 <= self.chapter_index < MAX_CHAPTERS:
            raise ValueError(
                f"bookmark chapter_index is out of range, got {self.chapter_index}"
            )
        position = _require_finite_number(
            self.position_seconds, "bookmark position_seconds"
        )
        if position < 0 or position > MAX_CHAPTER_SECONDS:
            raise ValueError(
                "bookmark position_seconds is out of range, "
                f"got {self.position_seconds}"
            )
        _require_clean_text(self.label, "bookmark label", MAX_BOOKMARK_LABEL_CHARS)
        _require_clean_text(self.created_at, "bookmark created_at", MAX_TIMESTAMP_CHARS)

    def to_dict(self) -> dict[str, Any]:
        return {
            "chapter_index": self.chapter_index,
            "position_seconds": self.position_seconds,
            "label": self.label,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: Any) -> "Bookmark":
        if not isinstance(data, dict):
            raise ValueError(f"bookmark must be a JSON object, got {data!r}")
        unknown = set(data) - _BOOKMARK_FIELDS
        if unknown:
            raise ValueError(f"bookmark has unknown fields: {sorted(unknown)}")
        for required in ("chapter_index", "position_seconds"):
            if required not in data:
                raise ValueError(f"bookmark is missing {required!r}")
        return cls(
            chapter_index=data["chapter_index"],
            position_seconds=data["position_seconds"],
            label=data.get("label", ""),
            created_at=data.get("created_at", ""),
        )


@dataclass
class PlayerState:
    """Where a listener is in one work, and how they are listening.

    ``chapter_durations`` is the ordered duration of every chapter in
    seconds. ``position_seconds`` is the offset inside the current
    chapter (``chapter_index``), not a global offset; use
    ``global_position()`` and ``seek_global()`` for whole-work offsets.
    The end of the work is represented as the last chapter with
    ``position_seconds`` equal to its duration.

    Construction validates everything and snaps ``speed`` to the nearest
    allowed step, rejecting a speed outside 0.5-3.0. Prefer the methods
    (``set_speed``, ``seek``, ``advance``, ...) over assigning fields
    directly, so the invariants always hold; ``save`` re-validates.
    """

    work_id: str
    chapter_durations: list[float]
    chapter_index: int = 0
    position_seconds: float = 0.0
    speed: float = 1.0
    bookmarks: list[Bookmark] = field(default_factory=list)
    sleep_timer_seconds: Optional[float] = None
    updated_at: str = ""
    playing: bool = True

    def __post_init__(self) -> None:
        # Normalize container/number types before validating, so ints from
        # JSON or callers become floats and the caller's list is not shared.
        if isinstance(self.chapter_durations, (list, tuple)):
            if len(self.chapter_durations) > MAX_CHAPTERS:
                raise ValueError(
                    f"a work may have at most {MAX_CHAPTERS} chapters"
                )
            self.chapter_durations = [
                _require_finite_number(duration, "chapter duration")
                for duration in self.chapter_durations
            ]
        self.position_seconds = _require_finite_number(
            self.position_seconds, "position_seconds"
        )
        speed = _require_finite_number(self.speed, "speed")
        if speed < MIN_SPEED or speed > MAX_SPEED:
            raise ValueError(
                f"speed must be between {MIN_SPEED} and {MAX_SPEED}, got {speed}"
            )
        self.speed = _snap_speed(speed)
        if isinstance(self.bookmarks, (list, tuple)):
            if len(self.bookmarks) > MAX_BOOKMARKS:
                raise ValueError(f"at most {MAX_BOOKMARKS} bookmarks are supported")
            self.bookmarks = list(self.bookmarks)
        if self.sleep_timer_seconds is not None:
            self.sleep_timer_seconds = _require_finite_number(
                self.sleep_timer_seconds, "sleep_timer_seconds"
            )
        self.validate()

    # -- validation -----------------------------------------------------

    def validate(self) -> None:
        """Raise ``ValueError`` if any field breaks the player invariants."""
        _require_clean_text(self.work_id, "work_id", MAX_WORK_ID_CHARS)
        if not self.work_id.strip():
            raise ValueError(f"work_id must be a non-empty string, got {self.work_id!r}")
        if not isinstance(self.chapter_durations, list) or not self.chapter_durations:
            raise ValueError("chapter_durations must be a non-empty list of durations")
        if len(self.chapter_durations) > MAX_CHAPTERS:
            raise ValueError(f"a work may have at most {MAX_CHAPTERS} chapters")
        for duration in self.chapter_durations:
            value = _require_finite_number(duration, "chapter duration")
            if value <= 0 or value > MAX_CHAPTER_SECONDS:
                raise ValueError(
                    "every chapter duration must be positive and at most "
                    f"{MAX_CHAPTER_SECONDS} seconds, got {duration}"
                )
        if isinstance(self.chapter_index, bool) or not isinstance(self.chapter_index, int):
            raise ValueError(
                f"chapter_index must be an integer, got {self.chapter_index!r}"
            )
        if not 0 <= self.chapter_index < len(self.chapter_durations):
            raise ValueError(
                f"chapter_index {self.chapter_index} is outside the "
                f"{len(self.chapter_durations)} chapters of this work"
            )
        _require_finite_number(self.position_seconds, "position_seconds")
        chapter_duration = self.chapter_durations[self.chapter_index]
        if not 0 <= self.position_seconds <= chapter_duration:
            raise ValueError(
                f"position_seconds {self.position_seconds} is outside the "
                f"current chapter (0 to {chapter_duration})"
            )
        _require_finite_number(self.speed, "speed")
        if self.speed not in SPEED_STEPS:
            raise ValueError(
                f"speed must be one of {list(SPEED_STEPS)}, got {self.speed}; "
                "use set_speed() to snap to the nearest step"
            )
        if not isinstance(self.bookmarks, list):
            raise ValueError("bookmarks must be a list of Bookmark")
        if len(self.bookmarks) > MAX_BOOKMARKS:
            raise ValueError(f"at most {MAX_BOOKMARKS} bookmarks are supported")
        for bookmark in self.bookmarks:
            if not isinstance(bookmark, Bookmark):
                raise ValueError(f"bookmarks must hold Bookmark objects, got {bookmark!r}")
            bookmark.validate()
            if bookmark.chapter_index >= len(self.chapter_durations):
                raise ValueError(
                    f"bookmark chapter_index {bookmark.chapter_index} is outside "
                    f"the {len(self.chapter_durations)} chapters of this work"
                )
            if bookmark.position_seconds > self.chapter_durations[bookmark.chapter_index]:
                raise ValueError(
                    "bookmark position_seconds "
                    f"{bookmark.position_seconds} is past the end of chapter "
                    f"{bookmark.chapter_index}"
                )
        if self.sleep_timer_seconds is not None:
            timer = _require_finite_number(
                self.sleep_timer_seconds, "sleep_timer_seconds"
            )
            if timer <= 0 or timer > MAX_SLEEP_TIMER_SECONDS:
                raise ValueError(
                    "sleep_timer_seconds must be positive, at most "
                    f"{MAX_SLEEP_TIMER_SECONDS}, or None, "
                    f"got {self.sleep_timer_seconds}"
                )
        if not isinstance(self.playing, bool):
            raise ValueError(f"playing must be True or False, got {self.playing!r}")
        _require_clean_text(self.updated_at, "updated_at", MAX_TIMESTAMP_CHARS)

    # -- derived positions ----------------------------------------------

    @property
    def total_duration(self) -> float:
        """Whole-work duration in seconds (audio time, before speed)."""
        try:
            return math.fsum(self.chapter_durations)
        except (OverflowError, TypeError, ValueError) as error:
            raise ValueError(f"chapter durations are not summable: {error}") from error

    @property
    def is_finished(self) -> bool:
        """True when the position is exactly at the end of the work."""
        return (
            self.chapter_index == len(self.chapter_durations) - 1
            and self.position_seconds >= self.chapter_durations[-1]
        )

    def global_position(self) -> float:
        """Offset from the start of the work, in audio seconds."""
        try:
            before = math.fsum(self.chapter_durations[: self.chapter_index])
            position = _require_finite_number(
                self.position_seconds, "position_seconds"
            )
        except (OverflowError, TypeError) as error:
            raise ValueError(f"chapter durations are not summable: {error}") from error
        return before + position

    def remaining_seconds(self) -> float:
        """Real seconds left to listen at the current speed.

        This is wall-clock time for the listener, so the remaining audio
        seconds are divided by the playback speed.
        """
        return (self.total_duration - self.global_position()) / self.speed

    def _set_global_position(self, global_seconds: float) -> None:
        """Place the position at a whole-work offset, clamped to the work.

        An offset exactly on a chapter boundary lands at the start of the
        next chapter, except the very end, which lands at the end of the
        last chapter. This makes ``seek_global`` the exact inverse of
        ``global_position``.
        """
        remaining = min(max(global_seconds, 0.0), self.total_duration)
        for index, duration in enumerate(self.chapter_durations):
            if remaining < duration or index == len(self.chapter_durations) - 1:
                self.chapter_index = index
                self.position_seconds = min(remaining, duration)
                return
            remaining -= duration

    # -- playback ---------------------------------------------------------

    def play(self) -> None:
        """Resume playback (clears a sleep-timer or manual pause)."""
        self.playing = True

    def pause(self) -> None:
        """Pause playback; ``advance`` then moves nothing."""
        self.playing = False

    def set_speed(self, speed: float) -> float:
        """Set the playback speed, snapping to the nearest allowed step.

        Allowed steps are ``SPEED_STEPS`` (0.5, 0.75, 1.0, ..., 3.0); a
        request exactly between two steps goes to the lower one. A request
        outside 0.5-3.0 is rejected with ``ValueError`` rather than
        clamped, so a caller bug is visible. Returns the speed in effect.
        """
        value = _require_finite_number(speed, "speed")
        if value < MIN_SPEED or value > MAX_SPEED:
            raise ValueError(
                f"speed must be between {MIN_SPEED} and {MAX_SPEED}, got {value}"
            )
        self.speed = _snap_speed(value)
        return self.speed

    def set_sleep_timer(self, seconds: Optional[float]) -> None:
        """Arm the sleep timer for *seconds* real seconds, or clear it.

        Pass ``None`` to clear. When the timer expires during ``advance``
        the player pauses; the timer then reads ``None`` again.
        """
        if seconds is None:
            self.sleep_timer_seconds = None
            return
        value = _require_finite_number(seconds, "sleep timer seconds")
        if value <= 0:
            raise ValueError(f"sleep timer seconds must be positive, got {value}")
        self.sleep_timer_seconds = value

    def advance(self, elapsed_real_seconds: float) -> bool:
        """Play forward for *elapsed_real_seconds* of real time.

        The position moves by ``elapsed_real_seconds * speed`` audio
        seconds, crossing chapter boundaries, and stops exactly at the
        end of the work. The sleep timer counts down the same real
        seconds: if it expires during this call, only the seconds before
        expiry are played and the player pauses.

        Returns True when the work is finished (the position is at the
        end), whether it finished during this call or was already there.
        While paused nothing moves and the result is the current finished
        state.
        """
        elapsed = _require_finite_number(elapsed_real_seconds, "elapsed_real_seconds")
        if elapsed < 0:
            raise ValueError(
                f"elapsed_real_seconds must not be negative, got {elapsed}"
            )
        if not self.playing or elapsed == 0:
            return self.is_finished

        effective = elapsed
        if self.sleep_timer_seconds is not None:
            effective = min(elapsed, self.sleep_timer_seconds)

        target = self.global_position() + effective * self.speed
        finished = target >= self.total_duration
        self._set_global_position(target)

        if self.sleep_timer_seconds is not None:
            self.sleep_timer_seconds -= effective
            if self.sleep_timer_seconds <= 0:
                self.sleep_timer_seconds = None
                self.playing = False
        if finished:
            self.playing = False
        return finished

    # -- seeking and chapter navigation -----------------------------------

    def seek(self, seconds: float) -> float:
        """Seek to *seconds* inside the current chapter, clamped to it.

        Returns the new position inside the chapter. Seeking does not
        change ``playing``.
        """
        value = _require_finite_number(seconds, "seek seconds")
        duration = self.chapter_durations[self.chapter_index]
        self.position_seconds = min(max(value, 0.0), duration)
        return self.position_seconds

    def seek_global(self, seconds: float) -> float:
        """Seek to *seconds* from the start of the work, clamped to it.

        The exact inverse of ``global_position``. Returns the new global
        position. Seeking does not change ``playing``.
        """
        value = _require_finite_number(seconds, "seek seconds")
        self._set_global_position(value)
        return self.global_position()

    def next_chapter(self) -> bool:
        """Skip to the start of the next chapter.

        On the last chapter there is nowhere to skip to, so the position
        moves to the end of the work and playback pauses. Returns True
        only when the chapter actually changed.
        """
        if self.chapter_index < len(self.chapter_durations) - 1:
            self.chapter_index += 1
            self.position_seconds = 0.0
            return True
        self.position_seconds = self.chapter_durations[-1]
        self.playing = False
        return False

    def previous_chapter(self) -> bool:
        """Go back, the way common players behave.

        More than ``PREVIOUS_RESTART_THRESHOLD_SECONDS`` into a chapter,
        restart that chapter. Otherwise go to the start of the previous
        chapter, or to the very start when already in the first chapter.
        Returns True only when the chapter actually changed.
        """
        if self.position_seconds > PREVIOUS_RESTART_THRESHOLD_SECONDS:
            self.position_seconds = 0.0
            return False
        if self.chapter_index > 0:
            self.chapter_index -= 1
            self.position_seconds = 0.0
            return True
        self.position_seconds = 0.0
        return False

    # -- bookmarks --------------------------------------------------------

    def add_bookmark(self, label: str = "") -> Bookmark:
        """Bookmark the current position and return the new bookmark.

        ``created_at`` is left empty for the caller (the interface layer)
        to stamp; this core never reads the clock.
        """
        if len(self.bookmarks) >= MAX_BOOKMARKS:
            raise ValueError(f"at most {MAX_BOOKMARKS} bookmarks are supported")
        bookmark = Bookmark(
            chapter_index=self.chapter_index,
            position_seconds=self.position_seconds,
            label=label,
        )
        self.bookmarks.append(bookmark)
        return bookmark

    # -- persistence --------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        return {
            "work_id": self.work_id,
            "chapter_durations": list(self.chapter_durations),
            "chapter_index": self.chapter_index,
            "position_seconds": self.position_seconds,
            "speed": self.speed,
            "bookmarks": [bookmark.to_dict() for bookmark in self.bookmarks],
            "sleep_timer_seconds": self.sleep_timer_seconds,
            "playing": self.playing,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: Any) -> "PlayerState":
        """Rebuild a state from ``to_dict`` output.

        A saved speed outside 0.5-3.0 is clamped into range (and snapped
        to the nearest step) instead of rejected, so an old or hand-edited
        resume file still opens. Everything else is validated strictly:
        corrupt data raises ``ValueError``.
        """
        if not isinstance(data, dict):
            raise ValueError(f"player state must be a JSON object, got {data!r}")
        unknown = set(data) - _STATE_FIELDS
        if unknown:
            raise ValueError(f"player state has unknown fields: {sorted(unknown)}")
        for required in ("work_id", "chapter_durations"):
            if required not in data:
                raise ValueError(f"player state is missing {required!r}")
        if not isinstance(data["chapter_durations"], list):
            raise ValueError("player state chapter_durations must be a list")
        if len(data["chapter_durations"]) > MAX_CHAPTERS:
            raise ValueError(f"a work may have at most {MAX_CHAPTERS} chapters")
        raw_bookmarks = data.get("bookmarks", [])
        if not isinstance(raw_bookmarks, list):
            raise ValueError("player state bookmarks must be a list")
        if len(raw_bookmarks) > MAX_BOOKMARKS:
            raise ValueError(f"at most {MAX_BOOKMARKS} bookmarks are supported")
        speed = _require_finite_number(data.get("speed", 1.0), "speed")
        speed = min(max(speed, MIN_SPEED), MAX_SPEED)
        return cls(
            work_id=data["work_id"],
            chapter_durations=data["chapter_durations"],
            chapter_index=data.get("chapter_index", 0),
            position_seconds=data.get("position_seconds", 0.0),
            speed=speed,
            bookmarks=[Bookmark.from_dict(item) for item in raw_bookmarks],
            sleep_timer_seconds=data.get("sleep_timer_seconds"),
            playing=data.get("playing", True),
            updated_at=data.get("updated_at", ""),
        )

    def save(self, path: Union[str, os.PathLike]) -> None:
        """Save the state as JSON at *path*, atomically.

        The JSON is written to a temporary file in the same directory,
        flushed to disk, and then renamed over *path*, so a crash or a
        flat battery mid-save leaves either the old state or the new one,
        never a half-written file. Parent directories are created.
        ``updated_at`` is saved as-is; stamp it before calling if wanted.
        """
        self.validate()
        target = Path(path)
        parent = target.parent if str(target.parent) else Path(".")
        text = json.dumps(self.to_dict(), sort_keys=True, ensure_ascii=False, indent=2)
        # Never write a file load() would refuse for size: that would
        # silently destroy the resume position it was meant to keep.
        if len(text.encode("utf-8")) + 1 > MAX_STATE_BYTES:
            raise ValueError(
                "saved player state would be larger than 1 MiB; refusing to save it"
            )
        parent.mkdir(parents=True, exist_ok=True)
        handle, temp_name = tempfile.mkstemp(
            dir=str(parent), prefix=target.name + ".", suffix=".tmp"
        )
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                stream.write(text)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp_name, target)
        except BaseException:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            raise

    @classmethod
    def load(cls, path: Union[str, os.PathLike]) -> Optional["PlayerState"]:
        """Load a state saved by ``save``.

        A missing file returns ``None`` (the listener simply has no saved
        position yet). A file that exists but is corrupt -- not JSON, not
        an object, or failing validation -- raises ``ValueError`` so the
        caller can decide to start over instead of silently losing the
        place. Other I/O errors (permissions and the like) propagate.
        """
        try:
            with Path(path).open("rb") as handle:
                raw = handle.read(MAX_STATE_BYTES + 1)
        except FileNotFoundError:
            return None
        if len(raw) > MAX_STATE_BYTES:
            raise ValueError(
                "saved player state is larger than 1 MiB; refusing to load it"
            )
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as error:
            raise ValueError(f"saved player state is not valid UTF-8: {error}") from error
        try:
            data = json.loads(
                text,
                object_pairs_hook=_object_without_duplicates,
                parse_constant=_reject_json_constant,
            )
        except (json.JSONDecodeError, RecursionError) as error:
            raise ValueError(f"saved player state is not valid JSON: {error}") from error
        return cls.from_dict(data)
