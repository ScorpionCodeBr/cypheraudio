"""A shelf name the person chose (cycle 31).

Reproduced on the 1.6.22 tree before the fix, running the real
service: the own shelf was "Prateleira VOX 5aacb930" in its signed
catalog, no setter, no config field, no status field, no form and
no endpoint existed -- a peer could only ever read a key fragment.

The name is a label, never an identity: it rides only the signed
own catalog (announcements carry no name), the key never moves,
anyone may pick the same words, and the interface shows the key
fragment where trust is decided and on cards whose name is shared.
Emulation, labelled: real services, catalogs and loopback HTTP on
this machine; the interface functions run in Node against stubs.
No live volunteer network exists.
"""
import json, math, re, shutil, struct, subprocess, tempfile, threading
import unittest, urllib.error, urllib.request, wave
from pathlib import Path

from cypheraudio.manifest import canonical_json
from cypheraudio.network import NetworkError, NetworkService
from cypheraudio.signing import verify

ROOT = Path(__file__).resolve().parent.parent
APP = ((ROOT / "site/app.js").read_text(encoding="utf-8") + "\n"
       + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 81: app.js + net.js, the two scripts in load order
HTML = (ROOT / "site/index.html").read_text(encoding="utf-8")
PAGE = (HTML + "\n" + (ROOT / "site/net.js").read_text(encoding="utf-8"))  # cycle 86: the page in load order -- the #rede section is net.js's injected template now, so section assertions read index + net.js


def svc(data):
    return NetworkService(data, node_port=0, lan_port=0,
                          sync_interval=3600, enable_dht=False,
                          enable_upnp=False, enable_lan=False,
                          seed_starter=False)


def tone(path, freq=440):
    with wave.open(str(path), "wb") as h:
        h.setnchannels(1); h.setsampwidth(2); h.setframerate(8000)
        h.writeframes(b"".join(struct.pack(
            "<h", int(8000 * math.sin(i * freq / 8000)))
            for i in range(8000 * 3)))
    return path


def with_work(service, data, freq=440, title="Aula"):
    return service.add_audio(tone(Path(data) / f"t{freq}.wav", freq),
                             title=title, author="Autora",
                             license_text="CC0", language="pt-BR")


class ChosenName(unittest.TestCase):
    def test_choose_persist_sign_same_key_network_stays_off(self):
        with tempfile.TemporaryDirectory() as data:
            a = svc(data); a.ensure_identity()
            key = a.public_key
            self.assertEqual(a.curator_name(),
                             "Prateleira VOX " + key[:8])
            self.assertEqual(a.set_shelf_name("  Aulas   de história "),
                             "Aulas de história")
            self.assertFalse(a.config["enabled"])  # never switches on
            self.assertIsNone(a._server)
            cat = a.my_catalog()
            self.assertEqual(cat.curator_name, "Aulas de história")
            self.assertEqual(cat.public_key, key)
            # Independent oracle: the signing primitive itself, over
            # the canonical payload -- not the catalog grading itself.
            self.assertTrue(verify(key, canonical_json(cat.payload_dict()),
                                   cat.signature))
            self.assertNotIn("name", " ".join(a.my_announcement()))
            self.assertEqual(set(a.my_announcement()),
                             {"format", "public_key", "addresses", "relay",
                              "works", "created_at", "expires_at",
                              "signature"})
            again = svc(data)
            self.assertEqual(again.curator_name(), "Aulas de história")
            self.assertEqual(again.status()["shelf_name"],
                             "Aulas de história")
            self.assertFalse(again.config["enabled"])

    def test_rename_is_served_at_once_and_empty_returns_default(self):
        with tempfile.TemporaryDirectory() as data:
            a = svc(data); a.ensure_identity()
            self.assertIn("Prateleira VOX", a.my_catalog().curator_name)
            a.set_shelf_name("Primeiro nome")
            # The 60-second catalog cache must not serve the old name.
            self.assertEqual(a.my_catalog().curator_name, "Primeiro nome")
            a.set_shelf_name("Segundo nome")
            self.assertEqual(a.my_catalog().curator_name, "Segundo nome")
            self.assertEqual(a.set_shelf_name("   "), "")
            self.assertEqual(a.curator_name(),
                             "Prateleira VOX " + a.public_key[:8])
            self.assertEqual(svc(data).status()["shelf_name"], "")

    def test_refusals_change_nothing(self):
        with tempfile.TemporaryDirectory() as data:
            a = svc(data); a.ensure_identity()
            a.set_shelf_name("Nome bom")
            bad = ["x" * 65, "Evil\x1b[31m", "Nome\u202egiro",
                   "Nome\u200binvisível", "Nome\x00", 123, None, ["x"],
                   "Prateleira VOX deadbeef", "prateleira vox DEADBEEF",
                   "VOX shelf deadbeef", "Prateleira VOX local",
                   "Curador abcd1234ef56…", "Curator abcd1234ef56…"]
            for name in bad:
                with self.subTest(name=repr(name)[:40]):
                    with self.assertRaises(NetworkError):
                        a.set_shelf_name(name)
                    self.assertEqual(a.curator_name(), "Nome bom")
            self.assertEqual(svc(data).curator_name(), "Nome bom")
            # Near the shapes, but a person's own words: legal.
            for name in ["Prateleira VOX da Maria", "Prateleira Livre",
                         "A <3 música", "x" * 64]:
                self.assertEqual(a.set_shelf_name(name), name)

    def test_normalization_and_corrupt_config(self):
        with tempfile.TemporaryDirectory() as data:
            a = svc(data)
            self.assertEqual(a.set_shelf_name("Cafe\u0301\t com  som"),
                             "Café com som")
            config = Path(data) / "network/config.json"
            raw = json.loads(config.read_text())
            raw["shelf_name"] = "Mau\u202e" + "x" * 200
            config.write_text(json.dumps(raw))
            again = svc(data)  # starts; the mangled name is never signed
            self.assertEqual(again.config["shelf_name"], "")
            self.assertTrue(again.curator_name().startswith("Prateleira VOX"))

    def test_peer_sees_rename_and_clear_through_real_ingest(self):
        with tempfile.TemporaryDirectory() as da, \
                tempfile.TemporaryDirectory() as db:
            a, b = svc(da), svc(db)
            with_work(a, da)
            a.set_shelf_name("Aulas de história")
            b.ingest_catalog(a.my_catalog().to_dict(), source="test")
            self.assertEqual([w["curator_name"] for w in b.network_works()],
                             ["Aulas de história"])
            a.set_shelf_name("História viva")
            b.ingest_catalog(a.my_catalog().to_dict(), source="test")
            self.assertEqual([w["curator_name"] for w in b.network_works()],
                             ["História viva"])
            a.set_shelf_name("")
            b.ingest_catalog(a.my_catalog().to_dict(), source="test")
            self.assertEqual([w["curator_name"] for w in b.network_works()],
                             ["Prateleira VOX " + a.public_key[:8]])

    def test_same_words_two_keys_trust_stays_by_key(self):
        with tempfile.TemporaryDirectory() as d1, \
                tempfile.TemporaryDirectory() as d2, \
                tempfile.TemporaryDirectory() as db:
            one, two, b = svc(d1), svc(d2), svc(db)
            with_work(one, d1, 440, "Aula um")
            with_work(two, d2, 660, "Aula dois")
            one.set_shelf_name("Aulas de história")
            two.set_shelf_name("Aulas de história")
            for s in (one, two):
                b.ingest_catalog(s.my_catalog().to_dict(), source="test")
            curators = b.status()["curators"]
            self.assertEqual(len(curators), 2)
            self.assertEqual({c["public_key"] for c in curators},
                             {one.public_key, two.public_key})
            b.set_curator_trust(one.public_key, "seguir")
            trust = {c["public_key"]: c["trust"]
                     for c in b.status()["curators"]}
            self.assertEqual(trust[one.public_key], "followed")
            self.assertNotEqual(trust[two.public_key], "followed")

    def test_endpoint_loopback_gates_and_words(self):
        from cypheraudio.winlauncher import make_player_server
        with tempfile.TemporaryDirectory() as data, \
                tempfile.TemporaryDirectory() as root:
            Path(root, "index.html").write_text("CypherAudio VOX")
            service = svc(data)
            server = make_player_server(Path(root), "127.0.0.1", 0,
                                        network_service=service)
            threading.Thread(target=server.serve_forever,
                             daemon=True).start()
            base = f"http://127.0.0.1:{server.server_address[1]}"

            def post(payload, header=True):
                req = urllib.request.Request(
                    base + "/api/rede/nome-prateleira", method="POST",
                    data=json.dumps(payload).encode(),
                    headers={"Content-Type": "application/json",
                             **({"X-VOX": "1"} if header else {})})
                return json.loads(urllib.request.urlopen(req, timeout=5).read())
            try:
                with self.assertRaises(urllib.error.HTTPError) as c:
                    post({"nome": "Sem cabeçalho"}, header=False)
                self.assertEqual(c.exception.code, 403)
                service.set_shelf_name("Nome bom")
                with self.assertRaises(urllib.error.HTTPError) as c:
                    post({})  # missing is a refusal, never a clearing
                self.assertEqual(c.exception.code, 400)
                self.assertEqual(service.curator_name(), "Nome bom")
                out = post({"nome": "  Aulas  vivas "})
                self.assertEqual(out["shelf_name"], "Aulas vivas")
                self.assertEqual(out["status"]["curator_name"], "Aulas vivas")
                self.assertFalse(out["status"]["enabled"])
                with self.assertRaises(urllib.error.HTTPError) as c:
                    post({"nome": "x" * 65})
                self.assertEqual(c.exception.code, 400)
                self.assertIn("64", c.exception.read().decode())
                self.assertEqual(post({"nome": ""})["shelf_name"], "")
            finally:
                server.shutdown(); server.server_close()


def fn(name):
    m = re.search(r"function %s\([^)]*\) \{.*?\n\}" % name, APP, re.S)
    assert m, name
    return m.group(0)


@unittest.skipUnless(shutil.which("node"), "node not available")
class Interface(unittest.TestCase):
    def test_form_cards_and_honest_words(self):
        for token in ('id="redeShelfBox"', 'id="redeShelfNameInput"',
                      'id="redeShelfBtn"', 'id="redeShelfMsg"',
                      'data-i18n="redeShelfNote"'):
            self.assertIn(token, PAGE)
        # No maxlength since cycle 33: it counts UTF-16 units (32
        # emoji filled a 64-character name, typing cut in silence);
        # the backend counts characters and refuses in plain words
        # (test_ui_cycle33_phone_and_lows proves both).
        tag = re.search(r'<input[^>]*id="redeShelfNameInput"[^>]*>',
                        PAGE).group(0)
        self.assertNotIn("maxlength", tag)
        strings = re.search(
            r'const SITE_URL = "[^"]+";\nconst STR = \{.*?\n\};',
            APP, re.S).group(0)
        strings += ("\n" + re.search(
            r"const NET_STR = \{.*?\n\};", APP, re.S).group(0)
            + "\nfor (const l of Object.keys(NET_STR))"
            " Object.assign(STR[l], NET_STR[l]);")  # cycle 84: rede* words live in net.js (NET_STR), merged in load order
        stubs = """
let lang="pt", netPlay=null, netStatus={downloads:{}}, netQuery="",
    netShelfNameDirty=false;
const must=(c,m)=>{if(!c){console.error(m);process.exit(1);}};
class El{constructor(){this._h="";this.hidden=false;this.textContent="";
  this.value="";this.placeholder="";this.a={};}
 set innerHTML(v){this._h=v;} get innerHTML(){return this._h;}
 setAttribute(k,v){this.a[k]=v;}}
const els={}; const $=(id)=>(els[id] ||= new El());
const document={createElement:()=>new El()};
const netListenWaiting=new Set(); const netCardMsgHtml=()=>"";
"""
        code = stubs + strings + "\n".join(fn(n) for n in (
            "esc", "named", "setText", "fmt", "initials", "licenseWord", "curatorName",
            "fmtBytes", "chaptersOf", "playableOf", "fold", "sharedCuratorKeys",
            "renderShelfNameForm", "chapterRanges", "partialHeldOf", "saneWhen", "firstSeenWhen", "arrivedWords",
                            "downloadIntentOf", "intentTryWhen", "intentLineOf", "netWorkCard")) + r"""
/* The warning, in both languages: peers see it, it proves nothing,
   the key identifies, empty returns to the automatic name. */
must(/outras pessoas o veem/.test(STR.pt.redeShelfNote)
  && /não prova quem você é/.test(STR.pt.redeShelfNote)
  && /chave/.test(STR.pt.redeShelfNote)
  && /vazio/.test(STR.pt.redeShelfNote), "pt note");
must(/other people see it/.test(STR.en.redeShelfNote)
  && /proves nothing/.test(STR.en.redeShelfNote)
  && /key is what identifies/.test(STR.en.redeShelfNote)
  && /empty/.test(STR.en.redeShelfNote), "en note");
must(!/sem dado pessoal\./i.test(STR.pt.redeExplain)
  && /nome opcional/.test(STR.pt.redeExplain), "explain stays true");
/* Form: filled from status, poll never erases typing, generated
   placeholder in the page language, old app hides it. */
renderShelfNameForm({shelf_name:"Aulas vivas",public_key:"abcd1234"+"e".repeat(56)});
must($("redeShelfNameInput").value==="Aulas vivas", "filled");
must($("redeShelfNameInput").placeholder==="Prateleira VOX abcd1234", "placeholder pt");
netShelfNameDirty=true; $("redeShelfNameInput").value="digitando…";
renderShelfNameForm({shelf_name:"Aulas vivas",public_key:"abcd1234"+"e".repeat(56)});
must($("redeShelfNameInput").value==="digitando…", "poll keeps typing");
lang="en"; netShelfNameDirty=false;
renderShelfNameForm({shelf_name:"",public_key:"abcd1234"+"e".repeat(56)});
must($("redeShelfNameInput").placeholder==="VOX shelf abcd1234", "placeholder en");
renderShelfNameForm({public_key:"abcd1234"+"e".repeat(56)});
must($("redeShelfBox").hidden===true, "old app: no unsavable form");
lang="pt";
/* Shared words: both keys named by key on cards; a unique name and
   accent/case twins handled; hostile markup is words, never HTML. */
const k1="11111111"+"a".repeat(56), k2="22222222"+"b".repeat(56),
      k3="33333333"+"c".repeat(56);
netStatus.sharedCuratorKeys=sharedCuratorKeys([
  {public_key:k1,name:"Aulas de História"},
  {public_key:k2,name:"aulas de historia"},
  {public_key:k3,name:"<script>alert(1)</script>"}]);
must(netStatus.sharedCuratorKeys.has(k1)&&netStatus.sharedCuratorKeys.has(k2)
  &&!netStatus.sharedCuratorKeys.has(k3), "shared by folded words");
const base={work_id:"a".repeat(64),title:"Aula",author:"Autora",
  license:"CC0",total_size_bytes:2048,trust:"new",local:false,
  chapter_count:1,transcript_chapters:[],playable_chapters:[]};
let html=netWorkCard({...base,curator:k1,curator_name:"Aulas de História"},STR.pt).innerHTML;
must(html.includes("Curadoria de Aulas de História · chave 11111111"),
     "shared card says the key: "+html);
html=netWorkCard({...base,curator:k3,
  curator_name:"<script>alert(1)</script>"},STR.pt).innerHTML;
must(!html.includes("<script>")&&html.includes("&lt;script&gt;"),
     "a name is never markup: "+html);
must(html.includes("chave 33333333"), "cycle 32: every card says its key");
/* A peer's 256-character name is bounded by the format and shown
   whole, wrapped by CSS -- never cut into a different name. */
/* Prototype words are names too, never a crashed render. */
const proto=sharedCuratorKeys([{public_key:k1,name:"__proto__"},
  {public_key:k2,name:"__proto__"},{public_key:k3,name:"constructor"}]);
must(proto.has(k1)&&proto.has(k2)&&!proto.has(k3), "__proto__ is a name");
const giant="n".repeat(256);
html=netWorkCard({...base,curator:k3,curator_name:giant},STR.pt).innerHTML;
must(html.includes(giant), "giant peer name whole");
"""
        # Cycle 74: temp file instead of ``node -e`` (argument
        # limit; see test_ui_cycle19_lows.run).
        import tempfile
        with tempfile.NamedTemporaryFile(
                "w", suffix=".js", delete=False, encoding="utf-8") as fh:
            fh.write(code)
            code_path = fh.name
        p = subprocess.run(["node", code_path], capture_output=True,
                           text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        # The curator row always carries the key fragment (where
        # follow/block is decided), and the save sends the raw field
        # to the gated endpoint and shows what the backend kept.
        self.assertIn("redeCuratorKey(String(c.public_key).slice(0, 8))", APP)
        self.assertIn('netApi("/api/rede/nome-prateleira", { nome: input.value })', APP)
        self.assertIn('input.value = data.shelf_name || "";', APP)


if __name__ == "__main__":
    unittest.main()
