"""The exact clock at the end of the file: Ogg granule, M4A moov.

A 1 MiB head window left every long Ogg estimated (measured on the
public shelf before this fix: mean error 1.64%, worst 6.43%, n=30)
and a recorder's M4A -- moov last -- with no clock at all. Both
clocks sit at the end and are now read by offset, bounded: the Ogg
final pages (CRC-checked chain, end of stream) and the ISO-BMFF box
walk (sixteen bytes a box, media never read).

Oracles are independent: pages and boxes hand-built from the format
layouts (the test CRC is bit-by-bit from the Ogg specification, not
the probe's table), expected numbers arithmetic on the declared
fields, and a real shelf Ogg against the duration shelf.json
publishes for it. Real files were also checked by hand before
landing, encoded locally from a public-domain shelf track: Vorbis
n=30 all exact (worst 25 ms from the published duration), Opus
728.367 s (the encoder's reader says 728.374, the pre-skip it does
not subtract), moov-at-the-end M4A 728.368 s against 728.367, from
six reads totalling 144 bytes past the head. AAC behind an ID3 tag
was investigated and left out: the common encoder refuses to write
one into ADTS at all, and no browser here can prove the glued
result plays -- cataloguing what may not play is the failure this
project keeps refusing.
"""

import hashlib
import json
import struct
import tempfile
import unittest
from pathlib import Path

from cypheraudio.audio_probe import duration_from_tail, probe_bytes
from cypheraudio.manifest import Chapter, WorkManifest
from cypheraudio.network import NetworkService

ROOT = Path(__file__).resolve().parent.parent


def ogg_crc(data):
    """Bit-by-bit from the specification: poly 0x04C11DB7, init 0."""
    crc = 0
    for byte in data:
        crc ^= byte << 24
        for _ in range(8):
            crc = ((crc << 1) ^ 0x04C11DB7) & 0xFFFFFFFF \
                if crc & 0x80000000 else (crc << 1) & 0xFFFFFFFF
    return crc


