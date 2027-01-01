"""Low-end budgets (slice 16): cheap Android, weak link, small storage.

Every cap here is a measured, stated budget, not a wish: the numbers in
the comments were measured on the tree when this file was written, and
each cap keeps headroom for growth while still failing loudly if the
player bloats, reaches out to a server, or stops resuming in small
pieces. That is the access-gap principle made testable: reach over
features, offline first, no mandatory account, Portuguese audio as a
first-class path.

Measured at writing time (2026-12-16):
  web payload (html+css+js+sw+manifest) .... 42,802 bytes (gzip 12,361)
  default chunk ............................. 262,144 bytes (256 KiB)
  1 h of speech at 24 / 32 kbps ............. 10,800,000 / 14,400,000 B
  transcript search, 5,000 cues ............. ~30-95 ms
  manifest, 100 chapters of 1 h at 32 kbps .. 391,489 bytes canonical
  catalog payload, 1,000 entries ............ 290,040 bytes canonical
  importing every package module (fresh) .... ~0.15-0.30 s, 13 modules
"""

import gzip
import hashlib
import json
import math
import re
import subprocess
import sys
import time
import unittest
from pathlib import Path

from cypheraudio.audio_probe import estimate_bytes
from cypheraudio.catalog import CatalogEntry, SignedCatalog
from cypheraudio.chunks import DEFAULT_CHUNK_SIZE
from cypheraudio.manifest import Chapter, WorkManifest, canonical_json
from cypheraudio.signing import generate_keypair
from cypheraudio.transcript import Cue, search

REPO_ROOT = Path(__file__).resolve().parents[1]
WEB_DIR = REPO_ROOT / "web"
PACKAGE_DIR = REPO_ROOT / "cypheraudio"

WEB_FILES = ("index.html", "style.css", "app.js", "sw.js", "manifest.webmanifest")

# --- Stated budgets -------------------------------------------------------
# The whole installable player must stay a small download: at 256 kbps
# (a weak link) the 150 KB cap is under 5 s of transfer, and the current
# 42.8 KB is about 1.3 s. Gzip cap covers servers that do compress.
WEB_PAYLOAD_CAP_BYTES = 150_000
WEB_PAYLOAD_GZIP_CAP_BYTES = 60_000
# No single web file may quietly become the whole budget.
WEB_SINGLE_FILE_CAP_BYTES = 100_000

# One chunk is the unit of resume and of wasted re-download on a dropped
# connection, so it must stay small; it must also carry enough audio to
# start playing (at 32 kbps, 256 KiB is ~65 s of speech).
CHUNK_CAP_BYTES = 256 * 1024
WEAK_LINK_KBPS = 256
CHUNK_FETCH_CAP_SECONDS = 10.0  # 256 KiB at 256 kbps is ~8.2 s

# Speech bitrates a cheap phone and a weak link can sustain. A chapter
# is the replication unit, so a 10-minute chapter must stay a small,
# resumable download (2.4 MB at 32 kbps, 10 chunks).
LOW_BITRATES_KBPS = (16, 24, 32)
HOUR_CAP_BYTES = {16: 8_000_000, 24: 12_000_000, 32: 16_000_000}
CHAPTER_SECONDS = 600
CHAPTER_CAP_BYTES = 2_500_000
CHAPTER_CHUNK_CAP = 12

# Search must feel instant even on a long work: 5,000 cues is roughly
# 5.5 hours of speech at one cue per 4 s. Bound is generous for slow CI
# and cheap hardware alike (measured ~30-95 ms on the VM).
TRANSCRIPT_CUES = 5_000
TRANSCRIPT_SEARCH_CAP_SECONDS = 2.0

# Metadata travels device-to-device too, so it must stay compact next
# to the audio it describes (measured ratio ~0.027% for the manifest).
MANIFEST_CAP_BYTES = 512 * 1024  # 100 chapters x 1 h at 32 kbps
MANIFEST_PER_CHAPTER_CAP_BYTES = 5 * 1024
CATALOG_CAP_BYTES = 384 * 1024  # 1,000 entries
CATALOG_PER_ENTRY_CAP_BYTES = 384

