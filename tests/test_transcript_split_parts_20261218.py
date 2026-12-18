"""A transcript is cut with the parts, not a reason to stay whole.

Reproduced before the fix: a long file added with a valid transcript
and splitting ticked answered ``transcript_attached`` and was born as
one chapter, so the works a listener most wants to search -- a long
talk, an audiobook -- were exactly the ones that played only after
the last byte.  The same audio without the text split into four.

The boundary rule, decided here and pinned below: a cue that crosses
a cut belongs to every part it is spoken in, clipped to that part
and rebased to its clock, so no part opens mid-sentence with the
words missing and no part promises a second it does not hold.  A cue
ending exactly at a cut stays before it, one starting exactly there
goes after it, a zero-length cue goes to the part its instant opens,
words past the audio's end are kept in the last part (the whole file
kept them too; a transcript longer than the audio is the adder's
word, never silently trimmed), and a part with no words declares no
transcript at all.  Split parts are rendered deterministically from
the cues, as an SRT conversion already is: words, speaker and times
to the millisecond survive, comments, settings and formatting do
not -- unticking the split still keeps a chosen .vtt byte for byte.

Expected times are hand arithmetic on known cuts (WAV parts of
exactly ten seconds; an MP3 cut at 383 frames of 1,152 samples over
44,100 Hz = 10.004898 s), never this code grading itself.
"""

import hashlib
import io
import json
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

from cypheraudio import network as net
from cypheraudio import transcript as tr
from cypheraudio.network import NetworkError, NetworkService


