"""One shelf disk cap, accounted across every writer at once.

Reproduced before the fix: each writer measured the disk on its own
and then wrote, so two writers that each fitted alone overflowed the
2 GiB shelf cap together. A download paused with its first chunk in
flight let an add-audio take the whole shelf and then wrote its
chunks on the stale measurement; two adds did the same to each
other; two materializations of different works (the per-work lock
never met) both rebuilt; a transcript arrived on a measurement from
before another work landed; a fetched manifest was never billed at
all; the upload temporary (up to 1 GiB) sat outside the cap, so the
upload that started first could lose its place to a later add; and
starter seeding shared the ingest hole.

The write paths that consume the shelf cap (chunks, manifests and
the playable copies, plus the upload temporary while it exists) are:
network download audio chunks, network download transcript chunks,
fetched manifests, local ingest (add-audio and starter seeding,
audio + transcript + manifest), chapter materialization, and the
add-audio upload temporary. Catalogs, peers, state and proof
sidecars are bounded metadata outside this cap, as before; peer
uploads are refused by the node server, and the command-line store
is a different store with its own limits.

Every test drives the real service paths. The only substitutions are
the cap's size, the peer side of a fetch, and pauses inside real
calls so the interleaving is deterministic. Outcomes are counted
from the disk and the store, never read back from the ledger being
tested.
"""

import hashlib
import io
import json
import math
import shutil
import struct
import tempfile
import threading
import unittest
import wave
from pathlib import Path
from unittest import mock

from cypheraudio import network as net
from cypheraudio.manifest import Chapter, WorkManifest
from cypheraudio.network import NetworkError, NetworkService


def make_service(data_dir, app_root=None):
    service = NetworkService(
        data_dir, app_root=app_root, node_port=0, lan_port=0,
        sync_interval=3600, enable_dht=False, enable_upnp=False,
        enable_lan=False, seed_starter=False)
    service.config["enabled"] = True
    return service


def tone_bytes(seconds=10, freq=440):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(b"".join(
            struct.pack("<h", int(8000 * math.sin(i * freq / 8000)))
            for i in range(8000 * seconds)))
    return buf.getvalue()


def write_tone(path, seconds=10, freq=440):
    path.write_bytes(tone_bytes(seconds, freq))
    return path


def make_work(service, title, freq=440, seconds=4, transcript=None,
              store_manifest=True):
    """A real WAV, chunked honestly, known only by its manifest."""
    raw = tone_bytes(seconds, freq)
    hashes, blobs = [], {}
    for start in range(0, len(raw), 8192):
        blob = raw[start:start + 8192]
        digest = hashlib.sha256(blob).hexdigest()
        hashes.append(digest)
        blobs[digest] = blob
    transcript_hash = None
    if transcript is not None:
        transcript_hash = hashlib.sha256(transcript).hexdigest()
        blobs[transcript_hash] = transcript
    manifest = WorkManifest(
        title=title, author="Autora", language="pt-BR", license="CC0",
        chapters=[Chapter(
            id="c1", title=title, start_seconds=0,
            duration_seconds=seconds, chunk_hashes=hashes,
            size_bytes=len(raw), language="pt-BR",
            transcript_hash=transcript_hash)],
        created_at="")
    if store_manifest:
        service.store.put_manifest(manifest.work_id, manifest.to_dict())
    return manifest, blobs, raw


def run_thread(name, fn, outcomes):
    def target():
        try:
            outcomes[name] = ("ok", fn())
        except BaseException as exc:  # counted below, never swallowed
            outcomes[name] = ("erro", exc)
    thread = threading.Thread(target=target, name=name, daemon=True)
    thread.start()
    return thread


