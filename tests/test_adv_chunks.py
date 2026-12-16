"""Adversarial tests for cypheraudio.chunks (Merkle tree and chunk stores).

Every test asserts the SECURE behavior, using hashlib directly as an
independent oracle. Failing tests are findings for the coordinator; they
must not be weakened to match current behavior.
"""

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import tracemalloc
import unittest
from pathlib import Path

from cypheraudio.chunks import (
    DEFAULT_CHUNK_SIZE,
    MAX_CHUNK_BYTES,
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

REPO_ROOT = Path(__file__).resolve().parents[1]


def oracle_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def oracle_parent(left: str, right: str) -> str:
    return hashlib.sha256(bytes.fromhex(left) + bytes.fromhex(right)).hexdigest()


def oracle_leaves(count: int) -> list[str]:
    return [oracle_hash(f"chunk-{i}".encode()) for i in range(count)]


def run_child(code: str, timeout: float = 3.0) -> subprocess.CompletedProcess:
    """Run a snippet that must refuse promptly; a hang is a failure."""
    try:
        return subprocess.run(
            [sys.executable, "-c", code],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise AssertionError(
            f"operation did not refuse within {timeout}s (hang / unbounded read)"
        ) from None


class MerkleForgeryTest(unittest.TestCase):
    def test_root_itself_is_not_a_leaf_of_multi_leaf_tree(self):
        # An empty proof must not let anyone claim the root as a member
        # chunk of a tree that has several leaves. Membership proofs have
        # to be bound to the tree size / expected depth somehow.
        leaves = oracle_leaves(4)
        root = merkle_root(leaves)
        self.assertNotIn(root, leaves)
        self.assertFalse(verify_proof(root, [], root))

    def test_internal_node_is_not_a_leaf(self):
        # Leaf/node confusion: without domain separation, the parent of
        # leaves 0 and 1 can be presented as a "leaf" with a truncated
        # proof. Worse, a 64-byte chunk made of the two child hashes
        # hashes exactly to that internal node, so the forged chunk is
        # real, storable data that was never in the original sequence.
        leaves = oracle_leaves(4)
        root = merkle_root(leaves)
        internal = oracle_parent(leaves[0], leaves[1])
        forged_chunk = bytes.fromhex(leaves[0]) + bytes.fromhex(leaves[1])
        self.assertEqual(oracle_hash(forged_chunk), internal)
        truncated = [{"side": "right", "hash": oracle_parent(leaves[2], leaves[3])}]
        self.assertFalse(verify_proof(internal, truncated, root))

    def test_duplicating_last_leaf_must_change_root(self):
        # Classic duplicate-last-node ambiguity: [a, b, c] and
        # [a, b, c, c] must not share a root, or a chapter identity
        # based on the root silently accepts an appended duplicate chunk.
        a, b, c = oracle_leaves(3)
        self.assertNotEqual(merkle_root([a, b, c]), merkle_root([a, b, c, c]))

    def test_empty_tree_has_no_member_leaf(self):
        # The empty tree must not verify the empty chunk as a member.
        empty_root = merkle_root([])
        self.assertFalse(verify_proof(oracle_hash(b""), [], empty_root))
        self.assertNotEqual(empty_root, oracle_hash(b""))

    def test_absurdly_deep_proof_rejected(self):
        # A proof deeper than any plausible tree (2**100 leaves) is a
        # forgery / CPU-exhaustion attempt and must be refused, even if
        # the hash chain is internally consistent.
        leaf = oracle_hash(b"leaf")
        sibling = oracle_hash(b"sibling")
        current = leaf
        proof = []
        for _ in range(100):
            proof.append({"side": "right", "hash": sibling})
            current = oracle_parent(current, sibling)
        self.assertFalse(verify_proof(leaf, proof, current))

    def test_legit_proofs_verify_for_many_sizes(self):
        for count in range(1, 18):
            leaves = oracle_leaves(count)
            root = merkle_root(leaves)
            for index, leaf in enumerate(leaves):
                self.assertTrue(
                    verify_proof(leaf, merkle_proof(leaves, index), root),
                    f"count={count} index={index}",
                )

    def test_proof_for_other_index_or_leaf_rejected(self):
        leaves = oracle_leaves(8)
        root = merkle_root(leaves)
        proof = merkle_proof(leaves, 2)
        self.assertFalse(verify_proof(leaves[3], proof, root))
        self.assertFalse(verify_proof(leaves[2], merkle_proof(leaves, 3), root))
        swapped = leaves[:]
        swapped[2], swapped[3] = swapped[3], swapped[2]
        self.assertNotEqual(merkle_root(swapped), root)
        self.assertFalse(verify_proof(leaves[2], proof, merkle_root(swapped)))

    def test_tampered_proof_steps_rejected(self):
        leaves = oracle_leaves(8)
        root = merkle_root(leaves)
        proof = merkle_proof(leaves, 5)
        flipped = [dict(step) for step in proof]
        flipped[0]["side"] = "left" if flipped[0]["side"] == "right" else "right"
        self.assertFalse(verify_proof(leaves[5], flipped, root))
        substituted = [dict(step) for step in proof]
        substituted[0]["hash"] = oracle_hash(b"attacker chunk")
        self.assertFalse(verify_proof(leaves[5], substituted, root))
        self.assertFalse(verify_proof(leaves[5], proof[:-1], root))
        extended = proof + [{"side": "right", "hash": leaves[0]}]
        self.assertFalse(verify_proof(leaves[5], extended, root))
        self.assertFalse(verify_proof(leaves[5], list(reversed(proof)), root))

    def test_malformed_proof_inputs_return_false_not_raise(self):
        leaves = oracle_leaves(4)
        root = merkle_root(leaves)
        proof = merkle_proof(leaves, 1)
        bad_cases = [
            (leaves[1].upper(), proof, root),
            (leaves[1], proof, root.upper()),
            (leaves[1], proof, "0" * 63),
            (None, proof, root),
            (leaves[1], None, root),
            (leaves[1], "proof", root),
            (leaves[1], [{"side": "right"}], root),
            (leaves[1], [{"side": "right", "hash": leaves[0], "x": 1}], root),
            (leaves[1], [{"side": "RIGHT", "hash": leaves[0]}], root),
            (leaves[1], [{"side": "right", "hash": leaves[0].upper()}], root),
            (leaves[1], [{"side": True, "hash": leaves[0]}], root),
            (leaves[1], [("right", leaves[0])], root),
            (leaves[1], [None], root),
            (bytes.fromhex(leaves[1]), proof, root),
        ]
        for leaf, bad_proof, bad_root in bad_cases:
            self.assertFalse(verify_proof(leaf, bad_proof, bad_root), repr(bad_proof))

    def test_merkle_inputs_not_mutated_and_index_checked(self):
        leaves = oracle_leaves(3)
        snapshot = list(leaves)
        merkle_root(leaves)
        merkle_proof(leaves, 2)
        self.assertEqual(leaves, snapshot)
        for bad_index in (-1, 3, True, 1.0, "0", None):
            with self.assertRaises(ValueError):
                merkle_proof(leaves, bad_index)
        with self.assertRaises(ValueError):
            merkle_proof([], 0)
        for bad in ("abc", b"abc", [leaves[0].upper()], [None], [123], None):
            with self.assertRaises(ValueError):
                merkle_root(bad)


class HashAndSplitTest(unittest.TestCase):
    def test_is_valid_hash_strict(self):
        good = oracle_hash(b"x")
        self.assertTrue(is_valid_hash(good))
        for bad in (
            good.upper(),
            good[:-1],
            good + "0",
            "g" * 64,
            good + "\n",
            good[:32] + "\x00" + good[33:],
            "../" + good[3:],
            "",
            None,
            123,
            bytes.fromhex(good),
            "ａ" * 64,  # fullwidth lookalikes
        ):
            self.assertFalse(is_valid_hash(bad), repr(bad))

    def test_chunk_substitution_rejected(self):
        data = b"original audio bytes"
        digest = oracle_hash(data)
        self.assertTrue(verify_chunk(data, digest))
        flipped = bytes([data[0] ^ 1]) + data[1:]
        for substituted in (flipped, data[:-1], data + b"!", b"", data.upper()):
            self.assertFalse(verify_chunk(substituted, digest))
        self.assertFalse(verify_chunk(data, digest.upper()))
        self.assertFalse(verify_chunk(data, oracle_hash(b"other")))

    def test_split_roundtrip_and_boundaries(self):
        for size in (0, 1, 255, 256, 257, 100_000):
            data = bytes(i % 251 for i in range(size))
            pieces = split_bytes(data, 256)
            self.assertEqual(b"".join(pieces), data)
            self.assertTrue(all(0 < len(p) <= 256 for p in pieces) or size == 0)
            self.assertEqual(
                chunk_hashes(data, 256), [oracle_hash(p) for p in pieces]
            )

    def test_split_larger_than_one_chunk_cap(self):
        # Splitting is how a whole chapter becomes chunks: data larger
        # than the per-chunk cap must split into capped chunks, not be
        # refused outright (a normal audio chapter exceeds 4 MiB).
        data = b"\x07" * (MAX_CHUNK_BYTES + 1)
        pieces = split_bytes(data)
        self.assertEqual(b"".join(pieces), data)
        self.assertTrue(all(len(p) <= DEFAULT_CHUNK_SIZE for p in pieces))
        self.assertEqual(len(chunk_hashes(data)), len(pieces))

    def test_split_rejects_bad_chunk_sizes_and_types(self):
        for bad_size in (0, -1, True, False, 1.5, "256", None, float("inf")):
            with self.assertRaises(ValueError):
                split_bytes(b"data", bad_size)
        for bad_data in ("data", 123, None, [b"data"]):
            with self.assertRaises(ValueError):
                split_bytes(bad_data)
        # A huge declared chunk size over small data is harmless.
        self.assertEqual(split_bytes(b"abc", 10**18), [b"abc"])

    def test_oversized_chunk_rejected_everywhere(self):
        huge = b"\x00" * (MAX_CHUNK_BYTES + 1)
        with self.assertRaises(ValueError):
            hash_bytes(huge)
        with self.assertRaises(ValueError):
            verify_chunk(huge, oracle_hash(b"x"))


class StoreTestBase:
    """Mixin: shared store attacks, run via the concrete subclasses."""
    def make_store(self):
        raise NotImplementedError

    def test_put_verified_mismatch_stores_nothing(self):
        store = self.make_store()
        wanted = oracle_hash(b"wanted")
        with self.assertRaises(ValueError):
            store.put_verified(wanted, b"substituted bytes")
        self.assertFalse(store.has(wanted))
        self.assertEqual(store.missing([wanted]), [wanted])
        with self.assertRaises((KeyError, ValueError)):
            store.get(wanted)

    def test_put_verified_mismatch_preserves_existing(self):
        store = self.make_store()
        digest = store.put(b"genuine")
        with self.assertRaises(ValueError):
            store.put_verified(digest, b"forged replacement")
        self.assertEqual(store.get(digest), b"genuine")

    def test_oversized_put_rejected_and_store_unchanged(self):
        store = self.make_store()
        keep = store.put(b"keep me")
        huge = b"\x01" * (MAX_CHUNK_BYTES + 1)
        with self.assertRaises(ValueError):
            store.put(huge)
        with self.assertRaises(ValueError):
            store.put_verified(oracle_hash(b"x"), huge)
        self.assertEqual(store.hashes(), [keep])
        self.assertEqual(store.get(keep), b"keep me")

    def test_path_traversal_hashes_never_accepted(self):
        store = self.make_store()
        good = oracle_hash(b"x")
        attacks = [
            "../secret",
            "..\\secret",
            "/etc/passwd",
            good[:32] + "/" + good[32:],
            good + "/../" + good,
            "." * 64,
            good.upper(),
            good + "\x00",
            "",
            None,
            123,
        ]
        for attack in attacks:
            self.assertFalse(store.has(attack), repr(attack))
            with self.assertRaises(ValueError):
                store.get(attack)
            with self.assertRaises(ValueError):
                store.put_verified(attack, b"x")
            with self.assertRaises(ValueError):
                store.missing([attack])

    def test_duplicate_put_dedupes_and_missing_keeps_order(self):
        store = self.make_store()
        first = store.put(b"same chunk")
        self.assertEqual(store.put(b"same chunk"), first)
        self.assertEqual(len(store), 1)
        absent_a, absent_b = oracle_hash(b"a"), oracle_hash(b"b")
        self.assertEqual(
            store.missing([absent_b, first, absent_a, absent_b]),
            [absent_b, absent_a, absent_b],
        )
        self.assertEqual(store.missing([]), [])

    def test_mutable_input_copied_at_put(self):
        store = self.make_store()
        buffer = bytearray(b"mutable audio")
        digest = store.put(buffer)
        buffer[:] = b"tampered!!!!!"
        self.assertEqual(store.get(digest), b"mutable audio")
        view_source = bytearray(b"view audio")
        digest2 = store.put(memoryview(view_source))
        view_source[:] = b"tampered!!"
        self.assertEqual(store.get(digest2), b"view audio")
        self.assertIsInstance(store.get(digest), bytes)

    def test_empty_chunk_roundtrip(self):
        store = self.make_store()
        digest = store.put(b"")
        self.assertEqual(digest, oracle_hash(b""))
        self.assertEqual(store.get(digest), b"")


class MemoryStoreTest(StoreTestBase, unittest.TestCase):
    def make_store(self):
        return MemoryChunkStore()


class FileStoreTest(StoreTestBase, unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "store"
        self.store = FileChunkStore(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def make_store(self):
        return self.store

    def test_traversal_writes_nothing_outside_root(self):
        outside = Path(self.temp.name) / "secret"
        outside.write_bytes(b"do not touch")
        for attack in ("../secret", "..%2fsecret", "/etc/passwd"):
            with self.assertRaises(ValueError):
                self.store.put_verified(attack, b"pwned")
            with self.assertRaises(ValueError):
                self.store.get(attack)
        self.assertEqual(outside.read_bytes(), b"do not touch")
        self.assertEqual(sorted(os.listdir(self.temp.name)), ["secret", "store"])

    def test_corrupt_on_disk_rejected_and_not_reported_present(self):
        # A corrupted/truncated chunk must not count as present: if
        # has()/missing()/hashes() claim it, no downloader will ever
        # refetch it and playback fails forever on that chunk.
        digest = self.store.put(b"genuine audio chunk")
        (self.root / digest).write_bytes(b"truncated")
        with self.assertRaises(ValueError):
            self.store.get(digest)
        self.assertFalse(self.store.has(digest))
        self.assertEqual(self.store.missing([digest]), [digest])
        self.assertNotIn(digest, self.store.hashes())

    def test_put_self_heals_corrupt_file(self):
        digest = self.store.put(b"genuine audio chunk")
        (self.root / digest).write_bytes(b"corrupt")
        self.assertEqual(self.store.put(b"genuine audio chunk"), digest)
        self.assertEqual(self.store.get(digest), b"genuine audio chunk")

    def test_leftover_temp_and_foreign_files_ignored(self):
        digest = self.store.put(b"real")
        (self.root / ".tmp-abandoned").write_bytes(b"partial write")
        (self.root / "README").write_bytes(b"foreign")
        (self.root / oracle_hash(b"ghost").upper()).write_bytes(b"foreign")
        self.assertEqual(self.store.hashes(), [digest])
        self.assertEqual(len(self.store), 1)

    def test_symlink_chunk_write_does_not_follow_to_target(self):
        outside = Path(self.temp.name) / "victim"
        outside.write_bytes(b"victim contents")
        digest = oracle_hash(b"incoming chunk")
        os.symlink(outside, self.root / digest)
        self.assertEqual(self.store.put(b"incoming chunk"), digest)
        self.assertEqual(outside.read_bytes(), b"victim contents")
        self.assertFalse((self.root / digest).is_symlink())
        self.assertEqual(self.store.get(digest), b"incoming chunk")

    def test_broken_symlink_treated_as_absent_and_replaced(self):
        digest = oracle_hash(b"incoming chunk")
        os.symlink(self.root / "nowhere", self.root / digest)
        self.assertFalse(self.store.has(digest))
        with self.assertRaises((KeyError, ValueError)):
            self.store.get(digest)
        self.store.put(b"incoming chunk")
        self.assertEqual(self.store.get(digest), b"incoming chunk")

    def test_symlink_loop_refused_with_plain_error(self):
        digest = oracle_hash(b"loop")
        os.symlink(self.root / digest, self.root / digest)
        self.assertFalse(self.store.has(digest))
        with self.assertRaises((KeyError, ValueError)):
            self.store.get(digest)

    def test_directory_named_like_hash_refused_plainly(self):
        digest = oracle_hash(b"blocked chunk")
        (self.root / digest).mkdir()
        self.assertFalse(self.store.has(digest))
        self.assertEqual(self.store.missing([digest]), [digest])
        with self.assertRaises((KeyError, ValueError)):
            self.store.get(digest)
        try:
            self.store.put(b"blocked chunk")
        except ValueError:
            pass  # A plain refusal is acceptable.
        else:
            self.assertEqual(self.store.get(digest), b"blocked chunk")

    def test_get_symlink_to_endless_device_refused_promptly(self):
        # A planted symlink to an endless device must not make get()
        # read forever / exhaust memory on a cheap phone.
        digest = oracle_hash(b"endless")
        os.symlink("/dev/zero", self.root / digest)
        code = (
            "from cypheraudio.chunks import FileChunkStore\n"
            f"store = FileChunkStore({str(self.root)!r})\n"
            "try:\n"
            f"    store.get({digest!r})\n"
            "except (KeyError, ValueError):\n"
            "    print('REFUSED')\n"
        )
        result = run_child(code)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("REFUSED", result.stdout)

    def test_get_fifo_refused_promptly(self):
        digest = oracle_hash(b"fifo chunk")
        os.mkfifo(self.root / digest)
        code = (
            "from cypheraudio.chunks import FileChunkStore\n"
            f"store = FileChunkStore({str(self.root)!r})\n"
            "try:\n"
            f"    store.get({digest!r})\n"
            "except (KeyError, ValueError):\n"
            "    print('REFUSED')\n"
        )
        result = run_child(code)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("REFUSED", result.stdout)

    def test_get_huge_planted_file_not_loaded_into_memory(self):
        # Size must be checked before reading: a planted 32 MiB file
        # under a hash name must be refused without allocating it all.
        digest = oracle_hash(b"small")
        with open(self.root / digest, "wb") as handle:
            handle.truncate(32 * 1024 * 1024)
        tracemalloc.start()
        try:
            with self.assertRaises(ValueError):
                self.store.get(digest)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        self.assertLess(peak, 8 * 1024 * 1024)

    def test_put_over_huge_planted_file_not_loaded_into_memory(self):
        digest = oracle_hash(b"small replacement")
        with open(self.root / digest, "wb") as handle:
            handle.truncate(32 * 1024 * 1024)
        tracemalloc.start()
        try:
            self.assertEqual(self.store.put(b"small replacement"), digest)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        self.assertLess(peak, 8 * 1024 * 1024)
        self.assertEqual(self.store.get(digest), b"small replacement")

    def test_deleted_root_behaves_like_empty_store(self):
        digest = self.store.put(b"gone soon")
        shutil.rmtree(self.root)
        self.assertFalse(self.store.has(digest))
        self.assertEqual(self.store.missing([digest]), [digest])
        self.assertEqual(self.store.hashes(), [])
        with self.assertRaises((KeyError, ValueError)):
            self.store.get(digest)

    def test_stored_files_not_world_readable(self):
        digest = self.store.put(b"private listening")
        mode = os.stat(self.root / digest).st_mode & 0o777
        self.assertEqual(mode & 0o077, 0)


if __name__ == "__main__":
    unittest.main()
