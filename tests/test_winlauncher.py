"""Windowless Windows launcher: no black terminal, no silence.

The sister project (LIV) learned on a real Windows machine that a
console shortcut plus webbrowser.open can leave a black window as
the only visible result. These tests pin the fixed pattern for
VOX: pythonw bootstrap, the player shown in its own app window
(Edge app mode, own profile in the data folder) only after it
answers HTTP, the default browser solely as the logged no-Edge
fallback (os.startfile preferred there), second click focusing
or reopening the window, busy ports falling through, and every
failure a Portuguese box plus a log entry.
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


def test_no_edge_falls_back_to_browser_and_logs_it(env):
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
    # The browser is only the no-Edge fallback, and it is logged.
    log = (data / winlauncher.LOG_NAME).read_text(encoding="utf-8")
    assert "não encontrado" in log and "reserva" in log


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


EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"


def test_edge_app_window_is_the_normal_path(env):
    environ, data = env
    commands = []
    rc = main(env=environ,
              opener=lambda url: pytest.fail("browser tab opened"),
              edge_finder=lambda: EDGE,
              process_runner=lambda cmd: commands.append(cmd),
              ports=(0,), serve_forever=False)
    assert rc == 0
    assert len(commands) == 1
    command = commands[0]
    assert command[0] == EDGE
    app_args = [a for a in command if a.startswith("--app=")]
    assert len(app_args) == 1
    assert app_args[0].startswith("--app=http://127.0.0.1:")
    assert app_args[0].endswith("/site/")
    profile = [a for a in command
               if a.startswith("--user-data-dir=")]
    assert profile == [
        f"--user-data-dir={data / winlauncher.APP_PROFILE_NAME}"]
    assert (data / winlauncher.APP_PROFILE_NAME).is_dir()
    log = (data / winlauncher.LOG_NAME).read_text(encoding="utf-8")
    assert "Janela própria do VOX aberta" in log


def test_edge_found_at_standard_windows_paths():
    environ = {
        "ProgramFiles(x86)": r"C:\Program Files (x86)",
        "ProgramFiles": r"C:\Program Files",
        "LOCALAPPDATA": r"C:\Users\alguem\AppData\Local",
    }
    candidates = winlauncher.edge_candidates(environ)
    assert candidates[0] == EDGE
    assert candidates[1].endswith(
        r"Microsoft\Edge\Application\msedge.exe")
    assert "AppData" in candidates[2]
    # Per-user install is found when the machine-wide ones are not.
    assert winlauncher.find_edge(
        environ, exists=lambda path: "AppData" in path) == \
        candidates[2]
    assert winlauncher.find_edge(
        environ, exists=lambda path: False) is None
    assert winlauncher.edge_candidates({}) == []


def test_edge_launch_failure_falls_back_and_logs(env):
    environ, data = env
    opened = []

    def explode(command):
        raise OSError("msedge recusou")

    rc = main(env=environ, opener=lambda u: opened.append(u),
              edge_finder=lambda: EDGE, process_runner=explode,
              ports=(0,), serve_forever=False)
    assert rc == 0
    assert len(opened) == 1  # default browser, as the reserve
    log = (data / winlauncher.LOG_NAME).read_text(encoding="utf-8")
    assert "não abriu" in log and "reserva" in log


def _running_player(env):
    environ, data = env
    server = winlauncher.make_player_server(ROOT, "127.0.0.1", 0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever,
                              daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{port}/site/"
    data.mkdir(parents=True, exist_ok=True)
    (data / winlauncher.STATE_NAME).write_text(
        json.dumps({"url": url, "port": port, "pid": 1}))
    return environ, data, server, url, port


def test_second_click_focuses_existing_app_window(env):
    environ, data, server, url, port = _running_player(env)
    try:
        focused = []
        rc = main(env=environ,
                  opener=lambda u: pytest.fail("browser opened"),
                  edge_finder=lambda: EDGE,
                  process_runner=lambda cmd: pytest.fail(
                      "relaunched instead of focusing"),
                  focuser=lambda title: focused.append(title)
                  or True,
                  ports=(port,), serve_forever=False)
        assert rc == 0
        assert focused == ["VOX — Áudio"]
    finally:
        server.shutdown()
        server.server_close()


def test_second_click_reopens_closed_app_window(env):
    environ, data, server, url, port = _running_player(env)
    try:
        commands = []
        rc = main(env=environ,
                  opener=lambda u: pytest.fail("browser opened"),
                  edge_finder=lambda: EDGE,
                  process_runner=lambda cmd: commands.append(cmd),
                  focuser=lambda title: False,
                  ports=(port,), serve_forever=False)
        assert rc == 0
        assert len(commands) == 1
        assert f"--app={url}" in commands[0]
    finally:
        server.shutdown()
        server.server_close()


def test_app_window_title_is_vox_audio():
    # Edge app mode titles the window from the page <title>.
    for page in ("site/index.html", "web/index.html"):
        text = (ROOT / page).read_text(encoding="utf-8")
        assert "<title>VOX — Áudio</title>" in text, page


def test_no_terminal_step_in_the_app_user_path():
    # First run for an app user: installer finish page, the
    # README-FIRST inside the payload, and both player pages.
    # None may instruct a terminal/command step; the starter
    # shelf is seeded by the payload (test_windows_installer)
    # and appears with no step from the user.
    from cypheraudio import winpackage

    surfaces = {
        "README-FIRST": winpackage._README_FIRST,
        "installer": (ROOT / "packaging" / "windows"
                      / "cypheraudio.nsi").read_text(
                          encoding="utf-8"),
    }
    for page in ("site/index.html", "site/app.js",
                 "web/index.html", "web/app.js"):
        surfaces[page] = (ROOT / page).read_text(encoding="utf-8")
    for name, text in surfaces.items():
        lowered = text.lower()
        for forbidden in ("python3 -m", "python -m",
                          "linha de comando", "command line",
                          "abra um terminal", "open a terminal",
                          "no terminal,", "digite o comando"):
            assert forbidden not in lowered, (name, forbidden)
    # The one allowed mention is the promise itself.
    assert "sem terminal" in surfaces["README-FIRST"]
    # Manuals lead with the no-terminal Windows path; the
    # terminal sections are labelled advanced/optional.
    manual_pt = (ROOT / "docs" / "manual.pt-BR.md").read_text(
        encoding="utf-8")
    assert manual_pt.index("sem terminal") < \
        manual_pt.index("Abra um terminal")
    assert "janela própria" in manual_pt
    manual_en = (ROOT / "docs" / "manual.md").read_text(
        encoding="utf-8")
    assert manual_en.index("no terminal") < \
        manual_en.index("Open a terminal")
