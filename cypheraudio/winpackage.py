"""Build the CypherAudio (VOX) Windows installer payload.

The payload is what the NSIS wizard (packaging/windows/
cypheraudio.nsi) installs per-user, with no administrator rights
and no Python prerequisite:

    app/cypheraudio/*.py   the app (CLI, node, windowless launcher)
    app/web/*              offline player (choose your own audio)
    app/site/*             shelf player + starter shelf (below)
    python/*               official Python embeddable, pinned
    vox_launcher.pyw       bootstrap the shortcut runs (pythonw)
    VOX.cmd                console diagnostic path, same logic
    LICENSE, README-FIRST.txt, manifest.json

The starter shelf is a named subset of the site's public-domain /
CC0 shelf, so the installed VOX plays music offline on first
click without shipping the whole 122 MB shelf inside the
installer. Every starter track is verified byte-for-byte against
the sha256 pin in site/shelf.json before it is copied; the full
shelf stays on the site. Only full public domain or CC0 ever
ships — the same rule as the site shelf.

The embeddable interpreter is pinned by version, URL and SHA-256
(fetched from python.org, cached outside the repo;
CYPHERAUDIO_PYTHON_EMBED_ZIP names a local copy, and the hash is
verified either way — other bytes are refused). Its
``python312._pth`` is rewritten to also put ``..\\app`` on
sys.path, so the package is importable however the interpreter
treats the script argument under ``._pth`` isolation; the PSF
license ships inside ``python\\LICENSE.txt``.

Honest limits: the installer is **unsigned** — Windows
SmartScreen may warn about an unrecognized app on first launch,
and signing is optional post-v1.0 polish, not a gate. The bundled
interpreter is amd64-only. There is no auto-update: a new version
is a new installer, installed over the top, data preserved.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

EMBED_PYTHON_VERSION = "3.12.10"
EMBED_PYTHON_FILENAME = f"python-{EMBED_PYTHON_VERSION}-embed-amd64.zip"
EMBED_PYTHON_URL = (
    f"https://www.python.org/ftp/python/{EMBED_PYTHON_VERSION}/"
    f"{EMBED_PYTHON_FILENAME}"
)
EMBED_PYTHON_SHA256 = (
    "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3"
)
EMBED_CACHE_ENV = "CYPHERAUDIO_EMBED_CACHE"
EMBED_ZIP_ENV = "CYPHERAUDIO_PYTHON_EMBED_ZIP"
MAX_EMBED_BYTES = 32 * 1024 * 1024

# Starter shelf shipped inside the installer: Brazilian first,
# then short beloved classics. Ids must exist in site/shelf.json
# with a full-public-domain or CC0 license; the builder refuses
# anything else, so a shelf edit can never smuggle a restricted
# recording into the installer.
STARTER_TRACK_IDS = (
    "chiquinha-gonzaga-corta-jaca",
    "nazareth-odeon-1913",
    "beethoven-fur-elise",
    "grieg-in-the-hall-of-the-mountain-king",
    "vivaldi-winter-rv297-1",
    "pachelbel-canon-in-d",
    "mozart-sonata-k545-1",
    "bach-prelude-bwv-846",
)
_ALLOWED_LICENSES = {"Public domain", "CC0"}

# Entries the embeddable zip must carry for the app to run: the
# interpreter (pythonw is the windowless one the shortcut runs),
# its DLLs, the zipped standard library, and the PSF license.
# tkinter/idle/pip/venv are absent from the embeddable build and
# unused by the app.
_REQUIRED_EMBED_ENTRIES = {
    "LICENSE.txt", "libcrypto-3.dll", "libffi-8.dll",
    "libssl-3.dll", "pyexpat.pyd", "python.exe", "python3.dll",
    "python312._pth", "python312.dll", "python312.zip",
    "pythonw.exe", "select.pyd", "unicodedata.pyd",
    "vcruntime140.dll", "vcruntime140_1.dll", "_bz2.pyd",
    "_ctypes.pyd", "_decimal.pyd", "_elementtree.pyd",
    "_hashlib.pyd", "_lzma.pyd", "_multiprocessing.pyd",
    "_overlapped.pyd", "_queue.pyd", "_socket.pyd", "_ssl.pyd",
}
# Rewritten ._pth: stdlib zip, the interpreter's own folder (where
# the .pyd/DLL files sit), and the app folder beside it, so the
# cypheraudio package is on sys.path even under ._pth isolation.
# No "import site": nothing is pip-installed, ever.
_PTH_CONTENT = "python312.zip\r\n.\r\n..\\app\r\n"

_LAUNCHER_PYW = '''"""VOX windowless bootstrap: the desktop shortcut runs this file
with the bundled pythonw.exe (no console, no black terminal).

