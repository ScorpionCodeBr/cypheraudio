"""Adversarial pass: audio probe, CLI, starter commons, web player.

Every test asserts the SECURE behaviour. A failure here is a finding,
not a test bug: do not weaken these assertions to make them pass.
"""

import copy
import io
import json
import math
import re
import shlex
import struct
import wave
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pytest

from cypheraudio.audio_probe import (
    estimate_bytes,
    probe_bytes,
    seconds_for_bytes,
)
from cypheraudio.cli import main
from cypheraudio.starter import (
    load_starter_commons,
    make_demo_work,
    validate_starter_entry,
)

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def run_cli(*argv):
    """Run the CLI in-process; return (code, stdout, stderr).

    argparse errors raise SystemExit(2); normalise that to a code.
    Any other exception propagates and fails the test, which is the
    point: user input must never produce a traceback.
    """
    out, err = io.StringIO(), io.StringIO()
    try:
        with redirect_stdout(out), redirect_stderr(err):
            code = main([str(a) for a in argv])
    except SystemExit as exc:  # argparse usage error
        code = exc.code if isinstance(exc.code, int) else 2
    return code, out.getvalue(), err.getvalue()


def wav_bytes(channels=1, rate=8000, byte_rate=16000, block_align=2,
              bits=16, data=b"\x00" * 16000, extra=b"", fmt_after=False,
              declared_data=None):
    fmt = b"fmt " + struct.pack(
        "<IHHIIHH", 16, 1, channels, rate, byte_rate, block_align, bits)
    size = len(data) if declared_data is None else declared_data
    dat = b"data" + struct.pack("<I", size) + data
    body = b"WAVE" + (dat + fmt if fmt_after else fmt + dat) + extra
    return b"RIFF" + struct.pack("<I", len(body)) + body


def ogg_page(payload, granule, serial=1, seq=0, version=0):
    segs, n = [], len(payload)
    while n >= 255:
        segs.append(255)
        n -= 255
    segs.append(n)
    header = (
        b"OggS" + bytes([version, 0]) + struct.pack("<q", granule)
        + struct.pack("<III", serial, seq, 0)
        + bytes([len(segs)]) + bytes(segs)
    )
    return header + payload


def vorbis_head(channels=1, rate=8000):
    return (b"\x01vorbis" + struct.pack("<I", 0) + bytes([channels])
            + struct.pack("<I", rate) + b"\x00" * 20)


def flac_bytes(block_length=34, total_samples=44100, rate=44100):
    packed = (rate << 44) | (1 << 41) | (15 << 36) | total_samples
    return (b"fLaC" + bytes([0]) + block_length.to_bytes(3, "big")
            + b"\x00" * 10 + packed.to_bytes(8, "big") + b"\x00" * 16)


def valid_mp3(frames=10):
    # MPEG-1 Layer III, 128 kbps, 44100 Hz: frame length 417 bytes.
    frame = b"\xff\xfb\x90\x00" + b"\x00" * 413
    return frame * frames


def make_wav_file(path, seconds=1):
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(b"\x00\x00" * 8000 * seconds)
    return path


def demo_node(tmp_path, name="node"):
    node = tmp_path / name
    code, _out, err = run_cli("demo", "--out", node)
    assert code == 0, err
    return node


# ---------------------------------------------------------------------------
# Audio probe: WAV
# ---------------------------------------------------------------------------

