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

Merkle scheme (domain-separated, so a leaf can never be confused with an
internal node, the root, or padding):
- Leaf node:     sha256(0x00 || leaf_hash_bytes)
- Internal node: sha256(0x01 || left_node_bytes || right_node_bytes)
- Empty tree:    sha256(0x02) -- no leaf is a member of it.
- Padding node:  sha256(0x03) -- an odd level is padded with this fixed
  sentinel, never by duplicating the last node, so appending a duplicate
  of the last chunk always changes the root.
The root of a single-leaf tree is that leaf's leaf node, not the leaf
hash itself, so an empty proof verifies only a genuine single leaf --
never the root of a multi-leaf tree presented as its own member.
"""

from __future__ import annotations

import hashlib
import os
import stat
import tempfile
from pathlib import Path

__all__ = [
    "DEFAULT_CHUNK_SIZE",
    "MAX_CHUNK_BYTES",
    "MAX_MERKLE_PROOF_DEPTH",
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

#: Deepest Merkle proof ever accepted: 2**64 leaves is beyond any real
#: chapter, so a deeper "proof" is a forgery / CPU-exhaustion attempt.
MAX_MERKLE_PROOF_DEPTH = 64

_HEX_DIGITS = frozenset("0123456789abcdef")

#: Fixed sentinel padding an odd Merkle level (see module docstring).
_PAD_NODE = hashlib.sha256(b"\x03").hexdigest()

#: Root of the empty tree; distinct from every leaf node and chunk hash
#: that could be presented as a member.
_EMPTY_ROOT = hashlib.sha256(b"\x02").hexdigest()


def is_valid_hash(value: object) -> bool:
    """Return True only for a well-formed hash: 64 lowercase hex chars."""
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(char in _HEX_DIGITS for char in value)
    )


def _as_bytes(data: object, what: str = "data", *, cap: bool = True) -> bytes:
    if isinstance(data, (bytes, bytearray, memoryview)):
        raw = bytes(data)
        if cap and len(raw) > MAX_CHUNK_BYTES:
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

    The per-chunk cap applies to each resulting chunk, not to the whole
    input: a chapter larger than MAX_CHUNK_BYTES splits fine. A declared
    *chunk_size* above the cap is clamped to it, so every piece is a
    storable chunk.
    """
    size = min(_check_chunk_size(chunk_size), MAX_CHUNK_BYTES)
    raw = _as_bytes(data, cap=False)
    return [raw[start : start + size] for start in range(0, len(raw), size)]


def hash_bytes(data: bytes) -> str:
    """Return the SHA-256 hex digest of *data* (one chunk, capped)."""
    return hashlib.sha256(_as_bytes(data)).hexdigest()


def chunk_hashes(data: bytes, chunk_size: int = DEFAULT_CHUNK_SIZE) -> list[str]:
    """Return the hash of each chunk of *data*, in order."""
    return [hash_bytes(chunk) for chunk in split_bytes(data, chunk_size)]


def verify_chunk(data: bytes, expected: str) -> bool:
    """Return True if *data* hashes to *expected*.

    A malformed *expected* hash returns False rather than raising: the
    chunk simply does not verify. Oversized *data* raises ValueError,
    like every other single-chunk entry point.
    """
    if not is_valid_hash(expected):
        return False
    return hash_bytes(data) == expected


def _leaf_node(leaf: str) -> str:
    return hashlib.sha256(b"\x00" + bytes.fromhex(leaf)).hexdigest()


def _parent_hash(left: str, right: str) -> str:
    return hashlib.sha256(
        b"\x01" + bytes.fromhex(left) + bytes.fromhex(right)
    ).hexdigest()


def _next_level(level: list[str]) -> list[str]:
    if len(level) % 2 == 1:
        level = level + [_PAD_NODE]
    return [
        _parent_hash(level[i], level[i + 1]) for i in range(0, len(level), 2)
    ]


def merkle_root(hashes: list[str]) -> str:
    """Return the Merkle root over *hashes* (the chunk hashes, in order).

    Domain-separated (see module docstring): the empty list roots to
    sha256(0x02), a single leaf roots to its leaf node, and an odd level
    is padded with a fixed sentinel instead of duplicating the last
    node, so [a, b, c] and [a, b, c, c] have different roots.
    """
    level = [_leaf_node(entry) for entry in _check_hash_list(hashes)]
    if not level:
        return _EMPTY_ROOT
    while len(level) > 1:
        level = _next_level(level)
    return level[0]


