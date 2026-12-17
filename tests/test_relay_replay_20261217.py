"""Relay proof replay: reproduced on the pre-fix code, pinned here.

What the reproduction against a real meeting point showed:

* Poll replay was real. Polling drains a shelf's queue and the
  signed proof (public key + second, valid five minutes either
  side of the point's clock, riding in the address of what is
  usually plain HTTP) carried no nonce, so one captured poll
  replayed again and again stole every fetch queued for that
  shelf: the shelf saw an empty queue, requesters got 504, and
  the replayer learned which chunks people asked for. Signatures
  are deterministic and a busy shelf polls twice inside one
  second, so remembering signatures would have broken the busy
  legitimate shelf -- hence a signed random nonce per poll.
* Respond replay was not exploitable as such: the proof binds a
  128-bit random request id and the entry is dropped on
  delivery, so a captured answer fits no other request and no
  later moment. Two real gaps sat next to it: the status was
  not signed (genuine bytes could be handed over under a 404),
  and a second respond overwrote a set result until the waiter
  woke. Version 2 signs the status; the first answer wins.

Compatibility pinned here too: a node from before nonces still
polls and answers, a current node still works through a meeting
point running old code (legacy only after a refused nonce proof,
re-probed hourly), and a captured current proof cannot be
stripped or re-aimed into the legacy shape.
"""

import base64
import hashlib
import http.client
import json
import secrets
import tempfile
import threading
import time
import unittest
import urllib.parse

from cypheraudio import network as net
from cypheraudio import rendezvous as rv
from cypheraudio.signing import generate_keypair, sign


def make_service(data_dir):
    return net.NetworkService(
        data_dir, node_port=0, lan_port=0, sync_interval=3600,
        enable_dht=False, enable_upnp=False, enable_lan=False,
        seed_starter=False)


class RelayServerTest(unittest.TestCase):
    def setUp(self):
        self._waits = (rv.POLL_WAIT_SECONDS, rv.FETCH_WAIT_SECONDS)
        rv.POLL_WAIT_SECONDS = 0.3
        rv.FETCH_WAIT_SECONDS = 5.0
        self.server = rv.make_rendezvous_server("127.0.0.1", 0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever,
                         daemon=True).start()
        self.private, self.public = generate_keypair()
        _, health = self.call("GET", "/health")
        self.point_id = json.loads(health).get("point_id", "0" * 32)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        rv.POLL_WAIT_SECONDS, rv.FETCH_WAIT_SECONDS = self._waits

    def call(self, method, path, payload=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port,
                                          timeout=10)
        body = json.dumps(payload).encode() \
            if payload is not None else None
        conn.request(method, path, body=body,
                     headers={"Content-Type": "application/json"})
        response = conn.getresponse()
        data = response.read()
        conn.close()
        return response.status, data

    def queue_fetch(self, path="/vox/catalog", public=None):
        box = {}

        def fetch():
            box["result"] = self.call(
                "GET", f"/relay/fetch/{public or self.public}{path}")

        thread = threading.Thread(target=fetch, daemon=True)
        thread.start()
        time.sleep(0.25)  # let the relay queue it
        return thread, box

    def nonce_poll_url(self, ts=None, nonce=None, private=None,
                       public=None):
        private = private or self.private
        public = public or self.public
        ts = int(time.time()) if ts is None else ts
        nonce = secrets.token_hex(16) if nonce is None else nonce
        signature = sign(
            private,
            f"vox-relay-poll/2:{self.point_id}:{public}:{ts}:{nonce}"
            .encode())
        return "/relay/poll?" + urllib.parse.urlencode({
            "public_key": public, "ts": ts, "nonce": nonce,
            "signature": signature})

    def legacy_poll_url(self, ts=None, private=None, public=None):
        private = private or self.private
        public = public or self.public
        ts = int(time.time()) if ts is None else ts
        signature = sign(private,
                         f"vox-relay-poll:{public}:{ts}".encode())
        return "/relay/poll?" + urllib.parse.urlencode({
            "public_key": public, "ts": ts, "signature": signature})

    def respond_payload(self, request_id, status=200, body=b"ok",
                        version=2, ts=None):
        ts = int(time.time()) if ts is None else ts
        digest = hashlib.sha256(body).hexdigest()
        payload = {
            "public_key": self.public, "id": request_id,
            "status": status,
            "body_b64": base64.b64encode(body).decode(), "ts": ts}
        if version == 2:
            payload["proof_version"] = 2
            message = (f"vox-relay-respond/2:{request_id}:{status}:"
                       f"{digest}:{ts}")
        else:
            message = f"vox-relay-respond:{request_id}:{digest}:{ts}"
        payload["signature"] = sign(self.private, message.encode())
        return payload

    def poll_one(self, url=None):
        status, data = self.call("GET", url or self.nonce_poll_url())
        self.assertEqual(status, 200)
        requests = json.loads(data)["requests"]
        self.assertEqual(len(requests), 1)
        return requests[0]