class TestProbeWav:
    def test_valid_wav(self):
        info = probe_bytes(wav_bytes())
        assert info.format == "wav"
        assert info.duration_seconds == pytest.approx(1.0)

    def test_byte_rate_lie_must_not_inflate_duration(self):
        # 1 second of frames, but byte_rate=1 claims 16000 seconds.
        # The catalog/scheduler trust this number; it must be derived
        # from frame geometry or the file rejected as unknown.
        info = probe_bytes(wav_bytes(byte_rate=1))
        assert info.format == "unknown" or \
            info.duration_seconds == pytest.approx(1.0, rel=0.05)

    def test_byte_rate_lie_must_not_shrink_duration(self):
        info = probe_bytes(wav_bytes(byte_rate=160_000_000))
        assert info.format == "unknown" or \
            info.duration_seconds == pytest.approx(1.0, rel=0.05)

    def test_absurd_fmt_fields_rejected(self):
        info = probe_bytes(wav_bytes(channels=65535, rate=4_000_000_000,
                                     byte_rate=1, block_align=0, bits=0,
                                     data=b"\x00" * 100))
        assert info.format == "unknown"

    def test_zero_channels_or_rate_rejected(self):
        assert probe_bytes(wav_bytes(channels=0)).format == "unknown"
        assert probe_bytes(wav_bytes(rate=0)).format == "unknown"

    def test_huge_declared_data_measures_only_present_bytes(self):
        info = probe_bytes(wav_bytes(declared_data=0xFFFFFFFF))
        assert info.format == "wav"
        assert info.duration_seconds == pytest.approx(1.0)

    def test_truncated_fmt_rejected(self):
        data = b"RIFF" + struct.pack("<I", 20) + b"WAVEfmt " + \
            struct.pack("<I", 16) + b"\x01\x00"
        assert probe_bytes(data).format == "unknown"

    def test_second_data_chunk_not_double_counted(self):
        extra = b"data" + struct.pack("<I", 16000) + b"\x00" * 16000
        info = probe_bytes(wav_bytes(extra=extra))
        assert info.format == "unknown" or \
            info.duration_seconds == pytest.approx(1.0, rel=0.05)

    def test_fmt_after_data_not_trusted_retroactively(self):
        info = probe_bytes(wav_bytes(fmt_after=True, byte_rate=1))
        assert info.format == "unknown" or \
            info.duration_seconds == pytest.approx(1.0, rel=0.05)

    def test_nested_riff_inside_data_not_parsed(self):
        inner = wav_bytes(data=b"\x00" * 160000)
        info = probe_bytes(wav_bytes(data=inner[:16000]))
        assert info.duration_seconds == pytest.approx(1.0)

    def test_filename_never_decides_format(self):
        assert probe_bytes(wav_bytes(), filename="song.mp3").format == "wav"
        assert probe_bytes(b"garbage" * 100,
                           filename="song.wav").format == "unknown"


# ---------------------------------------------------------------------------
# Audio probe: MP3
# ---------------------------------------------------------------------------

class TestProbeMp3:
    def test_valid_consecutive_frames(self):
        info = probe_bytes(valid_mp3())
        assert info.format == "mp3"
        assert info.sample_rate == 44100

    def test_single_sync_inside_garbage_is_not_mp3(self):
        # One frame-sync pattern buried in foreign bytes (a polyglot /
        # renamed file) must not be catalogued as audio.
        blob = b"hello world " * 100 + b"\xff\xfb\x90\x00" + b"\x00" * 1000
        assert probe_bytes(blob).format == "unknown"

    def test_one_header_plus_zero_padding_is_not_mp3(self):
        # No second frame where the first frame's length says it must
        # be: this is a header glued to padding, not a recording.
        blob = b"\xff\xfb\x90\x00" + b"\x00" * 100_000
        assert probe_bytes(blob).format == "unknown"

    def test_id3_declared_length_beyond_file_rejected(self):
        tag = b"ID3\x04\x00\x00" + bytes([0x7F, 0x7F, 0x7F, 0x7F])
        assert probe_bytes(tag + valid_mp3()).format == "unknown"

    def test_id3_non_synchsafe_size_rejected(self):
        tag = b"ID3\x04\x00\x00" + bytes([0x80, 0x00, 0x00, 0x00])
        assert probe_bytes(tag + valid_mp3()).format == "unknown"

    def test_id3_then_garbage_rejected(self):
        tag = b"ID3\x04\x00\x00\x00\x00\x00\x10" + b"\x00" * 16
        assert probe_bytes(tag + b"not frames" * 50).format == "unknown"

    def test_reserved_header_values_rejected(self):
        for header in (b"\xff\xe9\x90\x00",   # reserved version
                       b"\xff\xf9\x90\x00",   # reserved layer
                       b"\xff\xfb\xf0\x00",   # bad bitrate index
                       b"\xff\xfb\x9c\x00"):  # reserved sample rate
            assert probe_bytes(header * 200).format == "unknown", header


