"""Adversarial pass: device-to-device bundles (cypheraudio/bundle.py).

A bundle arrives from a stranger's device: every byte is untrusted until
verified. These tests assert SECURE behaviour only -- a bundle that is
traversing, forged, lying about sizes, carrying an unsigned/tampered
catalog, an unbound transcript, non-regular zip entries, or resource
bombs must be refused with ``ValueError`` by ``import_bundle`` itself
(the acceptance boundary named in docs/security.md), not merely by one
caller downstream. Nothing may be written on a refused import/export.

Failing tests here are findings, not bugs in the tests: do not weaken
an assertion to make a hostile bundle pass.
"""

import copy
import hashlib
import json
import stat
import struct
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


CHUNK_A = b"first audio chunk bytes" * 10
CHUNK_B = b"second audio chunk bytes" * 10
HASH_A = sha(CHUNK_A)
HASH_B = sha(CHUNK_B)
TRANSCRIPT = "WEBVTT\n\n00:00.000 --> 00:02.000\nHello listener.\n"
FORGED_TRANSCRIPT = "WEBVTT\n\n00:00.000 --> 00:02.000\nForged words.\n"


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
                "chunk_hashes": [HASH_B],
                "size_bytes": len(CHUNK_B),
                "language": "pt-BR",
                "transcript_hash": None,
            },
        ],
    }


def work_id(manifest) -> str:
    return sha(canonical(manifest))


def make_signed_catalog(manifest=None, **entry_overrides):
    """An honestly signed catalog describing exactly *manifest*."""
    manifest = manifest or make_manifest()
    private_hex, public_hex = generate_keypair(bytes(range(32)))
    entry = {
        "work_id": work_id(manifest),
        "title": manifest["title"],
        "author": manifest["author"],
        "language": "pt-BR",
        "license": "public domain",
        "total_size_bytes": len(CHUNK_A) + len(CHUNK_B),
        "chapter_count": 2,
        "manifest_hash": work_id(manifest),
    }
    entry.update(entry_overrides)
    catalog = SignedCatalog(
        curator_name="Curator Example",
        public_key=public_hex,
        entries=[CatalogEntry(**entry)],
        collections=[],
        issued_at="2026-01-01T00:00:00Z",
    )
    catalog.sign(private_hex)
    return catalog.to_dict()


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


class AdvBundleTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.path = self.dir / "work.vox.zip"

    def write_raw(self, entries, compression=zipfile.ZIP_DEFLATED):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            with zipfile.ZipFile(self.path, "w", compression=compression) as z:
                for name, data in entries:
                    z.writestr(name, data)
        return self.path

    def valid_entries(self, bundle=None, extra=()):
        if bundle is None:
            bundle = make_bundle_dict()
        return [
            ("bundle.json", json.dumps(bundle).encode("utf-8")),
            (f"chunks/{HASH_A}", CHUNK_A),
            (f"chunks/{HASH_B}", CHUNK_B),
            *extra,
        ]

    def assert_refused(self, entries=None, **kwargs):
        if entries is not None:
            self.write_raw(entries)
        before = sorted(p.name for p in self.dir.iterdir())
        with self.assertRaises(ValueError):
            import_bundle(self.path, **kwargs)
        # A refused import extracts/writes nothing, ever.
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), before)


class TestBaselineStillWorks(AdvBundleTestCase):
    def test_honest_bundle_with_signed_catalog_and_transcript(self):
        entries = self.valid_entries(
            make_bundle_dict(catalog=make_signed_catalog()),
            extra=[("transcript/chapter-1.vtt", TRANSCRIPT.encode())],
        )
        self.write_raw(entries)
        result = import_bundle(self.path)
        self.assertEqual(result["chunks"], {HASH_A: CHUNK_A, HASH_B: CHUNK_B})
        self.assertEqual(result["transcripts"], {"chapter-1": TRANSCRIPT})


