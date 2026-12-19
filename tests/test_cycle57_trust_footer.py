"""Trust within reach before "Run anyway" (cycle 56 hidden clients, H2).

The public page asked a person to click through the SmartScreen
warning on an unsigned .exe while offering no source code, no
license, no manual and never saying the program is free -- exactly
the pattern people are taught to refuse, although the repository is
public, MIT and has a manual in both languages. A small footer now
carries those links plus the true promise (free, no account, no
tracking).

Decision, made consciously: the same footer rides inside the
installed app. These are plain <a> links a person may choose to
open, exactly like the official-site link the installed page already
carried -- never a request the page makes, which still fetches only
its own shelf.json and, installed, its own loopback API. Stripping
them inside the app would remove the manual from the one place a
person already running VOX would look for it. New tab with noopener,
so opening one never stops the music.

The exemption from the zero-external rule is exact, not a domain:
the tests below enumerate every absolute URL in the shell and pin
the set, and prove a neighbouring path or any other address fails.
"""

import re
from html.parser import HTMLParser
from pathlib import Path

from cypheraudio import winpackage

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
REPO = "https://github.com/ScorpionCodeBr/cypheraudio"
FOOTER_URLS = {
    REPO,
    REPO + "/blob/main/docs/manual.pt-BR.md",
    REPO + "/blob/main/docs/manual.md",
    REPO + "/blob/main/LICENSE",
}
# Every absolute URL the shell may contain, whole and named: the
# official site (installed-app link and share-preview address), its
# share-preview icon, and the footer's four. Nothing else, no other
# path under any of them.
ALLOWED_URLS = FOOTER_URLS | {
    "https://scorpioncodebr.github.io/cypheraudio/",
    "https://scorpioncodebr.github.io/cypheraudio/icon-512.png",
}
SHELL_CODE = ("index.html", "app.js", "style.css", "sw.js",
              "manifest.webmanifest")
URL = re.compile(r"https?://[^\s\"'`)<]+")


def _urls(text):
    return set(URL.findall(text))


def _html():
    return (SITE / "index.html").read_text(encoding="utf-8")


