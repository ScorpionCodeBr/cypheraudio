"""Replication tests: transcripts travel with the work, origin off.

The acceptance flaw these pin down: a manifest declares
transcript_hash, but transcripts used to live only as loose files on
the origin, so a second node could fetch every audio chunk and still
fail verify/export-audio once the origin was switched off. Now the
transcript bytes are also a chunk under their hash, `fetch` brings
audio + transcripts hash-verified into a new node, and bundle-export
refuses to propagate an incomplete work.
"""

import contextlib
import hashlib
import io
import json
import math
import struct
import tempfile
import threading
import unittest
import wave
from pathlib import Path

from cypheraudio.cli import main
from cypheraudio.node import NodeStore, fetch_chunk, make_server


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main([str(a) for a in argv])
    return code, out.getvalue(), err.getvalue()


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class FetchReplicationTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.origin = self.root / "origin"
        code, out, err = run_cli("demo", "--out", self.origin)
        self.assertEqual(code, 0, err)
        self.manifest = json.loads(
            (self.origin / "manifest.json").read_text("utf-8")
        )
        # Work id recomputed the way verify does it.
        from cypheraudio.manifest import WorkManifest

        self.work_id = WorkManifest.from_dict(self.manifest).work_id
        self.transcript_hashes = {
            c["id"]: c["transcript_hash"]
            for c in self.manifest["chapters"]
            if c.get("transcript_hash")
        }
        self.assertTrue(self.transcript_hashes)

    def serve(self, root):
        server = make_server(NodeStore(root), "127.0.0.1", 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_address[1]}"


class TestFetchReplication(FetchReplicationTestCase):
    def test_fetch_then_origin_off_verify_and_export(self):
        base = self.serve(self.origin)
        # The transcript itself is fetchable as a chunk now.
        for chapter_id, transcript_hash in self.transcript_hashes.items():
            data = fetch_chunk(base, transcript_hash)
            self.assertEqual(sha(data), transcript_hash)
            loose = (
                self.origin / "transcripts" / f"{chapter_id}.vtt"
            ).read_bytes()
            self.assertEqual(data, loose)

        node2 = self.root / "node2"
        code, out, err = run_cli(
            "fetch", base, self.work_id, "--root", node2
        )
        self.assertEqual(code, 0, err)
        self.assertIn("export-audio", out)
        self.assertIn("verify", out)

        # Origin off: everything below is node2 alone.
        # (The server cleanup runs later; nothing here contacts it.)
        code, out, err = run_cli(
            "verify", node2 / "manifest.json", "--root", node2
        )
        self.assertEqual(code, 0, err)
        self.assertIn("transcripts:", out)

        audio_dir = self.root / "audio2"
        code, out, err = run_cli(
            "export-audio", node2 / "manifest.json",
            "--root", node2, "--out-dir", audio_dir,
        )
        self.assertEqual(code, 0, err)
        for chapter in self.manifest["chapters"]:
            stem = chapter["id"]  # demo ids are already zero-padded
            exported = (audio_dir / f"{stem}.wav").read_bytes()
            expected = b"".join(
                (self.origin / "chunks" / h).read_bytes()
                for h in chapter["chunk_hashes"]
            )
            self.assertEqual(exported, expected)
            vtt = (audio_dir / f"{stem}.vtt").read_bytes()
            self.assertEqual(sha(vtt), chapter["transcript_hash"])
            loose = (node2 / "transcripts" / f"{stem}.vtt").read_bytes()
            self.assertEqual(loose, vtt)

        # Node2 can itself serve the transcript onwards.
        base2 = self.serve(node2)
        for transcript_hash in self.transcript_hashes.values():
            self.assertEqual(
                sha(fetch_chunk(base2, transcript_hash)), transcript_hash
            )

    def test_fetch_resume_skips_held_chunks(self):
        base = self.serve(self.origin)
        node2 = self.root / "node2"
        code, _out, err = run_cli("fetch", base, self.work_id, "--root", node2)
        self.assertEqual(code, 0, err)
        code, out, err = run_cli("fetch", base, self.work_id, "--root", node2)
        self.assertEqual(code, 0, err)
        self.assertIn("0 fetched", out)

    def test_fetch_unknown_work_is_plain_error(self):
        base = self.serve(self.origin)
        node2 = self.root / "node2"
        code, _out, err = run_cli(
            "fetch", base, "0" * 64, "--root", node2
        )
        self.assertEqual(code, 1)
        self.assertIn("does not have work", err)
        self.assertFalse((node2 / "manifest.json").exists())

    def test_corrupted_transcript_chunk_refused(self):
        # Corrupt the origin's transcript chunk: fetch must refuse and
        # must not point manifest.json at the incomplete work.
        victim = next(iter(self.transcript_hashes.values()))
        chunk_path = self.origin / "chunks" / victim
        data = bytearray(chunk_path.read_bytes())
        data[0] ^= 0xFF
        chunk_path.write_bytes(bytes(data))
        base = self.serve(self.origin)
        node2 = self.root / "node2"
        code, _out, err = run_cli("fetch", base, self.work_id, "--root", node2)
        self.assertEqual(code, 1)
        self.assertIn("transcript", err)
        self.assertFalse((node2 / "manifest.json").exists())

    def test_local_corrupted_transcript_chunk_fails_verify(self):
        base = self.serve(self.origin)
        node2 = self.root / "node2"
        code, _out, err = run_cli("fetch", base, self.work_id, "--root", node2)
        self.assertEqual(code, 0, err)
        # Loose copy gone, chunk copy corrupted: verify must fail.
        for vtt in (node2 / "transcripts").glob("*.vtt"):
            vtt.unlink()
        victim = next(iter(self.transcript_hashes.values()))
        chunk_path = node2 / "chunks" / victim
        data = bytearray(chunk_path.read_bytes())
        data[0] ^= 0xFF
        chunk_path.write_bytes(bytes(data))
        code, _out, err = run_cli(
            "verify", node2 / "manifest.json", "--root", node2
        )
        self.assertEqual(code, 1)
        self.assertIn("corrupted", err)


