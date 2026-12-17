"""Regressions for three backend flaws found by the hidden clients.

1. A signed catalog past 500 entries was silently truncated in the
   works view (750 accepted, 500 shown), even for a followed
   curator: works vanished without a word.
2. Adding the user's own audio ignored the shelf disk cap and wrote
   chunks before validating anything, so a full shelf kept an own
   work the player could never materialize, and an invalid title
   left orphan chunks with no manifest.
3. Removal did not share the per-work materialization lock and
   saved its decision only after deleting bytes, so a stray folder
   aborted it half-way (manifest gone, tombstone never saved, the
   work back as own on restart) and a removal during a chapter
   rebuild unlinked the rebuild's temporary file under it.

Every test drives the real service paths; the only substitutions
are the disk cap's size and, in the race tests, a pause inside a
real call so the interleaving is deterministic.
"""

import hashlib
import math
import struct
import tempfile
import threading
import unittest
import wave
from pathlib import Path
from unittest import mock

from cypheraudio import network as net
from cypheraudio.catalog import CatalogEntry, SignedCatalog
from cypheraudio.network import NetworkError, NetworkService
from cypheraudio.signing import generate_keypair


def make_service(data_dir):
    return NetworkService(
        data_dir, node_port=0, lan_port=0, sync_interval=3600,
        enable_dht=False, enable_upnp=False, enable_lan=False,
        seed_starter=False)


def write_tone(path, seconds=3, freq=440):
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(b"".join(
            struct.pack("<h", int(8000 * math.sin(i * freq / 8000)))
            for i in range(8000 * seconds)))
    return path


def signed_catalog(count):
    private, public = generate_keypair()
    entries = [CatalogEntry(
        work_id=hashlib.sha256(f"w{i}".encode()).hexdigest(),
        title=f"Obra {i:04d}", author="Autora", language="pt-BR",
        license="CC0", total_size_bytes=10, chapter_count=1,
        manifest_hash=hashlib.sha256(f"w{i}".encode()).hexdigest())
        for i in range(count)]
    catalog = SignedCatalog(
        curator_name="Curadora", public_key=public, entries=entries,
        issued_at=net._iso_now())
    catalog.sign(private)
    return public, entries, catalog


