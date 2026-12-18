"""Regressions for the 2026-12-17 network hardening round.

Each test starts from a reproduced flaw, not from the fix:

* a starter work the user removed came back at the next connect,
  and every start re-read and re-hashed the whole bundled shelf;
* a followed curator's work removed on purpose was auto-downloaded
  again;
* readers iterating peers/catalogs without the lock crashed with
  "dictionary changed size during iteration" while a sync mutated
  them, and the local API dropped the connection instead of
  answering;
* a peer dripping one byte inside the socket timeout held a sync
  round forever (inactivity timeout, no total deadline);
* switching off saved before stopping, so a full disk left the
  server serving and wedged every later switch-on;
* wrong-typed or truncated local state kept the service from
  starting or crashed status() on every poll.
"""

import hashlib
import io
import json
import math
import socket
import struct
import tempfile
import threading
import time
import unittest
import wave
from pathlib import Path
from unittest import mock

from cypheraudio import network as net
from cypheraudio.catalog import CatalogEntry, SignedCatalog
from cypheraudio.network import NetworkService
from cypheraudio.signing import generate_keypair


def make_service(data_dir, **overrides):
    options = dict(node_port=0, lan_port=0, sync_interval=3600,
                    enable_dht=False, enable_upnp=False,
                    enable_lan=False, seed_starter=False)
    options.update(overrides)
    return NetworkService(data_dir, **options)


def write_tone(path, freq=440, seconds=2):
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(b"".join(
            struct.pack("<h", int(8000 * math.sin(i * freq / 8000)))
            for i in range(8000 * seconds)))
    return path


def starter_app(root, tracks=2):
    site = Path(root) / "site"
    (site / "audio").mkdir(parents=True)
    shelf = []
    for index in range(tracks):
        audio = write_tone(site / "audio" / f"track{index}.wav",
                           freq=330 + 110 * index)
        shelf.append({
            "id": f"track{index}", "title_pt": f"Faixa {index}",
            "composer": "Compositor", "license": "CC0",
            "file": f"audio/track{index}.wav",
            "sha256": hashlib.sha256(audio.read_bytes()).hexdigest(),
            "duration_seconds": 2.0})
    (site / "shelf.json").write_text(json.dumps(shelf))
    return Path(root)


def signed_catalog(entries=2):
    private, public = generate_keypair()
    items = [CatalogEntry(
        work_id=hashlib.sha256(f"obra-{i}".encode()).hexdigest(),
        title=f"Obra {i}", author="Autora", language="pt-BR",
        license="CC0", total_size_bytes=1024, chapter_count=1,
        manifest_hash=hashlib.sha256(f"obra-{i}".encode()).hexdigest())
        for i in range(entries)]
    catalog = SignedCatalog(curator_name="Curadora", public_key=public,
                            entries=items, issued_at=net._iso_now())
    catalog.sign(private)
    return catalog


