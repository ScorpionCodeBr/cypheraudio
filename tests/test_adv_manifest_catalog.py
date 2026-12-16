"""Adversarial pass: manifest, catalog, and signing (denominator slice 17).

Every test asserts the SECURE behaviour from docs/spec-v1.md and
docs/security.md: invalid input raises ``ValueError`` (never a crash of
another type, never silent acceptance), verification failures are
refusals, and identity/signature checks use independent oracles
(hashlib, literal canonical bytes, RFC 8032 vectors) rather than the
code under test.  Failing tests here are findings for the coordinator
to fix in the source; assertions must not be weakened to go green.
"""

from __future__ import annotations

import hashlib
import json
import math
import unicodedata
import unittest

from cypheraudio.catalog import CatalogEntry, Collection, SignedCatalog
from cypheraudio.manifest import (
    Chapter,
    WorkManifest,
    canonical_json,
    is_hash,
    sha256_hex,
)
from cypheraudio.signing import generate_keypair, public_from_private, sign, verify

HASH_A = "a" * 64
HASH_B = "b" * 64
PRIVATE, PUBLIC = generate_keypair(bytes(range(32)))
PRIVATE2, PUBLIC2 = generate_keypair(bytes(range(32, 64)))
GROUP_ORDER_L = 2**252 + 27742317777372353535851937790883648493
FIELD_PRIME_P = 2**255 - 19


def make_chapter(**overrides) -> Chapter:
    fields = dict(
        id="chapter-1",
        title="Chapter One",
        start_seconds=0,
        duration_seconds=60,
        chunk_hashes=[HASH_A],
        size_bytes=1024,
        language="pt-BR",
        transcript_hash=None,
    )
    fields.update(overrides)
    return Chapter(**fields)


def make_manifest(**overrides) -> WorkManifest:
    fields = dict(
        title="Dom Casmurro",
        author="Machado de Assis",
        language="pt-BR",
        license="public domain",
        chapters=[make_chapter()],
        description="",
        created_at="2026-12-16T18:00:00-03:00",
    )
    fields.update(overrides)
    return WorkManifest(**fields)


def make_entry(**overrides) -> CatalogEntry:
    fields = dict(
        work_id=HASH_A,
        title="Dom Casmurro",
        author="Machado de Assis",
        language="pt-BR",
        license="public domain",
        total_size_bytes=1024,
        chapter_count=1,
        manifest_hash=HASH_B,
    )
    fields.update(overrides)
    return CatalogEntry(**fields)


def make_catalog(**overrides) -> SignedCatalog:
    fields = dict(
        curator_name="Curator",
        public_key=PUBLIC,
        entries=[make_entry()],
        collections=[],
        issued_at="2026-12-16T18:00:00-03:00",
        signature="",
    )
    fields.update(overrides)
    return SignedCatalog(**fields)


def signed_catalog(**overrides) -> SignedCatalog:
    catalog = make_catalog(**overrides)
    catalog.sign(PRIVATE)
    if catalog.verify() is not True:  # sanity: honest path works
        raise AssertionError("honest signed catalog must verify")
    return catalog


# ---------------------------------------------------------------------------
# Signing: forgery, malleability, key confusion (attacks that must fail)
# ---------------------------------------------------------------------------


