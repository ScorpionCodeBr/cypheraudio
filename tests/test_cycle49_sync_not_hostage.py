"""Cycle 49: a sync is not a hostage.

Reproduced on 1.6.40 before the fix, at labelled scale (eight
synthetic peers of 0.25 s and a 0.6 s automatic session): the round
took 2.99 s, attempted all eight peers whatever the clock said, and
a second sync during the automatic downloads answered
``{"running": True}`` -- the same shape the cycle-48 hidden clients
measured in constants as ~75 minutes of dripping relay gossip plus
hours of followed audio inside one lock, the periodic round and the
person's button dead the whole time, and a followed work nobody
reachable held repaid its sources' deadlines every round.

Now gossip ends by a wall budget with fair rotation, followed audio
travels outside the gossip lock under its own, a work with no
verified progress is deferred and said so, and failures wait. A
download the person asked for has none of these walls. Synthetic
peers and one real loopback drip, labelled; no live network.
"""

import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from cypheraudio import network as net
from cypheraudio.network import NetworkError
from tests.test_cycle46_disk_visible import followed, make_service, real_work

ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order


def quiet(service):
    service._lan_query = lambda: None
    service._discover_meeting_points = lambda deadline=None: None
    service._discover_dht = lambda deadline=None: None
    return service


def peers(service, count, start=9100):
    addresses = []
    for index in range(count):
        address = f"http://127.0.0.1:{start + index}"
        service.peers[address] = {
            "address": address, "source": "manual",
            "allow_private": True, "public_key": "",
            "last_sync": index + 1, "last_ok": 0, "failures": 0}
        addresses.append(address)
    return addresses


class GossipWall(unittest.TestCase):
    def test_round_ends_by_the_clock_and_unreached_go_first_next(self):
        with tempfile.TemporaryDirectory() as data:
            service = quiet(make_service(data))
            addresses = peers(service, 8)
            service._auto_download_followed = lambda: 0
            attempted = []

            def slow(record, deadline=None):
                attempted.append(record["address"])
                time.sleep(0.2)
                return 0
            service._sync_peer = slow
            with mock.patch.object(net, "SYNC_WALL_SECONDS", 0.45):
                started = time.monotonic()
                service.sync_now()
                elapsed = time.monotonic() - started
            self.assertLess(len(attempted), 8)
            self.assertLess(elapsed, 1.5)  # wall plus one peer in flight
            unreached = [a for a in addresses if a not in attempted]
            for address in unreached:  # old stamp kept, no failure
                self.assertLess(service.peers[address]["last_sync"], 100)
                self.assertEqual(service.peers[address]["failures"], 0)
            attempted.clear()
            service.sync_now()  # full wall: the unreached lead
            self.assertEqual(attempted[:len(unreached)], unreached)

    def test_a_peer_the_clock_cut_earns_no_failure_and_keeps_its_works(self):
        with tempfile.TemporaryDirectory() as data:
            service = quiet(make_service(data))
            (address,) = peers(service, 1)
            service.peers[address]["failures"] = 2
            service._auto_download_followed = lambda: 0

            def cut(record, deadline=None):
                raise net._SyncBudgetSpent(3)
            service._sync_peer = cut
            result = service.sync_now()
            self.assertEqual(result["new_works"], 3)
            self.assertEqual(result["peers"], 0)  # never finished a sync
            self.assertEqual(service.peers[address]["failures"], 2)
            self.assertGreater(service.peers[address]["last_sync"], 100)

    def test_real_loopback_drip_ends_at_the_wall_not_the_drip(self):
        server = socket.socket()
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(("127.0.0.1", 0))
        server.listen(5)
        port = server.getsockname()[1]

        def serve():
            while True:
                try:
                    conn, _ = server.accept()
                except OSError:
                    return

                def drip(conn=conn):
                    try:
                        conn.recv(4096)
                        # Bytes forever, never a whole answer: silence
                        # would die by the socket timeout, a real
                        # failure; a drip is what the wall must end.
                        conn.sendall(b"HTTP/1.1 200 OK\r\n"
                                     b"Content-Length: 65536\r\n"
                                     b"Connection: close\r\n\r\n{")
                        for _ in range(100):
                            time.sleep(0.1)
                            conn.sendall(b" ")
                    except OSError:
                        pass
                    finally:
                        conn.close()
                threading.Thread(target=drip, daemon=True).start()
        threading.Thread(target=serve, daemon=True).start()
        try:
            with tempfile.TemporaryDirectory() as data:
                service = make_service(data)
                record = {"address": f"http://127.0.0.1:{port}",
                          "source": "manual", "allow_private": True,
                          "public_key": "", "last_sync": 0, "failures": 0}
                started = time.monotonic()
                with self.assertRaises(net._SyncBudgetSpent):
                    service._sync_peer(
                        record, deadline=time.monotonic() + 1.6)
                self.assertLess(time.monotonic() - started, 2.8)
        finally:
            server.close()

    def test_discovery_gets_its_own_capped_wall(self):
        with tempfile.TemporaryDirectory() as data:
            service = quiet(make_service(data))
            service._auto_download_followed = lambda: 0
            seen = {}
            service._discover_meeting_points = \
                lambda deadline=None: seen.update(meeting=deadline)
            service._discover_dht = \
                lambda deadline=None: seen.update(dht=deadline)
            before = time.monotonic()
            with mock.patch.object(net, "SYNC_WALL_SECONDS", 100.0), \
                    mock.patch.object(
                        net, "SYNC_DISCOVERY_WALL_SECONDS", 5.0):
                service.sync_now()
            self.assertEqual(seen["meeting"], seen["dht"])
            self.assertLess(seen["meeting"] - before, 6.0)