class StarterRemovalTest(unittest.TestCase):
    def test_removed_starter_stays_removed_across_restart(self):
        with tempfile.TemporaryDirectory() as app, \
                tempfile.TemporaryDirectory() as data:
            starter_app(app)
            service = make_service(data, app_root=Path(app))
            self.assertEqual(service.seed_starter_shelf(), 2)
            removed = sorted(service.own_work_ids)[0]
            kept = sorted(service.own_work_ids)[1]
            service.remove_work(removed)

            # A fresh process, connecting again, seeds again.
            again = make_service(data, app_root=Path(app))
            self.assertEqual(again.seed_starter_shelf(), 0)
            self.assertNotIn(removed, again.own_work_ids)
            self.assertIn(kept, again.own_work_ids)
            self.assertIsNone(again._manifest_of(removed))
            self.assertNotIn(removed, [w["work_id"]
                                       for w in again.network_works()])

    def test_second_seed_does_not_open_the_audio(self):
        with tempfile.TemporaryDirectory() as app, \
                tempfile.TemporaryDirectory() as data:
            starter_app(app)
            service = make_service(data, app_root=Path(app))
            self.assertEqual(service.seed_starter_shelf(), 2)

            again = make_service(data, app_root=Path(app))
            opened = []
            original = Path.open

            def counting(path, *args, **kwargs):
                if path.suffix == ".wav":
                    opened.append(str(path))
                return original(path, *args, **kwargs)

            with mock.patch.object(Path, "open", counting):
                self.assertEqual(again.seed_starter_shelf(), 0)
            self.assertEqual(opened, [])
            self.assertEqual(len(again.own_work_ids), 2)

    def test_removal_from_before_fingerprints_is_still_honoured(self):
        # Seeded by an older version (no fingerprint on record),
        # then removed: the next seed only learns the work id after
        # hashing, and must undo itself instead of resurrecting it.
        with tempfile.TemporaryDirectory() as app, \
                tempfile.TemporaryDirectory() as data:
            starter_app(app, tracks=1)
            service = make_service(data, app_root=Path(app))
            service.seed_starter_shelf()
            work_id = next(iter(service.own_work_ids))
            service.remove_work(work_id)
            state_path = service.root / "state.json"
            state = json.loads(state_path.read_text())
            state.pop("seeded_starter", None)
            state_path.write_text(json.dumps(state))

            again = make_service(data, app_root=Path(app))
            self.assertEqual(again.seed_starter_shelf(), 0)
            self.assertEqual(again.own_work_ids, set())
            self.assertEqual(again.store.chunk_hashes(), [])
            # And the fingerprint learned there makes the next start
            # skip the track without opening it.
            third = make_service(data, app_root=Path(app))
            opened = []
            original = Path.open

            def counting(path, *args, **kwargs):
                if path.suffix == ".wav":
                    opened.append(str(path))
                return original(path, *args, **kwargs)

            with mock.patch.object(Path, "open", counting):
                third.seed_starter_shelf()
            self.assertEqual(opened, [])


