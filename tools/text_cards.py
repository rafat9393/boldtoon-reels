#!/usr/bin/env python3
"""Render every on-screen line of the approved script as a transparent PNG text card (stage 05).

Arabic is shaped here, in Pillow with libraqm, because FilmCraft's titles do not shape Arabic yet (its own docs,
issue #395) and EffectCraft's Arabic text is untested in this project (rules/ARABIC-TEXT.md §1). The cards then go into
EffectCraft (stages 06-07) as pictures.

  python3 tools/text_cards.py --script <video>/script/script-v2.md --fonts ~/boldtoon/tools/fonts \
      --out <video>/text/v1 [--surface "#241A3A"] [--ink "#FFFDF9"] [--accent "#F6C927"] [--align center]

Script rows are read as in tools/script_check.py, from «## 3. الاسكربت» only:   | L01-03 | السطر {الكلمة} المفتاحية | t-body | نص | ... |
  {word}   the keyword: drawn in the accent colour, same weight (rules/ARABIC-TEXT.md §6)
  //       a forced line break at a phrase boundary; otherwise a line that does not fit the safe width is broken
           in two at the most balanced word boundary, never leaving one word alone

Every line enters typed (rules/ARABIC-TEXT.md §6), so it also writes <out>/<line-id>.type/01.png, 02.png…: the line
typed word by word (--type word, the default) or letter by letter (--type letter),
each step shaped whole on the card's canvas (the letters already typed never move; the last letter takes its final
form until the next one joins it, as typing does), the last step equal to the card (rules/ARABIC-TEXT.md §6).
Typing a line takes 0.8 s at most, one frame at least per step at 30 fps (rules/ARABIC-TEXT.md §6): a line with more
than 24 steps FAILs (type it word by word instead), and cards.json gives each line's steps and the most frames per step.

Writes <out>/<line-id>.png (RGBA, straight alpha, trimmed with a margin), <out>/cards.json (size, token, font and its
sha256, lines, words, box, seam columns) and <out>/sheet.png (each card on the 1080×1920 frame at 1/3 with the safe
area of rules/REELS-FORMAT.md §2). FAIL (exit 1): a seam at a letter join (§1 of rules/ARABIC-TEXT.md), a card wider or taller than the safe area,
letters touching the card's edge (cut off), a keyword that
cannot be isolated, a font whose sha256 differs from rules/ARABIC-TEXT.md §2, ink or accent under contrast 4.5:1 on
the surface, Pillow without raqm. The output stays outside the repository.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path

if __name__ == "__main__":     # Pillow and numpy live in the tools' venv (tools/install_tools.sh)
    import venv_python
    venv_python.use()

from PIL import Image, ImageDraw, ImageFilter, ImageFont, features

REPO = Path(__file__).resolve().parent.parent
FPS, TYPE_MAX_S = 30, 0.8   # rules/ARABIC-TEXT.md §6: a line is typed in 0.8 s at most, one frame at least per step
FONTS = {"cairo": ("Cairo[slnt,wght].ttf", "667c987182391c91f4e57a2f455b1794fb5e3ee6ca4ef3383e86bb690fa9c964"),
         "readex": ("ReadexPro[HEXP,wght].ttf", "268bba7e1e8f3b14d798b3fb0e40ebaa3fc39308c9ac0020e2faf6df181cc30e")}
# rules/ARABIC-TEXT.md §3: token -> (family, weight, px at 1080×1920, line height). No word cap: a card fits the safe area.
TOKENS = {"t-display": ("cairo", 900, 96, 1.30), "t-quote": ("cairo", 700, 72, 1.35),
          "t-body": ("readex", 500, 62, 1.40), "t-label": ("readex", 600, 50, 1.40),
          "t-min": ("readex", 500, 42, 1.40)}
SAFE_X0, SAFE_X1, SAFE_Y0, SAFE_Y1 = 150, 930, 220, 1480       # rules/REELS-FORMAT.md §2
SAFE_W = SAFE_X1 - SAFE_X0
LTR = re.compile(r"[A-Za-z0-9]")
SS = 8  # Pillow with raqm already draws a line as one mask, yet at 1x it leaves thin semi-transparent seams where
        # Arabic letters join (Cairo 900 at 96 px: 45 seam columns, alpha down to 132; Cairo 700 at 72: 40, down to 59;
        # measured 2026-12-19). Drawing at 4x alone left faint ones (Cairo 700: 11, alpha 225). Drawing at 8x, closing
        # the mask with a 3 px max filter and reducing leaves none in any token, and widths move by 2 px at most.


def die(msg):
    sys.exit("text_cards: " + msg)


def lum(hexc):
    r, g, b = (int(hexc.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contrast(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)




def load_font(fonts_dir, family, weight, px):
    name, sha = FONTS[family]
    path = fonts_dir / name
    if not path.is_file():
        die(f"font missing: {path} (tools/install_tools.sh puts it there)")
    got = hashlib.sha256(path.read_bytes()).hexdigest()
    if got != sha:
        die(f"{name}: sha256 {got[:12]}… differs from rules/ARABIC-TEXT.md §2")
    f = ImageFont.truetype(str(path), px * SS, layout_engine=ImageFont.Layout.RAQM)
    axes = [x["name"].decode() if isinstance(x["name"], bytes) else x["name"] for x in f.get_variation_axes()]
    vals = []
    for ax in axes:  # the axis order is read from the file, never assumed (rules/ARABIC-TEXT.md §2)
        vals.append(weight if ax.lower() == "weight" else 0)
    f.set_variation_by_axes(vals)
    return f, name, sha


def width(font, text):
    """Width in final pixels of text shaped with a font loaded at SS times the size."""
    if not text:
        return 0
    l, t, r, b = font.getbbox(text, direction="rtl", language="ar")
    return (r - l) / SS


def script_section(text):
    """«## 3. الاسكربت» up to the next heading, as in tools/script_check.py: the check table carries line ids too."""
    lines = text.splitlines()
    for i, raw in enumerate(lines):
        if re.match(r"^#{1,6}\s*3\s*\.\s*الاسكربت", raw.strip()):
            out = []
            for r in lines[i + 1:]:
                if re.match(r"^#{1,6}\s", r.strip()):
                    break
                out.append(r)
            return out
    die("no «## 3. الاسكربت» heading: the script's lines are read from that section alone, as tools/script_check.py "
        "does (stages/01-script/script-template.md)")


