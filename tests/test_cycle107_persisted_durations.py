"""Cycle 107: measured chapter durations survive a restart.

The queue named it since cycle 49: the probe cache lived only in
memory, so every restart re-measured the shelf at 8 chapters per
poll -- a 180-chapter book took ~23 polls (~2 minutes of 5 s
polls) before its lengths showed again, re-reading audio the node
had already proven. The cache is now persisted, keyed by the
chapter fingerprint: a SHA-256 of the chapter's own chunk hashes
plus its size, so a saved measurement can only ever describe
those exact bytes. A different chapter (different bytes) has a
different fingerprint and is measured fresh; a corrupt or hostile
cache file is quarantined or cleaned entry by entry and never
stops the node from opening (the cycle 105 rule).

Oracles are independent: WAVs built frame by frame, a second
service instance over the same data directory standing in for a
restart, and a probe counter wrapped around the real probe --
zero probe calls after the restart is the proof, not a reworded
assertion of the same code.
"""

import hashlib
import io
import json
import math
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

from cypheraudio import network as net
from cypheraudio.manifest import Chapter, WorkManifest
from cypheraudio.network import NetworkService

CACHE = net.CHAPTER_DURATIONS_FILE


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


def hold(service, manifest, blobs):
    for chapter in manifest.chapters:
        for chunk in chapter.chunk_hashes:
            service.store.put_chunk(chunk, blobs[chunk])


def entry_of(service, work_id):
    return next(w for w in service.status()["works"]
                if w["work_id"] == work_id)


class PersistedDurations(unittest.TestCase):
    def test_restart_shows_durations_without_reprobing(self):
        with tempfile.TemporaryDirectory() as data:
            first = make_service(data)
            manifest, blobs = make_work(
                first, "Aulas", [wav(440, 2), wav(550, 3)])
            hold(first, manifest, blobs)
            row = entry_of(first, manifest.work_id)
            self.assertEqual(row["chapter_durations"], [2.0, 3.0])
            # The add-audio path persists own.json; this fixture
            # registers the manifest directly, so it saves the
            # same file explicitly for the restart to find.
            first._save_own()
            first.stop()  # the app closing flushes the cache
            cache_path = Path(data) / "network" / CACHE
            self.assertTrue(cache_path.exists())

            second = make_service(data)
            # _chapter_duration imports probe_bytes from the
            # audio_probe module at call time; count calls there.
            import cypheraudio.audio_probe as probe_mod
            with mock.patch.object(
                    probe_mod, "probe_bytes",
                    wraps=probe_mod.probe_bytes) as counted:
                row = entry_of(second, manifest.work_id)
                self.assertEqual(counted.call_count, 0)
            self.assertEqual(row["chapter_durations"], [2.0, 3.0])
            self.assertEqual(row["duration_seconds"], 5.0)
            self.assertEqual(row["chapter_formats"], ["wav", "wav"])
            second.stop()

    def test_a_different_chapter_is_measured_fresh(self):
        with tempfile.TemporaryDirectory() as data:
            first = make_service(data)
            manifest, blobs = make_work(first, "Aulas", [wav(440, 2)])
            hold(first, manifest, blobs)
            entry_of(first, manifest.work_id)
            first._save_own()
            first.stop()

            second = make_service(data)
            other, other_blobs = make_work(
                second, "Outras", [wav(330, 4)])
            hold(second, other, other_blobs)
            row = entry_of(second, other.work_id)
            self.assertEqual(row["chapter_durations"], [4.0])
            second.stop()

    def test_corrupt_cache_is_quarantined_and_node_opens(self):
        with tempfile.TemporaryDirectory() as data:
            root = Path(data) / "network"
            root.mkdir(parents=True)
            (root / CACHE).write_text("{not json", encoding="utf-8")
            service = make_service(data)
            self.assertEqual(service._chapter_durations, {})
            self.assertTrue(
                (root / (CACHE + ".corrompido")).exists())
            manifest, blobs = make_work(service, "Aulas", [wav(440, 2)])
            hold(service, manifest, blobs)
            row = entry_of(service, manifest.work_id)
            self.assertEqual(row["chapter_durations"], [2.0])
            service.stop()

    def test_hostile_entries_are_dropped_valid_ones_kept(self):
        good_key = "a" * 64
        raw = {
            good_key: [12.5, True, "ogg-opus"],
            "not-a-hash": [1.0, False, "wav"],
            "b" * 64: ["12.5", False, "wav"],          # text seconds
            "c" * 64: [float("inf"), False, "wav"],    # not finite
            "d" * 64: [-3.0, False, "wav"],            # not positive
            "e" * 64: [1.0, "yes", "wav"],             # estimated not bool
            "f" * 64: [1.0, False, "WAV DROP"],        # hostile format
            "0" * 64: [1.0, False],                    # wrong shape
            "1" * 64: [None, False, None],             # unknown length ok
        }
        cleaned = net._clean_chapter_durations(raw)
        self.assertEqual(cleaned, {
            good_key: (12.5, True, "ogg-opus"),
            "1" * 64: (None, False, None),
        })

    def test_oversized_cache_is_quarantined_unread(self):
        with tempfile.TemporaryDirectory() as data:
            root = Path(data) / "network"
            root.mkdir(parents=True)
            path = root / CACHE
            path.write_bytes(b" " * (net.MAX_CHAPTER_DURATIONS_BYTES + 1))
            service = make_service(data)
            self.assertEqual(service._chapter_durations, {})
            self.assertFalse(path.exists())
            service.stop()


if __name__ == "__main__":
    unittest.main()
