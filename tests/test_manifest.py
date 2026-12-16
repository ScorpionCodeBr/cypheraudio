"""Tests for cypheraudio.manifest: hash-identified works and chapters."""

import copy
import hashlib
import json
import unittest

from cypheraudio.manifest import (
    Chapter,
    WorkManifest,
    canonical_json,
    is_hash,
    sha256_hex,
)

HASH_A = "a" * 64
HASH_B = "0123456789abcdef" * 4
HASH_C = "f" * 64


def make_chapter(**overrides):
    fields = {
        "id": "cap-1",
        "title": "Capítulo um",
        "start_seconds": 0,
        "duration_seconds": 600.5,
        "chunk_hashes": [HASH_A, HASH_B],
        "size_bytes": 9_600_000,
    }
    fields.update(overrides)
    return Chapter(**fields)


def make_manifest(**overrides):
    fields = {
        "title": "Conhecimento livre",
        "author": "Autora Exemplo",
        "language": "pt-BR",
        "license": "public domain",
        "chapters": [
            make_chapter(),
            make_chapter(
                id="cap-2",
                title="Capítulo dois",
                start_seconds=600.5,
                duration_seconds=300,
                chunk_hashes=[HASH_C],
                size_bytes=4_800_000,
                transcript_hash=HASH_B,
            ),
        ],
        "description": "Uma obra de exemplo.",
        "created_at": "2026-12-16T18:00:00-03:00",
    }
    fields.update(overrides)
    return WorkManifest(**fields)


class CanonicalJsonTests(unittest.TestCase):
    def test_sorted_keys_minimal_separators(self):
        self.assertEqual(
            canonical_json({"b": 1, "a": [2, 3]}), b'{"a":[2,3],"b":1}'
        )

    def test_non_ascii_kept_as_utf8(self):
        encoded = canonical_json({"título": "ação"})
        self.assertEqual(encoded, '{"título":"ação"}'.encode("utf-8"))
        self.assertNotIn(b"\\u", encoded)

    def test_key_order_does_not_change_bytes(self):
        self.assertEqual(
            canonical_json({"a": 1, "b": {"y": 2, "x": 3}}),
            canonical_json({"b": {"x": 3, "y": 2}, "a": 1}),
        )

    def test_round_trips_through_json(self):
        obj = {"a": [1, 2.5, None, True], "b": "texto"}
        self.assertEqual(json.loads(canonical_json(obj)), obj)


class Sha256HexTests(unittest.TestCase):
    def test_known_vector_empty(self):
        self.assertEqual(
            sha256_hex(b""),
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        )

    def test_known_vector_abc(self):
        self.assertEqual(
            sha256_hex(b"abc"),
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
        )

    def test_matches_hashlib_and_is_a_hash(self):
        digest = sha256_hex("áudio".encode("utf-8"))
        self.assertEqual(
            digest, hashlib.sha256("áudio".encode("utf-8")).hexdigest()
        )
        self.assertTrue(is_hash(digest))

    def test_rejects_text(self):
        with self.assertRaises(TypeError):
            sha256_hex("not bytes")


class IsHashTests(unittest.TestCase):
    def test_accepts_lowercase_hex_64(self):
        self.assertTrue(is_hash(HASH_A))
        self.assertTrue(is_hash(HASH_B))
        self.assertTrue(is_hash("0" * 64))

    def test_rejects_uppercase(self):
        self.assertFalse(is_hash("A" * 64))

    def test_rejects_wrong_length(self):
        self.assertFalse(is_hash("a" * 63))
        self.assertFalse(is_hash("a" * 65))
        self.assertFalse(is_hash(""))

    def test_rejects_non_hex_and_non_string(self):
        self.assertFalse(is_hash("g" * 64))
        self.assertFalse(is_hash("a" * 63 + " "))
        self.assertFalse(is_hash(None))
        self.assertFalse(is_hash(123))
        self.assertFalse(is_hash(b"a" * 64))


