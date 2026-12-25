"""Device-to-device bundles get a door in the installed app (cycle 35).

Reproduced on the 1.6.26 tree before the fix: the page promised
verified bundles travelling device to device, and a grep of the
interface for pacote/bundle found only that sentence -- export and
import lived in the CLI alone, unreachable in the installed app.
Probing the backend the new route would expose also found a real
hole, executed: a 1,962-byte zip repeating one 1 MiB chunk a thousand
times claimed a 1,048,576,000-byte chapter and passed the 512 MB cap,
which only totalled the zip entries; export checked no total at all,
so it could mint a bundle its own importer refused.

Contract: a complete local work exports from its card as one verified
file (no catalog, key or shelf name inside); a received file is proven
whole -- hashes, manifest, transcripts, any signed catalog, real
audio heads, the shelf disk cap -- before a byte is shelved; damaged,
tampered, truncated, traversing, oversize and non-audio bundles refuse
in plain coded words beside the action, storing nothing; a duplicate
is said so, a partial copy is completed, a transcript the bundle does
not carry is counted aloud; neither direction switches the network on
or announces anything; the public page, with no backend, shows no form
and names the installed app. One bundle, one work, about 512 MB: the
format's own cap, said in the interface.
"""

import hashlib
import http.client
import io
import json
import math
import re
import shutil
import struct
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import wave
import zipfile
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

from cypheraudio import network as net
from cypheraudio.bundle import export_bundle, import_bundle
from cypheraudio.manifest import Chapter, WorkManifest
from cypheraudio.network import NetworkError, NetworkService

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
VTT = ("WEBVTT\n\n00:00.000 --> 00:02.000\n"
       "Olá, conhecimento que ninguém pode calar.\n").encode()


def svc(data):
    return NetworkService(data, node_port=0, lan_port=0,
                          sync_interval=3600, enable_dht=False,
                          enable_upnp=False, enable_lan=False,
                          seed_starter=False)


def tone(path, seconds=6, rate=44100, freq=440):
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1); handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"".join(
            struct.pack("<h", int(8000 * math.sin(i * freq / rate)))
            for i in range(rate * seconds)))
    return path


@contextmanager
def served(service):
    from cypheraudio.winlauncher import make_player_server
    with tempfile.TemporaryDirectory() as root:
        Path(root, "index.html").write_text("CypherAudio VOX")
        server = make_player_server(Path(root), "127.0.0.1", 0,
                                    network_service=service)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield f"http://127.0.0.1:{server.server_address[1]}"
        finally:
            server.shutdown(); server.server_close()


