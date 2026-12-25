"""Cycle 74: the sync policy governs the automatic download.

Until now SyncPolicy/select_works only fed the CLI ``sync-plan``;
the automatic session of followed curators ignored it. Now the
persisted policy filters, orders and budgets the candidates of
``_auto_session`` -- and nothing else: a work the person asks for
by name is never the policy's to refuse.

The oracle is independent: expected selection and order come from
the real ``select_works`` over ``CatalogEntry`` objects built from
the same data (manifest_hash = the work_id itself, a valid hex64),
never from the network code under test. Persisted state is read
back through a fresh service or the file, never only from memory.
"""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from cypheraudio.catalog import CatalogEntry
from cypheraudio.network import NetworkError
from cypheraudio.sync_policy import SyncPolicy, select_works
from tests.test_cancel_download_20261217 import Fetcher, api_call, make_work
from tests.test_network import make_service

DEFAULT = {"languages": [], "max_work_bytes": None,
           "max_total_bytes": None, "order": "smallest_first"}


def wid(name):
    return hashlib.sha256(name.encode()).hexdigest()


def work(name, language="pt", size=100, chapters=1):
    return {"work_id": wid(name), "trust": "followed", "local": False,
            "title": "Titulo", "author": "Autora", "language": language,
            "license": "CC0", "total_size_bytes": size,
            "manifest_size_bytes": size, "chapter_count": chapters}


def entry_of(w):
    return CatalogEntry(
        work_id=w["work_id"], title=w["title"], author=w["author"],
        language=w["language"], license=w["license"],
        total_size_bytes=w["total_size_bytes"],
        chapter_count=w["chapter_count"], manifest_hash=w["work_id"])


def auto_run(service, works):
    """One automatic session with the download door instrumented."""
    calls = []
    service.network_works = lambda: [dict(w) for w in works]
    service.download_work = lambda work_id, **kw: (
        calls.append(work_id), {"work_id": work_id})[1]
    service._auto_session()
    return calls


def enabled_service(data, works_policy=None):
    service = make_service(data)
    service.config["enabled"] = True
    if works_policy is not None:
        service.set_sync_policy(works_policy)
    return service


class OracleEquivalence(unittest.TestCase):
    def test_selection_and_order_match_select_works(self):
        works = [
            work("grande-en", "en", 900, 9),
            work("medio-pt", "pt-BR", 500, 5),
            work("pequeno-pt", "pt", 100, 1),
            work("enorme-pt", "pt", 5000, 2),
            work("outro-pt", "PT", 300, 3),
        ]
        policies = [
            {"languages": ["pt", "pt-br"], "max_work_bytes": 1000,
             "max_total_bytes": 700, "order": "smallest_first"},
            {"languages": ["pt", "pt-br"], "order": "fewest_chapters"},
            {"languages": [], "max_total_bytes": 600,
             "order": "work_id"},
            {"languages": ["en"], "order": "smallest_first"},
        ]
        for policy in policies:
            with self.subTest(policy=policy), \
                    tempfile.TemporaryDirectory() as data:
                service = enabled_service(data, policy)
                calls = auto_run(service, works)
                expected = select_works(
                    [entry_of(w) for w in works],
                    SyncPolicy(
                        languages=tuple(policy.get("languages") or ()),
                        max_work_bytes=policy.get("max_work_bytes"),
                        max_total_bytes=policy.get("max_total_bytes"),
                        order=policy.get("order", "smallest_first")))
                self.assertEqual(calls, expected["selected_work_ids"])

    def test_language_filter_alone(self):
        with tempfile.TemporaryDirectory() as data:
            service = enabled_service(data, {"languages": ["en"]})
            calls = auto_run(service, [work("a-pt", "pt", 10),
                                       work("b-en", "EN", 20),
                                       work("c-fr", "fr", 5)])
            self.assertEqual(calls, [wid("b-en")])

    def test_max_work_bytes_alone(self):
        with tempfile.TemporaryDirectory() as data:
            service = enabled_service(
                data, {"languages": ["pt"], "max_work_bytes": 100})
            # languages non-default activates the policy (and its
            # smallest_first order): 50 before 100, 101 refused.
            calls = auto_run(service, [work("a", "pt", 100),
                                       work("b", "pt", 101),
                                       work("c", "pt", 50)])
            self.assertEqual(calls, [wid("c"), wid("a")])

    def test_max_total_skips_and_later_smaller_fits(self):
        with tempfile.TemporaryDirectory() as data:
            service = enabled_service(
                data, {"max_total_bytes": 300,
                       "order": "fewest_chapters"})
            # fewest_chapters puts the 500-byte work first; it does
            # not fit the 300 budget, but the session continues and
            # the later 100-byte work still fits (continue, not
            # break -- the select_works semantics).
            calls = auto_run(service, [
                work("grande", "pt", 500, 1),
                work("pequena", "pt", 100, 5),
                work("media", "pt", 250, 9)])
            self.assertEqual(calls, [wid("pequena")])

    def test_default_policy_keeps_todays_order_and_set(self):
        works = [work("z", "en", 900, 9), work("a", "fr", 10, 1),
                 work("m", "pt", 300, 3)]
        with tempfile.TemporaryDirectory() as data:
            service = enabled_service(data)  # never chose a policy
            calls = auto_run(service, works)
            self.assertEqual(
                calls, [w["work_id"] for w in works],
                "default policy: same set, network_works order kept")

    def test_non_followed_and_local_still_never_candidates(self):
        with tempfile.TemporaryDirectory() as data:
            service = enabled_service(data, {"languages": ["pt"]})
            other = work("x", "pt", 10)
            other["trust"] = "new"
            local = work("y", "pt", 10)
            local["local"] = True
            calls = auto_run(service, [other, local, work("z", "pt", 10)])
            self.assertEqual(calls, [wid("z")])


