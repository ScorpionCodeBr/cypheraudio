#!/usr/bin/env python3
"""Generate vox.ico: deep plum rounded square, gold sound bars.

The bars echo the site's brand mark (site/icon.svg); the palette
is the site's own (deep plum near-black, brass accent, clean white).
Reproducible with Pillow. Sizes 16..256 so the desktop, Start
Menu and taskbar all stay readable.
"""
from pathlib import Path

from PIL import Image, ImageDraw

PLUM = (29, 16, 51, 255)        # #1d1033 plum-deep
PLUM_LIGHT = (59, 29, 94, 255)  # #3b1d5e plum
GOLD = (176, 138, 60, 255)      # #b08a3c brass accent
GOLD_LIGHT = (217, 188, 122, 255)  # #d9bc7a
WHITE = (255, 255, 255, 255)    # clean white


def draw(size: int) -> Image.Image:
    s = size * 4  # supersample
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    r = int(s * 0.18)
    d.rounded_rectangle([0, 0, s - 1, s - 1], radius=r, fill=PLUM)
    d.rounded_rectangle([0, 0, s - 1, int(s * 0.55)], radius=r,
                        fill=PLUM_LIGHT)
    d.rectangle([0, int(s * 0.40), s - 1, int(s * 0.55)],
                fill=PLUM_LIGHT)
    # gold frame
    m = int(s * 0.055)
    d.rounded_rectangle([m, m, s - m, s - m], radius=int(r * 0.8),
                        outline=GOLD, width=max(2, int(s * 0.016)))
    # sound bars, tallest at the right like the brand mark
    bars = [(0.24, 0.34), (0.40, 0.52), (0.56, 0.42), (0.72, 0.66)]
    bar_w = int(s * 0.085)
    mid = s // 2
    for index, (x_frac, h_frac) in enumerate(bars):
        x = int(s * x_frac)
        half = int(s * h_frac / 2)
        color = GOLD_LIGHT if index == len(bars) - 1 else GOLD
        d.rounded_rectangle(
            [x, mid - half, x + bar_w, mid + half],
            radius=bar_w // 2, fill=color)
    # small white play point under the bars
    cx, cy = s // 2, int(s * 0.845)
    tri = int(s * 0.035)
    d.polygon([(cx - tri, cy - tri), (cx - tri, cy + tri),
               (cx + int(tri * 1.4), cy)], fill=WHITE)
    return img.resize((size, size), Image.LANCZOS)


def main() -> int:
    out = Path(__file__).with_name("vox.ico")
    sizes = [16, 24, 32, 48, 64, 128, 256]
    imgs = [draw(n) for n in sizes]
    imgs[-1].save(out, format="ICO",
                  sizes=[(n, n) for n in sizes],
                  append_images=imgs[:-1])
    # preview for human inspection
    draw(256).save(Path(__file__).with_name("vox-icon-preview.png"))
    print(f"wrote {out} ({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
