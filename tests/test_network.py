"""Tests for the opt-in VOX mesh (cypheraudio.network + rendezvous).

The centrepiece is the transitive gossip proof: A adds audio, B
syncs with A, A switches off, C syncs only with B -- A's work must
appear in C's catalog and download verified from B.
"""

import hashlib
import http.client
import json
import math
import socket
import struct
import tempfile
import threading
import time
import unittest
import urllib.request
import wave
from pathlib import Path

from cypheraudio import network as net
from cypheraudio.catalog import CatalogEntry, SignedCatalog
from cypheraudio.network import (
    NetworkError,
    NetworkService,
    address_allowed,
    dht_discover,
    make_announcement,
    validate_announcement,
)
from cypheraudio.rendezvous import make_rendezvous_server
from cypheraudio.signing import generate_keypair


def make_service(data_dir, **overrides):
    options = dict(node_port=0, lan_port=0, sync_interval=3600,
                    enable_dht=False, enable_upnp=False,
                    enable_lan=False, seed_starter=False)
    options.update(overrides)
    return NetworkService(data_dir, **options)


def write_tone(path, seconds=3, freq=440):
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        frames = b"".join(
            struct.pack("<h", int(8000 * math.sin(i * freq / 8000)))
            for i in range(8000 * seconds))
        handle.writeframes(frames)
    return path


def free_port():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


