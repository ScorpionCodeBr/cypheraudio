"""sync-plan: the selective-sync policy reaches a real surface.

Until this command, cypheraudio.sync_policy was a library only its
own unit tests imported -- invisible depth. These tests run the CLI
the way a person does, on signed catalogs built the way the other
CLI tests build them, and pin: selection with reasons, the plan
hash matching the library's own oracle (not a reimplementation),
forged catalogs refused, and bad limits refused in plain words.
"""
from __future__ import annotations

import contextlib
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from cypheraudio.catalog import CatalogEntry, SignedCatalog
from cypheraudio.cli import main
from cypheraudio.signing import generate_keypair
from cypheraudio.sync_policy import SyncPolicy, select_works


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


def _entry(ch, title, lang, size, chapters):
    digest = ch * 64
    return CatalogEntry(
        work_id=digest, title=title, author="Autor", language=lang,
        license="public-domain", total_size_bytes=size,
        chapter_count=chapters, manifest_hash=digest)


class SyncPlanCliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.entries = [
            _entry("a", "Pequeno PT", "pt-BR", 1000, 2),
            _entry("b", "Medio PT", "pt-BR", 2500, 4),
            _entry("d", "English Talk", "en", 500, 1),
        ]
        private, public = generate_keypair(bytes(range(32)))
        catalog = SignedCatalog(
            curator_name="A Curator",
            public_key=public,
            entries=self.entries)
        catalog.sign(private)
        self.path = Path(self.tmp.name) / "catalog.json"
        self.path.write_text(json.dumps(catalog.to_dict()),
                             encoding="utf-8")

    def test_plan_selects_skips_and_names_the_hash(self):
        code, out, err = run_cli(
            "sync-plan", str(self.path), "--language", "pt-BR",
            "--max-total-bytes", "3000")
        self.assertEqual(code, 0, err)
        self.assertIn("signature OK", out)
        self.assertIn("Pequeno PT", out)
        self.assertIn("skipped: Medio PT", out)
        self.assertIn("over the total budget", out)
        self.assertIn("skipped: English Talk", out)
        self.assertIn("another language", out)
        self.assertIn("1 work(s) selected", out)
        oracle = select_works(self.entries, SyncPolicy(
            languages=("pt-BR",), max_total_bytes=3000))
        self.assertIn(f"plan sha256: {oracle['sha256']}", out)

    def test_no_filters_selects_everything(self):
        code, out, err = run_cli("sync-plan", str(self.path))
        self.assertEqual(code, 0, err)
        self.assertIn("3 work(s) selected", out)
        self.assertNotIn("skipped:", out)

    def test_forged_catalog_is_refused(self):
        data = json.loads(self.path.read_text(encoding="utf-8"))
        data["entries"][0]["title"] = "Forged Title"
        forged = Path(self.tmp.name) / "forged.json"
        forged.write_text(json.dumps(data), encoding="utf-8")
        code, out, err = run_cli("sync-plan", str(forged))
        self.assertEqual(code, 1)
        self.assertIn("signature does not verify", err)
        self.assertNotIn("Forged Title", out)

    def test_negative_limit_is_a_plain_error(self):
        code, _out, err = run_cli(
            "sync-plan", str(self.path), "--max-work-bytes", "-5")
        self.assertEqual(code, 1)
        self.assertIn("max_work_bytes", err)


if __name__ == "__main__":
    unittest.main()
