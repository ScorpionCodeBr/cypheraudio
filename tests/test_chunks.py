"""Tests for cypheraudio.chunks.

Merkle expectations are recomputed by hand with hashlib only (an
independent oracle), never by calling the module under test.
"""

import hashlib
import os
import random
import tempfile
import unittest
from pathlib import Path

from cypheraudio.chunks import (
    DEFAULT_CHUNK_SIZE,
    FileChunkStore,
    MemoryChunkStore,
    chunk_hashes,
    hash_bytes,
    is_valid_hash,
    merkle_proof,
    merkle_root,
    split_bytes,
    verify_chunk,
    verify_proof,
)

EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
ABC_SHA256 = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def oracle_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def oracle_leaf_node(leaf: str) -> str:
    # Domain-separated leaf node: sha256(0x00 || leaf bytes).
    return hashlib.sha256(b"\x00" + bytes.fromhex(leaf)).hexdigest()


def oracle_parent(left: str, right: str) -> str:
    # Domain-separated internal node: sha256(0x01 || left || right).
    return hashlib.sha256(
        b"\x01" + bytes.fromhex(left) + bytes.fromhex(right)
    ).hexdigest()


# Fixed sentinel padding an odd level: sha256(0x03).
ORACLE_PAD = hashlib.sha256(b"\x03").hexdigest()


def oracle_leaves(count: int) -> list[str]:
    return [oracle_hash(f"leaf-{i}".encode()) for i in range(count)]


class SplitBytesTest(unittest.TestCase):
    def test_default_chunk_size_is_256_kib(self):
        self.assertEqual(DEFAULT_CHUNK_SIZE, 262144)

    def test_empty_data_splits_to_no_chunks(self):
        self.assertEqual(split_bytes(b""), [])
        self.assertEqual(split_bytes(b"", 1), [])

    def test_smaller_than_chunk_size_is_one_chunk(self):
        self.assertEqual(split_bytes(b"hello", 100), [b"hello"])

    def test_exact_multiple_has_no_trailing_empty_chunk(self):
        self.assertEqual(split_bytes(b"abcdef", 3), [b"abc", b"def"])
        self.assertEqual(split_bytes(b"abc", 3), [b"abc"])

    def test_remainder_chunk_is_short(self):
        self.assertEqual(split_bytes(b"abcdefg", 3), [b"abc", b"def", b"g"])

    def test_chunk_size_one(self):
        self.assertEqual(split_bytes(b"abc", 1), [b"a", b"b", b"c"])

    def test_default_size_boundary(self):
        data = b"x" * (DEFAULT_CHUNK_SIZE + 1)
        chunks = split_bytes(data)
        self.assertEqual(len(chunks), 2)
        self.assertEqual(len(chunks[0]), DEFAULT_CHUNK_SIZE)
        self.assertEqual(chunks[1], b"x")

    def test_reassembly_roundtrip_random_sizes(self):
        rng = random.Random(20261216)
        for length in (0, 1, 17, 255, 256, 257, 5000, 70000):
            data = bytes(rng.randrange(256) for _ in range(length))
            for size in (1, 16, 256, 4096, DEFAULT_CHUNK_SIZE):
                chunks = split_bytes(data, size)
                self.assertEqual(b"".join(chunks), data)
                self.assertTrue(all(0 < len(c) <= size for c in chunks))
                expected_count = (length + size - 1) // size if length else 0
                self.assertEqual(len(chunks), expected_count)

    def test_bytearray_and_memoryview_accepted_as_bytes(self):
        self.assertEqual(split_bytes(bytearray(b"abcd"), 2), [b"ab", b"cd"])
        self.assertEqual(split_bytes(memoryview(b"abcd"), 2), [b"ab", b"cd"])

    def test_invalid_chunk_sizes_raise_value_error(self):
        for bad in (0, -1, -262144, 1.5, "1024", None, True, False):
            with self.assertRaises(ValueError, msg=repr(bad)):
                split_bytes(b"abc", bad)

    def test_non_bytes_data_raises_value_error(self):
        for bad in ("abc", 123, None, [b"a"]):
            with self.assertRaises(ValueError, msg=repr(bad)):
                split_bytes(bad, 2)


