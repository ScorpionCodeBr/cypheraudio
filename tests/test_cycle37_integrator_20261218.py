"""Cycle 37 integrator: tap bounds and the hidden clients' smalls.

Skeptical review of the details tap found relays uncapped by count
(fast refusals could reveal one work id to every relay known, and
enumerating them started even after the wall fell) and the
session-only manifest cache unbounded. Hidden clients (first five
minutes) found: nothing on the installed app's first screen led to
the network or bundles, the empty network read as broken and told a
connected person to connect, the IP explanation sat below the
button the manual said it sat above, a dropped file could navigate
the app window away, and the manual still called itself v1.0.
"""

import hashlib
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cypheraudio import network as net
from cypheraudio.manifest import Chapter, WorkManifest
from cypheraudio.network import NetworkError, NetworkService

ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order
HTML = (ROOT / "site/index.html").read_text(encoding="utf-8")
PAGE = (HTML + "\n" + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 86: the page in load order -- the #rede section is net.js's injected template now, so section assertions read index + net.js


def service_in(data):
    service = NetworkService(
        data, node_port=0, lan_port=0, sync_interval=3600,
        enable_dht=False, enable_upnp=False, enable_lan=False,
        seed_starter=False)
    service.config["enabled"] = True
    return service


def manifest_of(tag):
    return WorkManifest(
        title=f"Aulas {tag}", author="Maria", language="pt-BR",
        license="CC0", created_at="", description="Livre.",
        chapters=[Chapter(
            id="c1", title="Parte 1", start_seconds=0.0,
            duration_seconds=3600.0,
            chunk_hashes=[hashlib.sha256(tag.encode()).hexdigest()],
            size_bytes=50_000_000, language="pt-BR")])


class TapBounds(unittest.TestCase):
    def test_relays_carry_the_same_count_cap_as_holders(self):
        with tempfile.TemporaryDirectory() as data:
            service = service_in(data)
            work = manifest_of("alvo")
            dialed = []

            def refuse(relay, path, **kwargs):
                dialed.append(relay)
                raise OSError("404 fast")

            targets = [(f"http://relay{i}.example", "ab" * 32)
                       for i in range(30)]
            with mock.patch.object(service, "_peer_addresses_for",
                                   return_value=[]), \
                    mock.patch.object(service, "_relay_targets_for",
                                      return_value=targets), \
                    mock.patch.object(net, "_http_get", refuse):
                with self.assertRaises(NetworkError):
                    service.work_details(work.work_id)
            self.assertEqual(len(dialed), net.PEERS_PER_ROUND)

    def test_session_curiosity_is_bounded_oldest_out(self):
        with tempfile.TemporaryDirectory() as data:
            service = service_in(data)
            works = [manifest_of(f"w{i}")
                     for i in range(net.DETAILS_SESSION_MAX + 5)]
            with mock.patch.object(service, "_reserve_disk",
                                   return_value=None):
                for work in works:
                    payload = service._keep_details(work.work_id, work)
                    self.assertFalse(payload["stored"])
            self.assertEqual(len(service._details_manifests),
                             net.DETAILS_SESSION_MAX)
            self.assertNotIn(works[0].work_id,
                             service._details_manifests)
            self.assertIn(works[-1].work_id,
                          service._details_manifests)


class FirstFiveMinutes(unittest.TestCase):
    def test_hero_leads_to_network_and_bundles_locally_only(self):
        self.assertEqual(HTML.count('id="heroRede"'), 1)
        link = re.search(r'<a id="heroRede"[^>]*>([^<]*)</a>', HTML)
        self.assertTrue(link)
        self.assertIn('href="#rede"', link.group(0))
        self.assertIn("hidden", link.group(0))  # public: never shown
        self.assertEqual(link.group(1), "Rede e pacotes")
        self.assertLess(link.start(), HTML.index('id="shelfTitle"'))
        self.assertIn('heroRede: "Rede e pacotes"', APP)
        self.assertIn('heroRede: "Network and bundles"', APP)
        # Revealed exactly where the loopback section is revealed.
        self.assertEqual(APP.count('$("heroRede").hidden = false'), 2)
        self.assertEqual(APP.count('$("rede").hidden = false'), 2)

    def test_empty_network_says_the_true_state(self):
        for key in ("redeEmptyNoPeers", "redeEmptyNoWorks"):
            self.assertEqual(APP.count(key + ': "'), 2, key)  # PT + EN
        self.assertIn("a rede pode estar vazia neste momento", APP)
        self.assertIn("não é defeito do seu VOX", APP)
        self.assertIn("pacotes viajam sem rede", APP)
        # Chosen by state, and the fact of a peer in the render key
        # so the word changes when a peer arrives, not only on
        # reload. Cycle 40: the count itself left the key -- 3 peers
        # becoming 4 repainted every card for one header number --
        # so the boolean is what stands guard now.
        self.assertIn("!st.enabled ? d.redeEmpty", APP)
        self.assertIn("!(Number(st.peers_online) > 0) "
                      "? d.redeEmptyNoPeers", APP)
        self.assertIn("Number(st.peers_online) > 0,", APP)

    def test_consent_line_above_the_button_manual_true(self):
        self.assertLess(PAGE.index('data-i18n="redeConsent"'),
                        PAGE.index('id="redeToggle"'))
        self.assertEqual(APP.count('redeConsent: "'), 2)
        self.assertIn("sua prateleira e seu endereço de internet "
                      "(IP) ficam visíveis", PAGE)
        pt = (ROOT / "docs/manual.pt-BR.md").read_text(encoding="utf-8")
        en = (ROOT / "docs/manual.md").read_text(encoding="utf-8")
        self.assertIn("a linha acima do botão", pt)
        self.assertIn("the line above the button", en)
        self.assertNotIn("descreve o VOX v1.0", pt)
        self.assertNotIn("describes VOX v1.0", en)
        self.assertIn("Rede e pacotes", pt)

    def test_dropped_file_never_navigates_the_app_away(self):
        init = APP[APP.index("function initNetwork()"):]
        self.assertIn('["dragover", "drop"]', init[:600])
        self.assertIn("e.preventDefault()", init[:600])
        self.assertIn("if (!NET_LOCAL) return;", init[:200])


if __name__ == "__main__":
    unittest.main()
