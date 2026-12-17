"""Materialized chapter audio: integrity, races and Range.

Regression tests for three measured failures of the old path:

* an existing chapter file was trusted by size alone, so same-size
  corrupted or swapped bytes were served as the work (and a short
  stale sibling sorting first forced a full rewrite per request);
* parallel requests shared one ``.tmp`` name with no lock, so a
  concurrent rebuild crashed on the other thread's rename and could
  expose a partial chapter;
* every seek paid a shelf-wide disk scan before serving a byte.

Expected bytes always come from the WAV this file generates, never
from the code under test.
"""

import hashlib
import json
import math
import os
import struct
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import wave
from pathlib import Path

from cypheraudio.manifest import Chapter, WorkManifest
from cypheraudio.network import NetworkService


def make_service(data_dir):
    return NetworkService(data_dir, node_port=0, lan_port=0,
                          sync_interval=3600, enable_dht=False,
                          enable_upnp=False, enable_lan=False,
                          seed_starter=False)


def write_wav(path, seconds=50, freq=10):
    # ~800 KB at the default length: several 256 KB chunks, so
    # segment boundaries are real.
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(b"".join(
            struct.pack("<h", int(8000 * math.sin(i / freq)))
            for i in range(8000 * seconds)))
    return path.read_bytes()


class MaterializedAudioTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = Path(self.tmp.name) / "data"
        self.original = write_wav(Path(self.tmp.name) / "a.wav")
        self.service = make_service(self.data)
        self.work_id = self.service.add_audio(
            Path(self.tmp.name) / "a.wav", title="T", author="A",
            license_text="PD")
        self.path = self.service.chapter_file(self.work_id, 0)
        self.assertEqual(self.path.read_bytes(), self.original)

    def corrupt(self, path=None, restore_mtime=False):
        path = path or self.path
        info = path.stat()
        with path.open("r+b") as handle:
            handle.seek(5000)
            handle.write(b"X" * 10)
        self.assertEqual(path.stat().st_size, len(self.original))
        if restore_mtime:
            os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns))
        else:
            # Deterministic "later", independent of timestamp grain.
            later = info.st_mtime_ns + 2_000_000_000
            os.utime(path, ns=(later, later))

    def test_same_size_corruption_is_repaired_not_served(self):
        self.corrupt()
        served = self.service.chapter_file(self.work_id, 0)
        self.assertEqual(served.read_bytes(), self.original)

    def test_fresh_process_catches_corruption_with_restored_mtime(self):
        # Silent disk corruption moves no timestamp, and a tampered
        # sidecar can claim the bad digest is the right one: the
        # manifest's chunk hashes decide, not either of them.
        self.corrupt(restore_mtime=True)
        proof = self.path.parent / ".0.proof.json"
        record = json.loads(proof.read_text())
        record["sha256"] = hashlib.sha256(
            self.path.read_bytes()).hexdigest()
        proof.write_text(json.dumps(record))
        fresh = make_service(self.data)
        self.assertEqual(
            fresh.chapter_file(self.work_id, 0).read_bytes(),
            self.original)

    def test_legacy_file_without_proof_is_verified_not_rewritten(self):
        (self.path.parent / ".0.proof.json").unlink()
        inode = self.path.stat().st_ino
        fresh = make_service(self.data)
        self.assertEqual(
            fresh.chapter_file(self.work_id, 0).read_bytes(),
            self.original)
        self.assertEqual(self.path.stat().st_ino, inode)
        self.assertTrue((self.path.parent / ".0.proof.json").is_file())

    def test_missing_chunk_uses_proof_and_refuses_bad_bytes(self):
        manifest = self.service._manifest_of(self.work_id)
        chunk = manifest.chapters[0].chunk_hashes[0]
        (self.service.root / "node" / "chunks" / chunk).unlink()
        fresh = make_service(self.data)
        self.assertEqual(
            fresh.chapter_file(self.work_id, 0).read_bytes(),
            self.original)
        self.corrupt(restore_mtime=True)
        # Cannot repair without the chunk: an honest refusal, never
        # the wrong bytes.
        self.assertIsNone(make_service(self.data).chapter_file(
            self.work_id, 0))

    def test_stale_sibling_neither_shadows_nor_forces_rewrite(self):
        (self.path.parent / "0.audio").write_bytes(b"short")
        inode = self.path.stat().st_ino
        fresh = make_service(self.data)
        self.assertEqual(
            fresh.chapter_file(self.work_id, 0).read_bytes(),
            self.original)
        self.assertEqual(self.path.stat().st_ino, inode)
        self.assertFalse((self.path.parent / "0.audio").exists())

    def test_serving_a_proven_chapter_never_scans_the_shelf(self):
        calls = []
        for service in (self.service, make_service(self.data)):
            service._disk_used_bytes = lambda: calls.append(1) or 0
            # Cached in one, first-access verification in the other:
            # neither is about to write, so neither may scan.
            self.assertEqual(
                service.chapter_file(self.work_id, 0).read_bytes(),
                self.original)
        self.assertEqual(calls, [])

    def test_playing_one_chapter_touches_only_that_chapter(self):
        service = self.service
        chapters = []
        for index, freq in enumerate((10, 7)):
            raw = write_wav(Path(self.tmp.name) / f"c{index}.wav",
                            seconds=5, freq=freq)
            hashes = []
            for start in range(0, len(raw), 262144):
                piece = raw[start:start + 262144]
                digest = hashlib.sha256(piece).hexdigest()
                service.store.put_chunk(digest, piece)
                hashes.append(digest)
            chapters.append(Chapter(
                id=f"cap-{index}", title=f"C{index}",
                start_seconds=index * 5,
                duration_seconds=5.0, chunk_hashes=hashes,
                size_bytes=len(raw)))
            if index == 1:
                second = raw
        manifest = WorkManifest(title="Livro", author="A",
                                language="pt-BR", license="PD",
                                chapters=chapters)
        manifest.validate()
        service.store.put_manifest(manifest.work_id,
                                   manifest.to_dict())
        served = service.chapter_file(manifest.work_id, 1)
        self.assertEqual(served.read_bytes(), second)
        names = {p.name for p in served.parent.iterdir()}
        self.assertFalse(any(n.startswith("0.") for n in names), names)
        self.assertIsNone(service.chapter_file(manifest.work_id, 9))

    def gated_chunks(self, service):
        """Hold the first chunk read open until the test releases it."""
        real = service.store.get_chunk
        entered, release = threading.Event(), threading.Event()
        reads = []
        lock = threading.Lock()

        def gated(chunk_hash):
            with lock:
                reads.append(chunk_hash)
                first = len(reads) == 1
            if first:
                entered.set()
                self.assertTrue(release.wait(timeout=10))
            return real(chunk_hash)

        service.store.get_chunk = gated
        return entered, release, reads

    def test_concurrent_rebuild_waits_and_does_the_work_once(self):
        self.path.unlink()
        (self.path.parent / ".0.proof.json").unlink()
        self.service._verified_audio.clear()
        entered, release, reads = self.gated_chunks(self.service)
        results, errors = {}, {}

        def run(name):
            try:
                results[name] = self.service.materialize(
                    self.work_id)[0].read_bytes()
            except Exception as exc:  # reported, not swallowed
                errors[name] = exc

        first = threading.Thread(target=run, args=("a",))
        second = threading.Thread(target=run, args=("b",))
        first.start()
        self.assertTrue(entered.wait(timeout=10))
        # Mid-rebuild: the work lock is held and no partial chapter
        # sits at the final path for a Range request to read.
        self.assertTrue(
            self.service._materialize_lock(self.work_id).locked())
        self.assertFalse(self.path.exists())
        second.start()
        release.set()
        first.join(timeout=10)
        second.join(timeout=10)
        self.assertEqual(errors, {})
        self.assertEqual(results, {"a": self.original,
                                   "b": self.original})
        chunk_count = len(self.service._manifest_of(
            self.work_id).chapters[0].chunk_hashes)
        self.assertEqual(len(reads), chunk_count)  # no duplicate work

    def test_parallel_range_requests_during_rebuild_and_abuse(self):
        from cypheraudio.winlauncher import make_player_server
        root = Path(self.tmp.name) / "root"
        root.mkdir()
        (root / "index.html").write_text("VOX")
        server = make_player_server(root, "127.0.0.1", 0,
                                    network_service=self.service)
        threading.Thread(target=server.serve_forever,
                         daemon=True).start()
        base = (f"http://127.0.0.1:{server.server_address[1]}"
                f"/api/rede/audio/{self.work_id}/0")
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def fetch(range_header=None):
            request = urllib.request.Request(base)
            if range_header:
                request.add_header("Range", range_header)
            with urllib.request.urlopen(request, timeout=15) as resp:
                return resp.status, resp.headers, resp.read()

        # Four seeks arrive while the chapter is being rebuilt.
        self.path.unlink()
        (self.path.parent / ".0.proof.json").unlink()
        self.service._verified_audio.clear()
        entered, release, _ = self.gated_chunks(self.service)
        spans = [(0, 99), (5000, 5999), (400000, 400999),
                 (len(self.original) - 100, len(self.original) - 1)]
        got, errors = {}, {}

        def seek(span):
            try:
                got[span] = fetch(f"bytes={span[0]}-{span[1]}")
            except Exception as exc:
                errors[span] = exc

        threads = [threading.Thread(target=seek, args=(s,))
                   for s in spans]
        threads[0].start()
        self.assertTrue(entered.wait(timeout=10))
        for thread in threads[1:]:
            thread.start()
        release.set()
        for thread in threads:
            thread.join(timeout=15)
        self.assertEqual(errors, {})
        for start, end in spans:
            status, headers, body = got[(start, end)]
            self.assertEqual(status, 206)
            self.assertEqual(body, self.original[start:end + 1])
            self.assertEqual(
                headers["Content-Range"],
                f"bytes {start}-{end}/{len(self.original)}")

        # Suffix, unsatisfiable, empty and abusive ranges.
        status, _, body = fetch("bytes=-50")
        self.assertEqual((status, body), (206, self.original[-50:]))
        status, _, body = fetch("bytes=-")
        self.assertEqual((status, body), (200, self.original))
        with self.assertRaises(urllib.error.HTTPError) as caught:
            fetch(f"bytes={len(self.original)}-")
        self.assertEqual(caught.exception.code, 416)
        with self.assertRaises(urllib.error.HTTPError) as caught:
            fetch("bytes=" + "9" * 5000 + "-")
        self.assertEqual(caught.exception.code, 400)
        # A seek after same-size corruption gets repaired bytes.
        self.corrupt()
        status, _, body = fetch("bytes=4990-5020")
        self.assertEqual((status, body),
                         (206, self.original[4990:5021]))


if __name__ == "__main__":
    unittest.main()