class HashingTest(unittest.TestCase):
    def test_hash_bytes_known_vectors(self):
        self.assertEqual(hash_bytes(b""), EMPTY_SHA256)
        self.assertEqual(hash_bytes(b"abc"), ABC_SHA256)

    def test_hash_bytes_matches_hashlib(self):
        for data in (b"\x00", b"hello world", bytes(range(256))):
            self.assertEqual(hash_bytes(data), oracle_hash(data))

    def test_chunk_hashes_match_independent_oracle(self):
        data = b"abcdefghij"
        expected = [oracle_hash(data[i : i + 3]) for i in range(0, 10, 3)]
        self.assertEqual(chunk_hashes(data, 3), expected)

    def test_chunk_hashes_empty_data(self):
        self.assertEqual(chunk_hashes(b""), [])

    def test_chunk_hashes_default_size(self):
        data = b"y" * (DEFAULT_CHUNK_SIZE * 2 + 5)
        hashes = chunk_hashes(data)
        self.assertEqual(len(hashes), 3)
        self.assertEqual(hashes[0], oracle_hash(b"y" * DEFAULT_CHUNK_SIZE))
        self.assertEqual(hashes[2], oracle_hash(b"y" * 5))

    def test_is_valid_hash(self):
        self.assertTrue(is_valid_hash(ABC_SHA256))
        self.assertTrue(is_valid_hash("0" * 64))
        for bad in ("", "abc", "0" * 63, "0" * 65, "A" * 64, "g" * 64,
                    ABC_SHA256.upper(), None, 42, b"0" * 64):
            self.assertFalse(is_valid_hash(bad), repr(bad))

    def test_verify_chunk_true_and_false(self):
        self.assertTrue(verify_chunk(b"abc", ABC_SHA256))
        self.assertTrue(verify_chunk(b"", EMPTY_SHA256))
        self.assertFalse(verify_chunk(b"abd", ABC_SHA256))
        self.assertFalse(verify_chunk(b"abc", EMPTY_SHA256))

    def test_verify_chunk_malformed_hash_is_false_not_raise(self):
        for bad in ("", "xyz", ABC_SHA256.upper(), ABC_SHA256[:-1],
                    ABC_SHA256 + "0", "z" * 64, None, 42, b"a" * 64):
            self.assertFalse(verify_chunk(b"abc", bad), repr(bad))


class MerkleRootTest(unittest.TestCase):
    def test_empty_root_is_domain_separated(self):
        # sha256(0x02): no chunk hash (not even the empty chunk's) is it.
        self.assertEqual(merkle_root([]), hashlib.sha256(b"\x02").hexdigest())
        self.assertNotEqual(merkle_root([]), EMPTY_SHA256)

    def test_one_leaf_root_is_the_leaf_node_not_the_leaf(self):
        (leaf,) = oracle_leaves(1)
        self.assertEqual(merkle_root([leaf]), oracle_leaf_node(leaf))
        self.assertNotEqual(merkle_root([leaf]), leaf)

    def test_two_leaves_hand_computed(self):
        a, b = oracle_leaves(2)
        expected = oracle_parent(oracle_leaf_node(a), oracle_leaf_node(b))
        self.assertEqual(merkle_root([a, b]), expected)

    def test_three_leaves_odd_padded_hand_computed(self):
        a, b, c = oracle_leaves(3)
        # Level 1: parent(la, lb), parent(lc, PAD) -- sentinel padding,
        # never duplication, so [a, b, c, c] roots differently.
        expected = oracle_parent(
            oracle_parent(oracle_leaf_node(a), oracle_leaf_node(b)),
            oracle_parent(oracle_leaf_node(c), ORACLE_PAD),
        )
        self.assertEqual(merkle_root([a, b, c]), expected)
        self.assertNotEqual(merkle_root([a, b, c]), merkle_root([a, b, c, c]))

    def test_five_leaves_hand_computed(self):
        a, b, c, d, e = oracle_leaves(5)
        la, lb, lc, ld, le = (oracle_leaf_node(x) for x in (a, b, c, d, e))
        # Level 1: ab, cd, parent(le, PAD). Level 2: parent(ab, cd),
        # parent(parent(le, PAD), PAD).
        ab, cd, ep = oracle_parent(la, lb), oracle_parent(lc, ld), oracle_parent(le, ORACLE_PAD)
        expected = oracle_parent(
            oracle_parent(ab, cd), oracle_parent(ep, ORACLE_PAD)
        )
        self.assertEqual(merkle_root([a, b, c, d, e]), expected)

    def test_order_matters(self):
        a, b = oracle_leaves(2)
        self.assertNotEqual(merkle_root([a, b]), merkle_root([b, a]))

    def test_malformed_hashes_raise_value_error(self):
        good = oracle_leaves(1)[0]
        for bad in (["xyz"], [good, "A" * 64], [None], "not-a-list", None, 42):
            with self.assertRaises(ValueError, msg=repr(bad)):
                merkle_root(bad)


