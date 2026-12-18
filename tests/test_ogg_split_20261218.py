"""Cycle 32: a long Ogg book is born in parts too.

Reproduced before the fix: every real Ogg on this shelf answered
``unsupported_format`` to the splitter, so a ten-hour Opus audiobook
went in as one chapter and played only after its last byte -- the
last format family that needs no remuxer, and this shelf's own.

The measured design (cycle 31): walk and CRC-check every page, cut
only where no packet continues, rebuild the headers by packet with a
minimal comment, renumber, rebase the clock to zero, and zero the
Opus pre-skip after part one (keeping it eats 6.5 ms of real audio;
absolute granules make a player show double).  Any doubt -- chained,
multiplexed, truncated, glued-on junk, a lying granule -- goes in
whole.  Proven outside this suite on real long files, an independent
decoder counting every sample: Opus parts decoded to exactly the
original's frame count, Vorbis lost 23.22 ms of half block per seam
at 44.1 kHz and nothing else, a 1.6 MB comment became a 104-byte
header, and a real Chromium played a middle part at its true
duration.  Here the fixtures are hand-built pages and the judge is
this file's own page reader, CRC by the slow table definition --
never the code grading itself.
"""

import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cypheraudio import audio_probe, network as net
from cypheraudio.audio_probe import probe_bytes, split_long_plan
from cypheraudio.network import NetworkService

SMALL = dict(min_seconds=10.0, min_bytes=1000, part_seconds=10.0,
             part_bytes=10 ** 9, tail_seconds=2.0)
SERIAL = 0x0B0C


def reference_crc(data):
    """The Ogg CRC by its table definition, the slow honest way."""
    table = []
    for value in range(256):
        crc = value << 24
        for _ in range(8):
            crc = ((crc << 1) ^ 0x04C11DB7) & 0xFFFFFFFF \
                if crc & 0x80000000 else (crc << 1) & 0xFFFFFFFF
        table.append(crc)
    crc = 0
    for byte in data:
        crc = ((crc << 8) & 0xFFFFFFFF) \
            ^ table[((crc >> 24) ^ byte) & 0xFF]
    return crc


def page(sequence, flags, granule, segments, serial=SERIAL):
    """One page from raw segment bytes, CRC by the reference table."""
    payload = b"".join(segments)
    head = bytearray(b"OggS\0" + bytes((flags,))
                     + struct.pack("<qIII", granule, serial, sequence, 0)
                     + bytes((len(segments),))
                     + bytes(len(s) for s in segments))
    struct.pack_into("<I", head, 22, reference_crc(bytes(head) + payload))
    return bytes(head) + payload


def lace(packet):
    out, at = [], 0
    while len(packet) - at >= 255:
        out.append(packet[at:at + 255])
        at += 255
    return out + [packet[at:]]


def paginate(packets, sequence, granule=0):
    """Header packets across as many pages as they need."""
    items = [(seg, len(seg) < 255) for p in packets for seg in lace(p)]
    pages, continued = [], False
    while items:
        take, items = items[:255], items[255:]
        pages.append(page(sequence, 1 if continued else 0,
                          granule if any(e for _s, e in take) else -1,
                          [s for s, _e in take]))
        sequence += 1
        continued = not take[-1][1]
    return pages, sequence


def opus_ident(pre_skip=312):
    return (b"OpusHead" + bytes((1, 2)) + struct.pack("<H", pre_skip)
            + struct.pack("<I", 48000) + struct.pack("<h", 0) + b"\0")


def comment(codec, vendor=b"encoder-x", fields=(b"TITLE=Livro",)):
    signature = b"OpusTags" if codec == "opus" else b"\x03vorbis"
    body = signature + struct.pack("<I", len(vendor)) + vendor \
        + struct.pack("<I", len(fields))
    for field in fields:
        body += struct.pack("<I", len(field)) + field
    return body + (b"" if codec == "opus" else b"\x01")


def vorbis_ident(rate=44100):
    return (b"\x01vorbis" + struct.pack("<I", 0) + b"\x02"
            + struct.pack("<I", rate) + bytes(12) + b"\x88\x01")


def audio_packet(number, size=200):
    return bytes((number * 7 + i) % 251 for i in range(size))


