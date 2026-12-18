"""The person's memory is the app's, not the browser origin's.

Cycle 51's hidden clients (H1): every listening place lived in
``localStorage``, which is per origin, and the launcher tries
8766-8775 and then an ephemeral port -- one busy port a week later
and Continue listening was empty, with no word explaining it.
Reproduced before fixing in a real Chromium, same profile: the
first port read the place back, the second read ``null``, the first
read it again. H3 rode along where it touches the same code: a
Continue row whose saved chapter is not on this device played the
first chapter here and the first pause overwrote chapter 12.

Now the places live in the app's data directory, behind the same
loopback gate as every mutation (the read too), merged from the
browser copy on open -- newest per work, a tombstone at or after a
place beats it, a tie keeps the app's, so migration is idempotent
and a stale origin cannot resurrect a deletion. Listening sends
the changed place only, at most one write per ten seconds, flushed
on pause, switching, hiding and closing. The public site, a file
copy and a silent backend keep browser storage whole. Nothing
about listening is in the status or any sync.

The Node harness runs the real ``site/app.js`` against a stub DOM
(emulation, labelled) but the memory route is this real backend on
two real ports; only the network status is a stub, because no live
network exists. Synthetic places, no Windows, no live volunteers.
"""
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from cypheraudio import network as net
from tests.test_network import make_service

ROOT = Path(__file__).resolve().parent.parent
NODE = unittest.skipUnless(shutil.which("node"), "node not available")
NOW = int(time.time() * 1000)
WORK = "a" * 64


def place(pos=120, at=None, **extra):
    return {"pos": pos, "dur": 600, "at": NOW - 1000 if at is None else at,
            **extra}


def net_place(chapter=11, pos=300, at=None):
    return place(pos, at, chapter=chapter, chapters=40,
                 title="Livro Longo", author="Autora")


class Servers:
    """One real service, two real player ports, as a busy week makes."""

    def __enter__(self):
        from cypheraudio.winlauncher import make_player_server
        self.data = tempfile.TemporaryDirectory()
        self.root = tempfile.TemporaryDirectory()
        Path(self.root.name, "index.html").write_text("CypherAudio VOX")
        self.service = make_service(self.data.name)
        self.servers = []
        for _ in range(2):
            server = make_player_server(
                Path(self.root.name), "127.0.0.1", 0,
                network_service=self.service)
            threading.Thread(target=server.serve_forever,
                             daemon=True).start()
            self.servers.append(server)
        self.bases = [f"http://127.0.0.1:{s.server_address[1]}"
                      for s in self.servers]
        return self

    def __exit__(self, *args):
        for server in self.servers:
            server.shutdown()
            server.server_close()
        self.data.cleanup()
        self.root.cleanup()


def ask(base, payload=None, header=True, host=None, raw=None):
    req = urllib.request.Request(
        base + "/api/rede/memoria",
        method="POST" if payload is not None or raw is not None else "GET",
        data=raw if raw is not None else
        (json.dumps(payload).encode() if payload is not None else None),
        headers={"Content-Type": "application/json",
                 **({"X-VOX": "1"} if header else {}),
                 **({"Host": host} if host else {})})
    with urllib.request.urlopen(req, timeout=5) as answer:
        return answer.status, answer.headers, json.loads(answer.read())


