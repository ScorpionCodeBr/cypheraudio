"""Cycle 51 skeptical review, backend holes: each one counted.

Synthetic, labelled; no live network. The off switch dialed for a
whole work's missing words, the automatic round undid pauses and
spent eviction consent, a cancel plus retap reused a sequence, a
sync round's deferred saves swallowed choices already answered, a
refusing disk spun the coordinator, and smaller endings lied.
Spies the service does not control count the dials, and state is
read back from the file.
"""
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path

from cypheraudio import network as net
from cypheraudio.network import NetworkError
from tests.test_cancel_download_20261217 import make_work
from tests.test_cycle51_intent_backend import (
    service_at, stop, wait_for, work_id)


def ask(seq, **over):
    intent = {"state": "wanted", "origin": "person", "asked_at": 100,
              "attempts": 0, "stalls": 0, "seq": seq,
              "next_try_at": None, "last_error_code": None,
              "evict_ok": True}
    intent.update(over)
    return intent


def on_disk(data):
    return json.loads(
        (Path(data) / "network" / "state.json").read_text())


class OffDialsNothing(unittest.TestCase):
    def test_whole_work_missing_words_off_zero_dials(self):
        with tempfile.TemporaryDirectory() as data:
            service = service_at(data)  # network off
            manifest, blobs, _raw = make_work(
                service, "Inteira", transcript=b"WEBVTT\n\nola\n")
            for chunk in manifest.chapters[0].chunk_hashes:
                service.store.put_chunk(chunk, blobs[chunk])
            calls = []
            service._fetch_chunk_anywhere = lambda *a: calls.append(a)
            service._relay_targets_for = lambda *a: calls.append(a)
            service._ask_sources = lambda *a, **k: calls.append(a)
            service.download_async(manifest.work_id)
            wait_for(lambda: manifest.work_id
                     in service.config["pinned"], "local finish")
            self.assertEqual(calls, [], "off means no source, no relay")
            self.assertFalse(service.store.has_chunk(
                manifest.chapters[0].transcript_hash))

    def test_switching_off_between_sources_never_dials_the_next(self):
        with tempfile.TemporaryDirectory() as data:
            for ending in ("switch", "closing"):
                service = service_at(data, enabled=True)
                calls = []

                def ask_source(key, ending=ending):
                    calls.append(key)
                    if ending == "switch":
                        service.config["enabled"] = False
                    else:
                        service._stop.set()  # closing, choice still on
                    raise ValueError("that source failed")

                with self.assertRaises(NetworkError) as caught:
                    service._ask_sources(work_id(1), ["a", "b"],
                                         ask_source)
                self.assertEqual(caught.exception.code,
                                 "download_network_off")
                self.assertEqual(calls, ["a"], ending)


class AutomaticCarriesNoAsk(unittest.TestCase):
    def test_paused_and_no_space_skipped_others_still_travel(self):
        with tempfile.TemporaryDirectory() as data:
            service = service_at(data, enabled=True)
            try:
                service._stop.set()  # coordinator stands still
                service.download_async(work_id(1))
                service.pause_download(work_id(1))
                service.download_async(work_id(2))
                service._download_intents[work_id(2)][
                    "last_error_code"] = "no_space"
                service._stop.clear()
                calls = []
                service.download_work = lambda wid, **kw: (
                    calls.append((wid, kw)), {"work_id": wid})[1]
                service.network_works = lambda: [{
                    "work_id": work_id(n), "trust": "followed",
                    "local": False, "total_size_bytes": 10,
                    "manifest_size_bytes": 10} for n in (1, 2, 3)]
                self.assertEqual(service._auto_session(), 1)
                self.assertEqual(calls, [(work_id(3),
                                          {"_automatic": True})],
                                 "no pause undone, no consent spent")
            finally:
                stop(service)

    def test_automatic_door_itself_refuses_an_asked_work(self):
        with tempfile.TemporaryDirectory() as data:
            service = service_at(data, enabled=True)
            service._download_intents[work_id(1)] = ask(1, state="paused")
            with self.assertRaises(NetworkError):
                service.download_work(work_id(1), _automatic=True)
            self.assertEqual(service._downloading, set())


