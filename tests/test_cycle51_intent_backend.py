"""A remembered ask: queue, pause, and a drop that retries itself.

Cycle 51, from the cycle 50 hidden clients (synthetic, labelled;
no live network): closing the app erased a manual download's
intention (H1), one transient drop ended it for good (H3), six
taps opened six threads that killed each other on a weak
connection (H5), direct peers were frozen at the first attempt
(M2), and there was no pause (M5). The ask is now persisted
before any thread starts, one manual download runs at a time in
tap order, and a drop schedules its own next try.

Counts below come from instrumented fetchers and download doors
the service does not control, and persisted state is read back
from the file or through a fresh service -- never only from the
memory being tested. A fake clock drives the retry waits, so no
test sleeps out a real backoff.
"""
import hashlib
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path

from cypheraudio import network as net
from cypheraudio.network import NetworkError
from tests.test_cancel_download_20261217 import Fetcher, api_call, make_work
from tests.test_network import make_service


def work_id(number):
    return hashlib.sha256(f"obra-{number}".encode()).hexdigest()


def service_at(data, enabled=False):
    service = make_service(data)
    service.config["enabled"] = enabled
    return service


def stop(service):
    service._stop.set()
    service._intent_wake.set()


def wait_for(predicate, what="condition", seconds=10):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.005)
    raise AssertionError(f"timed out waiting for {what}")


class FakeClock:
    def __init__(self, moment=1_800_000_000):
        self.moment = moment

    def __enter__(self):
        self.real = net._now
        net._now = lambda: self.moment
        return self

    def __exit__(self, *args):
        net._now = self.real


class RememberedAcrossClosing(unittest.TestCase):
    def test_off_dials_nothing_and_reopening_shows_the_same_ask(self):
        with tempfile.TemporaryDirectory() as data:
            service = service_at(data)
            calls = []
            service.download_work = lambda wid, **kw: calls.append(wid)
            service.download_async(work_id(1), origin="listen")
            service.download_async(work_id(2))
            self.assertEqual(calls, [], "network off dials nothing")
            view = service.status()["download_intents"]
            self.assertEqual(view[work_id(1)]["waiting_reason"],
                             "network_off")
            self.assertEqual(view[work_id(1)]["origin"], "listen")
            self.assertEqual(view[work_id(2)]["queue_position"], 2)
            on_disk = json.loads(
                (Path(data) / "network" / "state.json").read_text())
            self.assertEqual(set(on_disk["download_intent"]),
                             {work_id(1), work_id(2)})
            stop(service)
            again = service_at(data)  # the app, reopened
            try:
                self.assertEqual(
                    again.status()["download_intents"], view,
                    "closing and reopening shows the same asks")
                # Switching on is the consent: the queue carries
                # both, in order, without another tap.
                done = []
                again.download_work = lambda wid, **kw: (
                    done.append(wid), {"work_id": wid})[1]
                again.config["enabled"] = True
                again._kick_download_intents()
                wait_for(lambda: not again._download_intents
                         and not again._intent_worker,
                         "both asks carried")
                self.assertEqual(done, [work_id(1), work_id(2)])
            finally:
                stop(again)

    def test_old_partial_without_an_ask_never_becomes_one(self):
        with tempfile.TemporaryDirectory() as data:
            service = service_at(data, enabled=True)
            manifest, blobs, _raw = make_work(service, "Antiga")
            first = manifest.chapters[0].chunk_hashes[0]
            service.store.put_chunk(first, blobs[first])
            stop(service)
            again = service_at(data, enabled=True)
            try:
                calls = []
                again.download_work = \
                    lambda wid, **kw: calls.append(wid)
                again._kick_download_intents()
                time.sleep(0.05)
                self.assertEqual(again.status()["download_intents"], {})
                self.assertEqual(calls, [],
                                 "consent is never inferred from bytes")
            finally:
                stop(again)


