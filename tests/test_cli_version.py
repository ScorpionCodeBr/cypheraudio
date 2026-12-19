"""Testes unitários para a flag --version no CLI do CypherAudio (VOX)."""
from __future__ import annotations

import io
import unittest
from contextlib import redirect_stdout

from cypheraudio import __version__
from cypheraudio.cli import build_parser


class CliVersionTests(unittest.TestCase):
    def test_flag_version_exibe_versao_e_sai_com_zero(self) -> None:
        parser = build_parser()
        buf = io.StringIO()
        with redirect_stdout(buf), self.assertRaises(SystemExit) as ctx:
            parser.parse_args(["--version"])
        self.assertEqual(ctx.exception.code, 0)
        self.assertEqual(buf.getvalue().strip(), f"cypheraudio {__version__}")


if __name__ == "__main__":
    unittest.main()