class TestEntryNames(AdvBundleTestCase):
    def test_traversal_and_absolute_names_refused(self):
        for name in (
            "../evil.txt",
            "chunks/../../evil.txt",
            "transcript/../../evil.vtt",
            "/etc/passwd",
            "//evil.txt",
            "C:/evil.txt",
            "c:evil.txt",
            "chunks\\..\\evil.txt",
            "..\\evil.txt",
            "./bundle.json",
            "chunks/./" + HASH_A,
            "chunks//" + HASH_A,
            "bundle.json/",
            f"chunks/{HASH_A}/",
            "chunks/",
            "transcript/",
            "",
        ):
            with self.subTest(name=name):
                self.assert_refused(self.valid_entries(extra=[(name, b"x")]))

    def test_lookalike_names_refused(self):
        for name in (
            "BUNDLE.JSON",
            "bundle.json ",
            " bundle.json",
            "bundle.json.bak",
            f"chunks/{HASH_A.upper()}",
            f"chunks/{HASH_A}.mp3",
            f"chunk/{HASH_A}",
            "transcript/chapter-1.VTT",
            "transcript/chapter-1.vtt.bak",
            "transcript/.vtt",
            "transcript/..vtt",
            "transcript/...vtt",
            "transcript/chapter-1",
            "notes.txt",
            "evil.py",
            "__MACOSX/bundle.json",
        ):
            with self.subTest(name=name):
                self.assert_refused(self.valid_entries(extra=[(name, b"x")]))

    def test_nul_byte_in_entry_name_refused(self):
        self.write_raw(self.valid_entries())
        raw = bytearray(self.path.read_bytes())
        at = raw.find(b"chunks/")
        self.assertGreater(at, 0)
        raw[at + 7] = 0  # NUL inside the chunk entry name, both headers
        second = raw.find(b"chunks/", at + 1)
        if second > 0:
            raw[second + 7] = 0
        self.path.write_bytes(bytes(raw))
        with self.assertRaises(ValueError):
            import_bundle(self.path)

    def test_duplicate_entries_refused_even_if_second_is_forged(self):
        # Classic overwrite attack: a naive extractor keeps the last
        # copy; the importer must refuse the bundle outright.
        forged = make_bundle_dict()
        forged["manifest"] = make_manifest()
        forged["manifest"]["title"] = "Forged Title"
        cases = [
            [("bundle.json", json.dumps(forged).encode())],
            [(f"chunks/{HASH_A}", b"evil replacement bytes")],
            [("transcript/chapter-1.vtt", FORGED_TRANSCRIPT.encode())],
        ]
        for extra in cases:
            with self.subTest(extra=extra[0][0]):
                entries = self.valid_entries(
                    extra=[("transcript/chapter-1.vtt", TRANSCRIPT.encode())]
                )
                self.assert_refused(entries + extra)

    def test_normalization_duplicate_transcripts_refused(self):
        # NFC and NFD spellings of one chapter id collide on common
        # filesystems: two transcripts for one chapter, one forged.
        nfc = unicodedata.normalize("NFC", "café-1")
        nfd = unicodedata.normalize("NFD", "café-1")
        self.assertNotEqual(nfc, nfd)
        manifest = make_manifest()
        manifest["chapters"][0]["id"] = nfc
        entries = self.valid_entries(
            make_bundle_dict(manifest=manifest),
            extra=[
                (f"transcript/{nfc}.vtt", TRANSCRIPT.encode()),
                (f"transcript/{nfd}.vtt", FORGED_TRANSCRIPT.encode()),
            ],
        )
        self.assert_refused(entries)

    def test_case_variant_duplicate_transcripts_refused(self):
        entries = self.valid_entries(
            extra=[
                ("transcript/chapter-1.vtt", TRANSCRIPT.encode()),
                ("transcript/Chapter-1.vtt", FORGED_TRANSCRIPT.encode()),
            ]
        )
        self.assert_refused(entries)