class OneAtATime(unittest.TestCase):
    def test_six_taps_one_active_five_in_tap_order(self):
        with tempfile.TemporaryDirectory() as data:
            service = service_at(data, enabled=True)
            gate, entered = threading.Event(), threading.Event()
            calls, live, peak = [], [0], [0]
            lock = threading.Lock()

            def fake(wid, **kw):
                with lock:
                    calls.append(wid)
                    live[0] += 1
                    peak[0] = max(peak[0], live[0])
                if wid == work_id(0):
                    entered.set()
                    gate.wait(timeout=10)
                with lock:
                    live[0] -= 1
                return {"work_id": wid}

            service.download_work = fake
            try:
                for number in range(6):
                    service.download_async(work_id(number))
                self.assertTrue(entered.wait(10))
                view = service.status()["download_intents"]
                self.assertTrue(view[work_id(0)]["active"])
                self.assertIsNone(view[work_id(0)]["queue_position"])
                self.assertIsNone(view[work_id(0)]["waiting_reason"])
                for number in range(1, 6):
                    row = view[work_id(number)]
                    self.assertFalse(row["active"])
                    self.assertEqual(row["queue_position"], number)
                    self.assertEqual(row["waiting_reason"], "queue")
                self.assertEqual(calls, [work_id(0)],
                                 "five taps opened no second thread")
                gate.set()
                wait_for(lambda: not service._download_intents
                         and not service._intent_worker,
                         "queue drained")
                self.assertEqual(calls,
                                 [work_id(n) for n in range(6)])
                self.assertEqual(peak[0], 1, "never two manual at once")
            finally:
                gate.set()
                stop(service)

    def test_automatic_starts_nothing_behind_the_persons_queue(self):
        with tempfile.TemporaryDirectory() as data:
            service = service_at(data, enabled=True)
            service._stop.set()  # the coordinator stands still
            service.download_async(work_id(1))
            calls = []
            service.download_work = lambda wid, **kw: (
                calls.append((wid, kw)), {"work_id": wid})[1]
            service.network_works = lambda: [{
                "work_id": work_id(2), "trust": "followed",
                "local": False, "total_size_bytes": 10,
                "manifest_size_bytes": 10}]
            self.assertEqual(service._auto_session(), 0)
            self.assertEqual(calls, [])
            service.cancel_download(work_id(1))
            service._stop.clear()
            self.assertEqual(service._auto_session(), 1)
            self.assertEqual(calls[0][1], {"_automatic": True})
            self.assertEqual(service._download_intents, {},
                             "the automatic path writes no intent")
            stop(service)


class CancelAndPause(unittest.TestCase):
    def test_cancel_wins_the_race_against_a_failing_attempt(self):
        with tempfile.TemporaryDirectory() as data:
            service = service_at(data, enabled=True)
            gate, entered = threading.Event(), threading.Event()

            def fake(wid, **kw):
                entered.set()
                gate.wait(timeout=10)
                raise NetworkError("a conexão caiu")

            service.download_work = fake
            try:
                service.download_async(work_id(1))
                service.download_async(work_id(2))
                self.assertTrue(entered.wait(10))
                # Queued and running alike; the running attempt
                # then fails, which is exactly the ending that
                # used to be able to write the ask back.
                self.assertTrue(service.cancel_download(
                    work_id(2))["intent_removed"])
                self.assertTrue(service.cancel_download(
                    work_id(1))["intent_removed"])
                gate.set()
                wait_for(lambda: not service._intent_worker,
                         "coordinator gone")
                self.assertEqual(service._download_intents, {})
                on_disk = json.loads((Path(data) / "network"
                                      / "state.json").read_text())
                self.assertEqual(on_disk["download_intent"], {},
                                 "cancel never resurrects, on disk too")
                self.assertIn(work_id(1),
                              service._auto_download_declined)
            finally:
                gate.set()
                stop(service)

    def test_pause_mid_download_keeps_blocks_and_declines_nothing(self):
        with tempfile.TemporaryDirectory() as data:
            service = service_at(data, enabled=True)
            manifest, blobs, _raw = make_work(service, "Pausada")
            wanted = manifest.chapters[0].chunk_hashes

            def tap_pause(chunk_hash, wid, count):
                if count == 3:
                    service.pause_download(wid)

            service._fetch_chunk_anywhere = Fetcher(blobs,
                                                    hook=tap_pause)
            try:
                service.download_async(manifest.work_id)
                wait_for(lambda: not service._intent_worker,
                         "paused attempt ended")
                row = service.status()["download_intents"][
                    manifest.work_id]
                self.assertEqual(row["state"], "paused")
                self.assertEqual(row["waiting_reason"], "paused")
                self.assertIsNone(row["queue_position"])
                self.assertNotIn(manifest.work_id,
                                 service._auto_download_declined)
                held = [c for c in wanted if service.store.has_chunk(c)]
                self.assertEqual(len(held), 2,
                                 "verified blocks stay, none written "
                                 "after the pause")
                self.assertFalse(service._downloads[
                    manifest.work_id]["cancelled"])
                # Continue is the same door as the first tap.
                service._fetch_chunk_anywhere = Fetcher(blobs)
                service.download_async(manifest.work_id)
                wait_for(lambda: not service._download_intents
                         and not service._intent_worker,
                         "resumed whole")
                self.assertTrue(service.work_complete(manifest.work_id))
            finally:
                stop(service)

    def test_pause_endpoint_same_gate_and_shape_as_cancel(self):
        with tempfile.TemporaryDirectory() as data:
            service = service_at(data)
            service.download_async(work_id(1))
            code, payload = api_call(
                service, "/api/rede/pausar-download",
                {"work_id": work_id(1)})
            self.assertEqual(code, 200)
            self.assertTrue(payload["result"]["paused"])
            self.assertEqual(payload["status"]["download_intents"][
                work_id(1)]["state"], "paused")
            code, payload = api_call(
                service, "/api/rede/pausar-download",
                {"work_id": "xyz"})
            self.assertNotEqual(code, 200)
            # Downloading with the network off remembers the ask,
            # and the listening door names itself.
            code, payload = api_call(
                service, "/api/rede/baixar",
                {"work_id": work_id(2), "origin": "listen"})
            self.assertEqual(code, 200)
            row = payload["status"]["download_intents"][work_id(2)]
            self.assertEqual((row["origin"], row["waiting_reason"]),
                             ("listen", "network_off"))
            stop(service)

    def test_remove_and_block_end_the_ask(self):
        with tempfile.TemporaryDirectory() as data:
            service = service_at(data)
            service.download_async(work_id(1))
            service.download_async(work_id(2))
            service.remove_work(work_id(1))
            service.block_work(work_id(2))
            self.assertEqual(service._download_intents, {})
            stop(service)