class TestSigningForgery(unittest.TestCase):
    def test_rfc8032_vector_independent_oracle(self):
        # RFC 8032 TEST 1: empty message.
        secret = "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60"
        public = "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"
        signature = (
            "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155"
            "5fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"
        )
        self.assertEqual(public_from_private(secret), public)
        self.assertEqual(sign(secret, b""), signature)
        self.assertIs(verify(public, b"", signature), True)
        self.assertIs(verify(public, b"\x00", signature), False)

    def test_honest_signature_and_tampering(self):
        signature = sign(PRIVATE, b"catalog bytes")
        self.assertIs(verify(PUBLIC, b"catalog bytes", signature), True)
        self.assertIs(verify(PUBLIC, b"catalog bytes!", signature), False)
        self.assertIs(verify(PUBLIC2, b"catalog bytes", signature), False)
        for index in (10, 40):
            flipped = bytearray(bytes.fromhex(signature))
            flipped[index] ^= 1
            self.assertIs(verify(PUBLIC, b"catalog bytes", flipped.hex()), False)

    def test_s_plus_group_order_malleability_rejected(self):
        signature = bytes.fromhex(sign(PRIVATE, b"msg"))
        s_value = int.from_bytes(signature[32:], "little")
        for forged_s in (s_value + GROUP_ORDER_L, GROUP_ORDER_L, 2**256 - 1):
            if forged_s >= 2**256:
                continue
            forged = (signature[:32] + forged_s.to_bytes(32, "little")).hex()
            self.assertIs(verify(PUBLIC, b"msg", forged), False)

    def test_zero_and_identity_components_rejected(self):
        signature = sign(PRIVATE, b"msg")
        identity = "01" + "00" * 31
        zero = "00" * 32
        self.assertIs(verify(identity, b"msg", signature), False)
        self.assertIs(verify(zero, b"msg", signature), False)
        self.assertIs(verify(PUBLIC, b"msg", identity + "00" * 32), False)
        self.assertIs(verify(PUBLIC, b"msg", zero + "00" * 32), False)
        self.assertIs(verify(identity, b"msg", identity + "00" * 32), False)

    def test_small_order_public_key_and_r_rejected(self):
        signature = sign(PRIVATE, b"msg")
        small_order_points = [
            "00" * 32,  # y = 0, even x (order 4)
            "00" * 31 + "80",  # y = 0, odd x (order 4)
            "01" + "00" * 31,  # identity (order 1)
            "ec" + "ff" * 30 + "7f",  # y = p - 1 (order 2)
        ]
        for small_order in small_order_points:
            with self.subTest(small_order=small_order):
                self.assertIs(verify(small_order, b"msg", signature), False)
                forged_r = small_order + signature[64:]
                self.assertIs(verify(PUBLIC, b"msg", forged_r), False)
                # Even with S = 0, the classic small-order forgery shape.
                self.assertIs(
                    verify(small_order, b"msg", small_order + "00" * 32), False
                )

    def test_noncanonical_point_encodings_rejected(self):
        signature = sign(PRIVATE, b"msg")
        for y_value in (FIELD_PRIME_P, FIELD_PRIME_P + 1, 2**255 - 1):
            encoding = (y_value & ((1 << 255) - 1)).to_bytes(32, "little").hex()
            self.assertIs(verify(encoding, b"msg", signature), False)
            self.assertIs(verify(PUBLIC, b"msg", encoding + signature[64:]), False)
        negative_zero = "01" + "00" * 30 + "80"  # y=1 with sign bit set
        self.assertIs(verify(negative_zero, b"msg", signature), False)
        self.assertIs(verify(PUBLIC, b"msg", negative_zero + signature[64:]), False)

    def test_sign_bit_flips_rejected(self):
        signature = bytes.fromhex(sign(PRIVATE, b"msg"))
        r_flipped = bytearray(signature)
        r_flipped[31] ^= 0x80
        self.assertIs(verify(PUBLIC, b"msg", r_flipped.hex()), False)
        public_flipped = bytearray(bytes.fromhex(PUBLIC))
        public_flipped[31] ^= 0x80
        self.assertIs(verify(public_flipped.hex(), b"msg", signature.hex()), False)

    def test_verify_never_raises_and_rejects_malformed(self):
        good_signature = sign(PRIVATE, b"msg")
        cases = [
            ("", b"msg", "ab" * 64),
            (PUBLIC, b"msg", ""),
            (PUBLIC, b"msg", "ab" * 63),
            (PUBLIC, b"msg", "ab" * 65),
            (PUBLIC[:-2], b"msg", "ab" * 64),
            (PUBLIC + "ab", b"msg", "ab" * 64),
            (PUBLIC, b"msg", "zz" * 64),
            (PUBLIC, b"msg", good_signature[:64] + " " + good_signature[64:]),
            (PUBLIC, "msg", good_signature),
            (PUBLIC, None, good_signature),
            (None, b"msg", good_signature),
            (123, b"msg", good_signature),
            (True, b"msg", good_signature),
            (PUBLIC, b"msg", 123),
            (PUBLIC, b"msg", None),
            (bytes.fromhex(PUBLIC), b"msg", good_signature),
            (PUBLIC, b"msg", bytes.fromhex(good_signature)),
        ]
        for public, message, signature in cases:
            with self.subTest(public=repr(public), message=repr(message)):
                self.assertIs(verify(public, message, signature), False)

    def test_sign_rejects_malformed_with_value_error(self):
        cases = [
            ("", b"msg"),
            ("ab" * 31, b"msg"),
            ("ab" * 33, b"msg"),
            ("zz" * 32, b"msg"),
            (None, b"msg"),
            (123, b"msg"),
            (True, b"msg"),
            (PRIVATE, "msg"),
            (PRIVATE, None),
            (PRIVATE, 123),
        ]
        for private, message in cases:
            with self.subTest(private=repr(private), message=repr(message)):
                with self.assertRaises(ValueError):
                    sign(private, message)

    def test_public_key_used_as_private_does_not_sign_as_that_key(self):
        # Key confusion: treating the public key hex as a private seed
        # must not yield signatures that verify under that public key.
        signature = sign(PUBLIC, b"msg")
        self.assertIs(verify(PUBLIC, b"msg", signature), False)

    def test_signature_replay_across_messages_rejected(self):
        signature = sign(PRIVATE, b"catalog A")
        self.assertIs(verify(PUBLIC, b"catalog B", signature), False)
        self.assertIs(verify(PUBLIC, b"", signature), False)