class TestNonRegularEntries(AdvBundleTestCase):
    def typed_entry(self, name, data, mode):
        info = zipfile.ZipInfo(name)
        info.create_system = 3  # unix
        info.external_attr = mode << 16
        return (info, data)

    def test_symlink_chunk_refused(self):
        entries = [
            ("bundle.json", json.dumps(make_bundle_dict()).encode()),
            self.typed_entry(f"chunks/{HASH_A}", CHUNK_A, stat.S_IFLNK | 0o777),
            (f"chunks/{HASH_B}", CHUNK_B),
        ]
        self.assert_refused(entries)

    def test_symlink_transcript_refused(self):
        entries = self.valid_entries(
            extra=[
                self.typed_entry(
                    "transcript/chapter-1.vtt",
                    b"/etc/passwd",
                    stat.S_IFLNK | 0o777,
                )
            ]
        )
        self.assert_refused(entries)

    def test_fifo_and_device_entries_refused(self):
        for mode in (
            stat.S_IFIFO | 0o644,
            stat.S_IFCHR | 0o644,
            stat.S_IFBLK | 0o644,
            stat.S_IFSOCK | 0o644,
        ):
            with self.subTest(mode=oct(mode)):
                entries = [
                    ("bundle.json", json.dumps(make_bundle_dict()).encode()),
                    self.typed_entry(f"chunks/{HASH_A}", CHUNK_A, mode),
                    (f"chunks/{HASH_B}", CHUNK_B),
                ]
                self.assert_refused(entries)

    def test_bundle_info_also_refuses_symlink(self):
        entries = [
            ("bundle.json", json.dumps(make_bundle_dict()).encode()),
            self.typed_entry(f"chunks/{HASH_A}", CHUNK_A, stat.S_IFLNK | 0o777),
            (f"chunks/{HASH_B}", CHUNK_B),
        ]
        self.write_raw(entries)
        with self.assertRaises(ValueError):
            bundle_info(self.path)


class TestChunkVerification(AdvBundleTestCase):
    def test_swapped_chunk_contents_refused(self):
        entries = [
            ("bundle.json", json.dumps(make_bundle_dict()).encode()),
            (f"chunks/{HASH_A}", CHUNK_B),
            (f"chunks/{HASH_B}", CHUNK_A),
        ]
        self.assert_refused(entries)

    def test_single_bit_flip_refused_and_nothing_partial(self):
        tampered = bytearray(CHUNK_B)
        tampered[-1] ^= 0x01
        entries = self.valid_entries()
        entries[2] = (f"chunks/{HASH_B}", bytes(tampered))
        self.assert_refused(entries)

    def test_extra_chunk_not_in_manifest_refused(self):
        # Smuggled audio: hash-valid, listed in bundle.json, but no
        # chapter of the manifest references it. It must not be
        # accepted (and later stored/served) as part of this work.
        smuggled = b"smuggled audio bytes" * 10
        bundle = make_bundle_dict(chunk_hashes=[HASH_A, HASH_B, sha(smuggled)])
        entries = self.valid_entries(
            bundle, extra=[(f"chunks/{sha(smuggled)}", smuggled)]
        )
        self.assert_refused(entries)

    def test_listed_but_missing_and_present_but_unlisted_refused(self):
        ghost = sha(b"ghost chunk")
        self.assert_refused(
            self.valid_entries(make_bundle_dict(chunk_hashes=[HASH_A, HASH_B, ghost]))
        )
        entries = self.valid_entries(make_bundle_dict(chunk_hashes=[HASH_A]))
        self.assert_refused(entries)

    def test_duplicate_listed_hash_refused(self):
        bundle = make_bundle_dict(chunk_hashes=[HASH_A, HASH_B, HASH_A])
        self.assert_refused(self.valid_entries(bundle))


