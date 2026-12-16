"""Accessibility verification for the VOX web player (slice 16).

Static, stdlib-only checks over web/index.html, web/style.css and web/app.js:
language/viewport, accessible names, live regions, focus visibility, touch
targets, WCAG contrast (computed with the relative-luminance formula as an
independent oracle), reduced motion, tabindex, heading order and the
visually-hidden technique. No browser, no network.
"""

import re
import unittest
from html.parser import HTMLParser
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
HTML = (WEB / "index.html").read_text(encoding="utf-8")
CSS = (WEB / "style.css").read_text(encoding="utf-8")
JS = (WEB / "app.js").read_text(encoding="utf-8")

VOID = {"meta", "link", "input", "br", "hr", "img", "source"}


class Element:
    def __init__(self, tag, attrs):
        self.tag = tag
        self.attrs = dict(attrs)
        self.text_parts = []
        self.children = []

    @property
    def text(self):
        parts = list(self.text_parts)
        for child in self.children:
            parts.append(child.text)
        return "".join(parts)

    def describe(self):
        ident = self.attrs.get("id")
        return f"<{self.tag}#{ident}>" if ident else f"<{self.tag}>"


class DomParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Element("document", [])
        self.stack = [self.root]
        self.elements = []  # document order

    def handle_starttag(self, tag, attrs):
        el = Element(tag, attrs)
        self.stack[-1].children.append(el)
        self.elements.append(el)
        if tag not in VOID:
            self.stack.append(el)

    def handle_startendtag(self, tag, attrs):
        el = Element(tag, attrs)
        self.stack[-1].children.append(el)
        self.elements.append(el)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        self.stack[-1].text_parts.append(data)


def parse_dom():
    parser = DomParser()
    parser.feed(HTML)
    return parser.elements


ELEMENTS = parse_dom()
BY_ID = {}
for _el in ELEMENTS:
    if "id" in _el.attrs:
        BY_ID.setdefault(_el.attrs["id"], []).append(_el)


def first(tag):
    return next(el for el in ELEMENTS if el.tag == tag)


# --------------------------------------------------------------------------
# Minimal CSS rule parser: yields (media_context, selector, {prop: value}).
# --------------------------------------------------------------------------

def parse_css(css):
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    rules = []

    def walk(text, media):
        i = 0
        while i < len(text):
            brace = text.find("{", i)
            if brace == -1:
                return
            prelude = text[i:brace].strip()
            depth, j = 1, brace + 1
            while j < len(text) and depth:
                if text[j] == "{":
                    depth += 1
                elif text[j] == "}":
                    depth -= 1
                j += 1
            body = text[brace + 1:j - 1]
            if prelude.startswith("@media"):
                walk(body, prelude)
            elif prelude.startswith("@"):
                pass  # @keyframes etc.: not style rules
            elif prelude:
                decls = {}
                for chunk in body.split(";"):
                    if ":" in chunk:
                        prop, value = chunk.split(":", 1)
                        decls[prop.strip()] = value.strip()
                for selector in prelude.split(","):
                    rules.append((media, selector.strip(), decls))
            i = j

    walk(css, None)
    return rules


RULES = parse_css(CSS)
VARS = {}
for _media, _sel, _decls in RULES:
    if _sel == ":root":
        VARS.update({k: v for k, v in _decls.items() if k.startswith("--")})


def decl(selector, prop, media=None):
    """Last declared value of prop for an exact selector (base rules only
    unless a media context is given)."""
    value = None
    for rule_media, sel, decls in RULES:
        if sel == selector and rule_media == media and prop in decls:
            value = decls[prop]
    return value


def resolve(value):
    """Resolve var(--x) references against :root."""
    if value is None:
        return None
    return re.sub(r"var\((--[\w-]+)\)",
                  lambda m: VARS.get(m.group(1), m.group(0)), value)


