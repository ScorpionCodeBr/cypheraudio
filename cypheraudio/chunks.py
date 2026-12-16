"""Verifiable chunks: splitting, hashing, Merkle proofs, and chunk stores.

A work (or chapter) is split into fixed-size chunks. Every chunk is named
by the SHA-256 hash of its bytes, so any node can verify what it received
without trusting the sender. A Merkle tree over the chunk hashes gives a
single root hash for the whole sequence plus a short proof that any one
chunk belongs to it.

Conventions (see docs/spec-v1.md):
- Hashes are SHA-256 hex: 64 lowercase hex characters. Anything else is
  malformed and is rejected, never silently normalized.
- Invalid input raises ValueError with a plain-language message, except
  where a function is specified to return False instead.
- Standard library only.
"""

from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path

__all__ = [
    "DEFAULT_CHUNK_SIZE",
    "MAX_CHUNK_BYTES",
    "split_bytes",
    "chunk_hashes",
    "hash_bytes",
    "verify_chunk",
    "is_valid_hash",
    "merkle_root",
    "merkle_proof",
    "verify_proof",
    "MemoryChunkStore",
    "FileChunkStore",
]

#: 256 KiB: small enough that a cheap phone on a weak link resumes quickly.
DEFAULT_CHUNK_SIZE = 262144

#: Hard cap for one stored chunk (matches the node upload cap): a hostile
#: or buggy peer cannot fill a cheap phone with one giant "chunk".
MAX_CHUNK_BYTES = 4 * 1024 * 1024

_HEX_DIGITS = frozenset("0123456789abcdef")


def is_valid_hash(value: object) -> bool:
    """Return True only for a well-formed hash: 64 lowercase hex chars."""
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(char in _HEX_DIGITS for char in value)
    )


def _as_bytes(data: object, what: str = "data") -> bytes:
    if isinstance(data, (bytes, bytearray, memoryview)):
        raw = bytes(data)
        if len(raw) > MAX_CHUNK_BYTES:
            raise ValueError(
                f"chunk is {len(raw)} bytes; the limit is "
                f"{MAX_CHUNK_BYTES} bytes per chunk"
            )
        return raw
    raise ValueError(f"{what} must be bytes, not {type(data).__name__}")


def _check_chunk_size(chunk_size: object) -> int:
    # bool is a subclass of int; True/False are not chunk sizes.
    if isinstance(chunk_size, bool) or not isinstance(chunk_size, int):
        raise ValueError("chunk_size must be a positive integer")
    if chunk_size <= 0:
        raise ValueError("chunk_size must be a positive integer")
    return chunk_size


def _check_hash_list(hashes: object) -> list[str]:
    if isinstance(hashes, (str, bytes)) or not isinstance(hashes, (list, tuple)):
        raise ValueError("hashes must be a list of hash strings")
    result = list(hashes)
    for entry in result:
        if not is_valid_hash(entry):
            raise ValueError(f"malformed hash in list: {entry!r}")
    return result


def split_bytes(data: bytes, chunk_size: int = DEFAULT_CHUNK_SIZE) -> list[bytes]:
    """Split *data* into chunks of at most *chunk_size* bytes.

    Empty data splits into zero chunks. Joining the result with b"".join
    always reproduces the original data exactly.
    """
    size = _check_chunk_size(chunk_size)
    raw = _as_bytes(data)
    return [raw[start : start + size] for start in range(0, len(raw), size)]


def hash_bytes(data: bytes) -> str:
    """Return the SHA-256 hex digest of *data*."""
    return hashlib.sha256(_as_bytes(data)).hexdigest()


def chunk_hashes(data: bytes, chunk_size: int = DEFAULT_CHUNK_SIZE) -> list[str]:
    """Return the hash of each chunk of *data*, in order."""
    return [hash_bytes(chunk) for chunk in split_bytes(data, chunk_size)]


def verify_chunk(data: bytes, expected: str) -> bool:
    """Return True if *data* hashes to *expected*.

    A malformed *expected* hash returns False rather than raising: the
    chunk simply does not verify.
    """
    if not is_valid_hash(expected):
        return False
    return hash_bytes(data) == expected