# ---------------------------------------------------------------------------
# Canonical JSON: ambiguity, NaN/Infinity, type confusion
# ---------------------------------------------------------------------------


class TestCanonicalJson(unittest.TestCase):
    def test_literal_oracle(self):
        self.assertEqual(
            canonical_json({"b": 1, "a": "é"}), '{"a":"é","b":1}'.encode("utf-8")
        )
        self.assertEqual(sha256_hex(b"abc"), hashlib.sha256(b"abc").hexdigest())

    def test_nan_and_infinity_rejected(self):
        # json.dumps emits the invalid-JSON literals NaN/Infinity by
        # default; canonical bytes that get hashed/signed must not.
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    canonical_json({"x": value})
                with self.assertRaises(ValueError):
                    canonical_json({"x": [1, value]})

    def test_ambiguous_or_non_json_types_rejected(self):
        cases = [
            {1: "a"},  # collides with {"1": "a"}
            {True: "a"},  # collides with {"true": "a"}
            {None: "a"},  # collides with {"null": "a"}
            {1.5: "a"},
            {"x": (1, 2)},  # tuple collides with list [1, 2]
            {"x": b"bytes"},
            {"x": {1, 2}},
        ]
        for obj in cases:
            with self.subTest(obj=repr(obj)):
                with self.assertRaises((ValueError, TypeError)):
                    canonical_json(obj)

    def test_deeply_nested_input_raises_value_error_not_recursion_crash(self):
        nested: dict = {}
        cursor = nested
        for _ in range(5000):
            cursor["x"] = {}
            cursor = cursor["x"]
        with self.assertRaises(ValueError):
            canonical_json(nested)

    def test_self_referential_input_rejected(self):
        loop: dict = {}
        loop["self"] = loop
        with self.assertRaises(ValueError):
            canonical_json(loop)


# ---------------------------------------------------------------------------
# Manifest: identity, validation, bounds, unicode tricks
# ---------------------------------------------------------------------------


