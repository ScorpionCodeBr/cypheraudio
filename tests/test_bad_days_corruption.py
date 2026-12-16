"""Bad-days corruption suite (denominator slice 15, emulated).

Emulated bad days only -- no physical hardware, no real network beyond
loopback: bit-flipped, truncated, appended and swapped chunks; corrupted
bundles whose import must fail without partial state; tampered signed
catalogs and manifests that must be rejected.

Oracles are independent of the code under test where it matters: chunk
and work identities are recomputed here with hashlib over the canonical
JSON formula from docs/spec-v1.md (NFC-normalized strings and keys,
integral floats encoded as ints, recursively), and Merkle roots are
recomputed here from the domain-separated spec (leaf node
sha256(0x00 || leaf), internal node sha256(0x01 || left || right),
empty tree sha256(0x02), odd levels padded with the sha256(0x03)
sentinel instead of duplicating the last node). Nothing here asks a
module to grade its own homework.
"""

import contextlib
import copy
import hashlib
import http.server
import io
import json
import tempfile
import threading
import unicodedata
import unittest
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from cypheraudio.bundle import export_bundle, import_bundle
from cypheraudio.catalog import CatalogEntry, Collection, SignedCatalog
from cypheraudio.chunks import (
    FileChunkStore,
    MemoryChunkStore,
    merkle_proof,
    merkle_root,
    verify_chunk,
    verify_proof,
)
from cypheraudio.cli import main as cli_main
from cypheraudio.manifest import WorkManifest
from cypheraudio.node import NodeStore, fetch_chunk, make_server
from cypheraudio.signing import generate_keypair, verify as signing_verify


# ---------------------------------------------------------------------------
# Independent oracles and fixtures
# ---------------------------------------------------------------------------


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonicalize(obj):
    """Declared canonical form, implemented here from the spec.

    Recursively: strings and object keys are NFC-normalized, and
    integral floats become ints (so 10.0 and 10 -- and -0.0 and 0 --
    are the same identity, not two spellings of one work). Booleans
    stay booleans even though bool subclasses int.
    """
    if obj is None or isinstance(obj, bool):
        return obj
    if isinstance(obj, float):
        return int(obj) if obj.is_integer() else obj
    if isinstance(obj, str):
        return unicodedata.normalize("NFC", obj)
    if isinstance(obj, list):
        return [_canonicalize(item) for item in obj]
    if isinstance(obj, dict):
        return {
            unicodedata.normalize("NFC", key): _canonicalize(value)
            for key, value in obj.items()
        }
    return obj