class AutoDownloadRemovalTest(unittest.TestCase):
    def test_followed_removed_work_is_not_auto_downloaded(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            service.config["enabled"] = True
            catalog = signed_catalog(entries=2)
            service.ingest_catalog(catalog.to_dict(), source="peer")
            service.set_curator_trust(catalog.public_key, "seguir")
            removed, kept = (e.work_id for e in catalog.entries)
            service.remove_work(removed)

            attempted = []
            service.download_work = lambda wid, **kw: attempted.append(wid) or {}
            service._auto_download_followed()
            # Positive control: the work not removed is fetched, so
            # the skip above is the removal, not a dead auto path.
            self.assertEqual(attempted, [kept])

    def test_explicit_download_clears_the_removal(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service = make_service(data)
            audio = write_tone(Path(files) / "a.wav")
            work_id = service.add_audio(
                audio, title="T", author="A", license_text="CC0")
            with service._lock:
                service.removed_works.add(work_id)
                service._save_state()
            service.download_work(work_id)  # already complete locally
            self.assertNotIn(work_id, service.removed_works)
            reloaded = make_service(data)
            self.assertNotIn(work_id, reloaded.removed_works)

    def test_disk_pruning_is_not_a_user_removal(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service = make_service(data)
            audio = write_tone(Path(files) / "a.wav")
            work_id = service.add_audio(
                audio, title="T", author="A", license_text="CC0")
            service.own_work_ids.discard(work_id)
            service.downloaded_at[work_id] = net._now()
            with mock.patch.object(net, "MAX_STORE_BYTES", 1):
                service._prune_unpinned(needed=10 ** 6)
            self.assertIsNone(service._manifest_of(work_id))
            self.assertNotIn(work_id, service.removed_works)


class ConcurrencyTest(unittest.TestCase):
    def test_readers_survive_a_sync_mutating_everything(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            service.ensure_identity()
            catalog = signed_catalog(entries=20).to_dict()
            errors = []
            halt = threading.Event()

            def mutate():
                # The way production mutates: under the lock.
                index = 0
                while not halt.is_set():
                    index += 1
                    key = f"{index % 40:064x}"
                    with service._lock:
                        service.catalogs[key] = catalog
                        service.peers[f"http://8.8.8.{index % 40}:8770"] = {
                            "address": f"http://8.8.8.{index % 40}:8770",
                            "public_key": key, "source": "gossip",
                            "allow_private": False, "announcement": None,
                            "last_seen": 0, "failures": 0,
                            "last_sync": 0, "last_ok": 0}
                        service.own_work_ids.add(key)
                        service.downloaded_at[key] = net._now()
                        service._downloads[key] = {"done": 1, "total": 2}
                    with service._lock:
                        service.catalogs.pop(key, None)
                        service.peers.pop(
                            f"http://8.8.8.{index % 40}:8770", None)
                        service.own_work_ids.discard(key)
                        service.downloaded_at.pop(key, None)
                        service._downloads.pop(key, None)

            work_id = catalog["entries"][0]["work_id"]
            readers = [service.network_works, service.status,
                       service.peers_payload, service.catalogs_payload,
                       service.export_directory,
                       lambda: service._peer_addresses_for(work_id),
                       lambda: service._relay_targets_for(work_id)]
            thread = threading.Thread(target=mutate, daemon=True)
            thread.start()
            try:
                for _ in range(25):
                    for read in readers:
                        try:
                            read()
                        except Exception as exc:  # noqa: BLE001
                            errors.append(f"{type(exc).__name__}: {exc}")
            finally:
                halt.set()
                thread.join(timeout=5)
            self.assertEqual(errors, [])

    def test_concurrent_saves_never_leave_torn_json(self):
        with tempfile.TemporaryDirectory() as data:
            path = Path(data) / "state.json"
            payloads = [{"n": i, "pad": "x" * 5000} for i in range(16)]
            threads = [threading.Thread(
                target=lambda p=payload: [net._atomic_write_json(path, p)
                                          for _ in range(10)])
                for payload in payloads]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            self.assertIn(json.loads(path.read_text()), payloads)
            self.assertEqual(
                [p.name for p in Path(data).iterdir()
                 if p.name.endswith(".tmp")], [])

    def test_local_api_answers_500_in_portuguese_not_a_drop(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            service.status = mock.Mock(
                side_effect=RuntimeError("dictionary changed size"))

            class Handler:
                path = "/api/rede/status"
                command = "GET"
                headers = {"Host": "127.0.0.1"}

                def __init__(self):
                    self.wfile = io.BytesIO()
                    self.code = None

                def send_response(self, code):
                    self.code = code

                def send_header(self, *args):
                    pass

                def end_headers(self):
                    pass

            handler = Handler()
            self.assertTrue(net.handle_local_api(service, handler))
            self.assertEqual(handler.code, 500)
            body = json.loads(handler.wfile.getvalue())
            self.assertIn("erro", body)
            self.assertIn("VOX", body["erro"])


class _RawServer:
    """A socket server whose answer script the test controls."""

    def __init__(self, script):
        self.script = script
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(4)
        self.port = self.listener.getsockname()[1]
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    @property
    def address(self):
        return f"http://127.0.0.1:{self.port}"

    def _serve(self):
        while True:
            try:
                conn, _ = self.listener.accept()
            except OSError:
                return
            threading.Thread(target=self._one, args=(conn,),
                             daemon=True).start()

    def _one(self, conn):
        try:
            conn.recv(65536)
            self.script(conn)
        except OSError:
            pass
        finally:
            conn.close()

    def close(self):
        self.listener.close()


class DripPeerTest(unittest.TestCase):
    def _drip_body(self, interval=0.08):
        def script(conn):
            conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 500\r\n"
                         b"Connection: close\r\n\r\n")
            for _ in range(500):
                conn.sendall(b"x")
                time.sleep(interval)
        return _RawServer(script)

    def test_body_drip_hits_the_total_deadline(self):
        server = self._drip_body()
        self.addCleanup(server.close)
        started = time.monotonic()
        with self.assertRaises((TimeoutError, OSError)):
            net._http_get(server.address, "/vox/catalog", cap=10000,
                          timeout=0.25)
        elapsed = time.monotonic() - started
        # Four socket timeouts is 1 s; the drip itself would run
        # for 40 s, each byte well inside the inactivity timeout.
        self.assertLess(elapsed, 3.0)

    def test_header_drip_hits_the_total_deadline(self):
        def script(conn):
            conn.sendall(b"HTTP/1.1 200 OK\r\n")
            for index in range(500):
                conn.sendall(f"X-Pad-{index}: y\r\n".encode())
                time.sleep(0.08)
        server = _RawServer(script)
        self.addCleanup(server.close)
        started = time.monotonic()
        with self.assertRaises((TimeoutError, OSError)):
            net._http_get(server.address, "/x", cap=10000, timeout=0.25)
        self.assertLess(time.monotonic() - started, 3.0)

    def test_post_drip_hits_the_total_deadline(self):
        server = self._drip_body()
        self.addCleanup(server.close)
        started = time.monotonic()
        with self.assertRaises((TimeoutError, OSError)):
            net._http_post_json(server.address, "/announce", {"a": 1},
                                timeout=0.25)
        self.assertLess(time.monotonic() - started, 3.0)

    def test_switch_off_aborts_a_slow_answer(self):
        server = self._drip_body(interval=0.05)
        self.addCleanup(server.close)
        stop = threading.Event()
        threading.Timer(0.3, stop.set).start()
        started = time.monotonic()
        with self.assertRaises(OSError):
            net._http_get(server.address, "/x", cap=10000, timeout=10,
                          stop=stop)
        self.assertLess(time.monotonic() - started, 3.0)

    def test_ordinary_answers_caps_and_redirects(self):
        def script(conn):
            body = json.dumps({"ok": True}).encode()
            conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: "
                         + str(len(body)).encode()
                         + b"\r\nConnection: close\r\n\r\n" + body)
        server = _RawServer(script)
        self.addCleanup(server.close)
        self.assertEqual(
            net._http_get_json(server.address, "/x", cap=1000,
                               timeout=5), {"ok": True})
        self.assertEqual(
            net._http_post_json(server.address, "/x", {"a": 1},
                                timeout=5), {"ok": True})
        with self.assertRaises(ValueError):
            net._http_get(server.address, "/x", cap=3, timeout=5)

        def redirect(conn):
            conn.sendall(b"HTTP/1.1 302 Found\r\n"
                         b"Location: http://127.0.0.1:9/evil\r\n"
                         b"Content-Length: 0\r\nConnection: close\r\n\r\n")
        other = _RawServer(redirect)
        self.addCleanup(other.close)
        with self.assertRaises(OSError):
            net._http_get(other.address, "/x", cap=1000, timeout=5)


class SwitchOrderTest(unittest.TestCase):
    def test_full_disk_on_switch_off_still_stops_and_recovers(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            service.set_enabled(True)
            self.assertIsNotNone(service._server)
            service._save_config = mock.Mock(
                side_effect=OSError("disco cheio"))
            status = service.set_enabled(False)
            self.assertFalse(status["enabled"])
            self.assertIsNone(service._server)
            self.assertTrue(service._stop.is_set())
            self.assertIn("disco", status["last_error"])
            del service._save_config
            status = service.set_enabled(True)
            try:
                self.assertTrue(status["connected"])
                self.assertIsNotNone(service._server)
            finally:
                service.set_enabled(False)

    def test_full_disk_on_switch_on_runs_and_says_so(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            service._save_config = mock.Mock(
                side_effect=OSError("disco cheio"))
            status = service.set_enabled(True)
            try:
                self.assertTrue(status["connected"])
                self.assertIn("disco", status["last_error"])
                # A sync round finishing must not erase the warning.
                self.assertIn("disco", service.status()["last_error"])
            finally:
                del service._save_config
                service.set_enabled(False)

    def test_failed_bind_never_persists_on(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            service.make_node_server = mock.Mock(
                side_effect=net.NetworkError("porta ocupada"))
            with self.assertRaises(net.NetworkError):
                service.set_enabled(True)
            self.assertFalse(service.config["enabled"])
            self.assertIsNone(service._server)
            reloaded = make_service(data)
            self.assertFalse(reloaded.config["enabled"])


class CorruptStateTest(unittest.TestCase):
    def _service_with(self, data, name, content):
        root = Path(data) / "network"
        root.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(
            content if isinstance(content, str) else json.dumps(content))
        return make_service(data)

    def test_wrong_typed_fields_start_and_answer_status(self):
        variants = [
            ("state.json", {"new_works_last_sync": "x",
                            "last_sync_at": "ontem"}),
            ("state.json", {"first_seen": [1], "downloaded_at": [],
                            "removed_works": "todas",
                            "seeded_starter": [1, 2]}),
            ("own.json", [{}]),
            ("own.json", {"obra": True}),
            ("config.json", {"manual_peers": 123, "meeting_points": {}}),
            ("config.json", {"blocked_works": 123, "pinned": {},
                             "followed": "ela", "enabled": "sim",
                             "bootstrap": [["ok", 6881], ["mau", "x"], 7]}),
            ("config.json", {"blocked_curator_works": [],
                             "blocked_curator_names": 3}),
            ("catalogs.json", {"a": "str"}),
            ("catalogs.json", {"b" * 64: {"public_key": "c" * 64,
                                           "entries": []}}),
            ("catalogs.json", {"b" * 64: {"public_key": "b" * 64,
                                           "entries": "muitas"}}),
            ("peers.json", {"http://8.8.8.8:8770": {
                "address": 5, "last_ok": "agora", "failures": [],
                "announcement": {"expires_at": "nunca"},
                "source": 9, "allow_private": "sim"}}),
            ("peers.json", ["http://8.8.8.8:8770"]),
        ]
        for name, content in variants:
            with self.subTest(name=name, content=content), \
                    tempfile.TemporaryDirectory() as data:
                service = self._service_with(data, name, content)
                status = service.status()
                self.assertFalse(status["enabled"])
                self.assertEqual(status["works"], [])

    def test_corrupt_enabled_never_switches_the_network_on(self):
        with tempfile.TemporaryDirectory() as data:
            service = self._service_with(
                data, "config.json", {"enabled": 1})
            self.assertFalse(service.config["enabled"])

    def test_truncated_file_is_quarantined_not_deleted(self):
        with tempfile.TemporaryDirectory() as data:
            service = self._service_with(
                data, "state.json", '{"first_seen": {"abc')
            quarantined = service.root / "state.json.corrompido"
            self.assertTrue(quarantined.exists())
            self.assertEqual(quarantined.read_text(),
                             '{"first_seen": {"abc')
            service.status()
            service._save_state()  # the fresh file works normally
            self.assertTrue((service.root / "state.json").exists())
            self.assertTrue(quarantined.exists())

    def test_binary_garbage_is_quarantined_too(self):
        with tempfile.TemporaryDirectory() as data:
            root = Path(data) / "network"
            root.mkdir(parents=True)
            (root / "config.json").write_bytes(b"\xff\xfe\x00lixo")
            service = make_service(data)
            self.assertTrue(
                (service.root / "config.json.corrompido").exists())
            service.status()

    def test_good_fields_survive_next_to_bad_ones(self):
        with tempfile.TemporaryDirectory() as data:
            good = "d" * 64
            service = self._service_with(data, "config.json", {
                "pinned": [good, "lixo", 7, good],
                "manual_peers": ["http://8.8.8.8:8770", 42],
                "blocked_works": "todas"})
            self.assertEqual(service.config["pinned"], [good])
            self.assertEqual(service.config["manual_peers"],
                             ["http://8.8.8.8:8770"])
            self.assertEqual(service.config["blocked_works"], [])


if __name__ == "__main__":
    unittest.main()