def wav_bytes(seconds=35, rate=8000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        # Every second differs, so no two parts share a chunk by
        # accident and "only part one here" can be proven.
        handle.writeframes(b"".join(
            struct.pack("<h", (second * 733) % 20000 - 10000) * rate
            for second in range(seconds)))
    return buf.getvalue()


def mp3_book(frames=1600):
    # MPEG-1 Layer III, 128 kbit/s, 44,100 Hz: 417 bytes, 1,152
    # samples a frame, behind an ID3 tag and a Xing header frame.
    def frame(fill=0):
        return b"\xff\xfb\x90\x00" + bytes([fill % 251]) * 413
    head = bytearray(frame())
    head[36:40] = b"Xing"
    struct.pack_into(">III", head, 40, 3, frames + 1, 10 ** 8)
    payload = b"TIT2" + bytes(40)
    return (b"ID3\x03\0\0" + bytes((0, 0, 0, len(payload))) + payload
            + bytes(head)
            + b"".join(frame(i) for i in range(frames))
            + b"TAG" + bytes(125))


def adts_book(frames=2000, length=200):
    header = bytes((0xFF, 0xF1, (1 << 6) | (4 << 2),
                    (2 << 6) | (length >> 11), (length >> 3) & 0xFF,
                    ((length & 7) << 5) | 0x1F, 0xFC))
    return (header + bytes(length - 7)) * frames + b"TAG" + bytes(125)


def vtt(*cues):
    blocks = ["WEBVTT"]
    for start, end, words in cues:
        def clock(s):
            return (f"00:{int(s) // 60:02d}:{int(s) % 60:02d}."
                    f"{round((s - int(s)) * 1000):03d}")
        blocks.append(f"{clock(start)} --> {clock(end)}\n{words}")
    return ("\n\n".join(blocks) + "\n").encode()


def make_service(data_dir):
    return NetworkService(
        data_dir, node_port=0, lan_port=0, sync_interval=3600,
        enable_dht=False, enable_upnp=False, enable_lan=False,
        seed_starter=False)


def small_targets():
    return mock.patch.multiple(
        net, SPLIT_MIN_SECONDS=10.0, SPLIT_MIN_BYTES=1000,
        SPLIT_PART_SECONDS=10.0, SPLIT_PART_BYTES=10 ** 9,
        SPLIT_TAIL_SECONDS=2.0)


class SplitTranscriptTests(unittest.TestCase):
    def test_boundary_rule_exact_bytes(self):
        data = vtt((1, 3, "Primeira."), (8, 10, "Termina no corte."),
                   (9, 12, "Cruza o corte."),
                   (10, 11, "Começa no corte."),
                   (20, 20, "Instante."),
                   (35, 38, "Além do fim."))
        parts = tr.split_transcript(data, [10.0, 10.0, 10.0])
        self.assertEqual(parts, [
            vtt((1, 3, "Primeira."), (8, 10, "Termina no corte."),
                (9, 10, "Cruza o corte.")),
            # The crossing cue opens this part too, clipped; the cue
            # that starts at the cut is only here.
            vtt((0, 2, "Cruza o corte."), (0, 1, "Começa no corte.")),
            # Zero-length at 20 s opens the last part; words past
            # the 30 s audio are kept, rebased, never trimmed away.
            vtt((0, 0, "Instante."), (15, 18, "Além do fim.")),
        ])

    def test_long_cue_empty_part_speaker_and_escaping(self):
        data = ("WEBVTT\n\nNOTE rascunho\n\n"
                "00:00:05.000 --> 00:00:25.000 align:start\n"
                "<v Maria>coração &lt;script&gt; &amp; fim\n"
                .encode())
        parts = tr.split_transcript(data, [10.0, 10.0, 10.0])
        words = "<v Maria>coração &lt;script&gt; &amp; fim"
        self.assertEqual(parts, [vtt((5, 10, words)),
                                 vtt((0, 10, words)),
                                 vtt((0, 5, words))])
        # No words in a part: no transcript declared for it.
        parts = tr.split_transcript(
            vtt((1, 2, "Só aqui."), (21, 22, "E aqui.")),
            [10.0, 10.0, 10.0])
        self.assertEqual([p is None for p in parts],
                         [False, True, False])
        with self.assertRaises(ValueError):
            tr.split_transcript(vtt((1, 2, "x")), [10.0, 0.0])
        with self.assertRaises(ValueError):
            tr.split_transcript(b"not a transcript", [10.0, 10.0])

    def test_uncuttable_transcript_answers_none(self):
        # Rendered part past the one-chunk ceiling: compact clocks
        # in, full clocks out, everything in the first part.
        data = ("WEBVTT\n\n" + "\n\n".join(
            f"00:{i % 10:02d}.000 --> 00:{i % 10:02d}.500\nx"
            for i in range(20)) + "\n").encode()
        with mock.patch.object(tr, "MAX_TRANSCRIPT_BYTES", len(data)):
            self.assertIsNone(tr.split_transcript(data, [10.0, 10.0]))
        # More cue copies than the parser cap (every cue spanning
        # every part) is crafted, not speech: keep the file whole
        # instead of freezing a cheap machine minting copies.
        data = vtt(*[(0, 100, f"fala {i}") for i in range(20)])
        with mock.patch.object(tr, "MAX_CUES", 100):
            self.assertIsNone(
                tr.split_transcript(data, [10.0] * 10))


class IngestTests(unittest.TestCase):
    def add(self, service, root, data, name="livro.wav", **over):
        source = Path(root) / name
        source.write_bytes(data)
        outcome = {}
        with small_targets():
            work_id = service.add_audio(
                source, title="Livro longo", author="Autora",
                license_text="CC0", split_outcome=outcome, **over)
        return work_id, outcome

    def entry(self, service, work_id):
        return next(w for w in service.status()["works"]
                    if w["work_id"] == work_id)

    def test_wav_parts_carry_their_own_words(self):
        with tempfile.TemporaryDirectory() as data_dir:
            service = make_service(Path(data_dir) / "a")
            text = vtt((1, 3, "Primeira fala."),
                       (9, 12, "Cruza a fronteira."),
                       (25, 27, "Fala tardia."))
            work_id, outcome = self.add(service, data_dir, wav_bytes(),
                                        split_long=True,
                                        transcript=text)
            self.assertEqual(outcome, {"requested": True, "parts": 4,
                                       "reason": "split",
                                       "transcript_parts": 3})
            manifest = service._manifest_of(work_id)
            self.assertEqual([c.duration_seconds
                              for c in manifest.chapters],
                             [10.0, 10.0, 10.0, 5.0])
            expected = [vtt((1, 3, "Primeira fala."),
                            (9, 10, "Cruza a fronteira.")),
                        vtt((0, 2, "Cruza a fronteira.")),
                        vtt((5, 7, "Fala tardia.")), None]
            for index, want in enumerate(expected):
                self.assertEqual(service.transcript_bytes(work_id,
                                                          index),
                                 want, index)
                self.assertEqual(
                    manifest.chapters[index].transcript_hash,
                    hashlib.sha256(want).hexdigest() if want else None)
            entry = self.entry(service, work_id)
            self.assertTrue(entry["split_parts"])
            self.assertEqual(entry["transcript_chapters"], [0, 1, 2])

            # The audio cut is the cut without a transcript, chunk
            # for chunk: the words changed no sound.
            plain_id, plain = self.add(service, data_dir, wav_bytes(),
                                       split_long=True)
            self.assertEqual(plain["transcript_parts"], 0)
            self.assertEqual(
                [c.chunk_hashes for c in manifest.chapters],
                [c.chunk_hashes for c in
                 service._manifest_of(plain_id).chapters])

            # A second device with only part one and its words: the
            # unchanged gates play and search that part alone.
            other = make_service(Path(data_dir) / "b")
            other.store.put_manifest(work_id, manifest.to_dict())
            other.own_work_ids.add(work_id)
            first = manifest.chapters[0]
            for chunk in first.chunk_hashes + [first.transcript_hash]:
                other.store.put_chunk(chunk,
                                      service.store.get_chunk(chunk))
            entry = self.entry(other, work_id)
            self.assertEqual(entry["playable_chapters"], [0])
            self.assertEqual(entry["transcript_chapters"], [0])
            self.assertEqual(other.transcript_bytes(work_id, 0),
                             expected[0])
            self.assertIsNone(other.transcript_bytes(work_id, 1))

    def test_srt_is_converted_then_cut(self):
        with tempfile.TemporaryDirectory() as data_dir:
            service = make_service(Path(data_dir) / "a")
            srt = ("1\n00:00:09,500 --> 00:00:11,000\nCruza.\n\n"
                   "2\n00:00:31,000 --> 00:00:33,000\nNo fim.\n"
                   ).encode()
            work_id, outcome = self.add(service, data_dir, wav_bytes(),
                                        split_long=True, transcript=srt)
            self.assertEqual((outcome["reason"], outcome["parts"],
                              outcome["transcript_parts"]),
                             ("split", 4, 3))
            self.assertEqual(service.transcript_bytes(work_id, 0),
                             vtt((9.5, 10, "Cruza.")))
            self.assertEqual(service.transcript_bytes(work_id, 1),
                             vtt((0, 1, "Cruza.")))
            self.assertIsNone(service.transcript_bytes(work_id, 2))
            self.assertEqual(service.transcript_bytes(work_id, 3),
                             vtt((1, 3, "No fim.")))
            self.assertEqual(self.entry(service, work_id)
                             ["transcript_chapters"], [0, 1, 3])

    def test_frame_cuts_rebase_to_the_real_offset(self):
        # MP3 cut at 10.004898 s, ADTS at 10.007800 s (counted
        # samples, see the plan tests): a 9-12 s cue is clipped to
        # the cut to the millisecond and rebased from it, not from
        # the round ten seconds the target asked for.
        with tempfile.TemporaryDirectory() as data_dir:
            service = make_service(Path(data_dir) / "a")
            text = vtt((9, 12, "Cruza."))
            for name, data, cut, rest in (
                    ("livro.mp3", mp3_book(), "00:00:10.005",
                     "00:00:01.995"),
                    ("livro.aac", adts_book(), "00:00:10.008",
                     "00:00:01.992")):
                work_id, outcome = self.add(
                    service, data_dir, data, name=name,
                    split_long=True, transcript=text)
                self.assertEqual(outcome["reason"], "split", name)
                self.assertEqual(
                    service.transcript_bytes(work_id, 0),
                    f"WEBVTT\n\n00:00:09.000 --> {cut}\nCruza.\n"
                    .encode(), name)
                self.assertEqual(
                    service.transcript_bytes(work_id, 1),
                    f"WEBVTT\n\n00:00:00.000 --> {rest}\nCruza.\n"
                    .encode(), name)

    def test_whole_paths_keep_the_chosen_bytes_exactly(self):
        with tempfile.TemporaryDirectory() as data_dir:
            service = make_service(Path(data_dir) / "a")
            chosen = (b"WEBVTT\r\n\r\nNOTE nota\r\n\r\n"
                      b"00:01.000 --> 00:02.000 align:start\r\n"
                      b"Era uma vez.\r\n")
            # Unticked: byte for byte, comments and all.
            work_id, outcome = self.add(service, data_dir, wav_bytes(),
                                        transcript=chosen)
            self.assertEqual((outcome["reason"],
                              outcome["transcript_parts"]),
                             ("whole_by_choice", 1))
            self.assertEqual(service.transcript_bytes(work_id, 0),
                             chosen)
            # Ticked but too short to be worth it: the real reason,
            # not the transcript's name, and the bytes still exact.
            work_id, outcome = self.add(service, data_dir, wav_bytes(3),
                                        split_long=True,
                                        transcript=chosen)
            self.assertEqual((outcome["reason"], outcome["parts"]),
                             ("too_short", 1))
            self.assertEqual(service.transcript_bytes(work_id, 0),
                             chosen)
            self.assertEqual(
                service._manifest_of(work_id).chapters[0].id,
                "capitulo-1")

    def test_identical_part_words_and_a_corrupted_copy_heals(self):
        with tempfile.TemporaryDirectory() as data_dir:
            service = make_service(Path(data_dir) / "a")
            text = vtt((0, 5, "Mesma fala."), (10, 15, "Mesma fala."))
            work_id, outcome = self.add(service, data_dir, wav_bytes(),
                                        split_long=True, transcript=text)
            self.assertEqual(outcome["transcript_parts"], 2)
            chapters = service._manifest_of(work_id).chapters
            self.assertEqual(chapters[0].transcript_hash,
                             chapters[1].transcript_hash)
            self.assertEqual(self.entry(service, work_id)
                             ["transcript_chapters"], [0, 1])
            # A corrupted held copy is healed from the bytes in
            # hand on a re-add, exactly as the whole file's was.
            held = (service.root / "node" / "chunks"
                    / chapters[0].transcript_hash)
            held.write_bytes(b"lixo")
            self.assertIsNone(service.transcript_bytes(work_id, 0))
            source = Path(data_dir) / "livro.wav"
            with small_targets():
                service.add_audio(source, title="Outra vez",
                                  author="Autora", license_text="CC0",
                                  split_long=True, transcript=text)
            self.assertEqual(service.transcript_bytes(work_id, 0),
                             vtt((0, 5, "Mesma fala.")))

    def test_disk_cap_bills_every_part_transcript(self):
        with tempfile.TemporaryDirectory() as data_dir:
            plain = make_service(Path(data_dir) / "a")
            self.add(plain, data_dir, wav_bytes(), split_long=True)
            used = plain._disk_used_bytes()
            # ~160 KB of words spread over the parts: a cap with
            # 5 KB to spare over the plain split must refuse, and
            # store nothing, only if the words are really billed.
            text = vtt(*[(i * 0.17, i * 0.17 + 0.1,
                          f"fala {i} " + "palavra " * 100)
                         for i in range(200)])
            service = make_service(Path(data_dir) / "b")
            with mock.patch.object(net, "MAX_STORE_BYTES", used + 5000):
                with self.assertRaises(NetworkError):
                    self.add(service, data_dir, wav_bytes(),
                             split_long=True, transcript=text)
            self.assertEqual(list(service.store.chunk_hashes()), [])
            self.assertEqual(list(service.store.manifest_ids()), [])

    def test_upload_route_divides_with_a_transcript(self):
        with tempfile.TemporaryDirectory() as data_dir:
            service = make_service(Path(data_dir) / "a")
            text = vtt((9, 12, "Cruza."), (25, 27, "Tardia."))
            body = text + wav_bytes()

            class Handler:
                command = "POST"
                path = ("/api/rede/adicionar-audio?titulo=Livro"
                        "&autor=Autora&licenca=CC0&dividir=1"
                        f"&transcricao_bytes={len(text)}")

                def __init__(self):
                    self.headers = {"Host": "127.0.0.1", "X-VOX": "1",
                                    "Content-Length": str(len(body))}
                    self.rfile = io.BytesIO(body)
                    self.wfile = io.BytesIO()
                    self.code = None

                def send_response(self, code):
                    self.code = code

                def send_header(self, *args):
                    pass

                def end_headers(self):
                    pass

            handler = Handler()
            with small_targets():
                self.assertTrue(net.handle_local_api(service, handler))
            self.assertEqual(handler.code, 200)
            answer = json.loads(handler.wfile.getvalue())
            self.assertEqual(answer["split"],
                             {"requested": True, "parts": 4,
                              "reason": "split",
                              "transcript_parts": 3})
            self.assertEqual(
                service.transcript_bytes(answer["work_id"], 1),
                vtt((0, 2, "Cruza.")))


if __name__ == "__main__":
    unittest.main()