class PollReplayTest(RelayServerTest):
    def test_captured_poll_cannot_steal_the_next_fetch(self):
        captured = self.nonce_poll_url()
        thread, box = self.queue_fetch()
        first = self.poll_one(captured)
        self.assertEqual(self.call(
            "POST", "/relay/respond",
            self.respond_payload(first["id"]))[0], 200)
        thread.join(5)
        self.assertEqual(box["result"], (200, b"ok"))

        thread, box = self.queue_fetch("/chunks/" + "a" * 64)
        status, _ = self.call("GET", captured)  # the replay
        self.assertEqual(status, 403)
        # The fetch is still the shelf's, and the requester is
        # answered instead of timing out.
        stolen = self.poll_one()
        self.assertEqual(stolen["path"], "/chunks/" + "a" * 64)
        self.assertEqual(self.call(
            "POST", "/relay/respond",
            self.respond_payload(stolen["id"], body=b"chunk"))[0], 200)
        thread.join(5)
        self.assertEqual(box["result"], (200, b"chunk"))

    def test_replay_loses_even_during_the_genuine_long_poll(self):
        rv.POLL_WAIT_SECONDS = 2.0
        captured = self.nonce_poll_url()
        box = {}

        def genuine():
            box["result"] = self.call("GET", captured)

        thread = threading.Thread(target=genuine, daemon=True)
        thread.start()
        time.sleep(0.3)  # the genuine poll is inside, waiting
        self.assertEqual(self.call("GET", captured)[0], 403)
        fetch_thread, fetch_box = self.queue_fetch()
        thread.join(5)
        status, data = box["result"]
        self.assertEqual(status, 200)
        request = json.loads(data)["requests"][0]
        self.assertEqual(self.call(
            "POST", "/relay/respond",
            self.respond_payload(request["id"]))[0], 200)
        fetch_thread.join(5)
        self.assertEqual(fetch_box["result"], (200, b"ok"))

    def test_busy_shelf_polling_twice_in_one_second_still_works(self):
        ts = int(time.time())
        for _ in range(2):
            thread, box = self.queue_fetch()
            request = self.poll_one(self.nonce_poll_url(ts=ts))
            self.assertEqual(self.call(
                "POST", "/relay/respond",
                self.respond_payload(request["id"]))[0], 200)
            thread.join(5)
            self.assertEqual(box["result"], (200, b"ok"))

    def test_captured_proof_cannot_be_stripped_or_reaimed(self):
        captured = self.nonce_poll_url()
        self.assertEqual(self.call("GET", captured)[0], 200)
        parsed = urllib.parse.urlsplit(captured)
        fields = dict(urllib.parse.parse_qsl(parsed.query))
        stripped = {k: v for k, v in fields.items() if k != "nonce"}
        self.assertEqual(self.call(
            "GET", "/relay/poll?" + urllib.parse.urlencode(stripped)
        )[0], 403)
        reaimed = dict(fields, nonce=secrets.token_hex(16))
        self.assertEqual(self.call(
            "GET", "/relay/poll?" + urllib.parse.urlencode(reaimed)
        )[0], 403)

    def test_captured_poll_fits_no_other_meeting_point(self):
        other = rv.make_rendezvous_server("127.0.0.1", 0)
        threading.Thread(target=other.serve_forever, daemon=True).start()
        try:
            captured = self.nonce_poll_url()
            self.assertEqual(self.call("GET", captured)[0], 200)
            # Unspent there, fresh, correctly signed -- but named
            # for this run of this point, so it is nothing there.
            # A restart of this point renames the run the same way.
            conn = http.client.HTTPConnection(
                "127.0.0.1", other.server_address[1], timeout=10)
            conn.request("GET", captured)
            response = conn.getresponse()
            response.read()
            conn.close()
            self.assertEqual(response.status, 403)
        finally:
            other.shutdown()
            other.server_close()

    def test_malformed_nonce_refused_even_when_signed(self):
        for nonce in ("abc", "Z" * 32, "a" * 64):
            self.assertEqual(self.call(
                "GET", self.nonce_poll_url(nonce=nonce))[0], 403, nonce)

    def test_legacy_node_still_polls_and_answers(self):
        thread, box = self.queue_fetch()
        request = self.poll_one(self.legacy_poll_url())
        self.assertEqual(self.call(
            "POST", "/relay/respond",
            self.respond_payload(request["id"], version=1))[0], 200)
        thread.join(5)
        self.assertEqual(box["result"], (200, b"ok"))

    def test_legacy_proof_refused_once_identity_polls_with_nonce(self):
        self.assertEqual(self.call("GET", self.nonce_poll_url())[0], 200)
        self.assertEqual(self.call("GET", self.legacy_poll_url())[0], 403)
        # Only that identity is pinned; an old node elsewhere in
        # the same meeting point keeps working.
        other_private, other_public = generate_keypair()
        self.assertEqual(self.call("GET", self.legacy_poll_url(
            private=other_private, public=other_public))[0], 200)


