#!/usr/bin/env python3
"""Check that text colours stay readable on the real background of a scene (stages 06 and 07), before the text goes on.

The background is whatever the scene's redrawn layers made: flat fills, outlines, a flat shadow shape. This tool only
measures it. Render the scene's frame with everything but the text (EffectCraft render_frame with the text layers
hidden, or before the text cards are placed), then:

  python3 tools/text_contrast.py <frame.png> --ink "#FFFDF9" --accent "#F6C927" [--box 150,220,930,700]

--box is where the text will sit on the 1080×1920 frame (default: the top of the safe area, rules/REELS-FORMAT.md §2).
The frame is blurred a little (text strokes sit on an area, not on one pixel), and the worst contrast of each colour
over the box is reported, with the colour it was measured against: give that colour to text_cards.py --surface.
FAIL (exit 1): ink or accent under 4.5:1 anywhere in the box (rules/DESIGN.md §6). Then change the light, the colour
or the text's place; the text cards are not made bigger or given a plate to hide it unless the design wants a plate.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image, ImageFilter


def lum(c) -> float:
    def ch(v):
        v = v / 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(float(x)) for x in c[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b) -> float:
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def hexc(c) -> str:
    return "#%02X%02X%02X" % tuple(int(round(v)) for v in c[:3])


def worst(im: Image.Image, box, colour) -> tuple[float, tuple]:
    """Lowest contrast of `colour` against the blurred image inside box, and the background colour where it happens."""
    crop = im.convert("RGB").crop(box).filter(ImageFilter.GaussianBlur(6))
    small = crop.resize((max(1, crop.width // 6), max(1, crop.height // 6)), Image.BILINEAR)
    best = (99.0, (0, 0, 0))
    w, h = small.size
    for px in (small.getpixel((i, j)) for j in range(h) for i in range(w)):
        c = contrast(colour, px)
        if c < best[0]:
            best = (c, px)
    return best


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("frame")
    ap.add_argument("--ink", required=True)
    ap.add_argument("--accent", required=True)
    ap.add_argument("--box", default="150,220,930,700")
    a = ap.parse_args()
    im = Image.open(Path(a.frame).expanduser())
    if im.size != (1080, 1920):
        sys.exit(f"text_contrast: the frame is {im.size[0]}×{im.size[1]}, a reel frame is 1080×1920")
    box = tuple(int(v) for v in a.box.split(","))
    fails, against = [], []
    for label, col in (("ink", a.ink), ("accent", a.accent)):
        c, px = worst(im, box, rgb(col))
        against.append((c, px))
        line = f"{label} {col}: worst {c:.2f}:1 against {hexc(px)}"
        print(line)
        if c < 4.5:
            fails.append("FAIL contrast: " + line + ", under 4.5:1")
    print(f"text_cards.py --surface {hexc(min(against)[1])}")
    print("\n".join(fails) or "Result: PASS")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