# The Python package must stay importable on modest hardware: few
# modules, no heavy import-time work, stdlib-sized source.
PACKAGE_MODULE_CAP = 32
# Raised from 512 KiB when the opt-in mesh landed (network.py +
# rendezvous.py: gossip sync, discovery, relay, local API), and from
# 640 KiB when cooperative download cancellation landed on top of
# the mesh hardening that followed it (measured 661,163 bytes, of
# which the cancel signal, its checks and its endpoint are ~7 KB,
# comments included), and from 672 KiB when the shared shelf disk
# account landed on top of transcripts in and out (measured 699,438
# bytes, of which the reservation ledger and its six writers are
# ~13 KB, comments included), and from 704 KiB in one 32 KiB step
# when real AAC/M4A probing (ADTS frame chain, ISO-BMFF box walk,
# +8,666 bytes) and measured local durations in the status (+3,630
# bytes) landed together on 712,121 measured bytes -- 724,560 with
# the gate wiring, past 720,896 with no quality cut to fit, and from
# 736 KiB in one 32 KiB step when real WebM probing landed (the EBML
# walk, codec headers, recorder clocks and gate wiring, +15,912
# bytes on 739,628 -- 755,540 measured, past 753,664), and from
# 768 KiB in one 32 KiB step when the installer page stopped carrying
# its own impossible pins (the payload builder swaps the download
# section for the version being built plus the official site, +2,692
# bytes on 786,220 -- 788,912 measured, past 786,432 with 212 to
# spare before it; no quality cut to fit), and from 800 KiB in one
# 32 KiB step when device-to-device bundles got their door in the
# installed app (the shelf side of export and import, coded refusals,
# the two loopback routes and the format cap closing the repeated-
# chunk hole, +18,173 bytes on 809,756 -- 827,929 measured, past
# 819,200 with 9,444 to spare before it; no quality cut to fit). The
# cap still bites on accidental bloat; it is a guardrail, not a target.
# One more 32 KiB step, from 832 KiB, when bundle import gained a
# preview and consent (the header-only preview in bundle.py, the
# shared room measure and eviction plan, the token binding file to
# named evictions, the route; measured 863,940 bytes on 851,507,
# 461 to spare before it; no quality cut to fit).
# Integrator, same cycle: tokenless door refusing unnamed evictions
# and the re-hashed duplicate, 865,100 measured, cap unchanged.
# One more 32 KiB step, from 864 KiB, when a sync stopped being a
# hostage (gossip wall budget with fair rotation, followed audio
# outside the gossip lock, no-progress deferral and per-work retry
# waits, +11,453 bytes on 884,735 -- 896,188 measured, past 884,736
# with 1 byte to spare before it; no quality cut to fit).
# One more 32 KiB step, from 896 KiB, when a download ask started
# surviving the app closing (persisted intent with hostile-state
# cleaning, a one-at-a-time queue, transient-drop retries with
# persisted next-try, pause that is not a cancel -- 931,986
# measured, past 917,504; no quality cut to fit).
# One more 32 KiB step, from 928 KiB, when the listener's memory
# moved into the app (the data-directory file, the loopback route,
# tombstones and the skeptical-review fixes for hostile numbers,
# surrogates, stale flushes and two instances -- 951,820 measured,
# past 950,272; no quality cut to fit).
# One more 32 KiB step, from 960 KiB, when the sync policy started
# governing automatic downloads (persisted policy in the network
# config, the coded gate route and the budgeted candidate pass --
# 990,889 measured, past 983,040; no quality cut to fit).
# One more 32 KiB step, from 992 KiB, when the safety controls
# were hardened (coalesced admission-ledger persistence, corrupt
# safety-file quarantine -- cycle 105 -- on top of the source the
# intervening cycles had already added: 1,016,340 measured, past
# 1,015,808; no quality cut to fit).
PACKAGE_SOURCE_CAP_BYTES = 1024 * 1024
PACKAGE_IMPORT_CAP_SECONDS = 5.0