class PersistenceAndSanitation(unittest.TestCase):
    def test_policy_persists_across_reopen_and_status_exposes_it(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            applied = service.set_sync_policy(
                {"languages": [" PT-BR ", "en"], "max_work_bytes": 123,
                 "order": "work_id", "futura": "ignorada"})
            self.assertEqual(applied, {
                "languages": ["pt-br", "en"], "max_work_bytes": 123,
                "max_total_bytes": None, "order": "work_id"})
            self.assertEqual(service.status()["sync_policy"], applied)
            again = make_service(data)
            self.assertEqual(again.sync_policy_dict(), applied)
            on_disk = json.loads(
                (Path(data) / "network" / "config.json").read_text())
            self.assertEqual(on_disk["sync_policy"], applied)

    def test_corrupt_policy_on_disk_falls_back_whole(self):
        corrupt = [
            "lixo", 42, ["pt"],
            {"languages": "pt"},
            {"languages": ["pt", "pt"]},
            {"languages": [""]},
            {"max_work_bytes": True},
            {"max_total_bytes": -1},
            {"order": "qualquer"},
            {"languages": ["pt"], "order": "qualquer"},
        ]
        for bad in corrupt:
            with self.subTest(bad=bad), \
                    tempfile.TemporaryDirectory() as data:
                root = Path(data) / "network"
                root.mkdir(parents=True)
                (root / "config.json").write_text(json.dumps(
                    {"enabled": False, "sync_policy": bad}))
                service = make_service(data)  # opens, never crashes
                self.assertEqual(service.sync_policy_dict(), DEFAULT)
                self.assertEqual(
                    service.status()["sync_policy"], DEFAULT)

    def test_invalid_set_refuses_with_codes_and_changes_nothing(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            good = service.set_sync_policy({"languages": ["pt"]})
            cases = [
                ("texto", "sync_policy_not_object", ()),
                (["pt"], "sync_policy_not_object", ()),
                ({"languages": "pt"}, "sync_policy_language", ()),
                ({"languages": [1]}, "sync_policy_language", ()),
                ({"languages": [""]}, "sync_policy_language", ()),
                ({"languages": [" pt ", "PT"]},
                 "sync_policy_language", ()),
                ({"languages": ["x" * 65]}, "sync_policy_language", ()),
                ({"languages": [f"l{i}" for i in range(33)]},
                 "sync_policy_language", ()),
                ({"max_work_bytes": True}, "sync_policy_limit",
                 ("max_work_bytes",)),
                ({"max_work_bytes": -1}, "sync_policy_limit",
                 ("max_work_bytes",)),
                ({"max_total_bytes": 2 ** 62 + 1}, "sync_policy_limit",
                 ("max_total_bytes",)),
                ({"max_total_bytes": "100"}, "sync_policy_limit",
                 ("max_total_bytes",)),
                ({"order": "aleatoria"}, "sync_policy_order", ()),
            ]
            for value, code, params in cases:
                with self.subTest(value=value):
                    with self.assertRaises(NetworkError) as caught:
                        service.set_sync_policy(value)
                    self.assertEqual(caught.exception.code, code)
                    self.assertEqual(caught.exception.params, params)
                    self.assertEqual(service.sync_policy_dict(), good)


class Endpoint(unittest.TestCase):
    def test_endpoint_flat_and_wrapped_and_gate(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            code, payload = api_call(
                service, "/api/rede/politica-sync",
                {"languages": ["en"], "max_total_bytes": 50})
            self.assertEqual(code, 200)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["sync_policy"]["languages"], ["en"])
            self.assertEqual(
                payload["status"]["sync_policy"], payload["sync_policy"])
            code, payload = api_call(
                service, "/api/rede/politica-sync",
                {"politica": {"languages": ["pt"], "order": "work_id"}})
            self.assertEqual(code, 200)
            self.assertEqual(payload["sync_policy"], {
                "languages": ["pt"], "max_work_bytes": None,
                "max_total_bytes": None, "order": "work_id"})
            code, _payload = api_call(
                service, "/api/rede/politica-sync",
                {"languages": ["fr"]}, headers={"X-VOX": "0"})
            self.assertEqual(code, 403)
            self.assertEqual(service.sync_policy_dict()["languages"],
                             ["pt"], "the gate refused before any change")
            code, payload = api_call(
                service, "/api/rede/politica-sync",
                {"politica": {"order": "nope"}})
            self.assertEqual(code, 400)
            self.assertEqual(payload["codigo"], "sync_policy_order")


class ManualDownloadUntouched(unittest.TestCase):
    def test_persons_own_download_ignores_the_policy(self):
        with tempfile.TemporaryDirectory() as data:
            service = enabled_service(data, {"languages": ["en"]})
            manifest, blobs, _raw = make_work(service, "So minha")
            service._fetch_chunk_anywhere = Fetcher(blobs)
            # The work is pt-BR: the policy would skip it in an
            # automatic round, but the person's direct download
            # carries it whole.
            result = service.download_work(manifest.work_id)
            self.assertTrue(service.work_complete(manifest.work_id))
            self.assertIsInstance(result, dict)


if __name__ == "__main__":
    unittest.main()
