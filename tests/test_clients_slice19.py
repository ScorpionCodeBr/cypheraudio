"""Slice 19 hidden rigorous clients: regressions for what they found.

Three personas (common user following only the pt-BR manual, rigorous
technician abusing the usage surface, hurried user) exercised the real
CLI and player. Each test here pins one real failure they hit, checked
against an independent oracle (hashlib, the stdlib ``wave`` parser,
byte equality with the originally ingested file, Node running the
player's own search-folding function) rather than the code under test
agreeing with itself.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import re
import shutil
import struct
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path

from cypheraudio import cli

ROOT = Path(__file__).resolve().parent.parent


def run_cli(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


def make_wav(path: Path, seconds: float = 1.0, rate: int = 8000) -> bytes:
    frames = b"".join(
        struct.pack("<h", (i * 37) % 2000 - 1000)
        for i in range(int(seconds * rate))
    )
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(frames)
    return path.read_bytes()


class VerifyTellsTheTruthTest(unittest.TestCase):
    """Persona 1/2: manual step 8 promises completeness; verify lied."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        code, _, err = run_cli("demo", "--out", str(self.base / "node"))
        self.assertEqual(code, 0, err)
        self.manifest = self.base / "node" / "manifest.json"

    def test_complete_work_verifies_with_audio_checked(self) -> None:
        code, out, _ = run_cli("verify", str(self.manifest))
        self.assertEqual(code, 0)
        self.assertIn("hash-verified", out)

    def test_missing_chunks_fail_verify(self) -> None:
        for chunk in (self.base / "node" / "chunks").iterdir():
            chunk.unlink()
        code, out, err = run_cli("verify", str(self.manifest))
        self.assertEqual(code, 1)
        self.assertIn("missing", err)
        self.assertNotIn("OK:", out)

    def test_corrupted_chunk_fails_verify(self) -> None:
        chunk = next((self.base / "node" / "chunks").iterdir())
        data = bytearray(chunk.read_bytes())
        data[0] ^= 0xFF
        # Independent oracle: the flipped bytes no longer hash to the name.
        self.assertNotEqual(hashlib.sha256(bytes(data)).hexdigest(), chunk.name)
        chunk.write_bytes(bytes(data))
        code, _, err = run_cli("verify", str(self.manifest))
        self.assertEqual(code, 1)
        self.assertIn("corrupted", err)

    def test_lone_manifest_says_audio_not_checked(self) -> None:
        alone = self.base / "alone"
        alone.mkdir()
        copied = alone / "manifest.json"
        copied.write_bytes(self.manifest.read_bytes())
        code, out, _ = run_cli("verify", str(copied))
        self.assertEqual(code, 0)
        self.assertIn("was not checked", out)


