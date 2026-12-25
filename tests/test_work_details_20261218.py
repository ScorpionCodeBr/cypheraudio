"""Work details on demand: the hash-proven manifest, before the audio.

Cycle 36 designed it and named the gap exactly: the manifest already
travels, hash-bound to the work id, before any chunk -- description,
chapter titles, declared transcript, real sizes -- and was never
shown. A catalog card said bytes and nothing else, so 200 MB could
be two hours or twenty. No catalog field was added (an old node
silently drops a whole curator over one unknown key, proven in the
design); one tap fetches the manifest itself, budgeted, never
pruning anyone's audio for curiosity.

Oracles are independent: a real loopback peer (labelled emulation --
no live volunteer network exists) serving a real manifest whose id
is its own hash, a signed catalog that lies about the size, physics
arithmetic done here, and the real card function in Node.
"""

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from cypheraudio import network as net
from cypheraudio.catalog import CatalogEntry, SignedCatalog
from cypheraudio.manifest import Chapter, WorkManifest
from cypheraudio.network import NetworkError, NetworkService
from cypheraudio.node import fetch_manifest
from cypheraudio.signing import generate_keypair

ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order


def _run_node(code_text):
    # Cycle 74: the program rides in a temp file, not ``node -e`` --
    # the grown STR dictionary pushed these harnesses past the OS
    # argument limit (131072 bytes) without any behaviour changing.
    with tempfile.NamedTemporaryFile(
            "w", suffix=".js", delete=False, encoding="utf-8") as fh:
        fh.write(code_text)
        path = fh.name
    return subprocess.run(["node", path], capture_output=True,
                          text=True, timeout=60)


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def make_service(data_dir):
    service = NetworkService(
        data_dir, node_port=0, lan_port=0, sync_interval=3600,
        enable_dht=False, enable_upnp=False, enable_lan=False,
        seed_starter=False)
    service.config["enabled"] = True
    return service


def manifest_of(*, seconds=3600.0, size=100_000_000, chapters=2,
                transcript=True, description="Aulas de verdade."):
    parts = []
    for index in range(chapters):
        parts.append(Chapter(
            id=f"c{index + 1}", title=f"Parte {index + 1}",
            start_seconds=index * seconds / chapters,
            duration_seconds=seconds / chapters,
            chunk_hashes=[digest(f"chunk-{index}-{size}-{seconds}")],
            size_bytes=size // chapters, language="pt-BR",
            transcript_hash=digest(f"words-{index}")
            if transcript and index == 0 else None))
    return WorkManifest(
        title="Aulas", author="Maria", language="pt-BR", license="CC0",
        chapters=parts, created_at="", description=description)


class Peer:
    """One loopback holder, counting what it was asked."""

    def __init__(self, bodies):
        self.bodies = bodies          # path -> bytes
        self.asked = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                outer.asked.append(self.path)
                body = outer.bodies.get(self.path)
                if body is None:
                    self.send_response(404)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.address = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever,
                         daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def know_peer(service, address, public_key=""):
    service.peers[address] = {
        "address": address, "allow_private": True,
        "public_key": public_key, "failures": 0, "last_ok": 0}


def catalog_for(service, manifest, *, size=None, chapters=None):
    private, public = generate_keypair()
    catalog = SignedCatalog(
        curator_name="Curadora", public_key=public,
        issued_at=net._iso_now(),
        entries=[CatalogEntry(
            work_id=manifest.work_id, title=manifest.title,
            author=manifest.author, language="pt-BR", license="CC0",
            total_size_bytes=size or manifest.total_size_bytes,
            chapter_count=chapters or len(manifest.chapters),
            manifest_hash=manifest.work_id)])
    catalog.sign(private)
    service.ingest_catalog(catalog.to_dict(), source="test")
    return public


def row_of(service, work_id):
    return next(w for w in service.status()["works"]
                if w["work_id"] == work_id)


