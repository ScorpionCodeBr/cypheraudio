"""Windows lifecycle: VOX must actually be able to exit.

Closing the app window never stopped the process, the installer
closed nothing (locked .pyd, raw NSIS dialog, zombie after
uninstall), and the launcher reused any server whose page said
"CypherAudio" -- so an update reopened the OLD code in memory
until reboot. These tests pin the fixes: versioned identity,
recycle decision, guarded real shutdown, installer/uninstaller
closing only $INSTDIR processes, Portuguese 404 with a way back,
and a Range header that cannot drop the connection.
"""

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from cypheraudio import __version__, winlauncher

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture()
def served(tmp_path):
    root = tmp_path / "app"
    (root / "site").mkdir(parents=True)
    (root / "site" / "index.html").write_text(
        "<title>VOX</title>CypherAudio", encoding="utf-8")
    (root / "site" / "faixa.ogg").write_bytes(b"x" * 1000)
    server = winlauncher.make_player_server(root, "127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server, thread, f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def _request(url, **kwargs):
    try:
        with urllib.request.urlopen(
                urllib.request.Request(url, **kwargs), timeout=5) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")


def test_identity_names_app_and_version(served):
    _, _, base = served
    status, body = _request(base + winlauncher.IDENTITY_PATH)
    assert status == 200
    assert json.loads(body) == {"app": "CypherAudio",
                                "versao": __version__}
    assert winlauncher.probe_identity(base + "/site/") == __version__


def test_recycle_decision():
    assert winlauncher.recycle_decision(__version__) == "reaproveitar"
    assert winlauncher.recycle_decision("0.0.1") == "encerrar"
    # Old build without identity, or anything foreign: never reuse,
    # never command it.
    assert winlauncher.recycle_decision(None) == "ignorar"


def test_same_version_is_reused_old_version_is_recycled(
        served, tmp_path, monkeypatch):
    server, thread, base = served
    data = tmp_path / "data"
    data.mkdir()
    (data / winlauncher.STATE_NAME).write_text(
        json.dumps({"url": base + "/site/"}))
    assert winlauncher.find_running_player(
        data, ports=()) == base + "/site/"
    # Now the answering process proves a different version: it must
    # be asked to exit and never handed back as "the VOX".
    monkeypatch.setattr(winlauncher._PlayerHandler,
                        "vox_version", "0.0.1")
    assert winlauncher.find_running_player(data, ports=()) is None
    thread.join(timeout=5)
    assert not thread.is_alive()  # the old code really exited


def test_unprovable_server_is_left_alone_and_never_reused(tmp_path):
    calls = []
    data = tmp_path / "data"
    data.mkdir()
    (data / winlauncher.STATE_NAME).write_text(
        json.dumps({"url": "http://127.0.0.1:8766/site/"}))
    result = winlauncher.find_running_player(
        data, probe=lambda url, timeout=1: True, ports=(),
        identity=lambda url: None,
        shutdown=lambda url: calls.append(url) or True)
    assert result is None
    assert calls == []  # no command sent to an unproven process


def test_shutdown_is_guarded_and_real(served):
    _, thread, base = served
    url = base + winlauncher.SHUTDOWN_PATH
    # No custom header (a cross-site form/fetch): refused.
    assert _request(url, data=b"", method="POST")[0] == 403
    # GET never exits anything.
    assert _request(url, headers={"X-VOX": "1"})[0] == 405
    # Forged Host (DNS rebinding): refused even with the header.
    assert _request(url, data=b"", method="POST",
                    headers={"X-VOX": "1",
                             "Host": "evil.example"})[0] == 403
    assert thread.is_alive()
    status, body = _request(url, data=b"", method="POST",
                            headers={"X-VOX": "1"})
    assert status == 200 and "saindo" in body
    thread.join(timeout=5)
    assert not thread.is_alive()


def test_404_is_portuguese_with_a_way_back(served):
    _, _, base = served
    for path in ("/site/download/CypherAudio-Setup.exe", "/nada",
                 "/site/nao-existe.html"):
        status, body = _request(base + path)
        assert status == 404
        assert "Página não encontrada" in body
        assert 'href="/"' in body and "Voltar para o VOX" in body
        assert "File not found" not in body


def test_range_abuse_gets_clean_portuguese_error(served):
    _, _, base = served
    # 5000 digits used to raise inside int() and drop the connection.
    status, body = _request(
        base + "/site/faixa.ogg",
        headers={"Range": "bytes=" + "9" * 5000 + "-"})
    assert status == 400 and "Pedido inválido" in body
    status, body = _request(base + "/site/faixa.ogg",
                            headers={"Range": "bytes=999999-"})
    assert status == 416 and "Trecho fora do arquivo" in body
    # A real seek still works.
    status, body = _request(base + "/site/faixa.ogg",
                            headers={"Range": "bytes=100-199"})
    assert status == 206 and len(body) == 100


def test_installer_and_uninstaller_close_only_instdir_processes():
    nsi = (ROOT / "packaging" / "windows"
           / "cypheraudio.nsi").read_text(encoding="utf-8")
    for function in ("Function FecharVoxEmExecucao",
                     "Function un.FecharVoxEmExecucao"):
        assert function in nsi
    # Restricted to the install folder, path via environment (quotes
    # or wildcards in the user's folder cannot widen the target),
    # and never a generic kill by name/module.
    assert nsi.count("$$env:VOX_INSTDIR") == 2
    assert nsi.count("StartsWith") == 2
    assert "taskkill" not in nsi.lower()
    # Called before overwriting and before removing, with a plain
    # Portuguese retry as the only dialog.
    assert nsi.index("Call FecharVoxEmExecucao") < nsi.index('File /r')
    assert nsi.index("Call un.FecharVoxEmExecucao") < nsi.index(
        'RMDir /r "$INSTDIR"')
    assert "ainda está aberto e segurando os arquivos" in nsi
    assert "IDRETRY tentar" in nsi
