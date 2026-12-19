"""Testes unitários para packaging/build_pyz.py e cypheraudio.release_check."""
from __future__ import annotations

import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from cypheraudio import __version__
from cypheraudio.release_check import check_release_manifest, parse_version

ROOT = Path(__file__).resolve().parent.parent


class VoxPyzAndReleaseCheckTests(unittest.TestCase):
    def test_build_pyz_deterministico_e_executavel(self) -> None:
        script = ROOT / "packaging" / "build_pyz.py"
        with tempfile.TemporaryDirectory() as tmp:
            p1 = Path(tmp) / "a" / "cypheraudio.pyz"
            p2 = Path(tmp) / "b" / "cypheraudio.pyz"
            subprocess.run([sys.executable, str(script), "--out", str(p1)], check=True, capture_output=True)
            subprocess.run([sys.executable, str(script), "--out", str(p2)], check=True, capture_output=True)

            b1, b2 = p1.read_bytes(), p2.read_bytes()
            self.assertEqual(b1, b2)
            digest = hashlib.sha256(b1).hexdigest()
            sidecar = p1.with_name("cypheraudio.pyz.sha256").read_text(encoding="utf-8")
            self.assertEqual(sidecar, f"{digest}  cypheraudio.pyz\n")

            res = subprocess.run([sys.executable, str(p1), "--help"], check=True, capture_output=True, text=True)
            self.assertIn("cypheraudio", res.stdout)

    def test_release_check_compara_versao_e_sha256(self) -> None:
        self.assertEqual(parse_version("v1.6.48"), (1, 6, 48))
        with tempfile.TemporaryDirectory() as tmp:
            art = Path(tmp) / "app.pyz"
            data = b"conteudo-teste-vox"
            art.write_bytes(data)
            good_sha = hashlib.sha256(data).hexdigest()

            res_ok = check_release_manifest(
                {"version": "9.9.9", "artifacts": {"app.pyz": good_sha}},
                installed_version=__version__,
                artifact_path=art,
            )
            self.assertTrue(res_ok["update_available"])
            self.assertTrue(res_ok["artifact_ok"])

            res_bad = check_release_manifest(
                {"version": __version__, "artifacts": {"app.pyz": "0" * 64}},
                installed_version=__version__,
                artifact_path=art,
            )
            self.assertFalse(res_bad["update_available"])
            self.assertFalse(res_bad["artifact_ok"])

        with self.assertRaises(ValueError):
            parse_version("abc")


if __name__ == "__main__":
    unittest.main()
