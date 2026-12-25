"""Cycle 46: the disk in sight, and auto-downloads do not trap it.

Reproduced on 1.6.37 before the fix: ``status()`` carried no disk at
all, so nobody could see how much of the 2 GiB shelf was used -- and
the card badge shows the audio alone while the cap counts the stored
blocks plus the playable copy, about twice that. Worse, a followed
curator's work the person never chose was auto-downloaded through the
same door as a work asked for by name, and that door pins on arrival:
automatic works were untouchable forever, eviction had almost no
candidates, and the first sign of a full shelf was a refusal when the
person added their own audio. And an unpinned work actually playing
could be evicted mid-chapter by any writer making room.

Oracles are the real bytes on disk and the real cap, never the ledger
being tested. The only substitutions are the peer side of a chunk
fetch and the cap's size. Synthetic audio, labelled.
"""

import hashlib
import io
import math
import re
import shutil
import struct
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

from cypheraudio import network as net
from cypheraudio.catalog import CatalogEntry, SignedCatalog
from cypheraudio.manifest import Chapter, WorkManifest
from cypheraudio.network import NetworkService
from cypheraudio.signing import generate_keypair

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


def real_work(service, title, freq=440):
    """A real WAV, chunked honestly, manifest here, blocks with a peer."""
    raw = tone_bytes(freq=freq)
    hashes, blobs = [], {}
    for start in range(0, len(raw), 8192):
        blob = raw[start:start + 8192]
        digest = hashlib.sha256(blob).hexdigest()
        hashes.append(digest)
        blobs[digest] = blob
    manifest = WorkManifest(
        title=title, author="Autora", language="pt-BR", license="CC0",
        chapters=[Chapter(
            id="c1", title=title, start_seconds=0, duration_seconds=4,
            chunk_hashes=hashes, size_bytes=len(raw), language="pt-BR")],
        created_at="")
    service.store.put_manifest(manifest.work_id, manifest.to_dict())
    return manifest, blobs, raw


def followed(service, manifests):
    private, public = generate_keypair()
    catalog = SignedCatalog(
        curator_name="Curadora", public_key=public,
        entries=[CatalogEntry(
            work_id=m.work_id, title=m.title, author="Autora",
            language="pt-BR", license="CC0",
            total_size_bytes=m.total_size_bytes, chapter_count=1,
            manifest_hash=m.work_id) for m in manifests],
        issued_at=net._iso_now())
    catalog.sign(private)
    service.ingest_catalog(catalog.to_dict(), source="peer")
    service.set_curator_trust(public, "seguir")


def oracle_bytes(service):
    """What the cap really counts, walked from the disk itself."""
    total = 0
    for folder in (service.root / "node" / "chunks",
                   service.root / "node" / "manifests"):
        total += sum(p.stat().st_size for p in folder.iterdir()
                     if p.is_file())
    total += sum(p.stat().st_size
                 for p in service.audio_dir.rglob("*")
                 if p.is_file() and not p.name.startswith("."))
    return total


