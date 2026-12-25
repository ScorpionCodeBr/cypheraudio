"""A real duration in the status and on the network card.

Cycle 15 left the honest gap named: the status sent no duration for
a network work, so the card invented none. The manifest's declared
length is not the fix -- a curator can declare anything, and an
upload the probe could not measure was born with a display guess.
So the backend measures the audio actually held here, once per
chapter per process, cached by the chapter's fingerprint: exact
from sample counts, estimated (and said so) from the real size at
the bitrate a bounded window measured, unknown stays null.

Oracles are independent of the code under test: WAVs built frame by
frame under a manifest that lies about their length, MP3 frames
declared from the MPEG specification (1,152 samples per frame at
44,100 Hz), and a real Ogg from the public shelf against the
duration shelf.json publishes for it. The Node harness runs the
real card function (emulation, labelled: no real browser here).
"""

import hashlib
import io
import json
import math
import re
import shutil
import struct
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

from cypheraudio import audio_probe, network as net
from cypheraudio.catalog import CatalogEntry, SignedCatalog
from cypheraudio.manifest import Chapter, WorkManifest
from cypheraudio.network import NetworkService
from cypheraudio.signing import generate_keypair

ROOT = Path(__file__).resolve().parent.parent
FRAME = bytes([0xFF, 0xFB, 0x90, 0x00]) + bytes(417 - 4)  # 128 kbit/s


def make_service(data_dir):
    service = NetworkService(
        data_dir, node_port=0, lan_port=0, sync_interval=3600,
        enable_dht=False, enable_upnp=False, enable_lan=False,
        seed_starter=False)
    service.config["enabled"] = True
    return service


def wav(freq, seconds):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(b"".join(
            struct.pack("<h", int(8000 * math.sin(i * freq / 8000)))
            for i in range(8000 * seconds)))
    return buf.getvalue()


def make_work(service, title, raws, chunk_size=262144):
    """A work whose manifest declares 60 s a chapter, whatever the
    audio really is -- the status must never repeat that word."""
    chapters, blobs = [], {}
    for index, raw in enumerate(raws):
        hashes = []
        for start in range(0, len(raw), chunk_size):
            blob = raw[start:start + chunk_size]
            digest = hashlib.sha256(blob).hexdigest()
            hashes.append(digest)
            blobs[digest] = blob
        chapters.append(Chapter(
            id=f"c{index + 1}", title=f"Capítulo {index + 1}",
            start_seconds=index * 60.0, duration_seconds=60.0,
            chunk_hashes=hashes, size_bytes=len(raw), language="pt-BR"))
    manifest = WorkManifest(
        title=title, author="Autora", language="pt-BR", license="CC0",
        chapters=chapters, created_at="")
    service.store.put_manifest(manifest.work_id, manifest.to_dict())
    service.own_work_ids.add(manifest.work_id)
    return manifest, blobs


def hold(service, manifest, blobs, indexes):
    for index in indexes:
        for chunk in manifest.chapters[index].chunk_hashes:
            service.store.put_chunk(chunk, blobs[chunk])


def entry_of(service, work_id):
    return next(w for w in service.status()["works"]
                if w["work_id"] == work_id)


