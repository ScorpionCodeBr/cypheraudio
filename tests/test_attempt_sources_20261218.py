"""One download attempt remembers which sources actually served it.

Reproduced before the fix, counting real requests the real
``download_work`` made to labelled stubs (a hung source stands for
a 15-second peer timeout, a relay for 35):

* a fast transcript 404 demoted the peer that had just served the
  verified audio, so the next audio chunk paid a hung peer first;
* when only a relay served, every chunk repaid every hung direct
  peer before reaching the relay (3 chunks, 3 requests each);
* transcripts nobody served, in a three-chapter work, asked each
  hung peer and the hung relay 6 times -- once per chapter and
  once per chapter again in the closing sweep.

The rule now: an attempt remembers sources that served
hash-verified bytes (most recent first, relays included) and
sources whose failure was slow.  Required audio tries proven,
then fresh, then slow -- a slow source may be the only one.
Optional words skip slow sources.  A fast failure cools nobody:
a live peer missing one chunk may hold the next.  The closing
sweep forgets slowness once, so a peer that came online during a
long download still counts, and each hung source is repaid at
most once there.  Memory lives per attempt and dies with it.
"""

import hashlib
import io
import math
import struct
import tempfile
import threading
import time
import unittest
import wave
from contextlib import contextmanager
from unittest import mock

from cypheraudio import network as net
from cypheraudio.manifest import Chapter, WorkManifest
from cypheraudio.network import NetworkError, NetworkService

# The slow threshold is patched to 0.15 s in these tests; a hung
# stub sleeps three times that, a fast stub answers at once, so
# a loaded machine has room on both sides.
HANG = 0.45


def make_service(data_dir):
    service = NetworkService(
        data_dir, node_port=0, lan_port=0, sync_interval=3600,
        enable_dht=False, enable_upnp=False, enable_lan=False,
        seed_starter=False)
    service.config["enabled"] = True
    return service


def wav(freq):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(b"".join(
            struct.pack("<h", int(8000 * math.sin(i * freq / 8000)))
            for i in range(8000)))
    return buf.getvalue()


def vtt(word):
    return (f"WEBVTT\n\n00:00:01.000 --> 00:00:02.000\n{word}\n"
            .encode("utf-8"))


def make_work(service, title, chapters, words):
    """One chunk per chapter, so request counts read plainly."""
    built, blobs, labels = [], {}, {}
    for index, (freq, text) in enumerate(zip(chapters, words)):
        raw = wav(freq)
        digest = hashlib.sha256(raw).hexdigest()
        blobs[digest] = raw
        labels[digest] = f"audio{index + 1}"
        text_hash = None
        if text is not None:
            text_hash = hashlib.sha256(text).hexdigest()
            blobs[text_hash] = text
            labels[text_hash] = f"words{index + 1}"
        built.append(Chapter(
            id=f"c{index + 1}", title=f"Capítulo {index + 1}",
            start_seconds=index * 60.0, duration_seconds=60.0,
            chunk_hashes=[digest], size_bytes=len(raw),
            language="pt-BR", transcript_hash=text_hash))
    manifest = WorkManifest(
        title=title, author="Autora", language="pt-BR",
        license="CC0", chapters=built, created_at="")
    service.store.put_manifest(manifest.work_id, manifest.to_dict())
    service.own_work_ids.add(manifest.work_id)
    return manifest, blobs, labels


def audio(manifest, index):
    return manifest.chapters[index].chunk_hashes[0]


def words_of(manifest, index):
    return manifest.chapters[index].transcript_hash


class World:
    """Labelled stub sources under the real download code.

    Only the wire is stubbed -- ``fetch_chunk`` for direct peers,
    ``_http_get`` for relays -- and every request is recorded as
    (source, chunk hash), in order.  Counts asserted below are
    observed requests, never a replicated formula.
    """

    def __init__(self, blobs, labels=None):
        self.blobs = blobs
        self.labels = labels or {}
        self.handlers = {}
        self.calls = []
        self._lock = threading.Lock()

    def add(self, name, handler):
        self.handlers[name] = handler
        return self

    def _ask(self, name, chunk_hash):
        with self._lock:
            self.calls.append((name, chunk_hash))
        return self.handlers[name](self, chunk_hash)

    def fetch_chunk(self, address, chunk_hash, timeout=None):
        name = address.removeprefix("http://").removesuffix(".test")
        body = self._ask(name, chunk_hash)
        # The real fetch_chunk never returns unverified bytes.
        if hashlib.sha256(body).hexdigest() != chunk_hash:
            raise ValueError("chunk does not hash to its name")
        return body

    def http_get(self, relay, path, cap=None, timeout=None, stop=None):
        parts = path.strip("/").split("/")
        assert parts[:2] == ["relay", "fetch"], path
        return self._ask(parts[2], parts[4])

    def sources_for(self, chunk_hash):
        return [name for name, chunk in self.calls
                if chunk == chunk_hash]

    def chunks_for(self, name):
        return [chunk for source, chunk in self.calls if source == name]

    def count(self, name):
        return len(self.chunks_for(name))

    def described(self):
        return [(name, self.labels.get(chunk, chunk[:8]))
                for name, chunk in self.calls]


