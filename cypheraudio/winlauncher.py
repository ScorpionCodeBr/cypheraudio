"""Windowless VOX launcher for Windows (no black terminal, ever).

The desktop shortcut runs the bundled ``pythonw.exe`` on a tiny
``vox_launcher.pyw`` bootstrap that calls :func:`main` here. The
happy path shows no console at all: the local player starts, the
launcher waits until it actually answers HTTP, and only then opens
the default browser. A second click finds the already-running
player and just opens the browser to it.

Every failure is visible in Portuguese: exceptions are appended to
``vox-erro.log`` in the data directory (with traceback and
timestamp) and shown in a Windows message box naming that log.
Nothing exits silently, and nothing waits forever in a black
window — the failure shape the first real Windows user of the
sister project (LIV) hit when its shortcut ran a ``.cmd`` console
launcher. VOX ships the fixed pattern from day one.

Standard library only, like the rest of the app. The logic is
platform-neutral and unit-tested on Linux with injected browser /
message-box / server factories; only the message box itself is
Windows-specific (ctypes ``MessageBoxW``), with a printed fallback.
"""

from __future__ import annotations

import functools
import http.server
import json
import os
import re
import sys
import time
import traceback
import urllib.error
import urllib.request
import webbrowser
from datetime import datetime
from pathlib import Path

DEFAULT_PORT = 8766
# Ports probed for an already-running player / tried for a fresh
# one, in order. The default first, then neighbours, then the OS
# picks an ephemeral port (0) as the last resort.
PORT_CANDIDATES = tuple(range(DEFAULT_PORT, DEFAULT_PORT + 10))
STATE_NAME = "vox-player.json"
LOG_NAME = "vox.log"
ERROR_LOG_NAME = "vox-erro.log"
# The shelf page always names the project; a random local server
# squatting on a candidate port does not.
_PLAYER_MARKER = "CypherAudio"
_RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")


def data_dir(env: dict | None = None) -> Path:
    """Where VOX keeps its logs/state: explicit override, else per-user."""
    env = os.environ if env is None else env
    explicit = env.get("CYPHERAUDIO_DATA")
    if explicit:
        return Path(explicit)
    local = env.get("LOCALAPPDATA")
    if local:
        return Path(local) / "CypherAudio"
    return Path.home() / ".cypheraudio"


def app_root(env: dict | None = None) -> Path:
    """Folder holding ``site/`` and ``web/`` (the served player).

    Installed layout: ``<install>/app/cypheraudio/winlauncher.py``
    with ``site/`` and ``web/`` beside the package, so the package's
    parent is the root. In a source checkout the same holds.
    ``CYPHERAUDIO_APP`` overrides for tests and operators.
    """
    env = os.environ if env is None else env
    explicit = env.get("CYPHERAUDIO_APP")
    if explicit:
        return Path(explicit)
    return Path(__file__).resolve().parent.parent


def start_page(root: Path) -> str:
    """Shelf page when its audio shipped, else the offline player."""
    audio = root / "site" / "audio"
    if audio.is_dir() and any(audio.iterdir()):
        return "/site/"
    return "/web/"


def _stamp() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _append_log(path: Path, text: str) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(text)
    except OSError:
        pass  # logging must never become the failure


def message_box(title: str, text: str) -> None:
    """Show a Windows message box; print where there is none."""
    try:
        import ctypes

        windll = getattr(ctypes, "windll", None)
        if windll is not None:
            # MB_OK | MB_ICONERROR | MB_SETFOREGROUND
            windll.user32.MessageBoxW(None, text, title,
                                      0x00000010 | 0x00010000)
            return
    except Exception:
        pass
    print(f"{title}\n{text}", file=sys.stderr)


def _redirect_streams(data: Path) -> None:
    """pythonw has no console: sys.stdout/stderr are None there.

    Any stray print in the app would crash on None, so point both
    at the data log before doing anything else.
    """
    if sys.stdout is not None and sys.stderr is not None:
        return
    try:
        data.mkdir(parents=True, exist_ok=True)
        stream = (data / LOG_NAME).open("a", encoding="utf-8",
                                        buffering=1)
    except OSError:
        import io

        stream = io.StringIO()
    if sys.stdout is None:
        sys.stdout = stream
    if sys.stderr is None:
        sys.stderr = stream