def book(codec="opus", seconds=35, rate=None, fields=(b"TITLE=Livro",),
         setup=None, shared=0, page_seconds=1, packet_size=200):
    """A clean stream: headers, then one audio page per step."""
    rate = rate or (48000 if codec == "opus" else 44100)
    origin = 312 if codec == "opus" else 0
    ident = opus_ident() if codec == "opus" else vorbis_ident(rate)
    pages = [page(0, 2, 0, lace(ident))]
    rest = [comment(codec, fields=fields)]
    if codec == "vorbis":
        rest.append(setup if setup is not None
                    else b"\x05vorbis" + bytes(range(200)) * 20)
    if shared:
        # Audio rides the header page, as real encoders do.
        segments = [s for p in rest for s in lace(p)] \
            + lace(audio_packet(999, 40))
        pages.append(page(1, 0, origin + shared, segments))
        sequence = 2
    else:
        made, sequence = paginate(rest, 1)
        pages += made
    base = origin + shared
    steps = int(seconds / page_seconds)
    for i in range(steps):
        granule = base + round((i + 1) * page_seconds * rate)
        pages.append(page(sequence, 4 if i == steps - 1 else 0, granule,
                          lace(audio_packet(i, packet_size))))
        sequence += 1
    return b"".join(pages)


def read_pages(data):
    """This file's own reader: every CRC by the reference table."""
    pages, at = [], 0
    while at < len(data):
        assert data[at:at + 4] == b"OggS" and data[at + 4] == 0, at
        flags = data[at + 5]
        granule, = struct.unpack_from("<q", data, at + 6)
        serial, sequence, crc = struct.unpack_from("<III", data, at + 14)
        table = data[at + 27:at + 27 + data[at + 26]]
        size = 27 + len(table) + sum(table)
        raw = bytearray(data[at:at + size])
        assert len(raw) == size
        raw[22:26] = bytes(4)
        assert reference_crc(bytes(raw)) == crc, ("crc", at)
        pages.append((flags, granule, serial, sequence, tuple(table),
                      data[at + 27 + len(table):at + size]))
        at += size
    return pages


def packets_of(pages):
    out, current = [], bytearray()
    for _f, _g, _s, _q, table, payload in pages:
        pos = 0
        for size in table:
            current += payload[pos:pos + size]
            pos += size
            if size < 255:
                out.append(bytes(current))
                current = bytearray()
    assert not current
    return out


def plan_of(data, **over):
    return split_long_plan(lambda o, c: data[o:o + c], len(data),
                           **{**SMALL, **over})


def realize(data, segments):
    return b"".join(s if isinstance(s, bytes) else data[s[0]:s[0] + s[1]]
                    for s in segments)


def judge(case, data, parts, header_packets):
    """Each part a stream of its own; audio packets untouched."""
    audio = []
    for index, (segments, _seconds) in enumerate(parts):
        pages = read_pages(realize(data, segments))
        case.assertEqual([p[3] for p in pages], list(range(len(pages))))
        case.assertTrue(all(p[2] == SERIAL for p in pages))
        case.assertEqual(pages[0][0] & 6, 2)          # opens
        case.assertTrue(pages[-1][0] & 4)             # closes
        case.assertFalse(any(p[0] & 2 for p in pages[1:]))
        case.assertFalse(any(p[0] & 4 for p in pages[:-1]))
        case.assertEqual(pages[0][1], 0)
        clock = [p[1] for p in pages if p[1] >= 0]
        case.assertEqual(clock, sorted(clock))
        found = packets_of(pages)
        audio += found[header_packets:]
        yield index, pages, found
    return audio