def hung(world, chunk_hash):
    time.sleep(HANG)
    raise OSError("the request hung until its timeout")


def serving(only=None, never=()):
    only = None if only is None else set(only)
    never = set(never)

    def handler(world, chunk_hash):
        if chunk_hash in never or \
                (only is not None and chunk_hash not in only):
            raise OSError("404: not held here")
        return world.blobs[chunk_hash]

    return handler


@contextmanager
def wired(service, world, peers, relays=()):
    """Peers as a list, or {work_id: list}; relays stay mutable,
    so a test can let one appear mid-download."""
    def addresses(work_id):
        names = peers[work_id] if isinstance(peers, dict) else peers
        return [{"address": f"http://{name}.test"} for name in names]

    service._peer_addresses_for = addresses
    service._relay_targets_for = lambda work_id: [
        ("http://relay.test", name) for name in relays]
    with mock.patch.object(net, "fetch_chunk", world.fetch_chunk), \
            mock.patch.object(net, "_http_get", world.http_get), \
            mock.patch.object(net, "address_allowed",
                              lambda *args, **kwargs: True), \
            mock.patch.object(net, "SLOW_SOURCE_SECONDS", 0.15,
                              create=True):
        yield


# -- the three reproduced scenarios, shared by the tests below ----

def demoted_scenario(data):
    """Good audio peer, a words-only peer, one hung peer."""
    service = make_service(data)
    manifest, blobs, labels = make_work(
        service, "Rebaixada", [440, 550], [vtt("uma"), vtt("outra")])
    world = World(blobs, labels)
    world.add("good", serving(only=[audio(manifest, 0),
                                    audio(manifest, 1)]))
    world.add("wordy", serving(only=[words_of(manifest, 0),
                                     words_of(manifest, 1)]))
    world.add("hung", hung)
    with wired(service, world, ["good", "wordy", "hung"]):
        result = service.download_work(manifest.work_id)
    return service, world, manifest, result


def relay_only_scenario(data):
    """Two hung direct peers; only the relay serves anything."""
    service = make_service(data)
    manifest, blobs, labels = make_work(
        service, "Só relay", [440, 550, 660], [None, None, None])
    world = World(blobs, labels)
    world.add("hung1", hung).add("hung2", hung)
    world.add("relay", serving())
    with wired(service, world, ["hung1", "hung2"], ["relay"]):
        result = service.download_work(manifest.work_id)
    return service, world, manifest, result


def absent_words_scenario(data):
    """Audio at one peer, words nowhere, hung peers and relay."""
    service = make_service(data)
    manifest, blobs, labels = make_work(
        service, "Sem palavras", [440, 550, 660],
        [vtt("a"), vtt("b"), vtt("c")])
    world = World(blobs, labels)
    world.add("main", serving(
        only=[audio(manifest, i) for i in range(3)]))
    world.add("hung1", hung).add("hung2", hung)
    world.add("hung-relay", hung)
    with wired(service, world, ["main", "hung1", "hung2"],
               ["hung-relay"]):
        result = service.download_work(manifest.work_id)
    return service, world, manifest, result


