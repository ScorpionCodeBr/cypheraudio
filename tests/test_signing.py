"""Tests for cypheraudio.signing (Ed25519, RFC 8032).

The anchor is the RFC 8032 TEST 1 vector: an independent, published
oracle.  The forgery tests below construct signatures that satisfy the
raw verification equation but must still be rejected (identity or
small-order public key, identity R, non-canonical S), so they fail if
the strictness checks are ever removed.
"""

import hashlib
import os
import unittest

from cypheraudio.signing import (
    generate_keypair,
    public_from_private,
    sign,
    verify,
)

# RFC 8032, section 7.1, TEST 1 (empty message).
RFC1_SECRET = (
    "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60"
)
RFC1_PUBLIC = (
    "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"
)
RFC1_SIGNATURE = (
    "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155"
    "5fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"
)

# Group order L and field prime p, copied from RFC 8032 section 5.1 so
# the forgery constructions do not borrow constants from the code under
# test.
L = 2**252 + 27742317777372353535851937790883648493
P = 2**255 - 19

# Encoded base point B (y = 4/5, even x) and encoded identity (y = 1).
BASE_POINT_HEX = "58" + "66" * 31
IDENTITY_HEX = "01" + "00" * 31
# The order-2 point (x = 0, y = -1): little-endian encoding of p - 1.
ORDER_TWO_HEX = (P - 1).to_bytes(32, "little").hex()


def _flip_hex_char(hex_text, index):
    """Return hex_text with one hex digit changed to a different digit."""
    original = hex_text[index]
    replacement = "0" if original != "0" else "1"
    return hex_text[:index] + replacement + hex_text[index + 1 :]


class TestRfc8032Vector(unittest.TestCase):
    def test_public_key_derivation(self):
        self.assertEqual(public_from_private(RFC1_SECRET), RFC1_PUBLIC)

    def test_generate_keypair_from_seed(self):
        private_hex, public_hex = generate_keypair(
            bytes.fromhex(RFC1_SECRET)
        )
        self.assertEqual(private_hex, RFC1_SECRET)
        self.assertEqual(public_hex, RFC1_PUBLIC)

    def test_sign_empty_message(self):
        self.assertEqual(sign(RFC1_SECRET, b""), RFC1_SIGNATURE)

    def test_verify_empty_message(self):
        self.assertTrue(verify(RFC1_PUBLIC, b"", RFC1_SIGNATURE))

    def test_signing_is_deterministic(self):
        self.assertEqual(
            sign(RFC1_SECRET, b"deterministic"),
            sign(RFC1_SECRET, b"deterministic"),
        )


class TestRoundTrips(unittest.TestCase):
    def test_random_seeds_and_messages(self):
        messages = [
            b"",
            b"a",
            b"conhecimento que ninguem pode calar",
            bytes(range(256)),
            os.urandom(4096),
        ]
        for message in messages:
            private_hex, public_hex = generate_keypair(os.urandom(32))
            self.assertEqual(len(private_hex), 64)
            self.assertEqual(len(public_hex), 64)
            self.assertEqual(public_from_private(private_hex), public_hex)
            signature = sign(private_hex, message)
            self.assertEqual(len(signature), 128)
            self.assertTrue(verify(public_hex, message, signature))

    def test_generated_keypairs_are_fresh(self):
        first = generate_keypair()
        second = generate_keypair()
        self.assertNotEqual(first, second)
        for private_hex, public_hex in (first, second):
            self.assertEqual(len(private_hex), 64)
            self.assertEqual(public_from_private(private_hex), public_hex)
            signature = sign(private_hex, b"fresh key")
            self.assertTrue(verify(public_hex, b"fresh key", signature))

    def test_outputs_are_lowercase_hex(self):
        private_hex, public_hex = generate_keypair(os.urandom(32))
        signature = sign(private_hex, b"case")
        for text in (private_hex, public_hex, signature):
            self.assertEqual(text, text.lower())
            int(text, 16)  # parses as hex

    def test_uppercase_hex_input_is_accepted(self):
        signature = sign(RFC1_SECRET.upper(), b"shouting")
        self.assertTrue(
            verify(RFC1_PUBLIC.upper(), b"shouting", signature.upper())
        )

    def test_bytes_like_messages(self):
        signature = sign(RFC1_SECRET, bytearray(b"mutable"))
        self.assertTrue(
            verify(RFC1_PUBLIC, memoryview(b"mutable"), signature)
        )