class DiskInSight(unittest.TestCase):
    def test_status_says_used_reserved_and_limit_counting_both_sides(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service = make_service(data)
            audio = Path(files) / "a.wav"
            audio.write_bytes(tone_bytes())
            service.add_audio(audio, title="Minha", author="A",
                              license_text="CC0")
            disk = service.status()["shelf_disk"]
            # Blocks + manifest + the copy that plays, byte for byte:
            # about twice the audio the card badge shows, never that.
            self.assertEqual(disk["used_bytes"], oracle_bytes(service))
            self.assertGreater(disk["used_bytes"],
                               int(audio.stat().st_size * 1.9))
            self.assertEqual(disk["limit_bytes"], net.MAX_STORE_BYTES)
            self.assertEqual(disk["reserved_bytes"], 0)
            room = service._reserve_disk(12345)
            try:
                disk = service.status()["shelf_disk"]
                self.assertEqual(disk["reserved_bytes"], 12345)
                self.assertEqual(disk["used_bytes"],
                                 oracle_bytes(service))
            finally:
                room.release()

    def test_the_poll_never_rescans_the_disk(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service = make_service(data)
            audio = Path(files) / "a.wav"
            audio.write_bytes(tone_bytes())
            service.add_audio(audio, title="Minha", author="A",
                              license_text="CC0")
            first = service.status()["shelf_disk"]
            scans = []
            real = service.store.stored_bytes
            service.store.stored_bytes = lambda: scans.append(1) or real()
            for _ in range(5):
                self.assertEqual(service.status()["shelf_disk"], first)
            self.assertEqual(scans, [])  # the shared account, not a walk


class AutoDownloadDoesNotTrap(unittest.TestCase):
    def _shelf(self, data, freqs=(440,)):
        service = make_service(data)
        works = [real_work(service, f"Obra {f}", freq=f) for f in freqs]
        blobs = {}
        for _m, held, _r in works:
            blobs.update(held)
        service._fetch_chunk_anywhere = \
            lambda digest, wid, records: blobs[digest]
        followed(service, [m for m, _b, _r in works])
        return service, works

    def test_a_work_nobody_asked_for_arrives_unpinned(self):
        with tempfile.TemporaryDirectory() as data:
            service, ((manifest, _b, _r),) = self._shelf(data)
            self.assertEqual(service._auto_download_followed(), 1)
            self.assertTrue(service.work_complete(manifest.work_id))
            self.assertIn(manifest.work_id, service.downloaded_at)
            self.assertNotIn(manifest.work_id, service.config["pinned"])
            shown = {w["work_id"]: w for w in service.status()["works"]}
            self.assertFalse(shown[manifest.work_id]["pinned"])
            # It really can make room now: the old trap, opened.
            with mock.patch.object(net, "MAX_STORE_BYTES", 1):
                service._prune_unpinned(needed=10 ** 6)
            self.assertFalse(service.work_complete(manifest.work_id))

    def test_asked_for_and_already_pinned_works_stay_pinned(self):
        with tempfile.TemporaryDirectory() as data:
            service, works = self._shelf(data, freqs=(440, 660))
            asked, pinned_first = works[0][0], works[1][0]
            service.download_work(asked.work_id)  # by name: a gesture
            self.assertIn(asked.work_id, service.config["pinned"])
            service.set_pinned(pinned_first.work_id, True)
            self.assertEqual(service._auto_download_followed(), 1)
            self.assertIn(pinned_first.work_id, service.config["pinned"])
            self.assertIn(asked.work_id, service.config["pinned"])

    def test_the_work_playing_is_never_the_one_evicted(self):
        with tempfile.TemporaryDirectory() as data:
            service, works = self._shelf(data, freqs=(440, 660))
            playing, other = works[0][0], works[1][0]
            self.assertEqual(service._auto_download_followed(), 2)
            service.downloaded_at[playing.work_id] = 1   # oldest: first out
            service.downloaded_at[other.work_id] = 2
            # The player really asked for its chapter.
            self.assertIsNotNone(service.chapter_file(playing.work_id, 0))
            with mock.patch.object(net, "MAX_STORE_BYTES", 1):
                ids, _fits, _after = service._plan_unpinned(10 ** 6)
                self.assertNotIn(playing.work_id, ids)
                service._prune_unpinned(needed=10 ** 6)
            self.assertTrue(service.work_complete(playing.work_id))
            self.assertIsNotNone(service.chapter_file(playing.work_id, 0))
            self.assertFalse(service.work_complete(other.work_id))

    def test_playing_that_starts_mid_prune_still_wins(self):
        with tempfile.TemporaryDirectory() as data:
            service, ((manifest, _b, _r),) = self._shelf(data)
            service._auto_download_followed()
            service.set_pinned(manifest.work_id, False)  # evictable
            real_plan = service._plan_unpinned

            def plan_then_play(needed, keep="", incoming=None):
                ids, fits, after = real_plan(needed, keep=keep,
                                             incoming=incoming)
                # The tap lands after the plan, before the deletion.
                service.chapter_file(manifest.work_id, 0)
                return ids, fits, after

            service._plan_unpinned = plan_then_play
            with mock.patch.object(net, "MAX_STORE_BYTES", 1):
                service._prune_unpinned(needed=10 ** 6)
            self.assertTrue(service.work_complete(manifest.work_id))

    def test_a_failed_tap_hands_the_shelter_back(self):
        # Integrator review: the shelter was taken before the
        # chapter proved playable, so tapping a work still
        # travelling (404) left the work actually playing evictable.
        with tempfile.TemporaryDirectory() as data:
            service, works = self._shelf(data, freqs=(440, 660))
            playing = works[0][0]
            self.assertEqual(service._auto_download_followed(), 2)
            service.downloaded_at[playing.work_id] = 1
            self.assertIsNotNone(service.chapter_file(playing.work_id, 0))
            absent = "ab" * 32
            self.assertIsNone(service.chapter_file(absent, 0))
            self.assertIsNone(service.chapter_file(playing.work_id, 99))
            with mock.patch.object(net, "MAX_STORE_BYTES", 1):
                service._prune_unpinned(needed=10 ** 6)
            self.assertTrue(service.work_complete(playing.work_id))


APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order
NODE = unittest.skipUnless(shutil.which("node"), "node not available")


def fn(name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, APP, re.S)
    assert m, name
    return m.group(0)


@NODE
class DiskLineInThePanel(unittest.TestCase):
    def test_used_of_limit_both_languages_and_an_old_backend(self):
        strings = re.search(
            r'const SITE_URL = "[^"]+";\nconst STR = \{.*?\n\};',
            APP, re.S).group(0)
        strings += ("\n" + re.search(
            r"const NET_STR = \{.*?\n\};", APP, re.S).group(0)
            + "\nfor (const l of Object.keys(NET_STR))"
            " Object.assign(STR[l], NET_STR[l]);")  # cycle 84: rede* words live in net.js (NET_STR), merged in load order
        script = ('const must=(c,m)=>{if(!c){console.error(m);'
                  'process.exit(1);}};\nlet lang="pt";\n' + strings
                  + fn("fmtBytes") + fn("diskLine") + r"""
const gib=1024*1024*1024;
let line=diskLine({shelf_disk:{used_bytes:1.2*gib,reserved_bytes:0,
  limit_bytes:2*gib}});
must(line.includes("1,2 GB")&&line.includes("2,0 GB"),"pt numbers: "+line);
must(line.includes("você"),"pt speaks to você");
must(/blocos/.test(line)&&/cópia que toca/.test(line),
     "pt says both sides count");
must(/não ficam fixadas/.test(line),"pt says automatic is unpinned");
must(!/reservad/.test(line),"no reservation words when none is held");
line=diskLine({shelf_disk:{used_bytes:gib,reserved_bytes:100*1024*1024,
  limit_bytes:2*gib}});
must(line.includes("100,0 MB")&&/reservad/.test(line),
     "room held in flight is named, not called used: "+line);
lang="en";
line=diskLine({shelf_disk:{used_bytes:1.2*gib,reserved_bytes:0,
  limit_bytes:2*gib}});
must(line.includes("1.2 GB")&&line.includes("2.0 GB"),"en numbers");
must(/not pinned/.test(line),"en says automatic is unpinned");
/* An older app, or a field that is not honest numbers: silence,
   never an invented shelf. */
for (const st of [{}, {shelf_disk:null}, {shelf_disk:{}},
    {shelf_disk:{used_bytes:"9",limit_bytes:2*gib}},
    {shelf_disk:{used_bytes:-1,limit_bytes:2*gib}},
    {shelf_disk:{used_bytes:1,limit_bytes:0}},
    {shelf_disk:{used_bytes:NaN,limit_bytes:2*gib}},
    {shelf_disk:{used_bytes:Infinity,limit_bytes:2*gib}}])
  must(diskLine(st)==="","invented a disk: "+JSON.stringify(st));
must(diskLine({shelf_disk:{used_bytes:0,limit_bytes:2*gib}})
     .includes("0 B"),"an empty shelf still speaks");
""")
        p = subprocess.run(["node", "-e", script], capture_output=True,
                           text=True, timeout=90)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        html = ((ROOT / "site/index.html").read_text(encoding="utf-8")
                + "\n" + (ROOT / "site/net.js").read_text(
                    encoding="utf-8"))  # cycle 86: #rede is net.js's injected template, in load order
        self.assertIn('id="redeDisk"', html)
        render = APP[APP.index("function renderNetwork()"):]
        # Written with the header, before the repaint key: a moving
        # disk number never rebuilds every card on the poll.
        head = render[:render.index("const key =")]
        self.assertIn('setText($("redeDisk"), diskLine(st))', head)
        self.assertNotIn("shelf_disk",
                         render[render.index("const key ="):
                                render.index("if (key === netRenderKey)")])


if __name__ == "__main__":
    unittest.main()