def _hash(number: int) -> str:
    return hashlib.sha256(str(number).encode("ascii")).hexdigest()


class WebPayloadBudgetTests(unittest.TestCase):
    def _web_bytes(self):
        return {name: (WEB_DIR / name).read_bytes() for name in WEB_FILES}

    def test_total_web_payload_under_cap(self):
        payload = self._web_bytes()
        total = sum(len(data) for data in payload.values())
        self.assertLessEqual(
            total,
            WEB_PAYLOAD_CAP_BYTES,
            f"web payload is {total} bytes, cap {WEB_PAYLOAD_CAP_BYTES}",
        )
        # Weak-link sanity derived from the same measurement: the whole
        # player must arrive in a few seconds at 256 kbps.
        seconds = total * 8 / (WEAK_LINK_KBPS * 1000)
        self.assertLessEqual(seconds, 5.0)

    def test_web_payload_gzip_under_cap(self):
        joined = b"".join(self._web_bytes()[name] for name in WEB_FILES)
        compressed = len(gzip.compress(joined, compresslevel=9))
        self.assertLessEqual(
            compressed,
            WEB_PAYLOAD_GZIP_CAP_BYTES,
            f"gzip web payload is {compressed} bytes, "
            f"cap {WEB_PAYLOAD_GZIP_CAP_BYTES}",
        )

    def test_no_single_web_file_dominates(self):
        for name, data in self._web_bytes().items():
            with self.subTest(file=name):
                self.assertLessEqual(len(data), WEB_SINGLE_FILE_CAP_BYTES)

    def test_zero_external_requests(self):
        # Nothing in the player may point at a server: no absolute or
        # protocol-relative URLs, no CSS imports/fonts, no fetch/XHR/
        # socket to a literal external address. Relative references to
        # sibling files (and the service worker fetching the request it
        # was handed) are the offline design working as intended.
        external_patterns = (
            re.compile(r"https?://", re.IGNORECASE),
            re.compile(r"""(?:src|href)\s*=\s*["']//""", re.IGNORECASE),
            re.compile(r"""url\(\s*["']?(?:https?:)?//""", re.IGNORECASE),
            re.compile(r"@import\b", re.IGNORECASE),
            re.compile(
                r"""(?:fetch|import)\s*\(\s*["'](?:https?:)?//""",
                re.IGNORECASE,
            ),
            re.compile(r"\bXMLHttpRequest\b|\bWebSocket\b|\bEventSource\b"),
        )
        for name, data in self._web_bytes().items():
            text = data.decode("utf-8")
            for pattern in external_patterns:
                with self.subTest(file=name, pattern=pattern.pattern):
                    self.assertIsNone(
                        pattern.search(text),
                        f"{name} references something external: "
                        f"{pattern.pattern}",
                    )

    def test_html_references_are_local_files_that_exist(self):
        html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
        references = re.findall(r"""(?:src|href)\s*=\s*["']([^"']+)["']""", html)
        self.assertTrue(references, "index.html references nothing at all")
        for reference in references:
            with self.subTest(reference=reference):
                self.assertFalse(reference.startswith(("/", "data:")))
                self.assertNotIn("://", reference)
                if reference.startswith("#"):
                    # In-page fragment (skip link): target id must exist.
                    self.assertIn(f'id="{reference[1:]}"', html)
                    continue
                self.assertTrue(
                    (WEB_DIR / reference).is_file(),
                    f"index.html references missing local file {reference}",
                )

    def test_web_manifest_is_relative_and_offline_shaped(self):
        manifest = json.loads(
            (WEB_DIR / "manifest.webmanifest").read_text(encoding="utf-8")
        )
        for field in ("start_url", "scope"):
            if field in manifest:
                with self.subTest(field=field):
                    self.assertNotIn("://", manifest[field])
                    self.assertFalse(manifest[field].startswith("//"))
        for icon in manifest.get("icons", []):
            with self.subTest(icon=icon.get("src")):
                self.assertNotIn("://", icon["src"])
                self.assertFalse(icon["src"].startswith("//"))


