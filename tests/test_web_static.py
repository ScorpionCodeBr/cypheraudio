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
            if ref.startswith("#"):  # in-page fragment (skip link)
                self.assertIn(f'id="{ref[1:]}"', self.html, ref)
                continue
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
        self.assertIn("system-ui", self.css)  # contemporary sans, system fonts only
        for aged in ("#f6f0e4", "#fbf7ec", "#fffdf6", "#f4ecdc", "Georgia"):
            self.assertNotIn(aged, self.css)  # no cream/beige/aged-paper palette
        self.assertNotIn("@font-face", self.css)

    def test_resume_never_saved_before_it_is_applied(self):
        # Regression: initial demo@0 state overwrote the saved demo
        # resume (position+speed) on every reload. saveResume must stay
        # inert until a work is loaded and its resume applied.
        self.assertIn(
            "if (!state.loaded || state.resumePending || "
            "state.applyingResume) return;", self.js)
        load_demo = self.js[self.js.index("function loadDemo"):]
        self.assertLess(load_demo.index("state.loaded = true;"),
                        load_demo.index("applyResume()"))
        load_file = self.js[self.js.index("function loadAudioFile"):]
        self.assertIn("state.resumePending = true;", load_file)
        apply_resume = self.js[self.js.index("function applyResume"):]
        self.assertLess(apply_resume.index("state.applyingResume = true;"),
                        apply_resume.index("setSpeed(nearest)"))
        self.assertLess(apply_resume.index("state.applyingResume = false;"),
                        apply_resume.index("saveResume(true);"))

    def test_demo_button_actually_plays(self):
        handler = self.js[self.js.index('els.demoBtn.addEventListener'):]
        self.assertLess(handler.index("loadDemo(false)"),
                        handler.index("play();"))

    def test_oversized_transcript_clears_input(self):
        # Otherwise reselecting the same file fires no change event.
        block = self.js[self.js.index("file.size > MAX_TRANSCRIPT_BYTES"):]
        self.assertLess(block.index('els.transcriptFile.value = "";'),
                        block.index("return;"))

    def test_skip_link_footer_and_time_labels(self):
        self.assertIn('<a class="skip-link" href="#player" '
                      'data-i18n="skip">', self.html)
        self.assertIn('id="player"', self.html)
        self.assertLess(self.html.index("</main>"),
                        self.html.index("<footer>"))
        self.assertEqual(self.js.count("skip:"), 2)  # pt + en
        self.assertEqual(self.js.count("demoPlaying:"), 2)
        self.assertIn('aria-label="Tempo atual: 0:00"', self.html)
        self.assertIn('aria-label="Duração total: 0:00"', self.html)
        self.assertIn('els.currentTime.setAttribute("aria-label", '
                      't("currentTime")', self.js)
        self.assertIn('els.totalTime.setAttribute("aria-label", '
                      't("totalTime")', self.js)

    def test_controls_row_fits_cheap_phones(self):
        # One nowrap row (big play stays centered) whose fixed widths
        # fit the card content box at 300/320/360/400px, targets >=48.
        self.assertIn(".controls{", self.css)
        self.assertRegex(self.css, r"\.controls\{[^}]*flex-wrap:nowrap")

        def px(pattern, text):
            m = re.search(pattern, text)
            return int(m.group(1)) if m else None

        # Cascade: base rules, then each max-width block that applies.
        blocks = [(10**9, self.css.split("@media")[0])]
        for m in re.finditer(r"@media \(max-width:(\d+)px\)\{(.*?)\n\}",
                             self.css, re.S):
            blocks.append((int(m.group(1)), m.group(2)))

        def value(selector, prop, width, pattern):
            found = None
            for max_w, text in blocks:
                if width > max_w:
                    continue
                for rule in re.finditer(
                        re.escape(selector) + r"\{([^}]*)\}", text):
                    v = px(pattern, rule.group(1))
                    if v is not None:
                        found = v
            return found

        for width in (300, 320, 360, 400):
            # A later main,.hero media rule overrides the base padding.
            main_pad = value("main,.hero", "padding-left", width,
                             r"padding-left:(\d+)px")
            if main_pad is None:
                main_pad = value("main", "padding", width,
                                 r"padding:0 (\d+)px")
            card_pad = value(".card", "padding", width, r"padding:(\d+)px")
            play = value(".play", "width", width, r"width:(\d+)px")
            ctl = value(".ctl", "width", width, r"width:(\d+)px")
            gap = value(".controls", "gap", width, r"gap:(\d+)px")
            self.assertTrue(all(v is not None for v in
                                (main_pad, card_pad, play, ctl, gap)),
                            (width, main_pad, card_pad, play, ctl, gap))
            content = width - 2 * main_pad - 2 * card_pad - 2  # borders
            row = 4 * ctl + play + 4 * gap
            self.assertLessEqual(row, content,
                                 f"{width}px: row {row} > content {content}")
            self.assertGreaterEqual(ctl, 48, width)
            self.assertGreaterEqual(play, 48, width)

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