class MeasuredDuration(unittest.TestCase):
    def test_exact_wav_never_the_lying_manifest(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs = make_work(
                service, "Aulas", [wav(440, 2), wav(550, 3)])
            hold(service, manifest, blobs, [0, 1])
            row = entry_of(service, manifest.work_id)
            self.assertEqual(row["chapter_durations"], [2.0, 3.0])
            self.assertEqual(row["duration_seconds"], 5.0)
            self.assertFalse(row["duration_estimated"])

    def test_long_mp3_estimated_from_its_own_frames_tag_excluded(self):
        # 4,000 frames x 1,152 samples / 44,100 Hz = 104.49 s of
        # audio, behind a cover-art tag that is not listening time.
        payload = 300_000
        tag = b"ID3\x03\x00\x00" + bytes(
            (payload >> shift) & 0x7F for shift in (21, 14, 7, 0)) \
            + bytes(payload)
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs = make_work(
                service, "Longa", [tag + FRAME * 4000])
            hold(service, manifest, blobs, [0])
            row = entry_of(service, manifest.work_id)
            self.assertTrue(row["duration_estimated"])
            self.assertAlmostEqual(row["duration_seconds"],
                                   4000 * 1152 / 44100, delta=1.0)

    def test_real_shelf_ogg_close_to_the_published_duration(self):
        shelf = json.loads((ROOT / "site/shelf.json").read_text())
        track = next(t for t in shelf
                     if t["file"].endswith("bach-italian-concerto-bwv-971-1.ogg"))
        raw = (ROOT / "site" / track["file"]).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), track["sha256"])
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs = make_work(service, "Real", [raw])
            hold(service, manifest, blobs, [0])
            row = entry_of(service, manifest.work_id)
            # Cycle 18: the final granule is read by offset, so the
            # window estimate became the exact clock.
            self.assertFalse(row["duration_estimated"])
            self.assertAlmostEqual(row["duration_seconds"],
                                   track["duration_seconds"], delta=0.05)

    def test_unknown_stays_unknown_and_arrival_is_not_cached_away(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs = make_work(
                service, "Vindo", [wav(440, 2), wav(550, 3)])
            hold(service, manifest, blobs, [0])
            row = entry_of(service, manifest.work_id)
            self.assertIsNone(row["duration_seconds"])  # no partial sum
            self.assertEqual(row["chapter_durations"], [2.0, None])
            hold(service, manifest, blobs, [1])
            self.assertEqual(entry_of(service, manifest.work_id)
                             ["duration_seconds"], 5.0)
            # Reconciled at integration: this fixture is a forged
            # ftyp over zeros, not an unmeasurable container -- the
            # real box walk refuses it outright, so null stands for
            # the stronger reason, and a real M4A measures below.
            m4a, m4a_blobs = make_work(
                service, "Caixa",
                [b"\x00\x00\x00\x18ftypM4A " + bytes(5000)])
            hold(service, m4a, m4a_blobs, [0])
            row = entry_of(service, m4a.work_id)
            self.assertIsNone(row["duration_seconds"])
            self.assertEqual(row["chapter_durations"], [None])

    def test_real_m4a_and_aac_measure_a_far_moov_included(self):
        # Hand-built ISO-BMFF and ADTS, expected numbers from the
        # declared fields: mvhd 90,000 at timescale 1,000 = 90 s;
        # 100 ADTS frames of 1,024 samples at 44,100 Hz.
        def box(kind, payload=b""):
            return struct.pack(">I", 8 + len(payload)) + kind + payload
        mvhd = box(b"mvhd", bytes(12) + struct.pack(">II", 1000, 90000)
                   + bytes(80))
        moov = box(b"moov", mvhd)
        ftyp = box(b"ftyp", b"M4A " + struct.pack(">I", 512) + b"M4A isom")
        faststart = ftyp + moov + box(b"mdat", bytes(2_000_000))
        far_moov = ftyp + box(b"mdat", bytes(2_000_000)) + moov
        frame = bytes((0xFF, 0xF1, (1 << 6) | (4 << 2), (2 << 6),
                       (200 >> 3) & 0xFF, ((200 & 7) << 5) | 0x1F,
                       0xFC)) + bytes(193)
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            for title, raw, seconds, estimated in (
                    ("Rapido", faststart, 90.0, False),
                    # Cycle 18: the moov is walked by offset.
                    ("Longe", far_moov, 90.0, False),
                    ("Quadro", frame * 100,
                     round(100 * 1024 / 44100, 3), True)):
                manifest, blobs = make_work(service, title, [raw])
                hold(service, manifest, blobs, [0])
                row = entry_of(service, manifest.work_id)
                self.assertEqual(row["duration_seconds"], seconds, title)
                self.assertEqual(row["duration_estimated"], estimated,
                                 title)

    def test_catalog_only_and_corruption(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            far = hashlib.sha256(b"longe").hexdigest()
            private, public = generate_keypair()
            catalog = SignedCatalog(
                curator_name="Curadora", public_key=public,
                issued_at=net._iso_now(),
                entries=[CatalogEntry(
                    work_id=far, title="Só no catálogo", author="Autora",
                    language="pt-BR", license="CC0",
                    total_size_bytes=10, chapter_count=3,
                    manifest_hash=far)])
            catalog.sign(private)
            service.ingest_catalog(catalog.to_dict(), source="test")
            row = entry_of(service, far)
            self.assertIsNone(row["duration_seconds"])
            self.assertEqual(row["chapter_durations"], [])
            manifest, blobs = make_work(service, "Podre", [wav(440, 2)])
            hold(service, manifest, blobs, [0])
            chunk = manifest.chapters[0].chunk_hashes[0]
            path = service.root / "node" / "chunks" / chunk
            good = path.read_bytes()
            path.write_bytes(bytes(len(good)))  # same size, wrong bytes
            self.assertIsNone(entry_of(service, manifest.work_id)
                              ["duration_seconds"])
            path.write_bytes(good)  # healed: measured, not cached away
            self.assertEqual(entry_of(service, manifest.work_id)
                             ["duration_seconds"], 2.0)

    def test_a_poll_never_reprobes(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs = make_work(
                service, "Cache", [FRAME * 4000, wav(440, 2)])
            hold(service, manifest, blobs, [0, 1])
            first = entry_of(service, manifest.work_id)
            with mock.patch.object(
                    audio_probe, "probe_bytes",
                    side_effect=AssertionError("re-probed on a poll")):
                again = entry_of(service, manifest.work_id)
            self.assertEqual(again["duration_seconds"],
                             first["duration_seconds"])
            self.assertEqual(again["chapter_durations"],
                             first["chapter_durations"])


    def test_a_big_shelf_fills_in_over_polls(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs = make_work(
                service, "Grande",
                [wav(300 + 20 * i, 1) for i in range(20)])
            hold(service, manifest, blobs, range(20))
            row = entry_of(service, manifest.work_id)
            known = [s for s in row["chapter_durations"] if s]
            self.assertTrue(0 < len(known) < 20, row["chapter_durations"])
            self.assertIsNone(row["duration_seconds"])
            for _ in range(5):
                row = entry_of(service, manifest.work_id)
            self.assertEqual(row["duration_seconds"], 20.0)


APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order


def fn(name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, APP, re.S)
    assert m, name
    return m.group(0)


@unittest.skipUnless(shutil.which("node"), "node not available")
class CardDuration(unittest.TestCase):
    def test_hours_approximate_and_absent(self):
        strings = re.search(
            r'const SITE_URL = "[^"]+";\nconst STR = \{.*?\n\};',
            APP, re.S).group(0)
        strings += ("\n" + re.search(r"const NET_STR = \{.*?\n\};", APP, re.S).group(0)
                    + "\nfor (const l of Object.keys(NET_STR))" " Object.assign(STR[l], NET_STR[l]);")  # cycle 84: rede* words live in net.js (NET_STR), merged in load order
        stubs = """
let lang = "pt"; let netStatus = { downloads: {} };
const must = (c, m) => { if (!c) { console.error(m); process.exit(1); } };
class El { constructor() { this._html = ""; this.className = ""; }
  set innerHTML(v) { this._html = v; } get innerHTML() { return this._html; } }
const document = { createElement: () => new El() };
const netCardMsgHtml = () => "";
const netListenWaiting = new Set();
"""
        code = stubs + strings + "\n".join(
            fn(n) for n in ("esc", "named", "setText", "fmt", "initials", "licenseWord", "curatorName",
                            "fmtBytes", "chaptersOf", "playableOf", "chapterRanges", "partialHeldOf", "saneWhen", "firstSeenWhen", "arrivedWords",
                            "downloadIntentOf", "intentTryWhen", "intentLineOf", "netWorkCard"))
        # Cycle 78: the program rides in a temp file, not ``node -e``
        # -- the STR dictionary grew by the refusal wordings in two
        # languages and pushed this harness past the OS argument
        # limit, the same fix as the cycle-74 harnesses.
        with tempfile.NamedTemporaryFile(
                "w", suffix=".js", delete=False,
                encoding="utf-8") as fh:
            fh.write(code + """
const base = { work_id: "a".repeat(64), title: "Aulas", author: "Maria",
  license: "CC0", total_size_bytes: 2048, trust: "own", local: true,
  chapter_count: 3, transcript_chapters: [], playable_chapters: [0, 1, 2] };
let html = netWorkCard({ ...base, duration_seconds: 7530 }, STR.pt).innerHTML;
must(html.includes(">2:05:30</span>"), "hours once there are hours: " + html);
must(html.includes(STR.pt.redeDuration), "measured, in Portuguese");
must(!html.includes("≈"), "exact (Ogg granule, far moov) wears no mark");
html = netWorkCard({ ...base, duration_seconds: 65,
  duration_estimated: true }, STR.pt).innerHTML;
must(html.includes("≈ 1:05"), "estimated wears its mark: " + html);
must(html.includes(STR.pt.redeDurationApprox), "and says so");
for (const bad of [null, undefined, 0, -5, NaN, "x", 1e9]) {
  html = netWorkCard({ ...base, duration_seconds: bad,
    duration_estimated: true }, STR.pt).innerHTML;
  must(!html.includes("≈") && !html.includes(STR.pt.redeDuration),
       "unknown shows no badge: " + bad);
}
lang = "en";
html = netWorkCard({ ...base, duration_seconds: 7530 }, STR.en).innerHTML;
must(html.includes(">2:05:30</span>")
     && html.includes(STR.en.redeDuration), "english too");
console.log("ok");
""")
            harness_path = fh.name
        proc = subprocess.run(["node", harness_path],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_badge_row_still_wraps_on_a_cheap_phone(self):
        css = (ROOT / "site/style.css").read_text(encoding="utf-8")
        self.assertRegex(css, r"\.badge-row\{[^}]*flex-wrap:wrap")


if __name__ == "__main__":
    unittest.main()