class _Anchors(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_footer = 0
        self.footer_links = []
        self.resources = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "footer":
            self.in_footer += 1
        if tag == "a" and self.in_footer:
            self.footer_links.append(a)
        if tag in ("script", "img") and a.get("src"):
            self.resources.append(a["src"])
        if tag == "link" and a.get("href"):
            self.resources.append(a["href"])

    def handle_endtag(self, tag):
        if tag == "footer":
            self.in_footer -= 1


def _parsed(html=None):
    parser = _Anchors()
    parser.feed(_html() if html is None else html)
    return parser


def test_the_shells_absolute_urls_are_exactly_the_named_set():
    found = set()
    for name in SHELL_CODE:
        found |= _urls((SITE / name).read_text(encoding="utf-8"))
    assert found == ALLOWED_URLS, sorted(found ^ ALLOWED_URLS)


def test_the_exemption_admits_no_neighbour_and_no_stranger():
    # The gate above is only worth having if it bites: a different
    # path in the same repository, plain http, or any other server
    # must all break the equality, not ride in under a domain.
    html = _html()
    for intruder in (REPO + "/blob/main/SECURITY.md",
                     REPO.replace("https://", "http://"),
                     "https://scorpioncodebr.github.io/other/",
                     "https://tracker.example/pixel.gif"):
        assert _urls(html + f'<a href="{intruder}">x</a>') \
            != _urls(html), intruder
        assert intruder not in ALLOWED_URLS


def test_footer_links_are_real_files_opened_by_choice_in_a_new_tab():
    links = _parsed().footer_links
    assert {a["href"] for a in links} == FOOTER_URLS
    assert len(links) == 4
    for a in links:
        # A new tab protects the music that is playing; noopener
        # keeps the opened page from reaching back into this one.
        assert a.get("target") == "_blank", a
        assert a.get("rel") == "noopener", a
    # The named paths are files this repository really carries, and
    # the license really is the MIT the footer claims.
    for rel in ("docs/manual.pt-BR.md", "docs/manual.md", "LICENSE"):
        assert (ROOT / rel).is_file(), rel
    assert (ROOT / "LICENSE").read_text(
        encoding="utf-8").startswith("MIT License")


def test_nothing_the_page_loads_comes_from_elsewhere():
    # Links a person chooses are not requests; what the page itself
    # loads -- script, style, icons, manifest -- stays its own.
    for ref in _parsed().resources:
        assert not ref.lower().startswith(("http://", "https://", "//")), ref
    css = (SITE / "style.css").read_text(encoding="utf-8")
    assert "@import" not in css and not _urls(css)


def test_the_promise_is_said_in_both_languages_and_matches_the_page():
    js = (SITE / "app.js").read_text(encoding="utf-8")
    pt = js.split("  pt: {", 1)[1].split("\n  en: {", 1)[0]
    en = js.split("\n  en: {", 1)[1].split("\n};", 1)[0]
    html = _html()
    for key in ("footFree", "footSource", "footLicense", "footNote"):
        assert f'data-i18n="{key}"' in html, key
        assert re.search(rf"\b{key}: \"", pt), ("pt", key)
        assert re.search(rf"\b{key}: \"", en), ("en", key)
    # Portuguese first, static text and dictionary the same words, so
    # the footer is right before any script runs and after it does.
    for words in ("grátis · sem conta · sem rastreamento", "Código-fonte",
                  "Licença MIT",
                  "Por si só, esta página não chama nenhum outro "
                  "servidor: os links acima só abrem, numa aba nova, "
                  "se você escolher."):
        assert words in html and words in pt, words
    assert "free · no account · no tracking" in en
    assert "On its own, this page calls no other server" in en


def test_each_language_gets_its_own_manual_without_new_script():
    html = _html()
    css = (SITE / "style.css").read_text(encoding="utf-8")
    js = (SITE / "app.js").read_text(encoding="utf-8")
    assert f'class="foot-pt" href="{REPO}/blob/main/docs/' \
        'manual.pt-BR.md"' in html
    assert f'class="foot-en" href="{REPO}/blob/main/docs/manual.md"' in html
    # applyLang already stamps the language on <html>; the stylesheet
    # shows exactly one manual, so no link logic was added anywhere.
    assert 'document.documentElement.lang = lang === "pt" ? "pt-BR" : "en"' in js
    assert "html[lang=en] .foot-pt,html:not([lang=en]) .foot-en" \
        "{display:none}" in css


def test_the_installed_app_keeps_the_footer_by_decision():
    installed = winpackage.installed_index(_html(), "9.9.9")
    assert installed.count('<footer class="site-foot">') == 1
    assert {a["href"] for a in _parsed(installed).footer_links} \
        == FOOTER_URLS
    # And the payload page gains no other absolute address than the
    # official site it already carried.
    assert _urls(installed) == ALLOWED_URLS
    assert "download/CypherAudio-Setup" not in installed


def test_footer_fits_a_cheap_phone_and_keeps_real_targets():
    css = (SITE / "style.css").read_text(encoding="utf-8")
    block = css[css.index(".site-foot{"):]
    # Same column as the page, links that wrap instead of overflowing
    # 360px, no fixed width anywhere in the footer, 44px targets.
    assert "max-width:1060px" in block
    assert re.search(r"\.foot-links\{[^}]*flex-wrap:wrap", block)
    assert re.search(r"\.foot-links a\{[^}]*min-height:44px", block)
    assert not re.search(r"(?<![-\w])width:\d+px", block)
    # The site's own colours only: clean ground, brass as the accent
    # the links already wear, no cream or beige introduced here.
    assert not re.search(r"#[0-9a-f]{6}", block)
    assert html_footer_after_main()


def html_footer_after_main():
    html = _html()
    return html.index("</main>") < html.index('<footer class="site-foot">') \
        < html.index('id="player"')
