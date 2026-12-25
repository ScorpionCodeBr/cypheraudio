"""Cycle 47: a download never fails after downloading everything.

Reproduced on 1.6.38 before the fix, tight cap, real service: a
128,088-byte two-chapter work with 192,132 bytes free fitted by
blocks, fetched 16/16 blocks (128,088 bytes over the wire),
materialized half the playable copy and died with a sentence that
also accused the declared size, which was true. The blocks stayed
occupying the shelf, nothing was pinned, and trying again repeated
the ending. The prune and the reservation counted blocks alone;
the playable copy asked for room only at the end. Bundle and
add-by-hand already counted both sides -- the download was the
forgotten path.

Now one reservation, claimed before the first block, holds the
missing blocks plus the playable copy not yet here (the manifest
is stored and billed by its own fetch; transcripts are optional
words of unknown size and claim their own room, so they can never
be why the audio fails). What cannot fit -- even after the
unpinned works that may leave -- is refused first, coded, with
the sizes named, evicting nobody and downloading nothing. The
honest price, decided with numbers: a work that never fits whole
no longer gives the accidental partial listening the old ending
gave (400 MB of audio needs about 800 MB; with 500 MB free the old
path spent the 400 and then failed, the new one says so at zero
bytes). Whenever a download does start, the early chapter is
guaranteed instead of lucky: it materializes inside the room its
own download holds.

Also the hostile zip of cycle 46: duplicate names were counted
quadratically and the refusal ran to some 150,000 characters. One
linear pass, same refusals, bounded words.

Oracles are the real bytes on disk, the blocks a fetcher was really
asked for, and the real cap. The only substitutions are the peer
side of a chunk fetch, the cap's size, and pauses inside real
calls. Synthetic audio, labelled.
"""

import hashlib
import io
import math
import re
import shutil
import struct
import subprocess
import tempfile
import threading
import unittest
import wave
import zipfile
from pathlib import Path
from unittest import mock

from cypheraudio import bundle
from cypheraudio import network as net
from cypheraudio.manifest import Chapter, WorkManifest
from cypheraudio.network import NetworkError, NetworkService

ROOT = Path(__file__).resolve().parent.parent


def make_service(data_dir):
    service = NetworkService(
        data_dir, node_port=0, lan_port=0, sync_interval=3600,
        enable_dht=False, enable_upnp=False, enable_lan=False,
        seed_starter=False)
    service.config["enabled"] = True
    return service


def tone_bytes(seconds=4, freq=440):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(b"".join(
            struct.pack("<h", int(8000 * math.sin(i * freq / 8000)))
            for i in range(8000 * seconds)))
    return buf.getvalue()


def real_work(service, title, freqs=(440, 660), transcript=None):
    """Real WAV chapters, chunked honestly, blocks with a peer."""
    chapters, blobs, raws = [], {}, []
    for index, freq in enumerate(freqs):
        raw = tone_bytes(freq=freq)
        raws.append(raw)
        hashes = []
        for start in range(0, len(raw), 8192):
            blob = raw[start:start + 8192]
            digest = hashlib.sha256(blob).hexdigest()
            hashes.append(digest)
            blobs[digest] = blob
        words = None
        if transcript is not None and index == 0:
            words = hashlib.sha256(transcript).hexdigest()
            blobs[words] = transcript
        chapters.append(Chapter(
            id=f"c{index}", title=f"Cap {index + 1}",
            start_seconds=index * 4, duration_seconds=4,
            chunk_hashes=hashes, size_bytes=len(raw),
            language="pt-BR", transcript_hash=words))
    manifest = WorkManifest(
        title=title, author="Autora", language="pt-BR", license="CC0",
        chapters=chapters, created_at="")
    service.store.put_manifest(manifest.work_id, manifest.to_dict())
    return manifest, blobs, raws


def serve(service, *blob_maps):
    blobs = {}
    for held in blob_maps:
        blobs.update(held)
    asked = []
    service._fetch_chunk_anywhere = \
        lambda digest, wid, records: asked.append((wid, digest)) \
        or blobs[digest]
    return asked