class TestManifestIdentity(unittest.TestCase):
    def test_work_id_matches_independent_spec_oracle(self):
        manifest = make_manifest()
        expected = hashlib.sha256(
            json.dumps(
                manifest.to_dict(),
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            ).encode("utf-8")
        ).hexdigest()
        self.assertEqual(manifest.work_id, expected)
        self.assertTrue(is_hash(manifest.work_id))

    def test_every_field_tamper_changes_work_id(self):
        base = make_manifest().work_id
        variants = [
            make_manifest(title="Other"),
            make_manifest(author="Other"),
            make_manifest(license="CC BY"),
            make_manifest(description="added"),
            make_manifest(chapters=[make_chapter(chunk_hashes=[HASH_B])]),
            make_manifest(chapters=[make_chapter(duration_seconds=61)]),
            make_manifest(chapters=[make_chapter(size_bytes=2048)]),
            make_manifest(chapters=[make_chapter(transcript_hash=HASH_B)]),
        ]
        for variant in variants:
            self.assertNotEqual(variant.work_id, base)

    def test_int_and_float_spellings_of_same_number_same_work_id(self):
        # A JSON producer that emits 0 vs 0.0 (or 60 vs 60.0) describes
        # the same chapter; identity must not fork on spelling.
        as_int = WorkManifest.from_dict(make_manifest().to_dict())
        float_dict = make_manifest().to_dict()
        float_dict["chapters"][0]["start_seconds"] = 0.0
        float_dict["chapters"][0]["duration_seconds"] = 60.0
        as_float = WorkManifest.from_dict(float_dict)
        self.assertEqual(as_int.work_id, as_float.work_id)

    def test_negative_zero_start_same_work_id_as_zero(self):
        negative = make_manifest().to_dict()
        negative["chapters"][0]["start_seconds"] = -0.0
        self.assertEqual(
            WorkManifest.from_dict(negative).work_id, make_manifest().work_id
        )

    def test_unicode_normalization_forms_same_work_id(self):
        # Composed and decomposed spellings render identically; two
        # nodes must not mint two identities (or a look-alike work).
        composed = make_manifest(title="Café").to_dict()
        decomposed = make_manifest(title=unicodedata.normalize("NFD", "Café")).to_dict()
        self.assertNotEqual(composed["title"], decomposed["title"])
        self.assertEqual(
            WorkManifest.from_dict(composed).work_id,
            WorkManifest.from_dict(decomposed).work_id,
        )

    def test_invalid_manifest_has_no_work_id(self):
        # work_id/to_dict must not bless a manifest validate() rejects:
        # NaN duration, empty title, duplicate chapter ids.
        with self.assertRaises(ValueError):
            _ = make_manifest(
                chapters=[make_chapter(duration_seconds=float("nan"))]
            ).work_id
        with self.assertRaises(ValueError):
            _ = make_manifest(title="").work_id
        with self.assertRaises(ValueError):
            _ = make_manifest(
                chapters=[make_chapter(), make_chapter(start_seconds=60)]
            ).work_id
        with self.assertRaises(ValueError):
            make_chapter(duration_seconds=float("inf")).to_dict()