class TestManifestBinding(AdvBundleTestCase):
    """The manifest inside the bundle must itself be validated and
    must agree with the bytes carried (round-2 CLI checks must hold at
    the bundle boundary too, for every caller)."""

    def refused_manifest(self, mutate):
        manifest = make_manifest()
        mutate(manifest)
        self.assert_refused(self.valid_entries(make_bundle_dict(manifest=manifest)))

    def test_lying_chapter_size_refused_both_ways(self):
        self.refused_manifest(lambda m: m["chapters"][0].update(size_bytes=1))
        self.refused_manifest(
            lambda m: m["chapters"][0].update(size_bytes=10**9)
        )
        self.refused_manifest(
            lambda m: m["chapters"][0].update(size_bytes=10**100)
        )

    def test_invalid_manifest_fields_refused(self):
        mutations = {
            "missing license": lambda m: m.pop("license"),
            "empty license": lambda m: m.update(license=""),
            "empty title": lambda m: m.update(title="  "),
            "missing author": lambda m: m.pop("author"),
            "unknown field": lambda m: m.update(admin=True),
            "no chapters": lambda m: m.update(chapters=[]),
            "duplicate chapter id": lambda m: m["chapters"][1].update(
                id="chapter-1"
            ),
            "chapter id traversal": lambda m: m["chapters"][0].update(
                id="../../evil"
            ),
            "negative duration": lambda m: m["chapters"][0].update(
                duration_seconds=-5
            ),
            "negative start": lambda m: m["chapters"][0].update(
                start_seconds=-1
            ),
            "bool size": lambda m: m["chapters"][0].update(size_bytes=True),
            "float size": lambda m: m["chapters"][0].update(size_bytes=1.5),
            "bad transcript hash": lambda m: m["chapters"][0].update(
                transcript_hash="not-a-hash"
            ),
            "chapters out of order": lambda m: m["chapters"][1].update(
                start_seconds=0.0
            ) or m["chapters"][0].update(start_seconds=99.0),
        }
        for label, mutate in mutations.items():
            with self.subTest(mutation=label):
                self.refused_manifest(mutate)

    def test_non_finite_numbers_in_manifest_refused(self):
        # json.loads accepts NaN/Infinity by default; a manifest
        # carrying them is not valid JSON data for hashing/signing.
        for token in (b"NaN", b"Infinity", b"-Infinity"):
            with self.subTest(token=token):
                raw = json.dumps(make_bundle_dict()).encode()
                raw = raw.replace(b'"duration_seconds": 10.0', b'"duration_seconds": ' + token, 1)
                self.assertIn(token, raw)
                entries = [
                    ("bundle.json", raw),
                    (f"chunks/{HASH_A}", CHUNK_A),
                    (f"chunks/{HASH_B}", CHUNK_B),
                ]
                self.assert_refused(entries)

    def test_chapter_repeating_one_chunk_100k_times_refused(self):
        # Manifest amplification: a tiny bundle claiming a chapter of
        # 100k repeats of one chunk (size accounting "matches").
        def mutate(m):
            m["chapters"][0]["chunk_hashes"] = [HASH_A] * 100_000
            m["chapters"][0]["size_bytes"] = len(CHUNK_A) * 100_000

        self.refused_manifest(mutate)


class TestTranscriptBinding(AdvBundleTestCase):
    def test_forged_transcript_hash_mismatch_refused(self):
        entries = self.valid_entries(
            extra=[("transcript/chapter-1.vtt", FORGED_TRANSCRIPT.encode())]
        )
        self.assert_refused(entries)

    def test_transcript_for_unknown_chapter_refused(self):
        entries = self.valid_entries(
            extra=[("transcript/ghost.vtt", TRANSCRIPT.encode())]
        )
        self.assert_refused(entries)

    def test_unbound_transcript_when_manifest_hash_is_null_refused(self):
        # chapter-2 declares transcript_hash=null: any transcript
        # claiming to be chapter-2's words is unbound and forged-able.
        entries = self.valid_entries(
            extra=[("transcript/chapter-2.vtt", FORGED_TRANSCRIPT.encode())]
        )
        self.assert_refused(entries)

    def test_non_utf8_transcript_refused(self):
        entries = self.valid_entries(
            extra=[("transcript/chapter-1.vtt", b"\xff\xfe\x00bad")]
        )
        self.assert_refused(entries)