def _parent_hash(left: str, right: str) -> str:
    return hashlib.sha256(bytes.fromhex(left) + bytes.fromhex(right)).hexdigest()


def merkle_root(hashes: list[str]) -> str:
    """Return the Merkle root over *hashes* (the chunk hashes, in order).

    The empty list roots to the SHA-256 of the empty byte string. When a
    level has an odd number of nodes, the last node is duplicated to form
    its pair. A parent is sha256(left_bytes + right_bytes).
    """
    level = _check_hash_list(hashes)
    if not level:
        return hashlib.sha256(b"").hexdigest()
    while len(level) > 1:
        if len(level) % 2 == 1:
            level.append(level[-1])
        level = [
            _parent_hash(level[i], level[i + 1]) for i in range(0, len(level), 2)
        ]
    return level[0]


def merkle_proof(hashes: list[str], index: int) -> list[dict]:
    """Return the Merkle proof that hashes[index] belongs to the tree.

    The proof is a list of steps from leaf to root. Each step is
    {"side": "left" | "right", "hash": <hex>}, where "side" says on which
    side of the current node the sibling hash sits. A single-leaf tree
    needs an empty proof. Raises ValueError for an out-of-range index.
    """
    level = _check_hash_list(hashes)
    if isinstance(index, bool) or not isinstance(index, int):
        raise ValueError("index must be an integer")
    if not 0 <= index < len(level):
        raise ValueError(
            f"index {index} out of range for {len(level)} hashes"
        )
    proof: list[dict] = []
    position = index
    while len(level) > 1:
        if len(level) % 2 == 1:
            level.append(level[-1])
        if position % 2 == 0:
            proof.append({"side": "right", "hash": level[position + 1]})
        else:
            proof.append({"side": "left", "hash": level[position - 1]})
        level = [
            _parent_hash(level[i], level[i + 1]) for i in range(0, len(level), 2)
        ]
        position //= 2
    return proof


def verify_proof(leaf: str, proof: list[dict], root: str) -> bool:
    """Return True if *proof* shows *leaf* belongs to the tree at *root*.

    Strict: any malformed input (bad hash, bad side, missing or extra
    keys, wrong types) returns False instead of raising.
    """
    if not is_valid_hash(leaf) or not is_valid_hash(root):
        return False
    if not isinstance(proof, (list, tuple)):
        return False
    current = leaf
    for step in proof:
        if not isinstance(step, dict) or set(step) != {"side", "hash"}:
            return False
        side = step["side"]
        sibling = step["hash"]
        if side not in ("left", "right") or not is_valid_hash(sibling):
            return False
        if side == "left":
            current = _parent_hash(sibling, current)
        else:
            current = _parent_hash(current, sibling)
    return current == root


class MemoryChunkStore:
    """In-memory chunk store keyed by chunk hash.

    Shared store API (FileChunkStore matches it):
    - put(data) -> hash of the stored chunk.
    - put_verified(hash, data) -> hash; ValueError if data does not match.
    - get(hash) -> bytes; KeyError if absent, ValueError if hash malformed.
    - has(hash) -> bool; False for a malformed hash.
    - missing(hashes) -> the subset not present, input order preserved;
      ValueError if any entry is malformed.
    - hashes() -> sorted list of stored hashes; len(store) counts chunks.
    """

    def __init__(self) -> None:
        self._chunks: dict[str, bytes] = {}

    def put(self, data: bytes) -> str:
        raw = _as_bytes(data)
        digest = hash_bytes(raw)
        self._chunks[digest] = raw
        return digest

    def put_verified(self, expected_hash: str, data: bytes) -> str:
        if not is_valid_hash(expected_hash):
            raise ValueError(f"malformed hash: {expected_hash!r}")
        raw = _as_bytes(data)
        if hash_bytes(raw) != expected_hash:
            raise ValueError("chunk data does not match its hash")
        self._chunks[expected_hash] = raw
        return expected_hash

    def get(self, chunk_hash: str) -> bytes:
        if not is_valid_hash(chunk_hash):
            raise ValueError(f"malformed hash: {chunk_hash!r}")
        return self._chunks[chunk_hash]  # KeyError if absent, by design.

    def has(self, chunk_hash: str) -> bool:
        return is_valid_hash(chunk_hash) and chunk_hash in self._chunks

    def missing(self, hashes: list[str]) -> list[str]:
        wanted = _check_hash_list(hashes)
        return [entry for entry in wanted if entry not in self._chunks]

    def hashes(self) -> list[str]:
        return sorted(self._chunks)

    def __len__(self) -> int:
        return len(self._chunks)

    def __contains__(self, chunk_hash: object) -> bool:
        return self.has(chunk_hash)  # type: ignore[arg-type]


