#!/usr/bin/env python3
"""Gera um arquivo único executável e reproduzível ``cypheraudio.pyz`` (VOX).

Regras de reprodutibilidade (alinhadas a ``packaging/build_release.py``):
- Apenas biblioteca padrão do Python;
- Entradas ordenadas, data fixa ``(1980, 1, 1, 0, 0, 0)`` e permissões fixas;
- Mesma árvore-fonte produz exatamente o mesmo ``SHA-256``;
- Emite também ``cypheraudio.pyz.sha256`` no formato ``sha256sum -c``.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import os
import stat
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXED_ZIP_DATE = (1980, 1, 1, 0, 0, 0)
SHEBANG = b"#!/usr/bin/env python3\n"
MAIN_STUB = (
    "from cypheraudio.cli import main\n"
    "raise SystemExit(main())\n"
).encode("utf-8")


def collect_pyz_entries(root: Path = ROOT) -> list[tuple[str, bytes]]:
    """Coleta arquivos de ``cypheraudio/*.py`` e ``web/*`` em ordem determinística."""
    entries: list[tuple[str, bytes]] = []
    pkg_dir = root / "cypheraudio"
    for path in sorted(pkg_dir.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        arcname = path.relative_to(root).as_posix()
        entries.append((arcname, path.read_bytes()))

    web_dir = root / "web"
    if web_dir.is_dir():
        for path in sorted(web_dir.rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            arcname = path.relative_to(root).as_posix()
            entries.append((arcname, path.read_bytes()))

    entries.append(("__main__.py", MAIN_STUB))
    entries.sort(key=lambda item: item[0])
    return entries


def build_pyz(out_path: Path, root: Path = ROOT) -> tuple[Path, Path, str]:
    """Constrói ``cypheraudio.pyz`` e seu sidecar ``.sha256`` determinísticos."""
    entries = collect_pyz_entries(root)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for arcname, data in entries:
            info = zipfile.ZipInfo(filename=arcname, date_time=FIXED_ZIP_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            zf.writestr(info, data)

    payload = SHEBANG + buf.getvalue()
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(payload)
    try:
        os.chmod(out_path, 0o755)  # noqa: S103 - executável .pyz portátil
    except OSError:
        pass

    digest = hashlib.sha256(payload).hexdigest()
    sidecar = out_path.with_name(f"{out_path.name}.sha256")
    sidecar.write_text(f"{digest}  {out_path.name}\n", encoding="utf-8")
    return out_path, sidecar, digest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Constrói cypheraudio.pyz executável e reproduzível (VOX)."
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT / "dist" / "cypheraudio.pyz",
        help="Caminho de saída do .pyz (padrão: dist/cypheraudio.pyz).",
    )
    args = parser.parse_args(argv)
    out_path, sidecar, digest = build_pyz(args.out)
    print(f"gerado: {out_path} ({out_path.stat().st_size} bytes)")
    print(f"sidecar: {sidecar}")
    print(f"sha256: {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
