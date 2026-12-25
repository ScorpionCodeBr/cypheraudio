"""Cancelling an add-audio upload honestly, and the catalog cache.

Upload, reproduced before the fix: the progress bar that arrived a
few cycles earlier had no way out at all -- no cancel control in
``site/index.html``, nothing in ``site/app.js`` ever called
``xhr.abort()``, and ``xhr.onabort`` answered the generic send
failure. A person who picked the wrong large file waited for the
whole thing or closed the app. The backend decides what a cancel
may promise, and it differs by phase, so the words do too:

- Still sending: the endpoint reads exactly ``Content-Length``
  bytes; an interrupted body (``remaining > 0``) is refused and
  its temporary file deleted, and ``add_audio`` never runs. The
  one edge no client can rule out is a file that had already
  arrived whole at the instant of the tap (progress events are
  throttled, and this is loopback), so the word names it and
  points at the list instead of swearing nothing was added.
- Already sent, app checking/storing: an abort only stops the
  waiting. ``add_audio`` keeps running on its thread and the work
  really lands even when the response socket is dead (proven
  below), or the check refuses it where nobody is listening any
  more. The word says exactly that.

Two backend edges the cancel button makes routine are fixed with
it: a connection reset mid-body used to leave the ``.upload-*.tmp``
file behind (the cleanup ``finally`` began after the read loop),
and answering an interrupted upload to a socket the person had
just aborted raised out of the handler.

Catalogs, measured before touching anything (shared machine, so
the counts matter more than the milliseconds): the queued worry --
signature re-verification per interface request -- is not real.
Ten ``status()`` polls over a stored 2,000-entry catalog call
``SignedCatalog.verify`` 0 times and parse once (``_catalog_parsed``
caches by identity of the stored dict; signatures are verified at
ingest, never on the poll path). That half is discarded, with the
count kept as a regression test below.

What is real is one step earlier: every sync round re-offers the
catalogs this node already holds, and an identical catalog was
parsed, signature-verified in pure Python (about 0.6 s at 2,000
entries here), stored wholesale -- busting the identity cache --
and rewritten to disk, while charging the per-round entries/bytes
budget that exists to bound *new* material, so known catalogs
could starve a genuinely new one out of the round. An incoming
catalog whose signature and entry count match the stored one and
whose sorted-JSON SHA-256 equals the stored dict's is now the
catalog already verified at its first ingest: skipped before the
budget, the stored dict kept untouched (the incoming copy is
never adopted, so no representation quirk can smuggle anything
in). One changed byte misses the hash and takes the full parse,
policy and signature path, as the tamper test below counts.

360px geometry was measured in real headless Chromium when the fix
was made (window 360, the real stylesheet and add-audio article,
saving text in the bar and both canceled words in the message):
scrollWidth 360, no horizontal overflow, the Cancel button 146x44
ending at 183 inside its card.
"""

import hashlib
import io
import json
import math
import shutil
import struct
import subprocess
import tempfile
import unittest
import wave
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from cypheraudio import network as net
from cypheraudio.catalog import CatalogEntry, SignedCatalog
from cypheraudio.network import NetworkService
from cypheraudio.signing import generate_keypair

ROOT = Path(__file__).resolve().parent.parent


def make_service(data_dir):
    return NetworkService(
        data_dir, node_port=0, lan_port=0, sync_interval=3600,
        enable_dht=False, enable_upnp=False, enable_lan=False,
        seed_starter=False)


def tone_bytes(directory, seconds=3):
    path = Path(directory) / "a.wav"
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(b"".join(
            struct.pack("<h", int(8000 * math.sin(i * 440 / 8000)))
            for i in range(8000 * seconds)))
    return path.read_bytes()


class ResettingReader:
    """One piece of body, then the connection resets mid-upload."""

    def __init__(self, piece):
        self.piece = piece

    def read(self, _size):
        if self.piece:
            piece, self.piece = self.piece, b""
            return piece
        raise ConnectionResetError("client aborted")


class DeadWfile:
    def write(self, _data):
        raise BrokenPipeError("client already gone")


def upload_call(service, rfile, declared, wfile=None, extra=""):
    class Handler:
        command = "POST"
        path = ("/api/rede/adicionar-audio?titulo=Aula"
                "&autor=Autora&licenca=CC0" + extra)

        def __init__(self):
            self.headers = {"Host": "127.0.0.1", "X-VOX": "1",
                            "Content-Length": str(declared)}
            self.rfile = rfile
            self.wfile = wfile if wfile is not None else io.BytesIO()
            self.code = None

        def send_response(self, code):
            self.code = code

        def send_header(self, *args):
            pass

        def end_headers(self):
            pass

    handler = Handler()
    assert net.handle_local_api(service, handler)
    return handler


