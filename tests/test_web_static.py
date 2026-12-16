"""Static checks for the offline web player (front 12: web/).

Reads the five web files only; no browser, no network. Guards the
cheap-phone, zero-external-request contract from docs/spec-v1.md.
"""

import json
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
FILES = ["index.html", "app.js", "style.css", "manifest.webmanifest", "sw.js"]
PAYLOAD_BUDGET = 120 * 1024  # cheap-phone budget for the whole player


def read(name):
    return (WEB / name).read_text(encoding="utf-8")


class TestWebStatic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = {name: read(name) for name in FILES}
        cls.html = cls.text["index.html"]
        cls.js = cls.text["app.js"]
        cls.css = cls.text["style.css"]

    def test_all_five_files_exist_and_nonempty(self):
        for name in FILES:
            self.assertTrue((WEB / name).is_file(), name)
            self.assertGreater(len(self.text[name].strip()), 0, name)

    def test_no_external_urls_anywhere(self):
        for name, content in self.text.items():
            self.assertNotRegex(content, r"https?://", name)
            self.assertNotRegex(content, r"(?:src|href)\s*=\s*[\"']//", name)
            self.assertNotIn("@import", content, name)
            self.assertNotRegex(content, r"url\(\s*[\"']?(?!data:)", name)

    def test_no_external_assets_referenced(self):
        # Only the player's own relative files may be linked/loaded.
        for ref in re.findall(r"(?:src|href)=\"([^\"]+)\"", self.html):
            self.assertIn(ref, {"style.css", "app.js", "manifest.webmanifest",
                                "icon-192.png"}, ref)

    def test_required_element_ids(self):
        for element_id in [
            "playBtn", "seekBar", "speedSelect", "chapterList",
            "transcriptList", "transcriptSearch", "audioFile",
            "transcriptFile", "demoBtn", "bookmarkBtn", "bookmarkList",
            "currentTime", "totalTime", "workTitle", "status",
            "langPt", "langEn", "prevChapterBtn", "nextChapterBtn",
            "backBtn", "forwardBtn", "audioEl",
        ]:
            self.assertIn(f'id="{element_id}"', self.html, element_id)

    def test_aria_labels_present(self):
        for label in [
            'aria-label="Tocar"',
            'aria-label="Posição na obra"',
            'aria-label="Velocidade de reprodução"',
            'aria-label="Buscar na transcrição"',
            'aria-label="Capítulo anterior"',
            'aria-label="Próximo capítulo"',
            'aria-label="Marcar este ponto"',
            'aria-live="polite"',
        ]:
            self.assertIn(label, self.html, label)
        # Play/pause label is swapped at runtime for both languages.
        self.assertIn('setAttribute("aria-label"', self.js)

    def test_slogan_and_sister_line_visible(self):
        self.assertIn("conhecimento que ninguém pode calar", self.html)
        self.assertIn("LIV guarda", self.html)
        self.assertIn("VOX fala", self.html)

    def test_portuguese_first_with_english_toggle(self):
        self.assertIn('<html lang="pt-BR">', self.html)
        self.assertIn('id="langPt"', self.html)
        self.assertIn('id="langEn"', self.html)
        self.assertIn("knowledge no one can silence", self.js)

    def test_speed_options_half_to_triple(self):
        for value in ["0.5", "0.75", "1", "1.25", "1.5", "1.75", "2", "2.5", "3"]:
            self.assertIn(f'<option value="{value}"', self.html, value)

    def test_resume_and_bookmarks_in_localstorage_per_work(self):
        self.assertIn("localStorage.setItem(resumeKey()", self.js)
        self.assertIn("localStorage.getItem(resumeKey()", self.js)
        self.assertIn('"vox:resume:" + state.workId', self.js)
        self.assertIn('"vox:bookmarks:" + state.workId', self.js)

    def test_demo_mode_uses_webaudio_oscillator(self):
        self.assertIn("AudioContext", self.js)
        self.assertIn("createOscillator", self.js)
        self.assertIn("DEMO_CHAPTERS", self.js)

    def test_local_file_and_transcript_pickers(self):
        self.assertIn('type="file"', self.html)
        self.assertIn("audio/*", self.html)
        self.assertIn(".vtt", self.html)
        self.assertIn("createObjectURL", self.js)
        self.assertIn("parseTranscript", self.js)
        self.assertIn("-->", self.js)  # WebVTT cue timing

    def test_keyboard_shortcuts(self):
        for key in ['" "', '"ArrowLeft"', '"ArrowRight"', '"ArrowUp"', '"ArrowDown"']:
            self.assertIn(key, self.js, key)

    def test_accessibility_and_low_end_css(self):
        self.assertIn("prefers-reduced-motion", self.css)
        self.assertIn("min-height:52px", self.css)  # touch targets >= 48px
        self.assertIn("min-height:48px", self.css)
        self.assertIn("@media (max-width:380px)", self.css)  # 320px phones
        self.assertIn("Georgia", self.css)  # serif display, system fonts only
        self.assertNotIn("@font-face", self.css)

    def test_manifest_valid_and_installable_shape(self):
        manifest = json.loads(self.text["manifest.webmanifest"])
        self.assertEqual(manifest["name"], "CypherAudio VOX")
        self.assertEqual(manifest["short_name"], "VOX")
        self.assertEqual(manifest["display"], "standalone")
        self.assertIn("theme_color", manifest)
        self.assertIn("background_color", manifest)
        self.assertEqual(manifest["start_url"], "index.html")
        icons = {icon["sizes"]: icon["src"] for icon in manifest["icons"]}
        self.assertEqual(icons, {"192x192": "icon-192.png",
                                 "512x512": "icon-512.png"})
        for src in icons.values():
            self.assertTrue((WEB / src).is_file(), src)

    def test_service_worker_cache_first_versioned(self):
        sw = self.text["sw.js"]
        self.assertRegex(sw, r'CACHE_NAME\s*=\s*"cypheraudio-vox-v\d+"')
        for name in FILES:
            self.assertIn(f'"{name}"', sw, name)
        self.assertIn("cache.addAll(FILES)", sw)
        self.assertIn("caches.match", sw)  # cache-first lookup

    def test_total_payload_under_cheap_phone_budget(self):
        total = sum((WEB / name).stat().st_size for name in FILES)
        total += sum((WEB / f"icon-{s}.png").stat().st_size
                     for s in (192, 512))
        self.assertLess(total, PAYLOAD_BUDGET, f"web payload is {total} bytes")


if __name__ == "__main__":
    unittest.main()