def page(payload, granule, sequence, serial=7, flags=0):
    segments = bytes([255] * (len(payload) // 255)
                     + [len(payload) % 255])
    head = (b"OggS\x00" + bytes([flags]) + struct.pack("<q", granule)
            + struct.pack("<II", serial, sequence) + bytes(4)
            + bytes([len(segments)]) + segments)
    whole = head + payload
    return whole[:22] + struct.pack("<I", ogg_crc(whole)) + whole[26:]


VORBIS_ID = (b"\x01vorbis" + struct.pack("<I", 0) + bytes([2])
             + struct.pack("<I", 44100) + bytes(14))
OPUS_ID = (b"OpusHead\x01\x02" + struct.pack("<H", 312)
           + struct.pack("<I", 48000) + bytes(3))


def ogg(pages=40, seconds=100, ident=VORBIS_ID, rate=44100,
        payload=4000, **tail):
    """A stream whose final granule is exactly ``seconds``."""
    parts = [page(ident, 0, 0, flags=0x02)]
    for index in range(1, pages):
        granule = seconds * rate * index // pages
        parts.append(page(bytes(payload), granule, index))
    parts.append(page(bytes(100), tail.pop("granule", seconds * rate),
                      pages, flags=tail.pop("flags", 0x04),
                      serial=tail.pop("serial", 7)))
    assert not tail
    return b"".join(parts)


def reader_of(data, reads=None):
    def read_at(offset, count):
        if reads is not None:
            reads.append((offset, count))
        return data[offset:offset + count]
    return read_at


def box(kind, payload=b""):
    return struct.pack(">I", 8 + len(payload)) + kind + payload


def mvhd(seconds=90, timescale=1000):
    return box(b"mvhd", b"\x00\0\0\0" + bytes(8)
               + struct.pack(">II", timescale, seconds * timescale)
               + bytes(80))


FTYP = box(b"ftyp", b"M4A " + struct.pack(">I", 512) + b"M4A isom")


def m4a(mdat=2_000_000, seconds=90, extra=b""):
    return (FTYP + box(b"free") + box(b"mdat", bytes(mdat)) + extra
            + box(b"moov", box(b"free", bytes(64)) + mvhd(seconds)))


class OggTail(unittest.TestCase):
    def exact(self, data, head=1024):
        return duration_from_tail(reader_of(data), len(data), data[:head])

    def test_vorbis_and_opus_exact_pre_skip_subtracted(self):
        self.assertEqual(self.exact(ogg()), 100.0)
        # Opus granule counts 312 pre-skip samples nobody hears.
        data = ogg(ident=OPUS_ID, rate=48000, granule=100 * 48000 + 312)
        self.assertEqual(self.exact(data), 100.0)
        self.assertEqual(probe_bytes(data).duration_seconds, 100.0)

    def test_bounded_tail_read_whatever_the_chapter_weighs(self):
        data = ogg(pages=400, payload=8000)  # over 3 MB
        reads = []
        self.assertEqual(duration_from_tail(
            reader_of(data, reads), len(data), data[:1024]), 100.0)
        self.assertEqual(len(reads), 1)
        self.assertLessEqual(reads[0][1], 132 * 1024)

    def test_every_doubt_keeps_the_estimate(self):
        good = ogg()
        cases = {
            "chained other serial": ogg(serial=9),
            "no end of stream": ogg(flags=0),
            "granule -1": ogg(granule=-1),
            "truncated tail": good[:-30],
            "junk glued on": good + b"junk" * 40,
            "absurd granule": ogg(granule=44100 * 10 ** 9),
            "backwards granule": ogg(granule=100),
        }
        broken = bytearray(good)
        broken[-50] ^= 0xFF  # payload bit flip: the CRC must catch it
        cases["bad crc"] = bytes(broken)
        for name, data in cases.items():
            with self.subTest(name):
                self.assertIsNone(self.exact(data))


class M4aTail(unittest.TestCase):
    def test_moov_at_the_end_from_a_few_small_reads(self):
        data = m4a()
        self.assertIsNone(probe_bytes(
            data[:1024 * 1024], total_size=len(data)).duration_seconds)
        reads = []
        self.assertEqual(duration_from_tail(
            reader_of(data, reads), len(data), data[:1024]), 90.0)
        self.assertLess(sum(count for _o, count in reads), 512)

    def test_every_doubt_means_no_clock(self):
        cases = {
            "absurd mvhd": m4a(seconds=4_000_000),
            "no mdat": FTYP + box(b"moov", mvhd()),
            "junk past the moov": m4a() + b"junk",
            "box flood": m4a(extra=box(b"free") * 500),
            "insane box": FTYP + struct.pack(">I", 4) + b"mdat" + bytes(99),
        }
        for name, data in cases.items():
            with self.subTest(name):
                self.assertIsNone(duration_from_tail(
                    reader_of(data), len(data), data[:1024]))


class StatusClock(unittest.TestCase):
    def service_with(self, data, raw):
        service = NetworkService(
            data, node_port=0, lan_port=0, sync_interval=3600,
            enable_dht=False, enable_upnp=False, enable_lan=False,
            seed_starter=False)
        service.config["enabled"] = True
        hashes = []
        for start in range(0, len(raw), 262144):
            blob = raw[start:start + 262144]
            digest = hashlib.sha256(blob).hexdigest()
            hashes.append(digest)
            service.store.put_chunk(digest, blob)
        manifest = WorkManifest(
            title="Obra", author="Autora", language="pt-BR",
            license="CC0", created_at="", chapters=[Chapter(
                id="c1", title="Capítulo 1", start_seconds=0.0,
                duration_seconds=60.0, chunk_hashes=hashes,
                size_bytes=len(raw), language="pt-BR")])
        service.store.put_manifest(manifest.work_id, manifest.to_dict())
        service.own_work_ids.add(manifest.work_id)
        return next(w for w in service.status()["works"]
                    if w["work_id"] == manifest.work_id)

    def test_real_shelf_ogg_exact_not_estimated(self):
        shelf = json.loads((ROOT / "site/shelf.json").read_text())
        track = next(t for t in shelf if t["file"].endswith(
            "bach-italian-concerto-bwv-971-1.ogg"))
        raw = (ROOT / "site" / track["file"]).read_bytes()
        with tempfile.TemporaryDirectory() as data:
            row = self.service_with(data, raw)
        self.assertFalse(row["duration_estimated"])
        self.assertAlmostEqual(row["duration_seconds"],
                               track["duration_seconds"], delta=0.05)

    def test_moov_at_the_end_gets_a_clock_on_the_card(self):
        with tempfile.TemporaryDirectory() as data:
            row = self.service_with(data, m4a(seconds=123))
        self.assertEqual(row["duration_seconds"], 123.0)
        self.assertFalse(row["duration_estimated"])
        self.assertEqual(row["chapter_durations"], [123.0])


if __name__ == "__main__":
    unittest.main()