Any failure — even a broken install where the app package cannot
be imported — becomes a Portuguese message box and an entry in
vox-erro.log under %LOCALAPPDATA%\\\\CypherAudio. Never silence.
"""

import os
import sys
import traceback
from datetime import datetime
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE / "app"))


def _data_dir():
    local = os.environ.get("LOCALAPPDATA")
    if local:
        return Path(local) / "CypherAudio"
    return Path.home() / ".cypheraudio"


def _show(title, text):
    try:
        import ctypes

        windll = getattr(ctypes, "windll", None)
        if windll is not None:
            windll.user32.MessageBoxW(
                None, text, title, 0x00000010 | 0x00010000)
            return
    except Exception:
        pass
    print(title + "\\n" + text, file=sys.stderr)


def _fail(exc):
    data = _data_dir()
    log = data / "vox-erro.log"
    try:
        data.mkdir(parents=True, exist_ok=True)
        with log.open("a", encoding="utf-8") as handle:
            handle.write(
                "\\n[" + datetime.now().isoformat(timespec="seconds")
                + "] O VOX não conseguiu iniciar.\\n"
                + "".join(traceback.format_exception(exc)))
    except OSError:
        pass
    _show(
        "VOX — Áudio",
        "O VOX não conseguiu iniciar.\\n\\n"
        "O erro foi registrado em:\\n" + str(log) + "\\n\\n"
        "Tente abrir de novo. Se continuar, envie esse arquivo "
        "para quem te passou o VOX — ele diz exatamente o que "
        "aconteceu.")
    return 1


if __name__ == "__main__":
    try:
        from cypheraudio.winlauncher import main

        raise SystemExit(main())
    except SystemExit:
        raise
    except BaseException as exc:  # visible or nothing
        raise SystemExit(_fail(exc))
'''

_CMD_LINES = [
    "@echo off",
    "rem VOX - diagnostic console launcher. The desktop shortcut is",
    "rem the normal way to open VOX (no window at all); this file",
    "rem runs the same launcher with a visible console, for support.",
    "rem VOX - lançador de diagnóstico. O jeito normal de abrir o",
    "rem VOX é o ícone na área de trabalho (sem janela nenhuma);",
    "rem este arquivo roda o mesmo lançador com console visível.",
    "setlocal",
    'cd /d "%~dp0"',
    "title VOX - conhecimento que ninguem pode calar",
    'if exist "%~dp0python\\python.exe" (',
    '  "%~dp0python\\python.exe" "%~dp0vox_launcher.pyw"',
    "  goto :done",
    ")",
    "echo O motor do VOX (python\\python.exe) nao foi encontrado.",
    "echo A instalacao parece incompleta: instale o VOX de novo",
    "echo por cima desta, sem desinstalar. Seus dados ficam.",
    "echo.",
    "echo The VOX engine (python\\python.exe) was not found.",
    "echo The install looks incomplete: install VOX again over",
    "echo this one, without uninstalling. Your data stays.",
    ":done",
    "echo.",
    "echo O VOX foi fechado. / VOX has stopped.",
    "pause",
    "endlocal",
]

_README_FIRST = """VOX — conhecimento que ninguém pode calar
==========================================

O jeito normal de abrir o VOX é o ícone "VOX — Áudio" na área de
trabalho (ou no menu Iniciar). Um clique e o VOX abre na janela
própria dele, em português, só na sua máquina — sem virar aba do
navegador. Funciona sem internet, sem conta, sem terminal e sem
instalar nenhum outro programa: a prateleira inicial já aparece
pronta para ouvir, sem nenhum passo seu.

