"""Windowless Windows launcher: no black terminal, no silence.

The sister project (LIV) learned on a real Windows machine that a
console shortcut plus webbrowser.open can leave a black window as
the only visible result. These tests pin the fixed pattern for
VOX: pythonw bootstrap, browser opened only after the player
answers HTTP, os.startfile preferred, second click reuses the
running player, busy ports fall through, and every failure is a
Portuguese box plus a log entry.
"""

import json
import os
import threading
import urllib.request
from pathlib import Path

import pytest

from cypheraudio import winlauncher
from cypheraudio.winlauncher import main, probe_player

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture()
def env(tmp_path):
    data = tmp_path / "data"
    return {"CYPHERAUDIO_DATA": str(data),
            "CYPHERAUDIO_APP": str(ROOT)}, data


def test_happy_path_serves_shelf_and_opens_browser(env):
    environ, data = env
    opened = []
    rc = main(env=environ, opener=lambda url: opened.append(url),
              ports=(0,), serve_forever=False)
    assert rc == 0
    assert len(opened) == 1
    assert opened[0].startswith("http://127.0.0.1:")
    assert opened[0].endswith("/site/")
    state = json.loads((data / winlauncher.STATE_NAME).read_text())
    assert state["url"] == opened[0]


def test_second_click_reuses_running_player(env):
    environ, data = env
    server = winlauncher.make_player_server(ROOT, "127.0.0.1", 0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever,
                              daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{port}/site/"
        data.mkdir(parents=True)
        (data / winlauncher.STATE_NAME).write_text(
            json.dumps({"url": url, "port": port, "pid": 1}))
        opened = []
        rc = main(env=environ,
                  opener=lambda u: opened.append(u),
                  ports=(port,), serve_forever=False)
        assert rc == 0
        assert opened == [url]
    finally:
        server.shutdown()
        server.server_close()


def test_stale_state_file_is_not_trusted(env):
    environ, data = env
    data.mkdir(parents=True)
    (data / winlauncher.STATE_NAME).write_text(json.dumps(
        {"url": "http://127.0.0.1:9/site/", "port": 9, "pid": 1}))
    opened = []
    rc = main(env=environ, opener=lambda u: opened.append(u),
              ports=(0,), serve_forever=False)
    assert rc == 0
    assert opened and ":9/" not in opened[0]


def test_busy_port_falls_through(env):
    environ, _ = env
    blocker = winlauncher.make_player_server(ROOT, "127.0.0.1", 0)
    busy = blocker.server_address[1]
    try:
        opened = []
        rc = main(env=environ, opener=lambda u: opened.append(u),
                  ports=(busy, 0), serve_forever=False)
        assert rc == 0
        assert opened and f":{busy}/" not in opened[0]
    finally:
        blocker.server_close()


def test_crash_shows_portuguese_box_and_logs(env):
    environ, data = env
    shown = []

    def explode(host, port):
        raise RuntimeError("boom de teste")

    rc = main(env=environ, show=lambda t, x: shown.append((t, x)),
              server_factory=explode, ports=(0,),
              serve_forever=False)
    assert rc == 1
    assert shown and "não conseguiu iniciar" in shown[0][1]
    log = (data / winlauncher.ERROR_LOG_NAME).read_text(
        encoding="utf-8")
    assert "boom de teste" in log


def test_browser_failure_shows_address_in_portuguese(env):
    environ, _ = env
    shown = []
    rc = main(env=environ, opener=lambda url: False,
              show=lambda t, x: shown.append((t, x)),
              ports=(0,), serve_forever=False)
    assert rc == 0
    assert shown and "http://127.0.0.1:" in shown[0][1]
    assert "navegador" in shown[0][1]


def test_startfile_is_preferred_over_webbrowser(env, monkeypatch):
    environ, data = env
    calls = []
    monkeypatch.setattr(os, "startfile",
                        lambda url: calls.append(url),
                        raising=False)
    rc = main(env=environ,
              opener=lambda url: pytest.fail("webbrowser used"),
              ports=(0,), serve_forever=False)
    assert rc == 0
    assert len(calls) == 1


def test_audio_range_request_for_seek():
    server = winlauncher.make_player_server(ROOT, "127.0.0.1", 0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever,
                              daemon=True)
    thread.start()
    try:
        shelf = json.loads(
            (ROOT / "site" / "shelf.json").read_text())
        track = shelf[0]["file"]
        request = urllib.request.Request(
            f"http://127.0.0.1:{port}/site/{track}",
            headers={"Range": "bytes=100-199"})
        with urllib.request.urlopen(request, timeout=5) as resp:
            assert resp.status == 206
            assert len(resp.read()) == 100
            assert resp.headers["Content-Range"].startswith(
                "bytes 100-199/")
        assert probe_player(f"http://127.0.0.1:{port}/site/")
        assert not probe_player(f"http://127.0.0.1:{port}/nope/")
    finally:
        server.shutdown()
        server.server_close()


def test_shortcut_never_targets_console_launcher():
    nsi = (ROOT / "packaging" / "windows"
           / "cypheraudio.nsi").read_text(encoding="utf-8")
    assert "pythonw.exe" in nsi
    assert "vox_launcher.pyw" in nsi
    for line in nsi.splitlines():
        if "CreateShortcut" in line or "Exec " in line:
            assert ".cmd" not in line
            assert "VOX.cmd" not in line
