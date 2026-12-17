#!/usr/bin/env python3
"""Double-click launcher target: serve VOX locally and open the browser.

Linux/macOS entry point (``VOX-Linux-mac.sh``); Windows uses the
windowless launcher in ``cypheraudio.winlauncher``. Both serve the
same player through the same code: the loopback-only static player
(``site/`` + ``web/`` only, loopback Host required, no directory
listing) with the opt-in mesh network attached, so the Rede
section works here exactly as on Windows. The network is off by
default and only resumes a choice the user already made; nothing
leaves this computer until the user switches it on. Standard
library only, no account. Opens the music shelf (site/) when its
audio is present, otherwise the offline player (web/).
"""
import argparse
import os
import sys
import threading
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def start_page(root=ROOT):
    audio = root / "site" / "audio"
    if audio.is_dir() and any(audio.iterdir()):
        return "/site/"
    return "/web/"


def default_data_dir(env=None):
    """Where the mesh keeps its state: explicit override, else
    the same per-user folder the Windows launcher falls back to."""
    env = os.environ if env is None else env
    explicit = env.get("CYPHERAUDIO_DATA")
    if explicit:
        return Path(explicit)
    return Path.home() / ".cypheraudio"


def _make_service(root, data_dir=None):
    try:
        from cypheraudio.network import NetworkService
        service = NetworkService(
            Path(data_dir) if data_dir else default_data_dir(),
            app_root=Path(root))
        service.start_if_enabled()
        return service
    except Exception as exc:  # player first, never silent
        print("A rede do VOX não iniciou "
              f"({exc}); o tocador local continua funcionando.")
        return None


def make_server(root=ROOT, port=0, data_dir=None,
                network_service=None):
    """Player server with the opt-in network attached.

    ``network_service`` may be injected; with ``data_dir`` one is
    built there and only resumed if the user had already switched
    it on. With neither, the player serves without the network
    (the page then warns visibly). The
    service rides on the returned server as
    ``server.network_service`` so the caller can stop it. If the
    network cannot start, the local player still serves and the
    page shows a visible Portuguese warning instead of hiding
    the Rede section in silence.
    """
    from cypheraudio.winlauncher import make_player_server

    service = network_service
    if service is None and data_dir is not None:
        service = _make_service(root, data_dir)
    server = make_player_server(Path(root), "127.0.0.1", port,
                                network_service=service)
    server.network_service = service
    return server


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--port", type=int, default=8766)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args(argv)
    # One network service for every port attempt: retrying a busy
    # port must not start the mesh runtime several times.
    service = _make_service(ROOT)
    server = None
    for port in range(args.port, args.port + 10):
        try:
            server = make_server(port=port, network_service=service)
            break
        except OSError:
            continue
    if server is None:
        if service is not None:
            service.stop()
        print("Nao consegui abrir uma porta local / could not open a local port.")
        return 1
    url = f"http://127.0.0.1:{server.server_address[1]}{start_page()}"
    print("VOX esta aberto em / VOX is open at:", url, flush=True)
    print("Para fechar, feche esta janela ou aperte Ctrl+C. / "
          "To stop, close this window or press Ctrl+C.", flush=True)
    if not args.no_browser:
        threading.Timer(0.5, webbrowser.open, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        service = getattr(server, "network_service", None)
        if service is not None:
            service.stop()
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