class CatalogViewTest(unittest.TestCase):
    def test_every_accepted_entry_is_visible(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            public, entries, catalog = signed_catalog(750)
            self.assertEqual(
                service.ingest_catalog(catalog.to_dict(),
                                       source="test"), 750)
            works = service.network_works()
            self.assertEqual(len(works), 750)
            titles = {w["title"] for w in works}
            # The ones the old 500 slice used to swallow.
            self.assertIn("Obra 0500", titles)
            self.assertIn("Obra 0749", titles)
            self.assertEqual(service.status()["network_works_count"],
                             750)
            # Blocking still wins, including past the old slice.
            service.block_work(entries[700].work_id)
            works = service.network_works()
            self.assertEqual(len(works), 749)
            self.assertNotIn(entries[700].work_id,
                             {w["work_id"] for w in works})


class AddAudioDiskCapTest(unittest.TestCase):
    def test_full_shelf_refuses_and_stores_nothing(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service = make_service(data)
            audio = write_tone(Path(files) / "a.wav", seconds=10)
            size = audio.stat().st_size
            with mock.patch.object(net, "MAX_STORE_BYTES", size // 2):
                with self.assertRaises(NetworkError) as caught:
                    service.add_audio(audio, title="Grande",
                                      author="A", license_text="CC0")
            self.assertIn("Nada foi guardado", str(caught.exception))
            self.assertEqual(service.store.chunk_hashes(), [])
            self.assertEqual(service.store.manifest_ids(), [])
            self.assertEqual(service.own_work_ids, set())
            self.assertEqual(service._disk_used_bytes(), 0)

    def test_room_for_chunks_but_not_the_playable_copy_refuses(self):
        # The old failure exactly: chunks fitted, the copy the
        # player reads did not, and the user got an error plus a
        # stuck own work. Now both copies are reserved up front.
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service = make_service(data)
            audio = write_tone(Path(files) / "a.wav", seconds=10)
            size = audio.stat().st_size
            with mock.patch.object(net, "MAX_STORE_BYTES",
                                   size + size // 2):
                with self.assertRaises(NetworkError):
                    service.add_audio(audio, title="Quase", author="A",
                                      license_text="CC0")
            self.assertEqual(service.own_work_ids, set())
            self.assertEqual(service.store.chunk_hashes(), [])

    def test_add_that_fits_plays_and_stays_under_the_cap(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service = make_service(data)
            audio = write_tone(Path(files) / "a.wav", seconds=10)
            size = audio.stat().st_size
            cap = 2 * size + 20000
            with mock.patch.object(net, "MAX_STORE_BYTES", cap):
                work_id = service.add_audio(
                    audio, title="Cabe", author="A",
                    license_text="CC0")
                self.assertLessEqual(service._disk_used_bytes(), cap)
                chapter = service.chapter_file(work_id, 0)
            self.assertIsNotNone(chapter)
            self.assertEqual(chapter.read_bytes(),
                             audio.read_bytes())

    def test_shared_chunks_are_not_charged_twice(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service = make_service(data)
            audio = write_tone(Path(files) / "a.wav", seconds=10)
            size = audio.stat().st_size
            service.add_audio(audio, title="Um", author="A",
                              license_text="CC0")
            used = service._disk_used_bytes()
            # Room for one more playable copy and a manifest, never
            # for the audio chunks again.
            with mock.patch.object(net, "MAX_STORE_BYTES",
                                   used + size + 20000):
                second = service.add_audio(
                    audio, title="Dois", author="A",
                    license_text="CC0")
            self.assertIn(second, service.own_work_ids)

    def test_unpinned_download_makes_room_for_the_users_audio(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service = make_service(data)
            first = write_tone(Path(files) / "a.wav", seconds=10)
            second = write_tone(Path(files) / "b.wav", seconds=10,
                                freq=660)
            old_id = service.add_audio(first, title="Baixada",
                                       author="A", license_text="CC0")
            # As an unpinned automatic download would sit.
            service.own_work_ids.discard(old_id)
            service.downloaded_at[old_id] = net._now()
            service.config["pinned"] = []
            size = second.stat().st_size
            with mock.patch.object(net, "MAX_STORE_BYTES",
                                   2 * size + 20000):
                new_id = service.add_audio(
                    second, title="Minha", author="A",
                    license_text="CC0")
            self.assertIn(new_id, service.own_work_ids)
            self.assertIsNone(service._manifest_of(old_id))
            # Pruning is housekeeping, not a removal decision.
            self.assertNotIn(old_id, service.removed_works)

    def test_invalid_metadata_leaves_no_orphan_chunks(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service = make_service(data)
            audio = write_tone(Path(files) / "a.wav")
            with self.assertRaises(NetworkError):
                service.add_audio(audio, title="x" * 2000, author="A",
                                  license_text="CC0")
            self.assertEqual(service.store.chunk_hashes(), [])
            self.assertEqual(service.store.manifest_ids(), [])
            self.assertEqual(service.own_work_ids, set())

    def test_write_failure_midway_leaves_no_partial_material(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service = make_service(data)
            # Over one 256 KiB chunk, so the failure lands midway.
            audio = write_tone(Path(files) / "a.wav", seconds=20)
            real_put = service.store.put_chunk
            calls = []

            def flaky(digest, chunk):
                calls.append(digest)
                if len(calls) == 2:
                    raise OSError("disk full")
                return real_put(digest, chunk)

            service.store.put_chunk = flaky
            with self.assertRaises(OSError):
                service.add_audio(audio, title="Falha", author="A",
                                  license_text="CC0")
            self.assertEqual(service.store.chunk_hashes(), [])
            self.assertEqual(service.store.manifest_ids(), [])
            self.assertEqual(service.own_work_ids, set())


class RemovalTest(unittest.TestCase):
    def _added(self, data, files):
        service = make_service(data)
        audio = write_tone(Path(files) / "a.wav")
        work_id = service.add_audio(audio, title="T", author="A",
                                    license_text="CC0")
        return service, work_id

    def test_stray_folder_cannot_half_remove_a_work(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service, work_id = self._added(data, files)
            (service.audio_dir / work_id / "stray").mkdir()
            service.remove_work(work_id)  # used to raise IsADirectory
            self.assertIsNone(service._manifest_of(work_id))
            self.assertEqual(service.store.chunk_hashes(), [])
            self.assertFalse((service.audio_dir / work_id).exists())
            again = make_service(data)
            self.assertIn(work_id, again.removed_works)
            self.assertNotIn(work_id, again.own_work_ids)

    def test_removal_waits_for_a_chapter_rebuild(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service, work_id = self._added(data, files)
            for child in (service.audio_dir / work_id).iterdir():
                child.unlink()
            service._verified_audio.clear()
            entered, release = threading.Event(), threading.Event()
            real_get = service.store.get_chunk

            def slow(digest):
                chunk = real_get(digest)
                entered.set()
                release.wait(10)
                return chunk

            service.store.get_chunk = slow
            results = {}

            def run(name, fn):
                try:
                    results[name] = ("ok", fn())
                except Exception as exc:  # recorded, then asserted
                    results[name] = ("err", repr(exc))

            rebuild = threading.Thread(
                target=run, args=("mat",
                                  lambda: service.materialize(work_id)))
            rebuild.start()
            self.assertTrue(entered.wait(10))
            removed = threading.Event()

            def remove():
                run("remove", lambda: service.remove_work(work_id))
                removed.set()

            remover = threading.Thread(target=remove)
            remover.start()
            # Held rebuild, held removal: the old code deleted the
            # temporary file under the rebuild here.
            self.assertFalse(removed.wait(0.5))
            release.set()
            rebuild.join(10)
            remover.join(10)
            self.assertEqual(results["mat"][0], "ok", results)
            self.assertEqual(results["remove"][0], "ok", results)
            self.assertFalse((service.audio_dir / work_id).exists())
            self.assertEqual(service.store.chunk_hashes(), [])
            self.assertIn(work_id, make_service(data).removed_works)

    def test_rebuild_that_waited_behind_a_removal_stays_gone(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service, work_id = self._added(data, files)
            real_lock = service._materialize_lock
            state = {"done": False}

            def lock_after_removal(wid):
                # Deterministic interleaving: this request read the
                # manifest, the removal lands before it takes the
                # per-work lock.
                if not state["done"]:
                    state["done"] = True
                    service.remove_work(wid)
                return real_lock(wid)

            service._materialize_lock = lock_after_removal
            with self.assertRaises(NetworkError):
                service.materialize(work_id)
            # No orphan folder recreated from the stale manifest.
            self.assertFalse((service.audio_dir / work_id).exists())
            self.assertEqual(service.store.chunk_hashes(), [])


if __name__ == "__main__":
    unittest.main()