def upload_temporaries(service):
    return sorted(p.name for p in service.root.glob(".upload-*.tmp"))


@unittest.skipUnless(shutil.which("node"), "node not available")
class CancelUploadBehaviourTest(unittest.TestCase):
    def scenario(self, name):
        proc = subprocess.run(
            ["node", "tests/ui_card_messages_upload_harness.mjs", name],
            cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn(f"PASS {name} ", proc.stdout)

    def test_cancel_while_sending(self):
        self.scenario("cancel_upload_sending")

    def test_cancel_while_the_app_saves(self):
        self.scenario("cancel_upload_saving")


class CancelUploadPlacementTest(unittest.TestCase):
    def test_cancel_stands_with_the_progress_it_stops(self):
        html = ((ROOT / "site/index.html").read_text(encoding="utf-8")
                + "\n" + (ROOT / "site/net.js").read_text(
                    encoding="utf-8"))  # cycle 86: #rede is net.js's injected template, in load order
        css = (ROOT / "site/style.css").read_text(encoding="utf-8")
        progress = html.split('id="redeAddProgress"')[1].split("</p>")[0]
        self.assertIn('id="redeAddBar"', progress)
        self.assertIn('id="redeAddCancel"', progress)
        self.assertIn('data-i18n="redeAddCancel"', progress)
        self.assertIn("Cancelar envio", progress)
        # A real touch target that does not stretch the whole card,
        # and a held button that looks held.
        block = css.split(".rede-progress .btn-dl{")[1].split("}")[0]
        self.assertIn("min-height:44px", block)
        self.assertIn("justify-self:start", block)
        self.assertIn(".rede-progress .btn-dl:disabled", css)


class UploadBackendHonestyTest(unittest.TestCase):
    def test_interrupted_body_adds_nothing_and_leaves_no_temporary(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service = make_service(data)
            body = tone_bytes(files)
            handler = upload_call(service, io.BytesIO(body[:1000]),
                                  len(body))
            self.assertEqual(handler.code, 400)
            self.assertIn("interrompido",
                          handler.wfile.getvalue().decode())
            self.assertEqual(service.own_work_ids, set())
            self.assertEqual(upload_temporaries(service), [])

    def test_canceled_upload_with_transcript_adds_nothing(self):
        # The crossing with the transcript front: the .vtt arrives
        # whole, the audio is cut mid-body (a cancel while sending).
        # Nothing is added and no temporary survives.
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service = make_service(data)
            vtt = ("WEBVTT\n\n00:00.000 --> 00:02.000\n"
                   "Fala de teste.\n").encode("utf-8")
            body = tone_bytes(files)
            handler = upload_call(
                service, io.BytesIO(vtt + body[:1000]),
                len(vtt) + len(body),
                extra=f"&transcricao_bytes={len(vtt)}")
            self.assertEqual(handler.code, 400)
            self.assertEqual(service.own_work_ids, set())
            self.assertEqual(upload_temporaries(service), [])

    def test_reset_mid_body_leaves_no_temporary_behind(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service = make_service(data)
            body = tone_bytes(files)
            upload_call(service, ResettingReader(body[:1000]), len(body))
            self.assertEqual(service.own_work_ids, set())
            self.assertEqual(upload_temporaries(service), [])

    def test_answering_an_aborted_upload_never_raises(self):
        # The person just aborted: the refusal has nobody to go to,
        # and that is not a server error worth a traceback.
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service = make_service(data)
            body = tone_bytes(files)
            upload_call(service, io.BytesIO(body[:1000]), len(body),
                        wfile=DeadWfile())
            self.assertEqual(service.own_work_ids, set())
            self.assertEqual(upload_temporaries(service), [])

    def test_a_file_already_sent_lands_even_if_the_client_left(self):
        # The fact the saving-phase word is built on: once the body
        # is whole, the client disappearing does not undo the add.
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as files:
            service = make_service(data)
            body = tone_bytes(files)
            upload_call(service, io.BytesIO(body), len(body),
                        wfile=DeadWfile())
            self.assertEqual(len(service.own_work_ids), 1)
            self.assertEqual(upload_temporaries(service), [])
            titles = {w["title"] for w in service.network_works()}
            self.assertIn("Aula", titles)


def signed_catalog(count, tag, keys=None, issued=None):
    private, public = keys or generate_keypair()
    entries = [CatalogEntry(
        work_id=hashlib.sha256(f"{tag}{i}".encode()).hexdigest(),
        title=f"Obra {tag}{i:04d}", author="Autora", language="pt-BR",
        license="CC0", total_size_bytes=10, chapter_count=1,
        manifest_hash=hashlib.sha256(f"{tag}{i}".encode()).hexdigest())
        for i in range(count)]
    catalog = SignedCatalog(
        curator_name="Curadora", public_key=public, entries=entries,
        issued_at=issued or net._iso_now())
    catalog.sign(private)
    return (private, public), catalog


def wire(catalog_dict):
    """What a peer really hands over: a JSON round trip, no shared
    objects with what this node stored."""
    return json.loads(json.dumps(catalog_dict))


def counting_verify():
    return mock.patch.object(SignedCatalog, "verify", autospec=True,
                             wraps=SignedCatalog.verify)


class CatalogCacheTest(unittest.TestCase):
    def test_status_polls_never_reverify_and_parse_once(self):
        # The discarded half of the queue item, kept as a count so
        # it stays discarded: the poll path verifies nothing.
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            (_priv, _pub), catalog = signed_catalog(60, "poll-")
            service.ingest_catalog(catalog.to_dict(), source="peer")
            with counting_verify() as verify, \
                    mock.patch.object(
                        SignedCatalog, "from_dict",
                        wraps=SignedCatalog.from_dict) as parse:
                for _ in range(10):
                    self.assertEqual(
                        service.status()["network_works_count"], 60)
            self.assertEqual(verify.call_count, 0)
            self.assertEqual(parse.call_count, 1)

    def test_identical_catalog_is_not_reverified_or_restored(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            (_priv, public), catalog = signed_catalog(60, "same-")
            self.assertEqual(service.ingest_catalog(
                catalog.to_dict(), source="peer"), 60)
            service.status()  # the identity cache fills
            stored = service.catalogs[public]
            cached = service._catalog_cache[public]
            with counting_verify() as verify, \
                    mock.patch.object(service, "_save_catalogs") as save:
                self.assertEqual(service.ingest_catalog(
                    wire(catalog.to_dict()), source="gossip"), 0)
            self.assertEqual(verify.call_count, 0)
            save.assert_not_called()
            self.assertIs(service.catalogs[public], stored)
            self.assertIs(service._catalog_cache[public], cached)
            self.assertEqual(service.status()["network_works_count"], 60)

    def test_known_catalogs_do_not_starve_a_new_one_out_of_a_round(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            known = []
            for tag in ("a-", "b-"):
                _keys, catalog = signed_catalog(30, tag)
                known.append(catalog.to_dict())
                service.ingest_catalog(catalog.to_dict(), source="peer")
            (_priv, public), fresh = signed_catalog(30, "c-")
            with mock.patch.object(net, "MAX_CATALOG_ENTRIES_PER_ROUND",
                                   50):
                with service._ingest_budget():
                    for item in known:
                        service.ingest_catalog(wire(item),
                                               source="gossip")
                    self.assertEqual(service.ingest_catalog(
                        wire(fresh.to_dict()), source="gossip"), 30)
            self.assertIn(public, service.catalogs)

    def test_one_changed_byte_takes_the_full_signature_path(self):
        # Same signature, same entry count, one title rewritten:
        # the hash misses, the signature is checked, the forgery is
        # refused and the stored catalog stands untouched.
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            (_priv, public), catalog = signed_catalog(20, "keep-")
            service.ingest_catalog(catalog.to_dict(), source="peer")
            stored = service.catalogs[public]
            forged = wire(catalog.to_dict())
            forged["entries"][0]["title"] = "Obra trocada"
            with counting_verify() as verify:
                self.assertEqual(service.ingest_catalog(
                    forged, source="gossip"), 0)
            self.assertEqual(verify.call_count, 1)
            self.assertIs(service.catalogs[public], stored)
            titles = {w["title"] for w in service.network_works()}
            self.assertNotIn("Obra trocada", titles)

    def test_a_genuinely_newer_catalog_still_replaces_the_old(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            keys, catalog = signed_catalog(10, "old-")
            service.ingest_catalog(catalog.to_dict(), source="peer")
            later = (datetime.now(timezone.utc) + timedelta(seconds=60)
                     ).strftime("%Y-%m-%dT%H:%M:%SZ")
            _keys, newer = signed_catalog(12, "old-", keys=keys,
                                          issued=later)
            with counting_verify() as verify:
                self.assertEqual(service.ingest_catalog(
                    wire(newer.to_dict()), source="peer"), 2)
            self.assertEqual(verify.call_count, 1)
            self.assertEqual(service.status()["network_works_count"], 12)


if __name__ == "__main__":
    unittest.main()