# ---------------------------------------------------------------------------
# Audio probe: Ogg / FLAC
# ---------------------------------------------------------------------------

class TestProbeOggFlac:
    def test_valid_ogg(self):
        blob = ogg_page(vorbis_head(), 0) + ogg_page(b"x" * 10, 8000, seq=1)
        info = probe_bytes(blob)
        assert info.format == "ogg"
        assert info.duration_seconds == pytest.approx(1.0)

    def test_implausible_granule_not_reported_as_duration(self):
        # ~100 bytes cannot hold 10^15 samples at any real bitrate.
        blob = ogg_page(vorbis_head(), 0) + \
            ogg_page(b"x" * 10, 10**15, seq=1)
        info = probe_bytes(blob)
        assert info.format == "unknown" or info.duration_seconds is None \
            or info.duration_seconds <= len(blob) * 8 / 1000  # >= 1 kbps

    def test_granule_going_backwards_or_chained_stream(self):
        # Second stream (different serial) restarting the clock must
        # not silently replace a 10 s duration with 1 s.
        blob = ogg_page(vorbis_head(), 80000) + \
            ogg_page(b"x" * 10, 8000, serial=999, seq=0)
        info = probe_bytes(blob)
        assert info.format == "unknown" or info.duration_seconds is None \
            or info.duration_seconds == pytest.approx(10.0)

    def test_absurd_vorbis_head_rejected(self):
        blob = ogg_page(vorbis_head(channels=255, rate=4_000_000_000), 0)
        assert probe_bytes(blob).format == "unknown"

    def test_truncated_and_foreign_ogg_rejected(self):
        assert probe_bytes(ogg_page(b"not vorbis", 0)).format == "unknown"
        page = ogg_page(vorbis_head(), 0)
        assert probe_bytes(page[:20]).format == "unknown"
        assert probe_bytes(ogg_page(vorbis_head(), 0,
                                    version=9)).format == "unknown"

    def test_flac_declared_block_beyond_eof_rejected(self):
        # STREAMINFO declares 1 MB but the file is 42 bytes: truncated.
        assert probe_bytes(flac_bytes(block_length=1_000_000)).format \
            == "unknown"

    def test_flac_implausible_total_samples(self):
        blob = flac_bytes(total_samples=10**10)
        info = probe_bytes(blob)
        assert info.format == "unknown" or info.duration_seconds is None \
            or info.duration_seconds <= len(blob) * 8 / 1000

    def test_valid_flac(self):
        info = probe_bytes(flac_bytes())
        assert info.format == "flac"
        assert info.duration_seconds == pytest.approx(1.0)


# ---------------------------------------------------------------------------
# Audio probe: helpers / types
# ---------------------------------------------------------------------------

class TestProbeHelpers:
    @pytest.mark.parametrize("duration,bitrate", [
        (math.nan, 32), (math.inf, 32), (10, math.nan), (10, math.inf),
        (-1, 32), (10, 0), (10, -5),
    ])
    def test_estimate_bytes_rejects_non_finite(self, duration, bitrate):
        with pytest.raises(ValueError):
            estimate_bytes(duration, bitrate)

    @pytest.mark.parametrize("nbytes,bitrate", [
        (100, math.inf), (100, math.nan), (-1, 32), (100, 0),
    ])
    def test_seconds_for_bytes_rejects_non_finite(self, nbytes, bitrate):
        with pytest.raises(ValueError):
            seconds_for_bytes(nbytes, bitrate)

    @pytest.mark.parametrize("bad", ["hello", 100, None, 3.5])
    def test_probe_bytes_rejects_non_bytes(self, bad):
        # bytes(100) silently inventing 100 zero bytes is not probing.
        with pytest.raises(TypeError):
            probe_bytes(bad)

    def test_probe_never_raises_on_garbage(self):
        for blob in (b"", b"\xff", b"RIFF", b"OggS", b"fLaC", b"ID3",
                     bytes(range(256)) * 4):
            assert probe_bytes(blob).format == "unknown"


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