class TestManifestValidation(unittest.TestCase):
    def test_chapter_type_confusion_and_bad_hashes_rejected(self):
        cases = [
            {"start_seconds": True},
            {"duration_seconds": False},
            {"size_bytes": True},
            {"size_bytes": 1.5},
            {"size_bytes": "1024"},
            {"start_seconds": "0"},
            {"duration_seconds": float("nan")},
            {"duration_seconds": float("inf")},
            {"start_seconds": float("-inf")},
            {"start_seconds": -1},
            {"duration_seconds": 0},
            {"duration_seconds": -5},
            {"chunk_hashes": "a" * 64},
            {"chunk_hashes": [HASH_A.upper()]},
            {"chunk_hashes": ["a" * 63]},
            {"chunk_hashes": ["a" * 65]},
            {"chunk_hashes": ["g" * 64]},
            {"chunk_hashes": ["ａ" * 64]},  # fullwidth look-alike hex
            {"chunk_hashes": [HASH_A + "\n"]},
            {"chunk_hashes": [None]},
            {"transcript_hash": "xyz"},
            {"id": ""},
            {"id": "   "},
            {"title": None},
        ]
        for overrides in cases:
            with self.subTest(overrides=repr(overrides)):
                with self.assertRaises(ValueError):
                    make_chapter(**overrides).validate()

    def test_huge_int_seconds_raise_value_error_not_overflow(self):
        # math.isfinite(10**400) raises OverflowError; spec says invalid
        # input raises ValueError, never an unrelated crash.
        with self.assertRaises(ValueError):
            make_chapter(start_seconds=10**400).validate()
        with self.assertRaises(ValueError):
            make_chapter(duration_seconds=10**400).validate()

    def test_absurd_magnitudes_rejected(self):
        cases = [
            {"duration_seconds": 1e308},
            {"start_seconds": 1e308, "duration_seconds": 1e308},
            {"start_seconds": 10**12},  # ~31,000 years into the work
            {"duration_seconds": 10**12},
            {"size_bytes": 2**53 + 1},  # beyond exact JS integer range
            {"size_bytes": 10**100},
        ]
        for overrides in cases:
            with self.subTest(overrides=repr(overrides)):
                with self.assertRaises(ValueError):
                    make_chapter(**overrides).validate()

    def test_empty_chunk_list_with_size_or_duration_rejected(self):
        # A chapter promising bytes/time but carrying no verifiable
        # chunks can never be checked; size 0 with chunks lies about
        # the download cost on a cheap phone.
        with self.assertRaises(ValueError):
            make_chapter(chunk_hashes=[], size_bytes=999).validate()
        with self.assertRaises(ValueError):
            make_chapter(chunk_hashes=[HASH_A], size_bytes=0).validate()

    def test_overlapping_chapters_rejected(self):
        manifest = make_manifest(
            chapters=[
                make_chapter(id="c1", start_seconds=0, duration_seconds=60),
                make_chapter(id="c2", start_seconds=30, duration_seconds=60),
            ]
        )
        with self.assertRaises(ValueError):
            manifest.validate()
        same_start = make_manifest(
            chapters=[
                make_chapter(id="c1", start_seconds=0),
                make_chapter(id="c2", start_seconds=0),
            ]
        )
        with self.assertRaises(ValueError):
            same_start.validate()

    def test_unicode_and_control_tricks_in_display_fields_rejected(self):
        cases = [
            ("title", "Trusted\u202eevil"),  # bidi override spoofing
            ("title", "a\u2066b\u2069"),  # bidi isolates
            ("author", "Real\u200bName"),  # zero-width space
            ("title", "line one\nline two"),
            ("title", "escape\x1b[31mred"),
            ("author", "nul\x00byte"),
            ("license", "CC0\r\nInjected: header"),
        ]
        for field_name, value in cases:
            with self.subTest(field=field_name, value=repr(value)):
                with self.assertRaises(ValueError):
                    make_manifest(**{field_name: value}).validate()

    def test_garbage_created_at_rejected(self):
        for created_at in (
            "whenever",
            "2026-13-40T99:99:99Z",
            "16/12/2026",
            "x" * 5000,
        ):
            with self.subTest(created_at=created_at[:30]):
                with self.assertRaises(ValueError):
                    make_manifest(created_at=created_at).validate()

    def test_oversized_manifest_fields_rejected(self):
        # security.md: manifests are bounded to sizes a cheap phone
        # can survive.
        with self.assertRaises(ValueError):
            make_manifest(title="x" * 100_000).validate()
        with self.assertRaises(ValueError):
            make_manifest(description="x" * 1_000_000).validate()
        with self.assertRaises(ValueError):
            make_chapter(chunk_hashes=[HASH_A] * 200_000).validate()
        many = [make_chapter(id=f"c{i}", start_seconds=i * 60) for i in range(20_000)]
        with self.assertRaises(ValueError):
            make_manifest(chapters=many).validate()

    def test_from_dict_strictness(self):
        good = make_manifest().to_dict()
        mutations = [
            lambda d: d.update(extra_field=1),
            lambda d: d.pop("license"),
            lambda d: d.update(chapters="not-a-list"),
            lambda d: d["chapters"][0].update(start_seconds=True),
            lambda d: d["chapters"][0].update(duration_seconds=float("nan")),
            lambda d: d["chapters"][0].update(size_bytes=1.0),
            lambda d: d.update(title=123),
        ]
        for mutate in mutations:
            data = json.loads(json.dumps(good))
            mutate(data)
            with self.assertRaises(ValueError):
                WorkManifest.from_dict(data)
        with self.assertRaises(ValueError):
            WorkManifest.from_dict(["not", "a", "dict"])
        with self.assertRaises(ValueError):
            WorkManifest.from_dict(None)

    def test_json_nan_literal_manifest_rejected(self):
        # Python's json parser accepts the non-standard NaN/Infinity
        # literals; a manifest carrying them must still be refused.
        text = json.dumps(make_manifest().to_dict()).replace(
            '"duration_seconds": 60', '"duration_seconds": NaN'
        )
        self.assertIn("NaN", text)
        with self.assertRaises(ValueError):
            WorkManifest.from_dict(json.loads(text))


# ---------------------------------------------------------------------------
# Catalog: signature coverage, spoofing, rollback surface, bounds
# ---------------------------------------------------------------------------