def post(url, data, headers=None, raw=False):
    req = urllib.request.Request(
        url, method="POST",
        data=data if raw else json.dumps(data).encode(),
        headers={"X-VOX": "1", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def entry_of(service, work_id):
    return next((w for w in service.status()["works"]
                 if w["work_id"] == work_id), None)


class Door(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = Path(self._tmp.name)
        self.a, self.b = svc(base / "a"), svc(base / "b")
        self.audio = tone(base / "aula.wav")
        self.work = self.a.add_audio(
            self.audio, title="Aula de história", author="Maria",
            license_text="CC0", transcript=VTT)

    def exported(self):
        with served(self.a) as url:
            status, headers, body = post(
                url + "/api/rede/exportar-pacote",
                {"work_id": self.work})
        self.assertEqual(status, 200, body[:200])
        return headers, body

    def import_b(self, body):
        with served(self.b) as url:
            return post(url + "/api/rede/importar-pacote", body, raw=True)

    def test_whole_journey_byte_identical_network_untouched(self):
        key = self.a.ensure_identity()["public_key"]
        self.a.set_shelf_name("Aulas da Maria")
        headers, body = self.exported()
        self.assertRegex(headers["Content-Disposition"],
                         r'filename="vox-Aula-de-historia-[0-9a-f]{8}\.zip"')
        self.assertEqual(int(headers["Content-Length"]), len(body))
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            described = json.loads(z.read("bundle.json"))
        # No identity travels: no catalog, no key, no shelf name.
        self.assertIsNone(described["catalog"])
        self.assertNotIn(key.encode(), body)
        self.assertNotIn("Aulas da Maria".encode(), body)
        status, _h, raw = self.import_b(body)
        self.assertEqual(status, 200, raw[:300])
        got = json.loads(raw)
        self.assertEqual(got["result"]["state"], "imported")
        self.assertEqual(got["result"]["missing_transcripts"], 0)
        row = entry_of(self.b, self.work)
        self.assertTrue(row["local"] and row["pinned"])
        self.assertEqual(row["trust"], "bundle")  # not own, not followed
        self.assertEqual(row["transcript_chapters"], [0])
        self.assertEqual(self.b.own_work_ids, set())
        self.assertEqual(self.b.catalogs, {})
        self.assertFalse(self.a.config["enabled"])
        self.assertFalse(self.b.config["enabled"])
        self.assertTrue(got["status"]["bundles"])
        # The independent oracle: what plays there is the file added
        # here, byte for byte, and the words are the words chosen.
        with served(self.b) as url:
            heard = urllib.request.urlopen(
                f"{url}/api/rede/audio/{self.work}/0", timeout=10).read()
            words = urllib.request.urlopen(
                f"{url}/api/rede/transcricao/{self.work}/0",
                timeout=10).read()
        self.assertEqual(hashlib.sha256(heard).hexdigest(),
                         hashlib.sha256(self.audio.read_bytes()).hexdigest())
        self.assertEqual(words, VTT)
        # And it survives a restart in its own group.
        again = svc(self.b.data_dir)
        self.assertEqual(entry_of(again, self.work)["trust"], "bundle")

    def test_duplicate_said_partial_and_corrupted_completed(self):
        _h, body = self.exported()
        self.assertEqual(json.loads(self.import_b(body)[2])
                         ["result"]["state"], "imported")
        chunks_before = self.b.store.chunk_hashes()
        got = json.loads(self.import_b(body)[2])["result"]
        self.assertEqual(got["state"], "already")
        self.assertEqual(self.b.store.chunk_hashes(), chunks_before)
        # A chunk lost, then a chunk corrupted: the same bundle heals
        # both instead of claiming the work is already here.
        victim = chunks_before[0]
        path = self.b.root / "node" / "chunks" / victim
        for harm in (lambda: path.unlink(),
                     lambda: path.write_bytes(b"x" * path.stat().st_size)):
            harm()
            got = json.loads(self.import_b(body)[2])["result"]
            self.assertEqual(got["state"], "completed")
            self.assertEqual(
                hashlib.sha256(path.read_bytes()).hexdigest(), victim)

    def test_refusals_store_nothing_and_speak_in_codes(self):
        _h, good = self.exported()

        def rebuilt(mutate):
            with zipfile.ZipFile(io.BytesIO(good)) as z:
                entries = [(n, z.read(n)) for n in z.namelist()]
            out = io.BytesIO()
            with zipfile.ZipFile(out, "w") as z:
                for name, data in mutate(entries):
                    z.writestr(name, data)
            return out.getvalue()

        def tamper(entries):
            return [(n, bytes([d[0] ^ 1]) + d[1:]
                     if n.startswith("chunks/") and d else d)
                    if i == 1 else (n, d)
                    for i, (n, d) in enumerate(entries)]

        garbage = b"not audio at all" * 400
        digest = hashlib.sha256(garbage).hexdigest()
        fake = WorkManifest(
            title="Falso", author="X", language="pt-BR", license="CC0",
            chapters=[Chapter(
                id="c1", title="C", start_seconds=0, duration_seconds=9,
                chunk_hashes=[digest], size_bytes=len(garbage),
                language="pt-BR")], created_at="")
        fake_path = Path(self._tmp.name) / "fake.zip"
        export_bundle(fake_path, fake.to_dict(), {digest: garbage})
        bomb_chunk = b"\x00" * 1024 * 1024
        bomb_hash = hashlib.sha256(bomb_chunk).hexdigest()
        bomb = WorkManifest(
            title="Bomba", author="X", language="pt-BR", license="CC0",
            chapters=[Chapter(
                id="c1", title="C", start_seconds=0, duration_seconds=9,
                chunk_hashes=[bomb_hash] * 1000,
                size_bytes=len(bomb_chunk) * 1000, language="pt-BR")],
            created_at="")
        bomb_path = Path(self._tmp.name) / "bomb.zip"
        # Minted past the cap only by naming a bigger one, as a hostile
        # tool would; the door's own cap must still refuse it.
        export_bundle(bomb_path, bomb.to_dict(), {bomb_hash: bomb_chunk},
                      max_total_bytes=4_000_000_000)
        # Our exporter stores audio chunks now (cycle 43); a hostile
        # tool deflates them, so the bomb is re-coated the hostile way
        # and the door must still refuse the small file.
        with zipfile.ZipFile(bomb_path) as z:
            entries = [(n, z.read(n)) for n in z.namelist()]
        with zipfile.ZipFile(bomb_path, "w",
                             compression=zipfile.ZIP_DEFLATED) as z:
            for name, data in entries:
                z.writestr(name, data)
        self.assertLess(bomb_path.stat().st_size, 64 * 1024)
        cases = [
            (b"isto nao e um zip", "bundle_invalid"),
            (good[:len(good) // 2], "bundle_invalid"),       # truncated
            (rebuilt(tamper), "bundle_invalid"),              # tampered
            (rebuilt(lambda e: e + [("../fora.txt", b"x")]),
             "bundle_invalid"),                               # traversal
            (rebuilt(lambda e: [x for i, x in enumerate(e) if i != 1]),
             "bundle_invalid"),                               # a block gone
            (fake_path.read_bytes(), "bundle_not_audio"),
            (bomb_path.read_bytes(), "bundle_too_large"),
            (b"", "bundle_invalid"),
        ]
        for body, code in cases:
            with self.subTest(code=code, size=len(body)):
                status, _h2, raw = self.import_b(body)
                self.assertEqual(status, 400, raw[:200])
                self.assertEqual(json.loads(raw)["codigo"], code)
                self.assertIn("nada foi", json.loads(raw)["erro"].lower())
                self.assertEqual(self.b.store.manifest_ids(), [])
                self.assertEqual(self.b.store.chunk_hashes(), [])
                self.assertEqual(self.b.status()["works"], [])

    def test_oversize_body_refused_before_it_travels(self):
        with served(self.b) as url:
            host, port = url.removeprefix("http://").split(":")
            conn = http.client.HTTPConnection(host, int(port), timeout=10)
            conn.putrequest("POST", "/api/rede/importar-pacote")
            conn.putheader("X-VOX", "1")
            conn.putheader("Content-Length",
                           str(net.MAX_BUNDLE_FILE_BYTES + 1))
            conn.endheaders()
            answer = conn.getresponse()
            self.assertEqual(answer.status, 400)
            self.assertEqual(json.loads(answer.read())["codigo"],
                             "bundle_too_large")
            conn.close()

    def test_shelf_cap_and_blocked_and_missing_words(self):
        _h, body = self.exported()
        path = Path(self._tmp.name) / "p.zip"; path.write_bytes(body)
        # Room for the file, not for blocks plus the playable copy.
        with mock.patch.object(net, "MAX_STORE_BYTES", len(body)):
            with self.assertRaises(NetworkError) as caught:
                self.b.import_bundle_file(path)
        self.assertEqual(caught.exception.code, "bundle_no_space")
        self.assertEqual(self.b.store.chunk_hashes(), [])
        self.b.block_work(self.work)
        status, _h2, raw = self.import_b(body)
        self.assertEqual(json.loads(raw)["codigo"], "bundle_blocked")
        self.assertEqual(self.b.store.chunk_hashes(), [])
        # A bundle without the declared words: the audio enters, the
        # absence is counted, no transcript is promised.
        manifest = self.a._manifest_of(self.work)
        chunks = {h: self.a.store.get_chunk(h)
                  for c in manifest.chapters for h in c.chunk_hashes}
        bare = Path(self._tmp.name) / "bare.zip"
        export_bundle(bare, manifest.to_dict(), chunks)
        c = svc(Path(self._tmp.name) / "c")
        got = c.import_bundle_file(bare)
        self.assertEqual((got["state"], got["missing_transcripts"]),
                         ("imported", 1))
        self.assertEqual(entry_of(c, self.work)["transcript_chapters"], [])
        self.assertTrue(entry_of(c, self.work)["local"])

    def test_a_signed_catalog_rides_verified_and_stays_out(self):
        manifest = self.a._manifest_of(self.work)
        chunks = {h: self.a.store.get_chunk(h)
                  for c in manifest.chapters for h in c.chunk_hashes}
        words = {c.id: VTT.decode() for c in manifest.chapters}
        path = Path(self._tmp.name) / "cat.zip"
        export_bundle(path, manifest.to_dict(), chunks,
                      catalog_dict=self.a.my_catalog().to_dict(),
                      transcripts=words)
        got = self.b.import_bundle_file(path)
        self.assertEqual(got["state"], "imported")
        self.assertEqual(self.b.catalogs, {})  # only the chosen work

    def test_export_refuses_incomplete_blocked_busy_huge_unknown(self):
        def code_of(service, work_id):
            with served(service) as url:
                status, _h, raw = post(url + "/api/rede/exportar-pacote",
                                       {"work_id": work_id})
            self.assertEqual(status, 400, raw[:200])
            return json.loads(raw)["codigo"]

        self.assertEqual(code_of(self.a, "0" * 64), "bundle_unknown")
        self.assertEqual(code_of(self.a, "../etc"), "bundle_unknown")
        self.a._downloading.add(self.work)
        self.assertEqual(code_of(self.a, self.work), "bundle_busy")
        self.a._downloading.clear()
        manifest = self.a._manifest_of(self.work)
        words = manifest.chapters[0].transcript_hash
        kept = self.a.store.get_chunk(words)
        (self.a.root / "node" / "chunks" / words).unlink()
        # Cycle 38: a missing optional transcript no longer refuses
        # (it is counted aloud); missing audio below still does.
        tmp, _name, missing = self.a.export_bundle(self.work)
        self.assertEqual(missing, 1); tmp.unlink()
        self.a.store.put_chunk(words, kept)
        victim = manifest.chapters[0].chunk_hashes[0]
        (self.a.root / "node" / "chunks" / victim).write_bytes(b"podre")
        self.assertEqual(code_of(self.a, self.work), "bundle_incomplete")
        self.a.block_work(self.work)
        self.assertEqual(code_of(self.a, self.work), "bundle_blocked")
        # A work past the format cap refuses before any chunk is read.
        chunk = b"\x00" * 1024 * 1024
        digest = hashlib.sha256(chunk).hexdigest()
        huge = WorkManifest(
            title="Grande", author="X", language="pt-BR", license="CC0",
            chapters=[Chapter(
                id="c1", title="C", start_seconds=0, duration_seconds=9,
                chunk_hashes=[digest] * 600,
                size_bytes=len(chunk) * 600, language="pt-BR")],
            created_at="")
        self.b.store.put_manifest(huge.work_id, huge.to_dict())
        self.assertEqual(code_of(self.b, huge.work_id), "bundle_too_large")
        self.assertEqual(list(self.a.root.glob(".bundle-*")), [])

    def test_the_same_gate_as_every_mutation(self):
        _h, body = self.exported()
        with served(self.b) as url:
            for path, data, headers in (
                    ("/api/rede/importar-pacote", body, {}),
                    ("/api/rede/exportar-pacote",
                     json.dumps({"work_id": self.work}).encode(), {}),
                    ("/api/rede/importar-pacote", body,
                     {"X-VOX": "1", "Host": "evil.example"})):
                req = urllib.request.Request(url + path, method="POST",
                                             data=data, headers=headers)
                with self.assertRaises(urllib.error.HTTPError) as caught:
                    urllib.request.urlopen(req, timeout=10)
                self.assertEqual(caught.exception.code, 403, path)
            with self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(url + "/api/rede/importar-pacote",
                                       timeout=10)
            self.assertEqual(caught.exception.code, 405)
        self.assertEqual(self.b.store.chunk_hashes(), [])

    def test_hostile_title_travels_as_data_with_a_safe_name(self):
        other = tone(Path(self._tmp.name) / "x.wav", seconds=2, freq=660)
        title = '../../<script>alert(1)</script> "Aula" \\o/'
        work = self.a.add_audio(other, title=title, author="Eva",
                                license_text="CC0")
        with served(self.a) as url:
            status, headers, body = post(
                url + "/api/rede/exportar-pacote", {"work_id": work})
        self.assertEqual(status, 200)
        name = re.search(r'filename="([^"]+)"',
                         headers["Content-Disposition"]).group(1)
        self.assertRegex(name, r"^vox-[A-Za-z0-9-]+-[0-9a-f]{8}\.zip$")
        got = json.loads(self.import_b(body)[2])["result"]
        self.assertEqual(got["title"], title)  # exact, as data
        self.assertEqual(entry_of(self.b, work)["title"], title)


class FormatCap(unittest.TestCase):
    def test_repeated_chunk_and_declared_total_both_capped(self):
        chunk = b"\x00" * 1024 * 1024
        digest = hashlib.sha256(chunk).hexdigest()
        manifest = WorkManifest(
            title="Bomba", author="X", language="pt-BR", license="CC0",
            chapters=[Chapter(
                id="c1", title="C", start_seconds=0, duration_seconds=9,
                chunk_hashes=[digest] * 1000,
                size_bytes=len(chunk) * 1000, language="pt-BR")],
            created_at="")
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "b.zip"
            with self.assertRaisesRegex(ValueError, "exceeds the cap"):
                export_bundle(path, manifest.to_dict(), {digest: chunk})
            self.assertFalse(path.exists())
            export_bundle(path, manifest.to_dict(), {digest: chunk},
                          max_total_bytes=4_000_000_000)
            with self.assertRaisesRegex(ValueError, "exceeds the cap"):
                import_bundle(path)
            # Declared entries past the cap refuse at export too, so
            # export never mints what its importer would refuse.
            small = WorkManifest(
                title="Pequena", author="X", language="pt-BR",
                license="CC0", chapters=[Chapter(
                    id="c1", title="C", start_seconds=0,
                    duration_seconds=9, chunk_hashes=[digest],
                    size_bytes=len(chunk), language="pt-BR")],
                created_at="")
            with self.assertRaisesRegex(ValueError, "exceeds the cap"):
                export_bundle(Path(d) / "s.zip", small.to_dict(),
                              {digest: chunk},
                              max_total_bytes=len(chunk) + 10)


def fn(name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, APP, re.S)
    assert m, name
    return m.group(0)


@unittest.skipUnless(shutil.which("node"), "node not available")
class Interface(unittest.TestCase):
    """Node with stubs, labelled as such: the real card, words and
    flows, no browser. The 360 px shape is the wrapping card-actions
    row every other button already rides, pinned below."""

    def test_card_form_words_and_hostile_title(self):
        strings = re.search(
            r'const SITE_URL = "[^"]+";\nconst STR = \{.*?\n\};',
            APP, re.S).group(0)
        strings += ("\n" + re.search(
            r"const NET_STR = \{.*?\n\};", APP, re.S).group(0)
            + "\nfor (const l of Object.keys(NET_STR))"
            " Object.assign(STR[l], NET_STR[l]);")  # cycle 84: rede* words live in net.js (NET_STR), merged in load order
        keys = re.search(r"const NET_ERROR_KEYS = \{.*?\n\};",
                         APP, re.S).group(0)
        stubs = """
let lang = "pt"; let netStatus = { downloads: {}, bundles: true };
const must = (c, m) => { if (!c) { console.error(m); process.exit(1); } };
class El { constructor() { this._html = ""; this.className = ""; }
  set innerHTML(v) { this._html = v; } get innerHTML() { return this._html; } }
const document = { createElement: () => new El() };
const netListenWaiting = new Set(); const netBundleBusy = new Set();
const netCardState = {};
const splitReasonText = () => "";
"""
        code = stubs + strings + "\n" + keys + "\n".join(
            fn(n) for n in ("esc", "named", "setText", "fmt", "initials", "licenseWord",
                            "curatorName", "fmtBytes", "chaptersOf", "playableOf",
                            "netMsgText", "netErrorState", "netCardMsgHtml",
                            "chapterRanges", "partialHeldOf", "saneWhen", "firstSeenWhen", "arrivedWords",
                            "downloadIntentOf", "intentTryWhen", "intentLineOf", "netWorkCard"))
        proc = _run_node(code + """
const base = { work_id: "a".repeat(64), title: "Aulas", author: "Maria",
  license: "CC0", total_size_bytes: 12 * 1024 * 1024, trust: "bundle",
  local: true, pinned: true, chapter_count: 1, transcript_chapters: [],
  playable_chapters: [0] };
let html = netWorkCard(base, STR.pt).innerHTML;
must(html.includes("data-net-bundle="), "the door is on a local card");
must(html.includes("≈ 12,0 MB"), "size said before the tap: " + html);
must(!netWorkCard({ ...base, local: false }, STR.pt).innerHTML
  .includes("data-net-bundle="), "never for a work not here");
netStatus = { downloads: {} };
must(!netWorkCard(base, STR.pt).innerHTML.includes("data-net-bundle="),
     "an older local app shows no door it cannot serve");
netStatus = { downloads: {}, bundles: true };
netBundleBusy.add(base.work_id);
must(netWorkCard(base, STR.pt).innerHTML.includes("disabled data-net-bundle="),
     "one bundle at a time per card");
netBundleBusy.clear();
const hostile = '../../<script>alert(1)</' + 'script> "Aula"';
html = netWorkCard({ ...base, title: hostile }, STR.pt).innerHTML;
must(!html.includes("<script>") && html.includes("&lt;script&gt;"),
     "a bundle title is data, never markup");
netCardState["obra:" + base.work_id] =
  { key: "redeBundleImported", args: [hostile, 1] };
html = netWorkCard(base, STR.pt).innerHTML;
must(!html.includes("<script>"), "and in the word beside the action");
must(html.includes("transcrição de 1 capítulo não veio"),
     "missing words counted aloud");
for (const code of ["bundle_invalid", "bundle_too_large", "bundle_blocked",
    "bundle_no_space", "bundle_not_audio", "bundle_incomplete",
    "bundle_unknown", "bundle_busy", "bundle_disk"]) {
  const state = netErrorState({ codigo: code, parametros: [],
                                message: "palavras do servidor" });
  lang = "pt"; const pt = netMsgText(state);
  lang = "en"; const en = netMsgText(state);
  must(pt && en && pt !== en && !en.includes("servidor"),
       code + " speaks both languages: " + pt + " / " + en);
}
lang = "en";
must(netWorkCard(base, STR.en).innerHTML.includes("≈ 12.0 MB"),
     "english card, english size");
must(STR.pt.redeBundleText.includes("não liga a rede")
  && STR.en.redeBundleText.includes("does not switch the network on"),
  "the form says the network stays as it was");
must(STR.pt.redeBundleText.includes("512 MB")
  && STR.pt.redeBundleGroup.length > 0, "cap and group named");
console.log("ok");
""")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_flows_post_under_the_gate_and_answer_beside_the_action(self):
        strings = re.search(
            r'const SITE_URL = "[^"]+";\nconst STR = \{.*?\n\};',
            APP, re.S).group(0)
        strings += ("\n" + re.search(
            r"const NET_STR = \{.*?\n\};", APP, re.S).group(0)
            + "\nfor (const l of Object.keys(NET_STR))"
            " Object.assign(STR[l], NET_STR[l]);")  # cycle 84: rede* words live in net.js (NET_STR), merged in load order
        cap = re.search(r"const BUNDLE_FILE_MAX_BYTES = [^;]+;",
                        APP).group(0)
        stubs = """
let lang = "pt";
const must = (c, m) => { if (!c) { console.error(m); process.exit(1); } };
const netBundleBusy = new Set();
let card = [], form = [], calls = [], refreshed = 0, saved = null;
const netCardMsg = (id, key, args) => card.push([id, key, args]);
const netCardError = (id, e) => card.push([id, "erro", e.codigo]);
const netFormMsg = (f, key, args) => form.push([f, key, args]);
const netFormError = (f, e) => form.push([f, "erro", e.codigo]);
const renderNetwork = () => {};
let netBundleImported = null;
const renderBundleListen = () => {};
const revealImportedNetWork = () => {};
const netRefresh = () => { refreshed += 1; return Promise.resolve(); };
const input = { disabled: false, value: "x", hidden: true, textContent: "",
  setAttribute() {}, removeAttribute() {} };
const $ = () => input;
const netFormState = {};
const renderNetFormMsgs = () => {};
let xhrAnswer = null;
class XMLHttpRequest {
  constructor() { this.upload = {}; this.headers = {}; }
  open(m, path) { this.method = m; this.path = path; }
  setRequestHeader(k, v) { this.headers[k] = v; }
  send(body) { calls.push([this.path,
      { method: this.method, headers: this.headers, body }]);
    this.status = xhrAnswer.status;
    this.responseText = JSON.stringify(xhrAnswer.data);
    setTimeout(() => this.onload(), 0); }
  abort() { if (this.onabort) this.onabort(); }
}
const document = { createElement: () => ({ click() { saved = this.download; },
  remove() {} }), body: { appendChild() {} } };
const window = { setTimeout: () => {} };
const URL = { createObjectURL: () => "blob:x", revokeObjectURL: () => {} };
let answer = null;
const fetch = (path, opts) => { calls.push([path, opts]);
  return Promise.resolve(answer); };
"""
        code = stubs + strings + "\n" + cap + "\n".join(
            fn(n) for n in ("fmtBytes", "bundleRefusal", "exportNetBundle",
                            "cancelBundleImport",
                            "renderNetBundleProgress", "sendBundleFile",
                            "importNetBundle"))
        # netBundleImporting lives between the two flows in the app.
        code = code.replace("function importNetBundle",
                            "let netBundleImporting = false;\n"
                            "let netBundleState = null;\n"
                            "let netBundleXhr = null;\n"
                            "let netBundleCancelled = null;\n"
                            "function importNetBundle", 1)
        proc = _run_node(code + """
(async () => {
  answer = { ok: true, headers: { get: () =>
      'attachment; filename="vox-Aula-12345678.zip"' },
    blob: () => Promise.resolve({ size: 2048 }) };
  exportNetBundle("a".repeat(64));
  exportNetBundle("a".repeat(64));  /* held: one request */
  await new Promise((r) => setTimeout(r, 10));
  must(calls.length === 1 && calls[0][0] === "/api/rede/exportar-pacote"
    && calls[0][1].method === "POST"
    && calls[0][1].headers["X-VOX"] === "1", "export under the gate");
  must(saved === "vox-Aula-12345678.zip", "saved under the app's name");
  must(card.at(-1)[1] === "redeBundleDone" && card.at(-1)[2][0] === 2048,
       "exact size when ready");
  answer = { ok: false, status: 400, json: () => Promise.resolve(
    { erro: "x", codigo: "bundle_incomplete", parametros: [] }) };
  exportNetBundle("b".repeat(64));
  await new Promise((r) => setTimeout(r, 10));
  must(card.at(-1)[1] === "erro" && card.at(-1)[2] === "bundle_incomplete",
       "a refusal is words on the card, never a broken download");
  importNetBundle({ size: BUNDLE_FILE_MAX_BYTES + 1 });
  must(form.at(-1)[1] === "redeBundleErrTooLarge" && calls.length === 2,
       "a huge wrong file never travels");
  xhrAnswer = { status: 200, data: { result:
    { state: "already", title: "<b>Aula</b>", missing_transcripts: 0 } } };
  importNetBundle({ size: 99 });
  await new Promise((r) => setTimeout(r, 10));
  must(calls.at(-1)[0] === "/api/rede/importar-pacote"
    && calls.at(-1)[1].headers["X-VOX"] === "1", "import under the gate");
  must(form.at(-1)[1] === "redeBundleAlready"
    && form.at(-1)[2][0] === "<b>Aula</b>", "duplicate said, title as data");
  must(refreshed === 1 && input.value === "" && !input.disabled,
       "list refreshed, form usable again");
  xhrAnswer = { status: 400, data:
    { erro: "x", codigo: "bundle_invalid", parametros: [] } };
  importNetBundle({ size: 99 });
  await new Promise((r) => setTimeout(r, 10));
  must(form.at(-1)[1] === "erro" && form.at(-1)[2] === "bundle_invalid",
       "tampered answers beside the form");
  console.log("ok");
})();
""")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_public_page_promises_only_the_installed_door(self):
        html = (ROOT / "site/index.html").read_text(encoding="utf-8")
        page = (html + "\n" + (ROOT / "site/net.js").read_text(
            encoding="utf-8"))  # cycle 86: #rede is net.js's injected template, in load order
        self.assertIn('id="redeBundleBox" hidden', page)
        self.assertIn("também no aplicativo instalado, cada obra", html)
        # The section itself is loopback-only; the box also waits for
        # the local app to say it has the door.
        self.assertIn("bundleBox.hidden = !st.bundles", APP)
        self.assertIn('["bundle", d.redeBundleGroup, ""]', APP)
        css = (ROOT / "site/style.css").read_text(encoding="utf-8")
        self.assertRegex(css, r"\.card-actions\{[^}]*flex-wrap:wrap")
        # The interface cap is the backend's, not a second guess.
        self.assertIn("512000000 + 4 * 1024 * 1024", APP)
        self.assertEqual(net.MAX_BUNDLE_FILE_BYTES,
                         512000000 + 4 * 1024 * 1024)


if __name__ == "__main__":
    unittest.main()