class ImportedWorkCanBeHeardTest(unittest.TestCase):
    """Persona 1: after bundle-import there was no path to the ears."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.original = make_wav(self.base / "aula.wav", seconds=2.0)
        code, _, err = run_cli(
            "ingest", str(self.base / "aula.wav"), "--title", "Aula",
            "--author", "Autora", "--license", "CC0",
            "--out", str(self.base / "node-a"),
        )
        self.assertEqual(code, 0, err)
        code, _, err = run_cli(
            "bundle-export", str(self.base / "node-a" / "manifest.json"),
            "--root", str(self.base / "node-a"),
            "--out", str(self.base / "obra.zip"),
        )
        self.assertEqual(code, 0, err)
        code, out, err = run_cli(
            "bundle-import", str(self.base / "obra.zip"),
            "--root", str(self.base / "node-b"),
        )
        self.assertEqual(code, 0, err)
        self.import_out = out

    def test_extract_reassembles_byte_identical_audio(self) -> None:
        self.assertIn("extract-audio", self.import_out)
        code, _, err = run_cli(
            "extract-audio", str(self.base / "node-b" / "manifest.json"),
            "--root", str(self.base / "node-b"),
            "--out-dir", str(self.base / "audio"),
        )
        self.assertEqual(code, 0, err)
        extracted = list((self.base / "audio").iterdir())
        self.assertEqual(len(extracted), 1)
        self.assertEqual(extracted[0].suffix, ".wav")
        # Oracles: exact bytes ingested, and a real WAV parse.
        self.assertEqual(extracted[0].read_bytes(), self.original)
        with wave.open(str(extracted[0])) as handle:
            self.assertEqual(handle.getnframes() / handle.getframerate(), 2.0)

    def test_extract_refuses_to_overwrite(self) -> None:
        argv = (
            "extract-audio", str(self.base / "node-b" / "manifest.json"),
            "--root", str(self.base / "node-b"),
            "--out-dir", str(self.base / "audio"),
        )
        self.assertEqual(run_cli(*argv)[0], 0)
        code, _, err = run_cli(*argv)
        self.assertEqual(code, 1)
        self.assertIn("refusing to overwrite", err)

    def test_extract_missing_chunk_writes_nothing(self) -> None:
        for chunk in (self.base / "node-b" / "chunks").iterdir():
            chunk.unlink()
        code, _, err = run_cli(
            "extract-audio", str(self.base / "node-b" / "manifest.json"),
            "--root", str(self.base / "node-b"),
            "--out-dir", str(self.base / "audio"),
        )
        self.assertEqual(code, 1)
        self.assertIn("missing", err)
        self.assertFalse((self.base / "audio").exists())

    def test_failed_import_never_prints_success(self) -> None:
        blocker = self.base / "a-file"
        blocker.write_text("not a directory", encoding="utf-8")
        code, out, _ = run_cli(
            "bundle-import", str(self.base / "obra.zip"),
            "--root", str(blocker),
        )
        self.assertEqual(code, 1)
        self.assertNotIn("Bundle imported", out)


class IngestResourceBoundTest(unittest.TestCase):
    """Persona 2: an unbounded ingest read exhausts a cheap phone."""

    def test_oversized_recording_refused_before_reading(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            huge = Path(tmp) / "huge.wav"
            with huge.open("wb") as handle:  # sparse: stat size only
                handle.truncate(cli._MAX_INGEST_BYTES + 1)
            code, _, err = run_cli(
                "ingest", str(huge), "--title", "X", "--author", "Y",
                "--license", "CC0", "--out", str(Path(tmp) / "node"),
            )
            self.assertEqual(code, 1)
            self.assertIn("too large for one chapter", err)
            self.assertFalse((Path(tmp) / "node").exists())


class PlayerSurfaceTest(unittest.TestCase):
    """Persona 1/3: Portuguese search and honest playback errors."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")

    def test_transcript_search_folds_accents(self) -> None:
        match = re.search(r"function foldText\(s\) \{.*?\n\}", self.app, re.S)
        self.assertIsNotNone(match)
        node = shutil.which("node")
        if node is None:
            self.skipTest("node not available to run the player function")
        script = match.group(0) + (
            '\nconsole.log(foldText("No ÔNIBUS, coração e lição"));'
            '\nconsole.log(foldText("ônibus").indexOf(foldText("onibus")));'
        )
        result = subprocess.run(
            [node, "-e", script], capture_output=True, text=True, timeout=30
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout.splitlines(), ["no onibus, coracao e licao", "0"]
        )

    def test_unplayable_file_says_so_in_both_languages(self) -> None:
        self.assertIn("Não consegui tocar esse arquivo", self.app)
        self.assertIn("could not play that file", self.app)
        self.assertIn('addEventListener("error"', self.app)

    def test_bookmark_cap_enforced_when_adding(self) -> None:
        self.assertIn("state.bookmarks.length < MAX_BOOKMARKS", self.app)


class RemoteUploadBudgetTest(unittest.TestCase):
    """Persona 2: unauthenticated PUTs could fill a volunteer's disk."""

    def test_store_budget_refuses_growth_but_not_reupload(self) -> None:
        import http.client
        import threading

        from cypheraudio.node import NodeStore, make_server

        with tempfile.TemporaryDirectory() as tmp:
            store = NodeStore(Path(tmp) / "node")
            first, second = b"a" * 600, b"b" * 600
            server = make_server(store, "127.0.0.1", 0, max_store_bytes=1000)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                port = server.server_address[1]

                def put(data: bytes) -> int:
                    digest = hashlib.sha256(data).hexdigest()
                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                    conn.request("PUT", f"/chunks/{digest}", body=data)
                    status = conn.getresponse().status
                    conn.close()
                    return status

                self.assertEqual(put(first), 201)
                self.assertEqual(put(second), 507)  # would pass the cap
                self.assertEqual(put(first), 200)  # already held: fine
                self.assertEqual(store.stored_bytes(), 600)
            finally:
                server.shutdown()
                server.server_close()


class ManualAndDemoHonestyTest(unittest.TestCase):
    """Persona 1/3: instructions must describe the software that exists."""

    def test_manuals_teach_extract_and_reachable_node(self) -> None:
        for name in ("manual.pt-BR.md", "manual.md"):
            text = (ROOT / "docs" / name).read_text(encoding="utf-8")
            self.assertIn("extract-audio", text, name)
            self.assertIn("--host 0.0.0.0", text, name)

    def test_demo_output_points_at_a_real_play_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = run_cli("demo", "--out", str(Path(tmp) / "node"))
            self.assertEqual(code, 0, err)
            self.assertIn("extract-audio", out)
            self.assertNotIn("pick", out.split("Play it:")[1].splitlines()[0])


if __name__ == "__main__":
    unittest.main()
