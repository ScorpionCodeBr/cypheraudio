"""A waiting ask keeps its name: the source portrait and its card data.

Cycle 55, backend half of the cycle 53 design (synthetic, labelled;
no live network). An ask whose catalog entry vanished -- a newer
edition without it, a blocked curator, a legacy file -- stayed
alive at the cap and on its retry clock with no card, no name and no
door to cancel it. The backend now captures a local portrait of the
source at the tap and the status names every ask that has no work
card, with a closed reason enum.

The oracle is independent of the code under test: catalogs are
signed by hand here, state files are assembled by hand, and the
expected names, orders and reasons are written out in the test --
never read back from the function being checked. Reproduced first
on the old code: after the catalog replacement below, ``works`` was
empty, the intent stood wanted, the status had no ``waiting_asks``
at all and the persisted intent carried no title anywhere.
"""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from cypheraudio import network as net
from cypheraudio.catalog import CatalogEntry, SignedCatalog
from cypheraudio.signing import generate_keypair
from tests.test_cancel_download_20261217 import api_call, make_work
from tests.test_network import make_service


def work_id(number):
    return hashlib.sha256(f"esperando-{number}".encode()).hexdigest()


def service_at(data, enabled=False):
    service = make_service(data)
    service.config["enabled"] = enabled
    return service


def stop(service):
    service._stop.set()
    service._intent_wake.set()


class Curator:
    """A curator by hand: real keys, real signatures, our words."""

    def __init__(self, name="Curadora"):
        self.private, self.public = generate_keypair()
        self.name = name

    def catalog(self, entries):
        catalog = SignedCatalog(
            curator_name=self.name, public_key=self.public,
            entries=entries, issued_at=net._iso_now())
        catalog.sign(self.private)
        return catalog.to_dict()


def entry(wid, title="Dom Casmurro", author="Machado de Assis",
          total=123456, chapters=3):
    return CatalogEntry(
        work_id=wid, title=title, author=author, language="pt-BR",
        license="CC0", total_size_bytes=total, chapter_count=chapters,
        manifest_hash=wid)


def hand_intent(seq=1, asked=1_700_000_000, source=None, **over):
    intent = {"state": "wanted", "origin": "person", "asked_at": asked,
              "attempts": 0, "stalls": 0, "seq": seq,
              "next_try_at": None, "last_error_code": None,
              "evict_ok": False}
    if source is not None:
        intent["source"] = source
    intent.update(over)
    return intent


def hand_source(**over):
    source = {"kind": "catalog", "title": "Guardada", "author": "Autora",
              "language": "pt-BR", "license": "CC0",
              "total_size_bytes": 999, "chapter_count": 2,
              "curator": "", "curator_name": "",
              "captured_at": 1_700_000_000}
    source.update(over)
    return source


def write_state(data, intents):
    path = Path(data) / "network" / "state.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    state = json.loads(path.read_text()) if path.exists() else {}
    state["download_intent"] = intents
    path.write_text(json.dumps(state))


def disk_intents(data):
    return json.loads((Path(data) / "network" / "state.json")
                      .read_text())["download_intent"]