class ChunkAndBitrateBudgetTests(unittest.TestCase):
    def test_default_chunk_size_within_cap(self):
        self.assertGreater(DEFAULT_CHUNK_SIZE, 0)
        self.assertLessEqual(DEFAULT_CHUNK_SIZE, CHUNK_CAP_BYTES)

    def test_one_chunk_fetches_quickly_on_a_weak_link(self):
        # Resume waste and time-to-first-audio are both bounded by one
        # chunk: at 256 kbps it must arrive in a few seconds, and at a
        # 32 kbps speech bitrate it must carry about a minute of audio
        # so playback can start while the rest downloads.
        fetch_seconds = DEFAULT_CHUNK_SIZE * 8 / (WEAK_LINK_KBPS * 1000)
        self.assertLessEqual(fetch_seconds, CHUNK_FETCH_CAP_SECONDS)
        audio_seconds = DEFAULT_CHUNK_SIZE / (32_000 / 8)
        self.assertGreaterEqual(audio_seconds, 60.0)

    def test_one_hour_at_low_bitrate_fits_small_storage(self):
        for kbps in LOW_BITRATES_KBPS:
            with self.subTest(kbps=kbps):
                size = estimate_bytes(3600, kbps)
                self.assertLessEqual(size, HOUR_CAP_BYTES[kbps])

    def test_ten_minute_chapter_is_a_small_resumable_download(self):
        for kbps in LOW_BITRATES_KBPS:
            with self.subTest(kbps=kbps):
                size = estimate_bytes(CHAPTER_SECONDS, kbps)
                self.assertLessEqual(size, CHAPTER_CAP_BYTES)
                chunks = math.ceil(size / DEFAULT_CHUNK_SIZE)
                self.assertLessEqual(chunks, CHAPTER_CHUNK_CAP)


class TranscriptSearchBudgetTests(unittest.TestCase):
    def test_search_over_large_transcript_is_fast_and_correct(self):
        # ~5.5 hours of speech, one cue every 4 seconds, Portuguese
        # text with accents so the folding path is exercised too.
        cues = [
            Cue(
                start=index * 4.0,
                end=index * 4.0 + 3.5,
                text=f"linha número {index} sobre conhecimento e áudio livre",
            )
            for index in range(TRANSCRIPT_CUES)
        ]

        started = time.perf_counter()
        everywhere = search(cues, "audio")  # unaccented query, accented text
        elapsed = time.perf_counter() - started
        self.assertEqual(len(everywhere), TRANSCRIPT_CUES)
        self.assertLessEqual(
            elapsed,
            TRANSCRIPT_SEARCH_CAP_SECONDS,
            f"search over {TRANSCRIPT_CUES} cues took {elapsed:.3f}s",
        )

        started = time.perf_counter()
        last = search(cues, f"número {TRANSCRIPT_CUES - 1}")
        elapsed = time.perf_counter() - started
        self.assertEqual(len(last), 1)
        self.assertEqual(last[0]["cue_index"], TRANSCRIPT_CUES - 1)
        self.assertLessEqual(elapsed, TRANSCRIPT_SEARCH_CAP_SECONDS)

        started = time.perf_counter()
        self.assertEqual(search(cues, "termo-que-nao-existe"), [])
        self.assertLessEqual(
            time.perf_counter() - started, TRANSCRIPT_SEARCH_CAP_SECONDS
        )