class AttemptSourcesTest(unittest.TestCase):
    def test_transcript_404_never_demotes_the_proven_audio_peer(self):
        with tempfile.TemporaryDirectory() as data:
            service, world, manifest, _ = demoted_scenario(data)
            # Wordy proved itself most recently, so it is asked
            # first and answers fast; the proven audio peer is
            # next.  The hung peer is never paid at all.
            self.assertEqual(
                world.sources_for(audio(manifest, 1)),
                ["wordy", "good"], world.described())
            self.assertEqual(world.count("hung"), 0, world.described())
            self.assertIsNotNone(
                service.transcript_bytes(manifest.work_id, 1))

    def test_a_proven_relay_is_asked_first_not_after_every_timeout(self):
        with tempfile.TemporaryDirectory() as data:
            _service, world, manifest, _ = relay_only_scenario(data)
            self.assertEqual(world.sources_for(audio(manifest, 0)),
                             ["hung1", "hung2", "relay"])
            for index in (1, 2):
                self.assertEqual(
                    world.sources_for(audio(manifest, index)),
                    ["relay"], world.described())
            self.assertEqual(world.count("hung1"), 1)
            self.assertEqual(world.count("hung2"), 1)
            self.assertEqual(world.count("relay"), 3)

    def test_absent_words_pay_each_hung_source_twice_not_six_times(self):
        with tempfile.TemporaryDirectory() as data:
            service, world, manifest, _ = absent_words_scenario(data)
            # Once when the first chapter's words are sought, once
            # more in the closing sweep -- never per chapter.
            for name in ("hung1", "hung2", "hung-relay"):
                self.assertEqual(world.count(name), 2,
                                 (name, world.described()))
            # The audio still arrived whole; the words honestly
            # did not, and the live peer was still asked for them.
            for index in range(3):
                self.assertIsNotNone(
                    service.chapter_file(manifest.work_id, index))
                self.assertIsNone(
                    service.transcript_bytes(manifest.work_id, index))
                self.assertIn("main",
                              world.sources_for(words_of(manifest,
                                                         index)))

    def test_a_slow_source_is_still_the_last_resort_for_audio(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs, labels = make_work(
                service, "Último recurso", [440, 550],
                [vtt("uma"), None])
            world = World(blobs, labels)
            world.add("main", serving(only=[audio(manifest, 0)]))

            def backup(world, chunk_hash):
                if chunk_hash == words_of(manifest, 0):
                    return hung(world, chunk_hash)
                if chunk_hash == audio(manifest, 1):
                    return world.blobs[chunk_hash]
                raise OSError("404")

            world.add("backup", backup)
            world.add("fresh", serving(only=[]))
            with wired(service, world, ["main", "backup", "fresh"]):
                result = service.download_work(manifest.work_id)
            self.assertEqual(result["title"], "Último recurso")
            # Proven, then fresh, then the slow source -- required
            # audio never skips the only holder for being slow.
            self.assertEqual(world.sources_for(audio(manifest, 1)),
                             ["main", "fresh", "backup"],
                             world.described())

    def test_a_peer_that_returns_by_the_close_delivers_the_words(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs, labels = make_work(
                service, "Voltou", [440, 550], [vtt("a"), vtt("b")])
            world = World(blobs, labels)
            online = threading.Event()

            def main(world, chunk_hash):
                if chunk_hash == audio(manifest, 1):
                    online.set()  # the other peer switches on now
                if chunk_hash in (audio(manifest, 0),
                                  audio(manifest, 1)):
                    return world.blobs[chunk_hash]
                raise OSError("404")

            def late(world, chunk_hash):
                if not online.is_set():
                    return hung(world, chunk_hash)
                if chunk_hash in (words_of(manifest, 0),
                                  words_of(manifest, 1)):
                    return world.blobs[chunk_hash]
                raise OSError("404")

            world.add("main", main).add("late", late)
            with wired(service, world, ["main", "late"]):
                service.download_work(manifest.work_id)
            # Slow during the chapters, forgotten once at the
            # close: both chapters' words are here.
            for index in range(2):
                self.assertIsNotNone(
                    service.transcript_bytes(manifest.work_id, index),
                    world.described())

    def test_a_fast_404_cools_nobody(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs, labels = make_work(
                service, "Rápida", [440, 550], [vtt("a"), vtt("b")])
            world = World(blobs, labels)
            world.add("solo", serving(never=[words_of(manifest, 0)]))
            world.add("hung", hung)
            with wired(service, world, ["solo", "hung"]):
                service.download_work(manifest.work_id)
            # Solo 404'd the first words fast, yet serves the next
            # audio first and is not skipped for the next words.
            self.assertEqual(world.sources_for(audio(manifest, 1)),
                             ["solo"], world.described())
            self.assertEqual(world.sources_for(words_of(manifest, 1)),
                             ["solo"], world.described())
            self.assertIsNotNone(
                service.transcript_bytes(manifest.work_id, 1))

    def test_wrong_relay_bytes_never_prove_a_source(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs, labels = make_work(
                service, "Bytes errados", [440, 550],
                [vtt("a"), vtt("b")])
            world = World(blobs, labels)
            world.add("main", serving(only=[audio(manifest, 0),
                                            audio(manifest, 1)]))
            world.add("bad", lambda world, chunk: b"not the chunk")
            with wired(service, world, ["main"], ["bad"]):
                service.download_work(manifest.work_id)
            # The relay answered the words with wrong bytes; if
            # that proved it, it would head the next audio chunk.
            self.assertEqual(world.sources_for(audio(manifest, 1)),
                             ["main"], world.described())
            self.assertIsNone(
                service.transcript_bytes(manifest.work_id, 0))

    def test_cancel_between_sources_stops_before_the_next_one(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs, labels = make_work(
                service, "Cancelada", [440], [None])
            world = World(blobs, labels)

            def first(world, chunk_hash):
                service.cancel_download(manifest.work_id)
                raise OSError("404")

            world.add("first", first).add("second", serving())
            world.add("relay", serving())
            with wired(service, world, ["first", "second"], ["relay"]):
                result = service.download_work(manifest.work_id)
            self.assertTrue(result["cancelled"])
            self.assertEqual(world.calls,
                             [("first", audio(manifest, 0))])
            self.assertEqual(
                getattr(service, "_attempt_sources", {}), {})

    def test_a_new_attempt_inherits_no_slow_sources(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs, labels = make_work(
                service, "De novo", [440, 550], [vtt("a"), None])
            world = World(blobs, labels)
            online = threading.Event()
            world.add("main", serving(only=[audio(manifest, 0)]))
            world.add("hung", hung)

            def backup(world, chunk_hash):
                if not online.is_set():
                    return hung(world, chunk_hash)
                return serving(only=[words_of(manifest, 0),
                                     audio(manifest, 1)])(
                    world, chunk_hash)

            world.add("backup", backup)
            with wired(service, world, ["main", "hung", "backup"]):
                with self.assertRaises(NetworkError):
                    service.download_work(manifest.work_id)
                self.assertEqual(
                    getattr(service, "_attempt_sources", {}), {})
                online.set()
                world.calls.clear()
                result = service.download_work(manifest.work_id)
            self.assertEqual(result["title"], "De novo")
            # Hung was slow last attempt; a fresh attempt asks it
            # again for the optional words instead of skipping it
            # there and only meeting it on the required audio.
            self.assertEqual(world.chunks_for("hung"),
                             [words_of(manifest, 0)], world.described())
            self.assertIsNotNone(
                service.transcript_bytes(manifest.work_id, 0))

    def test_duplicate_records_and_relays_are_asked_once(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs, labels = make_work(
                service, "Duplicada", [440], [vtt("a")])
            world = World(blobs, labels)
            world.add("main", serving(only=[]))
            world.add("backup", serving(only=[audio(manifest, 0)]))
            world.add("relay", hung)
            with wired(service, world, ["main", "main", "backup"],
                       ["relay", "relay"]):
                service.download_work(manifest.work_id)
            self.assertEqual(world.sources_for(audio(manifest, 0)),
                             ["main", "backup"], world.described())
            # Words at the chapter close and once at the sweep.
            self.assertEqual(world.count("relay"), 2, world.described())

    def test_outside_a_download_order_is_plain_and_records_untouched(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs, labels = make_work(
                service, "Fora", [440], [None])
            world = World(blobs, labels)
            world.add("one", serving(only=[]))
            world.add("two", serving())
            world.add("relay", serving())
            records = [{"address": "http://one.test"},
                       {"address": "http://two.test"}]
            before = [dict(record) for record in records]
            with wired(service, world, [], ["relay"]):
                for _ in range(2):
                    body = service._fetch_chunk_anywhere(
                        audio(manifest, 0), manifest.work_id, records)
                    self.assertEqual(body, blobs[audio(manifest, 0)])
                # Two stops holding it: directs first, then relay.
                world.handlers["two"] = serving(only=[])
                service._fetch_chunk_anywhere(
                    audio(manifest, 0), manifest.work_id, records)
            # No attempt, no memory and no rotation: the plain
            # order every time, the caller's list intact.  The old
            # code rotated the failed peer to the back, mutating a
            # list it did not own.
            self.assertEqual(world.sources_for(audio(manifest, 0)),
                             ["one", "two"] * 2 + ["one", "two",
                                                    "relay"])
            self.assertEqual(records, before)

    def test_a_slow_success_is_proven_not_cooled(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs, labels = make_work(
                service, "Devagar mas entrega", [440], [vtt("a")])
            world = World(blobs, labels)

            def slow_but_sure(world, chunk_hash):
                time.sleep(HANG)
                return world.blobs[chunk_hash]

            world.add("sure", slow_but_sure).add("hung", hung)
            with wired(service, world, ["sure", "hung"]):
                service.download_work(manifest.work_id)
            self.assertEqual(world.count("hung"), 0, world.described())
            self.assertIsNotNone(
                service.transcript_bytes(manifest.work_id, 0))

    def test_a_relay_that_appears_mid_download_counts(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs, labels = make_work(
                service, "Apareceu", [440, 550], [vtt("a"), None])
            world = World(blobs, labels)
            relays = []

            def main(world, chunk_hash):
                if chunk_hash == audio(manifest, 0):
                    relays.append("late-relay")
                    return world.blobs[chunk_hash]
                raise OSError("404")

            world.add("main", main)
            world.add("late-relay",
                      serving(only=[audio(manifest, 1)]))
            with wired(service, world, ["main"], relays):
                result = service.download_work(manifest.work_id)
            self.assertEqual(result["title"], "Apareceu")
            self.assertIn("late-relay",
                          world.sources_for(audio(manifest, 1)))

    def test_a_peer_never_dialed_is_never_resolved(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs, labels = make_work(
                service, "Sem DNS à toa", [440, 550],
                [vtt("a"), vtt("b")])
            world = World(blobs, labels)
            world.add("good", serving()).add("named", hung)
            checked = []

            def allowed(address, **kwargs):
                checked.append(address)
                return True

            with wired(service, world, ["good", "named"]), \
                    mock.patch.object(net, "address_allowed", allowed):
                service.download_work(manifest.work_id)
            # address_allowed(resolve=True) can hang on a hostname;
            # building the source list must not tax every chunk
            # with peers the proven source already made needless.
            self.assertNotIn("http://named.test", checked)
            self.assertEqual(world.count("named"), 0)

    def test_a_broken_relay_list_never_blocks_a_direct_peer(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs, labels = make_work(
                service, "Relay quebrado", [440], [vtt("a")])
            world = World(blobs, labels)
            world.add("good", serving())

            def broken(work_id):
                raise RuntimeError("catalog shape nobody expected")

            with wired(service, world, ["good"]):
                service._relay_targets_for = broken
                result = service.download_work(manifest.work_id)
            self.assertEqual(result["title"], "Relay quebrado")
            self.assertIsNotNone(
                service.transcript_bytes(manifest.work_id, 0))

    def test_two_works_at_once_keep_separate_memory(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            first, blobs_a, labels_a = make_work(
                service, "Primeira", [440, 550], [vtt("a"), vtt("b")])
            second, blobs_b, labels_b = make_work(
                service, "Segunda", [660], [vtt("c")])
            labels = {**{k: "A-" + v for k, v in labels_a.items()},
                      **{k: "B-" + v for k, v in labels_b.items()}}
            world = World({**blobs_a, **blobs_b}, labels)
            # The second work's audio is already held, so its
            # download opens with the optional words.
            service.store.put_chunk(audio(second, 0),
                                    blobs_b[audio(second, 0)])
            a_waiting, b_done = threading.Event(), threading.Event()

            def main(world, chunk_hash):
                if chunk_hash == audio(first, 1):
                    a_waiting.set()
                    b_done.wait(timeout=20)
                if chunk_hash in (audio(first, 0), audio(first, 1)):
                    return world.blobs[chunk_hash]
                raise OSError("404")

            def backup(world, chunk_hash):
                if chunk_hash in (words_of(first, 0),
                                  words_of(first, 1)):
                    return hung(world, chunk_hash)  # slow for A
                return world.blobs[chunk_hash]       # fine for B

            world.add("main", main).add("backup", backup)
            world.add("hung", hung)
            peers = {first.work_id: ["main", "backup"],
                     second.work_id: ["main", "backup", "hung"]}
            errors = []

            def run_first():
                try:
                    service.download_work(first.work_id)
                except Exception as exc:  # surfaced below
                    errors.append(exc)

            with wired(service, world, peers):
                thread = threading.Thread(target=run_first, daemon=True)
                thread.start()
                try:
                    self.assertTrue(a_waiting.wait(timeout=20),
                                    "first download never got going")
                    # Backup is slow in A's attempt right now; B's
                    # optional words must still ask it, not skip to
                    # the hung peer.
                    service.download_work(second.work_id)
                finally:
                    b_done.set()
                thread.join(timeout=20)
            self.assertEqual(errors, [])
            self.assertFalse(thread.is_alive())
            self.assertEqual(world.count("hung"), 0, world.described())
            self.assertIsNotNone(
                service.transcript_bytes(second.work_id, 0))
            self.assertIsNotNone(
                service.chapter_file(first.work_id, 1))
            self.assertEqual(
                getattr(service, "_attempt_sources", {}), {})


if __name__ == "__main__":
    unittest.main()