class RespondProofTest(RelayServerTest):
    def test_status_tampering_refused_genuine_answer_delivered(self):
        thread, box = self.queue_fetch()
        request = self.poll_one()
        genuine = self.respond_payload(request["id"], status=200,
                                       body=b'{"catalog":2}')
        self.assertEqual(self.call(
            "POST", "/relay/respond", dict(genuine, status=404))[0], 403)
        self.assertEqual(self.call(
            "POST", "/relay/respond", genuine)[0], 200)
        thread.join(5)
        self.assertEqual(box["result"], (200, b'{"catalog":2}'))

    def test_version2_answer_cannot_be_downgraded(self):
        thread, box = self.queue_fetch()
        request = self.poll_one()
        genuine = self.respond_payload(request["id"])
        downgraded = {k: v for k, v in genuine.items()
                      if k != "proof_version"}
        self.assertEqual(self.call(
            "POST", "/relay/respond", downgraded)[0], 403)
        self.assertEqual(self.call(
            "POST", "/relay/respond",
            dict(genuine, proof_version=3))[0], 403)
        self.assertEqual(self.call(
            "POST", "/relay/respond", genuine)[0], 200)
        thread.join(5)
        self.assertEqual(box["result"], (200, b"ok"))

    def test_answer_fits_no_other_request_and_no_later_moment(self):
        thread, box = self.queue_fetch()
        first = self.poll_one()
        genuine = self.respond_payload(first["id"])
        self.assertEqual(self.call(
            "POST", "/relay/respond", genuine)[0], 200)
        thread.join(5)
        self.assertEqual(self.call(
            "POST", "/relay/respond", genuine)[0], 404)
        thread, box = self.queue_fetch()
        second = self.poll_one()
        self.assertEqual(self.call(
            "POST", "/relay/respond",
            dict(genuine, id=second["id"]))[0], 403)
        self.assertEqual(self.call(
            "POST", "/relay/respond",
            self.respond_payload(second["id"]))[0], 200)
        thread.join(5)

    def test_first_answer_wins(self):
        # Over HTTP the waiter usually wakes before a second
        # respond lands; the race itself is pinned at the queue.
        point = rv._MeetingPoint()
        entry = point.queue_fetch(self.public, "/vox/catalog")
        self.assertTrue(point.respond(self.public, entry["id"],
                                      200, b"ok"))
        self.assertFalse(point.respond(self.public, entry["id"],
                                       500, b"bad"))
        self.assertEqual(point.wait_result(entry, 0.1), (200, b"ok"))


class NonceRegistryTest(unittest.TestCase):
    def test_spent_through_the_window_capped_closed_then_pruned(self):
        point = rv._MeetingPoint()
        now = int(time.time())
        _, public = generate_keypair()
        nonce = secrets.token_hex(16)
        self.assertEqual(point.claim_poll_nonce(public, nonce, now),
                         "ok")
        self.assertEqual(
            point.used_poll_nonces[(public, nonce)],
            now + rv.RELAY_PROOF_WINDOW_SECONDS)
        self.assertEqual(point.claim_poll_nonce(public, nonce, now),
                         "replay")
        # The same nonce under another identity is another proof.
        _, other = generate_keypair()
        self.assertEqual(point.claim_poll_nonce(other, nonce, now),
                         "ok")

        original = rv.MAX_USED_POLL_NONCES
        rv.MAX_USED_POLL_NONCES = len(point.used_poll_nonces)
        try:
            # Full of unexpired nonces: refuse, never forget one.
            self.assertEqual(point.claim_poll_nonce(
                public, secrets.token_hex(16), now), "full")
            self.assertEqual(point.claim_poll_nonce(
                public, nonce, now), "replay")
            point.used_poll_nonces = {
                key: now - 1 for key in point.used_poll_nonces}
            self.assertEqual(point.claim_poll_nonce(
                public, secrets.token_hex(16), now), "ok")
        finally:
            rv.MAX_USED_POLL_NONCES = original