class DetailsBackend(unittest.TestCase):
    def test_one_tap_proves_what_the_catalog_never_said(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest = manifest_of(
                description="Duas horas de aula <b>livre</b>.")
            # The signed entry lies about the size; details must not.
            public = catalog_for(service, manifest, size=1_000)
            before = row_of(service, manifest.work_id)
            self.assertFalse(before["manifest_known"])
            self.assertEqual(before["description"], "")
            self.assertIsNone(before["declared_duration_seconds"])
            body = json.dumps(manifest.to_dict()).encode()
            peer = Peer({f"/manifests/{manifest.work_id}": body})
            self.addCleanup(peer.close)
            know_peer(service, peer.address, public)
            details = service.work_details(manifest.work_id)
            self.assertEqual(details["description"],
                             "Duas horas de aula <b>livre</b>.")
            self.assertEqual(details["manifest_size_bytes"], 100_000_000)
            self.assertEqual(details["declared_duration_seconds"], 3600.0)
            self.assertFalse(details["declared_duration_mismatch"])
            self.assertEqual(details["declared_transcript_chapters"], 1)
            self.assertEqual(
                [c["title"] for c in details["chapters"]],
                ["Parte 1", "Parte 2"])
            self.assertTrue(details["chapters"][0]["transcript_declared"])
            self.assertFalse(details["chapters"][1]["transcript_declared"])
            self.assertTrue(details["stored"])
            # No audio was asked for, and the card keeps the truth
            # across polls without asking anyone again.
            self.assertEqual(peer.asked,
                             [f"/manifests/{manifest.work_id}"])
            row = row_of(service, manifest.work_id)
            self.assertTrue(row["manifest_known"])
            self.assertEqual(row["manifest_size_bytes"], 100_000_000)
            self.assertEqual(row["declared_transcript_chapters"], 1)
            self.assertIsNone(row["duration_seconds"])  # never measured
            self.assertEqual(row["transcript_chapters"], [])  # no bytes
            service.config["enabled"] = False
            again = service.work_details(manifest.work_id)
            self.assertEqual(again["declared_duration_seconds"], 3600.0)
            self.assertEqual(len(peer.asked), 1)  # offline, from disk
            self.assertTrue(service.status()["work_details"])

    def test_impossible_durations_are_named_never_repeated(self):
        # Physics, done here: 200 MB in 200 h is 2.2 kbit/s (below
        # any speech codec); 1 MB in 1 s is 8 Mbit/s is fine, 10 MB
        # in 1 s is not; 400 days is not a work either.
        cases = [
            (dict(seconds=200 * 3600.0, size=200_000_000), None, True),
            (dict(seconds=20 * 3600.0, size=200_000_000), 72000.0, False),
            (dict(seconds=1.0, size=10_000_000, chapters=1), None, True),
            (dict(seconds=400 * 86400.0, size=2_000_000_000), None, True),
        ]
        for kwargs, shown, mismatch in cases:
            with tempfile.TemporaryDirectory() as data:
                service = make_service(data)
                manifest = manifest_of(**kwargs)
                service.store.put_manifest(manifest.work_id,
                                           manifest.to_dict())
                details = service.work_details(manifest.work_id)
                self.assertEqual(details["declared_duration_seconds"],
                                 shown, kwargs)
                self.assertEqual(details["declared_duration_mismatch"],
                                 mismatch, kwargs)

    def test_substituted_and_oversize_are_refused_nothing_kept(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            wanted = manifest_of()
            other = manifest_of(seconds=7200.0, size=50_000_000)
            peer = Peer({f"/manifests/{wanted.work_id}":
                         json.dumps(other.to_dict()).encode()})
            self.addCleanup(peer.close)
            know_peer(service, peer.address)
            with self.assertRaises(NetworkError) as caught:
                service.work_details(wanted.work_id)
            self.assertEqual(caught.exception.code, "details_refused")
            self.assertIsNone(service.store.get_manifest(wanted.work_id))
        # The direct read itself: nothing over the storable 1 MiB is
        # ever pulled whole off a metered link (it was 8 MiB).
        big = b'{"title":"' + b"A" * (2 * 1024 * 1024) + b'"}'
        peer = Peer({f"/manifests/{digest('big')}": big})
        self.addCleanup(peer.close)
        with self.assertRaises(ValueError):
            fetch_manifest(peer.address, digest("big"), timeout=5)

    def test_nobody_serving_off_and_blocked_say_so(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest = manifest_of()
            peer = Peer({})  # answers, holds nothing
            self.addCleanup(peer.close)
            know_peer(service, peer.address)
            with self.assertRaises(NetworkError) as caught:
                service.work_details(manifest.work_id)
            self.assertEqual(caught.exception.code, "details_unavailable")
            service.config["enabled"] = False
            with self.assertRaises(NetworkError) as caught:
                service.work_details(manifest.work_id)
            self.assertEqual(caught.exception.code, "details_off")
            self.assertEqual(len(peer.asked), 1)  # off touched nobody
            service.config["enabled"] = True
            service.config["blocked_works"] = [manifest.work_id]
            with self.assertRaises(NetworkError) as caught:
                service.work_details(manifest.work_id)
            self.assertEqual(caught.exception.code, "details_blocked")
            self.assertEqual(len(peer.asked), 1)

    def test_dead_peers_stay_inside_the_tap_budget(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest = manifest_of()
            for index in range(20):
                know_peer(service, f"http://127.0.0.1:{41000 + index}")
            dialed = []

            def dead(address, work_id, timeout=10):
                dialed.append((address, timeout))
                raise OSError("offline")

            with mock.patch.object(net, "fetch_manifest", dead), \
                    mock.patch.object(net, "address_allowed",
                                      return_value=True):
                with self.assertRaises(NetworkError):
                    service.work_details(manifest.work_id)
            self.assertLessEqual(len(dialed), net.PEERS_PER_ROUND)
            # A socket timeout is a quarter of the read deadline, so
            # even eight dripping peers cannot outlive the tap.
            self.assertTrue(all(t * 4 <= net.DETAILS_WALL_SECONDS
                                for _a, t in dialed))

    def test_a_full_shelf_never_loses_audio_to_curiosity(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            kept = manifest_of(seconds=60.0, size=400_000, chapters=1)
            service.store.put_manifest(kept.work_id, kept.to_dict())
            blob = b"audio de verdade" * 100
            chunk = hashlib.sha256(blob).hexdigest()
            service.store.put_chunk(chunk, blob)
            service.downloaded_at[kept.work_id] = 1.0  # unpinned
            wanted = manifest_of()
            peer = Peer({f"/manifests/{wanted.work_id}":
                         json.dumps(wanted.to_dict()).encode()})
            self.addCleanup(peer.close)
            know_peer(service, peer.address)
            with mock.patch.object(service, "_reserve_disk",
                                   return_value=None), \
                    mock.patch.object(
                        service, "_prune_unpinned",
                        side_effect=AssertionError("pruned!")):
                details = service.work_details(wanted.work_id)
            self.assertFalse(details["stored"])
            self.assertEqual(details["declared_duration_seconds"], 3600.0)
            self.assertEqual(service.store.get_chunk(chunk), blob)
            self.assertIsNotNone(service.store.get_manifest(kept.work_id))
            # Session memory still answers, offline, without a promise.
            service.config["enabled"] = False
            self.assertEqual(
                service.work_details(wanted.work_id)["manifest_size_bytes"],
                100_000_000)

    def test_the_catalog_format_did_not_move(self):
        # The whole point: an old node still reads what this one
        # signs. One unknown key would drop the curator entire.
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            manifest = manifest_of()
            service.store.put_manifest(manifest.work_id, manifest.to_dict())
            service.own_work_ids.add(manifest.work_id)
            raw = service.my_catalog().to_dict()
            self.assertEqual(
                set(raw["entries"][0]),
                {"work_id", "title", "author", "language", "license",
                 "total_size_bytes", "chapter_count", "manifest_hash"})
            self.assertTrue(SignedCatalog.from_dict(raw).verify())


def fn(name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, APP, re.S)
    assert m, name
    return m.group(0)


@unittest.skipUnless(shutil.which("node"), "node not available")
class DetailsCard(unittest.TestCase):
    def test_button_declared_words_and_old_backend(self):
        strings = re.search(
            r'const SITE_URL = "[^"]+";\nconst STR = \{.*?\n\};',
            APP, re.S).group(0)
        # cycle 84: rede* words live in net.js (NET_STR), merged on load
        strings += ("\n" + re.search(r"const NET_STR = \{.*?\n\};", APP, re.S).group(0)
                    + "\nfor (const l of Object.keys(NET_STR))"
                      " Object.assign(STR[l], NET_STR[l]);")
        stubs = """
let lang = "pt";
let netStatus = { downloads: {}, work_details: true };
const netDetailsCache = {}; const netDetailsBusy = new Set();
const must = (c, m) => { if (!c) { console.error(m); process.exit(1); } };
class El { constructor() { this._html = ""; this.className = ""; }
  set innerHTML(v) { this._html = v; } get innerHTML() { return this._html; } }
const document = { createElement: () => new El() };
const netCardMsgHtml = () => "";
const netListenWaiting = new Set(); const netBundleBusy = new Set();
"""
        code = stubs + strings + "\n".join(
            fn(n) for n in ("esc", "named", "setText", "fmt", "initials", "licenseWord",
                            "curatorName", "fmtBytes", "chaptersOf", "playableOf",
                            "chapterRanges", "partialHeldOf", "saneWhen", "firstSeenWhen", "arrivedWords",
                            "downloadIntentOf", "intentTryWhen", "intentLineOf", "netWorkCard"))
        proc = _run_node(code + """
const base = { work_id: "a".repeat(64), title: "Aulas", author: "Maria",
  license: "CC0", total_size_bytes: 1000, trust: "followed", local: false,
  chapter_count: 2, transcript_chapters: [], playable_chapters: [],
  duration_seconds: null };
let html = netWorkCard(base, STR.pt).innerHTML;
must(html.includes("data-net-details="), "one tap offered: " + html);
must(html.includes(STR.pt.redeDetails), "named in Portuguese");
netDetailsBusy.add(base.work_id);
html = netWorkCard(base, STR.pt).innerHTML;
must(html.includes(STR.pt.redeDetailsBusy) && html.includes("disabled"),
     "the wait is said, the tap held");
netDetailsBusy.clear();
/* The manifest arrived: its bytes, never the lying entry's; the
   duration wears "declared", the transcript only "declared". */
const known = { ...base, manifest_known: true,
  manifest_size_bytes: 100000000, manifest_chapter_count: 2,
  declared_duration_seconds: 3600, declared_duration_mismatch: false,
  declared_transcript_chapters: 1,
  description: "Aula <script>alert(1)</script> livre" };
html = netWorkCard(known, STR.pt).innerHTML;
must(!html.includes("1000 B") && html.includes("95,4 MB"), "proven bytes: " + html);
must(html.includes("≈ 1:00:00"), "declared length, marked: " + html);
must(html.includes(STR.pt.redeDeclaredDuration), "and said declared");
must(html.includes(STR.pt.redeDeclaredTranscript(1, 2)), "X of N, declared");
must(!html.includes(">" + STR.pt.redeWithTranscript + "<"),
     "never the strong seal without bytes");
must(html.includes("&lt;script&gt;") && !html.includes("<script>alert"),
     "a stranger's description is words, never markup");
/* Session details add the chapter titles, escaped the same way. */
netDetailsCache[base.work_id] = { chapters: [
  { title: "Um <i>começo</i>", size_bytes: 50000000,
    declared_duration_seconds: 1800, transcript_declared: true },
  { title: "Fim", size_bytes: 50000000,
    declared_duration_seconds: 1800, transcript_declared: false }],
  chapters_truncated: false, stored: true };
html = netWorkCard(known, STR.pt).innerHTML;
must(html.includes("Um &lt;i&gt;começo&lt;/i&gt;"), "chapters shown, escaped");
must(!html.includes("data-net-details="), "nothing left to ask");
/* Measured beats declared: one number, always the strongest. */
html = netWorkCard({ ...known, duration_seconds: 3540 }, STR.pt).innerHTML;
must(html.includes("59:00") && !html.includes("≈ 1:00:00"),
     "the audio itself outranks its word: " + html);
/* Impossible is named, never repeated. */
html = netWorkCard({ ...known, declared_duration_seconds: null,
  declared_duration_mismatch: true }, STR.pt).innerHTML;
must(html.includes(STR.pt.redeDeclaredMismatch), "does not match, said");
/* An older local app promises nothing it cannot serve. */
netStatus = { downloads: {} };
html = netWorkCard(base, STR.pt).innerHTML;
must(!html.includes("data-net-details="), "old backend, old card");
lang = "en"; netStatus = { downloads: {}, work_details: true };
delete netDetailsCache[base.work_id];
html = netWorkCard(known, STR.en).innerHTML;
must(html.includes(STR.en.redeDeclaredDuration)
  && html.includes(STR.en.redeDeclaredTranscript(1, 2)), "english too");
console.log("ok");
""")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_details_wrap_on_a_cheap_phone(self):
        css = (ROOT / "site/style.css").read_text(encoding="utf-8")
        self.assertRegex(
            css, r"\.rede-details\{[^}]*overflow-wrap:anywhere")


if __name__ == "__main__":
    unittest.main()
