#!/usr/bin/env python3
"""Build reproducible VOX release archives. Standard library only.

Deterministic: sorted entries, fixed timestamps/permissions/owners, gzip
mtime 0. Same source tree -> byte-identical zip and tar.gz, so anyone can
rebuild and compare SHA-256 checksums.

Usage:
  python3 packaging/build_release.py [--out dist] [--with-audio]
Default archive is the small core (code, offline player, site pages without
the ~122 MB shelf audio, docs, launchers). --with-audio adds site/audio/
and names the archive *-full.* for people who want the shelf offline.
"""
import argparse
import gzip
import hashlib
import io
import json
import re
import sys
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXED_ZIP_DATE = (1980, 1, 1, 0, 0, 0)
ROOT_FILES = ["README.md", "README.pt-BR.md", "LICENSE", "pyproject.toml",
              "CONTRIBUTING.md", "SECURITY.md", ".gitignore"]
DIRS = [("cypheraudio", "*.py"), ("web", "*"), ("docs", "*.md"),
        ("packaging", "*"), ("tests", "*.py"), ("tests", "*.mjs"), ("tools", "*.py")]
SITE_FILES = ["index.html", "app.js", "net.js", "style.css", "icon.svg", "shelf.json"]
FORBIDDEN_PARTS = {".git", "__pycache__", "dist", "node-data", ".venv"}


def version():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    m = re.search(r'^version\s*=\s*"([^"]+)"', text, re.M)
    if not m:
        raise SystemExit("version not found in pyproject.toml")
    return m.group(1)


def collect(with_audio):
    files = {}
    for name in ROOT_FILES:
        p = ROOT / name
        if p.is_file():
            files[name] = p
    for dirname, pattern in DIRS:
        for p in sorted((ROOT / dirname).glob(pattern)):
            if p.is_file() and not (set(p.parts) & FORBIDDEN_PARTS) \
                    and p.suffix != ".pyc":
                files[p.relative_to(ROOT).as_posix()] = p
    for name in SITE_FILES:
        files[f"site/{name}"] = ROOT / "site" / name
    if with_audio:
        for p in sorted((ROOT / "site" / "audio").glob("*")):
            if p.is_file():
                files[p.relative_to(ROOT).as_posix()] = p
    # The single-file player is generated fresh so it can never drift
    # from web/; it replaces any committed copy in the archive.
    return files


def single_file_player():
    """Inline web/index.html + style.css + app.js into one HTML file.

    No external requests: manifest/icon links dropped, service-worker
    registration disabled, CSP keeps connect-src 'none'.
    """
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    js = js.replace('navigator.serviceWorker.register("sw.js")',
                    'Promise.reject(new Error("single-file: no service worker"))')
    html = re.sub(r'<link rel="manifest"[^>]*>\n?', "", html)
    html = re.sub(r'<link rel="icon"[^>]*>\n?', "", html)
    html = html.replace("script-src 'self'", "script-src 'unsafe-inline'")
    html = html.replace("style-src 'self'", "style-src 'unsafe-inline'")
    html = html.replace('<link rel="stylesheet" href="style.css">',
                        "<style>\n" + css + "\n</style>")
    html = html.replace('<script src="app.js"></script>',
                        "<script>\n" + js + "\n</script>")
    if 'src="app.js"' in html or 'href="style.css"' in html:
        raise SystemExit("single-file inlining failed")
    return html.encode("utf-8")


def payloads(with_audio):
    files = collect(with_audio)
    data = {name: p.read_bytes() for name, p in files.items()}
    data["packaging/VOX.html"] = single_file_player()
    # The archive's shelf page is served locally by the launcher and
    # carries no download/ either: same honest installed section as
    # the Windows payload (version plus official site), never pins
    # that name a file this copy does not hold. Generated, like
    # VOX.html above, so it can never drift from site/.
    sys.path.insert(0, str(ROOT))
    from cypheraudio.winpackage import installed_index
    data["site/index.html"] = installed_index(
        data["site/index.html"].decode("utf-8"),
        version()).encode("utf-8")
    # Same honesty for the shelf record: the site's light_* copies
    # (40 kbit/s, for weak connections) are in no archive -- the
    # small one carries no audio and the -full one carries the
    # originals -- so no archived record may point at a light file
    # this copy does not hold.
    data["site/shelf.json"] = (json.dumps(
        [{key: value for key, value in track.items()
          if not key.startswith("light_")}
         for track in json.loads(data["site/shelf.json"])],
        ensure_ascii=False, indent=1) + "\n").encode("utf-8")
    manifest = {
        "name": "cypheraudio-vox",
        "version": version(),
        "with_shelf_audio": with_audio,
        "files": {name: hashlib.sha256(blob).hexdigest()
                  for name, blob in sorted(data.items())},
    }
    data["RELEASE-MANIFEST.json"] = (
        json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    return dict(sorted(data.items()))


def write_zip(path, data, prefix):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, blob in data.items():
            info = zipfile.ZipInfo(f"{prefix}/{name}", FIXED_ZIP_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            info.create_system = 3
            z.writestr(info, blob)


def write_tar_gz(path, data, prefix):
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.PAX_FORMAT) as t:
        for name, blob in data.items():
            info = tarfile.TarInfo(f"{prefix}/{name}")
            info.size = len(blob)
            info.mtime = 0
            info.mode = 0o644
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            t.addfile(info, io.BytesIO(blob))
    with open(path, "wb") as fh:
        with gzip.GzipFile(filename="", mode="wb", fileobj=fh, mtime=0,
                           compresslevel=9) as gz:
            gz.write(raw.getvalue())


def build(out_dir, with_audio=False):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ver = version()
    suffix = "-full" if with_audio else ""
    prefix = f"cypheraudio-vox-{ver}{suffix}"
    data = payloads(with_audio)
    artifacts = []
    for ext, writer in ((".zip", write_zip), (".tar.gz", write_tar_gz)):
        path = out_dir / (prefix + ext)
        writer(path, data, prefix)
        artifacts.append(path)
    single = out_dir / "VOX.html"
    single.write_bytes(data["packaging/VOX.html"])
    artifacts.append(single)
    sums = out_dir / f"SHA256SUMS{suffix}.txt"
    lines = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}"
             for p in artifacts]
    sums.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return artifacts + [sums]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(ROOT / "dist"))
    ap.add_argument("--with-audio", action="store_true",
                    help="include site/audio (full shelf, ~122 MB)")
    args = ap.parse_args(argv)
    for path in build(args.out, args.with_audio):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        print(f"{digest}  {path}  ({path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