class TestCatalogBinding(AdvBundleTestCase):
    def test_unsigned_catalog_refused(self):
        for catalog in (
            {"entries": []},
            {"admin": True},
            {**make_signed_catalog(), "signature": ""},
        ):
            with self.subTest(catalog=str(catalog)[:40]):
                self.assert_refused(
                    self.valid_entries(make_bundle_dict(catalog=catalog))
                )

    def test_forged_signature_catalog_refused(self):
        catalog = make_signed_catalog()
        catalog["signature"] = "00" * 64
        self.assert_refused(self.valid_entries(make_bundle_dict(catalog=catalog)))

    def test_catalog_tampered_after_signing_refused(self):
        catalog = make_signed_catalog()
        catalog["entries"][0]["title"] = "Forged Title"
        catalog["curator_name"] = "Impostor"
        self.assert_refused(self.valid_entries(make_bundle_dict(catalog=catalog)))

    def test_catalog_signed_for_a_different_work_refused(self):
        # A real signature, but for another work: it must not bless
        # (or be stored as the catalog of) this bundle.
        catalog = make_signed_catalog(
            work_id="a" * 64, manifest_hash="a" * 64, title="Other Work"
        )
        self.assert_refused(self.valid_entries(make_bundle_dict(catalog=catalog)))

    def test_catalog_entry_disagreeing_with_manifest_refused(self):
        for overrides in (
            {"total_size_bytes": 1},
            {"chapter_count": 99},
            {"title": "Not The Bundled Title"},
            {"license": "all rights reserved"},
        ):
            with self.subTest(overrides=overrides):
                catalog = make_signed_catalog(**overrides)
                self.assert_refused(
                    self.valid_entries(make_bundle_dict(catalog=catalog))
                )


class TestJsonAttacks(AdvBundleTestCase):
    def test_duplicate_json_keys_refused(self):
        # Last-key-wins parsing is a differential-parsing hazard: the
        # first chunk_hashes says "empty", the second lists chunks.
        raw = (
            b'{"format":"cypheraudio-bundle/1","created_at":"x","manifest":'
            + json.dumps(make_manifest()).encode()
            + b',"catalog":null,"chunk_hashes":[],"chunk_hashes":["'
            + HASH_A.encode()
            + b'","'
            + HASH_B.encode()
            + b'"]}'
        )
        entries = [
            ("bundle.json", raw),
            (f"chunks/{HASH_A}", CHUNK_A),
            (f"chunks/{HASH_B}", CHUNK_B),
        ]
        self.assert_refused(entries)

    def test_duplicate_keys_inside_manifest_refused(self):
        manifest_raw = json.dumps(make_manifest()).encode()
        manifest_raw = manifest_raw.replace(
            b'"title": "Demo Work"',
            b'"title": "Demo Work", "title": "Forged Title"',
            1,
        )
        raw = (
            b'{"format":"cypheraudio-bundle/1","created_at":"x","manifest":'
            + manifest_raw
            + b',"catalog":null,"chunk_hashes":["'
            + HASH_A.encode()
            + b'","'
            + HASH_B.encode()
            + b'"]}'
        )
        entries = [
            ("bundle.json", raw),
            (f"chunks/{HASH_A}", CHUNK_A),
            (f"chunks/{HASH_B}", CHUNK_B),
        ]
        self.assert_refused(entries)

    def test_deeply_nested_json_refused_with_value_error(self):
        # Must be a plain refusal, not RecursionError/crash on a
        # cheap phone (spec: invalid input raises ValueError).
        depth = 20_000
        raw = (
            '{"format":"cypheraudio-bundle/1","created_at":"x","manifest":'
            + json.dumps(make_manifest())
            + ',"catalog":{"x":'
            + "[" * depth
            + "]" * depth
            + '},"chunk_hashes":["'
            + HASH_A
            + '","'
            + HASH_B
            + '"]}'
        ).encode()
        entries = [
            ("bundle.json", raw),
            (f"chunks/{HASH_A}", CHUNK_A),
            (f"chunks/{HASH_B}", CHUNK_B),
        ]
        self.assert_refused(entries)

    def test_bundle_json_wrong_types_refused(self):
        for bundle in (
            make_bundle_dict(chunk_hashes="not-a-list"),
            make_bundle_dict(chunk_hashes=[HASH_A, 42]),
            make_bundle_dict(manifest=["not", "a", "dict"]),
            make_bundle_dict(catalog="signed, trust me"),
            make_bundle_dict(created_at=12345),
            make_bundle_dict(format=None),
        ):
            with self.subTest(bundle=str(bundle)[:50]):
                self.assert_refused(self.valid_entries(bundle))


