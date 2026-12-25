"""Preview and consent before a bundle lands (cycle 44).

Hidden clients (cycle 43) executed the gap: a 2,427-byte zip repeating
one chunk materialized 394 MB inside every declared cap, the interface
showing only the file size, and the prune could evict unpinned
downloads without naming them anywhere. Reproduced again on 1.6.35
before the fix, scaled: a 263,386-byte bundle became 26,271,000 bytes
of audio with no preview at all, and on a synthetic shrunk shelf the
import evicted an unpinned work whose name appeared in no result.

Contract: choosing a file previews only -- work, real size per
reference, chapters, transcripts, duplicate/partial, room wanted, and
exactly which unpinned works would leave (or that it does not fit) --
storing and pruning nothing, caps decided from headers before
anything is decompressed, and honestly not claiming the chunk hashes
or the audio, which the import still proves. The consent token binds
the file's sha256 to the named evictions: the import evicts a subset
of those or refuses whole (moved shelf, swapped file), removing
nothing. An older backend imports nothing blind.
"""

import hashlib
import io
import json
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
from cypheraudio.bundle import export_bundle
from cypheraudio.manifest import Chapter, WorkManifest
from cypheraudio.network import NetworkError, NetworkService

ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n" + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, load order
CHUNK = (b"\xff\xfb\x90\x00" + b"\x00" * 413) * 630   # 262,710 B frames
HASH = hashlib.sha256(CHUNK).hexdigest()


def svc(data):
    return NetworkService(data, node_port=0, lan_port=0,
                          sync_interval=3600, enable_dht=False,
                          enable_upnp=False, enable_lan=False,
                          seed_starter=False)


def bundle(path, title="Obra nova", reps=10, chunk=CHUNK, transcript=None):
    digest = hashlib.sha256(chunk).hexdigest()
    chapter = Chapter(id="c1", title="Um", start_seconds=0,
                      duration_seconds=3600, chunk_hashes=[digest] * reps,
                      size_bytes=len(chunk) * reps,
                      transcript_hash=hashlib.sha256(
                          transcript.encode()).hexdigest()
                      if transcript else None)
    manifest = WorkManifest(title=title, author="Maria", language="pt-BR",
                            license="CC0", chapters=[chapter])
    export_bundle(path, manifest.to_dict(), {digest: chunk},
                  transcripts={"c1": transcript} if transcript else None)
    return manifest


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def snapshot(service):
    return sorted((str(p.relative_to(service.root)), p.stat().st_size)
                  for p in service.root.rglob("*") if p.is_file())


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


