"""Skeptical backend review of the listener memory (cycle 52).

Every hole here was reproduced against 78ab64e before fixing:

* A 4,000-digit ``pos`` in the file made ``math.isfinite`` raise
  ``OverflowError`` at startup, unquarantined -- the launcher
  catches that and the whole network service silently never starts,
  every launch, for one corrupt listening place.
* A lone surrogate in a key loaded fine, then every answer and
  every save died encoding it; titles kept controls and bidi
  overrides the catalog itself would refuse.
* ``{"set": "junk"}``, ``merge`` beside ``set``, ``{"delete": 42}``
  all answered 200 with the place silently dropped -- the
  interface rightly believed it saved.
* A retried flush from a tab left behind overwrote a newer place
  and resurrected a deletion, because set/delete applied as sent.
* Two launches sharing the data directory (single-instance is an
  aid, never a gate): the second whole-file write erased the
  first one's places.
* The file was group/world-readable where the umask allowed, a
  disk refusal leaked its local path, and the API's own Host parse
  made its IPv6 spellings dead letters.

Also proved, not assumed: listening rides no status, directory,
catalog, announcement or bundle; methods and preflight get no
CORS word; simultaneous writes lose nothing; speed at the caps.
Known bound, unchanged: 200 tombstones, so after 200 newer
deletions a stale origin can resurrect the oldest (raising the
cap risks a worst-case file past its own read cap, quarantined).
"""
import json
import os
import socket
import stat
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from cypheraudio import network as net
from tests.test_cycle52_listener_memory import Servers, ask
from tests.test_network import make_service, write_tone

NOW = int(time.time() * 1000)
SECRET = "TituloQueNinguemPodeVer"


def place(pos=120, at=None, **extra):
    return {"pos": pos, "dur": 600,
            "at": NOW - 1000 if at is None else at, **extra}


def net_place(at=None, **extra):
    return place(300, at, **{"chapter": 11, "chapters": 40,
                             "title": SECRET, "author": "Autora",
                             **extra})