A prateleira inicial que vem dentro do instalador traz 8 faixas
de domínio público pleno ou CC0 (Chiquinha Gonzaga, Ernesto
Nazareth, Beethoven, Grieg, Vivaldi, Pachelbel, Mozart e Bach),
para ouvir offline desde o primeiro clique. A prateleira
completa, com 30 faixas, fica no site do VOX.

Se algo der errado ao abrir, o VOX mostra uma caixa em português
e registra o erro em vox-erro.log, na sua pasta de dados
(%LOCALAPPDATA%\\CypherAudio). Desinstalar o programa não apaga
essa pasta.

VOX.cmd é só um caminho de diagnóstico com console visível, para
suporte. Você não precisa dele para usar o VOX.

----------------------------------------------------------------

VOX — knowledge no one can silence
==================================

The normal way to open VOX is the "VOX — Áudio" desktop icon (or
the Start Menu). One click and VOX opens in its own app window,
on your machine only — never as a browser tab. It works offline,
with no account, no terminal and no other program to install:
the starter shelf is already there, ready to hear, with no step
needed from you.

The starter shelf inside the installer carries 8 full
public-domain or CC0 tracks to hear offline from the first
click. The full 30-track shelf lives on the VOX site.

If opening fails, VOX shows a Portuguese message box and logs
the error to vox-erro.log in your data folder
(%LOCALAPPDATA%\\CypherAudio). Uninstalling the program does not
delete that folder.
"""


class WindowsPackageError(Exception):
    """The Windows payload/installer cannot be built as asked."""


@dataclass
class PayloadReport:
    payload: Path
    version: str
    files: int
    starter_tracks: int
    starter_bytes: int


def read_version(source: Path) -> str:
    """Version from pyproject.toml (single source of truth)."""
    text = (source / "pyproject.toml").read_text(encoding="utf-8")
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("version") and "=" in stripped:
            return stripped.split("=", 1)[1].strip().strip('"\'')
    raise WindowsPackageError("version not found in pyproject.toml")


# The page inside the installer can never print that installer's own
# size or SHA-256: both exist only after the .exe is built around the
# page, so a copied download section always carried the PREVIOUS
# release's numbers under the new name (measured in the shipped
# 1.6.21 .exe: 1.6.20's bytes and hash), shown until the script ran,
# and for good if it never did, beside a download/ link that does not
# travel inside. The payload therefore gets an honest installed
# section -- the version being built and the official site, the one
# place the exact size and fingerprint can live. site/app.js paints
# the full section from data-vox-version; this static text is the
# no-script fallback, Portuguese first. A page whose download section
# is not found exactly once refuses to build, never ships stale pins.
_OFFICIAL_SITE = "https://scorpioncodebr.github.io/cypheraudio/"
_DOWNLOAD_SECTION = re.compile(
    r'<section class="how" id="baixar".*?</section>', re.DOTALL)
# The hero's one link down to that section ("Baixar o VOX · no
# celular"): inside the app the section it promises -- installer,
# phone card -- does not exist, so the link leaves with it, exactly
# once or the build refuses.
_HERO_DOWNLOAD_LINK = re.compile(
    r'<a id="heroDownload"[^>]*>.*?</a>', re.DOTALL)


def installed_index(html: str, version: str) -> str:
    if not re.fullmatch(r"[0-9][0-9A-Za-z.+-]*", version):
        raise WindowsPackageError(f"unsafe version {version!r}")
    section = (
        '<section class="how" id="baixar" '
        f'data-vox-version="{version}" '
        'aria-labelledby="downloadTitle">\n'
        f'    <h2 id="downloadTitle">Você já tem o VOX {version}</h2>\n'
        "    <p>Este é o VOX instalado no seu computador — não "
        "precisa baixar nada de novo. O tamanho e a impressão "
        "digital (SHA-256) de cada instalador ficam no site "
        "oficial, onde conferem o arquivo exato: dentro do próprio "
        "instalador eles nunca poderiam estar certos, porque só "
        "existem depois que ele fica pronto. É no site também que "
        "sai cada atualização e fica a prateleira completa.</p>\n"
        '    <p class="download-action"><a class="btn-play" '
        f'href="{_OFFICIAL_SITE}" target="_blank" rel="noopener">'
        "Abrir o site oficial do VOX</a></p>\n"
        f'    <p class="meta">You already have VOX {version}. Each '
        "installer's exact size and SHA-256 fingerprint live on the "
        "official site, where they match the file itself.</p>\n"
        "  </section>")
    out, count = _DOWNLOAD_SECTION.subn(lambda _m: section, html)
    if count != 1:
        raise WindowsPackageError(
            f"site download section found {count} times; refusing "
            "to ship an installer page with stale pins")
    out, count = _HERO_DOWNLOAD_LINK.subn("", out)
    if count != 1:
        raise WindowsPackageError(
            f"hero download link found {count} times; refusing to "
            "ship an installer page promising a download section "
            "it does not carry")
    return out


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fetch_embed_zip(env: dict | None = None) -> Path:
    """Pinned embeddable zip: local copy, cache, or python.org.

    The hash is verified on every path; other bytes are refused.
    """
    env = os.environ if env is None else env
    explicit = env.get(EMBED_ZIP_ENV)
    candidates = []
    if explicit:
        candidates.append(Path(explicit))
    cache_dir = Path(env.get(EMBED_CACHE_ENV)
                     or Path.home() / ".cache" / "cypheraudio")
    candidates.append(cache_dir / EMBED_PYTHON_FILENAME)
    for candidate in candidates:
        if candidate.is_file():
            data = candidate.read_bytes()
            if len(data) > MAX_EMBED_BYTES:
                raise WindowsPackageError(
                    f"{candidate} is larger than the pinned "
                    "embeddable zip can be; refusing it")
            if _sha256(data) != EMBED_PYTHON_SHA256:
                raise WindowsPackageError(
                    f"{candidate} does not match the pinned "
                    f"SHA-256 for {EMBED_PYTHON_FILENAME}; "
                    "refusing to bundle unverified bytes")
            return candidate
    cache_dir.mkdir(parents=True, exist_ok=True)
    target = cache_dir / EMBED_PYTHON_FILENAME
    try:
        with urllib.request.urlopen(EMBED_PYTHON_URL,
                                    timeout=120) as response:
            data = response.read(MAX_EMBED_BYTES + 1)
    except OSError as exc:
        raise WindowsPackageError(
            f"could not download {EMBED_PYTHON_URL}: {exc}; "
            f"set {EMBED_ZIP_ENV} to a local copy") from exc
    if len(data) > MAX_EMBED_BYTES or \
            _sha256(data) != EMBED_PYTHON_SHA256:
        raise WindowsPackageError(
            "downloaded embeddable zip does not match the pinned "
            "SHA-256; refusing to bundle unverified bytes")
    target.write_bytes(data)
    return target


def _copy_tree(source: Path, target: Path, skip_suffixes=()) -> int:
    count = 0
    for path in sorted(source.rglob("*")):
        if path.is_dir() or "__pycache__" in path.parts:
            continue
        if path.suffix in skip_suffixes:
            continue
        destination = target / path.relative_to(source)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, destination)
        count += 1
    return count


def _starter_shelf(source: Path, site_target: Path) -> tuple[int, int]:
    """Copy the starter tracks, verified against shelf.json pins."""
    shelf = json.loads(
        (source / "site" / "shelf.json").read_text(encoding="utf-8"))
    by_id = {track["id"]: track for track in shelf}
    chosen = []
    total = 0
    for track_id in STARTER_TRACK_IDS:
        track = by_id.get(track_id)
        if track is None:
            raise WindowsPackageError(
                f"starter track {track_id} is not in site/shelf.json")
        if track.get("license") not in _ALLOWED_LICENSES:
            raise WindowsPackageError(
                f"starter track {track_id} license "
                f"{track.get('license')!r} is not full public "
                "domain or CC0; refusing to ship it")
        audio = source / "site" / track["file"]
        data = audio.read_bytes()
        if len(data) != track["bytes"] or \
                _sha256(data) != track["sha256"]:
            raise WindowsPackageError(
                f"starter track {track_id} bytes do not match "
                "the shelf.json pin; refusing to ship them")
        destination = site_target / track["file"]
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
        # The site's light_* copies are for weak connections and are
        # not in this payload: local audio is already here, at the
        # original quality, so no installed record may point at a
        # file the installer never carried.
        chosen.append({key: value for key, value in track.items()
                       if not key.startswith("light_") and key != "gain_db_light"})
        total += len(data)
    (site_target / "shelf.json").write_text(
        json.dumps(chosen, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8")
    return len(chosen), total


def build_payload(source: str | Path, out: str | Path,
                  env: dict | None = None) -> PayloadReport:
    """Assemble the installer payload folder under ``out/payload``."""
    source = Path(source).resolve()
    out = Path(out).resolve()
    for needed in ("pyproject.toml", "LICENSE",
                   "cypheraudio/winlauncher.py",
                   "web/index.html", "site/index.html",
                   "site/shelf.json"):
        if not (source / needed).is_file():
            raise WindowsPackageError(f"missing {source / needed}")
    version = read_version(source)
    payload = out / "payload"
    if payload.exists():
        shutil.rmtree(payload)
    payload.mkdir(parents=True)
    files = 0

    app = payload / "app"
    files += _copy_tree(source / "cypheraudio", app / "cypheraudio",
                        skip_suffixes=(".pyc",))
    files += _copy_tree(source / "web", app / "web")
    site_target = app / "site"
    site_target.mkdir(parents=True)
    # net.js must travel: app.js loads it on the loopback page the
    # installed app serves, and an install without it has no network
    # section at all (cycle 81 split it out of app.js).
    for name in ("app.js", "net.js", "style.css", "icon.svg"):
        shutil.copyfile(source / "site" / name, site_target / name)
        files += 1
    (site_target / "index.html").write_text(installed_index(
        (source / "site" / "index.html").read_text(encoding="utf-8"),
        version), encoding="utf-8")
    files += 1
    starter_tracks, starter_bytes = _starter_shelf(source, site_target)
    files += starter_tracks + 1  # audio files + subset shelf.json

    embed_zip = fetch_embed_zip(env)
    python_dir = payload / "python"
    python_dir.mkdir()
    with zipfile.ZipFile(embed_zip) as archive:
        names = set(archive.namelist())
        missing = _REQUIRED_EMBED_ENTRIES - names
        if missing:
            raise WindowsPackageError(
                "embeddable zip is missing entries the app needs: "
                + ", ".join(sorted(missing)))
        for name in sorted(names):
            if name.endswith("/") or "/" in name:
                continue
            (python_dir / name).write_bytes(archive.read(name))
            files += 1
    (python_dir / "python312._pth").write_text(
        _PTH_CONTENT, encoding="utf-8", newline="")

    (payload / "vox_launcher.pyw").write_text(
        _LAUNCHER_PYW, encoding="utf-8")
    (payload / "VOX.cmd").write_bytes(
        ("\r\n".join(_CMD_LINES) + "\r\n").encode("utf-8"))
    (payload / "README-FIRST.txt").write_text(
        _README_FIRST, encoding="utf-8")
    shutil.copyfile(source / "LICENSE", payload / "LICENSE")
    files += 4

    manifest = {
        "format": "cypheraudio-windows-payload/1",
        "version": version,
        "starter_tracks": list(STARTER_TRACK_IDS),
        "starter_bytes": starter_bytes,
        "embed_python": {
            "version": EMBED_PYTHON_VERSION,
            "source": EMBED_PYTHON_URL,
            "sha256": EMBED_PYTHON_SHA256,
        },
    }
    (payload / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    files += 1
    return PayloadReport(payload=payload, version=version,
                         files=files,
                         starter_tracks=starter_tracks,
                         starter_bytes=starter_bytes)