def merkle_proof(hashes: list[str], index: int) -> list[dict]:
    """Return the Merkle proof that hashes[index] belongs to the tree.

    The proof is a list of steps from leaf to root. Each step is
    {"side": "left" | "right", "hash": <hex>}, where "side" says on which
    side of the current node the sibling node sits (a sibling may be the
    padding sentinel). A single-leaf tree needs an empty proof. Raises
    ValueError for an out-of-range index.
    """
    level = [_leaf_node(entry) for entry in _check_hash_list(hashes)]
    if isinstance(index, bool) or not isinstance(index, int):
        raise ValueError("index must be an integer")
    if not 0 <= index < len(level):
        raise ValueError(
            f"index {index} out of range for {len(level)} hashes"
        )
    proof: list[dict] = []
    position = index
    while len(level) > 1:
        padded = level + [_PAD_NODE] if len(level) % 2 == 1 else level
        if position % 2 == 0:
            proof.append({"side": "right", "hash": padded[position + 1]})
        else:
            proof.append({"side": "left", "hash": padded[position - 1]})
        level = _next_level(level)
        position //= 2
    return proof


def _expected_depth(leaf_count: int) -> int:
    # Ceiling of log2(leaf_count); a single leaf needs no steps.
    return (leaf_count - 1).bit_length()


