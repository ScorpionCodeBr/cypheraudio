"""The first visit tells the truth (cycle 56, hidden clients).

The page sold a populated network that does not exist, hid the
Windows requirements, prepared the person for SmartScreen but not
for the browser warning that comes first, said the hash "must be
equal" without noting PowerShell prints capitals, never mentioned
manual updates, and shared links arrived bare. Honesty is the
product here: the network connects devices that run VOX, with no
crowd yet, in both languages and in the static page.
"""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "site/index.html").read_text(encoding="utf-8")
APP = (ROOT / "site/app.js").read_text(encoding="utf-8")


class HonestFirstVisit(unittest.TestCase):
    def test_no_populated_network_is_sold(self):
        for text in (HTML, APP):
            self.assertNotIn("descentralizado e colaborativo", text)
            self.assertNotIn("com as prateleiras de outras pessoas, só existe", text)
            self.assertIn("ainda não há uma multidão ligada nela", text)
            self.assertIn("liga aparelhos que têm o VOX", text)
        self.assertIn("there is no crowd on it yet", APP)
        self.assertIn("with no crowd yet", APP)

    def test_requirements_before_the_download(self):
        for text in (HTML, APP):
            self.assertIn("Windows 10 e 11 de 64 bits", text)
            self.assertIn("No Mac, no Linux e no celular", text)
        self.assertIn("64-bit Windows 10 and 11", APP)

    def test_the_first_warning_and_the_hash_case(self):
        for text in (HTML, APP):
            self.assertIn("não é baixado com frequência", text)
            self.assertIn("escolha manter o download", text)
            self.assertIn("maiúsculas e minúsculas tanto faz", text)
            self.assertIn("SmartScreen", text)
        self.assertIn("not commonly downloaded", APP)
        self.assertIn("upper or lower case makes no difference", APP)

    def test_manual_update_and_the_light_version_on_the_phone(self):
        for text in (HTML, APP):
            self.assertIn("Não há atualização automática", text)
            self.assertIn("instale por cima", text)
            self.assertIn("escolha “Leve” na prateleira", text)
        self.assertIn("no automatic update", APP)
        self.assertIn("choose “Light” on the shelf", APP)

    def test_shared_links_and_no_javascript(self):
        self.assertIn('property="og:title"', HTML)
        self.assertIn('property="og:description"', HTML)
        self.assertIn("conhecimento que ninguém pode calar", HTML)
        self.assertIn("<noscript>", HTML)
        self.assertIn("precisa do JavaScript ligado", HTML)
        # The preview image is a file the site really carries, and no
        # meta tag is a request the page itself makes.
        self.assertTrue((ROOT / "site/icon-512.png").is_file())


if __name__ == "__main__":
    unittest.main()