def post(url, data, headers=None):
    req = urllib.request.Request(
        url, method="POST", data=data,
        headers={"X-VOX": "1", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


class Preview(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.s = svc(self.base / "s")

    def shelve(self, title, seconds=20, freq=1, downloaded=1000):
        """A real local work, then an unpinned download on paper."""
        path = self.base / f"{title}.wav"
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050)
            w.writeframes(b"".join(
                struct.pack("<h", (i * freq) % 8000)
                for i in range(22050 * seconds)))
        work = self.s.add_audio(path, title=title, author="Teste",
                                license_text="CC0")
        self.s.materialize(work)
        self.s.own_work_ids.discard(work)
        self.s.downloaded_at[work] = downloaded
        self.s.config["pinned"] = [p for p in self.s.config["pinned"]
                                   if p != work]
        return work

    def test_amplified_bundle_is_measured_and_nothing_is_stored(self):
        manifest = bundle(self.base / "amp.zip", reps=100)
        before = snapshot(self.s)
        p = self.s.preview_bundle_file(self.base / "amp.zip",
                                       sha(self.base / "amp.zip"))
        # Independent oracle: the repeated chunk, counted per reference.
        self.assertEqual(p["total_size_bytes"], len(CHUNK) * 100)
        self.assertLess(p["file_bytes"], len(CHUNK) * 2)
        self.assertGreaterEqual(p["needed_bytes"], len(CHUNK) * 100)
        self.assertEqual((p["title"], p["author"], p["chapters"],
                          p["state"], p["fits"], p["evictions"]),
                         ("Obra nova", "Maria", 1, "new", True, []))
        self.assertTrue(p["token"])
        self.assertEqual(snapshot(self.s), before)   # no write, no prune
        self.assertIsNone(self.s._manifest_of(manifest.work_id))

    def test_evictions_are_named_exactly_and_only_those_leave(self):
        old = self.shelve("Antiga nao fixada", downloaded=1000)
        pinned = self.shelve("Fixada", seconds=4, freq=3, downloaded=500)
        self.s.config["pinned"] = [pinned]
        bundle(self.base / "new.zip", reps=10)
        with mock.patch.object(net, "MAX_STORE_BYTES", 3_600_000):
            before = snapshot(self.s)
            p = self.s.preview_bundle_file(self.base / "new.zip",
                                           sha(self.base / "new.zip"))
            self.assertEqual(snapshot(self.s), before)
            self.assertTrue(p["fits"])
            self.assertEqual([e["work_id"] for e in p["evictions"]], [old])
            self.assertEqual(p["evictions"][0]["title"], "Antiga nao fixada")
            result = self.s.import_bundle_file(
                self.base / "new.zip",
                _preview=(p["token"], sha(self.base / "new.zip")))
        self.assertEqual(result["evicted"], [old])
        self.assertIsNone(self.s._manifest_of(old))
        self.assertIsNotNone(self.s._manifest_of(pinned))  # pinned never
        self.assertIsNotNone(self.s._manifest_of(result["work_id"]))

    def test_a_moved_shelf_refuses_whole_and_removes_nothing(self):
        old = self.shelve("Antiga", downloaded=1000)
        manifest = bundle(self.base / "new.zip", reps=10)
        with mock.patch.object(net, "MAX_STORE_BYTES", 3_600_000):
            p = self.s.preview_bundle_file(self.base / "new.zip",
                                           sha(self.base / "new.zip"))
            self.assertEqual([e["work_id"] for e in p["evictions"]], [old])
            # The shelf moves: the named work gets pinned, so making
            # room would now take a work nobody consented to (or fail).
            self.s.config["pinned"] = [old]
            other = self.shelve("Outra", seconds=10, freq=7,
                                downloaded=2000)
            with self.assertRaises(NetworkError) as caught:
                self.s.import_bundle_file(
                    self.base / "new.zip",
                    _preview=(p["token"], sha(self.base / "new.zip")))
            self.assertEqual(caught.exception.code, "bundle_changed")
            # The token is spent: a replay refuses too.
            with self.assertRaises(NetworkError):
                self.s.import_bundle_file(
                    self.base / "new.zip",
                    _preview=(p["token"], sha(self.base / "new.zip")))
        self.assertIsNotNone(self.s._manifest_of(old))
        self.assertIsNotNone(self.s._manifest_of(other))
        self.assertIsNone(self.s._manifest_of(manifest.work_id))

    def test_a_swapped_file_and_a_forged_token_refuse(self):
        bundle(self.base / "a.zip", reps=2)
        other = bundle(self.base / "b.zip", title="Outra obra", reps=2)
        p = self.s.preview_bundle_file(self.base / "a.zip",
                                       sha(self.base / "a.zip"))
        with self.assertRaises(NetworkError) as caught:
            self.s.import_bundle_file(
                self.base / "b.zip",
                _preview=(p["token"], sha(self.base / "b.zip")))
        self.assertEqual(caught.exception.code, "bundle_changed")
        with self.assertRaises(NetworkError):
            self.s.import_bundle_file(
                self.base / "b.zip",
                _preview=("0" * 32, sha(self.base / "b.zip")))
        self.assertIsNone(self.s._manifest_of(other.work_id))

    def test_does_not_fit_is_said_before_with_no_token(self):
        self.shelve("Antiga", downloaded=1000)
        bundle(self.base / "new.zip", reps=10)
        with mock.patch.object(net, "MAX_STORE_BYTES", 1_000_000):
            before = snapshot(self.s)
            p = self.s.preview_bundle_file(self.base / "new.zip",
                                           sha(self.base / "new.zip"))
        self.assertFalse(p["fits"])
        self.assertEqual(p["token"], "")
        self.assertEqual(snapshot(self.s), before)

    def test_duplicate_partial_and_transcript_are_said(self):
        manifest = bundle(self.base / "t.zip", reps=2,
                          transcript="WEBVTT\n\n00:00.000 --> 00:02.000\n"
                                     "Ola.\n")
        p = self.s.preview_bundle_file(self.base / "t.zip",
                                       sha(self.base / "t.zip"))
        self.assertEqual((p["transcripts"], p["missing_transcripts"]),
                         (1, 0))
        self.s.import_bundle_file(self.base / "t.zip",
                                  _preview=(p["token"],
                                            sha(self.base / "t.zip")))
        again = self.s.preview_bundle_file(self.base / "t.zip",
                                           sha(self.base / "t.zip"))
        self.assertEqual((again["state"], again["needed_bytes"],
                          again["evictions"]), ("already", 0, []))
        # Partial: the chunk goes, the manifest stays.
        (self.s.root / "node" / "chunks" / HASH).unlink()
        self.s._disk_forget_cache()
        partial = self.s.preview_bundle_file(self.base / "t.zip",
                                             sha(self.base / "t.zip"))
        self.assertEqual(partial["state"], "partial")
        self.assertIsNotNone(self.s._manifest_of(manifest.work_id))

    def test_hostile_headers_refuse_and_tampered_bytes_fail_at_import(self):
        # Over the cap per reference: refused from headers, unread.
        with self.assertRaises(Exception):
            bundle(self.base / "huge.zip", reps=3000)
        many = self.base / "many.zip"
        with zipfile.ZipFile(many, "w", zipfile.ZIP_DEFLATED) as z:
            for i in range(4097):
                z.writestr(f"x{i}", b"0" * 1000)
        with self.assertRaises(NetworkError) as caught:
            self.s.preview_bundle_file(many, sha(many))
        self.assertEqual(caught.exception.code, "bundle_invalid")
        # Same sizes, wrong chunk bytes: the preview honestly cannot
        # know (hashes unread); the import is the judge and refuses.
        manifest = bundle(self.base / "ok.zip", reps=2)
        raw = {}
        with zipfile.ZipFile(self.base / "ok.zip") as z:
            raw = {n: z.read(n) for n in z.namelist()}
        name = next(n for n in raw if n != "bundle.json")
        raw[name] = bytes([raw[name][0] ^ 1]) + raw[name][1:]
        evil = self.base / "evil.zip"
        with zipfile.ZipFile(evil, "w", zipfile.ZIP_STORED) as z:
            for n, data in raw.items():
                z.writestr(n, data)
        p = self.s.preview_bundle_file(evil, sha(evil))
        with self.assertRaises(NetworkError) as caught:
            self.s.import_bundle_file(evil, _preview=(p["token"], sha(evil)))
        self.assertEqual(caught.exception.code, "bundle_invalid")
        self.assertIsNone(self.s._manifest_of(manifest.work_id))

    def test_routes_gate_preview_and_consented_import(self):
        manifest = bundle(self.base / "r.zip", reps=2)
        body = (self.base / "r.zip").read_bytes()
        with served(self.s) as url:
            req = urllib.request.Request(url + "/api/rede/previa-pacote",
                                         method="POST", data=body)
            with self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(req, timeout=30)
            self.assertIn(caught.exception.code, (400, 403))  # no X-VOX
            status, raw = post(url + "/api/rede/previa-pacote", body)
            self.assertEqual(status, 200, raw[:200])
            p = json.loads(raw)["preview"]
            self.assertEqual(p["work_id"], manifest.work_id)
            self.assertIsNone(self.s._manifest_of(manifest.work_id))
            status, raw = post(
                url + "/api/rede/importar-pacote?previa=" + p["token"],
                body)
            self.assertEqual(status, 200, raw[:200])
            self.assertEqual(json.loads(raw)["result"]["state"], "imported")
            self.assertTrue(json.loads(raw)["status"]["bundle_preview"])
            # A spent token over HTTP refuses in coded words.
            status, raw = post(
                url + "/api/rede/importar-pacote?previa=" + p["token"],
                body)
            self.assertEqual(json.loads(raw).get("codigo"), "bundle_changed")

    def test_device_to_device_chain_still_works_through_preview(self):
        a = svc(self.base / "a"); c = svc(self.base / "c")
        path = self.base / "aula.wav"
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050)
            w.writeframes(b"\x10\x00" * 22050 * 3)
        work = a.add_audio(path, title="Aula", author="Maria",
                           license_text="CC0")
        for source, target in ((a, self.s), (self.s, c)):
            tmp, _name, _missing = source.export_bundle(work)
            p = target.preview_bundle_file(tmp, sha(tmp))
            self.assertEqual(p["state"], "new")
            result = target.import_bundle_file(
                tmp, _preview=(p["token"], sha(tmp)))
            self.assertEqual(result["state"], "imported")
        self.assertIsNotNone(c._manifest_of(work))


NODE = unittest.skipUnless(shutil.which("node"), "node not available")


def fn(name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, APP, re.S)
    return m.group(0) if m else ""  # absent: the test fails, not collection


STRINGS = re.search(r'const SITE_URL = "[^"]+";\nconst STR = \{.*?\n\};',
                    APP, re.S).group(0)
# cycle 84: the rede* words live in net.js (NET_STR); merge them into
# STR in load order, exactly as net.js itself does when it loads.
STRINGS += ("\n" + re.search(r"const NET_STR = \{.*?\n\};", APP, re.S).group(0)
            + "\nfor (const l of Object.keys(NET_STR))"
            " Object.assign(STR[l], NET_STR[l]);")
CAP = re.search(r"const BUNDLE_FILE_MAX_BYTES = [^;]+;", APP).group(0)
STUBS = """
let lang = "pt";
const must = (c, m) => { if (!c) { console.error(m); process.exit(1); } };
let form = [], imported = [];
const netFormMsg = (f, key, args) => form.push([f, key, args]);
const netFormError = (f, e) => form.push([f, "erro", e.codigo, e.message]);
let netBundleImported = null, netBundleImporting = false;
let netStatus = { bundle_preview: true };
const netFormState = {};
const renderNetFormMsgs = () => {};
const importNetBundle = (file, token) => imported.push([file, token]);
const els = {};
const $ = (id) => els[id] ||= { disabled: false, value: "x", hidden: true,
  textContent: "", focus() { this.focused = true; } };
let calls = [], answer = null;
const fetch = (path, opts) => { calls.push([path, opts]);
  return Promise.resolve(answer); };
const tick = () => new Promise((r) => setTimeout(r, 10));
"""
CODE = STUBS + STRINGS + "\n" + CAP + "\nlet netBundlePending = null;\n" \
    + "\n".join(fn(n) for n in ("fmtBytes", "bundleRefusal",
                                "renderBundlePreview", "closeBundlePreview",
                                "previewNetBundle", "confirmBundlePreview"))


@NODE
class Interface(unittest.TestCase):
    def run_js(self, script):
        p = subprocess.run(["node", "-e", CODE + script],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_choose_previews_names_eviction_then_one_consent(self):
        self.run_js("""
(async () => {
  const file = { size: 2427, name: "p.zip" };
  answer = { ok: true, json: () => Promise.resolve({ preview: {
    token: "tok", title: "<img src=x onerror=1>", author: "Maria",
    chapters: 2, total_size_bytes: 394065192, file_bytes: 2427,
    needed_bytes: 400000000, transcripts: 0, missing_transcripts: 1,
    state: "new", fits: true,
    evictions: [{ work_id: "a", title: "Aulas antigas", author: "" }] } }) };
  previewNetBundle(file);
  previewNetBundle(file);  /* double tap: one request */
  must(calls.length === 1 && calls[0][0] === "/api/rede/previa-pacote"
    && calls[0][1].headers["X-VOX"] === "1" && calls[0][1].body === file,
    "preview under the gate, nothing imported");
  must(imported.length === 0, "choosing imports nothing");
  await tick();
  const text = $("redeBundlePreviewText").textContent;
  must(!$("redeBundlePreview").hidden && text.includes("375")
    && text.includes("Aulas antigas") && text.includes("não fixou")
    && text.includes("ainda confere cada bloco")
    && text.includes("<img src=x onerror=1>"),
    "real size, named eviction, honest check, title as text: " + text);
  must($("redeBundleImport").focused, "keyboard lands on Import");
  confirmBundlePreview();
  confirmBundlePreview();  /* one consent, one import */
  must(imported.length === 1 && imported[0][0] === file
    && imported[0][1] === "tok", "the same File, with its token");
  /* English carries the same facts. */
  const en = STR.en.redeBundlePreviewLines({ title: "T", author: "",
    chapters: 1, total_size_bytes: 10, file_bytes: 5, needed_bytes: 12,
    transcripts: 0, missing_transcripts: 0, state: "already",
    fits: true, evictions: [] }).join(" ");
  must(en.includes("already have") && en.includes("still checks"), en);
})();
""")

    def test_cancel_not_fitting_and_old_backend(self):
        self.run_js("""
(async () => {
  answer = { ok: true, json: () => Promise.resolve({ preview: {
    token: "", title: "Grande", author: "", chapters: 1,
    total_size_bytes: 500000000, file_bytes: 99, needed_bytes: 900000000,
    transcripts: 0, missing_transcripts: 0, state: "new", fits: false,
    evictions: [] } }) };
  previewNetBundle({ size: 99 });
  await tick();
  must($("redeBundleImport").hidden
    && $("redeBundlePreviewText").textContent.includes("Não cabe"),
    "does not fit, no import offered");
  confirmBundlePreview();
  must(imported.length === 0, "and no import happens");
  closeBundlePreview("redeBundlePreviewCancelled");
  must($("redeBundlePreview").hidden && !$("redeBundleFile").disabled
    && $("redeBundleFile").value === ""
    && form.at(-1)[1] === "redeBundlePreviewCancelled", "cancel frees");
  netStatus = { bundles: true };  /* older backend: no preview */
  previewNetBundle({ size: 99 });
  must(calls.length === 1 && imported.length === 0
    && form.at(-1)[1] === "redeBundlePreviewOld",
    "old backend imports nothing blind");
})();
""")

    def test_page_carries_the_preview_box(self):
        html = ((ROOT / "site/index.html").read_text(encoding="utf-8")
                + "\n" + (ROOT / "site/net.js").read_text(
                    encoding="utf-8"))  # cycle 86: #rede is net.js's injected template, in load order
        for needle in ('id="redeBundlePreview"', 'id="redeBundleImport"',
                       'id="redeBundlePreviewCancel"', "prévia"):
            self.assertIn(needle, html)
        css = (ROOT / "site/style.css").read_text(encoding="utf-8")
        self.assertRegex(css, r"\.rede-preview-actions\{[^}]*flex-wrap:wrap")
        self.assertIn("previewNetBundle(e.target.files[0])", APP)
        self.assertIn('bundle_changed: "redeBundleErrChanged"', APP)


class IntegratorSkeptic(Preview):
    """Cycle 44 integrator: the tokenless door and the duplicate."""

    def test_tokenless_http_never_evicts_unnamed_works(self):
        old = self.shelve("Antiga nao fixada", downloaded=1000)
        pinned = self.shelve("Fixada", seconds=4, freq=3, downloaded=500)
        self.s.config["pinned"] = [pinned]
        manifest = bundle(self.base / "new.zip", reps=10)
        body = (self.base / "new.zip").read_bytes()
        with mock.patch.object(net, "MAX_STORE_BYTES", 3_600_000):
            before = snapshot(self.s)
            with served(self.s) as url:
                status, raw = post(url + "/api/rede/importar-pacote", body)
            self.assertEqual(status, 400, raw[:300])
            answer = json.loads(raw)
            self.assertEqual(answer["codigo"], "bundle_needs_preview")
            self.assertIn("prévia", answer["erro"])
            # Nothing stored, nothing evicted, no temporary left.
            self.assertEqual(snapshot(self.s), before)
            self.assertIsNotNone(self.s._manifest_of(old))
            self.assertIsNone(self.s._manifest_of(manifest.work_id))
        # Room as the shelf stands: the older interface still works.
        with served(self.s) as url:
            status, raw = post(url + "/api/rede/importar-pacote", body)
        self.assertEqual(status, 200, raw[:300])
        self.assertIsNotNone(self.s._manifest_of(manifest.work_id))
        self.assertIsNotNone(self.s._manifest_of(old))

    def test_tokenless_that_cannot_fit_at_all_says_no_space(self):
        bundle(self.base / "new.zip", reps=10)
        body = (self.base / "new.zip").read_bytes()
        with mock.patch.object(net, "MAX_STORE_BYTES", 1000):
            with served(self.s) as url:
                status, raw = post(url + "/api/rede/importar-pacote", body)
        self.assertEqual(status, 400, raw[:300])
        self.assertEqual(json.loads(raw)["codigo"], "bundle_no_space")
        self.assertEqual(self.s.store.chunk_hashes(), [])

    def test_same_size_corruption_is_not_already_complete(self):
        manifest = bundle(self.base / "w.zip", reps=2)
        self.s.import_bundle_file(self.base / "w.zip")
        chunk = self.s.root / "node" / "chunks" / HASH
        data = bytearray(chunk.read_bytes()); data[-1] ^= 1
        chunk.write_bytes(bytes(data))          # same size, wrong hash
        p = self.s.preview_bundle_file(self.base / "w.zip",
                                       sha(self.base / "w.zip"))
        self.assertEqual(p["state"], "partial")  # never "already"
        result = self.s.import_bundle_file(
            self.base / "w.zip",
            _preview=(p["token"], sha(self.base / "w.zip")))
        self.assertEqual(result["work_id"], manifest.work_id)
        self.assertEqual(self.s.store.get_chunk(HASH), CHUNK)  # repaired


if __name__ == "__main__":
    unittest.main()