def hex_colors(value):
    return re.findall(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b", resolve(value) or "")


# --------------------------------------------------------------------------
# WCAG 2.x contrast oracle (relative luminance, sRGB).
# --------------------------------------------------------------------------

def _linear(channel):
    c = channel / 255.0
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def luminance(hex_color):
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _linear(r) + 0.7152 * _linear(g) + 0.0722 * _linear(b)


def contrast(fg, bg):
    l1, l2 = luminance(fg), luminance(bg)
    lighter, darker = max(l1, l2), min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


class DocumentBasicsTest(unittest.TestCase):
    def test_html_lang_is_pt_br(self):
        self.assertEqual(first("html").attrs.get("lang"), "pt-BR")

    def test_js_keeps_lang_attribute_in_sync(self):
        # Switching UI language must update <html lang> for screen readers.
        self.assertIn("document.documentElement.lang", JS)
        self.assertIn('"pt-BR"', JS)

    def test_charset_and_title(self):
        metas = [el for el in ELEMENTS if el.tag == "meta"]
        self.assertTrue(any(m.attrs.get("charset", "").lower() == "utf-8"
                            for m in metas))
        self.assertTrue(first("title").text.strip())

    def test_viewport_present_and_zoom_not_disabled(self):
        viewport = next(el for el in ELEMENTS
                        if el.tag == "meta" and el.attrs.get("name") == "viewport")
        content = viewport.attrs.get("content", "")
        self.assertIn("width=device-width", content)
        self.assertNotIn("user-scalable=no", content)
        match = re.search(r"maximum-scale=([\d.]+)", content)
        if match:
            self.assertGreaterEqual(float(match.group(1)), 2.0,
                                    "maximum-scale must allow 200% zoom")

    def test_ids_are_unique(self):
        dupes = {i: len(els) for i, els in BY_ID.items() if len(els) > 1}
        self.assertEqual(dupes, {})


class AccessibleNameTest(unittest.TestCase):
    def label_text_for(self, el):
        ident = el.attrs.get("id")
        if not ident:
            return ""
        return " ".join(lab.text.strip() for lab in ELEMENTS
                        if lab.tag == "label" and lab.attrs.get("for") == ident)

    def accessible_name(self, el):
        if el.attrs.get("aria-label", "").strip():
            return el.attrs["aria-label"].strip()
        labelledby = el.attrs.get("aria-labelledby", "").split()
        if labelledby:
            return " ".join(BY_ID[i][0].text.strip()
                            for i in labelledby if i in BY_ID).strip()
        label = self.label_text_for(el)
        if label:
            return label
        # Visible text counts only if it contains a letter or digit;
        # a bare glyph (▶, ⏮, ★) is not a name.
        text = el.text.strip()
        return text if re.search(r"[0-9A-Za-zÀ-ÿ]", text) else ""

    def test_every_button_input_select_has_accessible_name(self):
        controls = [el for el in ELEMENTS
                    if el.tag in ("button", "input", "select", "textarea")]
        self.assertGreater(len(controls), 10)  # sanity: parser saw the page
        unnamed = [el.describe() for el in controls
                   if not self.accessible_name(el)]
        self.assertEqual(unnamed, [],
                         f"controls without accessible name: {unnamed}")

    def test_placeholder_is_not_the_only_name(self):
        for el in ELEMENTS:
            if el.tag == "input" and el.attrs.get("placeholder"):
                self.assertTrue(
                    el.attrs.get("aria-label", "").strip()
                    or self.label_text_for(el),
                    f"{el.describe()} relies on placeholder alone")

    def test_label_for_targets_exist(self):
        for lab in (el for el in ELEMENTS if el.tag == "label"):
            target = lab.attrs.get("for")
            if target:
                self.assertIn(target, BY_ID,
                              f"label for={target!r} has no target")

    def test_aria_labelledby_targets_exist(self):
        for el in ELEMENTS:
            for target in el.attrs.get("aria-labelledby", "").split():
                self.assertIn(target, BY_ID,
                              f"{el.describe()} aria-labelledby={target!r} dangling")

    def test_aria_label_only_where_it_can_be_announced(self):
        # aria-label on a generic element (span/p/div without a role) is
        # ignored by assistive technology: the name is never announced.
        offenders = []
        for el in ELEMENTS:
            if not el.attrs.get("aria-label", "").strip():
                continue
            interactive = el.tag in ("button", "input", "select", "textarea", "a")
            if not interactive and "role" not in el.attrs:
                offenders.append(
                    f"{el.describe()} aria-label={el.attrs['aria-label']!r}")
        self.assertEqual(offenders, [],
                         "aria-label on generic elements (ignored by AT): "
                         + "; ".join(offenders))

    def test_dynamically_created_buttons_get_aria_labels(self):
        created = re.findall(r'var (\w+) = document\.createElement\("button"\)', JS)
        self.assertGreaterEqual(len(created), 4)  # chapter/bookmark/cue/...
        for var in created:
            self.assertRegex(
                JS, rf'{var}\.setAttribute\("aria-label"',
                f"dynamically created button {var!r} gets no aria-label")

    def test_seek_slider_announces_position_as_time(self):
        # The range runs 0..1000; without aria-valuetext a screen reader
        # announces a meaningless number instead of the minute.
        seek = BY_ID["seekBar"][0]
        self.assertTrue(
            seek.attrs.get("aria-valuetext", "").strip()
            or "aria-valuetext" in JS,
            "seek slider has no aria-valuetext (static or set from JS); "
            "its 0-1000 value is announced raw")

    def test_current_chapter_and_cue_not_indicated_by_color_alone(self):
        # .is-current is a visual class; the current item must also be
        # exposed programmatically (aria-current) for non-visual users.
        self.assertIn("is-current", JS)  # sanity: feature exists
        self.assertTrue("aria-current" in JS,
                        "current chapter/cue is marked only with the "
                        "is-current CSS class; no aria-current is set")


class LiveRegionTest(unittest.TestCase):
    def test_status_and_transcript_count_are_polite_live_regions(self):
        for ident in ("status", "transcriptCount"):
            el = BY_ID[ident][0]
            self.assertEqual(el.attrs.get("aria-live"), "polite", ident)
            self.assertEqual(el.attrs.get("role"), "status", ident)

    def test_live_regions_exist_in_initial_html(self):
        # Live regions injected later are unreliable; both must be in the
        # served markup (the parser only sees initial HTML).
        live = [el for el in ELEMENTS if "aria-live" in el.attrs]
        self.assertGreaterEqual(len(live), 2)
        for el in live:
            self.assertIn(el.attrs["aria-live"], ("polite", "assertive", "off"))

    def test_js_writes_into_the_live_regions(self):
        self.assertRegex(JS, r"els\.status\.textContent\s*=")
        self.assertRegex(JS, r"els\.transcriptCount\.textContent\s*=")


class FocusTest(unittest.TestCase):
    def test_focus_visible_outline_is_declared_and_strong(self):
        outline = decl(":focus-visible", "outline")
        self.assertIsNotNone(outline, "no :focus-visible outline rule")
        match = re.match(r"(\d+(?:\.\d+)?)px\s+solid\s+(.+)", outline)
        self.assertIsNotNone(match, f"unexpected outline: {outline!r}")
        self.assertGreaterEqual(float(match.group(1)), 2.0)
        self.assertNotIn("transparent", match.group(2))

    def test_focus_outline_never_removed(self):
        for _media, selector, decls in RULES:
            if ":focus" in selector and "outline" in decls:
                self.assertNotRegex(decls["outline"], r"^(none|0)\b",
                                    f"{selector} removes the focus outline")

    def test_visually_hidden_file_inputs_have_visible_focus_proxy(self):
        # The file inputs are 1px clipped (.visually-hidden) but remain
        # keyboard-focusable: tabbing to one must show focus somewhere,
        # e.g. styling the associated label via :focus-visible/:focus-within
        # or expanding the input itself on focus.
        hidden_inputs = [el for el in ELEMENTS if el.tag == "input"
                         and "visually-hidden" in el.attrs.get("class", "")]
        self.assertTrue(hidden_inputs, "expected visually-hidden file inputs")
        proxy = [sel for _m, sel, _d in RULES
                 if (":focus" in sel and ("label" in sel or "file-btn" in sel
                                          or "visually-hidden" in sel))]
        self.assertTrue(
            proxy,
            "visually-hidden file inputs "
            f"{[el.describe() for el in hidden_inputs]} are focusable but "
            "no CSS rule shows focus on their label (or on the input), so "
            "keyboard focus lands invisibly")


class TouchTargetTest(unittest.TestCase):
    # Selectors that style interactive elements (static or JS-created).
    INTERACTIVE = [".lang-btn", ".ctl", ".play", ".btn", ".file-btn", "select",
                   'input[type="range"]', 'input[type="search"]',
                   ".chapter-btn", ".bookmark-jump", ".bookmark-del", ".cue"]

    def test_declared_target_sizes_at_least_44px(self):
        problems = []
        for media, selector, decls in RULES:
            if selector not in self.INTERACTIVE:
                continue
            for prop in ("min-height", "height", "min-width", "width"):
                value = decls.get(prop, "")
                match = re.fullmatch(r"(\d+(?:\.\d+)?)px", value)
                if match and float(match.group(1)) < 44:
                    problems.append(
                        f"{selector} {prop}:{value}"
                        + (f" in {media}" if media else ""))
        self.assertEqual(problems, [],
                         "touch targets below 44px: " + "; ".join(problems))

    def test_every_interactive_selector_declares_a_44px_height(self):
        for selector in self.INTERACTIVE:
            heights = [decls[p] for _m, sel, decls in RULES if sel == selector
                       for p in ("min-height", "height") if p in decls]
            ok = any(re.fullmatch(r"(\d+(?:\.\d+)?)px", h)
                     and float(h[:-2]) >= 44 for h in heights)
            # .file-btn is a label styled through .btn; accept that pairing.
            if selector == ".file-btn":
                ok = ok or any(
                    float(decls["min-height"][:-2]) >= 44
                    for _m, sel, decls in RULES
                    if sel == ".btn" and "min-height" in decls)
            self.assertTrue(ok, f"{selector} declares no height >= 44px "
                                f"(found: {heights})")


class ContrastTest(unittest.TestCase):
    def test_oracle_sanity(self):
        self.assertAlmostEqual(contrast("#000000", "#ffffff"), 21.0, places=6)
        self.assertAlmostEqual(contrast("#eda63f", "#eda63f"), 1.0, places=6)

    def assert_pair(self, label, fg_value, bg_values, minimum=4.5):
        fg = hex_colors(fg_value)
        self.assertTrue(fg, f"{label}: no foreground color in {fg_value!r}")
        backgrounds = []
        for bg in bg_values:
            backgrounds.extend(hex_colors(bg))
        self.assertTrue(backgrounds, f"{label}: no background in {bg_values!r}")
        for bg in backgrounds:  # every gradient stop must pass
            ratio = contrast(fg[0], bg)
            self.assertGreaterEqual(
                ratio, minimum,
                f"{label}: {fg[0]} on {bg} = {ratio:.2f}:1 (< {minimum}:1)")

    def test_text_contrast_pairs(self):
        card = decl(".card", "background")          # gradient stops
        body_bg = decl("body", "background")        # hero sits on this
        ink = VARS["--ink"]
        pairs = [
            ("body text", decl("body", "color"), [body_bg]),
            ("h1 slogan", decl("h1", "color"), [body_bg]),
            ("brand VOX (large)", decl(".brand", "color"), [body_bg], 3.0),
            ("sister line", decl(".sister", "color"), [body_bg]),
            ("language button", decl(".lang-btn", "color"), [body_bg]),
            ("language button active", decl(".lang-btn.is-active", "color"),
             [decl(".lang-btn.is-active", "background")]),
            ("eyebrow", decl(".eyebrow", "color"), [card]),
            ("chapter now / muted / hint", decl(".muted", "color"), [card, ink]),
            ("status", decl(".status", "color"), [card]),
            ("time labels", decl(".time", "color"), [card]),
            ("control buttons", decl(".ctl", "color"),
             [decl(".ctl", "background")]),
            ("skip buttons", decl(".ctl-text", "color"),
             [decl(".ctl", "background")]),
            ("play button (large glyph)", decl(".play", "color"),
             [decl(".play", "background")], 3.0),
            ("speed select", decl("select", "color"),
             [decl("select", "background")]),
            ("primary button", decl(".btn", "color"),
             [decl(".btn", "background")]),
            ("secondary button (transparent over card)",
             decl(".btn.secondary", "color"), [card]),
            ("chapter/bookmark buttons", decl(".chapter-btn", "color"),
             [decl(".chapter-btn", "background")]),
            ("chapter duration", decl(".chapter-btn .dur", "color"),
             [decl(".chapter-btn", "background")]),
            ("chapter number", decl(".chapter-btn .num", "color"),
             [decl(".chapter-btn", "background")]),
            ("current chapter number",
             decl(".chapter-btn.is-current .num", "color"),
             [decl(".chapter-btn.is-current .num", "background")]),
            ("bookmark delete", decl(".bookmark-del", "color"), [card]),
            ("search input", decl('input[type="search"]', "color"),
             [decl('input[type="search"]', "background")]),
            ("search placeholder",
             decl('input[type="search"]::placeholder', "color"),
             [decl('input[type="search"]', "background")]),
            ("transcript cue", decl(".cue", "color"), [card]),
            ("transcript cue time", decl(".cue .at", "color"), [card]),
            ("transcript highlight", decl(".cue mark", "color"),
             [decl(".cue mark", "background")]),
            ("footer", decl("footer", "color"), [ink]),
        ]
        for pair in pairs:
            with self.subTest(pair=pair[0]):
                self.assert_pair(*pair)

    def test_focus_indicator_contrast_at_least_3_to_1(self):
        outline = decl(":focus-visible", "outline")
        for bg in (VARS["--ink"], VARS["--card"]):
            ratio = contrast(hex_colors(outline)[0], bg)
            self.assertGreaterEqual(ratio, 3.0,
                                    f"focus outline on {bg} = {ratio:.2f}:1")


class MotionAndTabOrderTest(unittest.TestCase):
    def test_prefers_reduced_motion_disables_animation(self):
        media = [m for m, _s, _d in RULES
                 if m and "prefers-reduced-motion" in m and "reduce" in m]
        self.assertTrue(media, "no @media (prefers-reduced-motion: reduce)")
        block = [(sel, decls) for m, sel, decls in RULES if m == media[0]]
        disables = [sel for sel, decls in block
                    if decls.get("animation", "").startswith("none")
                    or decls.get("animation-duration") in ("0s", "0.01ms", "0ms")]
        self.assertTrue(disables,
                        "reduced-motion block does not disable animation")
        # The playing-wave animation must be covered: a universal selector
        # in the block, or the animated selector named explicitly.
        self.assertTrue(any(sel in ("*", "body.playing .wave span")
                            for sel in disables),
                        f"animation disabled only for {disables}")
        transitions = [sel for sel, decls in block
                       if decls.get("transition", "").startswith("none")]
        self.assertTrue(transitions,
                        "reduced-motion block does not disable transitions")

    def test_no_positive_tabindex(self):
        offenders = [f"{el.describe()} tabindex={el.attrs['tabindex']}"
                     for el in ELEMENTS
                     if el.attrs.get("tabindex", "").lstrip("-").isdigit()
                     and int(el.attrs["tabindex"]) > 0]
        self.assertEqual(offenders, [])
        self.assertNotRegex(JS, r"tabIndex\s*=\s*[1-9]")


class StructureTest(unittest.TestCase):
    def test_heading_order_is_sane(self):
        headings = [(int(el.tag[1]), el.text.strip()) for el in ELEMENTS
                    if re.fullmatch(r"h[1-6]", el.tag)]
        self.assertTrue(headings)
        self.assertEqual([lvl for lvl, _ in headings].count(1), 1,
                         "exactly one h1")
        self.assertEqual(headings[0][0], 1, "first heading must be the h1")
        previous = 1
        for level, text in headings[1:]:
            self.assertLessEqual(level, previous + 1,
                                 f"heading level jumps to h{level} ({text!r})")
            self.assertTrue(text, "empty heading")
            previous = level

    def test_sections_are_labelled_by_their_headings(self):
        for el in ELEMENTS:
            if el.tag == "section":
                targets = el.attrs.get("aria-labelledby", "").split()
                self.assertTrue(targets,
                                "section without aria-labelledby")
                for target in targets:
                    self.assertIn(target, BY_ID)
                    self.assertRegex(BY_ID[target][0].tag, r"^h[1-6]$")

    def test_decorative_wave_is_hidden_from_at(self):
        wave = next(el for el in ELEMENTS
                    if "wave" in el.attrs.get("class", "").split())
        self.assertEqual(wave.attrs.get("aria-hidden"), "true")


class VisuallyHiddenTest(unittest.TestCase):
    def test_visually_hidden_hides_visually_but_not_from_at(self):
        decls = {}
        for _m, sel, d in RULES:
            if sel == ".visually-hidden":
                decls.update(d)
        self.assertTrue(decls, "no .visually-hidden rule")
        # Must NOT remove the element from the accessibility tree.
        self.assertNotEqual(decls.get("display"), "none")
        self.assertNotEqual(decls.get("visibility"), "hidden")
        # The established clipping technique:
        self.assertEqual(decls.get("position"), "absolute")
        self.assertEqual(decls.get("width"), "1px")
        self.assertEqual(decls.get("height"), "1px")
        self.assertEqual(decls.get("overflow"), "hidden")
        self.assertTrue(
            "clip" in decls or "clip-path" in decls,
            ".visually-hidden needs clip/clip-path so the 1px box "
            "cannot paint or expand the page")
        self.assertEqual(decls.get("white-space"), "nowrap")


if __name__ == "__main__":
    unittest.main()
