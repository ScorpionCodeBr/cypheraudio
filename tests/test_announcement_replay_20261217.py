"""Announcement replay: an old signed announcement must not win.

Announcements are signed and expiring, but until this fix nothing
compared a newcomer with what was already known about the same
identity. Anyone who had ever seen an announcement could send it
again while it was still inside its validity window (an hour for
an honest node, up to seven days for one signed that way) and:

* bring a dead old address back into a node's peer list, with a
  fresh ``last_seen``, and have that node re-serve it onward;
* overwrite the newer relay/works state stored for an address,
  or the whole relay-only record, failures and all;
* replace the current announcement at a meeting point, so every
  reader was pointed at where the shelf used to be.

The rule now is the one catalogs already had: per identity,
strictly older than the newest announcement ever accepted is
refused. Equal timestamps stay accepted -- an honest node signs
several flavors in the same second (direct, one per meeting
point, same-network), and ``created_at`` has one-second grain.
The wire format is unchanged, so older nodes still talk to newer
ones; they simply do not get this protection themselves.

Loopback only; no live network exists or is claimed.
"""

import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from cypheraudio.network import NetworkService, make_announcement
from cypheraudio.rendezvous import make_rendezvous_server
from cypheraudio.signing import generate_keypair

OLD_ADDRESS = "http://8.8.8.8:8770"
NEW_ADDRESS = "http://8.8.4.4:8770"
OLD_RELAY = "http://1.1.1.1:8772"
NEW_RELAY = "http://9.9.9.9:8772"


def make_service(data_dir):
    return NetworkService(data_dir, node_port=0, lan_port=0,
                          sync_interval=3600, enable_dht=False,
                          enable_upnp=False, enable_lan=False,
                          seed_starter=False)


