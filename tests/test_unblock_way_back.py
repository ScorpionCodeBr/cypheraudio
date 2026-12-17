"""Blocking must never be a one-way door (hidden flaw, 2026-12-17).

A blocked curator vanished from the interface with their catalog,
and a blocked work had no unblock at all -- one mistaken tap was
permanent unless the person edited config files by hand. Status now
lists both, named, and the local API can undo either block.
"""

import tempfile
import unittest
from pathlib import Path

from cypheraudio.network import NetworkError, NetworkService


def make_service(data_dir):
    return NetworkService(data_dir, node_port=0, lan_port=0,
                          sync_interval=3600, enable_dht=False,
                          enable_upnp=False, enable_lan=False,
                          seed_starter=False)


class TestWayBack(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.svc = make_service(Path(self.tmp.name))

    def tearDown(self):
        self.tmp.cleanup()

    def test_blocked_curator_stays_listed_and_can_return(self):
        key = "c" * 64
        self.svc.set_curator_trust(key, "bloquear")
        curators = {c["public_key"]: c
                    for c in self.svc.status()["curators"]}
        self.assertIn(key, curators)
        self.assertEqual(curators[key]["trust"], "blocked")
        self.assertTrue(curators[key]["name"])
        # The listing survives a restart (config, not memory).
        again = make_service(Path(self.tmp.name))
        self.assertIn(key, {c["public_key"]
                            for c in again.status()["curators"]})
        again.set_curator_trust(key, "desbloquear")
        self.assertNotIn(key, {c["public_key"]
                               for c in again.status()["curators"]})
        self.assertNotIn(key, again.config["blocked_curators"])

    def test_blocked_work_listed_named_and_unblockable(self):
        work = "d" * 64
        self.svc.block_work(work)
        listed = self.svc.status()["blocked_works"]
        self.assertEqual([w["work_id"] for w in listed], [work])
        self.assertTrue(listed[0]["title"])
        self.svc.unblock_work(work)
        self.assertEqual(self.svc.status()["blocked_works"], [])
        self.assertNotIn(work, self.svc.config["blocked_works"])
        # Unblocking something never blocked is a calm no-op.
        self.svc.unblock_work(work)

    def test_invalid_work_ids_refused_both_ways(self):
        for bad in ("", "../etc", "xyz", "D" * 64):
            with self.assertRaises(NetworkError):
                self.svc.block_work(bad)
            with self.assertRaises(NetworkError):
                self.svc.unblock_work(bad)

    def test_network_still_off_by_default(self):
        self.assertFalse(self.svc.status()["enabled"])


if __name__ == "__main__":
    unittest.main()