class TestCatalogSignature(unittest.TestCase):
    def test_tamper_any_signed_field_breaks_verify(self):
        catalog = signed_catalog(
            collections=[Collection(name="Classics", description="", work_ids=[HASH_A])]
        )
        self.assertIs(catalog.verify(), True)
        mutations = [
            ("curator_name", "Impostor"),
            ("public_key", PUBLIC2),
            ("issued_at", "2030-01-01T00:00:00Z"),
            ("issued_at", "2020-01-01T00:00:00Z"),  # rollback dressing
        ]
        for field_name, value in mutations:
            data = catalog.to_dict()
            data[field_name] = value
            self.assertIs(SignedCatalog.from_dict(data).verify(), False)
        data = catalog.to_dict()
        data["entries"][0]["title"] = "Substituted"
        self.assertIs(SignedCatalog.from_dict(data).verify(), False)
        data = catalog.to_dict()
        data["entries"][0]["work_id"] = HASH_B
        data["collections"][0]["work_ids"] = [HASH_B]
        self.assertIs(SignedCatalog.from_dict(data).verify(), False)
        data = catalog.to_dict()
        data["collections"][0]["name"] = "Renamed"
        self.assertIs(SignedCatalog.from_dict(data).verify(), False)

    def test_signature_transplant_between_catalogs_rejected(self):
        first = signed_catalog()
        second = make_catalog(curator_name="Other Curator")
        second.signature = first.signature
        self.assertIs(second.verify(), False)
        # Same curator, different entries: still a transplant.
        third = make_catalog(entries=[make_entry(work_id=HASH_B, manifest_hash=HASH_A)])
        third.signature = first.signature
        self.assertIs(third.verify(), False)
        # Signature from the other key over the same payload.
        fourth = make_catalog()
        fourth.signature = sign(PRIVATE2, canonical_json(fourth.payload_dict()))
        self.assertIs(fourth.verify(), False)

    def test_entry_reorder_and_injection_after_signing_rejected(self):
        entry_b = make_entry(work_id=HASH_B, manifest_hash=HASH_A, title="Second")
        catalog = signed_catalog(entries=[make_entry(), entry_b])
        catalog.entries.reverse()
        self.assertIs(catalog.verify(), False)
        catalog = signed_catalog()
        catalog.entries.append(entry_b)
        self.assertIs(catalog.verify(), False)
        catalog = signed_catalog()
        catalog.entries[0].title = "Mutated after signing"
        self.assertIs(catalog.verify(), False)
        catalog = signed_catalog()
        catalog.entries[0].total_size_bytes = True  # type confusion post-sign
        self.assertIs(catalog.verify(), False)

    def test_unsigned_and_garbage_signature_never_verify(self):
        self.assertIs(make_catalog().verify(), False)
        for garbage in ("zz" * 64, "ab" * 10, "ab" * 100, "not hex at all"):
            catalog = make_catalog()
            catalog.signature = garbage
            self.assertIs(catalog.verify(), False)

    def test_sign_with_mismatched_private_key_refused(self):
        # Signing with a key that is not the catalog's public_key can
        # only produce an unverifiable catalog (curator confusion);
        # sign() must refuse instead of silently emitting one.
        catalog = make_catalog()
        with self.assertRaises(ValueError):
            catalog.sign(PRIVATE2)
        self.assertEqual(catalog.signature, "")

    def test_catalog_dict_never_contains_private_key(self):
        catalog = signed_catalog()
        self.assertNotIn(PRIVATE, json.dumps(catalog.to_dict()))


