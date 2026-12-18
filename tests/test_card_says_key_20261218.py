"""The card says which key it is (cycle 32, hidden clients).

Reproduced on 1.6.23: a hostile client signed another key's
generated shelf name into its own catalog and the receiving card
showed that name with no key at all; invisible twins dodged the
shared-name mark; a 256-character remote name filled the phone
screen; Enter saved nothing. Display only -- a signed catalog
re-served to peers is never rewritten.
"""
import re, subprocess, tempfile, unittest
from pathlib import Path
from tests.test_shelf_name_20261218 import svc, with_work, APP

def hostile(service, name):
    service.config["shelf_name"] = name  # a client that ignores the rules
    service._my_catalog_cache = None
    return service.my_catalog().to_dict()

class CardSaysKey(unittest.TestCase):
    def test_generated_name_of_another_key_shown_as_its_own(self):
        with tempfile.TemporaryDirectory() as d1, \
                tempfile.TemporaryDirectory() as d2, \
                tempfile.TemporaryDirectory() as db:
            victim, fake, b = svc(d1), svc(d2), svc(db)
            victim.ensure_identity(); with_work(fake, d2, 660, "Aula falsa")
            signed = hostile(fake, "Prateleira VOX " + victim.public_key[:8])
            b.ingest_catalog(signed, source="test")
            shown = [w["curator_name"] for w in b.network_works()]
            self.assertEqual(shown, ["Prateleira VOX " + fake.public_key[:8]])
            self.assertEqual([c["name"] for c in b.status()["curators"]], shown)
            # The signed catalog itself is untouched when re-served.
            self.assertIn(victim.public_key[:8], str(b.catalogs_payload()))
            # Its own generated name, and a person's words, pass whole.
            b.ingest_catalog(hostile(fake, "Prateleira VOX da Maria"), source="t")
            self.assertEqual([w["curator_name"] for w in b.network_works()],
                             ["Prateleira VOX da Maria"])

    def test_long_remote_name_cut_for_screen_only(self):
        with tempfile.TemporaryDirectory() as d1, \
                tempfile.TemporaryDirectory() as db:
            a, b = svc(d1), svc(db); with_work(a, d1)
            b.ingest_catalog(hostile(a, "A" * 256), source="test")
            self.assertEqual(b.network_works()[0]["curator_name"],
                             "A" * 64 + "…")
            self.assertIn("A" * 256, str(b.catalogs_payload()))

    def test_enter_saves_and_invisible_twins_are_shared(self):
        for field, btn in (("redePeerInput","redePeerBtn"),
                           ("redePointInput","redePointBtn"),
                           ("redeShelfNameInput","redeShelfBtn")):
            self.assertIn(f'["{field}", "{btn}"]', APP)
        self.assertIn('e.key === "Enter" && !$(btn).disabled', APP)
        self.assertIn("w.curator\n                ? \" · \" + d.redeCuratorKey", APP)
        # Real functions in Node: ZWJ/ZWNJ/VS/NBSP twins are shared.
        from tests.test_shelf_name_20261218 import fn
        strings = re.search(r'const SITE_URL = "[^"]+";\nconst STR = \{.*?\n\};',
                            APP, re.S).group(0)
        code = 'let lang="pt";\n' + strings + "\n".join(
            fn(n) for n in ("fold","curatorName","sharedCuratorKeys")) + r'''
const k1="1".repeat(64), k2="2".repeat(64);
for (const twin of ["Aulas\u200d vivas","Aulas\u200c vivas",
                    "Aulas\ufe0f vivas","Aulas\u00a0vivas"]) {
  const s=sharedCuratorKeys([{public_key:k1,name:"Aulas vivas"},
                             {public_key:k2,name:twin}]);
  if(!(s.has(k1)&&s.has(k2))){console.error("twin dodged",JSON.stringify(twin));process.exit(1);}
}'''
        p = subprocess.run(["node","-e",code], capture_output=True,
                           text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
