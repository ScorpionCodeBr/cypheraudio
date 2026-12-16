#!/usr/bin/env python3
"""Double-click launcher target: serve VOX locally and open the browser.

Binds 127.0.0.1 only (nothing leaves this computer), standard library
only, no account. Opens the music shelf (site/) when its audio is
present, otherwise the offline player (web/).
"""
import argparse
import functools
import http.server
import sys
import threading
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def start_page(root=ROOT):
    audio = root / "site" / "audio"
    if audio.is_dir() and any(audio.iterdir()):
        return "/site/"
    return "/web/"


def make_server(root=ROOT, port=0):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler,
                                directory=str(root))
    return http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--port", type=int, default=8766)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args(argv)
    server = None
    for port in range(args.port, args.port + 10):
        try:
            server = make_server(port=port)
            break
        except OSError:
            continue
    if server is None:
        print("Nao consegui abrir uma porta local / could not open a local port.")
        return 1
    url = f"http://127.0.0.1:{server.server_address[1]}{start_page()}"
    print("VOX esta aberto em / VOX is open at:", url)
    print("Para fechar, feche esta janela ou aperte Ctrl+C. / "
          "To stop, close this window or press Ctrl+C.")
    if not args.no_browser:
        threading.Timer(0.5, webbrowser.open, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