class SequenceNeverReused(unittest.TestCase):
    def test_cancel_retap_old_ending_writes_nothing(self):
        with tempfile.TemporaryDirectory() as data:
            service = service_at(data)
            service.download_async(work_id(1))
            old = service._download_intents[work_id(1)]["seq"]
            service.cancel_download(work_id(1))
            service.download_async(work_id(1))
            new = service._download_intents[work_id(1)]["seq"]
            self.assertGreater(new, old)
            # The old thread, ending late both ways, touches nothing.
            service.download_work = lambda wid, **kw: {"work_id": wid}
            service._run_download_intent(work_id(1), old, True)
            service._intent_failed(work_id(1), old,
                                   "download_no_space", (0, 0))
            intent = service._download_intents[work_id(1)]
            self.assertEqual((intent["seq"], intent["last_error_code"]),
                             (new, None))
            # Across a closing, with nothing standing, too.
            service.cancel_download(work_id(1))
            again = service_at(data)
            again.download_async(work_id(1))
            self.assertGreater(
                again._download_intents[work_id(1)]["seq"], new)

    def test_old_state_without_the_field_and_huge_sequences(self):
        with tempfile.TemporaryDirectory() as data:
            service = service_at(data)
            service._download_intents[work_id(1)] = ask(7)
            service._save_state(force=True)
            state = on_disk(data)
            del state["intent_next_seq"]  # written by the old version
            (Path(data) / "network" / "state.json").write_text(
                json.dumps(state))
            again = service_at(data)
            again.download_async(work_id(2))
            self.assertEqual(again._download_intents[work_id(2)]["seq"], 8)
        cleaned = net._clean_download_intents(
            {work_id(1): ask(2 ** 53), work_id(2): ask(5)}, now=200)
        self.assertEqual((cleaned[work_id(2)]["seq"],
                          cleaned[work_id(1)]["seq"]), (1, 2),
                         "renumbered in queue order, nobody dropped")


class ChoicesSurviveASyncRound(unittest.TestCase):
    def test_cancel_and_ask_inside_deferred_saves_are_on_disk(self):
        with tempfile.TemporaryDirectory() as data:
            service = service_at(data)
            service.download_async(work_id(1))
            with service._ingest_budget():
                service.cancel_download(work_id(1))
                self.assertEqual(on_disk(data)["download_intent"], {},
                                 "the 200 was not a promise in memory")
                service.download_async(work_id(2))
                self.assertIn(work_id(2),
                              on_disk(data)["download_intent"])
                service.pause_download(work_id(2))
                self.assertEqual(on_disk(data)["download_intent"]
                                 [work_id(2)]["state"], "paused")

    def test_stop_flushes_what_a_round_was_deferring(self):
        with tempfile.TemporaryDirectory() as data:
            service = service_at(data)
            service._defer_saves = 1
            service.first_seen[work_id(1)] = 123
            service._save_state()
            service.stop()
            self.assertEqual(on_disk(data)["first_seen"],
                             {work_id(1): 123})


class RefusingDiskNeverSpins(unittest.TestCase):
    def test_save_always_raising_attempts_stay_bounded(self):
        with tempfile.TemporaryDirectory() as data:
            service = service_at(data, enabled=True)
            try:
                service._stop.set()
                service.download_async(work_id(1))
                calls = []

                def refuse(**_kw):
                    raise OSError("disk full")

                def drop(wid, **_kw):
                    calls.append(wid)
                    raise NetworkError("ninguem serve agora")

                service._save_state = refuse
                service.download_work = drop
                service._stop.clear()
                service._kick_download_intents()
                wait_for(lambda: calls, "one attempt")
                time.sleep(0.4)
                self.assertEqual(len(calls), 1, "no hot loop of threads")
                intent = service._download_intents[work_id(1)]
                self.assertEqual(intent["attempts"], 1)
                self.assertGreater(intent["next_try_at"], net._now())
            finally:
                stop(service)

    def test_oserror_leaves_without_rekick_and_a_later_kick_works(self):
        with tempfile.TemporaryDirectory() as data:
            service = service_at(data, enabled=True)
            try:
                service._stop.set()
                service.download_async(work_id(1))
                calls = []

                def broken(wid):
                    calls.append(wid)
                    raise OSError("disk gone")

                service._held_progress = broken
                service._stop.clear()
                service._kick_download_intents()
                wait_for(lambda: calls and not service._intent_worker,
                         "coordinator left")
                time.sleep(0.2)
                self.assertEqual(len(calls), 1)
                del service._held_progress  # the disk came back
                service.download_work = lambda wid, **kw: {"work_id": wid}
                service._kick_download_intents()
                wait_for(lambda: not service._download_intents,
                         "a legitimate later wake still carries it")
            finally:
                stop(service)


