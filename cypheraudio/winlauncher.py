"""Windowless VOX launcher for Windows (no black terminal, ever).

The desktop shortcut runs the bundled ``pythonw.exe`` on a tiny
``vox_launcher.pyw`` bootstrap that calls :func:`main` here. The
happy path shows no console at all: the local player starts, the
launcher waits until it actually answers HTTP, and only then opens
the VOX in its own app window — never as a tab in the user's
browser, because an installed app that dumps you into the browser
is not an app. The window is Edge in app mode (``msedge.exe
--app=<player-url>``): its own window titled "VOX — Áudio" (the
player page title), no address bar, no tabs, no favorites, and a
dedicated ``--user-data-dir`` inside the VOX data folder, so it
shares nothing with the user's everyday browsing. Edge ships with
Windows 10/11; only when no Edge is found does the launcher fall
back to the default browser, and that fallback is written to the
log. A second click finds the already-running player and focuses
the app window (reopening it if it was closed).

Every failure is visible in Portuguese: exceptions are appended to
``vox-erro.log`` in the data directory (with traceback and
timestamp) and shown in a Windows message box naming that log.
Nothing exits silently, and nothing waits forever in a black
window — the failure shape the first real Windows user of the
sister project (LIV) hit when its shortcut ran a ``.cmd`` console
launcher. VOX ships the fixed pattern from day one.

Standard library only, like the rest of the app. The logic is
platform-neutral and unit-tested on Linux with injected Edge
finder / process runner / window focuser / browser / message-box /
server factories; only the message box and the window focus are
Windows-specific (ctypes), with printed / relaunch fallbacks. Why
Edge app mode rather than WebView2 or tkinter is recorded in
docs/release.md (EN) and docs/release.pt-BR.md.
"""

from __future__ import annotations

import functools
import http.server
import json
import os
import re
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.request
import webbrowser
from datetime import datetime
from pathlib import Path

from . import __version__
from .node import HeaderDeadlineMixin as _HeaderDeadlineMixin

DEFAULT_PORT = 8766
# Ports probed for an already-running player / tried for a fresh
# one, in order. The default first, then neighbours, then the OS
# picks an ephemeral port (0) as the last resort.
PORT_CANDIDATES = tuple(range(DEFAULT_PORT, DEFAULT_PORT + 10))
STATE_NAME = "vox-player.json"
LOG_NAME = "vox.log"
ERROR_LOG_NAME = "vox-erro.log"
APP_WINDOW_TITLE = "VOX — Áudio"
APP_PROFILE_NAME = "app-window-profile"
# The shelf page always names the project; a random local server
# squatting on a candidate port does not.
_PLAYER_MARKER = "CypherAudio"
# The page marker alone never proves WHICH VOX is running: after an
# update it happily matched the old code still in memory, so the
# update "did not take" until a reboot. Identity therefore comes
# from this endpoint, which names the app AND its version; the
# launcher only ever reuses a server of its own version.
IDENTITY_PATH = "/api/vox/identidade"
SHUTDOWN_PATH = "/api/vox/sair"
# Digit-capped: an unbounded \d* fed int() a 5000-digit Range,
# which raised past Python's int-conversion limit and dropped the
# connection with no answer at all. 18 digits covers any real file.
_RANGE_RE = re.compile(r"^bytes=(\d{0,18})-(\d{0,18})$")
_RANGE_MAX_LENGTH = 64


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