def parse_rows(text):
    rows = []
    for raw in script_section(text):
        s = raw.strip()
        if s.startswith("|"):
            c = [x.strip() for x in s.strip("|").split("|")]
            if c and re.fullmatch(r"L\d{2}-\d{2}", c[0]) and len(c) >= 4:
                rows.append({"id": c[0], "text": c[1], "token": c[2].strip("` "), "type": c[3]})
    return rows


def split_lines(font, text):
    if "//" in text:
        return [p.strip() for p in text.split("//") if p.strip()]
    plain = text.replace("{", "").replace("}", "")
    if width(font, plain) <= SAFE_W:
        return [text]
    words = text.split()
    n = len(words)
    wd = lambda i, j: width(font, " ".join(words[i:j]).replace("{", "").replace("}", ""))
    # fewest lines that fit the safe width, then the most balanced breaks; never one word alone on a line when avoidable
    for k in range(2, n + 1):
        for min_words in ((2, 1) if n >= 2 * k else (1,)):
            best = {(0, 0): (0.0, [])}   # (words used, lines) -> (widest line so far, break points)
            for used in range(n):
                for lines_done in range(k):
                    cur = best.get((used, lines_done))
                    if cur is None:
                        continue
                    for j in range(used + min_words, n + 1):
                        w = wd(used, j)
                        if w > SAFE_W:
                            break
                        cost = max(cur[0], w)
                        key = (j, lines_done + 1)
                        if key not in best or cost < best[key][0]:
                            best[key] = (cost, cur[1] + [j])
            if (n, k) in best:
                cuts = [0] + best[(n, k)][1]
                return [" ".join(words[a:b]) for a, b in zip(cuts, cuts[1:])]
    return [text]


