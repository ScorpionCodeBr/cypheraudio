"""Cycle 38 hidden clients: the proven manifest where the person acts.

A signed catalog entry can lie about chapters, size, title and
license; once the hash-proven manifest is here it must win in the
player, the status and the auto-download budget. A bundle whose
optional transcript never arrived must travel on, counted aloud.
download_work is stubbed only in the budget tests (labelled), so no
hundreds of megabytes travel; the arithmetic is the real one.
"""
import hashlib
import json
import math
import re
import struct
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path

from cypheraudio import network as net
from cypheraudio.bundle import export_bundle as write_bundle
from cypheraudio.catalog import CatalogEntry, SignedCatalog
from cypheraudio.manifest import Chapter, WorkManifest
from cypheraudio.network import NetworkService
from cypheraudio.signing import generate_keypair

ROOT = Path(__file__).resolve().parent.parent
VTT = b"WEBVTT\n\n00:00.000 --> 00:02.000\nOla.\n"


def svc(path):
    return NetworkService(path, node_port=0, lan_port=0,
                          sync_interval=3600, enable_dht=False,
                          enable_upnp=False, enable_lan=False,
                          seed_starter=False)


def catalog(service, entries, followed=False):
    private, public = generate_keypair()
    signed = SignedCatalog(curator_name="Curadora", public_key=public,
                           issued_at=net._iso_now(), entries=entries)
    signed.sign(private)
    service.ingest_catalog(signed.to_dict(), source="probe")
    if followed:
        service.config["followed"] = sorted(
            set(service.config["followed"]) | {public})


def entry(manifest, **lie):
    fields = dict(work_id=manifest.work_id, title=manifest.title,
                  author=manifest.author, language="pt-BR",
                  license=manifest.license,
                  total_size_bytes=manifest.total_size_bytes,
                  chapter_count=len(manifest.chapters),
                  manifest_hash=manifest.work_id)
    fields.update(lie)
    return CatalogEntry(**fields)


class ManifestTruthTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir=Path.home())
        self.base = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def row(self, service, work_id):
        return next(w for w in service.status()["works"]
                    if w["work_id"] == work_id)

    def test_proven_manifest_wins_status_and_player(self):
        service = svc(self.base / "d")
        parts, datas = [], {}
        for i in range(20):
            data = f"capitulo-{i}-".encode() * 500
            digest = hashlib.sha256(data).hexdigest()
            datas[digest] = data
            parts.append(Chapter(
                id=f"c{i+1}", title=f"Cap {i+1}", start_seconds=i * 600.0,
                duration_seconds=600.0, chunk_hashes=[digest],
                size_bytes=len(data), language="pt-BR"))
        real = WorkManifest(
            title="Titulo Verdadeiro", author="Autora Real",
            language="pt-BR", license="Todos os direitos reservados",
            chapters=parts, created_at="", description="x" * 5000)
        catalog(service, [entry(
            real, title="Dom Casmurro", author="Machado de Assis",
            license="CC0", total_size_bytes=1000, chapter_count=1)])
        service.store.put_manifest(real.work_id, real.to_dict())
        for digest, data in datas.items():
            service.store.put_chunk(digest, data)
        row = self.row(service, real.work_id)
        self.assertEqual((row["title"], row["author"], row["license"]),
                         ("Titulo Verdadeiro", "Autora Real",
                          "Todos os direitos reservados"))
        self.assertTrue(row["description"].endswith("…"))
        app = ((ROOT / "site" / "app.js").read_text() + "\n"
               + (ROOT / "site" / "net.js").read_text())  # cycle 81 split
        fns = "".join(re.search(rf"function {name}\(work\) \{{.*?\n\}}",
                                app, re.S).group(0) + "\n"
                      for name in ("chaptersOf", "playableOf"))
        out = subprocess.run(
            ["node", "-e", fns + "console.log(JSON.stringify("
             f"playableOf({json.dumps(row)})))"],
            capture_output=True, text=True)
        self.assertEqual(json.loads(out.stdout), list(range(20)),
                         out.stderr)
        # Listen, Continue and the bundle button read the same truth.
        self.assertIn("const chapters = chaptersOf(fresh) || 1;", app)
        self.assertIn("chaptersOf(work) || entry.chapters", app)
        self.assertIn("redeBundleBtn(w.manifest_size_bytes", app)

    def test_bundle_without_transcript_travels_again(self):
        a, b, c = (svc(self.base / n) for n in "abc")
        tone = self.base / "aula.wav"
        with wave.open(str(tone), "wb") as handle:
            handle.setnchannels(1); handle.setsampwidth(2)
            handle.setframerate(22050)
            handle.writeframes(b"".join(struct.pack(
                "<h", int(8000 * math.sin(i / 50)))
                for i in range(22050 * 4)))
        work = a.add_audio(tone, title="Aula", author="Maria",
                           license_text="CC0", transcript=VTT)
        manifest = a._manifest_of(work)
        chunks = {h: a.store.get_chunk(h) for ch in manifest.chapters
                  for h in ch.chunk_hashes}
        first = self.base / "sem-palavras.zip"
        write_bundle(first, manifest.to_dict(), chunks, transcripts=None)
        self.assertEqual(b.import_bundle_file(first)["missing_transcripts"],
                         1)
        tmp, _name, missing = b.export_bundle(work)  # the second hop
        self.assertEqual(missing, 1)
        got = c.import_bundle_file(tmp)
        tmp.unlink(missing_ok=True)
        self.assertEqual(got["missing_transcripts"], 1)
        self.assertTrue(self.row(c, work)["local"])

    def test_auto_download_budget_uses_manifest_and_real_debit(self):
        service = svc(self.base / "e")
        service.config["enabled"] = True
        entries, manifests = [], {}
        for i, size in enumerate((200_000_000, 100_000_000)):
            manifest = WorkManifest(
                title=f"Grande {i}", author="X", language="pt-BR",
                license="CC0", created_at="", chapters=[Chapter(
                    id="c1", title="C", start_seconds=0.0,
                    duration_seconds=7200.0,
                    chunk_hashes=[hashlib.sha256(
                        f"g{i}".encode()).hexdigest()],
                    size_bytes=size, language="pt-BR")])
            manifests[manifest.work_id] = manifest
            entries.append(entry(manifest, total_size_bytes=1000))
        catalog(service, entries, followed=True)
        known = list(manifests.values())[1]  # Details proved 100 MB
        service.store.put_manifest(known.work_id, known.to_dict())
        calls = []

        def stub(work_id, **kw):  # labelled stub: manifest arrives, no audio
            calls.append(work_id)
            service.store.put_manifest(
                work_id, manifests[work_id].to_dict())
            return {"work_id": work_id}
        service.download_work = stub
        service._auto_download_followed()
        # The unknown first work really debits 200 MB on arrival,
        # and the known 100 MB manifest no longer fits the round.
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