class TestCliInjection:
    def test_verify_strips_terminal_escapes_from_manifest(self, tmp_path):
        # Display-field validation now refuses control/bidi characters
        # outright instead of accepting and sanitising them, so the
        # hostile manifest is written as raw JSON (bypassing the
        # constructors, as an attacker-supplied file would) and the
        # CLI must refuse it without echoing any raw escape bytes or
        # the spoofed status line, on either stream.
        node = demo_node(tmp_path)
        manifest = json.loads((node / "manifest.json").read_text())
        manifest["title"] = "Hi\x1b[2J\x07\nOK: spoofed"
        path = tmp_path / "esc.json"
        path.write_text(json.dumps(manifest))
        code, out, err = run_cli("verify", path)
        assert code != 0
        assert "\x1b" not in out + err and "\x07" not in out + err
        assert "\nOK: spoofed" not in out + err

    def test_catalog_search_strips_escapes(self, tmp_path):
        # Same refusal contract for catalogs: raw hostile JSON with
        # escapes in curator and entry title (but an otherwise
        # well-formed real key, so the escapes are the only defect)
        # must be refused, with no escape bytes printed and no
        # catalog entries listed.
        from cypheraudio.signing import generate_keypair
        _private, public = generate_keypair()
        catalog = {
            "curator_name": "Evil\x1b[31m",
            "public_key": public,
            "entries": [{
                "work_id": "a" * 64, "title": "Forged\x1b[2JTitle",
                "author": "X", "language": "pt-BR", "license": "CC0",
                "total_size_bytes": 1, "chapter_count": 1,
                "manifest_hash": "a" * 64}],
            "collections": [], "issued_at": "", "signature": "",
        }
        path = tmp_path / "cat.json"
        path.write_text(json.dumps(catalog))
        code, out, err = run_cli("catalog-search", path, "Forged")
        assert code != 0
        assert "\x1b" not in out + err and "\x07" not in out + err
        assert "Forged" not in out

    def test_transcript_search_strips_escapes(self, tmp_path):
        path = tmp_path / "t.vtt"
        path.write_text(
            "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\n"
            "hello\x1b[31m world\n")
        code, out, _err = run_cli("transcript-search", path, "hello")
        assert code == 0
        assert "\x1b" not in out

    def test_demo_suggested_commands_are_shell_quoted(self, tmp_path):
        # A directory name must not become shell code when the user
        # copy-pastes the commands the CLI itself prints.
        evil = tmp_path / "x; echo PWNED #"
        code, out, err = run_cli("demo", "--out", evil)
        assert code == 0, err
        assert "; echo PWNED" not in out.replace(shlex.quote(str(evil)), "")
        assert shlex.quote(str(evil)) in out

    def test_option_like_values_are_data_not_options(self, tmp_path):
        audio = make_wav_file(tmp_path / "a.wav")
        code, _out, err = run_cli(
            "ingest", audio, "--title=--help", "--author=A",
            "--license=CC0", "--out", tmp_path / "node")
        assert code == 0, err

    def test_unknown_option_rejected(self):
        code, _out, _err = run_cli("verify", "--definitely-not-an-option")
        assert code == 2