class SignalsAndEndings(unittest.TestCase):
    def test_remove_and_curator_block_signal_the_download(self):
        with tempfile.TemporaryDirectory() as data:
            service = service_at(data, enabled=True)
            signal = service._download_cancel[work_id(1)] = \
                threading.Event()
            service.remove_work(work_id(1))
            self.assertTrue(signal.is_set())
            key = work_id(9)
            service.catalogs[key] = {"entries": [
                {"work_id": work_id(2)}]}
            signal = service._download_cancel[work_id(2)] = \
                threading.Event()
            service.set_curator_trust(key, "bloquear")
            self.assertTrue(signal.is_set())

    def test_cancel_during_materialize_never_pins(self):
        with tempfile.TemporaryDirectory() as data:
            service = service_at(data, enabled=True)
            manifest, blobs, _raw = make_work(service, "Tardia")
            for chunk in manifest.chapters[0].chunk_hashes:
                service.store.put_chunk(chunk, blobs[chunk])
            real = service.materialize

            def build(*args, **kwargs):
                paths = real(*args, **kwargs)
                service._download_cancel[manifest.work_id].set()
                return paths

            service.materialize = build
            result = service.download_work(manifest.work_id)
            self.assertTrue(result["cancelled"])
            self.assertNotIn(manifest.work_id, service.config["pinned"])
            self.assertNotIn(manifest.work_id, service.downloaded_at)

    def test_consent_returned_when_the_attempt_never_ran(self):
        with tempfile.TemporaryDirectory() as data:
            service = service_at(data, enabled=True)
            for number, code in ((1, "download_busy"),
                                 (2, "download_network_off")):
                service._download_intents[work_id(number)] = ask(
                    number, evict_ok=False)

                def refuse(wid, code=code, **_kw):
                    raise NetworkError("porta", code=code)

                service.download_work = refuse
                service._run_download_intent(work_id(number), number,
                                             True)
                self.assertTrue(service._download_intents[
                    work_id(number)]["evict_ok"], code)

    def test_stopped_reason_outranks_switch_and_holds_no_place(self):
        with tempfile.TemporaryDirectory() as data:
            service = service_at(data)  # off
            service._download_intents = {
                work_id(1): ask(1, last_error_code="no_space"),
                work_id(2): ask(2),
                work_id(3): ask(3, last_error_code="network",
                                next_try_at=net._now() + 3600)}
            view = service._download_intents_view()
            self.assertEqual(view[work_id(1)]["waiting_reason"],
                             "no_space")
            self.assertIsNone(view[work_id(1)]["queue_position"])
            self.assertEqual(view[work_id(2)]["queue_position"], 1)
            self.assertEqual(view[work_id(2)]["waiting_reason"],
                             "network_off")
            self.assertIsNone(view[work_id(3)]["queue_position"])

    def test_full_queue_message_never_says_pause(self):
        with tempfile.TemporaryDirectory() as data:
            service = service_at(data)
            service._download_intents = {
                work_id(n): ask(n + 1) for n in range(200)}
            with self.assertRaises(NetworkError) as caught:
                service.download_async(work_id(500))
            self.assertIn("Cancele alguma", str(caught.exception))
            self.assertNotIn("pause", str(caught.exception))


if __name__ == "__main__":
    unittest.main()


def test_finished_attempt_keeps_retry_reason_before_flag_clears():
    # Suite flake under load, real race: next_try_at was set, the
    # active flag had not cleared yet, and the card lost its reason.
    import time as _time
    from cypheraudio.network import NetworkService
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as tmp:
        svc = NetworkService(Path(tmp), node_port=0, lan_port=0,
                             enable_lan=False, enable_dht=False,
                             enable_upnp=False)
        svc.config["enabled"] = True
        wid = "a" * 64
        svc._download_intents[wid] = {
            "state": "wanted", "origin": "person", "asked_at": _time.time(),
            "seq": 1, "attempts": 1, "stalls": 1,
            "next_try_at": _time.time() + 30,
            "last_error_code": "network", "evict_ok": False}
        svc._intent_active = wid
        view = svc._download_intents_view()
        assert view[wid]["waiting_reason"] == "retry"