def draw_line(font, text, ink, accent, px, frame=None):
    """One shaped line, drawn as one coverage mask at SS times its size, closed at the joins and reduced; the {keyword}
    takes the accent colour inside its word box. The line hangs from its right edge (where Arabic starts), so a
    prefix of it drawn with frame=<the whole line's box> lands exactly where those letters sit in the whole line
    (the typewriter steps). Returns (RGBA image, note or None)."""
    plain = text.replace("{", "").replace("}", "")
    big = px * SS
    l, t, r, b = frame or font.getbbox(plain, anchor="ra", direction="rtl", language="ar")
    pad = math.ceil(big * 0.25)                             # margin for marks and descending tails
    W, H = r - l + 2 * pad, b - t + 2 * pad
    mask = Image.new("L", (W, H), 0)
    if plain:
        ImageDraw.Draw(mask).text((pad - l, pad - t), plain, font=font, fill=255, anchor="ra", direction="rtl", language="ar")
    mask = mask.filter(ImageFilter.MaxFilter(3))            # closes the join seams; grows each edge by 1/SS px
    colour = Image.new("RGB", (W, H), ink)
    note = None
    m = re.search(r"\{([^}]+)\}", text)
    if m and LTR.search(plain):
        note = ("keyword not coloured: the line mixes Latin letters or digits, so word positions move; mark as keyword a "
                "line without them, or leave this line without one")
    elif m:
        before = text[: m.start()].replace("{", "").replace("}", "")
        # Arabic letters never join across a space, so the words before the keyword sit at the right edge of the line
        x_right = -l - (width(font, before.rstrip() + " ") * SS if before.strip() else 0)
        x_left = x_right - width(font, m.group(1)) * SS
        gap = max(2, big // 10)
        colour.paste(accent, (max(0, int(pad + x_left - gap)), 0, min(W, int(pad + x_right + gap)), H))
    w, h = max(1, round(W / SS)), max(1, round(H / SS))
    out = colour.resize((w, h), Image.BOX).convert("RGBA")
    out.putalpha(mask.resize((w, h), Image.LANCZOS))
    return out, note


def prefix_marked(line, n):
    """The first n characters of a line, counted without the keyword braces, with the braces kept around them."""
    out, k, inside = [], 0, False
    for ch in line:
        if ch in "{}":
            inside = ch == "{"
            out.append(ch)
            continue
        if k == n:
            break
        out.append(ch)
        k += 1
    return "".join(out) + ("}" if inside else "")


def type_cuts(lines, unit):
    """Typewriter steps: for each step, how many characters of each line show. A word step ends at a word's end; a
    letter step ends after a letter and its marks (shadda, tanween), so a letter never shows without its marks."""
    import unicodedata
    plains = [ln.replace("{", "").replace("}", "") for ln in lines]
    cuts = []
    for i, pl in enumerate(plains):
        for j, ch in enumerate(pl):
            nxt = pl[j + 1] if j + 1 < len(pl) else " "
            if ch.isspace() or unicodedata.combining(nxt):
                continue
            if unit == "letter" or nxt.isspace():
                cuts.append([len(p) if q < i else (j + 1 if q == i else 0) for q, p in enumerate(plains)])
    return cuts


def seam_columns(alpha, run=3, thr=235):
    """Join seams: columns where a pixel under thr sits between two opaque ones for run rows or more in a row.
    Two dots touching at a corner make one such row, a seam at a letter join makes a vertical line of them."""
    w, h = alpha.size
    px = alpha.load()
    cols, worst = 0, 255
    for x in range(1, w - 1):
        cur = best = 0
        low = 255
        for y in range(h):
            v = px[x, y]
            if v < thr and px[x - 1, y] >= 250 and px[x + 1, y] >= 250:
                cur += 1
                best = max(best, cur)
                low = min(low, v)
            else:
                cur = 0
        if best >= run:
            cols += 1
            worst = min(worst, low)
    return cols, worst


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--script", required=True)
    ap.add_argument("--fonts", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--surface", default="#241A3A")  # any default; the scene's real colour is passed in (rules/DESIGN.md §6)
    ap.add_argument("--ink", default="#FFFDF9")
    ap.add_argument("--accent", default="#F6C927")
    ap.add_argument("--align", choices=["center", "right"], default="center")
    ap.add_argument("--only", help="comma-separated line ids")
    ap.add_argument("--type", choices=["word", "letter"], default="word",
                    help="typewriter steps, <id>.type/NN.png, each the line typed so far, shaped whole (every line enters "
                         "typed: rules/ARABIC-TEXT.md §6)")
    a = ap.parse_args()
    if not features.check("raqm"):
        die("Pillow without libraqm: Arabic would come out unjoined (rules/ARABIC-TEXT.md §1)")
    out = Path(a.out).expanduser()
    if out.resolve().is_relative_to(REPO.resolve()):
        die("text cards stay outside the repository (WORKFLOW.md §2)")
    out.mkdir(parents=True, exist_ok=True)
    fonts_dir = Path(a.fonts).expanduser()
    fails, cards = [], []
    for label, col in (("ink", a.ink), ("accent", a.accent)):
        c = contrast(col, a.surface)
        if c < 4.5:
            fails.append(f"FAIL contrast: {label} {col} on {a.surface} is {c:.2f}:1, under 4.5:1")
    rows = parse_rows(Path(a.script).read_text(encoding="utf-8"))
    if a.only:
        keep = set(a.only.split(","))
        rows = [r for r in rows if r["id"] in keep]
    if not rows:
        die("no script rows found (| L01-03 | line | t-body | نص | ...)")
    for row in rows:
        if row["token"] not in TOKENS:
            fails.append(f"FAIL {row['id']}: unknown token {row['token']!r}")
            continue
        fam, wgt, px, lh = TOKENS[row["token"]]
        font, fname, sha = load_font(fonts_dir, fam, wgt, px)
        n = len([w for w in row["text"].replace("//", " ").replace("{", "").replace("}", "").split() if re.search(r"\w", w)])
        lines = split_lines(font, row["text"])
        # one top and one bottom for every line of the card (the highest mark and the deepest tail of any line), so each
        # line keeps its whole height and all lines sit on baselines one step apart
        boxes = [font.getbbox(ln.replace("{", "").replace("}", ""), anchor="ra", direction="rtl", language="ar") for ln in lines]
        top, bottom = min(b[1] for b in boxes), max(b[3] for b in boxes)
        frames = [(b[0], top, b[2], bottom) for b in boxes]
        imgs = []
        for ln, fr in zip(lines, frames):
            im, note = draw_line(font, ln, a.ink, a.accent, px, frame=fr)
            if note:
                fails.append(f"FAIL {row['id']}: {note}")
            imgs.append(im)
        step = round(px * lh)
        W = max(i.width for i in imgs)
        H = imgs[0].height + step * (len(imgs) - 1)
        xs = [(W - im.width) // 2 if a.align == "center" else W - im.width for im in imgs]
        card = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        for k, im in enumerate(imgs):
            card.alpha_composite(im, (xs[k], k * step))
        typed = None
        if a.type:
            tdir = out / f"{row['id']}.type"
            tdir.mkdir(exist_ok=True)
            for old in tdir.glob("*.png"):
                old.unlink()
            cuts = type_cuts(lines, a.type)
            for s_i, cut in enumerate(cuts, 1):
                st = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                for k, ln in enumerate(lines):
                    if cut[k]:
                        im, _ = draw_line(font, prefix_marked(ln, cut[k]), a.ink, a.accent, px, frame=frames[k])
                        st.alpha_composite(im, (xs[k], k * step))
                st.save(tdir / f"{s_i:02d}.png")
            if cuts and Image.open(tdir / f"{len(cuts):02d}.png").tobytes() != card.tobytes():
                fails.append(f"FAIL {row['id']}: the last typewriter step differs from the card")
            budget = round(TYPE_MAX_S * FPS)
            if len(cuts) > budget:
                fails.append(f"FAIL {row['id']}: {len(cuts)} typing steps; a line is typed in {TYPE_MAX_S} s ({budget} frames) "
                             f"at one frame a step at most: type it word by word (rules/ARABIC-TEXT.md §6)")
            typed = {"unit": a.type, "steps": len(cuts), "dir": tdir.name, "max_frames_per_step": max(1, budget // max(1, len(cuts))),
                     "max_type_s": TYPE_MAX_S}
        alpha = card.getchannel("A")
        edges = [alpha.crop(b).getextrema()[1] for b in ((0, 0, W, 1), (0, H - 1, W, H), (0, 0, 1, H), (W - 1, 0, W, H))]
        if max(edges):
            fails.append(f"FAIL {row['id']}: letters touch the card's edge, so part of a letter or a mark is cut off")
        sc, low = seam_columns(alpha)
        if sc:
            fails.append(f"FAIL {row['id']}: {sc} seam column(s) at letter joins, alpha down to {low} (rules/ARABIC-TEXT.md §1)")
        bbox = card.getchannel("A").getbbox()
        ink_w = (bbox[2] - bbox[0]) if bbox else 0
        if ink_w > SAFE_W:
            fails.append(f"FAIL {row['id']}: {ink_w} px wide, the safe width is {SAFE_W} px (shorten or split the line)")
        if H > SAFE_Y1 - SAFE_Y0:
            fails.append(f"FAIL {row['id']}: {H} px tall, the safe area is {SAFE_Y1 - SAFE_Y0} px high")
        card.save(out / f"{row['id']}.png")
        cards.append({"id": row["id"], "text": row["text"], "token": row["token"], "font": fname, "font_sha256": sha,
                      "weight": wgt, "px": px, "lines": lines, "words": n, "size": [W, H],
                      "ink_width": ink_w, "seam_columns": sc, "file": f"{row['id']}.png", "type": typed})
    (out / "cards.json").write_text(json.dumps({"surface": a.surface, "ink": a.ink, "accent": a.accent, "cards": cards},
                                               ensure_ascii=False, indent=2), encoding="utf-8")
    # preview sheet: each card on the frame at 1/3, centred in the safe area
    fw, fh, cols = 360, 640, min(6, max(1, len(cards)))
    rows_n = math.ceil(len(cards) / cols)
    sheet = Image.new("RGB", (cols * (fw + 20) + 20, rows_n * (fh + 50) + 20), "#1A1225")
    dr = ImageDraw.Draw(sheet)
    for i, c in enumerate(cards):
        x0, y0 = 20 + (i % cols) * (fw + 20), 20 + (i // cols) * (fh + 50)
        fr = Image.new("RGBA", (fw, fh), a.surface)
        ImageDraw.Draw(fr).rectangle([SAFE_X0 // 3, SAFE_Y0 // 3, SAFE_X1 // 3, SAFE_Y1 // 3], outline="#6E6A75")
        im = Image.open(out / c["file"])
        im = im.resize((max(1, im.width // 3), max(1, im.height // 3)), Image.LANCZOS)
        fr.alpha_composite(im, ((SAFE_X0 + SAFE_X1) // 6 - im.width // 2, (SAFE_Y0 + SAFE_Y1) // 6 - im.height // 2))
        sheet.paste(fr.convert("RGB"), (x0, y0))
        dr.text((x0, y0 + fh + 8), f"{c['id']}  {c['token']}  {c['words']}w", fill="#FFFDF9")
    sheet.save(out / "sheet.png")
    report = [f"cards: {len(cards)} in {out}", *fails, f"Result: {'FAIL' if fails else 'PASS'} ({len(fails)} fail)"]
    (out / "report.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