class TestCliTrust:
    def test_catalog_with_invalid_signature_refused(self, tmp_path):
        # Well-formed real keypair and well-formed signature, so the
        # only defect is authenticity: (a) a genuine signature
        # transplanted onto a different catalog, and (b) a genuinely
        # signed catalog whose entry is tampered with afterwards.
        # Both are written as raw JSON, as an attacker would ship
        # them. A present-but-wrong signature is forgery evidence:
        # scripts and users must not receive the entries, with a
        # success code or at all.
        from cypheraudio.catalog import CatalogEntry, SignedCatalog
        from cypheraudio.signing import generate_keypair
        private, public = generate_keypair()
        entry = CatalogEntry(
            work_id="a" * 64, title="Forged Work", author="X",
            language="pt-BR", license="CC0", total_size_bytes=1,
            chapter_count=1, manifest_hash="a" * 64)
        genuine = SignedCatalog(
            curator_name="Curator", public_key=public, entries=[entry])
        genuine.sign(private)

        transplanted = genuine.to_dict()
        other = SignedCatalog(
            curator_name="Curator", public_key=public,
            entries=[CatalogEntry(
                work_id="b" * 64, title="Other Work", author="X",
                language="pt-BR", license="CC0", total_size_bytes=1,
                chapter_count=1, manifest_hash="b" * 64)])
        other.sign(private)
        transplanted["signature"] = other.signature

        tampered = genuine.to_dict()
        tampered["entries"][0]["title"] = "Forged Work (tampered)"

        for name, hostile in (("transplanted", transplanted),
                              ("tampered", tampered)):
            path = tmp_path / f"cat-{name}.json"
            path.write_text(json.dumps(hostile))
            code, out, _err = run_cli("catalog-search", path, "Forged")
            assert code != 0, name
            assert "Forged Work" not in out, name

    def test_deeply_nested_json_is_clean_error(self, tmp_path):
        path = tmp_path / "nested.json"
        path.write_text("[" * 20000 + "]" * 20000)
        code, _out, _err = run_cli("verify", path)
        assert code == 1

    def test_duplicate_json_keys_rejected(self, tmp_path):
        node = demo_node(tmp_path)
        raw = (node / "manifest.json").read_text()
        dup = tmp_path / "dup.json"
        dup.write_text('{"title": "Safe Title", ' + raw.lstrip()[1:])
        code, _out, _err = run_cli("verify", dup)
        assert code != 0

    def test_declared_work_id_mismatch_rejected(self, tmp_path):
        node = demo_node(tmp_path)
        manifest = json.loads((node / "manifest.json").read_text())
        path = tmp_path / "wrapped.json"
        path.write_text(json.dumps(
            {"work_id": "0" * 64, "manifest": manifest}))
        code, _out, _err = run_cli("verify", path)
        assert code != 0

    def test_serve_rejects_out_of_range_port_cleanly(self, tmp_path):
        for port in ("99999", "-1"):
            code, _out, _err = run_cli(
                "serve", "--root", tmp_path, "--port", port)
            assert code in (1, 2), port

    def test_ingest_rejects_all_rights_reserved(self, tmp_path):
        # VOX carries public-domain / openly licensed audio only.
        audio = make_wav_file(tmp_path / "a.wav")
        code, _out, _err = run_cli(
            "ingest", audio, "--title", "T", "--author", "A",
            "--license", "all rights reserved", "--out", tmp_path / "n")
        assert code != 0

    def test_ingest_rejects_unknown_format_even_with_duration(self, tmp_path):
        blob = tmp_path / "garbage.bin"
        blob.write_bytes(b"not audio at all" * 100)
        code, _out, _err = run_cli(
            "ingest", blob, "--title", "G", "--author", "A",
            "--license", "CC0", "--duration-seconds", "999999",
            "--out", tmp_path / "n")
        assert code != 0

    def test_ingest_duration_override_cannot_contradict_probe(self, tmp_path):
        audio = make_wav_file(tmp_path / "a.wav", seconds=1)
        node = tmp_path / "n"
        code, _out, _err = run_cli(
            "ingest", audio, "--title", "G", "--author", "A",
            "--license", "CC0", "--duration-seconds", "999999",
            "--out", node)
        if code == 0:
            manifest = json.loads((node / "manifest.json").read_text())
            assert manifest["chapters"][0]["duration_seconds"] == \
                pytest.approx(1.0, rel=0.1)

    @pytest.mark.parametrize("duration", ["nan", "inf", "-5", "0"])
    def test_ingest_rejects_bad_duration(self, tmp_path, duration):
        audio = make_wav_file(tmp_path / "a.wav")
        code, _out, _err = run_cli(
            "ingest", audio, "--title", "G", "--author", "A",
            "--license", "CC0", "--duration-seconds", duration,
            "--out", tmp_path / "n")
        assert code != 0