class _PlayerHandler(_HeaderDeadlineMixin,
                     http.server.SimpleHTTPRequestHandler):
    """Static player files with HTTP Range, so audio seek works.

    Only what the player needs is served: files under ``site/``
    and ``web/`` (plus their index pages). Everything else in the
    install root -- source code, packaging, docs -- answers 404,
    directories are never listed, and traversal (plain or
    percent-encoded, symlinks included) cannot escape those two
    folders. Like the local API, every request must carry a
    loopback Host, so a forged Host (DNS rebinding) reads nothing.
    Incomplete requests die at a total header deadline
    (``HeaderDeadlineMixin``): a local flood can occupy the
    connection cap for at most that long, never trap the
    interface.

    When a network service is attached, ``/api/rede/*`` is the local
    interface API for the opt-in mesh (see cypheraudio.network);
    this server binds loopback only, so the API is reachable solely
    from this machine, and mutations require a custom header a
    cross-site page cannot set.
    """

    network_service = None
    vox_version = __version__
    # Inactivity timeout: a stuck local connection must not hold a
    # handler thread forever. Headers additionally get the total
    # deadline from the mixin (10 s), dripping included.
    timeout = 10
    _LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "[::1]", "::1")
    _STATIC_ROOTS = ("site", "web")

    def log_message(self, format, *args):  # noqa: A002 - stdlib name
        pass

    def list_directory(self, path):  # never list, whatever asks
        self.send_error(404)
        return None

    def send_error(self, code, message=None, explain=None):
        """Portuguese error page with a way back, never stdlib English.

        The app window has no address bar and no back button, so the
        stdlib "404 File not found" page was a dead end in a foreign
        language. Every error this handler sends -- 404 included --
        is plain Portuguese with one link home.
        """
        texts = {
            400: ("Pedido inválido",
                  "O VOX não entendeu esse pedido."),
            403: ("Acesso recusado",
                  "Esta parte do VOX só responde neste computador."),
            404: ("Página não encontrada",
                  "Este endereço não existe dentro do VOX. "
                  "Talvez ele fosse do site, e não do aplicativo."),
            405: ("Pedido não permitido",
                  "O VOX não aceita esse tipo de pedido aqui."),
            416: ("Trecho fora do arquivo",
                  "O trecho de áudio pedido não existe neste arquivo."),
        }
        title, detail = texts.get(
            code, ("Algo não deu certo",
                   "O VOX não conseguiu atender esse pedido."))
        body = (
            "<!DOCTYPE html><html lang=\"pt-BR\"><head>"
            "<meta charset=\"utf-8\">"
            f"<title>{title} — VOX</title></head><body>"
            "<main style=\"font-family:system-ui,sans-serif;"
            "max-width:32rem;margin:4rem auto;padding:0 1rem\">"
            f"<h1>{title}</h1><p>{detail}</p>"
            "<p><a href=\"/\">Voltar para o VOX</a></p>"
            "</main></body></html>"
        ).encode("utf-8")
        try:
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if getattr(self, "command", None) != "HEAD":
                self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass  # the caller already went away

    def _send_json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _lifecycle(self) -> bool:
        """Identity (GET) and real exit (POST) for this server.

        Honest limit, by design: closing the app WINDOW still does
        not stop this process. A page heartbeat was considered and
        rejected -- browsers throttle timers in hidden windows, so
        it would eventually kill VOX while someone listens with the
        window minimised. The real exits are this endpoint (for a
        "Sair do VOX" button in the interface and for the launcher
        recycling an old version) and the installer/uninstaller,
        which close the process inside the install folder.

        Shutdown is guarded exactly like the local network API's
        mutations: the server binds loopback only, the Host must be
        loopback (checked by the caller), and the custom ``X-VOX``
        header is required -- a cross-site page cannot set it
        without a CORS preflight this server never answers, so no
        website can switch VOX off. There is no token mechanism in
        the existing local API to reuse; this matches its level.
        """
        import urllib.parse

        path = urllib.parse.urlsplit(self.path).path
        if path == IDENTITY_PATH and self.command in ("GET", "HEAD"):
            self._send_json(200, {"app": _PLAYER_MARKER,
                                  "versao": self.vox_version})
            return True
        if path == SHUTDOWN_PATH:
            if self.command != "POST":
                self._drain_unread_body()
                self.send_error(405)
                return True
            if self.headers.get("X-VOX") != "1":
                self._drain_unread_body()
                self._send_json(403, {"erro": "Acesso recusado."})
                return True
            self._send_json(200, {"ok": True,
                                  "mensagem": "O VOX está saindo."})
            # shutdown() must not run on the serve_forever thread and
            # blocks until its loop ends; a fresh thread lets this
            # response finish first. main()'s finally then stops the
            # network service and removes the state file.
            import threading

            threading.Thread(target=self.server.shutdown,
                             daemon=True).start()
            return True
        return False

    def _host_ok(self) -> bool:
        host = (self.headers.get("Host") or "").strip().lower()
        if host.startswith("["):
            host = host.split("]", 1)[0] + "]"
        else:
            host = host.split(":", 1)[0]
        return host in self._LOOPBACK_HOSTS

    def _drain_unread_body(self) -> None:
        """Read a bounded part of a body this handler will not use.

        Answering a POST refusal without reading the body and then
        closing makes TCP reset the connection while the caller is
        still sending, so the caller sees a broken pipe and never
        the plain refusal -- the same failure network._api_refuse
        fixed for the /api/rede gate, reproduced here through the
        player server's own refusals (bad Host, lifecycle gate,
        unknown POST path) with a slow 2 MB body (cycle 64; it was
        the recurring GitHub CI failure of test_bundle_door). Past
        the bound the connection simply closes, which a hostile
        giant upload deserves anyway. The whole drain gets a short
        total grace (2 s) through the header-deadline slot the
        deadline reader already honours, exactly as in
        network._drain_unread_body: a declared length nobody is
        actually sending stops the drain at the grace instead of
        holding the refusal hostage (cycle 83).
        """
        import contextlib
        import time

        try:
            length = int(self.headers.get("Content-Length") or 0)
        except (TypeError, ValueError):
            length = 0
        remaining = min(max(length, 0), 8 * 1024 * 1024)
        has_deadline = hasattr(self, "_header_deadline")
        old_deadline = getattr(self, "_header_deadline", None)
        if has_deadline:
            self._header_deadline = time.monotonic() + 2.0
        try:
            with contextlib.suppress(OSError):
                while remaining > 0:
                    chunk = self.rfile.read(min(remaining, 65536))
                    if not chunk:
                        break
                    remaining -= len(chunk)
        finally:
            if has_deadline:
                self._header_deadline = old_deadline
        self.close_connection = True

    def _refuse_host(self) -> None:
        self._drain_unread_body()
        body = b'{"error":"host recusado"}'
        self.send_response(403)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _api(self) -> bool:
        if self.network_service is None:
            return False
        from .network import handle_local_api
        return handle_local_api(self.network_service, self)

    def do_POST(self):
        if not self._host_ok():
            self._refuse_host()
            return
        if self._lifecycle():
            return
        if not self._api():
            self._drain_unread_body()
            self.send_error(404)

    def do_GET(self):
        self._serve_static(head_only=False)

    def do_HEAD(self):
        self._serve_static(head_only=True)

    def _serve_static(self, head_only: bool) -> None:
        if not self._host_ok():
            self._refuse_host()
            return
        if self._lifecycle():
            return
        if self._api():
            return
        import urllib.parse

        path = urllib.parse.unquote(
            urllib.parse.urlsplit(self.path).path)
        root = Path(self.directory).resolve()
        if path in ("", "/"):
            self.send_response(302)
            self.send_header("Location", start_page(root))
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        parts = [part for part in path.split("/") if part]
        if not parts or parts[0] not in self._STATIC_ROOTS \
                or any(part in (".", "..") for part in parts):
            self.send_error(404)
            return
        static_root = (root / parts[0]).resolve()
        target = (root.joinpath(*parts)).resolve()
        if target != static_root and \
                static_root not in target.parents:
            self.send_error(404)  # traversal / symlink escape
            return
        if target.is_dir():
            if target != static_root:
                self.send_error(404)  # no listing, ever
                return
            target = target / "index.html"
        if not target.is_file():
            self.send_error(404)
            return
        self._serve_file(target, head_only)

    def _serve_file(self, path: Path, head_only: bool) -> None:
        size = path.stat().st_size
        start, end, status = 0, size - 1, 200
        range_header = self.headers.get("Range")
        if range_header and not head_only:
            if len(range_header) > _RANGE_MAX_LENGTH:
                # Abuse, not a seek: answer cleanly instead of
                # feeding thousands of digits to int() and dropping
                # the connection without any response.
                self.send_error(400)
                return
            match = _RANGE_RE.match(range_header.strip())
            if match:
                start_text, end_text = match.groups()
                if start_text:
                    start = int(start_text)
                    end = int(end_text) if end_text else size - 1
                elif end_text:  # suffix range: last N bytes
                    start = max(0, size - int(end_text))
                    end = size - 1
                if start >= size or end < start:
                    self.send_error(416)
                    return
                end = min(end, size - 1)
                status = 206
        length = max(0, end - start + 1) if size else 0
        self.send_response(status)
        self.send_header("Content-Type", self.guess_type(str(path)))
        self.send_header("Accept-Ranges", "bytes")
        if status == 206:
            self.send_header("Content-Range",
                             f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(length))
        self.end_headers()
        if head_only or not length:
            return
        with path.open("rb") as handle:
            handle.seek(start)
            remaining = length
            while remaining > 0:
                chunk = handle.read(min(65536, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)


def make_player_server(root: Path, host: str, port: int,
                       network_service=None):
    """Threading static server for the player, loopback only."""
    handler_class = _PlayerHandler
    if network_service is not None:
        handler_class = type(
            "_PlayerHandlerWithNetwork", (_PlayerHandler,),
            {"network_service": network_service})
    handler = functools.partial(handler_class, directory=str(root))
    from .node import BoundedThreadingHTTPServer
    return BoundedThreadingHTTPServer((host, port), handler,
                                      max_connections=32)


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


def _base_url(url: str) -> str:
    import urllib.parse

    parts = urllib.parse.urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def probe_identity(url: str, timeout: float = 1.5) -> str | None:
    """Version of the VOX at ``url``, or None if it cannot prove it.

    A server from before this endpoint existed, a foreign server,
    and a dead port all answer None -- and None is never reused.
    """
    try:
        request = urllib.request.Request(
            _base_url(url) + IDENTITY_PATH,
            headers={"User-Agent": "vox-launcher"})
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            if resp.status != 200:
                return None
            payload = json.loads(resp.read(65536).decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError,
            RecursionError):  # a foreign server nesting forever
        return None
    if not isinstance(payload, dict) \
            or payload.get("app") != _PLAYER_MARKER:
        return None
    version = payload.get("versao")
    return version if isinstance(version, str) and version else None


def request_shutdown(url: str, timeout: float = 2.0) -> bool:
    """Ask the VOX at ``url`` to exit; True when it accepted."""
    try:
        request = urllib.request.Request(
            _base_url(url) + SHUTDOWN_PATH, data=b"", method="POST",
            headers={"User-Agent": "vox-launcher", "X-VOX": "1"})
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            return resp.status == 200
    except (urllib.error.URLError, OSError, ValueError):
        return False


def recycle_decision(running_version: str | None,
                     own_version: str = __version__) -> str:
    """What to do with a player already answering: pure, testable.

    Same version: reuse (the fast second click). A proven different
    VOX: ask it to exit, then start fresh -- reusing it was the bug
    where an update never took until reboot. Unproven (old build
    without the identity endpoint, or anything else): never reuse
    and never command it; start fresh on another port.
    """
    if running_version is None:
        return "ignorar"
    return "reaproveitar" if running_version == own_version \
        else "encerrar"


def find_running_player(data: Path, probe=probe_player,
                        ports=PORT_CANDIDATES, *,
                        identity=probe_identity,
                        shutdown=request_shutdown,
                        own_version: str = __version__,
                        sleep=time.sleep) -> str | None:
    """URL of an already-running player OF THIS VERSION, if any.

    The state file written at startup names the exact address; the
    candidate scan covers a player started by hand. Either way the
    answer must prove itself over HTTP -- a stale state file or a
    foreign server never counts -- and must prove its version too.
    A different-version VOX is asked to exit (bounded wait for the
    port) and an unprovable one is simply left alone; in both cases
    this returns no URL for it, so the caller starts the new code
    fresh, on another port if the old one is still held.
    """
    candidates: list[str] = []
    state_url = None
    state = data / STATE_NAME
    try:
        payload = json.loads(state.read_text(encoding="utf-8"))
        url = str(payload.get("url", ""))
        if url.startswith("http://127.0.0.1:"):
            state_url = url
            candidates.append(url)
    except (OSError, ValueError, AttributeError, RecursionError):
        pass
    seen_ports: set[str] = set()
    for url in candidates:
        seen_ports.add(_base_url(url))
    for port in ports:
        base = f"http://127.0.0.1:{port}"
        if base not in seen_ports:
            candidates.append(base + "/site/")
            candidates.append(base + "/web/")
    handled: set[str] = set()
    for url in candidates:
        base = _base_url(url)
        if base in handled:
            continue
        timeout = 1.5 if url == state_url else 0.4
        if not probe(url, timeout=timeout):
            continue
        handled.add(base)
        decision = recycle_decision(identity(url), own_version)
        if decision == "reaproveitar":
            return url
        if decision == "encerrar" and shutdown(url):
            # Bounded: give the old process a moment to free the
            # port, then move on regardless -- the caller's port
            # fall-through handles a port still held.
            for _ in range(10):
                if not probe(url, timeout=0.2):
                    break
                sleep(0.2)
        # "ignorar", or an old VOX that would not exit: never reuse.
    return None

def _wait_ready(url: str, probe=probe_player,
                timeout: float = 30.0, sleep=time.sleep) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if probe(url, timeout=1.0):
            return True
        sleep(0.2)
    return probe(url, timeout=1.0)


def edge_candidates(env: dict | None = None) -> list[str]:
    """Standard msedge.exe locations on Windows 10/11, in order.

    Per-machine installs live under Program Files (x86) first —
    that is where Edge normally installs even on 64-bit Windows —
    then Program Files; a per-user install lives under
    %LOCALAPPDATA%. Only roots the environment actually names are
    used, so tests (and non-Windows machines) find nothing and
    take the logged browser fallback instead of guessing paths.
    """
    env = os.environ if env is None else env
    candidates = []
    for root in (env.get("ProgramFiles(x86)"),
                 env.get("ProgramFiles"),
                 env.get("LOCALAPPDATA")):
        if root:
            candidates.append(
                root.rstrip("\\/")
                + r"\Microsoft\Edge\Application\msedge.exe")
    return candidates


def find_edge(env: dict | None = None, exists=None) -> str | None:
    """First existing msedge.exe at a standard location, or None."""
    exists = (lambda path: Path(path).is_file()) \
        if exists is None else exists
    for candidate in edge_candidates(env):
        try:
            if exists(candidate):
                return candidate
        except OSError:
            continue
    return None


def edge_app_command(edge: str, url: str, data: Path) -> list[str]:
    """Edge app-mode command: VOX in its own window, own profile.

    ``--app`` gives a window with no address bar, tabs or
    favorites; its title is the player page title, "VOX — Áudio".
    ``--user-data-dir`` points inside the VOX data folder so the
    app window shares no cookies/history/profile with the user's
    everyday browser, and so a second launch with the same
    profile reaches the same app window instead of a new browser.
    """
    return [
        edge,
        f"--app={url}",
        f"--user-data-dir={data / APP_PROFILE_NAME}",
        "--no-first-run",
        "--no-default-browser-check",
        "--window-size=1100,800",
    ]


def focus_app_window(title: str = APP_WINDOW_TITLE) -> bool:
    """Bring the existing VOX app window to front; True if found.

    Best effort on Windows via ctypes (restore if minimized, then
    foreground). Anywhere else — or when the window was closed —
    returns False and the caller relaunches the app window, which
    is the reopen half of "second click reopens/focuses".
    """
    try:
        import ctypes

        windll = getattr(ctypes, "windll", None)
        if windll is None:
            return False
        hwnd = windll.user32.FindWindowW(None, title)
        if not hwnd:
            return False
        # SW_RESTORE = 9: un-minimize without resizing a normal
        # or maximized window.
        windll.user32.ShowWindow(hwnd, 9)
        return bool(windll.user32.SetForegroundWindow(hwnd))
    except Exception:
        return False


def _open_browser(url: str, opener, data: Path, show,
                  startfile=None) -> None:
    """Fallback only: open the default browser, reliably.

    This runs solely when Edge was not found (or would not
    start); the caller logs that fact before calling.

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
            "O VOX está rodando, mas não consegui abrir a janela "
            "do VOX automaticamente.\n\n"
            f"Abra o navegador e digite este endereço:\n{url}\n\n"
            f"(Detalhes em {data / LOG_NAME})",
        )


def _open_app_window(url: str, opener, data: Path, show, *,
                     env=None, edge_finder=None,
                     process_runner=None, focuser=None,
                     exists=None, startfile=None,
                     focus_first: bool = False) -> str:
    """Open VOX in its own app window; browser only as fallback.

    Returns how the player was shown: "focused" (second click
    brought the existing window forward), "app-window" (Edge app
    mode launched), or "browser-fallback" (no usable Edge — the
    reason is written to vox.log before the default browser is
    opened, never silently). Dependencies are injectable.
    """
    if focus_first:
        focuser = focus_app_window if focuser is None else focuser
        try:
            if focuser(APP_WINDOW_TITLE):
                _append_log(
                    data / LOG_NAME,
                    f"[{_stamp()}] Segundo clique: janela do VOX "
                    "já aberta, trazida para a frente.\n")
                return "focused"
        except Exception:
            pass  # a failed focus is a relaunch, not an error
    finder = (lambda: find_edge(env, exists=exists)) \
        if edge_finder is None else edge_finder
    try:
        edge = finder()
    except Exception:
        edge = None
    if edge:
        runner = subprocess.Popen \
            if process_runner is None else process_runner
        command = edge_app_command(edge, url, data)
        try:
            (data / APP_PROFILE_NAME).mkdir(
                parents=True, exist_ok=True)
            runner(command)
            _append_log(
                data / LOG_NAME,
                f"[{_stamp()}] Janela própria do VOX aberta "
                f"(Edge em modo aplicativo): {url}\n")
            return "app-window"
        except Exception as exc:
            _append_log(
                data / LOG_NAME,
                f"[{_stamp()}] O Edge foi encontrado em {edge}, "
                f"mas a janela do aplicativo não abriu ({exc}); "
                "abrindo o navegador padrão como reserva.\n")
    else:
        _append_log(
            data / LOG_NAME,
            f"[{_stamp()}] Edge (msedge.exe) não encontrado nos "
            "caminhos padrão do Windows; abrindo o navegador "
            "padrão como reserva. A janela própria do VOX volta "
            "assim que o Edge estiver instalado.\n")
    _open_browser(url, opener, data, show, startfile=startfile)
    return "browser-fallback"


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
         server_factory=None, edge_finder=None,
         process_runner=None, focuser=None, exists=None,
         ports=PORT_CANDIDATES,
         serve_forever: bool = True) -> int:
    """Launch the player windowlessly; never raise, never hang mute.

    Returns 0 when the app window was pointed at a live player
    (new or already running; browser only as the logged no-Edge
    fallback) and, with ``serve_forever``, after the
    player stops. Returns 1 after showing the Portuguese error
    box. Dependencies are injectable for tests.
    """
    opener = webbrowser.open if opener is None else opener
    show = message_box if show is None else show
    data = data_dir(env)
    root = app_root(env)
    network_service = None
    _redirect_streams(data)
    try:
        data.mkdir(parents=True, exist_ok=True)
        _append_log(data / LOG_NAME,
                    f"[{_stamp()}] VOX iniciando (dados: {data})\n")
        running = find_running_player(data, probe=probe, ports=ports)
        if running:
            _append_log(data / LOG_NAME,
                        f"[{_stamp()}] Tocador já estava rodando "
                        f"em {running}; abrindo a janela do VOX.\n")
            print(f"O VOX já está rodando em {running} — "
                  "abrindo a janela do VOX.", flush=True)
            _open_app_window(
                running, opener, data, show,
                env=os.environ if env is None else env,
                edge_finder=edge_finder,
                process_runner=process_runner, focuser=focuser,
                exists=exists, focus_first=True)
            return 0

        if not (root / "site" / "index.html").is_file() and \
                not (root / "web" / "index.html").is_file():
            raise RuntimeError(
                f"arquivos do tocador não encontrados em {root}; "
                "a instalação parece incompleta")
        if server_factory is None:
            # The opt-in mesh: constructed offline; it only touches
            # the network when the user switched it on (a persisted
            # choice resumes, an update never switches it on).
            try:
                from .network import NetworkService
                network_service = NetworkService(data, app_root=root)
                network_service.start_if_enabled()
            except Exception:
                _append_log(
                    data / LOG_NAME,
                    f"[{_stamp()}] A rede do VOX não iniciou; o "
                    "tocador local continua funcionando.\n")
                network_service = None
            server_factory = lambda host, port: make_player_server(  # noqa: E731
                root, host, port, network_service=network_service)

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
                            "pid": os.getpid(),
                            "versao": __version__}),
                encoding="utf-8")
        except OSError:
            pass  # single-instance aid, never a launch gate
        print(f"VOX rodando em {url} — o tocador abriu na "
              "janela própria do VOX. Feche esta janela para "
              "parar o VOX.", flush=True)
        _open_app_window(
            url, opener, data, show,
            env=os.environ if env is None else env,
            edge_finder=edge_finder,
            process_runner=process_runner, focuser=focuser,
            exists=exists)
        if not serve_forever:
            return 0
        try:
            thread.join()
        except KeyboardInterrupt:
            pass
        finally:
            if network_service is not None:
                network_service.stop()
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
