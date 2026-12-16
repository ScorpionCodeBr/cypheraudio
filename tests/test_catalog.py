"""Tests for cypheraudio.catalog (signed catalog, slice 4)."""

import copy
import hashlib
import unittest

from cypheraudio.catalog import CatalogEntry, Collection, SignedCatalog
from cypheraudio.signing import generate_keypair


def _hash(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


# A real Ed25519 public key: since slice 17 a catalog refuses
# malformed/small-order public keys (such as "ab" * 32) at validation.
_PUBLIC_KEY = generate_keypair(bytes(range(32)))[1]


def _entry(**overrides) -> CatalogEntry:
    fields = {
        "work_id": _hash("work-coracao"),
        "title": "Coração Partido",
        "author": "Maria Exemplo",
        "language": "pt-BR",
        "license": "public-domain",
        "total_size_bytes": 12_345_678,
        "chapter_count": 10,
        "manifest_hash": _hash("manifest-coracao"),
    }
    fields.update(overrides)
    return CatalogEntry(**fields)


def _second_entry() -> CatalogEntry:
    return _entry(
        work_id=_hash("work-sertao"),
        title="Noites do Sertão",
        author="João Exemplo",
        total_size_bytes=0,
        chapter_count=1,
        manifest_hash=_hash("manifest-sertao"),
    )


def _keypair_candidates():
    """Yield (private_hex, public_hex) guesses from generate_keypair().

    The signing contract names the function but the catalog tests should
    not depend on tuple order or dict key spelling, so callers try each
    candidate until one actually signs and verifies.
    """
    result = generate_keypair()
    if isinstance(result, dict):
        private = next(
            (result[k] for k in ("private_hex", "private_key", "private", "seed")
             if k in result),
            None,
        )
        public = next(
            (result[k] for k in ("public_hex", "public_key", "public")
             if k in result),
            None,
        )
        if private is not None and public is not None:
            yield private, public
            yield public, private
    elif isinstance(result, (tuple, list)) and len(result) == 2:
        yield result[0], result[1]
        yield result[1], result[0]
    else:
        private = getattr(result, "private_hex", None) or getattr(
            result, "private_key", None
        )
        public = getattr(result, "public_hex", None) or getattr(
            result, "public_key", None
        )
        if private is not None and public is not None:
            yield private, public
            yield public, private


def _signed_catalog(**overrides):
    """Return (catalog, private_hex, public_hex) with a valid signature."""
    entries = overrides.pop("entries", [_entry(), _second_entry()])
    collections = overrides.pop(
        "collections",
        [
            Collection(
                name="Clássicos em português",
                description="Obras de domínio público",
                work_ids=[entries[0].work_id],
            )
        ],
    )
    for private_hex, public_hex in _keypair_candidates():
        if isinstance(private_hex, (bytes, bytearray)):
            private_hex = bytes(private_hex).hex()
        if isinstance(public_hex, (bytes, bytearray)):
            public_hex = bytes(public_hex).hex()
        try:
            catalog = SignedCatalog(
                curator_name=overrides.pop("curator_name", "Curadora Exemplo")
                if "curator_name" in overrides
                else "Curadora Exemplo",
                public_key=public_hex,
                entries=copy.deepcopy(entries),
                collections=copy.deepcopy(collections),
                issued_at=overrides.pop("issued_at", "2026-12-16T18:00:00-03:00")
                if "issued_at" in overrides
                else "2026-12-16T18:00:00-03:00",
                **overrides,
            )
            catalog.sign(private_hex)
        except Exception:
            # A swapped (public, private) candidate is now refused at
            # construction/signing time; try the next candidate.
            continue
        if catalog.verify():
            return catalog, private_hex, public_hex
    raise AssertionError("no generate_keypair() candidate signed and verified")


class CatalogEntryTests(unittest.TestCase):
    def test_round_trip(self):
        entry = _entry()
        self.assertEqual(CatalogEntry.from_dict(entry.to_dict()), entry)

    def test_uppercase_hashes_normalized(self):
        entry = _entry(work_id=_hash("x").upper())
        self.assertEqual(entry.work_id, _hash("x"))

    def test_invalid_fields_rejected(self):
        bad = [
            {"work_id": "not-a-hash"},
            {"work_id": "ab" * 31},
            {"manifest_hash": "zz" * 32},
            {"total_size_bytes": -1},
            {"total_size_bytes": True},
            {"total_size_bytes": 1.5},
            {"chapter_count": 0},
            {"chapter_count": -2},
            {"title": ""},
            {"author": "   "},
            {"language": ""},
            {"license": ""},
            {"title": 42},
        ]
        for overrides in bad:
            with self.subTest(overrides=overrides):
                with self.assertRaises(ValueError):
                    _entry(**overrides)

    def test_strict_from_dict(self):
        data = _entry().to_dict()
        for mutated in (
            {k: v for k, v in data.items() if k != "title"},
            {**data, "extra": 1},
            {**data, "chapter_count": "10"},
            "not a dict",
            [],
        ):
            with self.subTest(mutated=repr(mutated)[:60]):
                with self.assertRaises(ValueError):
                    CatalogEntry.from_dict(mutated)


class CollectionTests(unittest.TestCase):
    def test_round_trip(self):
        collection = Collection("Nome", "Descrição", [_hash("a"), _hash("b")])
        self.assertEqual(Collection.from_dict(collection.to_dict()), collection)

    def test_invalid_rejected(self):
        for args in (
            ("", "desc", []),
            ("Nome", "desc", ["nope"]),
            ("Nome", "desc", [_hash("a"), _hash("a")]),
            ("Nome", "desc", _hash("a")),
            ("Nome", None, []),
        ):
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    Collection(*args)

    def test_strict_from_dict(self):
        data = Collection("Nome", "", []).to_dict()
        with self.assertRaises(ValueError):
            Collection.from_dict({**data, "extra": True})
        with self.assertRaises(ValueError):
            Collection.from_dict({"name": "Nome"})


class SignedCatalogTests(unittest.TestCase):
    def test_sign_and_verify(self):
        catalog, _private, _public = _signed_catalog()
        self.assertTrue(catalog.signature)
        self.assertTrue(catalog.verify())

    def test_unsigned_does_not_verify(self):
        catalog, _private, _public = _signed_catalog()
        catalog.signature = ""
        self.assertFalse(catalog.verify())

    def test_payload_excludes_signature(self):
        catalog, _private, _public = _signed_catalog()
        self.assertNotIn("signature", catalog.payload_dict())
        self.assertEqual(catalog.to_dict()["signature"], catalog.signature)

    def test_round_trip_preserves_verification(self):
        catalog, _private, _public = _signed_catalog()
        restored = SignedCatalog.from_dict(copy.deepcopy(catalog.to_dict()))
        self.assertEqual(restored, catalog)
        self.assertTrue(restored.verify())

    def test_tampered_entry_breaks_verify(self):
        catalog, _private, _public = _signed_catalog()
        catalog.entries[0].title = "Título Adulterado"
        self.assertFalse(catalog.verify())

    def test_tampered_entry_size_breaks_verify(self):
        catalog, _private, _public = _signed_catalog()
        catalog.entries[0].total_size_bytes += 1
        self.assertFalse(catalog.verify())

    def test_tampered_curator_breaks_verify(self):
        catalog, _private, _public = _signed_catalog()
        catalog.curator_name = "Outra Pessoa"
        self.assertFalse(catalog.verify())

    def test_tampered_collection_breaks_verify(self):
        catalog, _private, _public = _signed_catalog()
        catalog.collections[0].work_ids.append(catalog.entries[1].work_id)
        self.assertFalse(catalog.verify())

    def test_tampered_issued_at_breaks_verify(self):
        catalog, _private, _public = _signed_catalog()
        catalog.issued_at = "2030-01-01T00:00:00-03:00"
        self.assertFalse(catalog.verify())

    def test_tampered_signature_breaks_verify(self):
        catalog, _private, _public = _signed_catalog()
        first = "0" if catalog.signature[0] != "0" else "1"
        catalog.signature = first + catalog.signature[1:]
        self.assertFalse(catalog.verify())

    def test_wrong_key_does_not_verify(self):
        catalog, _private, _public = _signed_catalog()
        _other, _other_private, other_public = _signed_catalog()
        catalog.public_key = other_public
        self.assertFalse(catalog.verify())

    def test_signing_with_wrong_private_key_is_refused(self):
        # Since slice 17 sign() refuses a private key that does not
        # match the catalog's public_key, leaving the signature intact.
        catalog, _private, _public = _signed_catalog()
        _other, other_private, _other_public = _signed_catalog()
        signature_before = catalog.signature
        with self.assertRaises(ValueError):
            catalog.sign(other_private)
        self.assertEqual(catalog.signature, signature_before)
        self.assertTrue(catalog.verify())

    def test_duplicate_work_ids_rejected(self):
        entry = _entry()
        with self.assertRaises(ValueError):
            SignedCatalog("Curadora", _PUBLIC_KEY, [entry, copy.deepcopy(entry)])

    def test_collection_must_reference_known_works(self):
        with self.assertRaises(ValueError):
            SignedCatalog(
                "Curadora",
                _PUBLIC_KEY,
                [_entry()],
                [Collection("Órfã", "", [_hash("missing")])],
            )

    def test_strict_from_dict(self):
        catalog, _private, _public = _signed_catalog()
        data = catalog.to_dict()
        mutations = [
            {k: v for k, v in data.items() if k != "signature"},
            {k: v for k, v in data.items() if k != "entries"},
            {**data, "extra": 1},
            {**data, "entries": {}},
            {**data, "collections": "nope"},
            {**data, "entries": [{**data["entries"][0], "extra": 1}]},
            {**data, "collections": [{**data["collections"][0], "extra": 1}]},
            "not a dict",
        ]
        for mutated in mutations:
            with self.subTest(mutated=repr(mutated)[:60]):
                with self.assertRaises(ValueError):
                    SignedCatalog.from_dict(copy.deepcopy(mutated))

    def test_defaults(self):
        catalog = SignedCatalog("Curadora", _PUBLIC_KEY, [_entry()])
        self.assertEqual(catalog.collections, [])
        self.assertEqual(catalog.issued_at, "")
        self.assertEqual(catalog.signature, "")
        self.assertFalse(catalog.verify())


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.catalog, _private, _public = _signed_catalog()

    def test_accent_insensitive(self):
        results = self.catalog.search("coracao")
        self.assertEqual([e.title for e in results], ["Coração Partido"])

    def test_case_and_accent_insensitive_author(self):
        results = self.catalog.search("JOAO")
        self.assertEqual([e.author for e in results], ["João Exemplo"])

    def test_substring_over_title(self):
        results = self.catalog.search("sert")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].title, "Noites do Sertão")

    def test_no_match(self):
        self.assertEqual(self.catalog.search("inexistente"), [])

    def test_empty_query_returns_all(self):
        self.assertEqual(len(self.catalog.search("")), 2)
        self.assertEqual(len(self.catalog.search("   ")), 2)

    def test_entry_by_work_id(self):
        entry = self.catalog.entries[1]
        self.assertIs(self.catalog.entry_by_work_id(entry.work_id), entry)
        self.assertIs(
            self.catalog.entry_by_work_id(entry.work_id.upper()), entry
        )
        self.assertIsNone(self.catalog.entry_by_work_id(_hash("absent")))
        with self.assertRaises(ValueError):
            self.catalog.entry_by_work_id("not-a-hash")


if __name__ == "__main__":
    unittest.main()
