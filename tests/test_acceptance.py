"""Slice-18 human acceptance regression tests.

The acceptance run followed only the manual: demo, bundle to a second
node, origin removed, then listen. It found that an imported work was
only extensionless chunks -- no playable file existed and the manual
claimed the player's file picker could open it. These tests pin the
bridge that fixes that: ``export-audio`` rebuilds playable chapter
files from hash-verified chunks, and ``verify --root`` checks the
stored audio bytes, not just the manifest.
"""

from __future__ import annotations

import hashlib
import io
import json
import shutil
import tempfile
import unittest
import wave
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from cypheraudio.cli import main


def run_cli(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


class AcceptanceFlowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="vox-accept-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def make_demo(self, root: Path) -> dict:
        code, _out, err = run_cli("demo", "--out", str(root))
        self.assertEqual(code, 0, err)
        return json.loads((root / "manifest.json").read_text("utf-8"))

    def test_imported_work_becomes_playable_after_origin_is_gone(self):
        origin = self.tmp / "origin"
        manifest = self.make_demo(origin)
        bundle = self.tmp / "work.bundle.zip"
        code, _out, err = run_cli(
            "bundle-export", str(origin / "manifest.json"),
            "--root", str(origin), "--out", str(bundle),
        )
        self.assertEqual(code, 0, err)

        second = self.tmp / "second-node"
        code, out, err = run_cli(
            "bundle-import", str(bundle), "--root", str(second)
        )
        self.assertEqual(code, 0, err)
        self.assertIn("export-audio", out)

        # Origin off: nothing from the first node may be needed now.
        shutil.rmtree(origin)
        bundle.unlink()

        code, out, err = run_cli(
            "verify", str(second / "manifest.json"), "--root", str(second)
        )
        self.assertEqual(code, 0, err)
        self.assertIn("hash-verified", out)

        audio_dir = self.tmp / "obra-audio"
        code, out, err = run_cli(
            "export-audio", str(second / "manifest.json"),
            "--root", str(second), "--out-dir", str(audio_dir),
        )
        self.assertEqual(code, 0, err)

        # Every chapter is a real, openable WAV whose bytes are exactly
        # the manifest's chunks concatenated, in order.
        for chapter in manifest["chapters"]:
            path = audio_dir / f"{chapter['id']}.wav"
            self.assertTrue(path.is_file(), path)
            expected = b"".join(
                (second / "chunks" / h).read_bytes()
                for h in chapter["chunk_hashes"]
            )
            self.assertEqual(path.read_bytes(), expected)
            self.assertEqual(len(expected), chapter["size_bytes"])
            with wave.open(str(path), "rb") as wav:
                self.assertGreater(wav.getnframes(), 0)
                self.assertAlmostEqual(
                    wav.getnframes() / wav.getframerate(),
                    chapter["duration_seconds"],
                    delta=0.1,
                )
            transcript = audio_dir / f"{chapter['id']}.vtt"
            self.assertTrue(transcript.is_file(), transcript)
            self.assertEqual(
                hashlib.sha256(transcript.read_bytes()).hexdigest(),
                chapter["transcript_hash"],
            )

    def test_verify_without_root_inside_node_checks_audio(self):
        # Integration decision (slice 19 stronger semantics): a manifest
        # inside its node directory is verified against the stored audio
        # even without --root; only a lone manifest says not checked.
        root = self.tmp / "node"
        self.make_demo(root)
        code, out, err = run_cli("verify", str(root / "manifest.json"))
        self.assertEqual(code, 0, err)
        self.assertIn("hash-verified", out)

    def test_verify_root_refuses_corrupted_or_missing_audio(self):
        root = self.tmp / "node"
        manifest = self.make_demo(root)
        chunk_hash = manifest["chapters"][0]["chunk_hashes"][0]
        chunk = root / "chunks" / chunk_hash
        data = bytearray(chunk.read_bytes())
        data[100] ^= 0xFF
        chunk.write_bytes(bytes(data))
        code, _out, err = run_cli(
            "verify", str(root / "manifest.json"), "--root", str(root)
        )
        self.assertEqual(code, 1)
        self.assertIn("corrupted", err)

        chunk.unlink()
        code, _out, err = run_cli(
            "export-audio", str(root / "manifest.json"),
            "--root", str(root), "--out-dir", str(self.tmp / "audio"),
        )
        self.assertEqual(code, 1)
        self.assertIn("missing", err)
        self.assertFalse((self.tmp / "audio").exists())

    def test_export_audio_refuses_to_overwrite(self):
        root = self.tmp / "node"
        self.make_demo(root)
        audio_dir = self.tmp / "audio"
        argv = (
            "export-audio", str(root / "manifest.json"),
            "--root", str(root), "--out-dir", str(audio_dir),
        )
        code, _out, err = run_cli(*argv)
        self.assertEqual(code, 0, err)
        before = (audio_dir / "chapter-01.wav").read_bytes()
        code, _out, err = run_cli(*argv)
        self.assertEqual(code, 1)
        self.assertIn("refusing to overwrite", err)
        self.assertEqual((audio_dir / "chapter-01.wav").read_bytes(), before)

    def test_demo_output_points_at_a_real_playable_path(self):
        code, out, err = run_cli("demo", "--out", str(self.tmp / "node"))
        self.assertEqual(code, 0, err)
        self.assertIn("export-audio", out)
        self.assertNotIn("pick", out.split("Play it")[-1])


if __name__ == "__main__":
    unittest.main()