class MerkleProofTest(unittest.TestCase):
    def test_single_leaf_proof_is_empty_and_verifies(self):
        (leaf,) = oracle_leaves(1)
        proof = merkle_proof([leaf], 0)
        self.assertEqual(proof, [])
        self.assertTrue(verify_proof(leaf, proof, merkle_root([leaf])))
        # The root itself is never its own member leaf.
        root = merkle_root([leaf])
        self.assertFalse(verify_proof(root, [], root))

    def test_two_leaf_proofs_exact_shape(self):
        a, b = oracle_leaves(2)
        self.assertEqual(
            merkle_proof([a, b], 0),
            [{"side": "right", "hash": oracle_leaf_node(b)}],
        )
        self.assertEqual(
            merkle_proof([a, b], 1),
            [{"side": "left", "hash": oracle_leaf_node(a)}],
        )

    def test_odd_last_leaf_sibling_is_padding_sentinel(self):
        a, b, c = oracle_leaves(3)
        proof = merkle_proof([a, b, c], 2)
        self.assertEqual(proof[0], {"side": "right", "hash": ORACLE_PAD})
        self.assertEqual(
            proof[1],
            {
                "side": "left",
                "hash": oracle_parent(oracle_leaf_node(a), oracle_leaf_node(b)),
            },
        )

    def test_every_index_verifies_for_many_sizes(self):
        for count in range(1, 18):
            leaves = oracle_leaves(count)
            root = merkle_root(leaves)
            for index, leaf in enumerate(leaves):
                proof = merkle_proof(leaves, index)
                self.assertTrue(
                    verify_proof(leaf, proof, root),
                    f"count={count} index={index}",
                )

    def test_proof_length_is_ceiling_log2(self):
        expected_lengths = {1: 0, 2: 1, 3: 2, 4: 2, 5: 3, 8: 3, 9: 4, 16: 4}
        for count, length in expected_lengths.items():
            leaves = oracle_leaves(count)
            for index in range(count):
                self.assertEqual(len(merkle_proof(leaves, index)), length)

    def test_proof_recomputed_by_hand_oracle(self):
        # Walk a proof manually with hashlib only and land on the root.
        leaves = oracle_leaves(5)
        for index, leaf in enumerate(leaves):
            current = oracle_leaf_node(leaf)
            for step in merkle_proof(leaves, index):
                if step["side"] == "left":
                    current = oracle_parent(step["hash"], current)
                else:
                    current = oracle_parent(current, step["hash"])
            self.assertEqual(current, merkle_root(leaves))

    def test_index_out_of_range_raises_value_error(self):
        leaves = oracle_leaves(3)
        for bad in (-1, 3, 100, "0", 1.0, None, True):
            with self.assertRaises(ValueError, msg=repr(bad)):
                merkle_proof(leaves, bad)
        with self.assertRaises(ValueError):
            merkle_proof([], 0)

    def test_malformed_hash_list_raises_value_error(self):
        with self.assertRaises(ValueError):
            merkle_proof(["nope"], 0)