class TestBundleExportCompleteness(FetchReplicationTestCase):
    def test_bundle_export_missing_transcript_refuses(self):
        for vtt in (self.origin / "transcripts").glob("*.vtt"):
            vtt.unlink()
        for transcript_hash in self.transcript_hashes.values():
            (self.origin / "chunks" / transcript_hash).unlink()
        bundle = self.root / "work.zip"
        code, _out, err = run_cli(
            "bundle-export", self.origin / "manifest.json",
            "--root", self.origin, "--out", bundle,
        )
        self.assertEqual(code, 1)
        self.assertIn("incomplete bundle", err)
        self.assertIn("transcript", err)
        self.assertFalse(bundle.exists())

    def test_bundle_export_recovers_transcript_from_chunk(self):
        for vtt in (self.origin / "transcripts").glob("*.vtt"):
            vtt.unlink()
        bundle = self.root / "work.zip"
        code, _out, err = run_cli(
            "bundle-export", self.origin / "manifest.json",
            "--root", self.origin, "--out", bundle,
        )
        self.assertEqual(code, 0, err)
        node3 = self.root / "node3"
        code, _out, err = run_cli(
            "bundle-import", bundle, "--root", node3
        )
        self.assertEqual(code, 0, err)
        code, _out, err = run_cli(
            "verify", node3 / "manifest.json", "--root", node3
        )
        self.assertEqual(code, 0, err)
        # Imported transcripts are chunks too, so node3 can serve them.
        for transcript_hash in self.transcript_hashes.values():
            self.assertTrue((node3 / "chunks" / transcript_hash).is_file())


class TestPointerWarningAndExportNaming(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def write_wav(self, path, seconds=1.0, rate=8000):
        frames = b"".join(
            struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / rate)))
            for i in range(int(seconds * rate))
        )
        with wave.open(str(path), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(rate)
            wav.writeframes(frames)
        return path.read_bytes()

    def ingest(self, node, title):
        audio = self.root / f"{title}.wav"
        self.write_wav(audio)
        return run_cli(
            "ingest", audio, "--title", title, "--author", "VOX contributors",
            "--license", "CC0", "--out", node,
        )

    def test_ingest_warns_when_repointing_manifest(self):
        node = self.root / "node"
        code, out, err = self.ingest(node, "First Work")
        self.assertEqual(code, 0, err)
        self.assertNotIn("warning:", err)
        from cypheraudio.manifest import WorkManifest

        first_id = WorkManifest.from_dict(
            json.loads((node / "manifest.json").read_text("utf-8"))
        ).work_id
        code, out, err = self.ingest(node, "Second Work")
        self.assertEqual(code, 0, err)
        self.assertIn("warning:", err)
        self.assertIn(first_id, err)

    def test_export_zero_pads_stem_and_warns_on_stale(self):
        node = self.root / "node"
        code, _out, err = self.ingest(node, "Tone Work")
        self.assertEqual(code, 0, err)
        out_dir = self.root / "audio"
        out_dir.mkdir()
        stale = out_dir / "chapter-99.wav"
        stale.write_bytes(b"stale")
        code, out, err = run_cli(
            "export-audio", node / "manifest.json",
            "--root", node, "--out-dir", out_dir,
        )
        self.assertEqual(code, 0, err)
        # Ingested chapter id is chapter-1; the file is chapter-01.wav.
        self.assertTrue((out_dir / "chapter-01.wav").is_file())
        self.assertIn("chapter-99.wav", err)
        self.assertEqual(stale.read_bytes(), b"stale")  # never deleted


if __name__ == "__main__":
    unittest.main()