class ChapterTests(unittest.TestCase):
    def test_defaults(self):
        chapter = make_chapter()
        self.assertEqual(chapter.language, "pt-BR")
        self.assertIsNone(chapter.transcript_hash)
        chapter.validate()  # must not raise

    def test_to_dict_from_dict_round_trip(self):
        chapter = make_chapter(transcript_hash=HASH_C)
        data = chapter.to_dict()
        self.assertEqual(
            set(data),
            {
                "id",
                "title",
                "start_seconds",
                "duration_seconds",
                "chunk_hashes",
                "size_bytes",
                "language",
                "transcript_hash",
            },
        )
        self.assertEqual(Chapter.from_dict(data), chapter)
        self.assertEqual(Chapter.from_dict(data).to_dict(), data)

    def test_chunk_hashes_list_is_copied(self):
        hashes = [HASH_A]
        chapter = make_chapter(chunk_hashes=hashes)
        hashes.append(HASH_B)
        self.assertEqual(chapter.chunk_hashes, [HASH_A])
        data = chapter.to_dict()
        data["chunk_hashes"].append(HASH_B)
        self.assertEqual(chapter.chunk_hashes, [HASH_A])

    def test_validate_rejects_empty_id_title_language(self):
        for field_name in ("id", "title", "language"):
            for bad in ("", "   ", None, 7):
                with self.subTest(field=field_name, bad=bad):
                    with self.assertRaises(ValueError):
                        make_chapter(**{field_name: bad}).validate()

    def test_validate_rejects_bad_times(self):
        for overrides in (
            {"start_seconds": -1},
            {"start_seconds": "0"},
            {"start_seconds": True},
            {"start_seconds": float("nan")},
            {"duration_seconds": 0},
            {"duration_seconds": -5},
            {"duration_seconds": False},
            {"duration_seconds": float("inf")},
            {"duration_seconds": None},
        ):
            with self.subTest(overrides=overrides):
                with self.assertRaises(ValueError):
                    make_chapter(**overrides).validate()

    def test_validate_rejects_bad_chunk_hashes(self):
        for bad in (
            ["A" * 64],
            ["abc"],
            [None],
            [123],
            "not-a-list",
            None,
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    make_chapter(chunk_hashes=bad).validate()

    def test_validate_rejects_bad_size(self):
        for bad in (-1, 1.5, "10", True, None):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    make_chapter(size_bytes=bad).validate()
        # Zero is not allowed: a chapter carrying chunks but claiming
        # zero bytes would lie about the download cost (slice 17).
        with self.assertRaises(ValueError):
            make_chapter(size_bytes=0).validate()

    def test_validate_rejects_bad_transcript_hash(self):
        for bad in ("abc", "A" * 64, 42, ""):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    make_chapter(transcript_hash=bad).validate()
        make_chapter(transcript_hash=HASH_A).validate()

    def test_from_dict_rejects_unknown_and_missing_fields(self):
        data = make_chapter().to_dict()
        with self.assertRaises(ValueError):
            Chapter.from_dict({**data, "extra": 1})
        for field_name in list(data):
            incomplete = {k: v for k, v in data.items() if k != field_name}
            with self.subTest(missing=field_name):
                with self.assertRaises(ValueError):
                    Chapter.from_dict(incomplete)

    def test_from_dict_rejects_wrong_types(self):
        data = make_chapter().to_dict()
        wrong = {
            "id": 1,
            "title": None,
            "start_seconds": "0",
            "duration_seconds": True,
            "chunk_hashes": HASH_A,
            "size_bytes": 1.0,
            "language": 5,
            "transcript_hash": 9,
        }
        for field_name, bad in wrong.items():
            with self.subTest(field=field_name):
                with self.assertRaises(ValueError):
                    Chapter.from_dict({**data, field_name: bad})
        with self.assertRaises(ValueError):
            Chapter.from_dict({**data, "chunk_hashes": [123]})
        with self.assertRaises(ValueError):
            Chapter.from_dict({**data, "size_bytes": True})

    def test_from_dict_rejects_non_dict(self):
        for bad in (None, [], "chapter", 3):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    Chapter.from_dict(bad)


class WorkManifestTests(unittest.TestCase):
    def test_valid_manifest_and_totals(self):
        manifest = make_manifest()
        manifest.validate()  # must not raise
        self.assertEqual(manifest.total_size_bytes, 14_400_000)
        self.assertEqual(manifest.total_duration_seconds, 900.5)

    def test_defaults(self):
        manifest = WorkManifest(
            title="T",
            author="A",
            language="pt-BR",
            license="public domain",
            chapters=[make_chapter()],
        )
        self.assertEqual(manifest.description, "")
        self.assertEqual(manifest.created_at, "")
        manifest.validate()

    def test_work_id_is_hash_of_canonical_manifest(self):
        manifest = make_manifest()
        self.assertTrue(is_hash(manifest.work_id))
        self.assertEqual(
            manifest.work_id,
            sha256_hex(canonical_json(manifest.to_dict())),
        )
        self.assertEqual(manifest.work_id, make_manifest().work_id)

    def test_tampering_changes_work_id(self):
        original = make_manifest().work_id
        tampered_title = make_manifest(title="Outro título")
        tampered_chunk = make_manifest()
        tampered_chunk.chapters[0].chunk_hashes[0] = HASH_C
        tampered_duration = make_manifest()
        tampered_duration.chapters[1].duration_seconds += 1
        tampered_license = make_manifest(license="all rights reserved")
        for tampered in (
            tampered_title,
            tampered_chunk,
            tampered_duration,
            tampered_license,
        ):
            self.assertNotEqual(tampered.work_id, original)

    def test_to_dict_from_dict_round_trip(self):
        manifest = make_manifest()
        data = manifest.to_dict()
        restored = WorkManifest.from_dict(copy.deepcopy(data))
        self.assertEqual(restored, manifest)
        self.assertEqual(restored.to_dict(), data)
        self.assertEqual(restored.work_id, manifest.work_id)
        # And through actual JSON bytes, as a node would receive it.
        via_json = WorkManifest.from_dict(
            json.loads(canonical_json(data).decode("utf-8"))
        )
        self.assertEqual(via_json.work_id, manifest.work_id)

    def test_chapter_by_id(self):
        manifest = make_manifest()
        self.assertEqual(manifest.chapter_by_id("cap-2").title, "Capítulo dois")
        self.assertIs(manifest.chapter_by_id("cap-1"), manifest.chapters[0])
        with self.assertRaises(ValueError):
            manifest.chapter_by_id("cap-99")

    def test_validate_rejects_empty_required_strings(self):
        for field_name in ("title", "author", "language", "license"):
            for bad in ("", "  ", None, 3):
                with self.subTest(field=field_name, bad=bad):
                    with self.assertRaises(ValueError):
                        make_manifest(**{field_name: bad}).validate()

    def test_validate_rejects_non_string_optional_fields(self):
        for field_name in ("description", "created_at"):
            with self.subTest(field=field_name):
                with self.assertRaises(ValueError):
                    make_manifest(**{field_name: None}).validate()

    def test_validate_requires_at_least_one_chapter(self):
        with self.assertRaises(ValueError):
            make_manifest(chapters=[]).validate()
        with self.assertRaises(ValueError):
            make_manifest(chapters=None).validate()
        with self.assertRaises(ValueError):
            make_manifest(chapters=["not a chapter"]).validate()

    def test_validate_rejects_duplicate_chapter_ids(self):
        manifest = make_manifest(
            chapters=[make_chapter(), make_chapter(start_seconds=600.5)]
        )
        with self.assertRaises(ValueError):
            manifest.validate()

    def test_validate_rejects_decreasing_starts(self):
        manifest = make_manifest(
            chapters=[
                make_chapter(start_seconds=100),
                make_chapter(id="cap-2", start_seconds=50),
            ]
        )
        with self.assertRaises(ValueError):
            manifest.validate()

    def test_validate_rejects_equal_starts_as_overlap(self):
        # Equal starts mean both chapters claim the same playing time;
        # overlapping chapters are refused (slice 17).
        manifest = make_manifest(
            chapters=[
                make_chapter(start_seconds=100),
                make_chapter(id="cap-2", start_seconds=100),
            ]
        )
        with self.assertRaises(ValueError):
            manifest.validate()

    def test_validate_checks_each_chapter(self):
        manifest = make_manifest(
            chapters=[make_chapter(chunk_hashes=["not-a-hash"])]
        )
        with self.assertRaises(ValueError):
            manifest.validate()

    def test_from_dict_rejects_unknown_and_missing_fields(self):
        data = make_manifest().to_dict()
        with self.assertRaises(ValueError):
            WorkManifest.from_dict({**data, "surprise": True})
        for field_name in list(data):
            incomplete = {k: v for k, v in data.items() if k != field_name}
            with self.subTest(missing=field_name):
                with self.assertRaises(ValueError):
                    WorkManifest.from_dict(incomplete)

    def test_from_dict_rejects_wrong_types(self):
        data = make_manifest().to_dict()
        wrong = {
            "title": 1,
            "author": None,
            "language": ["pt-BR"],
            "license": False,
            "chapters": "cap-1",
            "description": 4,
            "created_at": 2026,
        }
        for field_name, bad in wrong.items():
            with self.subTest(field=field_name):
                with self.assertRaises(ValueError):
                    WorkManifest.from_dict({**data, field_name: bad})

    def test_from_dict_rejects_bad_nested_chapter(self):
        data = make_manifest().to_dict()
        broken = copy.deepcopy(data)
        broken["chapters"][0]["duration_seconds"] = True
        with self.assertRaises(ValueError):
            WorkManifest.from_dict(broken)
        broken = copy.deepcopy(data)
        broken["chapters"][1]["unknown"] = 1
        with self.assertRaises(ValueError):
            WorkManifest.from_dict(broken)
        broken = copy.deepcopy(data)
        broken["chapters"] = []
        with self.assertRaises(ValueError):
            WorkManifest.from_dict(broken)

    def test_from_dict_rejects_non_dict(self):
        for bad in (None, [], "manifest", 3.5):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    WorkManifest.from_dict(bad)


if __name__ == "__main__":
    unittest.main()