class TestTampering(unittest.TestCase):
    def setUp(self):
        self.message = b"catalog entry, chapter 1"
        self.signature = sign(RFC1_SECRET, self.message)

    def test_tampered_message(self):
        self.assertFalse(
            verify(RFC1_PUBLIC, b"catalog entry, chapter 2", self.signature)
        )
        self.assertFalse(verify(RFC1_PUBLIC, b"", self.signature))

    def test_tampered_signature_r_half(self):
        for index in (0, 31, 63):
            forged = _flip_hex_char(self.signature, index)
            self.assertFalse(verify(RFC1_PUBLIC, self.message, forged))

    def test_tampered_signature_s_half(self):
        for index in (64, 100, 127):
            forged = _flip_hex_char(self.signature, index)
            self.assertFalse(verify(RFC1_PUBLIC, self.message, forged))

    def test_wrong_public_key(self):
        _private, other_public = generate_keypair(os.urandom(32))
        self.assertFalse(verify(other_public, self.message, self.signature))

    def test_signature_for_other_message(self):
        other_signature = sign(RFC1_SECRET, b"another chapter")
        self.assertFalse(
            verify(RFC1_PUBLIC, self.message, other_signature)
        )


class TestStrictVerification(unittest.TestCase):
    """Inputs that must be rejected even when the equation would hold."""

    def test_s_plus_l_malleability_rejected(self):
        # [S + L]B == [S]B, so a lax verifier accepts this; S >= L must
        # be rejected as non-canonical.
        signature = bytes.fromhex(sign(RFC1_SECRET, b"malleable"))
        s_value = int.from_bytes(signature[32:], "little")
        forged = signature[:32] + (s_value + L).to_bytes(32, "little")
        self.assertFalse(verify(RFC1_PUBLIC, b"malleable", forged.hex()))

    def test_s_at_or_above_l_rejected(self):
        signature = bytes.fromhex(sign(RFC1_SECRET, b"range"))
        for bad_s in (L, L + 1, 2**255 - 1, 2**256 - 1):
            forged = signature[:32] + bad_s.to_bytes(32, "little")
            self.assertFalse(verify(RFC1_PUBLIC, b"range", forged.hex()))

    def test_identity_public_key_forgery_rejected(self):
        # With A = identity, [S]B == R + [k]A holds for R = B, S = 1,
        # for any message.  Only the small-order check stops this.
        forged_signature = BASE_POINT_HEX + "01" + "00" * 31
        self.assertFalse(
            verify(IDENTITY_HEX, b"anything at all", forged_signature)
        )

    def test_small_order_public_key_forgery_rejected(self):
        # A = the order-2 point.  When the challenge k is even,
        # [k]A is the identity, so R = B, S = 1 satisfies the raw
        # equation.  Find such a message and confirm rejection.
        r_encoded = bytes.fromhex(BASE_POINT_HEX)
        a_encoded = bytes.fromhex(ORDER_TWO_HEX)
        for counter in range(1000):
            message = b"small order " + str(counter).encode()
            challenge = (
                int.from_bytes(
                    hashlib.sha512(r_encoded + a_encoded + message).digest(),
                    "little",
                )
                % L
            )
            if challenge % 2 == 0:
                break
        else:  # pragma: no cover - an even k appears within a few tries
            self.fail("no even challenge found")
        forged_signature = BASE_POINT_HEX + "01" + "00" * 31
        self.assertFalse(verify(ORDER_TWO_HEX, message, forged_signature))

    def test_identity_r_forgery_rejected(self):
        # Knowing the secret scalar a (re-derived here from the RFC
        # clamping rule), S = k*a makes [S]B == identity + [k]A hold.
        # R must still be rejected as a small-order point.
        digest = hashlib.sha512(bytes.fromhex(RFC1_SECRET)).digest()
        scalar = int.from_bytes(digest[:32], "little")
        scalar &= (1 << 254) - 8
        scalar |= 1 << 254
        message = b"identity r"
        challenge = (
            int.from_bytes(
                hashlib.sha512(
                    bytes.fromhex(IDENTITY_HEX)
                    + bytes.fromhex(RFC1_PUBLIC)
                    + message
                ).digest(),
                "little",
            )
            % L
        )
        s_value = (challenge * scalar) % L
        forged = IDENTITY_HEX + s_value.to_bytes(32, "little").hex()
        self.assertFalse(verify(RFC1_PUBLIC, message, forged))

    def test_noncanonical_y_at_or_above_p_rejected(self):
        signature = sign(RFC1_SECRET, b"canonical")
        # y == p and y == p with the sign bit set are both >= p once
        # the sign bit is masked out, hence non-canonical encodings.
        for bad_y in (P, P + 1, 2**255 - 1):
            bad_public = bad_y.to_bytes(32, "little").hex()
            self.assertFalse(verify(bad_public, b"canonical", signature))
        bad_public = (P | (1 << 255)).to_bytes(32, "little").hex()
        self.assertFalse(verify(bad_public, b"canonical", signature))

    def test_negative_zero_encoding_rejected(self):
        # y = 1, x = 0, but the sign bit claims x is negative.
        signature = sign(RFC1_SECRET, b"zero")
        negative_zero = "01" + "00" * 30 + "80"
        self.assertFalse(verify(negative_zero, b"zero", signature))

    def test_point_not_on_curve_rejected(self):
        # Find a small y whose x-squared is a quadratic non-residue,
        # using the Legendre symbol computed independently here.
        d = (-121665 * pow(121666, P - 2, P)) % P
        bad_public = None
        for y in range(2, 100):
            xx = ((y * y - 1) * pow(d * y * y + 1, P - 2, P)) % P
            if pow(xx, (P - 1) // 2, P) == P - 1:
                bad_public = y.to_bytes(32, "little").hex()
                break
        self.assertIsNotNone(bad_public)
        signature = sign(RFC1_SECRET, b"off curve")
        self.assertFalse(verify(bad_public, b"off curve", signature))


class TestMalformedInput(unittest.TestCase):
    """verify returns False (never raises) on any malformed input."""

    def setUp(self):
        self.signature = sign(RFC1_SECRET, b"well formed")

    def test_malformed_public_keys(self):
        bad_values = [
            None,
            123,
            b"d7" * 32,
            "",
            RFC1_PUBLIC[:-2],  # too short
            RFC1_PUBLIC + "00",  # too long
            "zz" * 32,  # not hex
            RFC1_PUBLIC[:10] + " " + RFC1_PUBLIC[11:],  # embedded space
            "0x" + RFC1_PUBLIC[2:],  # prefix is not hex content
        ]
        for bad in bad_values:
            self.assertFalse(verify(bad, b"well formed", self.signature))

    def test_malformed_signatures(self):
        bad_values = [
            None,
            456,
            bytes(64),
            "",
            self.signature[:-2],
            self.signature + "00",
            "gg" * 64,
            self.signature[:20] + "\n" + self.signature[21:],
        ]
        for bad in bad_values:
            self.assertFalse(verify(RFC1_PUBLIC, b"well formed", bad))

    def test_malformed_messages(self):
        for bad in (None, 789, "well formed", ["well formed"]):
            self.assertFalse(verify(RFC1_PUBLIC, bad, self.signature))

    def test_all_zero_and_all_ones(self):
        self.assertFalse(verify("00" * 32, b"x", "00" * 64))
        self.assertFalse(verify("ff" * 32, b"x", "ff" * 64))


class TestInvalidArgumentsRaise(unittest.TestCase):
    """The signing side raises ValueError with a plain message."""

    def test_generate_keypair_bad_seed(self):
        for bad_seed in (b"", b"\x00" * 31, b"\x00" * 33, "a" * 32, 42):
            with self.assertRaises(ValueError):
                generate_keypair(bad_seed)

    def test_public_from_private_bad_key(self):
        for bad in (None, "", "zz" * 32, RFC1_SECRET[:-2]):
            with self.assertRaises(ValueError):
                public_from_private(bad)

    def test_sign_bad_key_or_message(self):
        with self.assertRaises(ValueError):
            sign("not hex at all, really", b"message")
        with self.assertRaises(ValueError):
            sign(RFC1_SECRET, "message as text")


if __name__ == "__main__":
    unittest.main()