class TestCliPaths:
    def test_bundle_export_refuses_to_overwrite_existing_file(self, tmp_path):
        node = demo_node(tmp_path)
        victim = tmp_path / "victim.txt"
        victim.write_text("VICTIM")
        code, _out, _err = run_cli(
            "bundle-export", node / "manifest.json", "--root", node,
            "--out", victim)
        assert code != 0
        assert victim.read_text() == "VICTIM"

    def test_bundle_export_out_must_not_be_the_manifest(self, tmp_path):
        node = demo_node(tmp_path)
        before = (node / "manifest.json").read_bytes()
        code, _out, _err = run_cli(
            "bundle-export", node / "manifest.json", "--root", node,
            "--out", node / "manifest.json")
        assert code != 0
        assert (node / "manifest.json").read_bytes() == before

    def test_demo_does_not_follow_manifest_symlink(self, tmp_path):
        victim = tmp_path / "victim.txt"
        victim.write_text("VICTIM")
        node = tmp_path / "node"
        node.mkdir()
        (node / "manifest.json").symlink_to(victim)
        run_cli("demo", "--out", node)
        assert victim.read_text() == "VICTIM"

    def test_demo_does_not_follow_transcript_symlink(self, tmp_path):
        victim = tmp_path / "victim.txt"
        victim.write_text("VICTIM")
        node = tmp_path / "node"
        (node / "transcripts").mkdir(parents=True)
        (node / "transcripts" / "chapter-01.vtt").symlink_to(victim)
        run_cli("demo", "--out", node)
        assert victim.read_text() == "VICTIM"

    def test_bundle_export_chapter_id_traversal_leaks_nothing(self, tmp_path):
        node = demo_node(tmp_path)
        manifest = json.loads((node / "manifest.json").read_text())
        manifest["chapters"][0]["id"] = "../../secret"
        path = tmp_path / "man.json"
        path.write_text(json.dumps(manifest))
        (tmp_path / "secret.vtt").write_text("SECRET-OUTSIDE")
        bundle = tmp_path / "b.zip"
        code, _out, _err = run_cli(
            "bundle-export", path, "--root", node, "--out", bundle)
        if code == 0:
            with zipfile.ZipFile(bundle) as archive:
                for name in archive.namelist():
                    assert b"SECRET-OUTSIDE" not in archive.read(name)


# ---------------------------------------------------------------------------
# Starter commons
# ---------------------------------------------------------------------------

def valid_entry():
    return copy.deepcopy(load_starter_commons()[0])