class VerifyProofTest(unittest.TestCase):
    def setUp(self):
        self.leaves = oracle_leaves(5)
        self.root = merkle_root(self.leaves)
        self.proof = merkle_proof(self.leaves, 2)

    def test_valid_proof(self):
        self.assertTrue(verify_proof(self.leaves[2], self.proof, self.root))

    def test_wrong_leaf_fails(self):
        self.assertFalse(verify_proof(self.leaves[3], self.proof, self.root))

    def test_wrong_root_fails(self):
        other_root = merkle_root(oracle_leaves(4))
        self.assertFalse(verify_proof(self.leaves[2], self.proof, other_root))

    def test_tampered_sibling_fails(self):
        tampered = [dict(step) for step in self.proof]
        tampered[0]["hash"] = oracle_hash(b"forged")
        self.assertFalse(verify_proof(self.leaves[2], tampered, self.root))

    def test_flipped_side_fails(self):
        flipped = [dict(step) for step in self.proof]
        flipped[0]["side"] = "left" if flipped[0]["side"] == "right" else "right"
        self.assertFalse(verify_proof(self.leaves[2], flipped, self.root))

    def test_truncated_and_extended_proofs_fail(self):
        self.assertFalse(verify_proof(self.leaves[2], self.proof[:-1], self.root))
        extended = self.proof + [{"side": "right", "hash": self.leaves[0]}]
        self.assertFalse(verify_proof(self.leaves[2], extended, self.root))

    def test_empty_proof_never_works_for_multi_leaf_tree(self):
        self.assertFalse(verify_proof(self.leaves[2], [], self.root))
        # Not even presenting the root itself as the leaf.
        self.assertFalse(verify_proof(self.root, [], self.root))

    def test_leaf_count_and_index_binding(self):
        leaves = oracle_leaves(5)
        root = merkle_root(leaves)
        proof = merkle_proof(leaves, 4)  # odd last leaf: padding steps
        self.assertTrue(
            verify_proof(leaves[4], proof, root, leaf_count=5, index=4)
        )
        # Wrong tree size (depth), wrong position, empty tree, bad types.
        self.assertFalse(
            verify_proof(leaves[4], proof, root, leaf_count=4, index=4)
        )
        self.assertFalse(
            verify_proof(leaves[4], proof, root, leaf_count=9, index=4)
        )
        self.assertFalse(
            verify_proof(leaves[4], proof, root, leaf_count=5, index=3)
        )
        self.assertFalse(
            verify_proof(leaves[4], proof, root, leaf_count=0, index=0)
        )
        self.assertFalse(verify_proof(leaves[4], proof, root, leaf_count=True))
        self.assertFalse(verify_proof(leaves[4], proof, root, index=-1))
        # Padding forged into a non-padding slot is rejected by shape.
        forged = [dict(step) for step in merkle_proof(leaves, 0)]
        forged[0]["hash"] = ORACLE_PAD
        self.assertFalse(
            verify_proof(leaves[0], forged, root, leaf_count=5, index=0)
        )

    def test_malformed_inputs_are_false_not_raise(self):
        leaf, root = self.leaves[2], self.root
        cases = [
            ("xyz", self.proof, root),
            (leaf.upper(), self.proof, root),
            (None, self.proof, root),
            (leaf, self.proof, "xyz"),
            (leaf, self.proof, None),
            (leaf, None, root),
            (leaf, "not-a-list", root),
            (leaf, [{"side": "right"}], root),                    # missing hash
            (leaf, [{"hash": leaf}], root),                       # missing side
            (leaf, [{"side": "up", "hash": leaf}], root),         # bad side
            (leaf, [{"side": "right", "hash": "xyz"}], root),     # bad hash
            (leaf, [{"side": "right", "hash": leaf, "x": 1}], root),  # extra key
            (leaf, [("right", leaf)], root),                      # not a dict
            (leaf, [None], root),
        ]
        for bad_leaf, bad_proof, bad_root in cases:
            self.assertFalse(
                verify_proof(bad_leaf, bad_proof, bad_root),
                repr((bad_leaf, bad_proof, bad_root)),
            )