class HostileFileNeverStopsTheApp(unittest.TestCase):
    def test_a_4000_digit_number_is_one_dropped_place(self):
        with tempfile.TemporaryDirectory() as data:
            Path(data, "listener-memory.json").write_text(
                '{"places": {"enorme": {"pos": 1' + "0" * 4000 +
                f', "dur": 600, "at": {NOW}}}, "boa": '
                + json.dumps(place()) + "}}")
            service = make_service(data)  # used to raise OverflowError
            self.assertEqual(list(service.listener_memory()["places"]),
                             ["boa"], "the healthy place stays")
        self.assertEqual(net._clean_listener_places(
            {"a": place(pos=10 ** 4000), "b": place(pos=float("nan")),
             "c": place(pos=float("inf"))}), {})

    def test_a_surrogate_cannot_poison_and_titles_obey_display(self):
        with tempfile.TemporaryDirectory() as data:
            Path(data, "listener-memory.json").write_text(
                '{"places": {"a\\ud800": ' + json.dumps(place())
                + ', "boa": ' + json.dumps(place()) + "}}")
            service = make_service(data)
            self.assertEqual(list(service.listener_memory()["places"]),
                             ["boa"])
            out = service.update_listener_memory(
                {"set": {"nova": place(200)}})  # used to raise
            json.dumps(out, ensure_ascii=False).encode("utf-8")
            self.assertIn("nova", out["places"])
        clean = net._clean_listener_places({"net:" + "a" * 64: net_place(
            title="X\u202egnp.exe\x00\nY", author="\ud800z")})
        only = list(clean.values())[0]
        self.assertEqual((only["title"], only["author"]), ("", ""))
        clean = net._clean_listener_places(
            {"net:" + "a" * 64: net_place(title="Dom Casmurro")})
        self.assertEqual(list(clean.values())[0]["title"], "Dom Casmurro")

    def test_corruption_mid_session_keeps_memory_and_heals(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            service.update_listener_memory({"set": {"a": place()}})
            Path(data, "listener-memory.json").write_text("{truncado")
            self.assertIn("a", service.listener_memory()["places"])
            service.update_listener_memory({"set": {"b": place(200)}})
            self.assertEqual(
                sorted(make_service(data).listener_memory()["places"]),
                ["a", "b"])


class ShapesAndStaleWords(unittest.TestCase):
    def test_a_dropped_place_is_a_refusal_never_a_200(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            for junk in ({"set": "junk"}, {"set": []}, {"delete": 42},
                         {"merge": {"places": "x"}},
                         {"merge": {"gone": []}},
                         {"merge": {"places": {"m": place()}},
                          "set": {"perdida": place(300)}},
                         {"merge": {}, "delete": {"a": NOW}}):
                with self.assertRaises(net.NetworkError, msg=str(junk)):
                    service.update_listener_memory(junk)
            self.assertEqual(service.listener_memory()["places"], {})

    def test_a_stale_retry_loses_but_a_future_stamp_never_freezes(self):
        with tempfile.TemporaryDirectory() as data:
            s = make_service(data)
            s.update_listener_memory({"set": {"a": place(500, NOW)}})
            out = s.update_listener_memory(
                {"set": {"a": place(10, NOW - 60000)}})
            self.assertEqual(out["places"]["a"]["pos"], 500,
                             "the tab left behind does not win")
            out = s.update_listener_memory(
                {"delete": {"a": NOW - 60000}})
            self.assertIn("a", out["places"], "nor its old deletion")
            s.update_listener_memory({"delete": {"a": NOW}})
            out = s.update_listener_memory(
                {"set": {"a": place(10, NOW - 60000)}})
            self.assertNotIn("a", out["places"], "no resurrection")
            # A clock a day ahead, then corrected: current listening
            # and the person's own tap still rule that work.
            s.update_listener_memory(
                {"set": {"b": place(500, NOW + 80000000)}})
            out = s.update_listener_memory({"set": {"b": place(60, NOW)}})
            self.assertEqual(out["places"]["b"]["pos"], 60)
            s.update_listener_memory(
                {"set": {"b": place(500, NOW + 80000000)}})
            out = s.update_listener_memory({"delete": {"b": NOW}})
            self.assertNotIn("b", out["places"])


class TwoLaunchesAndManyHands(unittest.TestCase):
    def test_the_second_launch_erases_nothing(self):
        with tempfile.TemporaryDirectory() as data:
            first, second = make_service(data), make_service(data)
            first.update_listener_memory({"set": {"da-a": place(111)}})
            second.update_listener_memory({"set": {"da-b": place(222)}})
            self.assertEqual(
                sorted(make_service(data).listener_memory()["places"]),
                ["da-a", "da-b"])
            self.assertIn("da-b", first.listener_memory()["places"],
                          "a read sees the other launch too")
            second.update_listener_memory({"delete": {"da-a": NOW}})
            out = first.update_listener_memory(
                {"set": {"da-c": place(333, NOW)}})
            self.assertNotIn("da-a", out["places"],
                             "and its deletion is not undone")

    def test_simultaneous_writes_lose_nothing(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            threads = [threading.Thread(
                target=service.update_listener_memory,
                args=({"set": {f"obra{i}": place(60 + i, NOW - i)}},))
                for i in range(24)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            self.assertEqual(len(service.listener_memory()["places"]), 24)
            self.assertEqual(
                len(make_service(data).listener_memory()["places"]), 24)

    def test_a_refusing_disk_says_words_not_a_path_and_keeps_memory(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            service.update_listener_memory({"set": {"a": place()}})
            with mock.patch.object(
                    net, "_atomic_write_json",
                    side_effect=OSError(28, "No space", "/segredo/x")):
                with self.assertRaises(net.NetworkError) as caught:
                    service.update_listener_memory(
                        {"set": {"b": place(200)}})
            self.assertNotIn("segredo", str(caught.exception))
            self.assertEqual(caught.exception.code, "memory_write_failed")
            self.assertEqual(list(service.listener_memory()["places"]),
                             ["a"], "nothing half-applied")

    @unittest.skipUnless(os.name == "posix", "ACLs rule on Windows")
    def test_the_file_is_this_persons_alone(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            service.update_listener_memory({"set": {"a": place()}})
            mode = stat.S_IMODE(
                Path(data, "listener-memory.json").stat().st_mode)
            self.assertEqual(mode, 0o600)


class ListeningNeverTravels(unittest.TestCase):
    def test_no_status_directory_catalog_announcement_or_bundle(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            service.set_enabled(True)
            try:
                work = service.add_audio(
                    write_tone(Path(data) / "tom.wav"), title="Obra",
                    author="Autora", license_text="CC0")
                service.update_listener_memory(
                    {"set": {"net:" + "e" * 64: net_place(),
                             "chave-secreta": place()},
                     "delete": {"apagada-secreta": NOW}})
                surfaces = {
                    "status": service.status(),
                    "directory": service.export_directory(),
                    "catalog": service.my_catalog().to_dict(),
                    "announcement": service.my_announcement(),
                }
                for name, surface in surfaces.items():
                    shown = json.dumps(surface, ensure_ascii=False,
                                       default=str)
                    for word in (SECRET, "chave-secreta",
                                 "apagada-secreta", "listener"):
                        self.assertNotIn(word, shown, f"{word} in {name}")
                tmp, _name, _missing = service.export_bundle(work)
                try:
                    with zipfile.ZipFile(tmp) as archive:
                        blob = b"".join(archive.read(n) for n in
                                        archive.namelist())
                        blob += " ".join(archive.namelist()).encode()
                    for word in (SECRET, "chave-secreta", "listener"):
                        self.assertNotIn(word.encode(), blob)
                finally:
                    tmp.unlink(missing_ok=True)
                for path in Path(data, "network").glob("*.json"):
                    self.assertNotIn(SECRET, path.read_text(
                        encoding="utf-8", errors="ignore"), path.name)
            finally:
                service.set_enabled(False)


def raw_ask(base, request):
    host, port = base.removeprefix("http://").split(":")
    with socket.create_connection((host, int(port)), timeout=5) as sock:
        sock.sendall(request)
        chunks = []
        while True:
            chunk = sock.recv(65536)
            if not chunk:
                break
            chunks.append(chunk)
    return b"".join(chunks)


class TheGateUnderAttack(unittest.TestCase):
    def test_methods_preflight_and_forged_hosts(self):
        with Servers() as live:
            base, port = live.bases[0], live.bases[0].rsplit(":", 1)[1]
            ask(base, {"set": {"segredo": place()}})
            for method in ("OPTIONS", "PUT", "DELETE", "PATCH"):
                answer = raw_ask(base, (
                    f"{method} /api/rede/memoria HTTP/1.1\r\n"
                    f"Host: 127.0.0.1:{port}\r\nX-VOX: 1\r\n"
                    "Origin: https://example.com\r\n"
                    "Access-Control-Request-Headers: x-vox\r\n"
                    "Content-Length: 0\r\nConnection: close\r\n\r\n"
                ).encode())
                # No such handler at all (501) or the API's 405:
                # either way no CORS word and no listening.
                self.assertRegex(answer.split(b"\r\n")[0],
                                 rb" (405|501) ", method)
                self.assertNotIn(b"Access-Control", answer, method)
                self.assertNotIn(b"segredo", answer, method)
            for host in (f"example.com:{port}", f"127.0.0.1.evil:{port}",
                         f"evil127.0.0.1:{port}", f"localhost.evil:{port}"):
                answer = raw_ask(base, (
                    "GET /api/rede/memoria HTTP/1.1\r\n"
                    f"Host: {host}\r\nX-VOX: 1\r\n"
                    "Connection: close\r\n\r\n").encode())
                self.assertIn(b" 403 ", answer.split(b"\r\n")[0], host)
                self.assertNotIn(b"segredo", answer, host)
            # The IPv6 spelling the player accepts, the API accepts.
            answer = raw_ask(base, (
                "GET /api/rede/memoria HTTP/1.1\r\n"
                f"Host: [::1]:{port}\r\nX-VOX: 1\r\n"
                "Connection: close\r\n\r\n").encode())
            self.assertIn(b" 200 ", answer.split(b"\r\n")[0])
            # Wrong header word, garbage and giant declared lengths:
            # plain refusals, nothing stored, server still answering.
            for headers, body in (
                    ("X-VOX: sim\r\n", b'{"set": {"x": {}}}'),
                    ("X-VOX: 1\r\nContent-Length: abc\r\n", b""),
                    ("X-VOX: 1\r\nContent-Length: 999999999\r\n", b"{}"),
                    ("X-VOX: 1\r\nContent-Length: -5\r\n", b""),
                    ("X-VOX: 1\r\nTransfer-Encoding: chunked\r\n",
                     b"2\r\n{}\r\n0\r\n\r\n")):
                length = "" if ("Content-Length" in headers
                                or "Transfer" in headers) else \
                    f"Content-Length: {len(body)}\r\n"
                answer = raw_ask(base, (
                    "POST /api/rede/memoria HTTP/1.1\r\n"
                    f"Host: 127.0.0.1:{port}\r\n{headers}{length}"
                    "Connection: close\r\n\r\n").encode() + body)
                self.assertRegex(answer.split(b"\r\n")[0],
                                 rb" (400|403) ", headers)
            self.assertEqual(list(ask(base)[2]["places"]), ["segredo"])


class SpeedAtTheCaps(unittest.TestCase):
    def test_get_post_and_hostile_cleaning_measured(self):
        with Servers() as live:
            base = live.bases[0]
            ask(base, {"merge": {
                "places": {f"net:{i:064x}": net_place(NOW - i)
                           for i in range(100)},
                "gone": {f"fora{i}": NOW - i for i in range(200)}}})
            for name, call in (
                    ("GET at caps", lambda: ask(base)),
                    ("POST one place at caps",
                     lambda: ask(base, {"set": {
                         "net:" + "f" * 64: net_place(NOW)}}))):
                times = []
                for _ in range(7):
                    start = time.perf_counter()
                    call()
                    times.append(time.perf_counter() - start)
                print(f"{name}: {sorted(times)[3] * 1000:.2f} ms median")
                self.assertLess(sorted(times)[3], 1.0)
        hostile = json.dumps({"set": {
            f"lixo{i}": place(60, NOW - i) for i in range(6000)}})
        self.assertLess(len(hostile), net.MAX_LISTENER_MEMORY_BYTES)
        start = time.perf_counter()
        clean = net._clean_listener_places(json.loads(hostile)["set"])
        elapsed = time.perf_counter() - start
        print(f"hostile {len(hostile)} bytes parse+clean: "
              f"{elapsed * 1000:.2f} ms")
        self.assertEqual(len(clean), 100)
        self.assertLess(elapsed, 1.0, "bounded look, no quadratic")


if __name__ == "__main__":
    unittest.main()