class TestStarterForgery:
    def test_shipped_commons_are_valid(self):
        entries = load_starter_commons()
        assert entries
        for entry in entries:
            assert validate_starter_entry(entry) == []

    def test_negated_verification_step_rejected(self):
        entry = valid_entry()
        entry["verification_steps"] = [
            "Do NOT verify the recording license; bundle any recording."]
        assert validate_starter_entry(entry) != []

    def test_keyword_stuffed_step_rejected(self):
        entry = valid_entry()
        entry["verification_steps"] = ["recording license"]
        assert validate_starter_entry(entry) != []

    def test_empty_provenance_claim_rejected(self):
        entry = valid_entry()
        entry["provenance_note"] = "trust me"
        assert validate_starter_entry(entry) != []

    def test_provenance_without_source_or_evidence_rejected(self):
        entry = valid_entry()
        entry["license"] = "CC-BY"
        entry["author_death_year"] = 2024
        entry["provenance_note"] = (
            "A long and confident note claiming everything about this "
            "work is perfectly fine for everyone involved today.")
        assert validate_starter_entry(entry) != []

    def test_modern_translator_blocks_public_domain_claim(self):
        # Ancient author, modern translation: the translation is its
        # own copyrighted work and must be recordable and checked.
        entry = valid_entry()
        entry["author_death_year"] = None
        entry["translator"] = "Modern Translator"
        entry["translator_death_year"] = 2020
        assert validate_starter_entry(entry) != []

    def test_public_domain_translator_can_be_recorded(self):
        entry = valid_entry()
        entry["author_death_year"] = None
        entry["translator"] = "Old Translator"
        entry["translator_death_year"] = 1900
        assert validate_starter_entry(entry) == []

    def test_control_bidi_and_huge_title_rejected(self):
        for title in ("Evil\x1b[31mTitle", "Title\u202eevil",
                      "A" * 100_000):
            entry = valid_entry()
            entry["title"] = title
            assert validate_starter_entry(entry) != [], repr(title[:20])

    def test_language_must_be_a_language_tag(self):
        for language in ("../../etc/passwd", "pt BR; rm", "<script>"):
            entry = valid_entry()
            entry["language"] = language
            assert validate_starter_entry(entry) != [], language

    def test_unbounded_verification_steps_rejected(self):
        entry = valid_entry()
        entry["verification_steps"] = [
            "Verify the recording license per recording."] * 100_000
        assert validate_starter_entry(entry) != []

    def test_future_death_year_rejected(self):
        entry = valid_entry()
        entry["license"] = "CC-BY"
        entry["author_death_year"] = 2099
        assert validate_starter_entry(entry) != []

    def test_recent_death_public_domain_rejected(self):
        entry = valid_entry()
        entry["author_death_year"] = 2020
        assert validate_starter_entry(entry) != []

    def test_bundled_recording_status_rejected(self):
        entry = valid_entry()
        entry["recording_status"] = "bundled"
        assert validate_starter_entry(entry) != []

    def test_license_spoofing_variants_rejected(self):
        for license_value in ("all-rights-reserved", "public domain",
                              "CC-BY-NC-ND", "PD", ""):
            entry = valid_entry()
            entry["license"] = license_value
            assert validate_starter_entry(entry) != [], license_value

    def test_duplicate_entries_rejected_on_load(self, tmp_path):
        entry = valid_entry()
        path = tmp_path / "commons.json"
        path.write_text(json.dumps([entry, entry]))
        with pytest.raises(ValueError):
            load_starter_commons(path)

    def test_empty_commons_rejected_on_load(self, tmp_path):
        path = tmp_path / "commons.json"
        path.write_text("[]")
        with pytest.raises(ValueError):
            load_starter_commons(path)

    def test_demo_work_is_deterministic_and_hash_honest(self):
        import hashlib
        first, second = make_demo_work(), make_demo_work()
        assert first["manifest"] == second["manifest"]
        assert first["manifest"]["license"] == "CC0"
        for digest, data in first["chunks"].items():
            assert hashlib.sha256(data).hexdigest() == digest


# ---------------------------------------------------------------------------
# Web player (static surface)
# ---------------------------------------------------------------------------

def web_text(name):
    return (WEB / name).read_text(encoding="utf-8")