class MetadataCompactnessTests(unittest.TestCase):
    def test_large_work_manifest_stays_compact(self):
        # 100 chapters of 1 h at 32 kbps: 100 hours, ~1.44 GB of audio.
        # The manifest that identifies and verifies all of it must stay
        # a small file a cheap phone can hold and pass device-to-device.
        chapter_size = estimate_bytes(3600, 32)
        chunks_per_chapter = math.ceil(chapter_size / DEFAULT_CHUNK_SIZE)
        chapters = [
            Chapter(
                id=f"cap-{index + 1:03d}",
                title=f"Capítulo {index + 1}",
                start_seconds=index * 3600,
                duration_seconds=3600,
                chunk_hashes=[
                    _hash(index * 1000 + offset)
                    for offset in range(chunks_per_chapter)
                ],
                size_bytes=chapter_size,
                transcript_hash=_hash(999_999 + index),
            )
            for index in range(100)
        ]
        manifest = WorkManifest(
            title="Obra grande",
            author="Autor",
            language="pt-BR",
            license="public-domain",
            chapters=chapters,
        )
        encoded = canonical_json(manifest.to_dict())
        self.assertLessEqual(
            len(encoded),
            MANIFEST_CAP_BYTES,
            f"100-chapter manifest is {len(encoded)} bytes, "
            f"cap {MANIFEST_CAP_BYTES}",
        )
        self.assertLessEqual(
            len(encoded) / len(chapters), MANIFEST_PER_CHAPTER_CAP_BYTES
        )
        # Metadata is a rounding error next to the audio it describes.
        self.assertLess(len(encoded) / manifest.total_size_bytes, 0.001)

    def test_large_catalog_stays_compact(self):
        entries = [
            CatalogEntry(
                work_id=_hash(index),
                title=f"Obra {index}",
                author="Autor",
                language="pt-BR",
                license="public-domain",
                total_size_bytes=estimate_bytes(3600, 32),
                chapter_count=10,
                manifest_hash=_hash(500_000 + index),
            )
            for index in range(1000)
        ]
        # A real curator key: catalog validation now refuses a fake
        # 64-hex string that is not a valid Ed25519 point.
        _private_hex, public_hex = generate_keypair(bytes(range(32)))
        catalog = SignedCatalog(
            curator_name="Curador", public_key=public_hex, entries=entries
        )
        encoded = canonical_json(catalog.payload_dict())
        self.assertLessEqual(
            len(encoded),
            CATALOG_CAP_BYTES,
            f"1,000-entry catalog is {len(encoded)} bytes, "
            f"cap {CATALOG_CAP_BYTES}",
        )
        self.assertLessEqual(
            len(encoded) / len(entries), CATALOG_PER_ENTRY_CAP_BYTES
        )


class PackageFootprintTests(unittest.TestCase):
    def test_module_count_and_source_size_are_sane(self):
        modules = sorted(PACKAGE_DIR.glob("*.py"))
        self.assertLessEqual(
            len(modules),
            PACKAGE_MODULE_CAP,
            f"{len(modules)} modules, cap {PACKAGE_MODULE_CAP}",
        )
        source_bytes = sum(module.stat().st_size for module in modules)
        self.assertLessEqual(
            source_bytes,
            PACKAGE_SOURCE_CAP_BYTES,
            f"package source is {source_bytes} bytes, "
            f"cap {PACKAGE_SOURCE_CAP_BYTES}",
        )

    def test_fresh_import_of_every_module_is_fast(self):
        # Fresh interpreter, every submodule except __main__ (the CLI
        # entry point, not a library import). Generous bound: measured
        # ~0.15-0.30 s on the VM; a cheap phone gets seconds, not
        # minutes, before this should ever bite.
        program = (
            "import importlib, pkgutil, time\n"
            "import cypheraudio\n"
            "names = [m.name for m in pkgutil.iter_modules(cypheraudio.__path__)"
            " if m.name != '__main__']\n"
            "started = time.perf_counter()\n"
            "for name in names:\n"
            "    importlib.import_module('cypheraudio.' + name)\n"
            "print(len(names))\n"
            "print(time.perf_counter() - started)\n"
        )
        result = subprocess.run(
            [sys.executable, "-c", program],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        module_count, elapsed = result.stdout.split()
        self.assertLessEqual(int(module_count), PACKAGE_MODULE_CAP)
        self.assertLessEqual(
            float(elapsed),
            PACKAGE_IMPORT_CAP_SECONDS,
            f"importing {module_count} modules took {elapsed}s, "
            f"cap {PACKAGE_IMPORT_CAP_SECONDS}s",
        )


if __name__ == "__main__":
    unittest.main()
