"""Regression tests for the VOX network security review (front A).

Each test names the failure it pins: imported directories must not
become trusted manual peers, downloads must respect the real disk
cap with a lying manifest and never leave the UI stuck on
"downloading", curator spam must be capped per round, private IPs
must not leak, blocking must hide/stop serving, switching off must
stop work and remove the UPnP mapping, dead manual peers must not
starve gossip, UPnP answers must come from the router, servers must
cap simultaneous connections, and invalid audio must fail visibly
in Portuguese.
"""

import hashlib
import http.client
import importlib.util
import json
import socket
import tempfile
import threading
import time
import unittest
import wave
import struct
import math
from pathlib import Path
from unittest import mock

from cypheraudio import network as net
from cypheraudio.catalog import CatalogEntry, SignedCatalog
from cypheraudio.manifest import Chapter, WorkManifest
from cypheraudio.network import NetworkError, NetworkService
from cypheraudio.signing import generate_keypair


def make_service(data_dir, **overrides):
    options = dict(node_port=0, lan_port=0, sync_interval=3600,
                    enable_dht=False, enable_upnp=False,
                    enable_lan=False, seed_starter=False)
    options.update(overrides)
    return NetworkService(data_dir, **options)


def write_tone(path, seconds=2):
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(b"".join(
            struct.pack("<h", int(8000 * math.sin(i / 10)))
            for i in range(8000 * seconds)))
    return path


def signed_catalog(private, public, entries, name="Curador"):
    catalog = SignedCatalog(curator_name=name, public_key=public,
                            entries=entries, issued_at=net._iso_now())
    catalog.sign(private)
    return catalog.to_dict()


def entry_for(work_id, size=100):
    return CatalogEntry(work_id=work_id, title="Obra", author="Autora",
                        language="pt-BR", license="CC0",
                        total_size_bytes=size, chapter_count=1,
                        manifest_hash=work_id)