class TransientDrops(unittest.TestCase):
    def test_drop_schedules_retries_and_rereads_direct_peers(self):
        with tempfile.TemporaryDirectory() as data, \
                FakeClock() as clock:
            service = service_at(data, enabled=True)
            manifest, blobs, _raw = make_work(service, "Piscou")
            peer_lists = [[], [{"address": "http://novo.example",
                                 "allow_private": False}]]
            service._peer_addresses_for = \
                lambda wid: peer_lists.pop(0) if peer_lists else []
            seen, dropped = [], [False]

            def fetch(chunk_hash, wid, records):
                seen.append(list(records))
                if not dropped[0]:
                    dropped[0] = True
                    raise NetworkError("nenhum aparelho respondeu")
                return blobs[chunk_hash]

            service._fetch_chunk_anywhere = fetch
            try:
                started = clock.moment
                service.download_async(manifest.work_id)
                wait_for(lambda: service._download_intents.get(
                    manifest.work_id, {}).get("next_try_at"),
                    "retry scheduled")
                row = service.status()["download_intents"][
                    manifest.work_id]
                self.assertEqual(row["attempts"], 1)
                self.assertEqual(row["next_try_at"], started + 30)
                self.assertEqual(row["waiting_reason"], "retry")
                self.assertEqual(row["last_error_code"], "network")
                clock.moment = started + 29
                service._kick_download_intents()
                time.sleep(0.05)
                self.assertEqual(len(seen), 1, "not due, not dialed")
                clock.moment = started + 30
                service._kick_download_intents()
                wait_for(lambda: not service._download_intents
                         and not service._intent_worker,
                         "retry carried it whole")
                self.assertTrue(service.work_complete(manifest.work_id))
                self.assertEqual(seen[0], [])
                self.assertEqual(
                    seen[1][0]["address"], "http://novo.example",
                    "whoever switched on during the wait is asked")
            finally:
                stop(service)

    def test_backoff_grows_progress_resets_and_space_stops(self):
        with tempfile.TemporaryDirectory() as data, \
                FakeClock() as clock:
            service = service_at(data, enabled=True)
            manifest, blobs, _raw = make_work(service, "Devagar")
            first = manifest.chapters[0].chunk_hashes[0]
            endings = ["drop", "drop", "progress", "space", "whole"]
            evictions = []

            def fake(wid, **kw):
                evictions.append(kw.get("_allow_eviction"))
                ending = endings.pop(0)
                if ending == "progress":
                    service.store.put_chunk(first, blobs[first])
                if ending == "space":
                    raise NetworkError("não cabe",
                                       code="download_no_space")
                if ending != "whole":
                    raise NetworkError("caiu")
                return {"work_id": wid}

            service.download_work = fake

            def row():
                return service.status()["download_intents"][
                    manifest.work_id]

            def attempt_due(moment, attempts):
                clock.moment = moment
                service._kick_download_intents()
                wait_for(lambda: service._download_intents.get(
                    manifest.work_id, {}).get("attempts") == attempts
                    and service._intent_active is None,
                    f"attempt {attempts}")

            try:
                started = clock.moment
                service.download_async(manifest.work_id)
                attempt_due(started, 1)
                self.assertEqual(row()["next_try_at"], started + 30)
                attempt_due(started + 30, 2)
                self.assertEqual(row()["next_try_at"],
                                 started + 30 + 120)
                attempt_due(started + 150, 3)
                self.assertEqual(row()["next_try_at"],
                                 started + 150 + 30,
                                 "a verified block restarts the wait")
                attempt_due(started + 180, 4)
                self.assertEqual(row()["waiting_reason"], "no_space")
                self.assertIsNone(row()["next_try_at"])
                clock.moment += 7 * 24 * 3600
                service._kick_download_intents()
                time.sleep(0.05)
                self.assertEqual(row()["attempts"], 4,
                                 "no space is stopped, never a loop")
                self.assertEqual(evictions, [True, False, False, False],
                                 "only the tapped attempt may evict")
                service.download_async(manifest.work_id)  # a new tap
                wait_for(lambda: not service._download_intents
                         and not service._intent_worker,
                         "tapped again, carried")
                self.assertEqual(evictions[-1], True)
            finally:
                stop(service)

    def test_retry_without_consent_evicts_nothing(self):
        with tempfile.TemporaryDirectory() as data:
            service = service_at(data, enabled=True)
            manifest, _blobs, _raw = make_work(service, "Sem lugar")
            service._plan_unpinned = lambda needed, keep="": (
                [work_id(9)], True, needed)
            removed = []
            service.remove_work = lambda wid, **kw: removed.append(wid)
            with self.assertRaises(NetworkError) as caught:
                service.download_work(manifest.work_id,
                                      _allow_eviction=False)
            self.assertEqual(caught.exception.code, "download_no_space")
            self.assertEqual(removed, [])
            stop(service)