class RelayClientTest(RelayServerTest):
    def test_current_node_against_current_point(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            point = f"http://127.0.0.1:{self.port}"
            thread, box = self.queue_fetch()
            data_out, version = service._relay_poll(
                point, self.private, self.public)
            self.assertEqual(version, 2)
            request = data_out["requests"][0]
            payload = net._relay_respond_payload(
                self.private, self.public, request["id"], 200,
                b"ok", version)
            self.assertEqual(self.call(
                "POST", "/relay/respond", payload)[0], 200)
            thread.join(5)
            self.assertEqual(box["result"], (200, b"ok"))

    def test_old_point_fallback_remembered_and_reprobed(self):
        attempts = []

        def old_point(address, path, **kwargs):
            attempts.append(path)
            if path == "/health":
                return {"status": "ok", "announcements": 0}
            if "nonce=" in path:
                raise AssertionError("nonce sent to a legacy point")
            return {"requests": []}

        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            original = net._http_get_json
            net._http_get_json = old_point
            try:
                _, version = service._relay_poll(
                    "http://point.example", self.private, self.public)
                self.assertEqual(version, 1)
                self.assertEqual(attempts[0], "/health")
                _, version = service._relay_poll(
                    "http://point.example", self.private, self.public)
                self.assertEqual(version, 1)
                # Remembered: no health probe on every poll.
                self.assertEqual(attempts.count("/health"), 1)
                # After the hour it probes again, in case the
                # point upgraded meanwhile.
                service._relay_legacy_until["http://point.example"] = 0.0
                service._relay_poll("http://point.example",
                                    self.private, self.public)
                self.assertEqual(attempts.count("/health"), 2)
            finally:
                net._http_get_json = original

    def test_restarted_point_is_relearned_not_downgraded(self):
        names = iter(["a" * 32, "b" * 32])
        state = {"name": None, "polls": 0}

        def restarting(address, path, **kwargs):
            if path == "/health":
                state["name"] = next(names)
                return {"status": "ok", "point_id": state["name"]}
            state["polls"] += 1
            if state["polls"] == 1:
                raise OSError("HTTP 403")  # signed for the old run
            self.assertIn("nonce=", path)
            return {"requests": []}

        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            original = net._http_get_json
            net._http_get_json = restarting
            try:
                _, version = service._relay_poll(
                    "http://p.example", self.private, self.public)
                self.assertEqual(version, 2)
                self.assertEqual(
                    service._relay_point_ids["http://p.example"],
                    "b" * 32)
            finally:
                net._http_get_json = original

    def test_busy_or_skewed_point_never_downgrades(self):
        attempts = []

        def make(error):
            def point(address, path, **kwargs):
                attempts.append(path)
                if path == "/health":
                    return {"status": "ok", "point_id": "c" * 32}
                raise OSError(error)
            return point

        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            original = net._http_get_json
            try:
                net._http_get_json = make("HTTP 503")
                with self.assertRaises(OSError):
                    service._relay_poll("http://p.example",
                                        self.private, self.public)
                # One nonce poll, no legacy try around a busy point.
                polls = [a for a in attempts if a != "/health"]
                self.assertEqual(len(polls), 1)
                self.assertIn("nonce=", polls[0])
                # A drifted clock is refused by the same run name:
                # raised, never remembered as legacy, never retried
                # with the weaker proof.
                attempts.clear()
                net._http_get_json = make("HTTP 403")
                with self.assertRaises(OSError):
                    service._relay_poll("http://p.example",
                                        self.private, self.public)
                polls = [a for a in attempts if a != "/health"]
                self.assertEqual(len(polls), 1)
                self.assertIn("nonce=", polls[0])
                self.assertNotIn("http://p.example",
                                 service._relay_legacy_until)
            finally:
                net._http_get_json = original


if __name__ == "__main__":
    unittest.main()