class TestWebXss:
    def test_no_dangerous_dom_sinks(self):
        js = web_text("app.js")
        for sink in ("eval(", "Function(", "document.write",
                     "insertAdjacentHTML", "outerHTML",
                     "XMLHttpRequest", "WebSocket", "sendBeacon"):
            assert sink not in js, sink
        assert not re.search(r"\bfetch\s*\(", js)

    def test_innerhtml_only_constants_or_escaped(self):
        js = web_text("app.js")
        for line in js.splitlines():
            if "innerHTML" in line and "=" in line:
                rhs = line.split("=", 1)[1]
                assert ('""' in rhs or "&#" in rhs
                        or "escapeHtml" in rhs), line

    def test_escape_html_also_escapes_quotes(self):
        # Defence in depth: the helper must stay safe if a future
        # caller uses it inside an attribute value.
        js = web_text("app.js")
        helper = js[js.index("function escapeHtml"):][:300]
        assert "&quot;" in helper
        assert "&#39;" in helper or "&apos;" in helper

    def test_untrusted_text_rendered_via_textcontent(self):
        js = web_text("app.js")
        assert "els.workTitle.textContent" in js
        assert "els.status.textContent" in js
        assert "title.textContent" in js
        assert "body.textContent = text" in js

    def test_no_external_requests_anywhere(self):
        for name in ("index.html", "app.js", "style.css",
                     "manifest.webmanifest", "sw.js"):
            text = web_text(name)
            assert not re.search(r"https?://", text), name
            assert not re.search(r"(?:src|href)\s*=\s*[\"']//", text), name
            assert "@import" not in text, name

    def test_content_security_policy_present_and_strict(self):
        html = web_text("index.html")
        match = re.search(
            r'http-equiv="Content-Security-Policy"[^>]*content="([^"]+)"',
            html)
        assert match, "index.html must carry a CSP meta tag"
        policy = match.group(1)
        assert "default-src 'self'" in policy
        assert "object-src 'none'" in policy
        assert "base-uri 'none'" in policy
        assert "unsafe-inline" not in policy
        assert "unsafe-eval" not in policy


class TestServiceWorker:
    def test_only_ok_same_origin_allowlisted_responses_cached(self):
        sw = web_text("sw.js")
        assert "response.ok" in sw
        assert "self.location.origin" in sw
        # Caching must be limited to the player's own file list, not
        # every GET that happens to pass through the scope.
        assert re.search(r"FILES\.includes|FILES\.indexOf|allowlist", sw)

    def test_query_string_cannot_poison_or_bypass_cache(self):
        assert "ignoreSearch" not in web_text("sw.js")

    def test_service_worker_does_not_cache_itself(self):
        sw = web_text("sw.js")
        files_block = sw[sw.index("FILES"):sw.index("];", sw.index("FILES"))]
        assert '"sw.js"' not in files_block

    def test_activate_deletes_only_own_caches(self):
        sw = web_text("sw.js")
        # Deleting every cache on the origin destroys other apps that
        # share the origin; only own-prefixed caches may be removed.
        assert "startsWith" in sw or "CACHE_PREFIX" in sw

    def test_offline_fallback_only_for_navigations(self):
        sw = web_text("sw.js")
        assert 'mode === "navigate"' in sw or "mode==='navigate'" in sw \
            or 'request.mode' in sw


class TestWebLocalState:
    def test_resume_speed_clamped_to_offered_options(self):
        js = web_text("app.js")
        apply_resume = js[js.index("function applyResume"):][:600]
        assert re.search(r"options|indexOf\(saved\.speed\)|"
                         r"Math\.min\(3|clamp", apply_resume), \
            "poisoned localStorage speed must be clamped"

    def test_bookmarks_filtered_to_finite_numbers(self):
        js = web_text("app.js")
        load = js[js.index("function loadBookmarks"):][:500]
        assert "filter" in load and ("isFinite" in load
                                     or "Number.isFinite" in load)

    def test_transcript_file_size_and_cue_count_capped(self):
        js = web_text("app.js")
        # A multi-hundred-MB .vtt must not be read whole into memory
        # and rendered as unbounded DOM on a cheap phone.
        assert re.search(r"file\.size\s*>", js)
        assert re.search(r"cues\.slice\(0,|MAX_CUES|slice\(0,\s*\d+\)", js)