class HostileState(unittest.TestCase):
    def test_ghosts_dropped_clocks_clamped_cap_keeps_wanted(self):
        now = 1_800_000_000
        good = {"state": "wanted", "origin": "person",
                "asked_at": now, "attempts": 1, "stalls": 1, "seq": 1,
                "next_try_at": now + 30, "last_error_code": "network",
                "evict_ok": False}
        hostile = {work_id(0): dict(good, asked_at=now + 10 ** 9,
                                    next_try_at=now + 10 ** 9,
                                    last_error_code="<script>",
                                    extra="dropped"),
                   "not-a-hash": good,
                   work_id(1): dict(good, state="running"),
                   work_id(2): dict(good, origin="curator"),
                   work_id(3): dict(good, attempts=True),
                   work_id(4): dict(good, asked_at="ontem"),
                   work_id(5): dict(good, next_try_at=1.5),
                   work_id(6): "wanted",
                   work_id(7): dict(good, stalls=10 ** 9)}
        cleaned = net._clean_download_intents(hostile, now=now)
        self.assertEqual(set(cleaned), {work_id(0)})
        self.assertEqual(cleaned[work_id(0)]["asked_at"], now)
        self.assertEqual(cleaned[work_id(0)]["next_try_at"],
                         now + 6 * 3600)
        self.assertIsNone(cleaned[work_id(0)]["last_error_code"])
        self.assertNotIn("extra", cleaned[work_id(0)])
        self.assertEqual(net._clean_download_intents([good], now=now),
                         {})
        # Ten thousand entries: only a bounded thousand are even
        # looked at, and the cap leaves paused asks first.
        many = {}
        for number in range(10_000):
            many[work_id(number)] = dict(
                good, seq=number, asked_at=now - 10_000 + number,
                state="paused" if number % 2 else "wanted")
        cleaned = net._clean_download_intents(many, now=now)
        self.assertEqual(len(cleaned), 200)
        self.assertTrue(all(i["state"] == "wanted"
                            for i in cleaned.values()))

    def test_two_hundred_cap_paused_oldest_out_then_plain_refusal(self):
        with tempfile.TemporaryDirectory() as data:
            service = service_at(data)  # off: asks only accumulate
            for number in range(200):
                service.download_async(work_id(number))
            with self.assertRaises(NetworkError) as caught:
                service.download_async(work_id(200))
            self.assertEqual(caught.exception.code,
                             "download_queue_full")
            service.pause_download(work_id(0))
            service.pause_download(work_id(1))
            service.download_async(work_id(200))
            self.assertEqual(len(service._download_intents), 200)
            self.assertNotIn(work_id(0), service._download_intents,
                             "the oldest paused ask left")
            self.assertIn(work_id(1), service._download_intents)
            self.assertIn(work_id(200), service._download_intents)
            stop(service)


if __name__ == "__main__":
    unittest.main()
