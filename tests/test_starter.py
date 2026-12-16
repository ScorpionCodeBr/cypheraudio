"""Tests for the starter commons catalog and the generated demo work.

Hashes are recomputed independently with hashlib here, never by calling
the code under test twice and comparing it with itself.
"""

import hashlib
import io
import unittest
import wave

from cypheraudio.starter import (
    load_starter_commons,
    make_demo_work,
    validate_starter_entry,
)

EXPECTED_PORTUGUESE_FIRST = [
    "Dom Casmurro",
    "Memórias Póstumas de Brás Cubas",
    "Os Lusíadas",
    "Iracema",
    "O Cortiço",
]

EXPECTED_TITLES = EXPECTED_PORTUGUESE_FIRST + [
    "Pride and Prejudice",
    "Alice's Adventures in Wonderland",
    "Aesop's Fables",
    "Meditations",
    "The Art of War",
    "Frankenstein",
    "Dracula",
]


class StarterCommonsTests(unittest.TestCase):
    def test_commons_loads_and_validates(self):
        entries = load_starter_commons()
        self.assertGreaterEqual(len(entries), 10)
        self.assertLessEqual(len(entries), 14)
        for entry in entries:
            self.assertEqual(
                validate_starter_entry(entry), [], entry.get("title")
            )

    def test_portuguese_works_come_first(self):
        entries = load_starter_commons()
        self.assertEqual(
            [entry["title"] for entry in entries], EXPECTED_TITLES
        )
        for entry in entries[:5]:
            self.assertTrue(entry["language"].startswith("pt"))

    def test_all_real_works_catalogued_not_bundled(self):
        for entry in load_starter_commons():
            self.assertEqual(
                entry["recording_status"], "catalogued-not-bundled"
            )
            self.assertIn(
                entry["license"], ("public-domain", "CC0", "CC-BY")
            )

    def test_translation_caution_for_ancient_works(self):
        by_title = {e["title"]: e for e in load_starter_commons()}
        for title in ("Meditations", "The Art of War"):
            note = by_title[title]["provenance_note"].lower()
            self.assertIn("translation", note)
            self.assertIn("itself be public-domain", note)

    def test_validator_rejects_bundled_recording(self):
        entry = dict(load_starter_commons()[0])
        entry["recording_status"] = "bundled"
        problems = validate_starter_entry(entry)
        self.assertTrue(any("recording_status" in p for p in problems))

    def test_validator_rejects_unknown_license_and_missing_field(self):
        entry = dict(load_starter_commons()[0])
        entry["license"] = "all-rights-reserved"
        self.assertTrue(validate_starter_entry(entry))

        entry = dict(load_starter_commons()[0])
        del entry["provenance_note"]
        self.assertTrue(validate_starter_entry(entry))

    def test_validator_requires_recording_license_step(self):
        entry = dict(load_starter_commons()[0])
        entry["verification_steps"] = ["Check the text is old enough."]
        problems = validate_starter_entry(entry)
        self.assertTrue(any("recording" in p for p in problems))


class DemoWorkTests(unittest.TestCase):
    def test_manifest_shape(self):
        demo = make_demo_work()
        manifest = demo["manifest"]
        self.assertEqual(
            manifest["title"],
            "VOX Demo — conhecimento que ninguém pode calar",
        )
        self.assertEqual(manifest["license"], "CC0")
        self.assertEqual(manifest["language"], "pt-BR")
        self.assertEqual(len(manifest["chapters"]), 3)
        # Honest labelling: tones, not voice.
        self.assertIn("tons", manifest["description"])

    def test_chunk_hashes_match_chunk_bytes(self):
        demo = make_demo_work()
        chunks = demo["chunks"]
        for chapter in demo["manifest"]["chapters"]:
            rebuilt = b""
            for chunk_hash in chapter["chunk_hashes"]:
                piece = chunks[chunk_hash]
                # Independent oracle: recompute the hash from the bytes.
                self.assertEqual(
                    hashlib.sha256(piece).hexdigest(), chunk_hash
                )
                rebuilt += piece
            self.assertEqual(len(rebuilt), chapter["size_bytes"])

    def test_chapters_are_valid_small_wav(self):
        demo = make_demo_work()
        for chapter in demo["manifest"]["chapters"]:
            audio = b"".join(
                demo["chunks"][h] for h in chapter["chunk_hashes"]
            )
            with wave.open(io.BytesIO(audio), "rb") as wav:
                self.assertEqual(wav.getnchannels(), 1)
                self.assertEqual(wav.getframerate(), 16000)
                self.assertEqual(wav.getsampwidth(), 2)
                frames = wav.getnframes()
            self.assertAlmostEqual(
                frames / 16000, chapter["duration_seconds"], places=3
            )
            self.assertGreaterEqual(chapter["duration_seconds"], 2.0)
            self.assertLessEqual(chapter["duration_seconds"], 3.0)

    def test_transcripts_are_webvtt_and_hash_matches(self):
        demo = make_demo_work()
        for chapter in demo["manifest"]["chapters"]:
            transcript = demo["transcripts"][chapter["id"]]
            self.assertTrue(transcript.startswith("WEBVTT"))
            self.assertIn("-->", transcript)
            self.assertEqual(
                hashlib.sha256(transcript.encode("utf-8")).hexdigest(),
                chapter["transcript_hash"],
            )

    def test_demo_total_size_under_500kb(self):
        demo = make_demo_work()
        total = sum(len(piece) for piece in demo["chunks"].values())
        self.assertLess(total, 500_000)

    def test_determinism(self):
        first = make_demo_work()
        second = make_demo_work()
        self.assertEqual(first["manifest"], second["manifest"])
        self.assertEqual(
            sorted(first["chunks"]), sorted(second["chunks"])
        )
        for chunk_hash, piece in first["chunks"].items():
            self.assertEqual(piece, second["chunks"][chunk_hash])
        self.assertEqual(first["transcripts"], second["transcripts"])


if __name__ == "__main__":
    unittest.main()