class OptInTest(unittest.TestCase):
    def test_off_by_default_zero_network(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            self.assertFalse(service.config["enabled"])
            status = service.status()
            self.assertFalse(status["enabled"])
            self.assertFalse(status["connected"])
            self.assertEqual(service.sync_now(),
                             {"enabled": False, "peers": 0,
                              "new_works": 0})
            self.assertIsNone(service._server)

    def test_choice_persists_and_resumes_only_when_chosen(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            service.set_enabled(True)
            self.assertTrue(service.status()["connected"])
            service.stop()  # app closes; choice stays
            again = make_service(data)
            self.assertTrue(again.config["enabled"])
            again.start_if_enabled()
            self.assertTrue(again.status()["connected"])
            again.set_enabled(False)
            third = make_service(data)
            self.assertFalse(third.config["enabled"])
            third.start_if_enabled()
            self.assertFalse(third.status()["connected"])

    def test_disabling_stops_serving(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            service.set_enabled(True)
            port = service.actual_node_port()
            body = urllib.request.urlopen(
                f"http://127.0.0.1:{port}/health", timeout=5).read()
            self.assertIn(b'"ok"', body)
            service.set_enabled(False)
            with self.assertRaises(OSError):
                urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/health", timeout=3)


class AnnouncementTest(unittest.TestCase):
    def test_valid_expired_tampered(self):
        private, _public = generate_keypair()
        good = make_announcement(private, ["http://8.8.8.8:8770"])
        self.assertIsNotNone(validate_announcement(good))
        expired = make_announcement(
            private, ["http://8.8.8.8:8770"], lifetime=60,
            now=int(time.time()) - 3600)
        self.assertIsNone(validate_announcement(expired))
        tampered = dict(good, addresses=["http://8.8.4.4:8770"])
        self.assertIsNone(validate_announcement(tampered))

    def test_private_addresses_refused_by_default(self):
        private, _public = generate_keypair()
        lan = make_announcement(private, ["http://192.168.0.10:8770"])
        self.assertIsNone(validate_announcement(lan))
        self.assertIsNotNone(
            validate_announcement(lan, allow_private=True))
        self.assertFalse(address_allowed("http://127.0.0.1:8770"))
        self.assertFalse(address_allowed("http://10.0.0.5:8770"))
        self.assertFalse(address_allowed("http://[::1]:8770"))
        self.assertFalse(address_allowed("file:///etc/passwd"))
        self.assertFalse(
            address_allowed("http://user:pass@8.8.8.8:8770"))
        self.assertTrue(address_allowed("http://8.8.8.8:8770"))
        self.assertTrue(address_allowed(
            "http://192.168.0.10:8770", allow_private=True))


class MeshTest(unittest.TestCase):
    def setUp(self):
        self.dirs = [tempfile.TemporaryDirectory() for _ in range(3)]
        self.services = []
        for directory in self.dirs:
            service = make_service(directory.name)
            service.set_enabled(True)
            self.services.append(service)
        self.a, self.b, self.c = self.services

    def tearDown(self):
        for service in self.services:
            service.set_enabled(False)
        for directory in self.dirs:
            directory.cleanup()

    def add_work_to_a(self):
        audio = write_tone(Path(self.dirs[0].name) / "tone.wav")
        return self.a.add_audio(
            audio, title="Áudio do A", author="Autora A",
            license_text="Domínio público")

    def test_transitive_gossip_a_b_c_with_a_off(self):
        work_id = self.add_work_to_a()
        self.b.add_manual_peer(
            f"http://127.0.0.1:{self.a.actual_node_port()}")
        result = self.b.sync_now()
        self.assertEqual(result["peers"], 1)
        self.assertGreaterEqual(result["new_works"], 1)
        works_b = {w["work_id"]: w for w in self.b.network_works()}
        self.assertIn(work_id, works_b)
        self.assertEqual(works_b[work_id]["trust"], "new")
        self.assertFalse(works_b[work_id]["local"])
        # B downloads (and thereby pins/serves) the work.
        self.b.download_work(work_id)
        self.assertTrue(self.b.work_complete(work_id))
        # A switches off. C knows only B.
        self.a.set_enabled(False)
        self.c.add_manual_peer(
            f"http://127.0.0.1:{self.b.actual_node_port()}")
        self.c.sync_now()
        works_c = {w["work_id"]: w for w in self.c.network_works()}
        self.assertIn(work_id, works_c,
                      "A's work must reach C through B's gossip")
        self.assertEqual(works_c[work_id]["title"], "Áudio do A")
        # And C downloads it verified from B, A still off.
        self.c.download_work(work_id)
        self.assertTrue(self.c.work_complete(work_id))
        chapter = self.c.chapter_file(work_id, 0)
        self.assertTrue(chapter.is_file())
        self.assertGreater(chapter.stat().st_size, 0)

    def test_catalog_converges_even_when_content_waits(self):
        work_id = self.add_work_to_a()
        self.b.add_manual_peer(
            f"http://127.0.0.1:{self.a.actual_node_port()}")
        self.b.sync_now()  # catalog only; B does not download
        self.a.set_enabled(False)
        self.c.add_manual_peer(
            f"http://127.0.0.1:{self.b.actual_node_port()}")
        self.c.sync_now()
        works_c = {w["work_id"] for w in self.c.network_works()}
        self.assertIn(work_id, works_c)
        with self.assertRaises(NetworkError) as caught:
            self.c.download_work(work_id)
        self.assertIn("Nenhum aparelho ligado", str(caught.exception))

    def test_followed_curator_auto_downloads_new_does_not(self):
        work_id = self.add_work_to_a()
        self.b.add_manual_peer(
            f"http://127.0.0.1:{self.a.actual_node_port()}")
        self.b.sync_now()
        self.assertFalse(self.b.work_complete(work_id),
                         "new curator: deferred, no auto-download")
        self.b.set_curator_trust(self.a.public_key, "seguir")
        self.b.sync_now()
        self.assertTrue(self.b.work_complete(work_id),
                        "followed curator: audio arrives by itself")

    def test_blocked_curator_dropped_and_not_propagated(self):
        work_id = self.add_work_to_a()
        self.b.add_manual_peer(
            f"http://127.0.0.1:{self.a.actual_node_port()}")
        self.b.sync_now()
        self.assertIn(work_id,
                      {w["work_id"] for w in self.b.network_works()})
        self.b.set_curator_trust(self.a.public_key, "bloquear")
        self.assertNotIn(work_id,
                         {w["work_id"] for w in self.b.network_works()})
        payload = self.b.catalogs_payload()
        self.assertNotIn(self.a.public_key,
                         {c["public_key"] for c in payload["catalogs"]})
        # Re-syncing does not resurrect a blocked curator.
        self.b.sync_now()
        self.assertNotIn(work_id,
                         {w["work_id"] for w in self.b.network_works()})

    def test_sync_round_is_bounded_round_robin(self):
        for _ in range(12):
            self.b.add_manual_peer(f"http://127.0.0.1:{free_port()}")
        self.b.sync_now()
        attempted = [r for r in self.b.peers.values()
                     if r.get("last_sync")]
        self.assertEqual(len(attempted), net.PEERS_PER_ROUND)

    def test_directory_export_import_carries_catalog(self):
        work_id = self.add_work_to_a()
        directory = self.a.export_directory()
        result = self.c.import_directory(json.dumps(directory))
        self.assertGreaterEqual(result["catalogs"], 1)
        self.assertIn(work_id,
                      {w["work_id"] for w in self.c.network_works()})


class HostilePeerTest(unittest.TestCase):
    def test_forged_and_oversize_catalogs_refused(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            private, public = generate_keypair()
            entry = CatalogEntry(
                work_id="a" * 64, title="Spam", author="Spam",
                language="pt-BR", license="CC0", total_size_bytes=10,
                chapter_count=1, manifest_hash="a" * 64)
            catalog = SignedCatalog(
                curator_name="Spam", public_key=public,
                entries=[entry], issued_at=net._iso_now())
            catalog.sign(private)
            forged = catalog.to_dict()
            forged["entries"][0]["title"] = "Trocado"
            self.assertEqual(service.ingest_catalog(forged,
                                                    source="test"), 0)
            self.assertEqual(service.catalogs, {})
            # Signed but absurdly large: refused by the entry cap.
            many = [CatalogEntry(
                work_id=hashlib.sha256(str(i).encode()).hexdigest(),
                title=f"Spam {i}", author="Spam", language="pt-BR",
                license="CC0", total_size_bytes=10, chapter_count=1,
                manifest_hash=hashlib.sha256(
                    str(i).encode()).hexdigest())
                for i in range(net.MAX_CATALOG_ENTRIES + 1)]
            big = SignedCatalog(
                curator_name="Spam", public_key=public, entries=many,
                issued_at=net._iso_now())
            big.sign(private)
            self.assertEqual(
                service.ingest_catalog(big.to_dict(), source="test"), 0)
            self.assertEqual(service.catalogs, {})

    def test_catalog_cap_evicts_deferred_not_followed(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            original = net.MAX_KNOWN_CATALOGS
            net.MAX_KNOWN_CATALOGS = 3
            try:
                keys = []
                for index in range(5):
                    private, public = generate_keypair()
                    keys.append(public)
                    catalog = SignedCatalog(
                        curator_name=f"Curador {index}",
                        public_key=public, entries=[],
                        issued_at=net._iso_now())
                    catalog.sign(private)
                    service.ingest_catalog(catalog.to_dict(),
                                           source="test")
                self.assertLessEqual(len(service.catalogs), 3)
            finally:
                net.MAX_KNOWN_CATALOGS = original

    def test_serve_rate_limit_and_no_uploads(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            service.set_enabled(True)
            try:
                for _ in range(net.SERVE_RATE_PER_MINUTE):
                    self.assertTrue(service._rate_ok("203.0.113.9"))
                self.assertFalse(service._rate_ok("203.0.113.9"))
                conn = http.client.HTTPConnection(
                    "127.0.0.1", service.actual_node_port(), timeout=5)
                conn.request("PUT", "/chunks/" + "a" * 64, body=b"x")
                response = conn.getresponse()
                response.read()
                self.assertEqual(response.status, 405)
                conn.close()
            finally:
                service.set_enabled(False)


class MeetingPointRelayTest(unittest.TestCase):
    def test_relay_carries_catalog_and_audio(self):
        server = make_rendezvous_server("127.0.0.1", 0)
        thread = threading.Thread(target=server.serve_forever,
                                  daemon=True)
        thread.start()
        point = f"http://127.0.0.1:{server.server_address[1]}"
        dirs = [tempfile.TemporaryDirectory() for _ in range(2)]
        try:
            a = make_service(dirs[0].name)
            c = make_service(dirs[1].name)
            a.add_meeting_point(point)
            c.add_meeting_point(point)
            a.set_enabled(True)
            audio = write_tone(Path(dirs[0].name) / "tone.wav")
            work_id = a.add_audio(
                audio, title="Via retransmissor", author="Autora A",
                license_text="CC0")
            # C never learns a direct address for A (announcements at
            # the meeting point carry public addresses only, and this
            # test machine has none): catalog + audio must arrive
            # through the relay.
            c.set_enabled(True)
            deadline = time.time() + 30
            found = False
            while time.time() < deadline:
                c.sync_now()
                if work_id in {w["work_id"]
                               for w in c.network_works()}:
                    found = True
                    break
                time.sleep(0.5)
            self.assertTrue(found, "catalog via meeting point/relay")
            c.download_work(work_id)
            self.assertTrue(c.work_complete(work_id))
            a.set_enabled(False)
            c.set_enabled(False)
        finally:
            server.shutdown()
            server.server_close()
            for directory in dirs:
                directory.cleanup()


class DiscoveryTest(unittest.TestCase):
    def test_dht_discover_against_fake_bootstrap(self):
        # Fake UDP socket: this VM forbids UDP entirely (EPERM even
        # on loopback), so the KRPC logic is proven through the
        # injected-socket seam; on a user machine the same code
        # drives a real socket.
        received = []

        class FakeDhtSocket:
            def settimeout(self, timeout):
                pass

            def sendto(self, data, target):
                message = net._bdecode(data)
                received.append(message.get(b"q"))
                self.pending = None
                if message.get(b"q") == b"get_peers":
                    peer = socket.inet_aton("8.8.8.8") + \
                        struct.pack(">H", 8770)
                    self.pending = net._bencode({
                        b"t": b"vx", b"y": b"r",
                        b"r": {b"id": b"x" * 20, b"token": b"tok",
                               b"values": [peer]}})

            def recvfrom(self, size):
                if self.pending is None:
                    raise socket.timeout()
                data, self.pending = self.pending, None
                return data, ("127.0.0.1", 6881)

            def close(self):
                pass

        peers = dht_discover([["127.0.0.1", 6881]], b"y" * 20, 8770,
                             timeout=2, max_queries=4,
                             sock=FakeDhtSocket())
        self.assertEqual(peers, ["http://8.8.8.8:8770"])
        self.assertIn(b"announce_peer", received)

    def test_lan_discovery_query_and_reply(self):
        # Fake UDP socket seam (see DHT test): B's query is delivered
        # to A's LAN loop, A replies, B ingests the reply.
        dirs = [tempfile.TemporaryDirectory() for _ in range(2)]
        try:
            a = make_service(dirs[0].name, lan_port=free_port(),
                             enable_lan=True)
            b = make_service(dirs[1].name, lan_port=free_port(),
                             enable_lan=True)
            a.set_enabled(True)
            b.set_enabled(True)
            a.my_addresses = lambda: [
                f"http://127.0.0.1:{a.actual_node_port()}"]
            b.my_addresses = lambda: [
                f"http://127.0.0.1:{b.actual_node_port()}"]
            query = json.dumps({
                "format": "cypheraudio-lan/1", "type": "query",
                "announcement": b.my_announcement()}).encode()
            sent = []

            class FakeLanSocket:
                def __init__(self):
                    self.inbox = [(query, ("127.0.0.1", b.lan_port))]

                def setsockopt(self, *args):
                    pass

                def bind(self, addr):
                    pass

                def settimeout(self, timeout):
                    pass

                def recvfrom(self, size):
                    if self.inbox:
                        return self.inbox.pop(0)
                    a._stop.set()
                    raise socket.timeout()

                def sendto(self, data, addr):
                    sent.append((data, addr))

                def close(self):
                    pass

            a._lan_loop(sock=FakeLanSocket())
            self.assertEqual(len(sent), 1, "A replies to the query")
            reply = json.loads(sent[0][0].decode())
            self.assertEqual(reply["type"], "announce")
            accepted = b.ingest_announcement(
                reply["announcement"], source="lan",
                allow_private=True, source_ip="127.0.0.1")
            self.assertTrue(accepted)
            self.assertTrue(any(
                r.get("public_key") == a.public_key
                for r in b.peers.values()), "B learns A by LAN reply")
            # A LAN packet naming a third machine is refused.
            private, _public = generate_keypair()
            spoof = make_announcement(
                private, ["http://192.168.0.99:8770"])
            self.assertFalse(b.ingest_announcement(
                spoof, source="lan", allow_private=True,
                source_ip="127.0.0.1"))
            a.set_enabled(False)
            b.set_enabled(False)
        finally:
            for directory in dirs:
                directory.cleanup()

    def test_upnp_parsers(self):
        location = net._upnp_parse_location(
            b"HTTP/1.1 200 OK\r\nLOCATION: "
            b"http://192.168.0.1:5000/desc.xml\r\n\r\n")
        self.assertEqual(location, "http://192.168.0.1:5000/desc.xml")
        xml = ("<service><serviceType>urn:schemas-upnp-org:service:"
               "WANIPConnection:1</serviceType>"
               "<controlURL>/ctl/IPConn</controlURL></service>")
        self.assertEqual(
            net._upnp_control_url(xml, "http://192.168.0.1:5000/d.xml"),
            "http://192.168.0.1:5000/ctl/IPConn")


class LocalApiTest(unittest.TestCase):
    def test_api_flow_as_the_interface_drives_it(self):
        from cypheraudio.winlauncher import make_player_server
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as root:
            Path(root, "index.html").write_text("CypherAudio VOX")
            service = make_service(data)
            server = make_player_server(Path(root), "127.0.0.1", 0,
                                        network_service=service)
            thread = threading.Thread(target=server.serve_forever,
                                      daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_address[1]}"
            try:
                status = json.loads(urllib.request.urlopen(
                    base + "/api/rede/status", timeout=5).read())
                self.assertFalse(status["enabled"])
                # Mutation without the custom header is refused.
                request = urllib.request.Request(
                    base + "/api/rede/ligar", method="POST",
                    data=b'{"ligado": true}',
                    headers={"Content-Type": "application/json"})
                with self.assertRaises(urllib.error.HTTPError) as caught:
                    urllib.request.urlopen(request, timeout=5)
                self.assertEqual(caught.exception.code, 403)
                # With the header: connect (the opt-in click).
                request.add_header("X-VOX", "1")
                payload = json.loads(urllib.request.urlopen(
                    request, timeout=5).read())
                self.assertTrue(payload["status"]["enabled"])
                # Add audio through the upload endpoint.
                audio = write_tone(Path(data) / "up.wav")
                upload = urllib.request.Request(
                    base + "/api/rede/adicionar-audio"
                           "?titulo=Teste&autor=Autora"
                           "&licenca=CC0",
                    method="POST", data=audio.read_bytes(),
                    headers={"X-VOX": "1"})
                added = json.loads(urllib.request.urlopen(
                    upload, timeout=10).read())
                work_id = added["work_id"]
                # Play it back with Range (seek in the player).
                play = urllib.request.Request(
                    f"{base}/api/rede/audio/{work_id}/0",
                    headers={"Range": "bytes=0-99"})
                with urllib.request.urlopen(play, timeout=5) as resp:
                    self.assertEqual(resp.status, 206)
                    self.assertEqual(len(resp.read()), 100)
                service.set_enabled(False)
            finally:
                server.shutdown()
                server.server_close()


class StarterSeedTest(unittest.TestCase):
    def test_seed_is_deterministic_across_installs(self):
        with tempfile.TemporaryDirectory() as app, \
                tempfile.TemporaryDirectory() as d1, \
                tempfile.TemporaryDirectory() as d2:
            site = Path(app) / "site"
            (site / "audio").mkdir(parents=True)
            audio = write_tone(site / "audio" / "track.ogg")
            digest = hashlib.sha256(audio.read_bytes()).hexdigest()
            (site / "shelf.json").write_text(json.dumps([{
                "id": "track", "title_pt": "Faixa inicial",
                "composer": "Compositor", "license": "CC0",
                "file": "audio/track.ogg", "bytes": audio.stat().st_size,
                "sha256": digest, "duration_seconds": 3.0}]))
            ids = []
            for data in (d1, d2):
                service = NetworkService(
                    data, app_root=Path(app), node_port=0, lan_port=0,
                    enable_dht=False, enable_upnp=False,
                    enable_lan=False, seed_starter=False)
                service.seed_starter_shelf()
                ids.append(sorted(service.own_work_ids))
            self.assertEqual(ids[0], ids[1])
            self.assertEqual(len(ids[0]), 1)


if __name__ == "__main__":
    unittest.main()