class CrcTests(unittest.TestCase):
    def test_fast_crc_is_the_table_definition(self):
        for data in (b"", b"a", b"123456789", bytes(range(256)) * 9,
                     b"OggS\0\x02" + bytes(1000)):
            self.assertEqual(audio_probe._ogg_crc(data),
                             reference_crc(data))
        # And real pages off this shelf, CRCs the encoders stored.
        shelf = sorted((Path(__file__).parent.parent
                        / "site/audio").glob("*.ogg"))
        checked = 0
        for path in shelf[:4]:
            data, at = path.read_bytes(), 0
            for _ in range(40):
                table = data[at + 27:at + 27 + data[at + 26]]
                size = 27 + len(table) + sum(table)
                raw = bytearray(data[at:at + size])
                stored, = struct.unpack_from("<I", raw, 22)
                raw[22:26] = bytes(4)
                self.assertEqual(audio_probe._ogg_crc(bytes(raw)),
                                 stored)
                checked += 1
                at += size
        self.assertGreater(checked, 100)


    def test_every_part_page_crc_is_actually_checked(self):
        # The CRC stored in each page of each part, against both the
        # table definition and the fast function, counted -- and a
        # single flipped payload byte must be caught, so this test
        # can never pass by checking nothing.
        data = book("opus", 35)
        parts, reason = plan_of(data)
        self.assertEqual(reason, "split")
        checked = 0
        for segments, _seconds in parts:
            blob, at = realize(data, segments), 0
            while at < len(blob):
                table = blob[at + 27:at + 27 + blob[at + 26]]
                size = 27 + len(table) + sum(table)
                raw = bytearray(blob[at:at + size])
                stored, = struct.unpack_from("<I", raw, 22)
                raw[22:26] = bytes(4)
                self.assertEqual(reference_crc(bytes(raw)), stored)
                self.assertEqual(audio_probe._ogg_crc(bytes(raw)),
                                 stored)
                checked += 1
                at += size
            self.assertEqual(at, len(blob))
        # 35 audio pages plus two header pages in each of four parts.
        self.assertEqual(checked, 35 + 4 * 2)
        corrupt = bytearray(realize(data, parts[1][0]))
        corrupt[-10] ^= 1
        with self.assertRaises(AssertionError):
            read_pages(bytes(corrupt))