class TestCatalogValidation(unittest.TestCase):
    def test_malformed_or_small_order_public_key_rejected(self):
        for public_key in (
            "not-a-key",
            "",
            "ab" * 31,
            "ab" * 33,
            "zz" * 32,
            "01" + "00" * 31,
            "00" * 32,
        ):
            with self.subTest(public_key=public_key):
                with self.assertRaises(ValueError):
                    make_catalog(public_key=public_key)

    def test_malformed_signature_field_rejected_at_validation(self):
        for signature in ("zz" * 64, "ab" * 63, "ab" * 65, "x" * 5000):
            with self.subTest(signature=signature[:20]):
                with self.assertRaises(ValueError):
                    make_catalog(signature=signature)

    def test_garbage_issued_at_rejected(self):
        # Freshness/rollback checks by listeners are impossible if a
        # signed catalog can carry an unparseable issue date.
        for issued_at in ("whenever", "2026-13-40T99:99:99Z", "yesterday", "x" * 5000):
            with self.subTest(issued_at=issued_at[:30]):
                with self.assertRaises(ValueError):
                    make_catalog(issued_at=issued_at)

    def test_duplicate_collection_names_rejected(self):
        collections = [
            Collection(name="Classics", description="real", work_ids=[HASH_A]),
            Collection(name="Classics", description="spoof", work_ids=[HASH_A]),
        ]
        with self.assertRaises(ValueError):
            make_catalog(collections=collections)
        folded = [
            Collection(name="Clássicos", description="", work_ids=[HASH_A]),
            Collection(name="classicos", description="", work_ids=[HASH_A]),
        ]
        with self.assertRaises(ValueError):
            make_catalog(collections=folded)

    def test_collection_spoofing_and_unknown_refs_rejected(self):
        with self.assertRaises(ValueError):
            make_catalog(
                collections=[Collection(name="X", description="", work_ids=[HASH_B])]
            )
        with self.assertRaises(ValueError):
            Collection(name="X", description="", work_ids=[HASH_A, HASH_A])
        with self.assertRaises(ValueError):
            Collection(name="X", description="", work_ids=HASH_A)
        with self.assertRaises(ValueError):
            make_catalog(entries=[make_entry(), make_entry()])

    def test_entry_type_confusion_and_tricks_rejected(self):
        cases = [
            {"total_size_bytes": True},
            {"chapter_count": True},
            {"chapter_count": 1.0},
            {"total_size_bytes": 1.5},
            {"total_size_bytes": -1},
            {"chapter_count": 0},
            {"work_id": "a" * 63},
            {"manifest_hash": "ａ" * 64},
            {"title": "Trusted\u202eevil"},
            {"author": "a\x1b[31mb"},
        ]
        for overrides in cases:
            with self.subTest(overrides=repr(overrides)):
                with self.assertRaises(ValueError):
                    make_entry(**overrides)

    def test_curator_name_spoofing_tricks_rejected(self):
        for name in ("Trusted\u202eevil", "Curator\u200b", "a\nb", "x" * 100_000):
            with self.subTest(name=repr(name)[:40]):
                with self.assertRaises(ValueError):
                    make_catalog(curator_name=name)

    def test_oversized_catalog_rejected(self):
        with self.assertRaises(ValueError):
            make_entry(title="x" * 100_000)
        with self.assertRaises(ValueError):
            make_entry(total_size_bytes=10**100)
        with self.assertRaises(ValueError):
            make_entry(chapter_count=10**30)
        entries = [
            make_entry(work_id=f"{i:064x}", manifest_hash=HASH_B) for i in range(20_000)
        ]
        with self.assertRaises(ValueError):
            make_catalog(entries=entries)

    def test_payload_dict_validates_before_signing_surface(self):
        catalog = make_catalog()
        catalog.curator_name = ""
        with self.assertRaises(ValueError):
            catalog.payload_dict()
        catalog = make_catalog()
        catalog.public_key = "not-a-key"
        with self.assertRaises(ValueError):
            catalog.payload_dict()

    def test_from_dict_strictness(self):
        good = signed_catalog().to_dict()
        mutations = [
            lambda d: d.update(extra=1),
            lambda d: d.pop("signature"),
            lambda d: d.update(entries={}),
            lambda d: d["entries"][0].update(chapter_count=True),
            lambda d: d["entries"][0].update(total_size_bytes=float("inf")),
            lambda d: d.update(curator_name=None),
        ]
        for mutate in mutations:
            data = json.loads(json.dumps(good))
            mutate(data)
            with self.assertRaises(ValueError):
                SignedCatalog.from_dict(data)

    def test_search_is_literal_not_pattern(self):
        catalog = signed_catalog()
        self.assertEqual(catalog.search(".*"), [])
        self.assertEqual(catalog.search("casmurro"), catalog.entries)
        self.assertTrue(math.isfinite(len(catalog.search("a" * 100_000))))


if __name__ == "__main__":
    unittest.main()