class _PlayerHandler(http.server.SimpleHTTPRequestHandler):
    """Static player files with HTTP Range, so audio seek works.

    SimpleHTTPRequestHandler alone answers a Range request with the
    whole file; browsers then refuse to seek inside a track. This
    subclass serves the requested byte slice for plain files and
    falls back to the parent behaviour for everything else. It also
    stays quiet: request lines belong in no user's log.
    """

    def log_message(self, format, *args):  # noqa: A002 - stdlib name
        pass

    def do_GET(self):
        range_header = self.headers.get("Range")
        if range_header:
            match = _RANGE_RE.match(range_header.strip())
            path = Path(self.translate_path(self.path))
            if match and path.is_file():
                self._serve_range(path, match)
                return
        super().do_GET()

    def _serve_range(self, path: Path, match) -> None:
        size = path.stat().st_size
        start_text, end_text = match.groups()
        if start_text:
            start = int(start_text)
            end = int(end_text) if end_text else size - 1
        elif end_text:  # suffix range: last N bytes
            start = max(0, size - int(end_text))
            end = size - 1
        else:
            start, end = 0, size - 1
        if start >= size or end < start:
            self.send_error(416)
            return
        end = min(end, size - 1)
        length = end - start + 1
        self.send_response(206)
        self.send_header("Content-Type",
                         self.guess_type(str(path)))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Range",
                         f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(length))
        self.end_headers()
        with path.open("rb") as handle:
            handle.seek(start)
            remaining = length
            while remaining > 0:
                chunk = handle.read(min(65536, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)


def make_player_server(root: Path, host: str, port: int):
    """Threading static server for the player, loopback only."""
    handler = functools.partial(_PlayerHandler, directory=str(root))
    return http.server.ThreadingHTTPServer((host, port), handler)


def probe_player(url: str, timeout: float = 1.5) -> bool:
    """True when ``url`` answers like the VOX shelf/player page."""
    try:
        request = urllib.request.Request(
            url, headers={"User-Agent": "vox-launcher"})
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            if resp.status != 200:
                return False
            body = resp.read(65536).decode("utf-8", "replace")
    except (urllib.error.URLError, OSError, ValueError):
        return False
    return _PLAYER_MARKER in body


def find_running_player(data: Path, probe=probe_player,
                        ports=PORT_CANDIDATES) -> str | None:
    """URL of an already-running player, if any.

    The state file written at startup names the exact address; the
    candidate scan covers a player started by hand. Either way the
    answer must prove itself over HTTP — a stale state file or a
    foreign server never counts.
    """
    state = data / STATE_NAME
    try:
        payload = json.loads(state.read_text(encoding="utf-8"))
        url = str(payload.get("url", ""))
        if url.startswith("http://127.0.0.1:") and probe(url):
            return url
    except (OSError, ValueError, AttributeError):
        pass
    for port in ports:
        for page in ("/site/", "/web/"):
            url = f"http://127.0.0.1:{port}{page}"
            if probe(url, timeout=0.4):
                return url
    return None


def _wait_ready(url: str, probe=probe_player,
                timeout: float = 30.0, sleep=time.sleep) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if probe(url, timeout=1.0):
            return True
        sleep(0.2)
    return probe(url, timeout=1.0)


def _open_browser(url: str, opener, data: Path, show,
                  startfile=None) -> None:
    """Open the default browser, reliably, on Windows first.

    Evidence from the sister project's first real Windows machine:
    the server started fine but the browser never appeared —
    ``webbrowser.open`` under the embeddable Python / .cmd launch
    silently did nothing, leaving a black terminal as the only
    visible result. So on Windows the primary path is
    ``os.startfile(url)``, which hands the URL to the shell's
    registered browser directly; webbrowser is the fallback, and
    if both fail the user gets a Portuguese box with the address
    to type — never silence.
    """
    opened = False
    startfile = getattr(os, "startfile", None) \
        if startfile is None else startfile
    if startfile is not None:
        try:
            startfile(url)
            opened = True
        except Exception:
            opened = False
    if not opened:
        try:
            opened = opener(url) is not False
        except Exception:
            opened = False
    if not opened:
        show(
            "VOX — Áudio",
            "O VOX está rodando, mas não consegui abrir o seu "
            "navegador automaticamente.\n\n"
            f"Abra o navegador e digite este endereço:\n{url}\n\n"
            f"(Detalhes em {data / LOG_NAME})",
        )


def _fail(data: Path, exc: BaseException, show) -> int:
    log = data / ERROR_LOG_NAME
    _append_log(
        log,
        f"\n[{_stamp()}] O VOX não conseguiu iniciar.\n"
        + "".join(traceback.format_exception(exc)),
    )
    show(
        "VOX — Áudio",
        "O VOX não conseguiu iniciar.\n\n"
        f"O erro foi registrado em:\n{log}\n\n"
        "Tente abrir de novo. Se continuar, envie esse arquivo "
        "para quem te passou o VOX — ele diz exatamente o que "
        "aconteceu.",
    )
    return 1


def main(argv: list[str] | None = None, *,
         env: dict | None = None,
         opener=None, show=None, probe=probe_player,
         server_factory=None,
         ports=PORT_CANDIDATES,
         serve_forever: bool = True) -> int:
    """Launch the player windowlessly; never raise, never hang mute.

    Returns 0 when the browser was pointed at a live player (new
    or already running) and, with ``serve_forever``, after the
    player stops. Returns 1 after showing the Portuguese error
    box. Dependencies are injectable for tests.
    """
    opener = webbrowser.open if opener is None else opener
    show = message_box if show is None else show
    data = data_dir(env)
    root = app_root(env)
    _redirect_streams(data)
    try:
        data.mkdir(parents=True, exist_ok=True)
        _append_log(data / LOG_NAME,
                    f"[{_stamp()}] VOX iniciando (dados: {data})\n")
        running = find_running_player(data, probe=probe, ports=ports)
        if running:
            _append_log(data / LOG_NAME,
                        f"[{_stamp()}] Tocador já estava rodando "
                        f"em {running}; abrindo o navegador.\n")
            print(f"O VOX já está rodando em {running} — "
                  "abrindo o navegador.", flush=True)
            _open_browser(running, opener, data, show)
            return 0

        if not (root / "site" / "index.html").is_file() and \
                not (root / "web" / "index.html").is_file():
            raise RuntimeError(
                f"arquivos do tocador não encontrados em {root}; "
                "a instalação parece incompleta")
        if server_factory is None:
            server_factory = lambda host, port: make_player_server(  # noqa: E731
                root, host, port)

        server = None
        last_error: OSError | None = None
        for port in (*ports, 0):
            try:
                server = server_factory("127.0.0.1", port)
                break
            except OSError as exc:  # port busy: try the next
                last_error = exc
                continue
        if server is None:
            raise last_error or OSError("nenhuma porta livre")
        bound_port = server.server_address[1]
        url = f"http://127.0.0.1:{bound_port}{start_page(root)}"

        import threading

        thread = threading.Thread(target=server.serve_forever,
                                  daemon=True)
        thread.start()
        if not _wait_ready(url, probe=probe):
            server.shutdown()
            server.server_close()
            raise RuntimeError(
                f"o tocador não respondeu em {url} após iniciar")
        _append_log(data / LOG_NAME,
                    f"[{_stamp()}] Tocador respondendo em {url}\n")
        try:
            (data / STATE_NAME).write_text(
                json.dumps({"url": url, "port": bound_port,
                            "pid": os.getpid()}),
                encoding="utf-8")
        except OSError:
            pass  # single-instance aid, never a launch gate
        print(f"VOX rodando em {url} — o tocador abriu no seu "
              "navegador. Feche esta janela para parar o VOX.",
              flush=True)
        _open_browser(url, opener, data, show)
        if not serve_forever:
            return 0
        try:
            thread.join()
        except KeyboardInterrupt:
            pass
        finally:
            server.shutdown()
            server.server_close()
            try:
                (data / STATE_NAME).unlink()
            except OSError:
                pass
        return 0
    except BaseException as exc:  # noqa: BLE001 - visible or nothing
        if isinstance(exc, KeyboardInterrupt):
            return 0
        return _fail(data, exc, show)


if __name__ == "__main__":
    raise SystemExit(main())