class SplitTests(unittest.TestCase):
    def test_opus_parts_exact_preskip_zeroed_after_the_first(self):
        data = book("opus", 35)
        parts, reason = plan_of(data)
        self.assertEqual(reason, "split")
        self.assertEqual([s for _x, s in parts], [10.0, 10.0, 10.0, 5.0])
        audio = []
        for index, pages, found in judge(self, data, parts, 2):
            pre_skip, = struct.unpack_from("<H", found[0], 10)
            self.assertEqual(pre_skip, 312 if index == 0 else 0)
            # The clock a player sees: this part, never the book.
            self.assertEqual(pages[-1][1],
                             (312 if index == 0 else 0)
                             + round(parts[index][1] * 48000))
            self.assertEqual(found[1], b"OpusTags"
                             + struct.pack("<I", 9) + b"encoder-x"
                             + struct.pack("<I", 0))  # no tags ride
            self.assertNotIn(b"Livro", realize(data, parts[index][0]))
            audio += found[2:]
            info = probe_bytes(realize(data, parts[index][0]))
            self.assertEqual(info.format, "ogg")
            self.assertAlmostEqual(info.duration_seconds,
                                   parts[index][1])
        self.assertEqual(audio, [audio_packet(i) for i in range(35)])

    def test_vorbis_setup_byte_for_byte_clock_from_zero(self):
        setup = b"\x05vorbis" + bytes(range(200)) * 20
        data = book("vorbis", 35, setup=setup)
        parts, reason = plan_of(data)
        self.assertEqual((reason, [s for _x, s in parts]),
                         ("split", [10.0, 10.0, 10.0, 5.0]))
        for index, pages, found in judge(self, data, parts, 3):
            self.assertEqual(found[2], setup)
            self.assertTrue(found[1].endswith(b"\x01"))  # framing bit
            self.assertEqual(pages[-1][1],
                             round(parts[index][1] * 44100))

    def test_shared_header_page_loses_milliseconds_said_in_seconds(self):
        # 128 samples rode the setup page, as on a real shelf file.
        data = book("vorbis", 35, shared=128)
        parts, reason = plan_of(data)
        self.assertEqual(reason, "split")
        self.assertAlmostEqual(sum(s for _x, s in parts), 35.0)
        pages = read_pages(realize(data, parts[0][0]))
        self.assertEqual(pages[-1][1], 10 * 44100)  # rebased, not +128
        # More than a second shared is not eaten in silence.
        self.assertEqual(plan_of(book("vorbis", 35, shared=44101)),
                         (None, "unsafe"))
        # Opus shared: part one starts clean too, pre-skip zeroed.
        parts, reason = plan_of(book("opus", 35, shared=960))
        self.assertEqual(reason, "split")
        found = packets_of(read_pages(
            realize(book("opus", 35, shared=960), parts[0][0])))
        self.assertEqual(struct.unpack_from("<H", found[0], 10)[0], 0)

    def test_cover_sized_comment_and_setup_bigger_than_a_page(self):
        data = book("opus", 35, fields=(b"COVER=" + b"x" * 300000,))
        parts, reason = plan_of(data)
        self.assertEqual(reason, "split")
        for segments, _s in parts:
            self.assertLess(len(segments[0]), 200)  # never 300 KB
        setup = b"\x05vorbis" + bytes(i % 253 for i in range(70000))
        data = book("vorbis", 35, setup=setup)
        parts, reason = plan_of(data)
        self.assertEqual(reason, "split")
        for _i, _p, found in judge(self, data, parts, 3):
            self.assertEqual(found[2], setup)

    def test_cut_waits_for_a_packet_to_end(self):
        # Pages of one continued packet across the target, granule
        # -1 until it lands: the cut waits, it never tears.
        ident, tags = opus_ident(), comment("opus")
        pages = [page(0, 2, 0, lace(ident)), page(1, 0, 0, lace(tags))]
        sequence = 2
        for i in range(9):  # 9 seconds of ordinary pages
            pages.append(page(sequence, 0, 312 + (i + 1) * 48000,
                              lace(audio_packet(i))))
            sequence += 1
        big = audio_packet(50, 255 * 3)  # one packet, three pages
        pages.append(page(sequence, 0, -1, [big[:255]])); sequence += 1
        pages.append(page(sequence, 1, -1, [big[255:510]])); sequence += 1
        pages.append(page(sequence, 1, 312 + 14 * 48000,
                          [big[510:], b""])); sequence += 1
        for i in range(14, 35):
            pages.append(page(sequence, 4 if i == 34 else 0,
                              312 + (i + 1) * 48000,
                              lace(audio_packet(i))))
            sequence += 1
        data = b"".join(pages)
        parts, reason = plan_of(data)
        self.assertEqual(reason, "split")
        self.assertEqual(parts[0][1], 14.0)  # not torn at 10
        found = packets_of(read_pages(realize(data, parts[0][0])))
        self.assertEqual(found[-1], big)
        self.assertAlmostEqual(sum(s for _x, s in parts), 35.0)

    def test_byte_target_tail_fold_and_tail_that_cannot_fold(self):
        data = book("opus", 35, packet_size=4000)
        parts, reason = plan_of(data, part_seconds=10 ** 6,
                                part_bytes=20000, tail_seconds=2.0)
        self.assertEqual(reason, "split")
        self.assertGreater(len(parts), 3)  # bytes, not time, cut it
        for segments, _s in parts[:-1]:
            self.assertLessEqual(len(realize(data, segments)),
                                 20000 + 4500)  # overshoot: one page
        # A short tail folds when it fits, stands when it would make
        # the byte target meaningless.
        data = book("opus", 31)
        parts, _r = plan_of(data, tail_seconds=2.0)
        self.assertEqual([s for _x, s in parts], [10.0, 10.0, 11.0])
        heavy = book("opus", 33, packet_size=6000)
        parts, reason = plan_of(heavy, part_seconds=10 ** 6,
                                part_bytes=20000, tail_seconds=2.0)
        self.assertEqual(reason, "split")
        self.assertEqual(parts[-1][1], 1.0)

    def test_thresholds_are_the_same_lines_as_every_format(self):
        data = book("opus", 35)
        self.assertEqual(plan_of(data, min_bytes=len(data)),
                         (None, "too_small"))
        self.assertEqual(plan_of(data, min_seconds=35.0),
                         (None, "too_short"))
        self.assertEqual(plan_of(book("opus", 8)), (None, "too_short"))