class AutomaticOutsideTheLock(unittest.TestCase):
    def test_sync_answers_and_stamps_while_followed_audio_travels(self):
        with tempfile.TemporaryDirectory() as data:
            service = quiet(make_service(data))
            entered, release = threading.Event(), threading.Event()
            calls = []

            def auto():
                calls.append(1)
                if len(calls) == 1:
                    entered.set()
                    release.wait(10)
                return 0
            service._auto_download_followed = auto
            thread = threading.Thread(target=service.sync_now)
            thread.start()
            try:
                self.assertTrue(entered.wait(10))
                self.assertFalse(service.status()["syncing"])
                self.assertTrue(service.last_sync_at)  # stamped already
                second = service.sync_now()
                self.assertNotIn("running", second)
                self.assertTrue(second["enabled"])
            finally:
                release.set()
                thread.join(10)

    def test_one_automatic_session_at_a_time(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            self.assertTrue(service._auto_lock.acquire(blocking=False))
            try:
                started = time.monotonic()
                self.assertEqual(service._auto_download_followed(), 0)
                self.assertLess(time.monotonic() - started, 1.0)
            finally:
                service._auto_lock.release()

    def test_failed_work_waits_and_asking_by_name_outranks_the_wait(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs, _raw = real_work(service, "Longe")
            followed(service, [manifest])
            asks = []

            def nobody(digest, work_id, records):
                asks.append(work_id)
                raise NetworkError("Nenhum aparelho ligado.")
            service._fetch_chunk_anywhere = nobody
            self.assertEqual(service._auto_download_followed(), 0)
            self.assertTrue(asks)
            # The holder comes back, but the automatic path waits its
            # turn instead of repaying dead sources every round.
            service._fetch_chunk_anywhere = \
                lambda digest, wid, records: blobs[digest]
            self.assertEqual(service._auto_download_followed(), 0)
            self.assertFalse(service.work_complete(manifest.work_id))
            service.download_work(manifest.work_id)  # by name: now
            self.assertTrue(service.work_complete(manifest.work_id))

    def test_session_starts_no_new_work_past_its_wall(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            works = [real_work(service, f"Obra {f}", freq=f)
                     for f in (330, 440, 550, 660)]
            followed(service, [m for m, _b, _r in works])
            attempted = []

            def slow(work_id, **kwargs):
                attempted.append(work_id)
                time.sleep(0.2)
                return {"work_id": work_id}
            service.download_work = slow
            with mock.patch.object(net, "AUTO_SESSION_WALL_SECONDS", 0.3):
                service._auto_download_followed()
            self.assertLess(len(attempted), 4)
            self.assertTrue(attempted)


class NoProgressWall(unittest.TestCase):
    def _sources(self, service, count=6, delay=0.12):
        asked = []

        def fetch(digest, work_id, records):
            def ask(key):
                asked.append(key)
                time.sleep(delay)
                raise OSError("synthetic source never answers")
            key, _body, _busy = service._ask_sources(
                work_id, list(range(count)), ask)
            raise NetworkError("Nenhum aparelho ligado.")
        return fetch, asked

    def test_automatic_defers_manual_asks_everyone(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, _blobs, _raw = real_work(service, "Presa")
            fetch, asked = self._sources(service)
            service._fetch_chunk_anywhere = fetch
            with mock.patch.object(net, "AUTO_NO_PROGRESS_SECONDS", 0.2):
                result = service.download_work(manifest.work_id,
                                               _automatic=True)
            self.assertTrue(result["deferred"])
            self.assertNotIn("cancelled", result)
            self.assertLess(len(asked), 6)
            state = service.status()["downloads"][manifest.work_id]
            self.assertTrue(state["deferred"])
            self.assertIsNone(state["error"])
            self.assertNotIn(manifest.work_id, service.downloaded_at)
            asked.clear()
            with mock.patch.object(net, "AUTO_NO_PROGRESS_SECONDS", 0.2):
                with self.assertRaises(NetworkError):
                    service.download_work(manifest.work_id)
            self.assertEqual(len(asked), 6)  # the person waits for all

    def test_slow_verified_blocks_are_never_cut_for_being_slow(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs, _raw = real_work(service, "Devagar")
            self.assertGreater(len(blobs), 4)

            def slow(digest, work_id, records):
                time.sleep(0.08)  # whole work far past one wall
                return blobs[digest]
            service._fetch_chunk_anywhere = slow
            with mock.patch.object(net, "AUTO_NO_PROGRESS_SECONDS", 0.2):
                result = service.download_work(manifest.work_id,
                                               _automatic=True)
            self.assertNotIn("deferred", result)
            self.assertTrue(service.work_complete(manifest.work_id))

    def test_a_busy_sources_pause_never_spends_the_wall(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            work_id = "a" * 64
            service._attempt_sources[work_id] = {
                "proven": [], "slow": set(), "optional": False,
                "automatic": True, "deadline": time.monotonic() + 0.08}
            service._downloads[work_id] = {"source_waiting": False}
            answers = []

            def ask(key):
                answers.append(key)
                if len(answers) == 1:
                    raise net._HttpStatusError(429, "1", b"busy")
                return b"block"
            with mock.patch.multiple(
                    net, SOURCE_BUSY_MIN_WAIT_SECONDS=0.05,
                    SOURCE_BUSY_MAX_WAIT_SECONDS=0.2,
                    SOURCE_BUSY_TOTAL_SECONDS=5.0):
                key, body, busy = service._ask_sources(work_id, [1], ask)
            self.assertEqual(body, b"block")
            self.assertTrue(busy)
            self.assertEqual(len(answers), 2)

    def test_optional_words_never_defer_the_audio(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            work_id = "b" * 64
            service._attempt_sources[work_id] = {
                "proven": [], "slow": set(), "optional": True,
                "automatic": True, "deadline": time.monotonic() - 1}
            key, body, _busy = service._ask_sources(
                work_id, [1], lambda k: b"words", wait=False)
            self.assertIsNone(key)


@unittest.skipUnless(shutil.which("node"), "node not available")
class DeferredWords(unittest.TestCase):
    def test_card_says_deferred_in_both_languages(self):
        self.assertIn("dl.deferred && !w.local", APP)
        self.assertIn("!!dl.deferred", APP)  # the repaint key sees it
        strings = re.search(r"const STR = \{.*?\n\};", APP, re.S).group(0) \
            + "\n" + re.search(r"const NET_STR = \{.*?\n\};", APP,
                               re.S).group(0) \
            + "\nfor (const l of Object.keys(NET_STR))" \
            " Object.assign(STR[l], NET_STR[l]);"
        # cycle 84: rede* words live in net.js (NET_STR), merged in load order
        script = "const SITE_URL='x';\n" + strings + """
const must=(c,m)=>{if(!c){console.error(m);process.exit(1);}};
let s=STR.pt.redeDownloadDeferred(3,9);
must(s.includes("3/9") && s.includes("você") && s.includes("sozinho"), s);
must(!s.includes("cancelado"), s);
s=STR.pt.redeDownloadDeferred(0,0);
must(s.includes("tento de novo") && !s.includes("0/0"), s);
s=STR.en.redeDownloadDeferred(3,9);
must(s.includes("3/9") && s.includes("by myself"), s);
console.log("PASS deferred");
"""
        proc = subprocess.run(["node", "-e", script], capture_output=True,
                              text=True, timeout=60, cwd=ROOT)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("PASS deferred", proc.stdout)


if __name__ == "__main__":
    unittest.main()
