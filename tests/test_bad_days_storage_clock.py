"""Bad-days tests: storage pressure, disk-full, corruption, clock skew.

Emulated only (no physical hardware): a full disk is a monkeypatched
write/fsync/rename raising ``OSError(ENOSPC)``; storage pressure is the
bundle import size cap, the bundle.json cap, and many-chunk stores;
clock skew is saved timestamps far in the past/future (the player core
never reads the clock, so they must round-trip without moving the
listener) plus transcript ``cue_at`` boundary times.

The invariants under test, on every bad day:

- a rejected or interrupted write leaves no partial file and no
  temporary file behind, and never destroys the previous good state;
- a corrupt saved state fails plainly with ``ValueError``, the same way
  on every retry (no crash-loop, no silent mutation of the file), and
  saving a fresh state over it recovers;
- caps are enforced from declared sizes before content is trusted.
"""

import errno
import hashlib
import json
import math
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from cypheraudio.bundle import bundle_info, export_bundle, import_bundle
from cypheraudio.chunks import (
    DEFAULT_CHUNK_SIZE,
    FileChunkStore,
    MemoryChunkStore,
    split_bytes,
)
from cypheraudio.player import Bookmark, PlayerState
from cypheraudio.transcript import Cue, cue_at, format_timestamp, parse_vtt


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def enospc() -> OSError:
    return OSError(errno.ENOSPC, "No space left on device")


def make_state(**overrides) -> PlayerState:
    fields = {"work_id": "work-abc", "chapter_durations": [60.0, 90.0, 30.0]}
    fields.update(overrides)
    return PlayerState(**fields)


CHUNK_A = b"first audio chunk bytes" * 10
CHUNK_B = b"second audio chunk bytes" * 10
HASH_A = sha(CHUNK_A)
HASH_B = sha(CHUNK_B)


def make_manifest() -> dict:
    """A fully honest manifest: every field present, size_bytes true.

    Export/import now verify manifest validity and that each chapter's
    declared size is exactly the sum of its referenced chunks (counted
    per reference, so chapter-2 carries HASH_A's bytes again), so the
    fixture must tell the truth like a real sender's manifest would.
    """
    return {
        "title": "Demo Work",
        "author": "Example Author",
        "language": "pt-BR",
        "license": "public domain",
        "description": "Bad-days storage fixture work.",
        "created_at": "2026-01-01T00:00:00Z",
        "chapters": [
            {
                "id": "chapter-1",
                "title": "One",
                "start_seconds": 0.0,
                "duration_seconds": 10.0,
                "chunk_hashes": [HASH_A],
                "size_bytes": len(CHUNK_A),
                "language": "pt-BR",
                "transcript_hash": None,
            },
            {
                "id": "chapter-2",
                "title": "Two",
                "start_seconds": 10.0,
                "duration_seconds": 10.0,
                "chunk_hashes": [HASH_B, HASH_A],
                "size_bytes": len(CHUNK_B) + len(CHUNK_A),
                "language": "pt-BR",
                "transcript_hash": None,
            },
        ],
    }


def declared_total(path: Path) -> int:
    with zipfile.ZipFile(path) as archive:
        return sum(info.file_size for info in archive.infolist())


def dir_names(path: Path) -> list[str]:
    return sorted(entry.name for entry in path.iterdir())


class BundleStoragePressureTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.bundle = self.dir / "work.zip"
        export_bundle(
            self.bundle, make_manifest(), {HASH_A: CHUNK_A, HASH_B: CHUNK_B}
        )

    def test_import_at_exact_cap_passes_one_byte_under_fails(self):
        total = declared_total(self.bundle)
        result = import_bundle(self.bundle, max_total_bytes=total)
        self.assertEqual(result["chunks"], {HASH_A: CHUNK_A, HASH_B: CHUNK_B})
        before = dir_names(self.dir)
        with self.assertRaisesRegex(ValueError, "exceeds the cap"):
            import_bundle(self.bundle, max_total_bytes=total - 1)
        # A rejected import extracts/writes nothing at all.
        self.assertEqual(dir_names(self.dir), before)

    def test_bundle_info_enforces_the_same_cap(self):
        total = declared_total(self.bundle)
        self.assertEqual(
            bundle_info(self.bundle, max_total_bytes=total)["chunks"], 2
        )
        with self.assertRaisesRegex(ValueError, "exceeds the cap"):
            bundle_info(self.bundle, max_total_bytes=total - 1)

    def test_cap_argument_itself_is_validated(self):
        # Zero is a valid cap (it rejects every non-empty bundle);
        # these are not caps at all.
        with self.assertRaisesRegex(ValueError, "exceeds the cap of 0"):
            import_bundle(self.bundle, max_total_bytes=0)
        for bad in (-1, True, 1.5, "1000", None):
            with self.subTest(max_total_bytes=bad):
                with self.assertRaises(ValueError):
                    import_bundle(self.bundle, max_total_bytes=bad)
                with self.assertRaises(ValueError):
                    bundle_info(self.bundle, max_total_bytes=bad)

    def test_zip_bomb_declared_size_rejected_from_headers(self):
        # 2 MiB of zeros deflate to a tiny file; the declared size is
        # what the cap judges, before any chunk bytes are trusted.
        zeros = b"\x00" * (2 * 1024 * 1024)
        zeros_hash = sha(zeros)
        # Honest manifest (all fields, true size_bytes): the cap, not
        # manifest validation, is what must refuse this bundle.
        manifest = {
            "title": "Silence",
            "author": "Example Author",
            "language": "pt-BR",
            "license": "public domain",
            "description": "Zip-bomb fixture work.",
            "created_at": "2026-01-01T00:00:00Z",
            "chapters": [
                {
                    "id": "c1",
                    "title": "One",
                    "start_seconds": 0.0,
                    "duration_seconds": 10.0,
                    "chunk_hashes": [zeros_hash],
                    "size_bytes": len(zeros),
                    "language": "pt-BR",
                    "transcript_hash": None,
                }
            ],
        }
        bomb = self.dir / "bomb.zip"
        export_bundle(bomb, manifest, {zeros_hash: zeros})
        # Our exporter stores audio chunks now (cycle 43); a hostile
        # tool deflates them, so the bomb is re-coated that way and
        # the declared size is still what the cap must judge.
        with zipfile.ZipFile(bomb) as z:
            entries = [(n, z.read(n)) for n in z.namelist()]
        with zipfile.ZipFile(bomb, "w",
                             compression=zipfile.ZIP_DEFLATED) as z:
            for name, data in entries:
                z.writestr(name, data)
        self.assertLess(bomb.stat().st_size, 64 * 1024)  # really compressed
        with self.assertRaisesRegex(ValueError, "exceeds the cap"):
            import_bundle(bomb, max_total_bytes=100_000)
        # The same bundle is fine for a caller whose cap allows it.
        result = import_bundle(bomb, max_total_bytes=declared_total(bomb))
        self.assertEqual(result["chunks"][zeros_hash], zeros)

    def test_implausibly_large_bundle_json_rejected_before_parsing(self):
        # bundle.json over the 16 MiB plausibility cap: rejected on its
        # declared size, even though the content is not even JSON and
        # the caller's total cap is generous.
        path = self.dir / "fat-json.zip"
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr("bundle.json", b" " * (16 * 1024 * 1024 + 1))
        with self.assertRaisesRegex(ValueError, "implausibly large"):
            import_bundle(path)
        # Exactly at the cap it is the JSON parser, not the size cap,
        # that rejects it -- the boundary is where the code says it is.
        at_cap = self.dir / "at-cap.zip"
        with zipfile.ZipFile(at_cap, "w", compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr("bundle.json", b" " * (16 * 1024 * 1024))
        with self.assertRaisesRegex(ValueError, "malformed JSON"):
            import_bundle(at_cap)

    def test_rejected_export_leaves_no_partial_file(self):
        destination = self.dir / "rejected.zip"
        with self.assertRaises(ValueError):  # manifest chunk missing
            export_bundle(destination, make_manifest(), {HASH_A: CHUNK_A})
        self.assertFalse(destination.exists())
        with self.assertRaises(ValueError):  # bytes do not hash to key
            export_bundle(
                destination,
                make_manifest(),
                {HASH_A: CHUNK_A, HASH_B: b"not the chunk"},
            )
        self.assertFalse(destination.exists())
        self.assertEqual(dir_names(self.dir), ["work.zip"])  # no temp files

    def test_rejected_export_preserves_existing_destination(self):
        destination = self.dir / "keep.zip"
        destination.write_bytes(b"previous good bundle")
        with self.assertRaises(ValueError):
            export_bundle(destination, make_manifest(), {HASH_A: CHUNK_A})
        self.assertEqual(destination.read_bytes(), b"previous good bundle")
        self.assertEqual(dir_names(self.dir), ["keep.zip", "work.zip"])

    def test_export_disk_full_on_rename_preserves_destination(self):
        destination = self.dir / "keep.zip"
        destination.write_bytes(b"previous good bundle")
        with mock.patch(
            "cypheraudio.bundle.os.replace", side_effect=enospc()
        ):
            with self.assertRaises(OSError) as caught:
                export_bundle(
                    destination,
                    make_manifest(),
                    {HASH_A: CHUNK_A, HASH_B: CHUNK_B},
                )
        self.assertEqual(caught.exception.errno, errno.ENOSPC)
        self.assertEqual(destination.read_bytes(), b"previous good bundle")
        self.assertEqual(dir_names(self.dir), ["keep.zip", "work.zip"])
        # Recovery: once space is back, the same export succeeds.
        export_bundle(
            destination, make_manifest(), {HASH_A: CHUNK_A, HASH_B: CHUNK_B}
        )
        self.assertEqual(import_bundle(destination)["summary"]["chunks"], 2)

    def test_export_disk_full_mid_write_leaves_nothing(self):
        destination = self.dir / "new.zip"
        with mock.patch.object(
            zipfile.ZipFile, "writestr", side_effect=enospc()
        ):
            with self.assertRaises(OSError):
                export_bundle(
                    destination,
                    make_manifest(),
                    {HASH_A: CHUNK_A, HASH_B: CHUNK_B},
                )
        self.assertFalse(destination.exists())
        self.assertEqual(dir_names(self.dir), ["work.zip"])  # temp cleaned

    def test_truncated_bundle_fails_plainly_and_repeatably(self):
        raw = self.bundle.read_bytes()
        truncated = self.dir / "truncated.zip"
        truncated.write_bytes(raw[: len(raw) // 2])
        before = dir_names(self.dir)
        for _ in range(2):  # same plain failure, no state to crash-loop on
            with self.assertRaises(ValueError):
                import_bundle(truncated)
        self.assertEqual(dir_names(self.dir), before)
        # The intact original is unaffected by its truncated sibling.
        self.assertEqual(import_bundle(self.bundle)["summary"]["chunks"], 2)

    def test_missing_bundle_is_a_plain_os_error(self):
        with self.assertRaises(FileNotFoundError):
            import_bundle(self.dir / "nope.zip")
        with self.assertRaises(FileNotFoundError):
            bundle_info(self.dir / "nope.zip")

    def test_bundle_created_at_clock_skew_still_imports(self):
        # A sending phone with a wildly wrong clock must not make its
        # bundle unimportable: created_at is informational only.
        for created_at in (
            "1970-01-01T00:00:00Z",
            "2999-12-31T23:59:59Z",
            "not a timestamp at all",
        ):
            with self.subTest(created_at=created_at):
                rewritten = self.dir / "skewed.zip"
                with zipfile.ZipFile(self.bundle) as source:
                    bundle = json.loads(source.read("bundle.json"))
                    entries = {
                        name: source.read(name)
                        for name in source.namelist()
                        if name != "bundle.json"
                    }
                bundle["created_at"] = created_at
                with zipfile.ZipFile(rewritten, "w") as target:
                    target.writestr("bundle.json", json.dumps(bundle))
                    for name, data in entries.items():
                        target.writestr(name, data)
                result = import_bundle(rewritten)
                self.assertEqual(
                    result["chunks"], {HASH_A: CHUNK_A, HASH_B: CHUNK_B}
                )


class ChunkStoreStoragePressureTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.store = FileChunkStore(self.dir / "store")

    def test_split_bytes_never_exceeds_the_chunk_size_cap(self):
        import random

        data = random.Random(42).randbytes(1024 * 1024 + 123)
        pieces = split_bytes(data, chunk_size=64 * 1024)
        self.assertTrue(all(len(piece) <= 64 * 1024 for piece in pieces))
        self.assertEqual(b"".join(pieces), data)
        default_pieces = split_bytes(data)
        self.assertTrue(
            all(len(piece) <= DEFAULT_CHUNK_SIZE for piece in default_pieces)
        )

    def test_many_chunks_and_duplicate_puts_stay_consistent(self):
        payloads = [f"chunk-{index}".encode() * 20 for index in range(128)]
        hashes = [self.store.put(payload) for payload in payloads]
        self.assertEqual(len(self.store), 128)
        self.assertEqual(self.store.hashes(), sorted(hashes))
        for payload, digest in zip(payloads, hashes):
            self.assertEqual(digest, sha(payload))  # independent oracle
            self.assertEqual(self.store.get(digest), payload)
        # Re-putting everything (a re-sync under storage pressure) is a
        # no-op: same count, same file set, no temp files.
        for payload in payloads:
            self.store.put(payload)
        self.assertEqual(len(self.store), 128)
        self.assertEqual(dir_names(self.store.root), sorted(hashes))
        self.assertEqual(self.store.missing(hashes), [])

    def test_disk_full_on_rename_leaves_no_partial_chunk(self):
        good = self.store.put(CHUNK_A)
        with mock.patch(
            "cypheraudio.chunks.os.replace", side_effect=enospc()
        ):
            with self.assertRaises(OSError) as caught:
                self.store.put(CHUNK_B)
        self.assertEqual(caught.exception.errno, errno.ENOSPC)
        self.assertFalse(self.store.has(HASH_B))
        self.assertEqual(self.store.hashes(), [good])
        self.assertEqual(dir_names(self.store.root), [good])  # no temp left
        # Recovery once space returns.
        self.assertEqual(self.store.put(CHUNK_B), HASH_B)
        self.assertEqual(self.store.get(HASH_B), CHUNK_B)

    def test_disk_full_on_fsync_leaves_no_partial_chunk(self):
        with mock.patch("cypheraudio.chunks.os.fsync", side_effect=enospc()):
            with self.assertRaises(OSError):
                self.store.put(CHUNK_A)
        self.assertEqual(len(self.store), 0)
        self.assertEqual(dir_names(self.store.root), [])
        self.assertEqual(self.store.put(CHUNK_A), HASH_A)

    def test_put_verified_mismatch_writes_nothing(self):
        with self.assertRaises(ValueError):
            self.store.put_verified(HASH_A, CHUNK_B)
        self.assertEqual(len(self.store), 0)
        self.assertEqual(dir_names(self.store.root), [])
        memory = MemoryChunkStore()
        with self.assertRaises(ValueError):
            memory.put_verified(HASH_A, CHUNK_B)
        self.assertEqual(len(memory), 0)

    def test_corrupted_or_truncated_chunk_file_detected_and_healed(self):
        digest = self.store.put(CHUNK_A)
        path = self.store.root / digest
        for damage in (b"X" * len(CHUNK_A), CHUNK_A[:10], b""):
            with self.subTest(damage_len=len(damage)):
                path.write_bytes(damage)
                # has() is verified presence: a corrupt/truncated file
                # at the right name does not count as having the chunk.
                self.assertFalse(self.store.has(digest))
                with self.assertRaisesRegex(ValueError, "corrupted"):
                    self.store.get(digest)
                # Storing the true bytes again self-heals the file.
                self.assertEqual(self.store.put(CHUNK_A), digest)
                self.assertTrue(self.store.has(digest))
                self.assertEqual(self.store.get(digest), CHUNK_A)

    def test_missing_chunk_is_plain_key_error_every_time(self):
        for _ in range(2):
            with self.assertRaises(KeyError):
                self.store.get(HASH_A)
        self.assertFalse(self.store.has(HASH_A))
        self.assertEqual(self.store.missing([HASH_A, HASH_B]), [HASH_A, HASH_B])

    def test_store_root_that_is_a_file_fails_plainly(self):
        blocker = self.dir / "a-file"
        blocker.write_bytes(b"not a directory")
        with self.assertRaises(OSError):
            FileChunkStore(blocker)
        with self.assertRaises(OSError):
            FileChunkStore(blocker / "store")


class PlayerStateCorruptionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.path = self.dir / "state.json"

    def corrupt_variants(self) -> dict[str, bytes]:
        good = make_state(
            chapter_index=1, position_seconds=12.5, speed=1.5
        ).to_dict()
        variants = {
            "empty": b"",
            "whitespace": b"  \n",
            "garbage": b"this is not json {",
            "truncated": json.dumps(good).encode()[:40],
            "not-utf8": b"\xff\xfe\x00\x01binary",
            "json-list": b"[1, 2, 3]",
            "json-string": b'"just a string"',
            "json-null": b"null",
            "json-number": b"42",
            "missing-work-id": json.dumps(
                {"chapter_durations": [60.0]}
            ).encode(),
            "missing-durations": json.dumps({"work_id": "w"}).encode(),
            "unknown-field": json.dumps({**good, "surprise": 1}).encode(),
            "durations-not-list": json.dumps(
                {**good, "chapter_durations": "60"}
            ).encode(),
            "position-past-chapter": json.dumps(
                {**good, "chapter_index": 0, "position_seconds": 9999.0}
            ).encode(),
            "chapter-index-huge": json.dumps(
                {**good, "chapter_index": 10**9}
            ).encode(),
            "negative-sleep-timer": json.dumps(
                {**good, "sleep_timer_seconds": -5.0}
            ).encode(),
            "bookmark-past-end": json.dumps(
                {
                    **good,
                    "bookmarks": [
                        {"chapter_index": 99, "position_seconds": 0.0}
                    ],
                }
            ).encode(),
            "updated-at-not-string": json.dumps(
                {**good, "updated_at": 1234567890}
            ).encode(),
            "bookmark-created-at-not-string": json.dumps(
                {
                    **good,
                    "bookmarks": [
                        {
                            "chapter_index": 0,
                            "position_seconds": 1.0,
                            "created_at": 0,
                        }
                    ],
                }
            ).encode(),
            # Python's json accepts NaN/Infinity tokens; the state must not.
            "nan-speed": json.dumps({**good, "speed": float("nan")}).encode(),
            "inf-position": json.dumps(
                {**good, "position_seconds": float("inf")}
            ).encode(),
        }
        return variants

    def test_every_corruption_fails_plainly_repeatably_and_recovers(self):
        for name, raw in self.corrupt_variants().items():
            with self.subTest(variant=name):
                self.path.write_bytes(raw)
                for _ in range(2):  # no crash-loop, no state change
                    with self.assertRaises(ValueError):
                        PlayerState.load(self.path)
                    # Loading never mutates/deletes the corrupt file:
                    # the caller decides to start over.
                    self.assertEqual(self.path.read_bytes(), raw)
                # Recovery path: save a fresh state over the wreckage.
                fresh = make_state(chapter_index=2, position_seconds=3.0)
                fresh.save(self.path)
                loaded = PlayerState.load(self.path)
                self.assertEqual(loaded.to_dict(), fresh.to_dict())

    def test_missing_state_file_is_none_not_an_error(self):
        self.assertIsNone(PlayerState.load(self.path))
        self.assertIsNone(PlayerState.load(self.dir / "deep" / "state.json"))

    def test_state_path_that_is_a_directory_is_plain_os_error(self):
        with self.assertRaises(IsADirectoryError):
            PlayerState.load(self.dir)

    def test_out_of_range_saved_speed_clamps_instead_of_locking_out(self):
        for saved, expected in ((999.0, 3.0), (-5.0, 0.5), (0.0, 0.5)):
            with self.subTest(saved=saved):
                data = make_state().to_dict()
                data["speed"] = saved
                self.path.write_text(json.dumps(data), encoding="utf-8")
                self.assertEqual(PlayerState.load(self.path).speed, expected)

    def test_many_bookmarks_round_trip_under_storage_pressure(self):
        state = make_state()
        for index in range(1000):
            state.bookmarks.append(
                Bookmark(
                    chapter_index=index % 3,
                    position_seconds=float(index % 30),
                    label=f"mark {index}",
                    created_at="2026-12-16T00:00:00Z",
                )
            )
        state.save(self.path)
        loaded = PlayerState.load(self.path)
        self.assertEqual(len(loaded.bookmarks), 1000)
        self.assertEqual(loaded.to_dict(), state.to_dict())


class PlayerStateDiskFullTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.path = self.dir / "state.json"
        self.original = make_state(chapter_index=1, position_seconds=12.5)
        self.original.save(self.path)
        self.original_bytes = self.path.read_bytes()

    def assert_preserved_and_clean(self):
        self.assertEqual(self.path.read_bytes(), self.original_bytes)
        self.assertEqual(dir_names(self.dir), ["state.json"])  # no temp left
        self.assertEqual(
            PlayerState.load(self.path).to_dict(), self.original.to_dict()
        )

    def test_disk_full_on_rename_preserves_previous_state(self):
        moved = make_state(chapter_index=2, position_seconds=29.0)
        with mock.patch(
            "cypheraudio.player.os.replace", side_effect=enospc()
        ):
            with self.assertRaises(OSError) as caught:
                moved.save(self.path)
        self.assertEqual(caught.exception.errno, errno.ENOSPC)
        self.assert_preserved_and_clean()
        moved.save(self.path)  # recovery once space returns
        self.assertEqual(PlayerState.load(self.path).chapter_index, 2)

    def test_disk_full_on_fsync_preserves_previous_state(self):
        with mock.patch("cypheraudio.player.os.fsync", side_effect=enospc()):
            with self.assertRaises(OSError):
                make_state(chapter_index=2).save(self.path)
        self.assert_preserved_and_clean()

    def test_disk_full_creating_temp_file_preserves_previous_state(self):
        with mock.patch(
            "cypheraudio.player.tempfile.mkstemp", side_effect=enospc()
        ):
            with self.assertRaises(OSError):
                make_state(chapter_index=2).save(self.path)
        self.assert_preserved_and_clean()

    def test_save_where_parent_is_a_file_fails_plainly(self):
        blocker = self.dir / "blocker"
        blocker.write_bytes(b"file, not a directory")
        with self.assertRaises(OSError):
            make_state().save(blocker / "state.json")
        self.assertEqual(blocker.read_bytes(), b"file, not a directory")


class ClockSkewTests(unittest.TestCase):
    """Saved timestamps are the caller's strings; skew must not bite."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = Path(self._tmp.name) / "state.json"

    def test_far_past_and_future_timestamps_round_trip_exactly(self):
        for stamp in (
            "1970-01-01T00:00:00Z",
            "1900-01-01T00:00:00Z",
            "2999-12-31T23:59:59Z",
            "9999-12-31T23:59:59Z",
            "",
            "clock was never set",
        ):
            with self.subTest(stamp=stamp):
                state = make_state(
                    chapter_index=1,
                    position_seconds=42.0,
                    updated_at=stamp,
                    bookmarks=[
                        Bookmark(1, 42.0, label="here", created_at=stamp)
                    ],
                )
                state.save(self.path)
                loaded = PlayerState.load(self.path)
                self.assertEqual(loaded.updated_at, stamp)
                self.assertEqual(loaded.bookmarks[0].created_at, stamp)
                # Position is audio time, untouched by wall-clock skew.
                self.assertEqual(loaded.global_position(), 102.0)

    def test_bookmark_order_is_insertion_order_not_clock_order(self):
        state = make_state(
            bookmarks=[
                Bookmark(0, 10.0, "future", "2999-01-01T00:00:00Z"),
                Bookmark(0, 20.0, "past", "1970-01-01T00:00:00Z"),
                Bookmark(0, 30.0, "present", "2026-12-16T00:00:00Z"),
            ]
        )
        state.save(self.path)
        loaded = PlayerState.load(self.path)
        self.assertEqual(
            [mark.label for mark in loaded.bookmarks],
            ["future", "past", "present"],
        )

    def test_absurd_elapsed_times_clamp_to_the_end_of_the_work(self):
        for elapsed in (10**9, 1e15, 1e308):
            with self.subTest(elapsed=elapsed):
                state = make_state(speed=3.0)
                self.assertTrue(state.advance(elapsed))
                self.assertTrue(state.is_finished)
                self.assertEqual(state.global_position(), 180.0)
                self.assertFalse(state.playing)
                # Advancing past the end again stays exactly at the end.
                state.play()
                self.assertTrue(state.advance(elapsed))
                self.assertEqual(state.global_position(), 180.0)

    def test_non_finite_or_negative_elapsed_rejected_position_kept(self):
        state = make_state(chapter_index=1, position_seconds=10.0)
        for elapsed in (math.inf, -math.inf, math.nan, -1.0, True, "60"):
            with self.subTest(elapsed=elapsed):
                with self.assertRaises(ValueError):
                    state.advance(elapsed)
                self.assertEqual(state.global_position(), 70.0)

    def test_seeks_far_outside_the_work_clamp(self):
        state = make_state(chapter_index=1)
        self.assertEqual(state.seek(1e12), 90.0)
        self.assertEqual(state.seek(-1e12), 0.0)
        self.assertEqual(state.seek_global(1e12), 180.0)
        self.assertTrue(state.is_finished)
        self.assertEqual(state.seek_global(-1e12), 0.0)
        for bad in (math.inf, math.nan):
            with self.assertRaises(ValueError):
                state.seek(bad)
            with self.assertRaises(ValueError):
                state.seek_global(bad)

    def test_huge_sleep_timer_counts_real_seconds_only(self):
        state = make_state()
        state.set_sleep_timer(1e12)
        self.assertFalse(state.advance(30.0))
        self.assertEqual(state.global_position(), 30.0)
        self.assertEqual(state.sleep_timer_seconds, 1e12 - 30.0)
        self.assertTrue(state.playing)


class TranscriptCueBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.cues = [
            Cue(0.0, 2.0, "first"),
            Cue(2.0, 4.0, "second"),
            Cue(10.0, 12.0, "after a gap"),
        ]

    def test_cue_at_exact_boundaries(self):
        self.assertEqual(cue_at(self.cues, 0).text, "first")
        self.assertEqual(cue_at(self.cues, 1.999).text, "first")
        # At an exact boundary the cue starting there wins.
        self.assertEqual(cue_at(self.cues, 2.0).text, "second")
        self.assertEqual(cue_at(self.cues, 3.999).text, "second")
        # End is exclusive: in the gap, and at the final end, no cue.
        self.assertIsNone(cue_at(self.cues, 4.0))
        self.assertIsNone(cue_at(self.cues, 9.999))
        self.assertEqual(cue_at(self.cues, 10.0).text, "after a gap")
        self.assertIsNone(cue_at(self.cues, 12.0))

    def test_cue_at_absurd_times_is_none_not_a_crash(self):
        for t in (-1.0, -1e12, 1e12, math.inf, -math.inf, math.nan):
            with self.subTest(t=t):
                self.assertIsNone(cue_at(self.cues, t))
        self.assertIsNone(cue_at([], 0.0))
        self.assertIsNone(cue_at([], 1e12))

    def test_cue_at_rejects_non_numeric_time_plainly(self):
        for t in (True, "12", None):
            with self.subTest(t=t):
                with self.assertRaises(ValueError):
                    cue_at(self.cues, t)

    def test_overlapping_and_zero_duration_cues(self):
        cues = [Cue(0.0, 10.0, "long"), Cue(2.0, 3.0, "short")]
        self.assertEqual(cue_at(cues, 2.5).text, "short")  # most recent
        self.assertEqual(cue_at(cues, 5.0).text, "long")  # falls back
        zero = [Cue(5.0, 5.0, "instant")]
        self.assertIsNone(cue_at(zero, 5.0))  # covers no instant

    def test_format_timestamp_boundaries_and_far_future(self):
        self.assertEqual(format_timestamp(0), "0:00")
        self.assertEqual(format_timestamp(59.999), "0:59")  # never rounds up
        self.assertEqual(format_timestamp(60), "1:00")
        self.assertEqual(format_timestamp(3599.9), "59:59")
        self.assertEqual(format_timestamp(3600), "1:00:00")
        self.assertEqual(format_timestamp(360000), "100:00:00")

    def test_parse_vtt_far_future_and_impossible_clock_times(self):
        cues = parse_vtt(
            "WEBVTT\n\n100:00:00.000 --> 100:00:01.500\nfar future\n"
        )
        self.assertEqual(cues[0].start, 360000.0)
        self.assertEqual(cue_at(cues, 360000.0).text, "far future")
        for timing in (
            "23:59:60.000 --> 23:59:61.000",  # leap second: not guessed at
            "01:60:00.000 --> 01:60:01.000",  # minute 60 with hours present
            "00:00:02.000 --> 00:00:01.000",  # end before start
        ):
            with self.subTest(timing=timing):
                with self.assertRaises(ValueError):
                    parse_vtt(f"WEBVTT\n\n{timing}\ntext\n")


if __name__ == "__main__":
    unittest.main()