def verify_proof(
    leaf: str,
    proof: list[dict],
    root: str,
    leaf_count: int | None = None,
    index: int | None = None,
) -> bool:
    """Return True if *proof* shows *leaf* belongs to the tree at *root*.

    Strict: any malformed input (bad hash, bad side, missing or extra
    keys, wrong types, absurd depth) returns False instead of raising.

    The leaf is hashed into its leaf node before folding, so neither the
    root nor any internal node can be presented as a member leaf, and an
    empty proof verifies only a genuine single-leaf tree. Callers that
    know the tree shape should also pass *leaf_count* (and *index*): the
    proof depth, the side pattern, and the padding positions are then
    bound to that exact tree, so a proof from a tree of another size --
    or for another position -- is rejected even before hashing.
    """
    if not is_valid_hash(leaf) or not is_valid_hash(root):
        return False
    if not isinstance(proof, (list, tuple)):
        return False
    if len(proof) > MAX_MERKLE_PROOF_DEPTH:
        return False
    if leaf_count is not None:
        if isinstance(leaf_count, bool) or not isinstance(leaf_count, int):
            return False
        # The empty tree has no members; no real tree is deeper than cap.
        if leaf_count < 1 or leaf_count > (1 << MAX_MERKLE_PROOF_DEPTH):
            return False
        if len(proof) != _expected_depth(leaf_count):
            return False
    if index is not None:
        if isinstance(index, bool) or not isinstance(index, int) or index < 0:
            return False
        if leaf_count is not None and index >= leaf_count:
            return False
        if index >= (1 << len(proof)):
            return False
    # Validate every step's shape before doing any hashing work.
    steps: list[tuple[str, str]] = []
    for step in proof:
        if not isinstance(step, dict) or set(step) != {"side", "hash"}:
            return False
        side = step["side"]
        sibling = step["hash"]
        if side not in ("left", "right") or not is_valid_hash(sibling):
            return False
        steps.append((side, sibling))
    if index is not None:
        # Sides must spell out the claimed position, and (when the leaf
        # count is known) padding may appear exactly where the tree
        # shape puts it -- nowhere else.
        position = index
        level_size = leaf_count
        for depth, (side, sibling) in enumerate(steps):
            if side != ("right" if position % 2 == 0 else "left"):
                return False
            if level_size is not None:
                is_padding_slot = (
                    position == level_size - 1 and level_size % 2 == 1
                )
                if is_padding_slot != (sibling == _PAD_NODE):
                    return False
                level_size = (level_size + 1) // 2
            position //= 2
    current = _leaf_node(leaf)
    for side, sibling in steps:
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
    crash never leaves a half-written chunk under its hash. The rename
    replaces whatever sits at the final name -- including a planted
    symlink, which is never followed -- so storing self-heals corruption.

    Reads are paranoid, because the directory may contain planted files:
    the chunk file is opened without following symlinks and without
    blocking (a FIFO or device is refused, never read), stat-checked to
    be a regular file within the per-chunk cap before any byte is read,
    read with a hard bound, and re-verified against its hash. Presence
    (has/missing/hashes) means *verified* presence: a corrupted,
    truncated, oversized, or non-regular file counts as absent, so a
    downloader will refetch it instead of failing playback forever.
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

    def _read_verified(self, path: Path, digest: str) -> bytes:
        """Return the chunk at *path*, verified, or raise plainly.

        KeyError if absent (including a deleted root); ValueError if
        present but unsafe or corrupt (symlink, FIFO/device/directory,
        oversized, hash mismatch, unreadable). Never follows a symlink,
        never blocks on a special file, never reads past the chunk cap.
        """
        flags = os.O_RDONLY
        for flag_name in ("O_NOFOLLOW", "O_NONBLOCK", "O_CLOEXEC"):
            flags |= getattr(os, flag_name, 0)
        try:
            fd = os.open(path, flags)
        except (FileNotFoundError, NotADirectoryError):
            raise KeyError(digest) from None
        except OSError as error:
            # ELOOP (symlink), EACCES, ...: present but not safely readable.
            raise ValueError(
                f"stored chunk {digest} cannot be read safely: "
                f"{error.strerror or error}"
            ) from None
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode):
                raise ValueError(
                    f"stored chunk {digest} is not a regular file"
                )
            if info.st_size > MAX_CHUNK_BYTES:
                raise ValueError(
                    f"stored chunk {digest} is {info.st_size} bytes; "
                    f"the limit is {MAX_CHUNK_BYTES} bytes per chunk"
                )
            parts: list[bytes] = []
            remaining = MAX_CHUNK_BYTES + 1  # hard bound, whatever stat said
            while remaining > 0:
                block = os.read(fd, min(DEFAULT_CHUNK_SIZE, remaining))
                if not block:
                    break
                parts.append(block)
                remaining -= len(block)
        except OSError as error:
            raise ValueError(
                f"stored chunk {digest} cannot be read safely: "
                f"{error.strerror or error}"
            ) from None
        finally:
            os.close(fd)
        raw = b"".join(parts)
        if len(raw) > MAX_CHUNK_BYTES:
            raise ValueError(
                f"stored chunk {digest} exceeds the "
                f"{MAX_CHUNK_BYTES}-byte per-chunk limit"
            )
        if hash_bytes(raw) != digest:
            raise ValueError(
                f"stored chunk {digest} is corrupted on disk"
            )
        return raw

    def _store(self, digest: str, raw: bytes) -> None:
        path = self._path_for(digest)
        try:
            self._read_verified(path, digest)
            return  # Already stored and intact.
        except (KeyError, ValueError):
            pass  # Absent or corrupt/unsafe: (re)write it below.
        try:
            self._root.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise ValueError(
                f"chunk store root {self._root} is not usable: "
                f"{error.strerror or error}"
            ) from None
        try:
            existing = os.lstat(path)
        except OSError:
            existing = None
        if existing is not None and stat.S_ISDIR(existing.st_mode):
            raise ValueError(
                f"stored chunk {digest} is blocked by a directory"
            )
        fd, temp_name = tempfile.mkstemp(dir=self._root, prefix=".tmp-")
        try:
            os.fchmod(fd, 0o600)  # private listening; never world-readable
            with os.fdopen(fd, "wb") as handle:
                handle.write(raw)
                handle.flush()
                os.fsync(handle.fileno())
            # Replaces the final name itself; a planted symlink/FIFO at
            # that name is unlinked by the rename, never followed.
            os.replace(temp_name, path)
        except IsADirectoryError:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            raise ValueError(
                f"stored chunk {digest} is blocked by a directory"
            ) from None
        except BaseException:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            raise
        # Best-effort directory fsync so the rename itself is durable.
        try:
            dir_fd = os.open(self._root, os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            pass

    def get(self, chunk_hash: str) -> bytes:
        path = self._path_for(chunk_hash)  # ValueError on malformed hash.
        return self._read_verified(path, chunk_hash)

    def has(self, chunk_hash: str) -> bool:
        # Verified presence only (see class docstring). A malformed hash
        # is never a path, so it is simply absent.
        if not is_valid_hash(chunk_hash):
            return False
        try:
            self._read_verified(self._root / chunk_hash, chunk_hash)
        except (KeyError, ValueError):
            return False
        return True

    def missing(self, hashes: list[str]) -> list[str]:
        wanted = _check_hash_list(hashes)
        return [entry for entry in wanted if not self.has(entry)]

    def hashes(self) -> list[str]:
        # Only verified chunks count; temp files, foreign files, and
        # corrupted/planted entries are ignored. A deleted root is an
        # empty store, not an error.
        try:
            names = os.listdir(self._root)
        except OSError:
            return []
        return sorted(
            name
            for name in names
            if is_valid_hash(name) and self.has(name)
        )

    def __len__(self) -> int:
        return len(self.hashes())

    def __contains__(self, chunk_hash: object) -> bool:
        return self.has(chunk_hash)  # type: ignore[arg-type]