class TestZipBombsAndCounts(AdvBundleTestCase):
    def test_declared_total_over_cap_refused_from_headers(self):
        zeros = b"\x00" * (2 * 1024 * 1024)
        manifest = make_manifest()
        manifest["chapters"] = [
            {
                "id": "chapter-1",
                "title": "One",
                "start_seconds": 0.0,
                "duration_seconds": 10.0,
                "chunk_hashes": [sha(zeros)],
                "size_bytes": len(zeros),
                "language": "pt-BR",
                "transcript_hash": None,
            }
        ]
        bundle = make_bundle_dict(manifest=manifest, chunk_hashes=[sha(zeros)])
        self.write_raw(
            [("bundle.json", json.dumps(bundle).encode()), (f"chunks/{sha(zeros)}", zeros)]
        )
        self.assertLess(self.path.stat().st_size, 64 * 1024)  # really a bomb shape
        with self.assertRaises(ValueError):
            import_bundle(self.path, max_total_bytes=100_000)

    def test_extreme_ratio_transcript_refused_under_default_cap(self):
        # ~8 MiB of transcript text in a few-KiB zip: no plausible
        # WebVTT, and a memory/CPU bomb for a cheap phone even though
        # it fits the 512 MB total cap.
        entries = self.valid_entries(
            extra=[("transcript/chapter-1.vtt", b"0" * (8 * 1024 * 1024))]
        )
        self.write_raw(entries)
        self.assertLess(self.path.stat().st_size, 200 * 1024)
        with self.assertRaises(ValueError):
            import_bundle(self.path)

    def test_huge_entry_count_refused(self):
        # Thousands of entries (each individually plausible) must hit
        # an entry-count bound before a cheap phone parses them all.
        chapters = []
        extra = []
        for i in range(3000):
            chapters.append(
                {
                    "id": f"chapter-{i}",
                    "title": f"Chapter {i}",
                    "start_seconds": float(i * 10),
                    "duration_seconds": 10.0,
                    "chunk_hashes": [HASH_A],
                    "size_bytes": len(CHUNK_A),
                    "language": "pt-BR",
                    "transcript_hash": sha(TRANSCRIPT.encode()),
                }
            )
            extra.append((f"transcript/chapter-{i}.vtt", TRANSCRIPT.encode()))
        manifest = make_manifest()
        manifest["chapters"] = chapters
        bundle = make_bundle_dict(manifest=manifest, chunk_hashes=[HASH_A])
        entries = [
            ("bundle.json", json.dumps(bundle).encode()),
            (f"chunks/{HASH_A}", CHUNK_A),
            *extra,
        ]
        self.assert_refused(entries)

    def test_many_ghost_transcripts_refused(self):
        entries = self.valid_entries(
            extra=[
                (f"transcript/ghost-{i}.vtt", b"WEBVTT x") for i in range(500)
            ]
        )
        self.assert_refused(entries)

    def test_lying_declared_size_refused(self):
        # Patch the chunk entry's declared uncompressed size (local +
        # central headers) far below its real decompressed size.
        self.write_raw(self.valid_entries())
        raw = bytearray(self.path.read_bytes())
        patched = 0
        for sig, offset in ((b"PK\x03\x04", 22), (b"PK\x01\x02", 24)):
            at = 0
            seen = 0
            while True:
                at = raw.find(sig, at)
                if at < 0:
                    break
                seen += 1
                if seen > 1:  # keep bundle.json honest, lie about chunks
                    struct.pack_into("<I", raw, at + offset, 10)
                    patched += 1
                at += 4
        self.assertGreater(patched, 0)
        self.path.write_bytes(bytes(raw))
        with self.assertRaises(ValueError):
            import_bundle(self.path)

    def test_bad_crc_refused(self):
        self.write_raw(self.valid_entries())
        raw = bytearray(self.path.read_bytes())
        for sig, offset in ((b"PK\x03\x04", 14), (b"PK\x01\x02", 16)):
            at = 0
            while True:
                at = raw.find(sig, at)
                if at < 0:
                    break
                struct.pack_into("<I", raw, at + offset, 0xDEADBEEF)
                at += 4
        self.path.write_bytes(bytes(raw))
        with self.assertRaises(ValueError):
            import_bundle(self.path)

    def test_appended_or_prepended_junk_refused(self):
        # Polyglot bundles: bytes outside the zip structure are a
        # smuggling channel and must not ride along silently.
        self.write_raw(self.valid_entries())
        honest = self.path.read_bytes()
        self.path.write_bytes(honest + b"JUNK" * 100)
        with self.assertRaises(ValueError):
            import_bundle(self.path)
        self.path.write_bytes(b"X" * 500 + honest)
        with self.assertRaises(ValueError):
            import_bundle(self.path)

    def test_exotic_compression_refused(self):
        # Only stored/deflate are part of the bundle format; LZMA /
        # bzip2 entries widen the decompressor attack surface.
        for method in (zipfile.ZIP_LZMA, zipfile.ZIP_BZIP2):
            with self.subTest(method=method):
                self.write_raw(self.valid_entries(), compression=method)
                with self.assertRaises(ValueError):
                    import_bundle(self.path)

    def test_truncated_and_empty_and_non_zip_refused(self):
        self.write_raw(self.valid_entries())
        raw = self.path.read_bytes()
        for blob in (raw[: len(raw) // 2], b"", b"not a zip at all" * 10):
            self.path.write_bytes(blob)
            with self.assertRaises(ValueError):
                import_bundle(self.path)


class TestExportSide(AdvBundleTestCase):
    """Export must not mint bundles its own importer would refuse."""

    def test_export_forged_or_unsigned_catalog_refused_no_file(self):
        for catalog in ({"entries": []}, {**make_signed_catalog(), "signature": "00" * 64}):
            with self.subTest(catalog=str(catalog)[:40]):
                with self.assertRaises(ValueError):
                    export_bundle(
                        self.path,
                        make_manifest(),
                        {HASH_A: CHUNK_A, HASH_B: CHUNK_B},
                        catalog_dict=catalog,
                    )
                self.assertFalse(self.path.exists())

    def test_export_lying_manifest_refused_no_file(self):
        manifest = make_manifest()
        manifest["chapters"][0]["size_bytes"] = 1
        with self.assertRaises(ValueError):
            export_bundle(
                self.path, manifest, {HASH_A: CHUNK_A, HASH_B: CHUNK_B}
            )
        self.assertFalse(self.path.exists())

    def test_export_forged_transcript_refused_no_file(self):
        with self.assertRaises(ValueError):
            export_bundle(
                self.path,
                make_manifest(),
                {HASH_A: CHUNK_A, HASH_B: CHUNK_B},
                transcripts={"chapter-1": FORGED_TRANSCRIPT},
            )
        self.assertFalse(self.path.exists())

    def test_export_unknown_or_unbound_transcript_refused(self):
        for transcripts in (
            {"ghost": TRANSCRIPT},
            {"chapter-2": FORGED_TRANSCRIPT},
        ):
            with self.subTest(transcripts=list(transcripts)):
                with self.assertRaises(ValueError):
                    export_bundle(
                        self.path,
                        make_manifest(),
                        {HASH_A: CHUNK_A, HASH_B: CHUNK_B},
                        transcripts=transcripts,
                    )
                self.assertFalse(self.path.exists())

    def test_export_extra_smuggled_chunk_refused(self):
        smuggled = b"smuggled audio bytes" * 10
        with self.assertRaises(ValueError):
            export_bundle(
                self.path,
                make_manifest(),
                {HASH_A: CHUNK_A, HASH_B: CHUNK_B, sha(smuggled): smuggled},
            )
        self.assertFalse(self.path.exists())

    def test_failed_export_preserves_existing_destination(self):
        self.path.write_bytes(b"previous good bundle")
        with self.assertRaises(ValueError):
            export_bundle(self.path, make_manifest(), {HASH_A: b"tampered"})
        self.assertEqual(self.path.read_bytes(), b"previous good bundle")
        self.assertEqual([p.name for p in self.dir.iterdir()], [self.path.name])


class TestImportPathHandling(AdvBundleTestCase):
    def test_directory_as_bundle_refused_with_value_error(self):
        with self.assertRaises(ValueError):
            import_bundle(self.dir)
        with self.assertRaises(ValueError):
            bundle_info(self.dir)


if __name__ == "__main__":
    unittest.main()