class WholeTests(unittest.TestCase):
    def test_every_doubt_goes_in_whole(self):
        good = book("opus", 35)
        pages = read_pages(good)
        offsets, at = [], 0
        for _f, _g, _s, _q, table, payload in pages:
            offsets.append(at)
            at += 27 + len(table) + len(payload)

        def rebuilt(changes):
            out = []
            for i, (flags, granule, serial, seq, table, payload) in \
                    enumerate(pages):
                flags, granule, serial, seq = changes.get(
                    i, (flags, granule, serial, seq))
                segments, pos = [], 0
                for size in table:
                    segments.append(payload[pos:pos + size])
                    pos += size
                out.append(page(seq, flags, granule, segments, serial))
            return b"".join(out)

        middle = 10
        f, g, s, q = pages[middle][:4]
        corrupt = bytearray(good)
        corrupt[offsets[middle] + 40] ^= 1  # payload; CRC now lies
        cases = {
            "chained": rebuilt({i: (p[0], p[1], 99, p[3])
                                for i, p in enumerate(pages) if i > 20}),
            "multiplexed": rebuilt({middle: (f, g, 99, q)}),
            "no eos": rebuilt({len(pages) - 1:
                               (0, pages[-1][1], s, pages[-1][3])}),
            "truncated": good[:-50],
            "junk after eos": good + b"junk" * 100,
            "bad crc": bytes(corrupt),
            "sequence gap": rebuilt({middle: (f, g, s, q + 1)}),
            "clock backwards": rebuilt({middle: (f, 1000, s, q)}),
            "lying jump": rebuilt({middle: (f, g + 121 * 48000, s, q)}),
            "second opening": rebuilt({middle: (f | 2, g, s, q)}),
            "continuation lies": rebuilt({middle: (f | 1, g, s, q)}),
            "garbage": b"OggS" + bytes(100000),
        }
        for name, data in cases.items():
            self.assertEqual(plan_of(data), (None, "unsafe"), name)
        # A granule clock no bitrate could carry.
        self.assertEqual(
            plan_of(book("opus", 12000, page_seconds=120,
                         packet_size=10), part_seconds=600.0),
            (None, "unsafe"))
        # Tiny pages past the metadata cap: whole, never held.
        with mock.patch.object(audio_probe, "_OGG_SPLIT_MAX_PAGES", 20):
            self.assertEqual(plan_of(good), (None, "unsafe"))
        # FLAC in an Ogg coat is still a remuxer, said as unsupported.
        flac = page(0, 2, 0, lace(b"\x7fFLAC" + bytes(60))) \
            + page(1, 4, 48000, lace(audio_packet(1)))
        self.assertEqual(plan_of(flac + bytes(0), min_bytes=10),
                         (None, "unsupported_format"))


class IngestTests(unittest.TestCase):
    def test_ogg_book_born_in_parts_with_its_words(self):
        with tempfile.TemporaryDirectory() as root:
            service = NetworkService(
                Path(root) / "a", node_port=0, lan_port=0,
                sync_interval=3600, enable_dht=False, enable_upnp=False,
                enable_lan=False, seed_starter=False)
            source = Path(root) / "livro.ogg"
            source.write_bytes(book("opus", 35))
            outcome = {}
            vtt = (b"WEBVTT\n\n00:09.000 --> 00:11.000\n"
                   b"Atravessa o corte.\n\n"
                   b"00:30.000 --> 00:32.000\nPerto do fim.\n")
            with mock.patch.multiple(
                    net, SPLIT_MIN_SECONDS=10.0, SPLIT_MIN_BYTES=1000,
                    SPLIT_PART_SECONDS=10.0, SPLIT_PART_BYTES=10 ** 9,
                    SPLIT_TAIL_SECONDS=2.0):
                work_id = service.add_audio(
                    source, title="Livro longo", author="Autora",
                    license_text="CC0", split_long=True,
                    transcript=vtt, split_outcome=outcome)
            manifest = service._manifest_of(work_id)
            self.assertEqual(outcome["reason"], "split")
            self.assertEqual(len(manifest.chapters), 4)
            self.assertEqual([c.duration_seconds
                              for c in manifest.chapters],
                             [10.0, 10.0, 10.0, 5.0])
            # Words cut with the real part clocks; an old node sees
            # ordinary chapters, each an .ogg that plays alone.
            self.assertGreaterEqual(outcome["transcript_parts"], 3)
            for index in range(4):
                played = service.chapter_file(work_id, index)
                self.assertIsNotNone(played)
                self.assertEqual(played.suffix, ".ogg")
                read_pages(played.read_bytes())
            entry = next(w for w in service.status()["works"]
                         if w["work_id"] == work_id)
            self.assertTrue(entry["split_parts"])


if __name__ == "__main__":
    unittest.main()