class FileChunkStore:
    """Chunk store persisted as one file per chunk under *root*.

    Each file is named by its chunk hash, directly under *root* (created
    if needed). Only well-formed hashes are ever turned into paths, so a
    hostile name like "../secret" is rejected before touching the disk.

    Writes are atomic-ish: data goes to a temporary file in the same
    directory, is flushed to disk, then renamed over the final name, so a
    crash never leaves a half-written chunk under its hash. Reads
    re-verify the hash, so on-disk corruption surfaces as ValueError
    instead of silently serving bad bytes. Storing a chunk whose file
    exists but is corrupted replaces it (self-healing); storing one that
    already verifies is a no-op.
    """

    def __init__(self, root: str | os.PathLike) -> None:
        self._root = Path(root)
        self._root.mkdir(parents=True, exist_ok=True)

    @property
    def root(self) -> Path:
        return self._root

    def _path_for(self, chunk_hash: str) -> Path:
        if not is_valid_hash(chunk_hash):
            raise ValueError(f"malformed hash: {chunk_hash!r}")
        return self._root / chunk_hash

    def put(self, data: bytes) -> str:
        raw = _as_bytes(data)
        digest = hash_bytes(raw)
        self._store(digest, raw)
        return digest

    def put_verified(self, expected_hash: str, data: bytes) -> str:
        if not is_valid_hash(expected_hash):
            raise ValueError(f"malformed hash: {expected_hash!r}")
        raw = _as_bytes(data)
        if hash_bytes(raw) != expected_hash:
            raise ValueError("chunk data does not match its hash")
        self._store(expected_hash, raw)
        return expected_hash

    def _store(self, digest: str, raw: bytes) -> None:
        path = self._path_for(digest)
        if path.is_file():
            try:
                if hash_bytes(path.read_bytes()) == digest:
                    return  # Already stored and intact.
            except OSError:
                pass  # Unreadable: fall through and rewrite it.
        fd, temp_name = tempfile.mkstemp(dir=self._root, prefix=".tmp-")
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(raw)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, path)
        except BaseException:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            raise

    def get(self, chunk_hash: str) -> bytes:
        path = self._path_for(chunk_hash)  # ValueError on malformed hash.
        try:
            raw = path.read_bytes()
        except FileNotFoundError:
            raise KeyError(chunk_hash) from None
        if hash_bytes(raw) != chunk_hash:
            raise ValueError(
                f"stored chunk {chunk_hash} is corrupted on disk"
            )
        return raw

    def has(self, chunk_hash: str) -> bool:
        # Presence only; get() is what verifies content. A malformed
        # hash is never a path, so it is simply absent.
        return is_valid_hash(chunk_hash) and (self._root / chunk_hash).is_file()

    def missing(self, hashes: list[str]) -> list[str]:
        wanted = _check_hash_list(hashes)
        return [entry for entry in wanted if not self.has(entry)]

    def hashes(self) -> list[str]:
        # Only well-formed hash names count; temp files and anything a
        # person dropped in the directory are ignored.
        return sorted(
            entry.name
            for entry in self._root.iterdir()
            if entry.is_file() and is_valid_hash(entry.name)
        )

    def __len__(self) -> int:
        return len(self.hashes())

    def __contains__(self, chunk_hash: object) -> bool:
        return self.has(chunk_hash)  # type: ignore[arg-type]
