"""Tests for cypheraudio.cli: the plain-language front door of VOX.

Everything runs against temporary directories; the only "server" is a
fake, so no network is touched.
"""

import contextlib
import hashlib
import io
import json
import math
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

from cypheraudio.cli import format_bytes, format_duration, main


def run_cli(*argv):
    """Run main() capturing output; return (exit_code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


def write_wav(path: Path, seconds: float = 1.0, rate: int = 8000) -> bytes:
    """Write a small synthesized sine WAV; return its bytes."""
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


class CliTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def ingest_wav(self, node_name="node"):
        audio = self.root / "tone.wav"
        original = write_wav(audio)
        node = self.root / node_name
        code, out, err = run_cli(
            "ingest", str(audio),
            "--title", "A Test Tone",
            "--author", "VOX contributors",
            "--language", "pt-BR",
            "--license", "CC0",
            "--out", str(node),
        )
        self.assertEqual(code, 0, err)
        return node, original, out


class TestDemo(CliTestCase):
    def test_demo_stores_verifiable_work(self):
        try:
            import cypheraudio.starter  # noqa: F401
        except ImportError:
            self.skipTest("starter module not built yet")
        node = self.root / "demo-node"
        code, out, err = run_cli("demo", "--out", str(node))
        self.assertEqual(code, 0, err)
        self.assertIn("work id:", out)
        self.assertIn("serve", out)

        manifest = json.loads((node / "manifest.json").read_text("utf-8"))
        chunk_files = sorted((node / "chunks").iterdir())
        self.assertTrue(chunk_files)
        for chunk_file in chunk_files:
            digest = hashlib.sha256(chunk_file.read_bytes()).hexdigest()
            self.assertEqual(digest, chunk_file.name)
        wanted = {
            h for chapter in manifest["chapters"] for h in chapter["chunk_hashes"]
        }
        # Transcripts replicate as chunks under their transcript_hash.
        wanted |= {
            chapter["transcript_hash"]
            for chapter in manifest["chapters"]
            if chapter.get("transcript_hash")
        }
        self.assertEqual(wanted, {p.name for p in chunk_files})
        self.assertTrue(list((node / "manifests").glob("*.json")))

        code, out, err = run_cli("verify", str(node / "manifest.json"))
        self.assertEqual(code, 0, err)
        self.assertIn("OK", out)


class TestIngestVerify(CliTestCase):
    def test_ingest_then_verify_round_trip(self):
        node, original, out = self.ingest_wav()
        self.assertIn("work id:", out)
        self.assertIn("duration:", out)

        manifest = json.loads((node / "manifest.json").read_text("utf-8"))
        self.assertEqual(manifest["title"], "A Test Tone")
        self.assertEqual(manifest["language"], "pt-BR")
        self.assertEqual(len(manifest["chapters"]), 1)
        chapter = manifest["chapters"][0]
        self.assertAlmostEqual(chapter["duration_seconds"], 1.0, places=2)
        self.assertEqual(chapter["size_bytes"], len(original))

        reassembled = b"".join(
            (node / "chunks" / h).read_bytes() for h in chapter["chunk_hashes"]
        )
        self.assertEqual(reassembled, original)

        code, out, err = run_cli("verify", str(node / "manifest.json"))
        self.assertEqual(code, 0, err)
        self.assertIn("OK: manifest is valid.", out)

    def test_ingest_missing_file_is_plain_error(self):
        code, _out, err = run_cli(
            "ingest", str(self.root / "nope.wav"),
            "--title", "X", "--author", "Y", "--license", "CC0",
            "--out", str(self.root / "node"),
        )
        self.assertEqual(code, 1)
        self.assertIn("not found", err)


class TestBundle(CliTestCase):
    def test_bundle_export_import_round_trip(self):
        try:
            import cypheraudio.bundle  # noqa: F401
        except ImportError:
            self.skipTest("bundle module not built yet")
        node, original, _out = self.ingest_wav()
        bundle_file = self.root / "work.zip"
        code, out, err = run_cli(
            "bundle-export", str(node / "manifest.json"),
            "--root", str(node), "--out", str(bundle_file),
        )
        self.assertEqual(code, 0, err)
        self.assertTrue(bundle_file.is_file())

        other = self.root / "friend-node"
        code, out, err = run_cli(
            "bundle-import", str(bundle_file), "--root", str(other)
        )
        self.assertEqual(code, 0, err)
        self.assertIn("hash-verified", out)

        before = json.loads((node / "manifest.json").read_text("utf-8"))
        after = json.loads((other / "manifest.json").read_text("utf-8"))
        self.assertEqual(before, after)
        chapter = after["chapters"][0]
        reassembled = b"".join(
            (other / "chunks" / h).read_bytes() for h in chapter["chunk_hashes"]
        )
        self.assertEqual(reassembled, original)


class TestTranscriptSearch(CliTestCase):
    def test_search_prints_timestamp_and_text(self):
        try:
            import cypheraudio.transcript  # noqa: F401
        except ImportError:
            self.skipTest("transcript module not built yet")
        vtt = self.root / "talk.vtt"
        vtt.write_text(
            "WEBVTT\n\n"
            "00:00:01.000 --> 00:00:04.000\n"
            "Knowledge belongs to everyone.\n\n"
            "00:01:05.000 --> 00:01:09.000\n"
            "No one can silence a free voice.\n",
            encoding="utf-8",
        )
        code, out, err = run_cli("transcript-search", str(vtt), "silence")
        self.assertEqual(code, 0, err)
        self.assertIn("1:05", out)
        self.assertIn("No one can silence a free voice.", out)
        self.assertNotIn("Knowledge belongs", out)

        code, out, err = run_cli("transcript-search", str(vtt), "absent-word")
        self.assertEqual(code, 0, err)
        self.assertIn("No matches", out)


class TestCatalogSearch(CliTestCase):
    def test_catalog_search(self):
        from cypheraudio.catalog import CatalogEntry, SignedCatalog
        from cypheraudio.signing import generate_keypair

        digest = "a" * 64
        catalog = SignedCatalog(
            curator_name="A Curator",
            # A real Ed25519 point; "b" * 64 is not one and a strict
            # catalog rightly refuses it.
            public_key=generate_keypair(bytes(range(32)))[1],
            entries=[
                CatalogEntry(
                    work_id=digest,
                    title="Free Knowledge Talks",
                    author="VOX contributors",
                    language="pt-BR",
                    license="CC0",
                    total_size_bytes=1234,
                    chapter_count=2,
                    manifest_hash=digest,
                )
            ],
        )
        path = self.root / "catalog.json"
        path.write_text(json.dumps(catalog.to_dict()), encoding="utf-8")

        code, out, err = run_cli("catalog-search", str(path), "knowledge")
        self.assertEqual(code, 0, err)
        self.assertIn("Free Knowledge Talks", out)
        self.assertIn(digest, out)

        code, out, err = run_cli("catalog-search", str(path), "zzz-absent")
        self.assertEqual(code, 0, err)
        self.assertIn("No works match", out)


class TestServe(CliTestCase):
    def test_serve_stops_cleanly_on_keyboard_interrupt(self):
        fake = mock.Mock()
        fake.server_address = ("127.0.0.1", 8765)
        fake.serve_forever.side_effect = KeyboardInterrupt
        with mock.patch("cypheraudio.node.make_server", return_value=fake):
            code, out, err = run_cli(
                "serve", "--root", str(self.root / "node"),
                "--host", "127.0.0.1", "--port", "8765",
            )
        self.assertEqual(code, 0, err)
        self.assertIn("http://127.0.0.1:8765/", out)
        fake.server_close.assert_called_once()


class TestBadInput(CliTestCase):
    def test_verify_missing_and_garbage_files(self):
        code, _out, err = run_cli("verify", str(self.root / "missing.json"))
        self.assertEqual(code, 1)
        self.assertIn("not found", err)

        garbage = self.root / "garbage.json"
        garbage.write_text("{not json", encoding="utf-8")
        code, _out, err = run_cli("verify", str(garbage))
        self.assertEqual(code, 1)
        self.assertIn("not valid JSON", err)

        wrong_shape = self.root / "wrong.json"
        wrong_shape.write_text('{"title": "x"}', encoding="utf-8")
        code, _out, _err = run_cli("verify", str(wrong_shape))
        self.assertEqual(code, 1)

    def test_no_command_is_usage_error(self):
        code, _out, err = run_cli()
        self.assertEqual(code, 2)
        self.assertIn("demo", err)

    def test_unknown_command_is_usage_error(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                main(["frobnicate"])
        self.assertEqual(ctx.exception.code, 2)

    def test_bundle_import_missing_file(self):
        code, _out, err = run_cli(
            "bundle-import", str(self.root / "missing.zip"),
            "--root", str(self.root / "node"),
        )
        self.assertEqual(code, 1)
        self.assertIn("not found", err)


class TestHelpers(unittest.TestCase):
    def test_format_helpers(self):
        self.assertEqual(format_bytes(512), "512 bytes")
        self.assertIn("1.5 KiB", format_bytes(1536))
        self.assertIn("1:15", format_duration(75))
        self.assertIn("1:01:01", format_duration(3661))


if __name__ == "__main__":
    unittest.main()
