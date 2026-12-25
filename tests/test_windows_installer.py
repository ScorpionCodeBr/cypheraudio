"""Windows installer payload + site download pin.

The payload must carry the app, the offline player, a starter
shelf of full-public-domain/CC0 tracks verified against the
shelf.json pins, and the pinned Python embeddable — so one click
on the desktop icon plays music offline with no Python installed.
The site download section must print the exact sha256 of the
installer it serves.
"""

import hashlib
import json
import os
import re
from pathlib import Path

import pytest

from cypheraudio import winpackage

ROOT = Path(__file__).resolve().parent.parent


def _embed_env():
    """Local embed zip when the build machine has one cached."""
    env = dict(os.environ)
    if env.get(winpackage.EMBED_ZIP_ENV):
        return env
    for cache in (Path.home() / ".cache" / "cypheraudio",
                  Path.home() / ".cache" / "cypherlibrary"):
        candidate = cache / winpackage.EMBED_PYTHON_FILENAME
        if candidate.is_file():
            env[winpackage.EMBED_ZIP_ENV] = str(candidate)
            return env
    return None


@pytest.mark.skipif(_embed_env() is None,
                    reason="pinned embed zip not cached here")
def test_payload_layout_and_starter_shelf(tmp_path):
    report = winpackage.build_payload(ROOT, tmp_path,
                                      env=_embed_env())
    payload = report.payload
    for rel in ("vox_launcher.pyw", "VOX.cmd", "LICENSE",
                "README-FIRST.txt", "manifest.json",
                "app/cypheraudio/winlauncher.py",
                "app/cypheraudio/cli.py",
                "app/web/index.html",
                "app/site/index.html", "app/site/app.js",
                "app/site/net.js",
                "app/site/shelf.json",
                "python/pythonw.exe", "python/python.exe",
                "python/LICENSE.txt", "python/python312._pth"):
        assert (payload / rel).is_file(), rel
    pth = (payload / "python" / "python312._pth").read_text()
    assert "..\\app" in pth
    shelf = json.loads(
        (payload / "app" / "site" / "shelf.json").read_text())
    assert [t["id"] for t in shelf] == list(
        winpackage.STARTER_TRACK_IDS)
    for track in shelf:
        assert track["license"] in {"Public domain", "CC0"}
        data = (payload / "app" / "site" / track["file"]).read_bytes()
        assert len(data) == track["bytes"]
        assert hashlib.sha256(data).hexdigest() == track["sha256"]
    manifest = json.loads((payload / "manifest.json").read_text())
    assert manifest["version"] == report.version
    assert manifest["embed_python"]["sha256"] == \
        winpackage.EMBED_PYTHON_SHA256
    # No console-first path: the bootstrap is the shortcut target
    # and it must turn even import failure into a Portuguese box.
    bootstrap = (payload / "vox_launcher.pyw").read_text(
        encoding="utf-8")
    assert "não conseguiu iniciar" in bootstrap
    assert "vox-erro.log" in bootstrap


def test_embed_hash_is_pinned_and_refuses_other_bytes(tmp_path):
    fake = tmp_path / winpackage.EMBED_PYTHON_FILENAME
    fake.write_bytes(b"not the real embeddable zip")
    with pytest.raises(winpackage.WindowsPackageError):
        winpackage.fetch_embed_zip(
            {winpackage.EMBED_ZIP_ENV: str(fake)})


def test_installer_script_is_portuguese_per_user_no_admin():
    nsi = (ROOT / "packaging" / "windows"
           / "cypheraudio.nsi").read_text(encoding="utf-8")
    assert "RequestExecutionLevel user" in nsi
    assert "PortugueseBR" in nsi
    assert "VOX — Áudio.lnk" in nsi
    assert "Desinstalar" in nsi
    # Uninstall preserves the data folder: it is named in the
    # welcome text and never removed by the uninstall section.
    uninstall = nsi.split('Section "Uninstall"')[1]
    assert "CypherAudio\\" not in uninstall.replace(
        "$INSTDIR", "").replace("Software\\CypherAudio", "")
    assert "NÃO serão apagados" in nsi


def test_site_download_matches_installer_bytes():
    index = (ROOT / "site" / "index.html").read_text(
        encoding="utf-8")
    match = re.search(
        r'href="(download/CypherAudio-Setup-([\d.]+)\.exe)"', index)
    assert match, "site must link the Windows installer"
    installer = ROOT / "site" / match.group(1)
    assert installer.is_file()
    digest = hashlib.sha256(installer.read_bytes()).hexdigest()
    assert digest in index, "site must print the installer sha256"
    size_mb = installer.stat().st_size / 1_000_000
    assert f"{size_mb:.0f} MB" in index or \
        f"{size_mb:.1f}".replace(".", ",") in index
    assert "Baixar o VOX para Windows" in index
    assert "SmartScreen" in index
    # Zero external requests. The only absolute href/src values on
    # the page are the trust footer's four exact links (source,
    # manual PT/EN, MIT license): plain <a> a person may choose to
    # open before running an unsigned installer, never fetched.
    # Anything else absolute -- any other path included -- fails.
    assert set(re.findall(r'(?:href|src)="(https?://[^"]+)"', index)) == {
        "https://github.com/ScorpionCodeBr/cypheraudio",
        "https://github.com/ScorpionCodeBr/cypheraudio"
        "/blob/main/docs/manual.pt-BR.md",
        "https://github.com/ScorpionCodeBr/cypheraudio"
        "/blob/main/docs/manual.md",
        "https://github.com/ScorpionCodeBr/cypheraudio"
        "/blob/main/LICENSE",
    }