class TheGateAndTheFile(unittest.TestCase):
    def test_a_strange_site_can_neither_read_nor_write(self):
        with Servers() as live:
            ask(live.bases[0], {"set": {"segredo": place()}})
            for call in (lambda: ask(live.bases[0], header=False),
                         lambda: ask(live.bases[0], {"set": {}},
                                     header=False),
                         lambda: ask(live.bases[0], host="example.com"),
                         lambda: ask(live.bases[0], {"set": {}},
                                     host="example.com")):
                with self.assertRaises(urllib.error.HTTPError) as caught:
                    call()
                self.assertEqual(caught.exception.code, 403)
                self.assertNotIn("segredo",
                                 caught.exception.read().decode())
            _, headers, memory = ask(live.bases[1])
            self.assertEqual(memory["places"]["segredo"]["pos"], 120,
                             "the other port, the same memory")
            self.assertIsNone(headers.get("Access-Control-Allow-Origin"))
            self.assertEqual(headers.get("Cache-Control"), "no-store")

    def test_offline_persisted_and_never_in_the_status(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            self.assertFalse(service.config["enabled"])
            service.update_listener_memory(
                {"set": {"net:" + WORK: net_place()}})
            fresh = make_service(data)  # closing and opening again
            self.assertEqual(
                fresh.listener_memory()["places"]["net:" + WORK]["chapter"],
                11)
            shown = json.dumps(fresh.status(), ensure_ascii=False)
            self.assertNotIn("Livro Longo", shown,
                             "listening never rides the status")
            self.assertNotIn("listener", shown)
            for name in ("state.json", "config.json", "catalogs.json"):
                path = Path(data, "network", name)
                if path.exists():
                    self.assertNotIn("Livro Longo", path.read_text())

    def test_newest_wins_a_tie_keeps_the_app_and_again_is_free(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            service.update_listener_memory({"merge": {"places": {
                "obra": place(100, NOW - 5000),
                "outra": place(100, NOW - 5000)}}})
            out = service.update_listener_memory({"merge": {"places": {
                "obra": place(200, NOW - 1000),       # newer: wins
                "outra": place(200, NOW - 5000),      # tie: the app's
                "velha": place(50, NOW - 9000)}}})    # only here: kept
            self.assertEqual(out["places"]["obra"]["pos"], 200)
            self.assertEqual(out["places"]["outra"]["pos"], 100)
            self.assertEqual(out["places"]["velha"]["pos"], 50)
            path = Path(data, "listener-memory.json")
            os.utime(path, (1_700_000_000, 1_700_000_000))
            same = service.update_listener_memory(
                {"merge": {"places": out["places"], "gone": out["gone"]}})
            self.assertEqual(same, out, "idempotent")
            self.assertEqual(path.stat().st_mtime, 1_700_000_000,
                             "and no disk written for nothing")
            # A tombstone at the place's own stamp beats it; a place
            # heard after the deletion is a new place, not a ghost.
            out = service.update_listener_memory({"merge": {
                "gone": {"obra": NOW - 1000}}})
            self.assertNotIn("obra", out["places"])
            out = service.update_listener_memory({"merge": {"places": {
                "obra": place(300, NOW)}}})
            self.assertEqual(out["places"]["obra"]["pos"], 300)
            self.assertNotIn("obra", out["gone"])

    def test_current_listening_applies_and_junk_shapes_refuse(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            service.update_listener_memory({"set": {"a": place(10)}})
            out = service.update_listener_memory(
                {"set": {"b": place(20)}, "delete": {"a": NOW}})
            self.assertEqual(list(out["places"]), ["b"])
            self.assertEqual(out["gone"], {"a": NOW})
            for junk in ({}, {"merge": []}, [], "x", None):
                with self.assertRaises(net.NetworkError):
                    service.update_listener_memory(junk)
            self.assertEqual(list(service.listener_memory()["places"]),
                             ["b"], "a refusal changed nothing")


class HostileMemory(unittest.TestCase):
    def test_every_field_is_cleaned_and_the_caps_hold(self):
        hostile = {
            "__proto__": place(), "constructor": place(),
            "": place(), "x" * 201: place(), "com\x00trole": place(),
            "futuro": place(at=NOW + 3 * 86400000),
            "bool": place(pos=True), "nan": place(pos=float("nan")),
            "infinito": place(pos=float("inf")),
            "negativo": place(pos=-1), "dia-e-meio": place(pos=90000),
            "trivial": place(pos=2), "texto": {"pos": "120", "dur": 600,
                                               "at": NOW},
            "net:curto": net_place(),
            "net:" + "b" * 64: net_place(chapter=40),   # past the end
            "net:" + "c" * 64: {**net_place(), "chapter": True},
            "boa": {**place(120), "lixo": "x" * 5000, "pos2": 1},
            "net:" + WORK: {**net_place(), "title": "T" * 900,
                            "author": 42, "segredo": "nunca"},
        }
        clean = net._clean_listener_places(hostile)
        self.assertEqual(sorted(clean), ["boa", "net:" + WORK])
        self.assertEqual(clean["boa"], place(120), "extra fields dropped")
        self.assertEqual(len(clean["net:" + WORK]["title"]), 300)
        self.assertEqual(clean["net:" + WORK]["author"], "")
        self.assertNotIn("segredo", clean["net:" + WORK])
        many = {f"obra{i}": place(60, NOW - i) for i in range(500)}
        self.assertEqual(len(net._clean_listener_places(many)), 100)
        gone = {f"obra{i}": NOW - i for i in range(500)}
        self.assertEqual(len(net._clean_listener_gone(gone)), 200)
        self.assertEqual(net._clean_listener_gone(
            {"__proto__": NOW, "a": "ontem", "b": NOW + 9 * 86400000}), {})

    def test_a_hundred_thousand_entries_cost_a_moment(self):
        for count in (10_000, 100_000):
            hostile = {f"lixo{i}": place(60, NOW - i)
                       for i in range(count)}
            start = time.perf_counter()
            clean = net._clean_listener_places(hostile)
            elapsed = time.perf_counter() - start
            print(f"listener clean {count}: {elapsed * 1000:.2f} ms")
            self.assertLessEqual(len(clean), 100)
            self.assertLess(elapsed, 1.0, "bounded look, never a freeze")

    def test_giant_and_deep_bodies_and_files_are_plain_refusals(self):
        with Servers() as live:
            for raw in (b'{"set": {"a": ' + b"[" * 60000 + b"]" * 60000
                        + b"}}",
                        json.dumps({"set": {"a": place()},
                                    "enchimento": "x" * 600_000}).encode()):
                with self.assertRaises(urllib.error.HTTPError) as caught:
                    ask(live.bases[0], raw=raw)
                self.assertEqual(caught.exception.code, 400)
            self.assertEqual(ask(live.bases[0])[2]["places"], {})
        for content in ("[" * 60000 + "]" * 60000,
                        json.dumps({"places": {"a": place()},
                                    "x": "y" * 600_000}),
                        "{quebrado"):
            with tempfile.TemporaryDirectory() as data:
                Path(data, "listener-memory.json").write_text(content)
                service = make_service(data)  # opens, whatever it was
                self.assertEqual(service.listener_memory()["places"], {})
                self.assertTrue(
                    list(Path(data).glob("listener-memory.json*.corrompido")),
                    "quarantined, never deleted")


@NODE
class ThePersonOnTwoPorts(unittest.TestCase):
    def scenario(self, name, bases=("", "")):
        p = subprocess.run(
            ["node", "tests/ui_memory_harness.mjs", name, *bases],
            capture_output=True, text=True, timeout=120, cwd=ROOT)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("PASS " + name, p.stdout)
        return p.stdout.strip()

    def test_migration_the_other_port_and_no_resurrection(self):
        with Servers() as live:
            print(self.scenario("ports", live.bases))

    def test_a_pause_sends_the_changed_place_only(self):
        with Servers() as live:
            print(self.scenario("listening", live.bases))

    def test_the_site_and_a_silent_backend_keep_browser_storage(self):
        print(self.scenario("static_and_silent"))

    def test_a_saved_chapter_not_here_is_named_and_held(self):
        with Servers() as live:
            print(self.scenario("held", live.bases))


if __name__ == "__main__":
    unittest.main()
