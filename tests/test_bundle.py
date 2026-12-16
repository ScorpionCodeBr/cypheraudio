"""Tests for cypheraudio.bundle (device-to-device bundles)."""

import hashlib
import json
import os
import tempfile
import unicodedata
import unittest
import warnings
import zipfile
from pathlib import Path

from cypheraudio.bundle import bundle_info, export_bundle, import_bundle
from cypheraudio.catalog import CatalogEntry, SignedCatalog
from cypheraudio.signing import generate_keypair


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


CHUNK_A = b"first audio chunk bytes" * 10
CHUNK_B = b"second audio chunk bytes" * 10
HASH_A = sha(CHUNK_A)
HASH_B = sha(CHUNK_B)
TRANSCRIPT = "WEBVTT\n\n00:00.000 --> 00:02.000\nHello listener.\n"


def make_manifest():
    return {
        "title": "Demo Work",
        "author": "Demo Author",
        "language": "pt-BR",
        "license": "public domain",
        "description": "",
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
                "transcript_hash": sha(TRANSCRIPT.encode("utf-8")),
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


def make_bundle_dict(**overrides):
    bundle = {
        "format": "cypheraudio-bundle/1",
        "created_at": "2026-01-01T00:00:00Z",
        "manifest": make_manifest(),
        "catalog": None,
        "chunk_hashes": [HASH_A, HASH_B],
    }
    bundle.update(overrides)
    return bundle


def _normalize(obj):
    """Declared canonical-identity spec, implemented independently of
    production code: recursive NFC normalization of strings and dict
    keys, integral floats collapse to ints (so 0.0 == 0 and -0.0 == 0)."""
    if isinstance(obj, dict):
        return {
            unicodedata.normalize("NFC", key): _normalize(value)
            for key, value in obj.items()
        }
    if isinstance(obj, (list, tuple)):
        return [_normalize(item) for item in obj]
    if isinstance(obj, str):
        return unicodedata.normalize("NFC", obj)
    if isinstance(obj, float) and obj.is_integer():
        return int(obj)
    return obj


def canonical(obj) -> bytes:
    return json.dumps(
        _normalize(obj), sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def make_signed_catalog(manifest=None):
    """An honestly signed catalog describing exactly *manifest*."""
    manifest = manifest or make_manifest()
    private_hex, public_hex = generate_keypair(bytes(range(32)))
    work_id = sha(canonical(manifest))
    catalog = SignedCatalog(
        curator_name="Curator Example",
        public_key=public_hex,
        entries=[
            CatalogEntry(
                work_id=work_id,
                title=manifest["title"],
                author=manifest["author"],
                language=manifest["language"],
                license=manifest["license"],
                total_size_bytes=sum(
                    chapter["size_bytes"] for chapter in manifest["chapters"]
                ),
                chapter_count=len(manifest["chapters"]),
                manifest_hash=work_id,
            )
        ],
        collections=[],
        issued_at="2026-01-01T00:00:00Z",
    )
    catalog.sign(private_hex)
    return catalog.to_dict()


class BundleTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.path = self.dir / "work.vox.zip"

    def export_default(self, **kwargs):
        self.catalog = make_signed_catalog()
        kwargs.setdefault("catalog_dict", self.catalog)
        kwargs.setdefault("transcripts", {"chapter-1": TRANSCRIPT})
        return export_bundle(
            self.path,
            make_manifest(),
            {HASH_A: CHUNK_A, HASH_B: CHUNK_B},
            **kwargs,
        )

    def write_raw(self, entries):
        """Write a zip from a list of (name, bytes) entries verbatim."""
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            with zipfile.ZipFile(self.path, "w") as archive:
                for name, data in entries:
                    archive.writestr(name, data)
        return self.path

    def valid_entries(self, bundle=None):
        if bundle is None:
            bundle = make_bundle_dict()
        return [
            ("bundle.json", json.dumps(bundle).encode("utf-8")),
            (f"chunks/{HASH_A}", CHUNK_A),
            (f"chunks/{HASH_B}", CHUNK_B),
        ]


class TestRoundTrip(BundleTestCase):
    def test_round_trip(self):
        summary = self.export_default()
        self.assertEqual(summary["path"], str(self.path))
        self.assertEqual(summary["chunks"], 2)
        self.assertEqual(summary["bytes"], os.path.getsize(self.path))
        self.assertGreater(summary["bytes"], 0)

        result = import_bundle(self.path)
        self.assertEqual(result["manifest"], make_manifest())
        self.assertEqual(result["catalog"], self.catalog)
        self.assertEqual(
            result["chunks"], {HASH_A: CHUNK_A, HASH_B: CHUNK_B}
        )
        self.assertEqual(result["transcripts"], {"chapter-1": TRANSCRIPT})
        self.assertEqual(result["summary"], summary)

    def test_round_trip_without_catalog_or_transcripts(self):
        export_bundle(
            self.path,
            make_manifest(),
            {HASH_A: CHUNK_A, HASH_B: CHUNK_B},
        )
        result = import_bundle(self.path)
        self.assertIsNone(result["catalog"])
        self.assertEqual(result["transcripts"], {})

    def test_bundle_json_shape(self):
        self.export_default()
        with zipfile.ZipFile(self.path) as archive:
            names = archive.namelist()
            bundle = json.loads(archive.read("bundle.json"))
        self.assertEqual(bundle["format"], "cypheraudio-bundle/1")
        self.assertTrue(bundle["created_at"])
        self.assertEqual(bundle["manifest"], make_manifest())
        self.assertEqual(bundle["catalog"], self.catalog)
        self.assertEqual(sorted(bundle["chunk_hashes"]), sorted([HASH_A, HASH_B]))
        self.assertIn(f"chunks/{HASH_A}", names)
        self.assertIn("transcript/chapter-1.vtt", names)

    def test_bundle_info(self):
        summary = self.export_default()
        self.assertEqual(bundle_info(self.path), summary)

    def test_bundle_info_does_not_verify_chunk_bytes(self):
        # Structure and sizes only: a tampered chunk still passes
        # bundle_info but must fail the full import.
        entries = self.valid_entries()
        entries[1] = (f"chunks/{HASH_A}", b"X" + CHUNK_A[1:])
        self.write_raw(entries)
        self.assertEqual(bundle_info(self.path)["chunks"], 2)
        with self.assertRaises(ValueError):
            import_bundle(self.path)


class TestExportRejection(BundleTestCase):
    def test_chunk_hash_mismatch_rejected_before_writing(self):
        with self.assertRaises(ValueError):
            export_bundle(
                self.path,
                make_manifest(),
                {HASH_A: b"tampered", HASH_B: CHUNK_B},
            )
        self.assertFalse(self.path.exists())

    def test_manifest_chunk_missing_from_chunks_rejected(self):
        with self.assertRaises(ValueError):
            export_bundle(
                self.path, make_manifest(), {HASH_A: CHUNK_A}
            )
        self.assertFalse(self.path.exists())

    def test_unsafe_transcript_id_rejected(self):
        with self.assertRaises(ValueError):
            self.export_default(transcripts={"../evil": TRANSCRIPT})
        self.assertFalse(self.path.exists())


class TestImportRejection(BundleTestCase):
    def test_tampered_chunk_byte_rejected(self):
        entries = self.valid_entries()
        tampered = bytearray(CHUNK_B)
        tampered[0] ^= 0xFF
        entries[2] = (f"chunks/{HASH_B}", bytes(tampered))
        self.write_raw(entries)
        with self.assertRaises(ValueError):
            import_bundle(self.path)

    def test_traversal_entry_rejected(self):
        entries = self.valid_entries()
        entries.append(("../evil.txt", b"evil"))
        self.write_raw(entries)
        with self.assertRaises(ValueError):
            import_bundle(self.path)
        with self.assertRaises(ValueError):
            bundle_info(self.path)

    def test_absolute_entry_rejected(self):
        entries = self.valid_entries()
        entries.append(("/tmp/evil.txt", b"evil"))
        self.write_raw(entries)
        with self.assertRaises(ValueError):
            import_bundle(self.path)

    def test_extra_entry_rejected(self):
        entries = self.valid_entries()
        entries.append(("notes.txt", b"hello"))
        self.write_raw(entries)
        with self.assertRaises(ValueError):
            import_bundle(self.path)

    def test_extra_unlisted_chunk_rejected(self):
        extra = b"unlisted chunk"
        entries = self.valid_entries()
        entries.append((f"chunks/{sha(extra)}", extra))
        self.write_raw(entries)
        with self.assertRaises(ValueError):
            import_bundle(self.path)

    def test_missing_chunk_rejected(self):
        entries = self.valid_entries()[:2]  # bundle.json + chunk A only
        self.write_raw(entries)
        with self.assertRaises(ValueError):
            import_bundle(self.path)

    def test_duplicate_entry_rejected(self):
        entries = self.valid_entries()
        entries.append((f"chunks/{HASH_A}", CHUNK_A))
        self.write_raw(entries)
        with self.assertRaises(ValueError):
            import_bundle(self.path)

    def test_oversized_declared_rejected(self):
        self.export_default()
        with self.assertRaises(ValueError):
            import_bundle(self.path, max_total_bytes=10)
        with self.assertRaises(ValueError):
            bundle_info(self.path, max_total_bytes=10)

    def test_malformed_json_rejected(self):
        entries = self.valid_entries()
        entries[0] = ("bundle.json", b"{not json")
        self.write_raw(entries)
        with self.assertRaises(ValueError):
            import_bundle(self.path)

    def test_wrong_format_rejected(self):
        bundle = make_bundle_dict(format="something-else/9")
        self.write_raw(self.valid_entries(bundle))
        with self.assertRaises(ValueError):
            import_bundle(self.path)

    def test_missing_bundle_json_rejected(self):
        self.write_raw([(f"chunks/{HASH_A}", CHUNK_A)])
        with self.assertRaises(ValueError):
            import_bundle(self.path)

    def test_not_a_zip_rejected(self):
        self.path.write_bytes(b"this is not a zip file at all")
        with self.assertRaises(ValueError):
            import_bundle(self.path)

    def test_manifest_chunk_not_carried_rejected(self):
        # bundle.json list and entries agree, but the manifest needs
        # a chunk the bundle does not carry.
        bundle = make_bundle_dict(chunk_hashes=[HASH_A])
        entries = [
            ("bundle.json", json.dumps(bundle).encode("utf-8")),
            (f"chunks/{HASH_A}", CHUNK_A),
        ]
        self.write_raw(entries)
        with self.assertRaises(ValueError):
            import_bundle(self.path)


if __name__ == "__main__":
    unittest.main()