def audio_files(service, work_id):
    folder = service.audio_dir / work_id
    return sorted(p for p in folder.rglob("*") if p.is_file()
                  and not p.name.startswith(".")) \
        if folder.is_dir() else []


class RefusedBeforeTheFirstBlock(unittest.TestCase):
    def test_no_room_downloads_nothing_and_names_the_sizes(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs, _ = real_work(service, "Grande")
            asked = serve(service, blobs)
            total = manifest.total_size_bytes
            used = service._disk_used_bytes()
            # Blocks fit with room to spare; blocks plus the copy
            # that plays do not -- the old ending, exactly.
            cap = used + total + total // 2
            with mock.patch.object(net, "MAX_STORE_BYTES", cap):
                with self.assertRaises(NetworkError) as caught:
                    service.download_work(manifest.work_id)
                state = service.status()["downloads"][manifest.work_id]
            self.assertEqual(asked, [])  # not one byte over the wire
            self.assertEqual(caught.exception.code, "download_no_space")
            self.assertEqual(caught.exception.params,
                             (2 * total, total + total // 2))
            words = str(caught.exception)
            self.assertIn("Nada foi baixado", words)
            self.assertIn("cópia que toca", words)
            self.assertNotIn("não confere", words)  # the size was true
            self.assertEqual(state["error_code"], "download_no_space")
            self.assertEqual(state["error_params"],
                             [2 * total, total + total // 2])
            self.assertEqual(service._disk_used_bytes(), used)
            self.assertEqual(service._disk_status()["reserved_bytes"], 0)
            self.assertEqual(audio_files(service, manifest.work_id), [])

    def test_a_work_that_cannot_fit_evicts_nobody(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            small, small_blobs, _ = real_work(
                service, "Pequena", freqs=(330,))
            big, big_blobs, _ = real_work(service, "Grande")
            asked = serve(service, small_blobs, big_blobs)
            service.download_work(small.work_id)
            service.set_pinned(small.work_id, False)  # may leave
            asked.clear()
            used = service._disk_used_bytes()
            # Even evicting the small work whole, the big one cannot
            # fit both sides: nobody leaves for a download that
            # still refuses.
            with mock.patch.object(net, "MAX_STORE_BYTES", used + 1000):
                with self.assertRaises(NetworkError) as caught:
                    service.download_work(big.work_id)
            self.assertEqual(caught.exception.code, "download_no_space")
            self.assertEqual(asked, [])
            self.assertTrue(service.work_complete(small.work_id))
            self.assertIsNotNone(service.chapter_file(small.work_id, 0))

    def test_unpinned_works_make_room_for_both_sides(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            old, old_blobs, _ = real_work(service, "Antiga",
                                          freqs=(330, 550))
            new, new_blobs, raws = real_work(service, "Nova")
            serve(service, old_blobs, new_blobs)
            service.download_work(old.work_id)
            service.set_pinned(old.work_id, False)
            used = service._disk_used_bytes()
            total = new.total_size_bytes
            # Free room is the blocks alone: the old prune asked for
            # exactly that, evicted nobody, and died materializing.
            with mock.patch.object(net, "MAX_STORE_BYTES",
                                   used + total):
                result = service.download_work(new.work_id)
                self.assertLessEqual(service._disk_used_bytes(),
                                     used + total)
            self.assertEqual(result["work_id"], new.work_id)
            self.assertFalse(service.work_complete(old.work_id))
            self.assertTrue(service.work_complete(new.work_id))
            self.assertEqual(
                [p.read_bytes() for p in audio_files(service,
                                                     new.work_id)],
                raws)
            self.assertEqual(service._disk_status()["reserved_bytes"], 0)

    def test_an_untrue_size_is_not_a_full_shelf(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            raw = tone_bytes()
            digest = hashlib.sha256(raw[:8192]).hexdigest()
            manifest = WorkManifest(
                title="Mentirosa", author="Autora", language="pt-BR",
                license="CC0",
                chapters=[Chapter(
                    id="c0", title="Cap", start_seconds=0,
                    duration_seconds=4, chunk_hashes=[digest],
                    size_bytes=100, language="pt-BR")],
                created_at="")
            service.store.put_manifest(manifest.work_id,
                                       manifest.to_dict())
            service._fetch_chunk_anywhere = \
                lambda d, wid, records: raw[:8192]
            with self.assertRaises(NetworkError) as caught:
                service.download_work(manifest.work_id)
            self.assertIn("não confere", str(caught.exception))
            self.assertNotIn("cheia", str(caught.exception))
            # Coded since cycle 51 so a remembered ask stops on it
            # instead of retrying -- and still never the no-space
            # code a full shelf wears.
            self.assertEqual(caught.exception.code, "download_invalid")


class StartedMeansItLands(unittest.TestCase):
    def test_an_exact_fit_lands_whole(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs, raws = real_work(service, "Exata")
            serve(service, blobs)
            cap = service._disk_used_bytes() \
                + 2 * manifest.total_size_bytes
            with mock.patch.object(net, "MAX_STORE_BYTES", cap):
                service.download_work(manifest.work_id)
                self.assertEqual(service._disk_used_bytes(), cap)
            self.assertEqual(
                [p.read_bytes() for p in audio_files(service,
                                                     manifest.work_id)],
                raws)
            self.assertIn(manifest.work_id, service.config["pinned"])
            self.assertEqual(service._disk_status()["reserved_bytes"], 0)
            self.assertEqual(service._download_room, {})

    def test_the_early_chapter_plays_inside_the_room_held(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs, raws = real_work(service, "Longa")
            second = set(manifest.chapters[1].chunk_hashes)
            entered, release = threading.Event(), threading.Event()

            def fetcher(digest, wid, records):
                if digest in second and not entered.is_set():
                    entered.set()
                    release.wait(timeout=15)
                return blobs[digest]

            service._fetch_chunk_anywhere = fetcher
            cap = service._disk_used_bytes() \
                + 2 * manifest.total_size_bytes
            outcomes = {}
            with mock.patch.object(net, "MAX_STORE_BYTES", cap):
                thread = threading.Thread(
                    target=lambda: outcomes.update(
                        done=service.download_work(manifest.work_id)),
                    daemon=True)
                thread.start()
                self.assertTrue(entered.wait(timeout=15))
                # The shelf is exact and the download holds the
                # copy's room: chapter one must play inside it, not
                # be refused for bytes reserved in its own name.
                path = service.chapter_file(manifest.work_id, 0)
                self.assertIsNotNone(path)
                self.assertEqual(path.read_bytes(), raws[0])
                release.set()
                thread.join(timeout=15)
                self.assertLessEqual(service._disk_used_bytes(), cap)
            self.assertIn("done", outcomes)
            self.assertTrue(service.work_complete(manifest.work_id))
            self.assertEqual(service._disk_status()["reserved_bytes"], 0)

    def test_words_never_take_the_audio_room(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            transcript = b"WEBVTT\n\n" + b"fala " * 8000
            manifest, blobs, raws = real_work(
                service, "Com texto", transcript=transcript)
            serve(service, blobs)
            cap = service._disk_used_bytes() \
                + 2 * manifest.total_size_bytes
            with mock.patch.object(net, "MAX_STORE_BYTES", cap):
                service.download_work(manifest.work_id)
            # The audio landed whole on an exact shelf; the words,
            # which had nowhere to go, are simply not here yet.
            self.assertTrue(service.work_complete(manifest.work_id))
            self.assertEqual(
                [p.read_bytes() for p in audio_files(service,
                                                     manifest.work_id)],
                raws)
            self.assertFalse(service.store.has_chunk(
                manifest.chapters[0].transcript_hash))

    def test_a_resume_asks_only_for_what_is_missing_plus_the_copy(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs, raws = real_work(service, "Retomada")
            for digest, blob in blobs.items():
                service.store.put_chunk(digest, blob)
            asked = serve(service, blobs)
            used = service._disk_used_bytes()
            total = manifest.total_size_bytes
            with mock.patch.object(net, "MAX_STORE_BYTES",
                                   used + total - 1):
                with self.assertRaises(NetworkError) as caught:
                    service.download_work(manifest.work_id)
            self.assertEqual(caught.exception.code, "download_no_space")
            self.assertEqual(caught.exception.params[0], total)
            self.assertEqual(audio_files(service, manifest.work_id), [])
            with mock.patch.object(net, "MAX_STORE_BYTES",
                                   used + total):
                service.download_work(manifest.work_id)
            self.assertEqual(asked, [])  # every block was already here
            self.assertEqual(
                [p.read_bytes() for p in audio_files(service,
                                                     manifest.work_id)],
                raws)

    def test_a_cancel_hands_every_byte_back(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest, blobs, _ = real_work(service, "Cancelada")
            entered, release = threading.Event(), threading.Event()

            def fetcher(digest, wid, records):
                if not entered.is_set():
                    entered.set()
                    release.wait(timeout=15)
                return blobs[digest]

            service._fetch_chunk_anywhere = fetcher
            cap = service._disk_used_bytes() \
                + 2 * manifest.total_size_bytes
            outcomes = {}
            with mock.patch.object(net, "MAX_STORE_BYTES", cap):
                thread = threading.Thread(
                    target=lambda: outcomes.update(
                        done=service.download_work(manifest.work_id)),
                    daemon=True)
                thread.start()
                self.assertTrue(entered.wait(timeout=15))
                self.assertGreater(
                    service._disk_status()["reserved_bytes"], 0)
                service.cancel_download(manifest.work_id)
                release.set()
                thread.join(timeout=15)
            self.assertTrue(outcomes["done"]["cancelled"])
            self.assertEqual(service._disk_status()["reserved_bytes"], 0)
            self.assertEqual(service._download_room, {})

    def test_two_downloads_never_overflow_together(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            first, first_blobs, _ = real_work(service, "Primeira")
            second, second_blobs, _ = real_work(
                service, "Segunda", freqs=(330, 550))
            blobs = {**first_blobs, **second_blobs}
            entered, release = threading.Event(), threading.Event()
            asked_second = []

            def fetcher(digest, wid, records):
                if wid == second.work_id:
                    asked_second.append(digest)
                if wid == first.work_id and not entered.is_set():
                    entered.set()
                    release.wait(timeout=15)
                return blobs[digest]

            service._fetch_chunk_anywhere = fetcher
            cap = service._disk_used_bytes() \
                + 2 * first.total_size_bytes
            outcomes = {}
            with mock.patch.object(net, "MAX_STORE_BYTES", cap):
                thread = threading.Thread(
                    target=lambda: outcomes.update(
                        done=service.download_work(first.work_id)),
                    daemon=True)
                thread.start()
                self.assertTrue(entered.wait(timeout=15))
                # Alone the second work's blocks would fit the room
                # the first is holding for its copy; together they
                # never land, and the refusal costs no bytes.
                with self.assertRaises(NetworkError) as caught:
                    service.download_work(second.work_id)
                release.set()
                thread.join(timeout=15)
                self.assertLessEqual(service._disk_used_bytes(), cap)
            self.assertEqual(caught.exception.code, "download_no_space")
            self.assertEqual(asked_second, [])
            self.assertIn("done", outcomes)
            self.assertTrue(service.work_complete(first.work_id))


class HostileZipDuplicates(unittest.TestCase):
    def _zip(self, folder, entries):
        path = Path(folder) / "pacote.zip"
        with zipfile.ZipFile(path, "w") as archive:
            for name in entries:
                archive.writestr(name, b"x")
        return path

    def test_the_same_refusals_in_bounded_words(self):
        with tempfile.TemporaryDirectory() as folder:
            cases = {
                "exact": ["chunks/a", "chunks/a"],
                "case": ["chunks/A", "CHUNKS/a"],
                "nfc": ["transcript/caf\u00e9.vtt",
                        "transcript/cafe\u0301.vtt"],
            }
            for label, entries in cases.items():
                with self.subTest(label=label):
                    with self.assertRaises(ValueError) as caught:
                        bundle.bundle_preview(
                            self._zip(folder, entries))
                    self.assertIn("duplicate entries",
                                  str(caught.exception))
            # No duplicates: refused later, for its own reason --
            # the linear pass accepts exactly what the old one did.
            with self.assertRaises(ValueError) as caught:
                bundle.bundle_preview(self._zip(
                    folder, ["chunks/a", "chunks/b", "bundle.json"]))
            self.assertNotIn("duplicate", str(caught.exception))

    def test_the_entry_cap_hostile_zip_stays_bounded(self):
        with tempfile.TemporaryDirectory() as folder:
            entries = []
            for index in range(2048):
                entries.append(f"chunks/{index:04d}-{'x' * 30}.bin")
                entries.append(f"CHUNKS/{index:04d}-{'x' * 30}.BIN")
            with self.assertRaises(ValueError) as caught:
                bundle.bundle_preview(self._zip(folder, entries))
            words = str(caught.exception)
            self.assertIn("duplicate entries", words)
            self.assertIn("and 4088 more", words)
            # Was 196,636 characters on this shape before the fix.
            self.assertLess(len(words), 1000)
            # A few duplicates with enormous names are bounded too.
            long_name = "chunks/" + "y" * 5000
            with self.assertRaises(ValueError) as caught:
                bundle.bundle_preview(self._zip(
                    folder, [long_name, long_name.upper()]))
            self.assertLess(len(str(caught.exception)), 400)


APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order
NODE = unittest.skipUnless(shutil.which("node"), "node not available")


def fn(name):
    found = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, APP, re.S)
    assert found, name
    return found.group(0)


@NODE
class TheRefusalSpeaksBothLanguages(unittest.TestCase):
    def test_coded_sizes_in_portuguese_and_english(self):
        strings = re.search(
            r'const SITE_URL = "[^"]+";\nconst STR = \{.*?\n\};',
            APP, re.S).group(0)
        strings += ("\n" + re.search(r"const NET_STR = \{.*?\n\};", APP, re.S).group(0)
                    + "\nfor (const l of Object.keys(NET_STR))" " Object.assign(STR[l], NET_STR[l]);")  # cycle 84: rede* words live in net.js (NET_STR), merged in load order
        keys = re.search(r"const NET_ERROR_KEYS = \{.*?\n\};",
                         APP, re.S).group(0)
        script = ('const must=(c,m)=>{if(!c){console.error(m);'
                  'process.exit(1);}};\nlet lang="pt";\n' + strings
                  + keys + fn("fmtBytes") + fn("curatorName")
                  + fn("splitReasonText") + fn("netMsgText")
                  + fn("netDownloadErrorText") + r"""
const dl={error:"palavras do backend",error_code:"download_no_space",
  error_params:[800*1024*1024,500*1024*1024]};
let line=netDownloadErrorText(dl);
must(line.includes("800,0 MB")&&line.includes("500,0 MB"),
     "pt sizes: "+line);
must(/Nada foi baixado/.test(line)&&/você/.test(line),
     "pt says nothing was downloaded, to você");
lang="en";
line=netDownloadErrorText(dl);
must(line.includes("800.0 MB")&&line.includes("500.0 MB"),
     "en sizes: "+line);
must(/Nothing was downloaded/.test(line),"en words");
/* An uncoded ending, an unknown code, an older backend: the
   backend's own words, exactly as before. Hostile params never
   reach the words as anything but numbers. */
must(netDownloadErrorText({error:"rede caiu"})==="rede caiu","uncoded");
must(netDownloadErrorText({error:"x",error_code:"__proto__"})==="x",
     "unknown code");
must(netDownloadErrorText({error:"x",error_code:"constructor"})==="x",
     "prototype code");
line=netDownloadErrorText({error:"x",error_code:"download_no_space",
  error_params:["<b>9</b>",5]});
must(!line.includes("<b>"),"params are numbers only: "+line);
""")
        done = subprocess.run(["node", "-e", script],
                              capture_output=True, text=True, timeout=90)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("esc(netDownloadErrorText(dl))", APP)


if __name__ == "__main__":
    unittest.main()