class ReplayBase(unittest.TestCase):
    def setUp(self):
        self.now = int(time.time())
        self.private, self.public = generate_keypair()
        # An honest node's defaults: one-hour lifetime, re-signed
        # every round. The old one is half an hour old and still
        # perfectly valid -- expiry alone cannot stop its replay.
        self.old = make_announcement(
            self.private, [OLD_ADDRESS], works=1, now=self.now - 1800)
        self.new = make_announcement(
            self.private, [NEW_ADDRESS], works=5, now=self.now - 60)

    def service(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        return make_service(directory.name), directory.name


class NodeReplayTest(ReplayBase):
    def test_replayed_old_address_does_not_come_back(self):
        service, _ = self.service()
        self.assertTrue(service.ingest_announcement(
            self.new, source="gossip"))
        self.assertFalse(service.ingest_announcement(
            self.old, source="gossip"))
        self.assertEqual(sorted(service.peers), [NEW_ADDRESS])

    def test_replay_does_not_overwrite_newer_state(self):
        service, _ = self.service()
        old = make_announcement(
            self.private, [OLD_ADDRESS], relay=OLD_RELAY, works=1,
            now=self.now - 1800)
        new = make_announcement(
            self.private, [OLD_ADDRESS], relay=NEW_RELAY, works=9,
            now=self.now - 60)
        self.assertTrue(service.ingest_announcement(
            new, source="gossip"))
        seen_before = service.peers[OLD_ADDRESS]["last_seen"]
        self.assertFalse(service.ingest_announcement(
            old, source="gossip"))
        record = service.peers[OLD_ADDRESS]
        self.assertEqual(record["announcement"]["relay"], NEW_RELAY)
        self.assertEqual(record["announcement"]["works"], 9)
        self.assertEqual(record["last_seen"], seen_before)

    def test_relay_only_replay_keeps_record_and_failures(self):
        service, _ = self.service()
        old = make_announcement(
            self.private, [], relay=OLD_RELAY, works=1,
            now=self.now - 1800)
        new = make_announcement(
            self.private, [], relay=NEW_RELAY, works=9,
            now=self.now - 60)
        self.assertTrue(service.ingest_announcement(
            new, source="gossip"))
        service.peers[f"relay:{self.public}"]["failures"] = 7
        self.assertFalse(service.ingest_announcement(
            old, source="gossip"))
        record = service.peers[f"relay:{self.public}"]
        self.assertEqual(record["announcement"]["relay"], NEW_RELAY)
        self.assertEqual(record["failures"], 7)

    def test_long_lived_old_announcement_is_still_a_replay(self):
        # Signed for the protocol maximum a day ago: expiry would
        # let it circulate for six more days.
        service, _ = self.service()
        long_old = make_announcement(
            self.private, [OLD_ADDRESS], lifetime=7 * 24 * 3600,
            now=self.now - 86400)
        self.assertTrue(service.ingest_announcement(
            self.new, source="gossip"))
        self.assertFalse(service.ingest_announcement(
            long_old, source="directory"))
        self.assertEqual(sorted(service.peers), [NEW_ADDRESS])

    def test_directory_file_cannot_replay_either(self):
        service, _ = self.service()
        self.assertTrue(service.ingest_announcement(
            self.new, source="gossip"))
        result = service.import_directory(json.dumps({
            "format": "cypheraudio-directory/1",
            "announcements": [self.old], "catalogs": []}))
        self.assertEqual(result["announcements"], 0)
        self.assertEqual(sorted(service.peers), [NEW_ADDRESS])

    def test_the_mark_survives_restart_and_peer_loss(self):
        service, data_dir = self.service()
        self.assertTrue(service.ingest_announcement(
            self.new, source="gossip"))
        # Restart: the persisted mark still refuses the replay.
        again = make_service(data_dir)
        self.assertFalse(again.ingest_announcement(
            self.old, source="gossip"))
        # Peer record gone (pruned at the known-peers cap, say):
        # the mark is not stored in the record, so the dead
        # address still cannot be resurrected.
        again.peers.clear()
        again._save_peers()
        third = make_service(data_dir)
        self.assertFalse(third.ingest_announcement(
            self.old, source="gossip"))
        self.assertEqual(third.peers, {})

    def test_upgrade_seeds_the_mark_from_stored_peers(self):
        # A shelf written by a version without marks: peers.json
        # holds the new announcement, state.json knows no mark.
        # The first run of the fixed code must not accept the old
        # announcement just because its mark file starts empty.
        service, data_dir = self.service()
        self.assertTrue(service.ingest_announcement(
            self.new, source="gossip"))
        state_path = Path(data_dir) / "state.json"
        state = json.loads(state_path.read_text(encoding="utf-8")) \
            if state_path.exists() else {}
        state.pop("announcement_marks", None)
        state_path.write_text(json.dumps(state), encoding="utf-8")
        upgraded = make_service(data_dir)
        self.assertFalse(upgraded.ingest_announcement(
            self.old, source="gossip"))
        self.assertEqual(sorted(upgraded.peers), [NEW_ADDRESS])

    def test_superseded_announcement_is_not_re_served(self):
        # Old first, then new: both records may exist locally (the
        # flavors of an identity are never retired on a guess),
        # but only the newest may travel onward, by gossip or in
        # a directory file.
        service, _ = self.service()
        self.assertTrue(service.ingest_announcement(
            self.old, source="gossip"))
        self.assertTrue(service.ingest_announcement(
            self.new, source="gossip"))
        for payload in (service.peers_payload(),
                        service.export_directory()):
            carried = [a for a in payload["announcements"]
                       if a["public_key"] == self.public]
            self.assertEqual([a["addresses"] for a in carried],
                             [[NEW_ADDRESS]])


    def test_newer_home_announcement_stops_the_stale_public_one(self):
        # The newest known announcement is a same-network one,
        # which must never travel; the older public one must not
        # travel either just because it is the only public copy.
        service, _ = self.service()
        self.assertTrue(service.ingest_announcement(
            self.old, source="gossip"))
        home = make_announcement(
            self.private, ["http://192.168.0.10:8770"],
            now=self.now - 60)
        self.assertTrue(service.ingest_announcement(
            home, source="lan", allow_private=True,
            source_ip="192.168.0.10"))
        carried = [a for a in service.peers_payload()["announcements"]
                   if a["public_key"] == self.public]
        self.assertEqual(carried, [])


class MeetingPointReplayTest(ReplayBase):
    def setUp(self):
        super().setUp()
        # The meeting point's wall clock, held still until a test
        # moves it. Reading the real clock here flaked under load:
        # an announcement with about a second of life left could
        # expire before its own POST was served, and the test then
        # failed on the machine's mood, not on the rule. Waits and
        # rate limits inside the server stay monotonic, so holding
        # this still cannot hang a request.
        self.clock = [float(self.now)]
        self.server = make_rendezvous_server(
            "127.0.0.1", 0, clock=lambda: self.clock[0])
        threading.Thread(target=self.server.serve_forever,
                         daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.server.server_close)
        self.point = f"http://127.0.0.1:{self.server.server_address[1]}"

    def announce(self, announcement):
        request = urllib.request.Request(
            self.point + "/announce",
            data=json.dumps(
                {"announcement": announcement}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST")
        try:
            with urllib.request.urlopen(request, timeout=5) as answer:
                return answer.status
        except urllib.error.HTTPError as error:
            return error.code

    def served(self):
        with urllib.request.urlopen(
                self.point + "/announcements", timeout=5) as answer:
            return json.loads(answer.read())["announcements"]

    def test_meeting_point_refuses_the_replay(self):
        self.assertEqual(self.announce(self.new), 200)
        self.assertEqual(self.announce(self.old), 400)
        long_old = make_announcement(
            self.private, [OLD_ADDRESS], lifetime=7 * 24 * 3600,
            now=self.now - 86400)
        self.assertEqual(self.announce(long_old), 400)
        self.assertEqual([a["addresses"] for a in self.served()],
                         [[NEW_ADDRESS]])

    def test_expiry_of_the_new_one_opens_no_door(self):
        # A short-lived new announcement expiring must not make
        # room for a long-lived older one: the mark outlives the
        # announcement that earned it.
        short_new = make_announcement(
            self.private, [NEW_ADDRESS], lifetime=121,
            now=self.now - 120)
        # One second of life left on the meeting point's clock,
        # however long this machine takes to serve the POST.
        self.assertEqual(self.announce(short_new), 200)
        self.assertEqual([a["addresses"] for a in self.served()],
                         [[NEW_ADDRESS]])
        # Move that clock past the expiry instead of sleeping
        # through it: same pruning, no window to lose a race with.
        self.clock[0] = short_new["expires_at"] + 1
        self.assertEqual(self.served(), [])
        long_old = make_announcement(
            self.private, [OLD_ADDRESS], lifetime=7 * 24 * 3600,
            now=self.now - 86400)
        self.assertEqual(self.announce(long_old), 400)
        self.assertEqual(self.served(), [])

    def test_meeting_point_still_moves_forward(self):
        self.assertEqual(self.announce(self.old), 200)
        self.assertEqual(self.announce(self.new), 200)
        self.assertEqual([a["addresses"] for a in self.served()],
                         [[NEW_ADDRESS]])


class ReplayGuardsTest(ReplayBase):
    """What the fix must not break."""

    def test_newer_and_first_seen_announcements_still_land(self):
        service, _ = self.service()
        # Never seen this identity: an old-but-valid announcement
        # is all there is, and refusing it would only shrink the
        # mesh. Replay protection is relative to what is known.
        self.assertTrue(service.ingest_announcement(
            self.old, source="gossip"))
        self.assertTrue(service.ingest_announcement(
            self.new, source="gossip"))
        self.assertIn(NEW_ADDRESS, service.peers)

    def test_same_second_flavors_both_land(self):
        # One round signs the direct announcement and a relay one
        # per meeting point, often inside the same second.
        service, _ = self.service()
        direct = make_announcement(
            self.private, [NEW_ADDRESS], now=self.now - 60)
        relayed = make_announcement(
            self.private, [], relay=NEW_RELAY, now=self.now - 60)
        self.assertTrue(service.ingest_announcement(
            direct, source="gossip"))
        self.assertTrue(service.ingest_announcement(
            relayed, source="meeting"))
        self.assertIn(NEW_ADDRESS, service.peers)
        self.assertIn(f"relay:{self.public}", service.peers)

    def test_another_identity_is_unaffected(self):
        service, _ = self.service()
        self.assertTrue(service.ingest_announcement(
            self.new, source="gossip"))
        other_private, _other_public = generate_keypair()
        other_old = make_announcement(
            other_private, [OLD_ADDRESS], now=self.now - 1800)
        self.assertTrue(service.ingest_announcement(
            other_old, source="gossip"))

    def test_corrected_fast_clock_recovers_within_the_skew(self):
        # A cheap phone whose clock ran half an hour fast, then
        # was corrected: its fresh announcements look older than
        # the mark and are refused -- but only until its clock
        # reaches the mark again, at most MAX_CLOCK_SKEW later,
        # because nothing further in the future was ever accepted.
        service, _ = self.service()
        fast = make_announcement(
            self.private, [OLD_ADDRESS], now=self.now + 1800)
        self.assertTrue(service.ingest_announcement(
            fast, source="gossip"))
        corrected = make_announcement(
            self.private, [NEW_ADDRESS], now=self.now)
        self.assertFalse(service.ingest_announcement(
            corrected, source="gossip"))
        caught_up = make_announcement(
            self.private, [NEW_ADDRESS], now=self.now + 1800)
        self.assertTrue(service.ingest_announcement(
            caught_up, source="gossip"))
        self.assertIn(NEW_ADDRESS, service.peers)


if __name__ == "__main__":
    unittest.main()