class ImportDirectoryTrustTest(unittest.TestCase):
    def test_imported_peer_is_not_manual_and_cannot_probe_lan(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            directory = {"format": "cypheraudio-directory/1",
                         "announcements": [], "catalogs": [],
                         "peers": ["http://192.168.0.10:8770",
                                   "http://127.0.0.1:8770",
                                   "http://8.8.8.8:8770",
                                   "http://nome-publico.example:8770"]}
            service.import_directory(json.dumps(directory))
            # Private/loopback literals from a file: refused outright.
            self.assertNotIn("http://192.168.0.10:8770", service.peers)
            self.assertNotIn("http://127.0.0.1:8770", service.peers)
            # Nothing imported becomes a trusted manual peer, so a
            # public-looking name that later resolves into the LAN is
            # still refused at dial time (allow_private stays False).
            self.assertEqual(service.config["manual_peers"], [])
            for record in service.peers.values():
                self.assertNotEqual(record.get("source"), "manual")
                self.assertFalse(record.get("allow_private"))
            # A LAN address typed by the user remains allowed.
            service.add_manual_peer("http://192.168.0.10:8770")
            record = service.peers["http://192.168.0.10:8770"]
            self.assertEqual(record["source"], "manual")
            self.assertTrue(record["allow_private"])


class DownloadCapTest(unittest.TestCase):
    def _lying_work(self, service, chunk_count=6, chunk_size=4096):
        """Manifest declares 10 bytes; chunks really carry much more."""
        hashes = []
        blobs = {}
        for index in range(chunk_count):
            blob = bytes([index + 1]) * chunk_size
            # Valid WAV magic on the first chunk so only size lies.
            if index == 0:
                blob = b"RIFF" + blob[4:8] + b"WAVE" + blob[12:]
            digest = hashlib.sha256(blob).hexdigest()
            hashes.append(digest)
            blobs[digest] = blob
        manifest = WorkManifest(
            title="Mentiroso", author="Autora", language="pt-BR",
            license="CC0",
            chapters=[Chapter(id="c1", title="Mentiroso",
                              start_seconds=0, duration_seconds=10,
                              chunk_hashes=hashes, size_bytes=10,
                              language="pt-BR")],
            created_at="")
        service.store.put_manifest(manifest.work_id, manifest.to_dict())
        return manifest, blobs

    def test_lying_manifest_aborts_on_real_bytes_and_cleans_partial(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            service.set_enabled(True)
            manifest, blobs = self._lying_work(service)
            service._fetch_chunk_anywhere = (
                lambda chunk_hash, work_id, records: blobs[chunk_hash])
            with mock.patch.object(net, "MAX_STORE_BYTES", 8192):
                with self.assertRaises(NetworkError) as caught:
                    service.download_work(manifest.work_id)
            # Cycle 47: a lying size is named a lying size, never
            # dressed as a full shelf (the old sentence blamed both).
            self.assertIn("não confere com os blocos recebidos",
                          str(caught.exception))
            self.assertNotIn("espaço", str(caught.exception))
            # Partial chunks fetched in this attempt are cleaned up.
            for digest in blobs:
                self.assertFalse(service.store.has_chunk(digest))
            state = service._downloads[manifest.work_id]
            self.assertTrue(state["error"])
            self.assertTrue(state["finished"])
            service.set_enabled(False)

    def test_unexpected_failure_unsticks_downloading_state(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            service.set_enabled(True)
            manifest, blobs = self._lying_work(service, chunk_count=1)
            # Honest size this time; the fetch explodes unexpectedly.
            manifest.chapters[0].size_bytes = len(
                next(iter(blobs.values())))
            service.store.put_manifest(manifest.work_id,
                                       manifest.to_dict())

            def explode(*args):
                raise OSError("disco cheio simulado")
            service._fetch_chunk_anywhere = explode
            with self.assertRaises(NetworkError):
                service.download_work(manifest.work_id)
            state = service._downloads[manifest.work_id]
            self.assertTrue(state["finished"])
            self.assertTrue(state["error"])
            self.assertIn("Não consegui", state["error"])
            service.set_enabled(False)


class CuratorSpamTest(unittest.TestCase):
    def test_round_caps_new_curators_entries_and_bytes(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            catalogs = []
            for index in range(30):
                private, public = generate_keypair()
                entries = [entry_for(hashlib.sha256(
                    f"{index}-{i}".encode()).hexdigest())
                    for i in range(50)]
                catalogs.append(signed_catalog(private, public, entries))
            with service._ingest_budget():
                for catalog in catalogs:
                    service.ingest_catalog(catalog, source="gossip")
            self.assertLessEqual(len(service.catalogs),
                                 net.MAX_NEW_CURATORS_PER_ROUND)
            total_entries = sum(len(c["entries"])
                                for c in service.catalogs.values())
            self.assertLessEqual(
                total_entries, net.MAX_CATALOG_ENTRIES_PER_ROUND)


class PrivateIpLeakTest(unittest.TestCase):
    def test_own_announcement_and_directory_hide_lan_address(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            service.ensure_identity()
            service.my_addresses = lambda: [
                "http://192.168.0.10:8770", "http://8.8.8.8:8770"]
            announcement = service.my_announcement()
            self.assertEqual(announcement["addresses"],
                             ["http://8.8.8.8:8770"])
            status, body, _ = service.serve_bytes("/vox/announcement")
            self.assertNotIn(b"192.168.0.10", body)
            status, body, _ = service.serve_bytes("/vox/peers")
            self.assertNotIn(b"192.168.0.10", body)
            directory = service.export_directory()
            self.assertNotIn("192.168.0.10", json.dumps(directory))
            # Same-network discovery still announces the LAN address.
            lan = service.my_announcement(public_only=False)
            self.assertIn("http://192.168.0.10:8770", lan["addresses"])


class BlockCuratorTest(unittest.TestCase):
    def test_block_hides_and_stops_serving_downloaded_work(self):
        with tempfile.TemporaryDirectory() as d1, \
                tempfile.TemporaryDirectory() as d2:
            a = make_service(d1)
            b = make_service(d2)
            audio = write_tone(Path(d1) / "tone.wav")
            work_id = a.add_audio(audio, title="Obra A",
                                  author="Autora A",
                                  license_text="CC0")
            b.ingest_catalog(a.my_catalog().to_dict(), source="test")
            # Simulate B having downloaded it already.
            manifest = a._manifest_of(work_id)
            b.store.put_manifest(work_id, manifest.to_dict())
            for chapter in manifest.chapters:
                for chunk in chapter.chunk_hashes:
                    b.store.put_chunk(chunk, a.store.get_chunk(chunk))
            b.downloaded_at[work_id] = net._now()
            b.materialize(work_id)
            self.assertIn(work_id,
                          {w["work_id"] for w in b.network_works()})
            chunk = manifest.chapters[0].chunk_hashes[0]
            self.assertEqual(b.serve_bytes(f"/chunks/{chunk}")[0], 200)

            b.set_curator_trust(a.public_key, "bloquear")
            self.assertNotIn(work_id,
                             {w["work_id"] for w in b.network_works()})
            self.assertEqual(b.serve_bytes(f"/chunks/{chunk}")[0], 404)
            self.assertEqual(
                b.serve_bytes(f"/manifests/{work_id}")[0], 404)
            self.assertIsNone(b.chapter_file(work_id, 0))

    def test_remove_own_work(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            audio = write_tone(Path(data) / "tone.wav")
            work_id = service.add_audio(audio, title="Minha obra",
                                        author="Eu", license_text="CC0")
            self.assertIn(work_id, service.own_work_ids)
            service.remove_work(work_id)
            self.assertNotIn(work_id, service.own_work_ids)
            self.assertNotIn(
                work_id, {w["work_id"] for w in service.network_works()})
            self.assertEqual(
                service.my_catalog().entries, [])
            # The interface offers removal for own works too.
            app_js = (Path(__file__).parent.parent / "site"
                      / "app.js").read_text(encoding="utf-8") + "\n" + (Path(__file__).parent.parent / "site" / "net.js").read_text(encoding="utf-8")  # cycle 81 split
            self.assertIn("data-net-remove", app_js)
            card = app_js.split("function netWorkCard")[1].split(
                "function netWorkById")[0]
            # Remove is offered for any local work, own included,
            # and for a partial download (cycle 50); only pinning
            # is limited to other curators' works.
            self.assertIn("+ (w.local || partial\n", card)
            remove_at = card.index("data-net-remove")
            self.assertIn("+ (w.local", card[:remove_at])


class SwitchOffTest(unittest.TestCase):
    def test_switch_off_removes_upnp_mapping(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data, enable_upnp=True)
            removed = []
            with mock.patch.object(
                    net, "upnp_map_port_detailed",
                    return_value=("http://8.8.8.8:8770",
                                  "http://192.168.0.1:5000/ctl",
                                  8770)), \
                    mock.patch.object(
                        net, "upnp_unmap_port",
                        side_effect=lambda control, port:
                        removed.append((control, port)) or True):
                service.set_enabled(True)
                deadline = time.time() + 5
                while not service._upnp_mapping and \
                        time.time() < deadline:
                    time.sleep(0.05)
                self.assertTrue(service._upnp_mapping)
                service.set_enabled(False)
            self.assertEqual(
                removed, [("http://192.168.0.1:5000/ctl", 8770)])
            self.assertIsNone(service._public_address)

    def test_switch_off_aborts_download_between_chunks(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            service.set_enabled(True)
            hashes, blobs = [], {}
            for index in range(4):
                blob = (b"RIFF" + b"\x00" * 4 + b"WAVE"
                        + bytes([index]) * 2048)
                digest = hashlib.sha256(blob).hexdigest()
                hashes.append(digest)
                blobs[digest] = blob
            manifest = WorkManifest(
                title="Obra", author="Autora", language="pt-BR",
                license="CC0",
                chapters=[Chapter(
                    id="c1", title="Obra", start_seconds=0,
                    duration_seconds=10, chunk_hashes=hashes,
                    size_bytes=sum(len(b) for b in blobs.values()),
                    language="pt-BR")],
                created_at="")
            service.store.put_manifest(manifest.work_id,
                                       manifest.to_dict())
            calls = []

            def fetch(chunk_hash, work_id, records):
                calls.append(chunk_hash)
                if len(calls) == 1:
                    service.config["enabled"] = False
                    service._stop.set()
                return blobs[chunk_hash]
            service._fetch_chunk_anywhere = fetch
            with self.assertRaises(NetworkError) as caught:
                service.download_work(manifest.work_id)
            self.assertIn("desligada", str(caught.exception))
            self.assertLess(len(calls), 4)
            service.set_enabled(False)


class FairRotationTest(unittest.TestCase):
    def test_dead_manual_peers_do_not_starve_gossip(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            service.config["enabled"] = True
            now = net._now()
            for index in range(net.PEERS_PER_ROUND):
                address = f"http://127.0.0.1:{9000 + index}"
                service.peers[address] = {
                    "address": address, "source": "manual",
                    "allow_private": True, "public_key": "",
                    "last_sync": now, "last_ok": 0, "failures": 5}
            gossip = "http://8.8.8.8:8770"
            service.peers[gossip] = {
                "address": gossip, "source": "gossip",
                "allow_private": False, "public_key": "a" * 64,
                "last_sync": 0, "last_ok": 0, "failures": 0}
            attempted = []
            service._sync_peer = lambda record, deadline=None: (
                attempted.append(record["address"]) or 0)
            service._lan_query = lambda: None
            service._discover_meeting_points = lambda deadline=None: None
            service._discover_dht = lambda deadline=None: None
            service._auto_download_followed = lambda: 0
            service.sync_now()
            self.assertIn(gossip, attempted)


class UpnpOriginTest(unittest.TestCase):
    def test_location_must_come_from_the_router_itself(self):
        response = (b"HTTP/1.1 200 OK\r\nLOCATION: "
                    b"http://192.168.0.1:5000/desc.xml\r\n\r\n")
        self.assertEqual(
            net._upnp_parse_location(response,
                                     source_ip="192.168.0.1"),
            "http://192.168.0.1:5000/desc.xml")
        # A stranger on the LAN pointing us at another machine (or at
        # a public address) is refused.
        self.assertIsNone(net._upnp_parse_location(
            response, source_ip="192.168.0.77"))
        public = (b"HTTP/1.1 200 OK\r\nLOCATION: "
                  b"http://8.8.8.8:5000/desc.xml\r\n\r\n")
        self.assertIsNone(net._upnp_parse_location(
            public, source_ip="8.8.8.8"))
        # The control URL cannot leave the router either.
        xml = ("<service><serviceType>urn:schemas-upnp-org:service:"
               "WANIPConnection:1</serviceType>"
               "<controlURL>http://8.8.8.8/ctl</controlURL></service>")
        self.assertIsNone(net._upnp_control_url(
            xml, "http://192.168.0.1:5000/d.xml"))


class ConnectionCapTest(unittest.TestCase):
    def test_bounded_server_refuses_beyond_cap(self):
        from cypheraudio.node import BoundedThreadingHTTPServer
        import http.server

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

        server = BoundedThreadingHTTPServer(
            ("127.0.0.1", 0), Handler, max_connections=2)
        try:
            self.assertEqual(server.max_connections, 2)
            # Saturate the connection budget; the next request must
            # be closed without spawning a handler thread.
            self.assertTrue(
                server._connection_semaphore.acquire(blocking=False))
            self.assertTrue(
                server._connection_semaphore.acquire(blocking=False))
            closed = []

            class FakeRequest:
                def shutdown(self, how):
                    closed.append("shutdown")

                def close(self):
                    closed.append("close")
            server.process_request(FakeRequest(), ("127.0.0.1", 1234))
            self.assertIn("close", closed)
        finally:
            server.server_close()

    def test_all_servers_are_bounded(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            server = service.make_node_server()
            try:
                self.assertLessEqual(server.max_connections, 64)
            finally:
                server.server_close()
        from cypheraudio.rendezvous import make_rendezvous_server
        rendezvous = make_rendezvous_server("127.0.0.1", 0)
        try:
            self.assertLessEqual(rendezvous.max_connections, 256)
        finally:
            rendezvous.server_close()
        from cypheraudio.node import NodeStore, make_server
        with tempfile.TemporaryDirectory() as data:
            node = make_server(NodeStore(data), "127.0.0.1", 0)
            try:
                self.assertLessEqual(node.max_connections, 64)
            finally:
                node.server_close()


class InvalidAudioTest(unittest.TestCase):
    def test_add_invalid_audio_fails_visibly_in_portuguese(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            bogus = Path(data) / "nao-e-audio.wav"
            bogus.write_bytes(b"isto e um texto qualquer, nao audio")
            with self.assertRaises(NetworkError) as caught:
                service.add_audio(bogus, title="Falso", author="Eu",
                                  license_text="CC0")
            self.assertIn("áudio válido", str(caught.exception))
            self.assertEqual(service.own_work_ids, set())

    def test_player_surfaces_audio_error(self):
        app_js = (Path(__file__).parent.parent / "site"
                  / "app.js").read_text(encoding="utf-8") + "\n" + (Path(__file__).parent.parent / "site" / "net.js").read_text(encoding="utf-8")  # cycle 81 split
        self.assertIn('audio.addEventListener("error"', app_js)
        self.assertIn("audioError", app_js)


def _downloaded_copy(source, target, work_id):
    manifest = source._manifest_of(work_id)
    target.store.put_manifest(work_id, manifest.to_dict())
    for chapter in manifest.chapters:
        for chunk in chapter.chunk_hashes:
            target.store.put_chunk(chunk, source.store.get_chunk(chunk))
    target.downloaded_at[work_id] = net._now()
    target.materialize(work_id)
    return manifest


class DirectBlockWorkTest(unittest.TestCase):
    """Hidden client: "Bloquear obra" did not block a downloaded
    work whose (non-blocked) curator catalog was still present."""

    def test_direct_block_wins_over_curator_catalog(self):
        with tempfile.TemporaryDirectory() as d1, \
                tempfile.TemporaryDirectory() as d2:
            a = make_service(d1)
            b = make_service(d2)
            audio = write_tone(Path(d1) / "tone.wav")
            work_id = a.add_audio(audio, title="Obra A",
                                  author="Autora A",
                                  license_text="CC0")
            b.ingest_catalog(a.my_catalog().to_dict(), source="test")
            b.set_curator_trust(a.public_key, "seguir")
            manifest = _downloaded_copy(a, b, work_id)
            chunk = manifest.chapters[0].chunk_hashes[0]
            self.assertIn(work_id,
                          {w["work_id"] for w in b.network_works()})

            b.block_work(work_id)

            self.assertNotIn(work_id,
                             {w["work_id"] for w in b.network_works()})
            self.assertEqual(
                b.serve_bytes(f"/manifests/{work_id}")[0], 404)
            self.assertEqual(b.serve_bytes(f"/chunks/{chunk}")[0], 404)
            have = json.loads(b.serve_bytes(f"/vox/have/{work_id}")[1])
            self.assertFalse(have["have"])
            self.assertFalse(have["complete"])
            for payload in (b.catalogs_payload(),
                            b.export_directory()):
                announced = {
                    entry["work_id"]
                    for catalog in payload["catalogs"]
                    for entry in catalog.get("entries") or []}
                self.assertNotIn(work_id, announced)
            self.assertIsNone(b.chapter_file(work_id, 0))
            with self.assertRaises(NetworkError):
                b.download_work(work_id)

    def test_curator_only_block_still_rescued_by_other_curator(self):
        with tempfile.TemporaryDirectory() as d1, \
                tempfile.TemporaryDirectory() as d2:
            a = make_service(d1)
            b = make_service(d2)
            audio = write_tone(Path(d1) / "tone.wav")
            work_id = a.add_audio(audio, title="Obra A",
                                  author="Autora A",
                                  license_text="CC0")
            b.ingest_catalog(a.my_catalog().to_dict(), source="test")
            other_private, other_public = generate_keypair()
            b.ingest_catalog(
                signed_catalog(other_private, other_public,
                               [entry_for(work_id)], name="Outra"),
                source="test")
            manifest = _downloaded_copy(a, b, work_id)
            chunk = manifest.chapters[0].chunk_hashes[0]

            # Blocking only curator A must not censor a work another
            # (non-blocked) curator also offers.
            b.set_curator_trust(a.public_key, "bloquear")
            self.assertIn(work_id,
                          {w["work_id"] for w in b.network_works()})
            self.assertEqual(b.serve_bytes(f"/chunks/{chunk}")[0], 200)
            announced = {
                entry["work_id"]
                for catalog in b.catalogs_payload()["catalogs"]
                for entry in catalog.get("entries") or []}
            self.assertIn(work_id, announced)


class ManualPeerRedirectTest(unittest.TestCase):
    """Hidden client: a typed LAN peer's signed announcement could
    redirect the node to other LAN/loopback addresses as manual."""

    def test_only_exact_typed_address_keeps_private_trust(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            service.config["enabled"] = True
            typed = "http://192.168.0.10:8770"
            service.add_manual_peer(typed)
            private, _public = generate_keypair()
            announcement = net.make_announcement(private, [
                typed,
                "http://192.168.0.1:80",
                "http://127.0.0.1:2375",
                "http://8.8.8.8:8770",
            ])
            answers = {"/vox/announcement": announcement,
                       "/vox/catalog": {},
                       "/vox/catalogs": {"catalogs": []},
                       "/vox/peers": {"announcements": []}}

            def fake_get(address, path, cap=None, timeout=8):
                return answers[path]
            with mock.patch.object(net, "_http_get_json", fake_get):
                service._sync_peer(service.peers[typed])
            self.assertEqual(service.peers[typed]["source"], "manual")
            self.assertTrue(service.peers[typed]["allow_private"])
            self.assertNotIn("http://192.168.0.1:80", service.peers)
            self.assertNotIn("http://127.0.0.1:2375", service.peers)
            public = service.peers["http://8.8.8.8:8770"]
            self.assertNotEqual(public["source"], "manual")
            self.assertFalse(public["allow_private"])

    def test_persisted_poisoned_manual_peer_is_demoted_on_load(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            service.add_manual_peer("http://192.168.0.10:8770")
            poisoned = "http://127.0.0.1:2375"
            service.peers[poisoned] = {
                "address": poisoned, "source": "manual",
                "allow_private": True, "public_key": "a" * 64,
                "last_seen": net._now(), "failures": 0,
                "last_sync": 0, "last_ok": 0}
            service._save_peers()
            reloaded = make_service(data)
            record = reloaded.peers[poisoned]
            self.assertNotEqual(record["source"], "manual")
            self.assertFalse(record["allow_private"])
            typed = reloaded.peers["http://192.168.0.10:8770"]
            self.assertEqual(typed["source"], "manual")
            self.assertTrue(typed["allow_private"])


def _http(port, path, host=None, method="GET"):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    headers = {"Host": host} if host else {}
    conn.request(method, path, headers=headers)
    response = conn.getresponse()
    body = response.read()
    status = response.status
    conn.close()
    return status, body


class LinuxLauncherNetworkTest(unittest.TestCase):
    """Hidden client: Linux/macOS launcher had no Rede section and
    /api/rede/status answered 404 in silence."""

    def test_linux_launcher_serves_network_api_off_by_default(self):
        root = Path(__file__).parent.parent
        spec = importlib.util.spec_from_file_location(
            "launch_vox_regression",
            root / "packaging" / "launch_vox.py")
        launch_vox = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(launch_vox)
        with tempfile.TemporaryDirectory() as data:
            server = launch_vox.make_server(
                root=root, port=0, data_dir=Path(data))
            thread = threading.Thread(target=server.serve_forever,
                                      daemon=True)
            thread.start()
            try:
                port = server.server_address[1]
                status, body = _http(port, "/api/rede/status")
                self.assertEqual(status, 200)
                self.assertFalse(json.loads(body)["enabled"])
                status, _body = _http(port, "/site/")
                self.assertEqual(status, 200)
            finally:
                server.shutdown()
                server.server_close()
                service = getattr(server, "network_service", None)
                if service is not None:
                    service.stop()

    def test_unavailable_network_api_warns_visibly_in_portuguese(self):
        app_js = (Path(__file__).parent.parent / "site"
                  / "app.js").read_text(encoding="utf-8") + "\n" + (Path(__file__).parent.parent / "site" / "net.js").read_text(encoding="utf-8")  # cycle 81 split
        self.assertIn("redeUnavailable", app_js)
        self.assertIn("não está disponível", app_js)
        refresh = app_js.split("function netRefresh")[1].split(
            "function fmtBytes")[0]
        self.assertIn('$("rede").hidden = false', refresh)


class PlayerStaticServerTest(unittest.TestCase):
    """Hidden client: forged Host read source files and directory
    listings from the whole repository root."""

    def test_host_allowlist_no_listing_no_traversal(self):
        from cypheraudio import winlauncher
        root = Path(__file__).parent.parent
        server = winlauncher.make_player_server(root, "127.0.0.1", 0)
        thread = threading.Thread(target=server.serve_forever,
                                  daemon=True)
        thread.start()
        try:
            port = server.server_address[1]
            self.assertEqual(_http(port, "/site/")[0], 200)
            self.assertEqual(_http(port, "/web/")[0], 200)
            self.assertEqual(
                _http(port, "/site/app.js")[0], 200)
            self.assertEqual(
                _http(port, "/site/", host="evil.example")[0], 403)
            self.assertEqual(
                _http(port, "/site/app.js",
                      host="evil.example")[0], 403)
            for path in ("/cypheraudio/network.py", "/packaging/",
                         "/site/audio/", "/web/../cypheraudio/network.py",
                         "/site/%2e%2e/cypheraudio/network.py",
                         "/site/..%2fcypheraudio%2fnetwork.py",
                         "/tests/", "/docs/network.md"):
                status, body = _http(port, path)
                self.assertEqual(status, 404, path)
                self.assertNotIn(b"NetworkService", body, path)
                self.assertNotIn(b"Directory listing", body, path)
            status, body = _http(port, "/site/", method="HEAD")
            self.assertEqual(status, 200)
            self.assertEqual(body, b"")
        finally:
            server.shutdown()
            server.server_close()


class LocalFloodTest(unittest.TestCase):
    """Hidden client: a local flood of incomplete requests held
    every connection slot and trapped the interface."""

    def test_incomplete_requests_expire_and_free_the_slots(self):
        from cypheraudio import winlauncher
        from cypheraudio.node import BoundedThreadingHTTPServer
        root = Path(__file__).parent.parent

        class FastDeadline(winlauncher._PlayerHandler):
            timeout = 5
            header_deadline_seconds = 0.5

        import functools
        handler = functools.partial(FastDeadline,
                                    directory=str(root))
        server = BoundedThreadingHTTPServer(
            ("127.0.0.1", 0), handler, max_connections=2)
        thread = threading.Thread(target=server.serve_forever,
                                  daemon=True)
        thread.start()
        socks = []
        try:
            port = server.server_address[1]
            # Saturate both slots with dripped, incomplete requests:
            # each byte arrives well inside the per-read timeout, so
            # only a total header deadline can free the slots.
            for _ in range(2):
                sock = socket.create_connection(("127.0.0.1", port),
                                                timeout=5)
                sock.sendall(b"GET /site/ HTTP/1.1\r\nHost: 127")
                socks.append(sock)
            deadline = time.time() + 4
            while time.time() < deadline:
                for sock in socks:
                    try:
                        sock.sendall(b".")
                    except OSError:
                        pass
                try:
                    status, _body = _http(port, "/site/")
                except OSError:
                    status = None
                if status == 200:
                    break
                time.sleep(0.2)
            self.assertEqual(status, 200)
        finally:
            for sock in socks:
                sock.close()
            server.shutdown()
            server.server_close()


class LicenseFormAndCardTest(unittest.TestCase):
    """Hidden client: the add-audio form offered CC BY/CC BY-SA and
    the shelf card repeated the license above the hash."""

    def test_form_offers_only_public_domain_cc0_or_own_work(self):
        index = ((Path(__file__).parent.parent / "site"
                  / "index.html").read_text(encoding="utf-8")
                 + "\n" + (Path(__file__).parent.parent / "site"
                  / "net.js").read_text(encoding="utf-8"))  # cycle 86: #rede is net.js's injected template, in load order
        self.assertNotIn("<option>CC BY</option>", index)
        self.assertNotIn("CC BY-SA", index)
        self.assertIn('value="Domínio público"', index)
        self.assertIn('<option value="CC0">CC0</option>', index)
        self.assertIn("Minha obra, compartilho livremente", index)

    def test_card_meta_is_one_line_without_duplicated_license(self):
        app_js = (Path(__file__).parent.parent / "site"
                  / "app.js").read_text(encoding="utf-8") + "\n" + (Path(__file__).parent.parent / "site" / "net.js").read_text(encoding="utf-8")  # cycle 81 split
        card = app_js.split("function trackCard")[1].split(
            "function wireTrackButtons")[0]
        self.assertNotIn('esc(d.license) + ": " + esc(t.license)',
                         card)
        # The hash stays, on the same single discreet meta line.
        self.assertIn("(t.sha256 || \"\").slice(0, 16)", card)
        self.assertIn('class="meta"', card)
        self.assertNotIn('"<br>"', card)


if __name__ == "__main__":
    unittest.main()
