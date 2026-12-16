"""Ed25519 signing (RFC 8032) using only the Python standard library.

This is a from-scratch implementation of the Edwards-curve Digital
Signature Algorithm over Curve25519, as specified by RFC 8032, using
SHA-512 from :mod:`hashlib` for hashing.  It exists so VOX needs no
third-party dependency to sign catalogs and curator collections: a cheap
phone with nothing but Python can still verify who published what.

Keys and signatures cross this module's boundary as lowercase hex
strings:

- private key: the 32-byte seed, 64 hex characters;
- public key: the 32-byte encoded point, 64 hex characters;
- signature: the 64-byte ``R || S`` value, 128 hex characters.

Verification is deliberately strict.  ``verify`` never raises; it
returns ``False`` for any malformed input, for non-canonical point
encodings, for a scalar ``S`` that is not below the group order ``L``,
and for public keys or ``R`` values that are not in the prime-order
subgroup (which rejects identity and other small-order points, the
classic forgery vector against lax verifiers).  Honest signatures from
any conforming Ed25519 implementation always satisfy these checks:
their public key and ``R`` are multiples of the base point, hence in
the prime-order subgroup, and their ``S`` is reduced modulo ``L``.

Honest limitation: pure-Python big-integer arithmetic is not
constant-time, so signing is not hardened against a local attacker who
can measure fine-grained timing or cache behaviour on the same device.
That is acceptable for VOX's threat model (signing a catalog on one's
own machine, verifying anywhere), and it is stated here rather than
hidden.  Where a comparison is cheap to make constant-ish -- the
canonical re-encoding check during verification -- ``hmac.compare_digest``
is used.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from functools import lru_cache

__all__ = [
    "generate_keypair",
    "public_from_private",
    "sign",
    "verify",
    "validate_public_key",
    "validate_signature",
]

# Field prime p = 2**255 - 19 and prime subgroup order L (RFC 8032, 5.1).
_P = 2**255 - 19
_L = 2**252 + 27742317777372353535851937790883648493

# Curve parameter d = -121665 / 121666 (mod p) for the twisted Edwards
# curve -x**2 + y**2 = 1 + d * x**2 * y**2.
_D = (-121665 * pow(121666, _P - 2, _P)) % _P
_D2 = (2 * _D) % _P

# sqrt(-1) modulo p, used when recovering x from y.
_I = pow(2, (_P - 1) // 4, _P)

_HEX_DIGITS = frozenset("0123456789abcdefABCDEF")

# A point in extended twisted Edwards coordinates (X, Y, Z, T) with
# x = X / Z, y = Y / Z and x * y = T / Z.  Extended coordinates let
# addition and doubling run without a modular inversion per step, which
# keeps pure-Python scalar multiplication comfortably fast.
_Point = tuple[int, int, int, int]
_IDENTITY: _Point = (0, 1, 1, 0)


def _recover_x(y: int, sign: int) -> int | None:
    """Recover the x coordinate for ``y`` with the given sign bit.

    Returns ``None`` when no curve point has this y coordinate, or when
    the encoding is the non-canonical "negative zero" (x == 0 with the
    sign bit set), which RFC 8032 decoding must reject.
    """
    y2 = (y * y) % _P
    numerator = (y2 - 1) % _P
    denominator = (_D * y2 + 1) % _P
    if denominator == 0:
        return None
    xx = (numerator * pow(denominator, _P - 2, _P)) % _P
    x = pow(xx, (_P + 3) // 8, _P)
    if (x * x - xx) % _P != 0:
        x = (x * _I) % _P
    if (x * x - xx) % _P != 0:
        return None
    if x == 0:
        if sign:
            return None
        return 0
    if (x & 1) != sign:
        x = _P - x
    return x


def _base_point() -> _Point:
    """The Ed25519 base point B: y = 4/5, with even x (RFC 8032, 5.1)."""
    y = (4 * pow(5, _P - 2, _P)) % _P
    x = _recover_x(y, 0)
    if x is None:  # pragma: no cover - mathematically impossible
        raise ArithmeticError("base point recovery failed")
    return (x, y, 1, (x * y) % _P)


_B = _base_point()


def _point_add(p1: _Point, p2: _Point) -> _Point:
    """Add two points in extended coordinates (a = -1 formulas)."""
    x1, y1, z1, t1 = p1
    x2, y2, z2, t2 = p2
    a = ((y1 - x1) * (y2 - x2)) % _P
    b = ((y1 + x1) * (y2 + x2)) % _P
    c = (_D2 * t1 * t2) % _P
    d = (2 * z1 * z2) % _P
    e = (b - a) % _P
    f = (d - c) % _P
    g = (d + c) % _P
    h = (b + a) % _P
    return ((e * f) % _P, (g * h) % _P, (f * g) % _P, (e * h) % _P)


def _point_double(p1: _Point) -> _Point:
    """Double a point in extended coordinates (a = -1 formulas)."""
    x1, y1, z1, _t1 = p1
    a = (x1 * x1) % _P
    b = (y1 * y1) % _P
    c = (2 * z1 * z1) % _P
    d = (-a) % _P
    e = ((x1 + y1) * (x1 + y1) - a - b) % _P
    g = (d + b) % _P
    f = (g - c) % _P
    h = (d - b) % _P
    return ((e * f) % _P, (g * h) % _P, (f * g) % _P, (e * h) % _P)


def _scalar_mult(scalar: int, point: _Point) -> _Point:
    """Return ``scalar * point`` by double-and-add (not constant-time)."""
    result = _IDENTITY
    addend = point
    while scalar > 0:
        if scalar & 1:
            result = _point_add(result, addend)
        addend = _point_double(addend)
        scalar >>= 1
    return result


def _points_equal(p1: _Point, p2: _Point) -> bool:
    """Projective equality: compare x and y by cross-multiplication."""
    x1, y1, z1, _t1 = p1
    x2, y2, z2, _t2 = p2
    return (x1 * z2 - x2 * z1) % _P == 0 and (y1 * z2 - y2 * z1) % _P == 0


def _encode_point(point: _Point) -> bytes:
    """Encode a point as 32 bytes: little-endian y, top bit = sign of x."""
    x, y, z, _t = point
    z_inv = pow(z, _P - 2, _P)
    affine_x = (x * z_inv) % _P
    affine_y = (y * z_inv) % _P
    bits = affine_y | ((affine_x & 1) << 255)
    return bits.to_bytes(32, "little")


def _decode_point(data: bytes) -> _Point | None:
    """Decode a 32-byte point encoding, rejecting non-canonical input.

    Returns ``None`` for a y coordinate at or above the field prime, a
    y with no matching x on the curve, the negative-zero encoding, or
    any encoding that does not round-trip byte-for-byte.
    """
    if len(data) != 32:
        return None
    bits = int.from_bytes(data, "little")
    sign = bits >> 255
    y = bits & ((1 << 255) - 1)
    if y >= _P:
        return None
    x = _recover_x(y, sign)
    if x is None:
        return None
    # Defence in depth: the recovered point must satisfy the curve
    # equation -x**2 + y**2 = 1 + d * x**2 * y**2 (mod p).
    x2 = (x * x) % _P
    y2 = (y * y) % _P
    if (-x2 + y2 - 1 - _D * x2 * y2) % _P != 0:
        return None
    point = (x, y, 1, (x * y) % _P)
    # Canonical-encoding check, compared in constant-ish time.
    if not hmac.compare_digest(_encode_point(point), data):
        return None
    return point


@lru_cache(maxsize=256)
def _in_prime_subgroup(point: _Point) -> bool:
    """True iff the point is a non-identity member of the order-L subgroup.

    This rejects the identity and every small-order point (orders
    dividing the cofactor 8), as well as mixed-order points that carry
    a small-order component.  Cached (bounded) because catalog
    validation re-checks the same curator key and signature on every
    ``validate``/``payload_dict``/``verify`` call, and each check is a
    full scalar multiplication in pure Python.
    """
    if _points_equal(point, _IDENTITY):
        return False
    return _points_equal(_scalar_mult(_L, point), _IDENTITY)


def _parse_hex(value: object, expected_chars: int) -> bytes | None:
    """Parse an exact-length hex string, or return ``None`` if malformed.

    Unlike ``bytes.fromhex`` this rejects embedded whitespace and any
    other non-hex character, so encodings stay canonical in shape.
    Uppercase hex is accepted on input; output is always lowercase.
    """
    if not isinstance(value, str):
        return None
    if len(value) != expected_chars:
        return None
    if any(char not in _HEX_DIGITS for char in value):
        return None
    return bytes.fromhex(value)


def _message_bytes(message: object) -> bytes | None:
    """Coerce a bytes-like message to ``bytes``, else return ``None``."""
    if isinstance(message, (bytes, bytearray, memoryview)):
        return bytes(message)
    return None


def _expand_seed(seed: bytes) -> tuple[int, bytes]:
    """Hash and clamp a 32-byte seed into (secret scalar, nonce prefix)."""
    digest = hashlib.sha512(seed).digest()
    scalar = int.from_bytes(digest[:32], "little")
    scalar &= (1 << 254) - 8  # clear low 3 bits and the top bit
    scalar |= 1 << 254  # set the second-highest bit
    return scalar, digest[32:]


def _private_seed(private_hex: object) -> bytes:
    """Validate a private-key hex string, raising ``ValueError`` if bad."""
    seed = _parse_hex(private_hex, 64)
    if seed is None:
        raise ValueError(
            "private key must be 64 hex characters (a 32-byte seed)"
        )
    return seed


def generate_keypair(seed: bytes | None = None) -> tuple[str, str]:
    """Generate an Ed25519 keypair as ``(private_hex, public_hex)``.

    With no argument the 32-byte seed comes from the operating system's
    cryptographic random source.  Passing ``seed`` (exactly 32 bytes)
    derives the keypair deterministically, which is how the RFC 8032
    test vectors are reproduced.  The private hex is the seed itself,
    so it must be kept secret; anyone holding it can sign.
    """
    if seed is None:
        seed_bytes = secrets.token_bytes(32)
    else:
        coerced = _message_bytes(seed)
        if coerced is None or len(coerced) != 32:
            raise ValueError("seed must be exactly 32 bytes")
        seed_bytes = coerced
    scalar, _prefix = _expand_seed(seed_bytes)
    public = _encode_point(_scalar_mult(scalar, _B))
    return seed_bytes.hex(), public.hex()


def public_from_private(private_hex: str) -> str:
    """Return the public key hex for a private seed hex string."""
    _private, public = generate_keypair(_private_seed(private_hex))
    return public


def validate_public_key(public_hex: str) -> str:
    """Validate a public key; return it normalized to lowercase hex.

    Raises ``ValueError`` unless *public_hex* is exactly 64 hex
    characters encoding a canonical, non-identity point in the
    prime-order subgroup -- the same bar :func:`verify` applies, so a
    catalog carrying a malformed or small-order curator key is refused
    at validation time instead of only failing verification later.
    """
    public = _parse_hex(public_hex, 64)
    if public is None:
        raise ValueError(
            "public key must be 64 hex characters (a 32-byte encoded point)"
        )
    point = _decode_point(public)
    if point is None or not _in_prime_subgroup(point):
        raise ValueError(
            "public key is not a valid Ed25519 point in the "
            "prime-order subgroup"
        )
    return public.hex()


def validate_signature(signature_hex: str) -> str:
    """Validate a signature's shape; return it as lowercase hex.

    Raises ``ValueError`` unless *signature_hex* is exactly 128 hex
    characters whose ``S`` half is below the group order ``L`` and
    whose ``R`` half is a canonical, non-identity point in the
    prime-order subgroup.  This checks well-formedness only; whether
    the signature actually signs a given message under a given key is
    :func:`verify`'s job.
    """
    signature = _parse_hex(signature_hex, 128)
    if signature is None:
        raise ValueError(
            "signature must be 128 hex characters (64 bytes, R || S)"
        )
    if int.from_bytes(signature[32:], "little") >= _L:
        raise ValueError("signature S value is not below the group order")
    r_point = _decode_point(signature[:32])
    if r_point is None or not _in_prime_subgroup(r_point):
        raise ValueError(
            "signature R value is not a valid Ed25519 point in the "
            "prime-order subgroup"
        )
    return signature.hex()


def sign(private_hex: str, message: bytes) -> str:
    """Sign ``message`` with the private seed; return signature hex.

    Ed25519 signing is deterministic (RFC 8032, 5.1.6): the same key
    and message always produce the same 128-hex-character signature.
    Raises ``ValueError`` for a malformed private key or a message
    that is not bytes-like.
    """
    seed = _private_seed(private_hex)
    message_bytes = _message_bytes(message)
    if message_bytes is None:
        raise ValueError("message must be bytes")
    scalar, prefix = _expand_seed(seed)
    public = _encode_point(_scalar_mult(scalar, _B))

    nonce = int.from_bytes(
        hashlib.sha512(prefix + message_bytes).digest(), "little"
    ) % _L
    r_encoded = _encode_point(_scalar_mult(nonce, _B))
    challenge = int.from_bytes(
        hashlib.sha512(r_encoded + public + message_bytes).digest(),
        "little",
    ) % _L
    s_value = (nonce + challenge * scalar) % _L
    return (r_encoded + s_value.to_bytes(32, "little")).hex()


def verify(public_hex: str, message: bytes, signature_hex: str) -> bool:
    """Return True iff ``signature_hex`` is a valid signature of ``message``.

    Never raises: malformed hex, wrong lengths, non-bytes messages,
    non-canonical point encodings, ``S >= L``, and public keys or ``R``
    values outside the prime-order subgroup (including identity and
    other small-order points) all return ``False``.
    """
    try:
        public = _parse_hex(public_hex, 64)
        signature = _parse_hex(signature_hex, 128)
        message_bytes = _message_bytes(message)
        if public is None or signature is None or message_bytes is None:
            return False

        r_encoded = signature[:32]
        s_value = int.from_bytes(signature[32:], "little")
        if s_value >= _L:
            return False

        public_point = _decode_point(public)
        r_point = _decode_point(r_encoded)
        if public_point is None or r_point is None:
            return False
        if not _in_prime_subgroup(public_point):
            return False
        if not _in_prime_subgroup(r_point):
            return False

        challenge = int.from_bytes(
            hashlib.sha512(r_encoded + public + message_bytes).digest(),
            "little",
        ) % _L
        # The verification equation: [S]B == R + [k]A.
        left = _scalar_mult(s_value, _B)
        right = _point_add(r_point, _scalar_mult(challenge, public_point))
        return _points_equal(left, right)
    except Exception:
        # Verification faces untrusted input; any surprise is a
        # rejection, never a crash in the caller's face.
        return False