def canonical(obj) -> bytes:
    """Canonical JSON exactly as docs/spec-v1.md spells it."""
    return json.dumps(
        _canonicalize(obj),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def work_id_oracle(manifest_dict: dict) -> str:
    return sha(canonical(manifest_dict))


def merkle_oracle(hashes: list) -> str:
    """Domain-separated Merkle root, recomputed from the spec."""
    if not hashes:
        return sha(b"\x02")  # empty tree
    level = [sha(b"\x00" + bytes.fromhex(leaf)) for leaf in hashes]
    sentinel = sha(b"\x03")  # odd-level padding, never a duplicated node
    while len(level) > 1:
        if len(level) % 2 == 1:
            level.append(sentinel)
        level = [
            sha(
                b"\x01"
                + bytes.fromhex(level[i])
                + bytes.fromhex(level[i + 1])
            )
            for i in range(0, len(level), 2)
        ]
    return level[0]


def flip_bit(data: bytes, position: int = 0, bit: int = 0) -> bytes:
    mutated = bytearray(data)
    mutated[position] ^= 1 << bit
    return bytes(mutated)


def flip_hex_char(hex_text: str, position: int = 0) -> str:
    replacement = "0" if hex_text[position] != "0" else "1"
    return hex_text[:position] + replacement + hex_text[position + 1 :]


CHUNK_A = b"chapter one, first audio chunk. " * 8
CHUNK_B = b"chapter one, second audio chunk, a bit longer. " * 8
CHUNK_C = b"chapter two audio chunk. " * 5
HASH_A, HASH_B, HASH_C = sha(CHUNK_A), sha(CHUNK_B), sha(CHUNK_C)
CHUNKS = {HASH_A: CHUNK_A, HASH_B: CHUNK_B, HASH_C: CHUNK_C}
TRANSCRIPT_1 = "WEBVTT\n\n00:00.000 --> 00:02.000\nConhecimento livre.\n"


def make_manifest_dict() -> dict:
    return {
        "title": "Conhecimento Livre",
        "author": "Example Author",
        "language": "pt-BR",
        "license": "public domain",
        "description": "Bad-days fixture work.",
        "created_at": "2026-01-01T00:00:00Z",
        "chapters": [
            {
                "id": "chapter-1",
                "title": "One",
                "start_seconds": 0.0,
                "duration_seconds": 10.0,
                "chunk_hashes": [HASH_A, HASH_B],
                "size_bytes": len(CHUNK_A) + len(CHUNK_B),
                "language": "pt-BR",
                "transcript_hash": sha(TRANSCRIPT_1.encode("utf-8")),
            },
            {
                "id": "chapter-2",
                "title": "Two",
                "start_seconds": 10.0,
                "duration_seconds": 5.0,
                "chunk_hashes": [HASH_C],
                "size_bytes": len(CHUNK_C),
                "language": "pt-BR",
                "transcript_hash": None,
            },
        ],
    }


def make_signed_catalog(manifest_dict: dict):
    """Return (catalog, private_hex, public_hex) with a valid signature."""
    private_hex, public_hex = generate_keypair(bytes(range(32)))
    work_id = work_id_oracle(manifest_dict)
    entry = CatalogEntry(
        work_id=work_id,
        title=manifest_dict["title"],
        author=manifest_dict["author"],
        language="pt-BR",
        license="public domain",
        total_size_bytes=len(CHUNK_A) + len(CHUNK_B) + len(CHUNK_C),
        chapter_count=2,
        manifest_hash=work_id,
    )
    catalog = SignedCatalog(
        curator_name="Curator Example",
        public_key=public_hex,
        entries=[entry],
        collections=[
            Collection(
                name="Classics",
                description="Public-domain works",
                work_ids=[work_id],
            )
        ],
        issued_at="2026-01-01T00:00:00Z",
    )
    catalog.sign(private_hex)
    return catalog, private_hex, public_hex


def snapshot_files(root: Path) -> dict:
    """Map every file under root (relative path -> content hash)."""
    if not root.exists():
        return {}
    return {
        str(path.relative_to(root)): sha(path.read_bytes())
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


class BadDaysTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.manifest = make_manifest_dict()

    def write_bundle(self, name="work.vox.zip", manifest=None, chunks=None,
                     catalog_dict=None, transcripts=None) -> Path:
        path = self.dir / name
        export_bundle(
            path,
            self.manifest if manifest is None else manifest,
            CHUNKS if chunks is None else chunks,
            catalog_dict=catalog_dict,
            transcripts={"chapter-1": TRANSCRIPT_1}
            if transcripts is None
            else transcripts,
        )
        return path

    def write_raw_bundle(self, name="work.vox.zip", manifest=None,
                         chunks=None, catalog_dict=None,
                         transcripts=None) -> Path:
        """Write bundle zip entries directly, bypassing export_bundle.

        Export now applies the same verification as import, so a
        dishonest bundle (forged transcript, lying size, tampered
        catalog, invalid manifest) can no longer be minted through it;
        a hostile sender's file is exactly these raw entries, and the
        import side is what must refuse them.
        """
        manifest = self.manifest if manifest is None else manifest
        chunks = CHUNKS if chunks is None else chunks
        transcripts = (
            {"chapter-1": TRANSCRIPT_1} if transcripts is None else transcripts
        )
        bundle = {
            "format": "cypheraudio-bundle/1",
            "created_at": "2026-01-01T00:00:00Z",
            "manifest": manifest,
            "catalog": catalog_dict,
            "chunk_hashes": list(chunks),
        }
        path = self.dir / name
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr("bundle.json", json.dumps(bundle).encode("utf-8"))
            for chunk_hash, data in chunks.items():
                z.writestr(f"chunks/{chunk_hash}", data)
            for chapter_id, text in transcripts.items():
                z.writestr(
                    f"transcript/{chapter_id}.vtt", text.encode("utf-8")
                )
        return path

    def rewrite_bundle(self, path: Path, transform) -> Path:
        """Rewrite a bundle zip, letting transform edit (name, bytes) pairs."""
        with zipfile.ZipFile(path) as archive:
            entries = [(name, archive.read(name)) for name in archive.namelist()]
        entries = transform(entries)
        with zipfile.ZipFile(path, "w") as archive:
            for name, data in entries:
                archive.writestr(name, data)
        return path

    def make_node_root(self, name="node") -> Path:
        """A pre-existing node directory with content that must survive."""
        root = self.dir / name
        (root / "chunks").mkdir(parents=True)
        (root / "manifests").mkdir()
        (root / "keep.txt").write_text("pre-existing listener data\n",
                                        encoding="utf-8")
        return root

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli_main(list(argv))
        return code, out.getvalue(), err.getvalue()


# ---------------------------------------------------------------------------
# Chunks: bit-flipped, truncated, appended, swapped
# ---------------------------------------------------------------------------


class TestChunkCorruption(BadDaysTestCase):
    def test_honest_chunk_verifies_against_oracle(self):
        self.assertTrue(verify_chunk(CHUNK_A, sha(CHUNK_A)))

    def test_every_bit_flip_in_first_byte_rejected(self):
        for bit in range(8):
            with self.subTest(bit=bit):
                self.assertFalse(verify_chunk(flip_bit(CHUNK_A, 0, bit), HASH_A))

    def test_bit_flips_at_start_middle_and_end_rejected(self):
        for position in (0, len(CHUNK_A) // 2, len(CHUNK_A) - 1):
            with self.subTest(position=position):
                self.assertFalse(
                    verify_chunk(flip_bit(CHUNK_A, position, 3), HASH_A)
                )

    def test_truncated_chunk_rejected(self):
        for cut in (len(CHUNK_A) - 1, len(CHUNK_A) // 2, 1, 0):
            with self.subTest(cut=cut):
                self.assertFalse(verify_chunk(CHUNK_A[:cut], HASH_A))

    def test_appended_byte_rejected(self):
        self.assertFalse(verify_chunk(CHUNK_A + b"\x00", HASH_A))
        self.assertFalse(verify_chunk(b"\x00" + CHUNK_A, HASH_A))

    def test_swapped_chunks_rejected_at_each_position(self):
        # Each chunk is intact audio, just in the other's place: the
        # hash each position expects must refuse the other's bytes.
        self.assertFalse(verify_chunk(CHUNK_B, HASH_A))
        self.assertFalse(verify_chunk(CHUNK_A, HASH_B))
        # And the reassembled chapter is a different byte string.
        self.assertNotEqual(sha(CHUNK_B + CHUNK_A), sha(CHUNK_A + CHUNK_B))

    def test_tampered_expected_hash_rejected(self):
        self.assertFalse(verify_chunk(CHUNK_A, flip_hex_char(HASH_A)))
        self.assertFalse(verify_chunk(CHUNK_A, HASH_A.upper()))
        self.assertFalse(verify_chunk(CHUNK_A, HASH_A[:-1]))

    def test_memory_store_refuses_corrupt_and_keeps_good(self):
        store = MemoryChunkStore()
        with self.assertRaises(ValueError):
            store.put_verified(HASH_A, flip_bit(CHUNK_A))
        self.assertFalse(store.has(HASH_A))
        self.assertEqual(len(store), 0)

        store.put_verified(HASH_A, CHUNK_A)
        with self.assertRaises(ValueError):
            store.put_verified(HASH_A, CHUNK_A[:-1])  # truncated re-put
        with self.assertRaises(ValueError):
            store.put_verified(HASH_A, CHUNK_B)  # swapped re-put
        self.assertEqual(store.get(HASH_A), CHUNK_A)  # good copy untouched

    def test_file_store_on_disk_corruption_detected_and_heals(self):
        store = FileChunkStore(self.dir / "file-store")
        store.put_verified(HASH_A, CHUNK_A)
        stored = self.dir / "file-store" / HASH_A
        stored.write_bytes(flip_bit(stored.read_bytes(), 5))
        with self.assertRaises(ValueError):
            store.get(HASH_A)
        # Re-storing the verified bytes repairs the corrupted file.
        store.put_verified(HASH_A, CHUNK_A)
        self.assertEqual(store.get(HASH_A), CHUNK_A)

    def test_file_store_truncated_on_disk_detected(self):
        store = FileChunkStore(self.dir / "file-store")
        store.put_verified(HASH_B, CHUNK_B)
        stored = self.dir / "file-store" / HASH_B
        stored.write_bytes(CHUNK_B[: len(CHUNK_B) // 2])
        with self.assertRaises(ValueError):
            store.get(HASH_B)

    def test_node_store_refuses_swapped_and_detects_disk_corruption(self):
        store = NodeStore(self.dir / "node-store")
        with self.assertRaises(ValueError):
            store.put_chunk(HASH_A, CHUNK_B)
        self.assertFalse(store.has_chunk(HASH_A))

        store.put_chunk(HASH_A, CHUNK_A)
        chunk_file = self.dir / "node-store" / "chunks" / HASH_A
        chunk_file.write_bytes(CHUNK_A[:-10])  # truncated at rest
        with self.assertRaises(ValueError):
            store.get_chunk(HASH_A)

    def test_merkle_root_matches_oracle_and_swap_changes_it(self):
        hashes = [HASH_A, HASH_B, HASH_C]
        self.assertEqual(merkle_root(hashes), merkle_oracle(hashes))
        swapped = [HASH_B, HASH_A, HASH_C]
        self.assertEqual(merkle_root(swapped), merkle_oracle(swapped))
        self.assertNotEqual(merkle_root(swapped), merkle_root(hashes))
        # Domain separation: the empty tree and a single leaf root to
        # their own oracle values, and sentinel padding means
        # appending a duplicate of the last leaf changes the root
        # (duplication padding would have made them collide).
        self.assertEqual(merkle_root([]), merkle_oracle([]))
        self.assertEqual(merkle_root([HASH_A]), merkle_oracle([HASH_A]))
        self.assertNotEqual(merkle_root([HASH_A]), HASH_A)
        duplicated = hashes + [HASH_C]
        self.assertEqual(merkle_root(duplicated), merkle_oracle(duplicated))
        self.assertNotEqual(merkle_root(duplicated), merkle_root(hashes))

    def test_merkle_proof_tampering_rejected(self):
        hashes = [HASH_A, HASH_B, HASH_C]
        root = merkle_oracle(hashes)
        proof = merkle_proof(hashes, 0)
        self.assertTrue(verify_proof(HASH_A, proof, root))

        tampered_sibling = copy.deepcopy(proof)
        tampered_sibling[0]["hash"] = flip_hex_char(tampered_sibling[0]["hash"])
        self.assertFalse(verify_proof(HASH_A, tampered_sibling, root))

        flipped_side = copy.deepcopy(proof)
        flipped_side[0]["side"] = (
            "left" if flipped_side[0]["side"] == "right" else "right"
        )
        self.assertFalse(verify_proof(HASH_A, flipped_side, root))

        self.assertFalse(verify_proof(HASH_A, proof[:-1], root))  # truncated
        self.assertFalse(verify_proof(HASH_B, proof, root))  # wrong leaf
        self.assertFalse(verify_proof(HASH_A, proof, flip_hex_char(root)))

    def test_node_http_serves_500_not_corrupted_chunk(self):
        store = NodeStore(self.dir / "http-node")
        store.put_chunk(HASH_A, CHUNK_A)
        chunk_file = self.dir / "http-node" / "chunks" / HASH_A
        chunk_file.write_bytes(flip_bit(CHUNK_A, 2))

        server = make_server(store)
        thread = threading.Thread(
            target=lambda: server.serve_forever(poll_interval=0.05),
            daemon=True,
        )
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        host, port = server.server_address[:2]
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(
                f"http://{host}:{port}/chunks/{HASH_A}", timeout=5
            )
        self.assertEqual(caught.exception.code, 500)

    def test_fetch_chunk_refuses_wrong_bytes_from_lying_node(self):
        class LyingHandler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                body = CHUNK_B  # intact audio, wrong chunk
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), LyingHandler)
        thread = threading.Thread(
            target=lambda: server.serve_forever(poll_interval=0.05),
            daemon=True,
        )
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        host, port = server.server_address[:2]
        with self.assertRaises(ValueError):
            fetch_chunk(f"http://{host}:{port}", HASH_A, timeout=5)


# ---------------------------------------------------------------------------
# Bundles: corrupted import fails, without partial state
# ---------------------------------------------------------------------------


class TestBundleCorruption(BadDaysTestCase):
    def test_honest_bundle_imports(self):
        result = import_bundle(self.write_bundle())
        self.assertEqual(result["chunks"], CHUNKS)
        self.assertEqual(result["manifest"], self.manifest)
        self.assertEqual(
            work_id_oracle(result["manifest"]), work_id_oracle(self.manifest)
        )

    def assert_import_rejected(self, path):
        with self.assertRaises(ValueError):
            import_bundle(path)

    def test_bit_flipped_chunk_in_bundle_rejected(self):
        path = self.write_bundle()
        self.rewrite_bundle(
            path,
            lambda entries: [
                (name, flip_bit(data, 4) if name == f"chunks/{HASH_A}" else data)
                for name, data in entries
            ],
        )
        self.assert_import_rejected(path)

    def test_truncated_chunk_in_bundle_rejected(self):
        path = self.write_bundle()
        self.rewrite_bundle(
            path,
            lambda entries: [
                (name, data[: len(data) // 2] if name == f"chunks/{HASH_B}"
                 else data)
                for name, data in entries
            ],
        )
        self.assert_import_rejected(path)

    def test_swapped_chunk_contents_in_bundle_rejected(self):
        path = self.write_bundle()

        def swap(entries):
            by_name = dict(entries)
            by_name[f"chunks/{HASH_A}"], by_name[f"chunks/{HASH_B}"] = (
                by_name[f"chunks/{HASH_B}"],
                by_name[f"chunks/{HASH_A}"],
            )
            return list(by_name.items())

        self.rewrite_bundle(path, swap)
        self.assert_import_rejected(path)

    def test_appended_byte_to_chunk_in_bundle_rejected(self):
        path = self.write_bundle()
        self.rewrite_bundle(
            path,
            lambda entries: [
                (name, data + b"x" if name == f"chunks/{HASH_C}" else data)
                for name, data in entries
            ],
        )
        self.assert_import_rejected(path)

    def test_missing_chunk_entry_rejected(self):
        path = self.write_bundle()
        self.rewrite_bundle(
            path,
            lambda entries: [
                (name, data) for name, data in entries
                if name != f"chunks/{HASH_B}"
            ],
        )
        self.assert_import_rejected(path)

    def test_manifest_chunk_hash_tampered_to_absent_hash_rejected(self):
        path = self.write_bundle()

        def tamper(entries):
            out = []
            for name, data in entries:
                if name == "bundle.json":
                    bundle = json.loads(data.decode("utf-8"))
                    bundle["manifest"]["chapters"][0]["chunk_hashes"][0] = (
                        sha(b"audio that is not in this bundle")
                    )
                    data = json.dumps(bundle).encode("utf-8")
                out.append((name, data))
            return out

        self.rewrite_bundle(path, tamper)
        self.assert_import_rejected(path)

    def test_corrupted_bundle_json_rejected(self):
        path = self.write_bundle()
        self.rewrite_bundle(
            path,
            lambda entries: [
                (name, b"{not json" if name == "bundle.json" else data)
                for name, data in entries
            ],
        )
        self.assert_import_rejected(path)

    def test_truncated_bundle_file_rejected(self):
        path = self.write_bundle()
        raw = path.read_bytes()
        path.write_bytes(raw[: len(raw) // 2])
        self.assert_import_rejected(path)

    def test_raw_byte_flip_in_stored_chunk_rejected(self):
        # A memory-card style corruption: flip one byte of the zip file
        # itself, inside a stored (uncompressed) chunk entry.
        path = self.dir / "stored.vox.zip"
        bundle = {
            "format": "cypheraudio-bundle/1",
            "created_at": "2026-01-01T00:00:00Z",
            "manifest": self.manifest,
            "catalog": None,
            "chunk_hashes": [HASH_A, HASH_B, HASH_C],
        }
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as z:
            z.writestr("bundle.json", json.dumps(bundle).encode("utf-8"))
            for chunk_hash, data in CHUNKS.items():
                z.writestr(f"chunks/{chunk_hash}", data)
        raw = path.read_bytes()
        marker = raw.index(CHUNK_A[:32])
        path.write_bytes(flip_bit(raw, marker + 10))
        self.assert_import_rejected(path)

    def test_cli_corrupted_bundle_leaves_node_unchanged_then_recovers(self):
        root = self.make_node_root()
        before = snapshot_files(root)

        bad = self.write_bundle("bad.vox.zip")
        self.rewrite_bundle(
            bad,
            lambda entries: [
                (name, flip_bit(data, 1) if name == f"chunks/{HASH_A}" else data)
                for name, data in entries
            ],
        )
        code, _out, err = self.run_cli(
            "bundle-import", str(bad), "--root", str(root)
        )
        self.assertEqual(code, 1, err)
        self.assertEqual(snapshot_files(root), before)  # no partial state

        # A fresh, honest copy imports cleanly into the same node.
        good = self.write_bundle("good.vox.zip")
        code, _out, err = self.run_cli(
            "bundle-import", str(good), "--root", str(root)
        )
        self.assertEqual(code, 0, err)
        stored = snapshot_files(root)
        self.assertIn("manifest.json", stored)
        self.assertIn(f"chunks/{HASH_A}", stored)
        self.assertEqual(stored["keep.txt"], before["keep.txt"])

    def test_cli_truncated_bundle_leaves_node_unchanged(self):
        root = self.make_node_root()
        before = snapshot_files(root)
        path = self.write_bundle()
        raw = path.read_bytes()
        path.write_bytes(raw[: len(raw) // 3])
        code, _out, err = self.run_cli(
            "bundle-import", str(path), "--root", str(root)
        )
        self.assertEqual(code, 1, err)
        self.assertEqual(snapshot_files(root), before)

    def test_export_of_corrupt_chunk_does_not_clobber_destination(self):
        destination = self.dir / "existing.vox.zip"
        destination.write_bytes(b"previous good bundle")
        corrupt = dict(CHUNKS)
        corrupt[HASH_A] = flip_bit(CHUNK_A)
        with self.assertRaises(ValueError):
            export_bundle(destination, self.manifest, corrupt)
        self.assertEqual(destination.read_bytes(), b"previous good bundle")

    def test_export_missing_chunk_leaves_no_file(self):
        destination = self.dir / "never-created.vox.zip"
        incomplete = {HASH_A: CHUNK_A, HASH_C: CHUNK_C}
        with self.assertRaises(ValueError):
            export_bundle(destination, self.manifest, incomplete)
        self.assertFalse(destination.exists())

    def test_cli_bundle_with_forged_transcript_rejected_no_partial(self):
        # The manifest binds chapter-1's transcript by hash; a bundle
        # carrying different transcript text is tampered, however
        # plausible the text looks.
        root = self.make_node_root()
        before = snapshot_files(root)
        forged = "WEBVTT\n\n00:00.000 --> 00:02.000\nTexto forjado.\n"
        self.assertNotEqual(
            sha(forged.encode("utf-8")),
            self.manifest["chapters"][0]["transcript_hash"],
        )
        path = self.write_raw_bundle(transcripts={"chapter-1": forged})
        code, _out, err = self.run_cli(
            "bundle-import", str(path), "--root", str(root)
        )
        self.assertEqual(code, 1, err)
        self.assertEqual(snapshot_files(root), before)

    def test_cli_bundle_with_lying_chapter_size_rejected_no_partial(self):
        # size_bytes is the download-cost promise a cheap phone plans
        # around; a manifest whose declared size disagrees with the
        # chunks actually carried is corrupted or tampered.
        root = self.make_node_root()
        before = snapshot_files(root)
        lying = copy.deepcopy(self.manifest)
        lying["chapters"][0]["size_bytes"] += 1000
        path = self.write_raw_bundle(manifest=lying)
        code, _out, err = self.run_cli(
            "bundle-import", str(path), "--root", str(root)
        )
        self.assertEqual(code, 1, err)
        self.assertEqual(snapshot_files(root), before)


# ---------------------------------------------------------------------------
# Signed catalog: any tampering breaks verification
# ---------------------------------------------------------------------------


class TestCatalogTamper(BadDaysTestCase):
    def setUp(self):
        super().setUp()
        self.catalog, self.private_hex, self.public_hex = make_signed_catalog(
            self.manifest
        )
        self.honest = self.catalog.to_dict()

    def assert_catalog_rejected(self, data):
        try:
            catalog = SignedCatalog.from_dict(copy.deepcopy(data))
        except ValueError:
            return  # structural rejection is also a rejection
        self.assertFalse(catalog.verify())

    def test_honest_catalog_verifies_against_independent_oracle(self):
        self.assertTrue(self.catalog.verify())
        payload = {k: v for k, v in self.honest.items() if k != "signature"}
        self.assertTrue(
            signing_verify(
                self.public_hex, canonical(payload), self.honest["signature"]
            )
        )

    def test_tampered_catalog_fields_rejected(self):
        mutations = {
            "curator_name": lambda d: d.update(curator_name="Impostor"),
            "issued_at": lambda d: d.update(issued_at="2030-01-01T00:00:00Z"),
            "entry title": lambda d: d["entries"][0].update(title="Forged"),
            "entry author": lambda d: d["entries"][0].update(author="Impostor"),
            "entry license": lambda d: d["entries"][0].update(
                license="all rights reserved"
            ),
            "entry size": lambda d: d["entries"][0].update(
                total_size_bytes=1
            ),
            "entry chapters": lambda d: d["entries"][0].update(
                chapter_count=99
            ),
            "entry work_id": lambda d: d["entries"][0].update(
                work_id=flip_hex_char(d["entries"][0]["work_id"])
            ),
            "entry manifest_hash": lambda d: d["entries"][0].update(
                manifest_hash=flip_hex_char(d["entries"][0]["manifest_hash"])
            ),
            "collection name": lambda d: d["collections"][0].update(
                name="Forged collection"
            ),
            "collection members": lambda d: d["collections"][0].update(
                work_ids=[]
            ),
            "entry removed": lambda d: d.update(entries=[], collections=[]),
        }
        for label, mutate in mutations.items():
            with self.subTest(tamper=label):
                data = copy.deepcopy(self.honest)
                mutate(data)
                self.assert_catalog_rejected(data)
                # Independent oracle: the signature no longer covers
                # the payload, whatever the catalog object thinks.
                payload = {k: v for k, v in data.items() if k != "signature"}
                self.assertFalse(
                    signing_verify(
                        self.public_hex,
                        canonical(payload),
                        self.honest["signature"],
                    )
                )

    def test_tampered_signature_rejected(self):
        for label, signature in {
            "bit-flipped": flip_hex_char(self.honest["signature"], 10),
            "truncated": self.honest["signature"][:-2],
            "empty": "",
            "zeros": "00" * 64,
        }.items():
            with self.subTest(signature=label):
                data = copy.deepcopy(self.honest)
                data["signature"] = signature
                self.assert_catalog_rejected(data)

    def test_swapped_public_key_rejected(self):
        _other_private, other_public = generate_keypair(bytes(range(32, 64)))
        data = copy.deepcopy(self.honest)
        data["public_key"] = other_public
        self.assert_catalog_rejected(data)

    def test_cli_bundle_with_tampered_signed_catalog_rejected_no_partial(self):
        # A signed catalog travels inside the bundle and the import
        # stores it as the node's catalog.json. If its signature no
        # longer verifies, the import must refuse it -- and must not
        # leave the work half-stored either.
        root = self.make_node_root()
        before = snapshot_files(root)
        tampered = copy.deepcopy(self.honest)
        tampered["entries"][0]["title"] = "Forged Title"
        self.assertFalse(SignedCatalog.from_dict(tampered).verify())
        path = self.write_raw_bundle(catalog_dict=tampered)
        code, _out, err = self.run_cli(
            "bundle-import", str(path), "--root", str(root)
        )
        self.assertEqual(code, 1, err)
        self.assertEqual(snapshot_files(root), before)

    def test_cli_bundle_with_honest_signed_catalog_imports(self):
        root = self.make_node_root()
        path = self.write_bundle(catalog_dict=copy.deepcopy(self.honest))
        code, _out, err = self.run_cli(
            "bundle-import", str(path), "--root", str(root)
        )
        self.assertEqual(code, 0, err)
        stored_catalog = json.loads(
            (root / "catalog.json").read_text(encoding="utf-8")
        )
        self.assertTrue(SignedCatalog.from_dict(stored_catalog).verify())


# ---------------------------------------------------------------------------
# Manifest: tampering changes identity; malformed manifests rejected
# ---------------------------------------------------------------------------


class TestManifestTamper(BadDaysTestCase):
    def test_work_id_matches_independent_oracle(self):
        manifest = WorkManifest.from_dict(copy.deepcopy(self.manifest))
        self.assertEqual(manifest.work_id, work_id_oracle(self.manifest))

    def test_canonical_spellings_share_one_identity(self):
        # The declared canonical form folds integral floats to ints
        # and NFC-normalizes strings, so these respellings are the
        # same work -- the oracle and the manifest must agree on that,
        # not mint look-alike identities.
        respelled = copy.deepcopy(self.manifest)
        respelled["chapters"][0]["duration_seconds"] = 10  # was 10.0
        respelled["chapters"][0]["start_seconds"] = 0  # was 0.0
        self.assertEqual(
            work_id_oracle(respelled), work_id_oracle(self.manifest)
        )
        self.assertEqual(
            WorkManifest.from_dict(respelled).work_id,
            work_id_oracle(self.manifest),
        )

        composed = copy.deepcopy(self.manifest)
        composed["title"] = "Caf\u00e9 Livre"  # composed e-acute
        decomposed = copy.deepcopy(self.manifest)
        decomposed["title"] = "Cafe\u0301 Livre"  # e + combining acute
        self.assertNotEqual(composed["title"], decomposed["title"])
        self.assertEqual(work_id_oracle(composed), work_id_oracle(decomposed))
        self.assertEqual(
            WorkManifest.from_dict(composed).work_id,
            WorkManifest.from_dict(decomposed).work_id,
        )

    def test_any_tamper_changes_work_identity(self):
        original = work_id_oracle(self.manifest)
        mutations = {
            "title": lambda d: d.update(title="Forged Title"),
            "author": lambda d: d.update(author="Impostor"),
            "license": lambda d: d.update(license="all rights reserved"),
            "created_at": lambda d: d.update(
                created_at="2030-01-01T00:00:00Z"
            ),
            "chapter title": lambda d: d["chapters"][0].update(title="Forged"),
            # Genuinely different duration (10.0 -> 10 would be the
            # same canonical identity; a value overlapping chapter-2
            # would be malformed rather than a different work).
            "chapter duration": lambda d: d["chapters"][0].update(
                duration_seconds=9.5
            ),
            "chapter size": lambda d: d["chapters"][0].update(size_bytes=1),
            "chunk order swapped": lambda d: d["chapters"][0].update(
                chunk_hashes=[HASH_B, HASH_A]
            ),
            "chunk hash replaced": lambda d: d["chapters"][1].update(
                chunk_hashes=[HASH_A]
            ),
            "transcript hash replaced": lambda d: d["chapters"][0].update(
                transcript_hash=sha(b"forged transcript")
            ),
        }
        for label, mutate in mutations.items():
            with self.subTest(tamper=label):
                data = copy.deepcopy(self.manifest)
                mutate(data)
                self.assertNotEqual(work_id_oracle(data), original)
                self.assertNotEqual(
                    WorkManifest.from_dict(data).work_id, original
                )

    def test_malformed_manifests_rejected(self):
        mutations = {
            "uppercase chunk hash": lambda d: d["chapters"][0].update(
                chunk_hashes=[HASH_A.upper(), HASH_B]
            ),
            "truncated chunk hash": lambda d: d["chapters"][0].update(
                chunk_hashes=[HASH_A[:-1], HASH_B]
            ),
            "unknown field": lambda d: d.update(surprise=True),
            "missing license": lambda d: d.pop("license"),
            "empty license": lambda d: d.update(license=""),
            "duplicate chapter id": lambda d: d["chapters"][1].update(
                id="chapter-1"
            ),
            "chapters out of order": lambda d: d["chapters"][1].update(
                start_seconds=-1.0
            ),
            "bool size": lambda d: d["chapters"][0].update(size_bytes=True),
            "negative duration": lambda d: d["chapters"][0].update(
                duration_seconds=-5.0
            ),
            "malformed transcript hash": lambda d: d["chapters"][0].update(
                transcript_hash="not-a-hash"
            ),
            "no chapters": lambda d: d.update(chapters=[]),
        }
        for label, mutate in mutations.items():
            with self.subTest(malformed=label):
                data = copy.deepcopy(self.manifest)
                mutate(data)
                with self.assertRaises(ValueError):
                    WorkManifest.from_dict(data)

    def test_cli_verify_accepts_honest_and_rejects_tampered_declared_id(self):
        honest_path = self.dir / "manifest.json"
        honest_path.write_text(
            json.dumps(
                {
                    "work_id": work_id_oracle(self.manifest),
                    "manifest": self.manifest,
                }
            ),
            encoding="utf-8",
        )
        code, _out, err = self.run_cli("verify", str(honest_path))
        self.assertEqual(code, 0, err)

        tampered = copy.deepcopy(self.manifest)
        tampered["title"] = "Forged Title"
        tampered_path = self.dir / "tampered-manifest.json"
        tampered_path.write_text(
            json.dumps(
                {
                    "work_id": work_id_oracle(self.manifest),  # old identity
                    "manifest": tampered,
                }
            ),
            encoding="utf-8",
        )
        code, _out, _err = self.run_cli("verify", str(tampered_path))
        self.assertEqual(code, 1)

    def test_cli_verify_rejects_corrupted_manifest_file(self):
        path = self.dir / "corrupt.json"
        path.write_bytes(flip_bit(canonical(self.manifest), 3))
        code, _out, _err = self.run_cli("verify", str(path))
        self.assertEqual(code, 1)

    def test_cli_bundle_with_invalid_manifest_rejected_no_partial(self):
        root = self.make_node_root()
        before = snapshot_files(root)
        invalid = copy.deepcopy(self.manifest)
        invalid["license"] = ""  # a work with no license must not land
        path = self.write_raw_bundle(manifest=invalid)
        code, _out, err = self.run_cli(
            "bundle-import", str(path), "--root", str(root)
        )
        self.assertEqual(code, 1, err)
        self.assertEqual(snapshot_files(root), before)

    def test_catalog_entry_binding_detects_manifest_tamper(self):
        # The signed catalog names the work by its oracle identity; a
        # tampered manifest no longer matches that binding, which is
        # how a listener who trusts the curator detects the swap.
        catalog, _private, _public = make_signed_catalog(self.manifest)
        tampered = copy.deepcopy(self.manifest)
        tampered["chapters"][0]["chunk_hashes"] = [HASH_B, HASH_A]
        self.assertTrue(catalog.verify())
        self.assertNotEqual(
            work_id_oracle(tampered), catalog.entries[0].work_id
        )
        self.assertIsNone(catalog.entry_by_work_id(work_id_oracle(tampered)))


if __name__ == "__main__":
    unittest.main()