class ConcurrentAddsTest(unittest.TestCase):
    def test_two_adds_that_each_fit_alone_never_both_land(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service = make_service(data)
            first = write_tone(Path(files) / "a.wav", freq=440)
            second = write_tone(Path(files) / "b.wav", freq=660)
            size = first.stat().st_size
            cap = 2 * size + 10000
            entered = threading.Event()
            release = threading.Event()
            real_put = service.store.put_chunk

            def paused_put(digest, chunk):
                if threading.current_thread().name == "primeira" \
                        and not entered.is_set():
                    entered.set()
                    release.wait(timeout=10)
                return real_put(digest, chunk)

            service.store.put_chunk = paused_put
            outcomes = {}
            with mock.patch.object(net, "MAX_STORE_BYTES", cap):
                one = run_thread("primeira", lambda: service.add_audio(
                    first, title="Um", author="A", license_text="CC0"),
                    outcomes)
                self.assertTrue(entered.wait(timeout=10))
                two = run_thread("segunda", lambda: service.add_audio(
                    second, title="Dois", author="A",
                    license_text="CC0"), outcomes)
                # The second either refuses at once (fixed) or runs
                # to completion on the stale measurement (old).
                two.join(timeout=10)
                release.set()
                one.join(timeout=10)
            self.assertEqual(outcomes["primeira"][0], "ok")
            self.assertEqual(outcomes["segunda"][0], "erro")
            self.assertIsInstance(outcomes["segunda"][1], NetworkError)
            self.assertIn("espaço", str(outcomes["segunda"][1]))
            self.assertLessEqual(service._disk_used_bytes(), cap)
            self.assertEqual(len(service.store.manifest_ids()), 1)
            self.assertEqual(len(service.own_work_ids), 1)


class DownloadVersusAddTest(unittest.TestCase):
    def test_a_download_in_flight_holds_its_room(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service = make_service(data)
            manifest, blobs, _raw = make_work(service, "Baixada")
            audio = write_tone(Path(files) / "a.wav", freq=660)
            size = audio.stat().st_size
            cap = service._disk_used_bytes() + 2 * size + 10000
            entered = threading.Event()
            release = threading.Event()

            def fetcher(chunk_hash, work_id, records):
                if not entered.is_set():
                    entered.set()
                    release.wait(timeout=10)
                return blobs[chunk_hash]

            service._fetch_chunk_anywhere = fetcher
            outcomes = {}
            with mock.patch.object(net, "MAX_STORE_BYTES", cap):
                download = run_thread(
                    "download",
                    lambda: service.download_work(manifest.work_id),
                    outcomes)
                self.assertTrue(entered.wait(timeout=10))
                # Alone this add fits the shelf exactly; with the
                # download's chunks accounted it must refuse plainly.
                with self.assertRaises(NetworkError) as caught:
                    service.add_audio(audio, title="Minha", author="A",
                                      license_text="CC0")
                self.assertIn("espaço", str(caught.exception))
                release.set()
                download.join(timeout=10)
            self.assertEqual(outcomes["download"][0], "ok",
                             outcomes["download"])
            self.assertTrue(service.work_complete(manifest.work_id))
            self.assertLessEqual(service._disk_used_bytes(), cap)
            self.assertEqual(service.own_work_ids, set())

    def test_a_transcript_never_lands_on_a_stale_measurement(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service = make_service(data)
            transcript = (b"WEBVTT\n\n" + b"fala " * 20000)
            manifest, blobs, raw = make_work(
                service, "Com texto", transcript=transcript)
            transcript_hash = manifest.chapters[0].transcript_hash
            audio = write_tone(Path(files) / "a.wav", seconds=4,
                               freq=660)
            cap = (service._disk_used_bytes() + 2 * len(raw)
                   + 2 * audio.stat().st_size + 5000)
            entered = threading.Event()
            release = threading.Event()

            def fetcher(chunk_hash, work_id, records):
                if chunk_hash == transcript_hash:
                    entered.set()
                    release.wait(timeout=10)
                return blobs[chunk_hash]

            service._fetch_chunk_anywhere = fetcher
            outcomes = {}
            with mock.patch.object(net, "MAX_STORE_BYTES", cap):
                download = run_thread(
                    "download",
                    lambda: service.download_work(manifest.work_id),
                    outcomes)
                self.assertTrue(entered.wait(timeout=10))
                # Another work honestly takes the room the
                # transcript would have needed.
                service.add_audio(audio, title="Minha", author="A",
                                  license_text="CC0")
                release.set()
                download.join(timeout=10)
            self.assertEqual(outcomes["download"][0], "ok",
                             outcomes["download"])
            # The audio still lands and plays; only the transcript
            # that no longer fits is left for a later attempt.
            self.assertFalse(service.store.has_chunk(transcript_hash))
            self.assertIsNotNone(
                service.chapter_file(manifest.work_id, 0))
            self.assertLessEqual(service._disk_used_bytes(), cap)


class MaterializeTest(unittest.TestCase):
    def test_two_works_rebuilding_at_once_never_both_land(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service = make_service(data)
            ids = []
            for index, freq in enumerate((440, 660)):
                audio = write_tone(Path(files) / f"{index}.wav",
                                   freq=freq)
                ids.append(service.add_audio(
                    audio, title=f"Obra {index}", author="A",
                    license_text="CC0"))
            size = (Path(files) / "0.wav").stat().st_size
            for work_id in ids:
                shutil.rmtree(service.audio_dir / work_id)
            service._verified_audio.clear()
            cap = service._disk_used_bytes() + size + 5000
            entered = threading.Event()
            release = threading.Event()
            real_get = service.store.get_chunk

            def paused_get(digest):
                if threading.current_thread().name == "primeira" \
                        and not entered.is_set():
                    entered.set()
                    release.wait(timeout=10)
                return real_get(digest)

            service.store.get_chunk = paused_get
            outcomes = {}
            with mock.patch.object(net, "MAX_STORE_BYTES", cap):
                one = run_thread("primeira",
                                 lambda: service.materialize(ids[0]),
                                 outcomes)
                self.assertTrue(entered.wait(timeout=10))
                two = run_thread("segunda",
                                 lambda: service.materialize(ids[1]),
                                 outcomes)
                two.join(timeout=10)
                release.set()
                one.join(timeout=10)
            self.assertEqual(outcomes["primeira"][0], "ok",
                             outcomes["primeira"])
            self.assertEqual(outcomes["segunda"][0], "erro")
            self.assertIn("espaço", str(outcomes["segunda"][1]))
            self.assertLessEqual(service._disk_used_bytes(), cap)
            # No temporary left behind by the refused rebuild.
            self.assertEqual(
                [p for p in service.audio_dir.rglob("*.tmp")], [])


class ManifestTest(unittest.TestCase):
    def test_a_fetched_manifest_is_billed_to_the_cap(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, _blobs, _raw = make_work(
                service, "Sem lugar", store_manifest=False)
            service._peer_addresses_for = lambda work_id: [{
                "address": "http://127.0.0.1:9", "allow_private": True}]
            with mock.patch.object(net, "MAX_STORE_BYTES", 100), \
                    mock.patch.object(
                        net, "fetch_manifest",
                        lambda *a, **k: manifest.to_dict()):
                with self.assertRaises(NetworkError) as caught:
                    service._fetch_manifest_anywhere(manifest.work_id)
            self.assertIn("espaço", str(caught.exception))
            self.assertEqual(service.store.manifest_ids(), [])


class SeedTest(unittest.TestCase):
    def test_starter_seeding_shares_the_same_account(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files, \
                tempfile.TemporaryDirectory() as app:
            site = Path(app) / "site"
            site.mkdir()
            write_tone(site / "starter.wav", freq=550)
            (site / "shelf.json").write_text(json.dumps([{
                "id": "starter", "title_pt": "Inicial",
                "composer": "Autora", "license": "CC0",
                "duration_seconds": 10, "file": "starter.wav"}]),
                encoding="utf-8")
            service = make_service(data, app_root=app)
            audio = write_tone(Path(files) / "a.wav", freq=440)
            size = audio.stat().st_size
            cap = 2 * size + 10000
            entered = threading.Event()
            release = threading.Event()
            real_put = service.store.put_chunk

            def paused_put(digest, chunk):
                if threading.current_thread().name == "minha" \
                        and not entered.is_set():
                    entered.set()
                    release.wait(timeout=10)
                return real_put(digest, chunk)

            service.store.put_chunk = paused_put
            outcomes = {}
            with mock.patch.object(net, "MAX_STORE_BYTES", cap):
                mine = run_thread("minha", lambda: service.add_audio(
                    audio, title="Minha", author="A",
                    license_text="CC0"), outcomes)
                self.assertTrue(entered.wait(timeout=10))
                # Seeding never prunes and never overflows: the track
                # simply does not fit beside the accounted add.
                self.assertEqual(service.seed_starter_shelf(), 0)
                release.set()
                mine.join(timeout=10)
            self.assertEqual(outcomes["minha"][0], "ok")
            self.assertEqual(len(service.store.manifest_ids()), 1)
            self.assertLessEqual(service._disk_used_bytes(), cap)


def upload_call(service, rfile, declared):
    class Handler:
        command = "POST"
        path = ("/api/rede/adicionar-audio?titulo=Aula"
                "&autor=Autora&licenca=CC0")

        def __init__(self):
            self.headers = {"Host": "127.0.0.1", "X-VOX": "1",
                            "Content-Length": str(declared)}
            self.rfile = rfile
            self.wfile = io.BytesIO()
            self.code = None

        def send_response(self, code):
            self.code = code

        def send_header(self, *args):
            pass

        def end_headers(self):
            pass

    handler = Handler()
    assert net.handle_local_api(service, handler)
    return handler


class UploadTemporaryTest(unittest.TestCase):
    def test_the_upload_temporary_counts_while_it_exists(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service = make_service(data)
            body = tone_bytes(seconds=10, freq=440)
            other = write_tone(Path(files) / "b.wav", seconds=8,
                               freq=660)
            cap = 2 * len(body) + 10000
            entered = threading.Event()
            release = threading.Event()

            class GatedReader:
                def __init__(self):
                    self.pieces = [body[:1000], body[1000:]]

                def read(self, _count):
                    if len(self.pieces) == 1:
                        entered.set()
                        release.wait(timeout=10)
                    return self.pieces.pop(0) if self.pieces else b""

            outcomes = {}
            with mock.patch.object(net, "MAX_STORE_BYTES", cap):
                upload = run_thread(
                    "upload",
                    lambda: upload_call(service, GatedReader(),
                                        len(body)),
                    outcomes)
                self.assertTrue(entered.wait(timeout=10))
                # The temporary already holds its room: a later add
                # cannot take the place of the upload in progress.
                with self.assertRaises(NetworkError) as caught:
                    service.add_audio(other, title="Outra", author="A",
                                      license_text="CC0")
                self.assertIn("espaço", str(caught.exception))
                release.set()
                upload.join(timeout=10)
            self.assertEqual(outcomes["upload"][0], "ok",
                             outcomes["upload"])
            self.assertEqual(outcomes["upload"][1].code, 200)
            self.assertEqual(len(service.own_work_ids), 1)
            self.assertEqual(
                list(service.root.glob(".upload-*.tmp")), [])
            self.assertLessEqual(service._disk_used_bytes(), cap)

    def test_an_upload_that_never_fits_refuses_in_portuguese(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            body = tone_bytes(seconds=10)
            with mock.patch.object(net, "MAX_STORE_BYTES",
                                   len(body) // 2):
                handler = upload_call(service, io.BytesIO(body),
                                      len(body))
            self.assertEqual(handler.code, 400)
            self.assertIn("espaço",
                          handler.wfile.getvalue().decode())
            self.assertEqual(service.own_work_ids, set())
            self.assertEqual(
                list(service.root.glob(".upload-*.tmp")), [])


class ReleaseTest(unittest.TestCase):
    """A reservation that ends badly must not haunt the shelf."""

    def test_cancelled_download_gives_its_room_back(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service = make_service(data)
            manifest, blobs, _raw = make_work(service, "Longa",
                                              seconds=10)
            audio = write_tone(Path(files) / "a.wav", seconds=8,
                               freq=660)
            # Cycle 47: a download claims blocks plus the playable
            # copy before the first block, so the cap must hold both
            # sides for it to start at all; the add below still fits
            # only if the cancelled room really came back.
            cap = (service._disk_used_bytes()
                   + 2 * manifest.total_size_bytes + 5000)
            calls = []

            def fetcher(chunk_hash, work_id, records):
                calls.append(chunk_hash)
                if len(calls) == 3:
                    service.cancel_download(work_id)
                return blobs[chunk_hash]

            service._fetch_chunk_anywhere = fetcher
            with mock.patch.object(net, "MAX_STORE_BYTES", cap):
                result = service.download_work(manifest.work_id)
                self.assertTrue(result["cancelled"])
                # Verified chunks stayed, the rest of the room came
                # back: this add fits only if nothing leaked.
                work_id = service.add_audio(
                    audio, title="Minha", author="A",
                    license_text="CC0")
            self.assertIn(work_id, service.own_work_ids)
            self.assertLessEqual(service._disk_used_bytes(), cap)

    def test_failed_add_gives_its_room_back(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service = make_service(data)
            audio = write_tone(Path(files) / "a.wav")
            cap = 2 * audio.stat().st_size + 10000
            real_put = service.store.put_chunk
            failed = []

            def flaky(digest, chunk):
                if not failed:
                    failed.append(digest)
                    raise OSError("disk full")
                return real_put(digest, chunk)

            service.store.put_chunk = flaky
            with mock.patch.object(net, "MAX_STORE_BYTES", cap):
                with self.assertRaises(OSError):
                    service.add_audio(audio, title="Falha", author="A",
                                      license_text="CC0")
                self.assertEqual(service.store.chunk_hashes(), [])
                work_id = service.add_audio(
                    audio, title="Falha", author="A",
                    license_text="CC0")
            self.assertIn(work_id, service.own_work_ids)
            self.assertLessEqual(service._disk_used_bytes(), cap)

    def test_interrupted_upload_gives_its_room_back(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service = make_service(data)
            body = tone_bytes(seconds=10)
            audio = write_tone(Path(files) / "a.wav", freq=660)
            cap = 2 * len(body) + 10000
            with mock.patch.object(net, "MAX_STORE_BYTES", cap):
                handler = upload_call(service, io.BytesIO(body[:1000]),
                                      len(body))
                self.assertEqual(handler.code, 400)
                work_id = service.add_audio(
                    audio, title="Minha", author="A",
                    license_text="CC0")
            self.assertIn(work_id, service.own_work_ids)
            self.assertEqual(
                list(service.root.glob(".upload-*.tmp")), [])

    def test_removal_frees_real_room_for_the_next_writer(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service = make_service(data)
            first = write_tone(Path(files) / "a.wav", freq=440)
            second = write_tone(Path(files) / "b.wav", freq=660)
            cap = 2 * first.stat().st_size + 10000
            with mock.patch.object(net, "MAX_STORE_BYTES", cap):
                old_id = service.add_audio(
                    first, title="Um", author="A", license_text="CC0")
                with self.assertRaises(NetworkError):
                    service.add_audio(second, title="Dois", author="A",
                                      license_text="CC0")
                service.remove_work(old_id)
                new_id = service.add_audio(
                    second, title="Dois", author="A",
                    license_text="CC0")
            self.assertIn(new_id, service.own_work_ids)
            self.assertLessEqual(service._disk_used_bytes(), cap)


class LandingGuardTest(unittest.TestCase):
    def test_a_write_bigger_than_its_room_never_lands_unreserved(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            wrote = []
            with mock.patch.object(net, "MAX_STORE_BYTES", 1000):
                room = service._reserve_disk(400)
                self.assertIsNotNone(room)
                # Bigger than the room and bigger than the cap left:
                # the write itself must never run.
                with self.assertRaises(NetworkError):
                    with room.landing(2000):
                        wrote.append(True)
                self.assertEqual(wrote, [])
                # Bigger than the room but inside the cap: the
                # difference is claimed first, then it lands.
                with room.landing(600):
                    wrote.append(True)
                room.release()
            self.assertEqual(wrote, [True])

    def test_a_failed_rename_gives_the_room_and_temporary_back(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service = make_service(data)
            audio = write_tone(Path(files) / "a.wav")
            work_id = service.add_audio(
                audio, title="Um", author="A", license_text="CC0")
            size = audio.stat().st_size
            shutil.rmtree(service.audio_dir / work_id)
            service._verified_audio.clear()
            cap = service._disk_used_bytes() + size + 5000
            with mock.patch.object(net, "MAX_STORE_BYTES", cap):
                with mock.patch.object(
                        net.os, "replace",
                        side_effect=OSError("rename failed")):
                    with self.assertRaises(OSError):
                        service.materialize(work_id)
                self.assertEqual(
                    [p for p in service.audio_dir.rglob("*.tmp")], [])
                # The room came back: the same rebuild fits now.
                paths = service.materialize(work_id)
            self.assertTrue(paths[0].is_file())
            self.assertLessEqual(service._disk_used_bytes(), cap)


if __name__ == "__main__":
    unittest.main()
