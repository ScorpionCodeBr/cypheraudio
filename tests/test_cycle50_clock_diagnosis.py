"""A wrong clock does not empty the network in silence.

Cycle 47/48 hidden clients, proved then: a device clock 61 minutes
off refuses every honest announcement (from the future when the
clock is behind, already expired when it is ahead), the person sees
zero peers forever, and nothing on screen or in the manual mentioned
the device clock. The one-hour window itself is right -- the defect
was the silence, so no acceptance window moves here: refusals stay
refusals, and only the explanation is born.

The diagnosis is deliberately hard to earn. Evidence is a live
announcement that is valid in everything except time (the real
validator re-runs at the announcement's own moment, signature and
address policy included), delivered by a named channel; a directory
file, which may honestly be old, is never evidence. It takes at
least three distinct signed identities, agreeing on roughly the
same moment, through at least two distinct delivery channels -- so
one lying peer, however many identities it mints, never accuses the
person's clock alone. Evidence decays on a monotonic clock (the
wall clock is the suspect), is re-judged against the current wall
clock at every status (a corrected clock stops being accused), and
conflicting directions say nothing. Signature checks for refused
announcements are budgeted, per channel and in total, so a flood
cannot turn the explanation into a cost.

Synthetic signed announcements and Node emulation only; no live
network exists or is claimed.
"""
import json
import re
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from cypheraudio.network import (CLOCK_CHECKS_PER_WINDOW,
                                 CLOCK_EVIDENCE_MAX,
                                 CLOCK_EVIDENCE_WINDOW_SECONDS,
                                 make_announcement)
from cypheraudio.signing import generate_keypair
from tests.test_network import make_service

ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order
NODE = unittest.skipUnless(shutil.which("node"), "node not available")
PEER_A = "http://8.8.4.4:8770"
PEER_B = "http://1.1.1.1:8770"


def announcement(seed, created, lifetime=3600):
    private, public = generate_keypair(bytes([seed]) * 32)
    return public, make_announcement(
        private, [f"http://8.8.8.{10 + seed}:8770"],
        lifetime=lifetime, now=created)


class ClockBase(unittest.TestCase):
    def setUp(self):
        self.now = int(time.time())
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.service = make_service(directory.name)

    def feed(self, items):
        """items: (seed, created, witness[, lifetime])."""
        keys = []
        for item in items:
            seed, created, witness = item[:3]
            lifetime = item[3] if len(item) > 3 else 3600
            public, data = announcement(seed, created, lifetime)
            keys.append(public)
            self.assertFalse(self.service.ingest_announcement(
                data, source="gossip", witness=witness))
        return keys

    def future(self, seeds=(1, 2, 3), at=None):
        at = self.now + 7200 if at is None else at
        return self.feed([(s, at + s * 60, PEER_A if s % 2 else PEER_B)
                          for s in seeds])