class PortraitAtTheTap(unittest.TestCase):
    def test_1_catalog_tap_persists_the_portrait_across_a_restart(self):
        with tempfile.TemporaryDirectory() as data:
            curator = Curator()
            service = service_at(data)
            service.ingest_catalog(
                curator.catalog([entry(work_id(1))]), source="peer")
            service.download_async(work_id(1))
            source = disk_intents(data)[work_id(1)]["source"]
            self.assertEqual(
                {k: v for k, v in source.items() if k != "captured_at"},
                {"kind": "catalog", "title": "Dom Casmurro",
                 "author": "Machado de Assis", "language": "pt-BR",
                 "license": "CC0", "total_size_bytes": 123456,
                 "chapter_count": 3, "curator": curator.public,
                 "curator_name": "Curadora"})
            self.assertLessEqual(source["captured_at"], net._now())
            stop(service)
            again = service_at(data)  # the app, reopened
            try:
                self.assertEqual(
                    again._download_intents[work_id(1)]["source"],
                    source, "the portrait a restart reads is the one "
                            "the tap wrote")
            finally:
                stop(again)

    def test_1b_the_client_never_supplies_the_portrait(self):
        with tempfile.TemporaryDirectory() as data:
            service = service_at(data)
            code, payload = api_call(
                service, "/api/rede/baixar",
                {"work_id": work_id(2),
                 "source": hand_source(title="Inventada pelo cliente")})
            self.assertEqual(code, 200)
            self.assertNotIn("source", disk_intents(data)[work_id(2)],
                             "no entry, no manifest, no portrait -- "
                             "whatever the client claimed")
            (ask,) = payload["status"]["waiting_asks"]
            self.assertEqual((ask["why_hidden"], ask["name_from"]),
                             ("unknown", "fallback"))
            stop(service)

    def test_manifest_speaks_first_and_the_curator_rides_along(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as donor_data:
            donor = service_at(donor_data)
            manifest, _blobs, _raw = make_work(donor, "Titulo Provado")
            stop(donor)
            curator = Curator()
            service = service_at(data)
            service.store.put_manifest(manifest.work_id,
                                       manifest.to_dict())
            service.ingest_catalog(curator.catalog([entry(
                manifest.work_id, title="Titulo do Catalogo",
                total=1, chapters=9)]), source="peer")
            service.download_async(manifest.work_id)
            source = disk_intents(data)[manifest.work_id]["source"]
            self.assertEqual(source["kind"], "manifest")
            self.assertEqual(source["title"], "Titulo Provado")
            self.assertEqual(source["total_size_bytes"],
                             manifest.total_size_bytes)
            self.assertEqual(source["chapter_count"], 1)
            self.assertEqual(source["curator"], curator.public,
                             "the hint is not discarded for the name")
            stop(service)

    def test_7_tap_again_keeps_then_recaptures(self):
        with tempfile.TemporaryDirectory() as data:
            curator = Curator()
            service = service_at(data)
            service.ingest_catalog(
                curator.catalog([entry(work_id(1))]), source="peer")
            service.download_async(work_id(1))
            before = json.dumps(disk_intents(data)[work_id(1)]["source"],
                                sort_keys=True)
            service.ingest_catalog(curator.catalog([]), source="peer")
            service.download_async(work_id(1))  # continue, entry gone
            self.assertEqual(
                json.dumps(disk_intents(data)[work_id(1)]["source"],
                           sort_keys=True), before,
                "finding nothing now never erases the saved portrait")
            service.ingest_catalog(curator.catalog([entry(
                work_id(1), title="Dom Casmurro, edicao nova")]),
                source="peer")
            service.download_async(work_id(1))
            self.assertEqual(
                disk_intents(data)[work_id(1)]["source"]["title"],
                "Dom Casmurro, edicao nova",
                "a tap that finds the source takes a fresh portrait")
            stop(service)


class TheWaitingCard(unittest.TestCase):
    def test_2_catalog_replaced_without_the_entry(self):
        with tempfile.TemporaryDirectory() as data:
            curator = Curator()
            service = service_at(data)
            service.ingest_catalog(
                curator.catalog([entry(work_id(1))]), source="peer")
            service.download_async(work_id(1))
            service.ingest_catalog(curator.catalog([]), source="peer")
            status = service.status()
            self.assertEqual(status["works"], [])
            self.assertEqual(status["waiting_asks"], [{
                "work_id": work_id(1), "title": "Dom Casmurro",
                "author": "Machado de Assis", "language": "pt-BR",
                "license": "CC0", "total_size_bytes": 123456,
                "chapter_count": 3, "curator": curator.public,
                "curator_name": "Curadora",
                "why_hidden": "not_in_catalogs", "name_from": "saved",
                "saved_kind": "catalog"}])
            self.assertIn(work_id(1), status["download_intents"],
                          "state stays in download_intents, unduplicated")
            stop(service)

    def test_3_entry_still_present_never_duplicates_the_card(self):
        with tempfile.TemporaryDirectory() as data:
            curator = Curator()
            service = service_at(data)
            service.ingest_catalog(
                curator.catalog([entry(work_id(1))]), source="peer")
            service.download_async(work_id(1))
            status = service.status()
            self.assertEqual([w["work_id"] for w in status["works"]],
                             [work_id(1)])
            self.assertEqual(status["waiting_asks"], [])
            stop(service)

    def test_4_curator_blocked_after_the_tap_then_cancelled(self):
        with tempfile.TemporaryDirectory() as data:
            curator = Curator()
            service = service_at(data)
            service.ingest_catalog(
                curator.catalog([entry(work_id(1))]), source="peer")
            service.download_async(work_id(1))
            service.set_curator_trust(curator.public, "bloquear")
            status = service.status()
            self.assertEqual(status["works"], [])
            (ask,) = status["waiting_asks"]
            self.assertEqual(ask["why_hidden"], "curator_blocked")
            self.assertEqual((ask["title"], ask["name_from"],
                              ask["curator"]),
                             ("Dom Casmurro", "saved", curator.public))
            code, payload = api_call(
                service, "/api/rede/cancelar-download",
                {"work_id": work_id(1)})
            self.assertEqual(code, 200)
            self.assertTrue(payload["result"]["intent_removed"])
            self.assertEqual(service._download_intents, {},
                             "the existing door ends the ask")
            self.assertEqual(payload["status"]["waiting_asks"], [])
            stop(service)

    def test_entry_standing_but_excluded_by_a_block_is_named(self):
        # Hand-assembled: the catalog still stands while its curator
        # is blocked (the app's own block drops the catalog, a file
        # can pair them). The card names the standing entry, it does
        # not pretend the work is absent.
        with tempfile.TemporaryDirectory() as data:
            curator = Curator()
            service = service_at(data)
            service.ingest_catalog(
                curator.catalog([entry(work_id(1))]), source="peer")
            service.download_async(work_id(1))
            service.config["blocked_curators"] = [curator.public]
            status = service.status()
            self.assertEqual(status["works"], [])
            (ask,) = status["waiting_asks"]
            self.assertEqual((ask["name_from"], ask["why_hidden"],
                              ask["title"], ask["saved_kind"]),
                             ("catalog", "curator_blocked",
                              "Dom Casmurro", "catalog"))
            stop(service)

    def test_5_legacy_ask_without_a_trace(self):
        with tempfile.TemporaryDirectory() as data:
            write_state(data, {work_id(5): hand_intent()})
            service = service_at(data)
            status = service.status()
            self.assertEqual(status["waiting_asks"], [{
                "work_id": work_id(5),
                "title": f"Obra {work_id(5)[:12]}…", "author": "",
                "language": "", "license": "", "total_size_bytes": 0,
                "chapter_count": 0, "curator": "", "curator_name": "",
                "why_hidden": "unknown", "name_from": "fallback",
                "saved_kind": ""}])
            self.assertIn(work_id(5), service._download_intents,
                          "an old ask is named honestly, never erased")
            stop(service)

    def test_8_local_manifest_outranks_the_portrait(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as donor_data:
            donor = service_at(donor_data)
            manifest, _blobs, _raw = make_work(donor, "Titulo Provado")
            stop(donor)
            curator = Curator()
            service = service_at(data)
            service.ingest_catalog(curator.catalog([entry(
                manifest.work_id, title="Titulo que o catalogo dizia",
                total=1, chapters=9)]), source="peer")
            service.download_async(manifest.work_id)
            # The manifest arrives (a partial download), then the
            # catalog edition drops the entry: manifest here, no
            # card, and the proven words win.
            service.store.put_manifest(manifest.work_id,
                                       manifest.to_dict())
            service.ingest_catalog(curator.catalog([]), source="peer")
            status = service.status()
            self.assertEqual(status["works"], [])
            (ask,) = status["waiting_asks"]
            self.assertEqual((ask["title"], ask["name_from"],
                              ask["saved_kind"], ask["why_hidden"],
                              ask["chapter_count"], ask["curator"]),
                             ("Titulo Provado", "manifest", "catalog",
                              "not_in_catalogs", 1, curator.public))
            stop(service)

    def test_manifest_of_a_blocked_curators_download(self):
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as donor_data:
            donor = service_at(donor_data)
            manifest, _blobs, _raw = make_work(donor, "Baixada Antes")
            stop(donor)
            curator = Curator()
            service = service_at(data)
            service.ingest_catalog(curator.catalog(
                [entry(manifest.work_id)]), source="peer")
            service.download_async(manifest.work_id)
            service.store.put_manifest(manifest.work_id,
                                       manifest.to_dict())
            service.downloaded_at[manifest.work_id] = net._now()
            service.set_curator_trust(curator.public, "bloquear")
            status = service.status()
            self.assertEqual(status["works"], [],
                             "a blocked curator's download stays hidden")
            (ask,) = status["waiting_asks"]
            self.assertEqual((ask["name_from"], ask["why_hidden"],
                              ask["title"]),
                             ("manifest", "curator_blocked",
                              "Baixada Antes"))
            stop(service)

    def test_11_two_hundred_waiting_in_queue_order(self):
        with tempfile.TemporaryDirectory() as data:
            # Hand order: asked_at groups of ten, seq reversed inside
            # the file, so file order is nobody's oracle.
            intents = {}
            for number in range(200):
                intents[work_id(number)] = hand_intent(
                    seq=200 - number,
                    asked=1_700_000_000 + (number // 10) * 60,
                    source=hand_source(title=f"Obra guardada {number}"))
            write_state(data, intents)
            service = service_at(data)
            asks = service.status()["waiting_asks"]
            expected = sorted(
                range(200),
                key=lambda n: (1_700_000_000 + (n // 10) * 60,
                               200 - n, work_id(n)))
            self.assertEqual([a["work_id"] for a in asks],
                             [work_id(n) for n in expected])
            self.assertEqual(len(asks), 200)
            self.assertTrue(all(a["why_hidden"] == "not_in_catalogs"
                                and a["name_from"] == "saved"
                                for a in asks))
            stop(service)


class HostilePortrait(unittest.TestCase):
    def test_6_cleaned_or_dropped_the_ask_always_lives(self):
        now = 1_800_000_000
        big = hand_source(
            title="T" * 100_000, author="A" * 500, language="l" * 500,
            license="L" * 500, curator_name="C" * 500,
            total_size_bytes=10 ** 30, chapter_count=10 ** 9,
            captured_at=now + 365 * 86400, extra="dropped")
        dropped = [
            "not-a-dict",
            hand_source(kind="peer"),
            hand_source(curator="not-a-key"),
            hand_source(curator="A" * 64),          # not lower hex
            hand_source(title="Com\x00controle"),
            hand_source(title="Sozinho\ud800"),     # surrogate
            hand_source(title=""),
            hand_source(title=42),
            hand_source(author=None),
            hand_source(total_size_bytes="999"),
            hand_source(total_size_bytes=True),
            hand_source(chapter_count=1.5),
            hand_source(captured_at="ontem"),
            {k: v for k, v in hand_source().items() if k != "title"},
        ]
        intents = {work_id(0): hand_intent(seq=1, asked=now - 10,
                                           source=big)}
        for index, source in enumerate(dropped, 1):
            intents[work_id(index)] = hand_intent(
                seq=index + 1, asked=now - 10 + index, source=source)
        intents[work_id(99)] = hand_intent(
            seq=99, asked=now, source=hand_source(
                total_size_bytes=-5, chapter_count=-1, captured_at=-9))
        cleaned = net._clean_download_intents(intents, now=now)
        self.assertEqual(set(cleaned), set(intents),
                         "every ask lives, whatever its portrait did")
        source = cleaned[work_id(0)]["source"]
        self.assertEqual(
            (len(source["title"]), len(source["author"]),
             len(source["language"]), len(source["license"]),
             len(source["curator_name"])), (300, 300, 64, 120, 200))
        self.assertEqual(source["total_size_bytes"], net.MAX_WORK_BYTES)
        self.assertEqual(source["chapter_count"], 10000)
        self.assertEqual(source["captured_at"], now,
                         "next year's portrait is clamped to now")
        self.assertNotIn("extra", source)
        for index in range(1, len(dropped) + 1):
            self.assertNotIn("source", cleaned[work_id(index)],
                             f"hostile portrait {index} dropped whole")
        low = cleaned[work_id(99)]["source"]
        self.assertEqual((low["total_size_bytes"], low["chapter_count"],
                          low["captured_at"]), (0, 0, 0))
        self.assertEqual(
            [wid for wid, _i in sorted(cleaned.items(),
                                       key=net._intent_order)],
            [work_id(n) for n in
             list(range(len(dropped) + 1)) + [99]],
            "a portrait never orders the queue")


class TheHintAndTheSeal(unittest.TestCase):
    def _peers(self, service, curator_key, other_key):
        service.peers["http://outro.example"] = {
            "address": "http://outro.example", "public_key": other_key,
            "failures": 0, "last_ok": net._now()}
        service.peers["http://curadora.example"] = {
            "address": "http://curadora.example",
            "public_key": curator_key, "failures": 5, "last_ok": 1}

    def test_9_saved_curator_first_blocked_never(self):
        with tempfile.TemporaryDirectory() as data:
            curator, other = Curator(), Curator("Outra")
            service = service_at(data)
            service.ingest_catalog(
                curator.catalog([entry(work_id(1))]), source="peer")
            service.download_async(work_id(1))
            service.ingest_catalog(curator.catalog([]), source="peer")
            self._peers(service, curator.public, other.public)
            records = service._peer_addresses_for(work_id(1))
            self.assertEqual(
                [r["address"] for r in records],
                ["http://curadora.example", "http://outro.example"],
                "no entry left, the portrait's curator still leads, "
                "failures and all -- and everyone stays a candidate")
            # A standing catalog outranks the portrait.
            service.ingest_catalog(
                other.catalog([entry(work_id(1))]), source="peer")
            self.assertEqual(
                service._peer_addresses_for(work_id(1))[0]["address"],
                "http://outro.example")
            service.ingest_catalog(other.catalog([]), source="peer")
            service.set_curator_trust(curator.public, "bloquear")
            records = service._peer_addresses_for(work_id(1))
            self.assertEqual([r["address"] for r in records],
                             ["http://outro.example"],
                             "a blocked curator's hint is ignored and "
                             "the blocked peer stays out, as before")
            stop(service)

    def test_10_the_portrait_never_leaves_the_device(self):
        marker = "MarcadorSoDoRetrato55"
        with tempfile.TemporaryDirectory() as data:
            curator = Curator()
            service = service_at(data)
            manifest, blobs, _raw = make_work(service, "Obra Propria")
            for chunk, blob in blobs.items():
                service.store.put_chunk(chunk, blob)
            service.own_work_ids.add(manifest.work_id)
            service.ingest_catalog(curator.catalog(
                [entry(work_id(1), title=marker)]), source="peer")
            service.download_async(work_id(1))
            service.ingest_catalog(curator.catalog([]), source="peer")
            self.assertEqual(service.status()["waiting_asks"][0]["title"],
                             marker, "the marker lives in the portrait")
            bundle, _name, _missing = service.export_bundle(
                manifest.work_id)
            try:
                travelling = {
                    "own catalog": json.dumps(
                        service.my_catalog().to_dict()),
                    "announcement": json.dumps(service.my_announcement()),
                    "re-served catalogs": json.dumps(service.catalogs),
                    "bundle": bundle.read_bytes().decode(
                        "utf-8", "ignore"),
                }
            finally:
                bundle.unlink(missing_ok=True)
            for door, payload in travelling.items():
                self.assertNotIn(marker, payload,
                                 f"the portrait leaked into the {door}")
            stop(service)


if __name__ == "__main__":
    unittest.main()