class MemoryChunkStoreTest(unittest.TestCase):
    def setUp(self):
        self.store = MemoryChunkStore()

    def test_put_get_roundtrip_and_hash_returned(self):
        digest = self.store.put(b"hello chunk")
        self.assertEqual(digest, oracle_hash(b"hello chunk"))
        self.assertEqual(self.store.get(digest), b"hello chunk")

    def test_put_empty_chunk(self):
        digest = self.store.put(b"")
        self.assertEqual(digest, EMPTY_SHA256)
        self.assertEqual(self.store.get(digest), b"")

    def test_put_is_idempotent(self):
        first = self.store.put(b"same")
        second = self.store.put(b"same")
        self.assertEqual(first, second)
        self.assertEqual(len(self.store), 1)

    def test_stored_copy_immune_to_caller_mutation(self):
        data = bytearray(b"mutable")
        digest = self.store.put(data)
        data[:] = b"changed"
        self.assertEqual(self.store.get(digest), b"mutable")

    def test_put_verified_accepts_match_rejects_mismatch(self):
        digest = oracle_hash(b"payload")
        self.assertEqual(self.store.put_verified(digest, b"payload"), digest)
        with self.assertRaises(ValueError):
            self.store.put_verified(digest, b"different")
        with self.assertRaises(ValueError):
            self.store.put_verified("not-a-hash", b"payload")

    def test_failed_put_verified_stores_nothing(self):
        digest = oracle_hash(b"payload")
        with self.assertRaises(ValueError):
            self.store.put_verified(digest, b"different")
        self.assertFalse(self.store.has(digest))
        self.assertEqual(len(self.store), 0)

    def test_get_missing_raises_key_error(self):
        with self.assertRaises(KeyError):
            self.store.get(oracle_hash(b"absent"))

    def test_get_malformed_raises_value_error(self):
        for bad in ("../secret", "", "A" * 64, None):
            with self.assertRaises(ValueError, msg=repr(bad)):
                self.store.get(bad)

    def test_has_and_contains(self):
        digest = self.store.put(b"here")
        self.assertTrue(self.store.has(digest))
        self.assertIn(digest, self.store)
        self.assertFalse(self.store.has(oracle_hash(b"absent")))
        self.assertFalse(self.store.has("../secret"))
        self.assertFalse(self.store.has(None))

    def test_missing_preserves_input_order(self):
        present = self.store.put(b"present")
        absent_a, absent_b = oracle_hash(b"a"), oracle_hash(b"b")
        self.assertEqual(
            self.store.missing([absent_a, present, absent_b]),
            [absent_a, absent_b],
        )
        self.assertEqual(self.store.missing([]), [])
        self.assertEqual(self.store.missing([present]), [])

    def test_missing_malformed_entry_raises_value_error(self):
        with self.assertRaises(ValueError):
            self.store.missing(["../secret"])

    def test_hashes_sorted_and_len(self):
        digests = [self.store.put(f"chunk-{i}".encode()) for i in range(10)]
        self.assertEqual(self.store.hashes(), sorted(digests))
        self.assertEqual(len(self.store), 10)

    def test_non_bytes_put_raises_value_error(self):
        with self.assertRaises(ValueError):
            self.store.put("text")


class FileChunkStoreTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "store"
        self.store = FileChunkStore(self.root)

    def test_root_created_including_parents(self):
        nested = Path(self.temp.name) / "a" / "b" / "c"
        FileChunkStore(nested)
        self.assertTrue(nested.is_dir())

    def test_put_get_roundtrip_file_named_by_hash(self):
        digest = self.store.put(b"on disk")
        self.assertEqual(digest, oracle_hash(b"on disk"))
        self.assertEqual((self.root / digest).read_bytes(), b"on disk")
        self.assertEqual(self.store.get(digest), b"on disk")

    def test_persistence_across_instances(self):
        digest = self.store.put(b"durable")
        reopened = FileChunkStore(self.root)
        self.assertTrue(reopened.has(digest))
        self.assertEqual(reopened.get(digest), b"durable")
        self.assertEqual(len(reopened), 1)
        self.assertEqual(reopened.hashes(), [digest])

    def test_put_verified_match_and_mismatch(self):
        digest = oracle_hash(b"payload")
        self.assertEqual(self.store.put_verified(digest, b"payload"), digest)
        with self.assertRaises(ValueError):
            self.store.put_verified(oracle_hash(b"other"), b"payload")
        self.assertFalse(self.store.has(oracle_hash(b"other")))

    def test_failed_put_verified_writes_no_file(self):
        digest = oracle_hash(b"payload")
        with self.assertRaises(ValueError):
            self.store.put_verified(digest, b"wrong bytes")
        self.assertEqual(list(self.root.iterdir()), [])

    def test_get_missing_raises_key_error(self):
        with self.assertRaises(KeyError):
            self.store.get(oracle_hash(b"absent"))

    def test_corruption_on_disk_raises_value_error_on_get(self):
        digest = self.store.put(b"original bytes")
        (self.root / digest).write_bytes(b"tampered bytes!")
        # Corrupt counts as absent, so a downloader refetches it.
        self.assertFalse(self.store.has(digest))
        self.assertEqual(self.store.missing([digest]), [digest])
        self.assertNotIn(digest, self.store.hashes())
        with self.assertRaises(ValueError):
            self.store.get(digest)

    def test_truncated_file_on_disk_raises_value_error(self):
        digest = self.store.put(b"a longer chunk body")
        path = self.root / digest
        path.write_bytes(path.read_bytes()[:4])
        with self.assertRaises(ValueError):
            self.store.get(digest)

    def test_put_heals_corrupted_file(self):
        digest = self.store.put(b"heal me")
        (self.root / digest).write_bytes(b"corrupt")
        self.assertEqual(self.store.put(b"heal me"), digest)
        self.assertEqual(self.store.get(digest), b"heal me")

    def test_path_traversal_rejected_everywhere(self):
        outside = Path(self.temp.name) / "secret.txt"
        outside.write_text("secret")
        attacks = [
            "../secret.txt",
            "../../etc/passwd",
            "..%2fsecret.txt",
            "/etc/passwd",
            "a" * 63 + "/",
            "." * 64,
            "",
        ]
        for attack in attacks:
            with self.assertRaises(ValueError, msg=attack):
                self.store.get(attack)
            with self.assertRaises(ValueError, msg=attack):
                self.store.put_verified(attack, b"data")
            self.assertFalse(self.store.has(attack), attack)
            with self.assertRaises(ValueError, msg=attack):
                self.store.missing([attack])
        # Nothing was read into the store and nothing escaped the root.
        self.assertEqual(len(self.store), 0)
        self.assertEqual(outside.read_text(), "secret")
        self.assertEqual(
            sorted(p.name for p in Path(self.temp.name).iterdir()),
            ["secret.txt", "store"],
        )

    def test_hashes_and_len_ignore_stray_files(self):
        digest = self.store.put(b"real chunk")
        (self.root / "README.txt").write_text("stray")
        (self.root / ".tmp-leftover").write_bytes(b"partial")
        (self.root / ("A" * 64)).write_bytes(b"uppercase name")
        self.assertEqual(self.store.hashes(), [digest])
        self.assertEqual(len(self.store), 1)

    def test_no_temp_files_left_after_put(self):
        for i in range(5):
            self.store.put(f"chunk {i}".encode())
        names = sorted(p.name for p in self.root.iterdir())
        self.assertEqual(names, self.store.hashes())
        self.assertTrue(all(is_valid_hash(name) for name in names))

    def test_missing_and_has(self):
        present = self.store.put(b"present")
        absent = oracle_hash(b"absent")
        self.assertTrue(self.store.has(present))
        self.assertIn(present, self.store)
        self.assertFalse(self.store.has(absent))
        self.assertEqual(self.store.missing([absent, present]), [absent])
        self.assertEqual(self.store.missing([]), [])

    def test_empty_chunk_roundtrip(self):
        digest = self.store.put(b"")
        self.assertEqual(digest, EMPTY_SHA256)
        self.assertEqual(self.store.get(digest), b"")

    def test_accepts_string_root(self):
        store = FileChunkStore(os.path.join(self.temp.name, "str-root"))
        digest = store.put(b"via string path")
        self.assertEqual(store.get(digest), b"via string path")


class EndToEndTest(unittest.TestCase):
    """Split -> store -> prove -> reassemble, the way a node would."""

    def test_full_flow_both_stores(self):
        rng = random.Random(7)
        data = bytes(rng.randrange(256) for _ in range(100_000))
        chunks = split_bytes(data, 4096)
        hashes = chunk_hashes(data, 4096)
        root = merkle_root(hashes)

        with tempfile.TemporaryDirectory() as temp:
            for store in (MemoryChunkStore(), FileChunkStore(Path(temp) / "s")):
                for chunk, digest in zip(chunks, hashes):
                    store.put_verified(digest, chunk)
                self.assertEqual(store.missing(hashes), [])
                rebuilt = b"".join(store.get(digest) for digest in hashes)
                self.assertEqual(rebuilt, data)
                for index, digest in enumerate(hashes):
                    proof = merkle_proof(hashes, index)
                    self.assertTrue(verify_proof(digest, proof, root))
                    self.assertTrue(verify_chunk(store.get(digest), digest))


if __name__ == "__main__":
    unittest.main()