class Diagnosis(ClockBase):
    def test_behind_clock_is_named_and_nothing_is_accepted(self):
        keys = self.future()
        status = self.service.status()
        self.assertEqual(status["peers_known"], 0)  # refusals stay
        diagnosis = status["clock_diagnosis"]
        self.assertEqual(diagnosis["direction"], "behind")
        self.assertEqual(diagnosis["identities"], 3)
        self.assertEqual(diagnosis["sources"], 2)
        for key in keys:  # no full key ever rides to the interface
            self.assertNotIn(key, json.dumps(diagnosis))

    def test_ahead_clock_is_named_from_expired_announcements(self):
        # Honest one-hour announcements, local clock two hours fast:
        # every one is "already expired" here.
        self.feed([(s, self.now - 7200 + s * 60,
                    PEER_A if s % 2 else PEER_B) for s in (1, 2, 3)])
        diagnosis = self.service.status()["clock_diagnosis"]
        self.assertEqual(diagnosis["direction"], "ahead")
        self.assertEqual(self.service.peers, {})

    def test_61_minutes_either_way_still_refuses_exactly(self):
        # The window did not move: +-61 min refused, inside it taken.
        self.feed([(1, self.now + 3660, PEER_A),
                   (2, self.now - 3660, PEER_B)])
        _key, fresh = announcement(3, self.now - 60)
        self.assertTrue(self.service.ingest_announcement(
            fresh, source="gossip", witness=PEER_A))
        _key, skewed = announcement(4, self.now + 3540)
        self.assertTrue(self.service.ingest_announcement(
            skewed, source="gossip", witness=PEER_B))

    def test_one_lying_peer_never_accuses_however_many_keys(self):
        self.feed([(s, self.now + 7200 + s * 60, PEER_A)
                   for s in range(1, 7)])
        self.assertIsNone(self.service.status()["clock_diagnosis"])

    def test_two_identities_are_not_a_verdict(self):
        self.future(seeds=(1, 2))
        self.assertIsNone(self.service.status()["clock_diagnosis"])

    def test_forged_and_tampered_are_never_evidence(self):
        for seed in (1, 2, 3):
            _key, data = announcement(seed, self.now + 7200)
            data["works"] = 999  # signature no longer covers it
            self.assertFalse(self.service.ingest_announcement(
                data, source="gossip",
                witness=PEER_A if seed % 2 else PEER_B))
        self.assertIsNone(self.service.status()["clock_diagnosis"])
        self.assertEqual(self.service._clock_evidence, [])

    def test_no_named_channel_no_evidence(self):
        # A directory file may honestly be old; unknown provenance
        # never accuses anyone's clock.
        for seed in (1, 2, 3):
            _key, data = announcement(seed, self.now + 7200)
            self.assertFalse(self.service.ingest_announcement(
                data, source="directory"))
        self.assertIsNone(self.service.status()["clock_diagnosis"])

    def test_incoherent_moments_are_not_one_clock(self):
        # +2 hours, +30 days, +60 days: three liars, not one clock.
        self.feed([(1, self.now + 7200, PEER_A),
                   (2, self.now + 30 * 86400, PEER_B),
                   (3, self.now + 60 * 86400, PEER_A)])
        self.assertIsNone(self.service.status()["clock_diagnosis"])

    def test_conflicting_directions_say_nothing(self):
        self.future(seeds=(1, 2, 3))
        self.feed([(s, self.now - 7200 + s * 60,
                    PEER_A if s % 2 else PEER_B) for s in (4, 5, 6)])
        self.assertIsNone(self.service.status()["clock_diagnosis"])

    def test_evidence_decays_and_a_fixed_clock_is_not_accused(self):
        self.future()
        service = self.service
        self.assertIsNotNone(service._clock_diagnosis())
        seen = max(e["seen"] for e in service._clock_evidence)
        self.assertIsNone(service._clock_diagnosis(
            mono=seen + CLOCK_EVIDENCE_WINDOW_SECONDS + 1))
        # The person fixed the clock: the same evidence, re-judged
        # against the corrected wall clock, accuses nobody.
        self.assertIsNone(service._clock_diagnosis(
            now=self.now + 7200))

    def test_fixed_ahead_clock_is_not_accused_either(self):
        self.feed([(s, self.now - 7200 + s * 60,
                    PEER_A if s % 2 else PEER_B) for s in (1, 2, 3)])
        self.assertIsNotNone(self.service._clock_diagnosis())
        self.assertIsNone(self.service._clock_diagnosis(
            now=self.now - 7200 + 300))

    def test_flood_of_refusals_is_budgeted_not_unbounded(self):
        # 400 well-formed, future, unsigned-in-fact announcements
        # through 40 channels: signature checks stop at the declared
        # budget, evidence stays empty, nothing grows with the flood.
        _key, template = announcement(1, self.now + 7200)
        for n in range(400):
            data = dict(template)
            data["public_key"] = f"{n + 1:064x}"
            self.service.ingest_announcement(
                data, source="gossip",
                witness=f"http://8.8.4.{n % 40}:8770")
        self.assertLessEqual(len(self.service._clock_checks),
                             CLOCK_CHECKS_PER_WINDOW)
        self.assertEqual(self.service._clock_evidence, [])
        self.assertIsNone(self.service.status()["clock_diagnosis"])

    def test_evidence_table_has_a_declared_ceiling(self):
        service = self.service
        mono = time.monotonic()
        service._clock_evidence = [
            {"direction": "behind", "key": f"{n:064x}",
             "witness": f"w{n}", "created": self.now + 7200,
             "expires": self.now + 10800, "seen": mono}
            for n in range(CLOCK_EVIDENCE_MAX + 50)]
        self.future(seeds=(9,))
        self.assertLessEqual(len(service._clock_evidence),
                             CLOCK_EVIDENCE_MAX)


@NODE
class InterfaceWords(unittest.TestCase):
    def test_plain_words_both_directions_both_languages(self):
        fn = re.search(r"function clockLine\([^)]*\) \{.*?\n\}",
                       APP, re.S)
        self.assertTrue(fn, "clockLine missing")
        script = (re.search(r"const SITE_URL = [^\n]+\n", APP).group(0)
                  + re.search(r"const STR = \{.*?\n\};", APP, re.S).group(0)
                  # cycle 84: rede* words live in net.js (NET_STR),
                  # merged into STR in load order, as net.js does.
                  + "\n" + re.search(r"const NET_STR = \{.*?\n\};", APP,
                                     re.S).group(0)
                  + "\nfor (const l of Object.keys(NET_STR))"
                  " Object.assign(STR[l], NET_STR[l]);"
                  + """
const must = (c, m) => { if (!c) { console.error(m); process.exit(1); } };
let lang = "pt";
""" + fn.group(0) + """
let s = clockLine({ clock_diagnosis: { direction: "behind",
  identities: 3, sources: 2 } });
must(s.includes("relógio deste aparelho parece atrasado"), s);
must(s.includes("você") && s.includes("automático"), s);
s = clockLine({ clock_diagnosis: { direction: "ahead",
  identities: 4, sources: 2 } });
must(s.includes("parece adiantado"), s);
must(clockLine({ clock_diagnosis: null }) === "", "null");
must(clockLine({}) === "", "older app");
must(clockLine({ clock_diagnosis: { direction: "sideways" } }) === "",
     "mangled");
must(clockLine({ clock_diagnosis: "behind" }) === "", "string");
lang = "en";
s = clockLine({ clock_diagnosis: { direction: "behind" } });
must(s.includes("clock") && s.includes("behind"), s);
s = clockLine({ clock_diagnosis: { direction: "ahead" } });
must(s.includes("ahead"), s);
console.log("PASS clock words");
""")
        p = subprocess.run(["node", "-e", script], capture_output=True,
                           text=True, timeout=60, cwd=ROOT)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("PASS clock words", p.stdout)
        # The line rides the status words written every render, so a
        # poll can raise it and take it away without a repaint key.
        self.assertIn('clockLine(st)', APP)


if __name__ == "__main__":
    unittest.main()
