#!/usr/bin/env python3
"""Check that text colours stay readable on the real background of a scene (stages 06 and 07), before the text goes on.

The background is whatever the scene's redrawn layers made: flat fills, outlines, a flat shadow shape. This tool only
measures it. Render the scene's frame with everything but the text (EffectCraft render_frame with the text layers
hidden, or before the text cards are placed), then:

  python3 tools/text_contrast.py <frame.png> --ink "#FFFDF9" --accent "#F6C927" [--box 150,220,930,700]
  python3 tools/text_contrast.py <frame.png> --ink ... --accent ... --card <video>/text/v1/g1/L01-02.png@540,440 [--card ...]

--box is where the text will sit on the 1080×1920 frame (default: the top of the safe area, rules/REELS-FORMAT.md §2).
--card measures under the letters of a text card instead, placed with its centre at x,y (the position given to the card
layer in EffectCraft, whose anchor is the card's centre): its letters,
widened by 6 px for the edge that must stand out too (several --card for several lines).
The frame is measured at the size of the thinnest text stroke (a 1.5 px blur at full size, about the 4–5 px stroke of
the smallest size in rules/ARABIC-TEXT.md §3), so a detail as wide as a stroke counts and grain does not: the worst
contrast of each colour is reported, with the colour it was measured against: give that colour to
text_cards.py --surface.
FAIL (exit 1): ink or accent under 4.5:1 anywhere measured (rules/DESIGN.md §6). Then change the light, the colour
or the text's place; the text cards are not made bigger or given a plate to hide it unless the design wants a plate.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

if __name__ == "__main__":     # Pillow and numpy live in the tools' venv (tools/install_tools.sh)
    import venv_python
    venv_python.use()

from PIL import Image, ImageChops, ImageFilter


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


STROKE_BLUR = 1.5   # px at 1080×1920: the thinnest stroke of the smallest text size is about 4–5 px


def card_mask(card_path, at, size=(1080, 1920)):
    """The letters of a text card placed with its centre at (x, y), widened by 6 px: where a reader's eye needs contrast."""
    card = Image.open(Path(card_path).expanduser()).convert("RGBA")
    x0, y0 = int(at[0] - card.width / 2), int(at[1] - card.height / 2)
    mask = Image.new("L", size, 0)
    mask.paste(card.getchannel("A").point(lambda v: 255 if v > 40 else 0).filter(ImageFilter.MaxFilter(13)), (x0, y0))
    return mask


def worst(im: Image.Image, box, colour, mask: Image.Image | None = None) -> tuple[float, tuple]:
    """Lowest contrast of `colour` against the image at stroke size (STROKE_BLUR), inside box, or under mask when one is
    given (a mask the size of the image, 255 where letters sit), and the background colour where it happens."""
    import numpy as np
    rgb_im = im.convert("RGB").filter(ImageFilter.GaussianBlur(STROKE_BLUR))
    if mask is not None:
        sel = np.asarray(mask.convert("L")) > 127
    else:
        sel = np.zeros((im.height, im.width), bool)
        x0, y0, x1, y1 = box
        sel[max(0, y0):max(0, y1), max(0, x0):max(0, x1)] = True
    a = np.asarray(rgb_im, np.float64)[sel]
    if not len(a):
        return 99.0, (0, 0, 0)
    c = a / 255
    lin = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    lb = lin @ np.array([0.2126, 0.7152, 0.0722])
    lc = lum(colour)
    ratio = (np.maximum(lb, lc) + 0.05) / (np.minimum(lb, lc) + 0.05)
    i = int(np.argmin(ratio))
    return float(ratio[i]), tuple(int(round(v)) for v in a[i])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("frame")
    ap.add_argument("--ink", required=True)
    ap.add_argument("--accent", required=True)
    ap.add_argument("--box", default="150,220,930,700")
    ap.add_argument("--card", action="append", help="a text card PNG and its centre on the frame: path@x,y (repeatable)")
    a = ap.parse_args()
    im = Image.open(Path(a.frame).expanduser())
    if im.size != (1080, 1920):
        sys.exit(f"text_contrast: the frame is {im.size[0]}×{im.size[1]}, a reel frame is 1080×1920")
    box = tuple(int(v) for v in a.box.split(","))
    mask = None
    if a.card:
        mask = Image.new("L", im.size, 0)
        for spec in a.card:
            path, _, at = spec.rpartition("@")
            if not path or not re.fullmatch(r"-?\d+,-?\d+", at):
                sys.exit(f"text_contrast: --card is path@x,y, not {spec!r}")
            mask = ImageChops.lighter(mask, card_mask(path, tuple(int(v) for v in at.split(","))))
    fails, against = [], []
    for label, col in (("ink", a.ink), ("accent", a.accent)):
        c, px = worst(im, box, rgb(col), mask)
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
