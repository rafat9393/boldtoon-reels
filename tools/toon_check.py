#!/usr/bin/env python3
"""Measure the BoldToon look (rules/STYLE.md) of generated images and of the layers redrawn over them in PhotoCraft.

  python3 tools/toon_check.py image <png> [<png> ...] [--aspect 9:16|any] [--outline "#1E1A2B"] [--out <report.txt>]
  python3 tools/toon_check.py sheet --images a.png b.png c.png [--labels "1,2,3"] [--distinct] --out <sheet.png>
  python3 tools/toon_check.py pick --sheet <sheet.png> --choose 2 --why "..." --rejected "1: ...; 3: ..." \
      [--image <edited.png>] [--outline "#1E1A2B"] [--chosen <gen/chosen.png>] [--out <pick.json>]
  python3 tools/toon_check.py layers --manifest <scenes/S03/layers/layers.json> [--out <qa folder>]

image   (stages 03 and 04): a generated image, for the executor to look at with numbers beside it. FAIL (exit 1) only on
        what is certain: a missing or unreadable file, and an aspect other than --aspect (default 9:16, 1% tolerance;
        --aspect any for a character sheet). The look is reported as numbers, never judged here: the
        generated image is a reference to redraw over, the outline is measured where it counts, in the redrawn layers
        (layers below), flat fills are judged by eye in the rounds, and no limit for a generated image has been set on
        a real reel. There are no
        warnings (Rafat, 2026-12-21): a measure either fails or is not made. Reported:
          flat     the share of pixels that sit in a flat area (3x3 colour spread under FLAT_STD); low on gradients,
                   painted texture, photographic light and noise
          palette  how many colours (after a 64-colour reduction) cover 95% of the image
          outline  the share of colour boundaries that have an outline-coloured pixel within 3 px, and the outline's
                   typical width in pixels on a 1080-wide frame (the median of each outline pixel's shorter run across
                   it). --outline is the reel's outline colour from style/style-sheet.md; without it the darkest large
                   colour is taken
sheet   (stages 03 and 04): candidates side by side at quarter size, each with the safe area of rules/REELS-FORMAT.md §2
        drawn over it and its numbers under it, for the executor's look and for the gate. --distinct (the style board,
        skills/toon-image-generation/SKILL.md §3): FAIL when two images share most of their palette (two looks that differ only in a shade)
pick    the written decision: the chosen image, why, and why each other one lost; writes pick.json beside the sheet
        with the chosen file's sha256, and prints the image's numbers (as image does, with --outline). The tool never
        chooses. --image: the chosen candidate was then edited, and this is the edited file that counts. --chosen: save
        it there at exactly 1080x1920 (FAIL when it is not 9:16) and write its numbers to check.txt beside it.
layers  (stage 05, skills/photocraft-redraw/SKILL.md §6): the PNGs PhotoCraft exported for one scene (canvas-sized,
        one per layer) against their manifest and the generated reference. FAIL (exit 1):
          files    a layer in the manifest that is missing, not 1080x1920, or not RGBA
          count    fewer than 3 layers (a background plate and two elements), or a repeated layer name
          plate    the background layer not opaque over the whole frame, or a composite with holes (over 0.5% of
                   the frame transparent)
          alpha    a non-background layer with no transparent or no opaque pixels
          outline  an element or character part whose edge band (--min-outline px inward from its alpha edge) is
                   under OUTLINE_FAIL outline-coloured: the thick outline is part of the layer's own pixels (a layer
                   style does not reach EffectCraft, skills/photocraft-redraw/SKILL.md §5)
          safe     a layer marked meaning: true with opaque pixels outside the safe area (rules/REELS-FORMAT.md §2)
          pivot    a layer marked moves: true without a pivot [x, y]
          reference  the manifest's reference image missing
        Reported, not judged (no warnings, Rafat 2026-12-21; the rounds judge these by looking at contact.png): how far
        each pivot is from its layer's pixels (a scene element may turn around a point outside itself), how much of each
        moving layer lies under the layers above (its hidden part, rules/STYLE.md §4), and the composite's mean
        difference from the reference on blurred small copies, leaving out the boxes of the characters, which come from
        the library in EffectCraft (the fills come from the style sheet, so they may differ from the generated colours).
        Writes contact.png (reference, composite, then every layer on a checker) and check.txt in --out (default: qa/
        beside the manifest).

The manifest (written by the executor, skills/photocraft-redraw/SKILL.md §6), bottom layer first:
  {"scene": "S03", "reference": "../gen/chosen.png", "outline": {"color": "#1E1A2B", "width": 10},
   "characters": [{"id": "maya", "version": 2, "view": "front", "expression": "happy", "pose": "points-up",
                   "box": [380, 760, 820, 1460], "above": "E02-table", "below": "fx-steam"}],
   "layers": [{"file": "png/S03_bg.png", "name": "bg", "role": "background"},
              {"file": "png/S03_arm-l.png", "name": "C01-arm-l", "role": "character-part", "id": "C01",
               "moves": true, "meaning": true, "pivot": [512, 880]}, ...]}
  role: background | element | fx | shadow (character-part in a library character's own checks). Paths are relative
  to the manifest's folder.
Needs Pillow and numpy. Standard library otherwise.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

if __name__ == "__main__":     # Pillow and numpy live in the tools' venv (tools/install_tools.sh)
    import venv_python
    venv_python.use()

from PIL import Image, ImageDraw, ImageFilter, ImageOps

SAFE = (150, 220, 930, 1480)  # rules/REELS-FORMAT.md §2
W, H = 1080, 1920
FLAT_STD = 4.0                # a pixel is flat when its 3x3 neighbourhood spreads under this (mean of channel stds)
OUTLINE_FAIL = 0.50          # layers and character parts: share of the edge band in the outline colour
ROLES = {"background", "element", "character-part", "fx", "shadow"}


def np():
    import numpy
    return numpy


def hex_rgb(h: str):
    h = h.strip().lstrip("#")
    if len(h) != 6:
        raise SystemExit(f"bad colour {h!r}: give #rrggbb")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def flat_share(a):
    """Share of pixels whose 3x3 neighbourhood barely spreads (numpy float RGB array)."""
    n = np()
    pad = n.pad(a, ((1, 1), (1, 1), (0, 0)), mode="edge")
    stack = n.stack([pad[dy:dy + a.shape[0], dx:dx + a.shape[1]] for dy in range(3) for dx in range(3)])
    spread = stack.std(axis=0).mean(axis=2)
    return float((spread < FLAT_STD).mean()), spread


def palette(im: Image.Image, cover=0.95):
    q = im.convert("RGB").quantize(colors=64, method=Image.Quantize.MEDIANCUT)
    counts = sorted((c for c, _ in q.getcolors(64) or []), reverse=True)
    pal = q.getpalette()[:64 * 3]
    total, acc, k = sum(counts), 0, 0
    for c in counts:
        acc += c
        k += 1
        if acc >= cover * total:
            break
    cols = sorted(((c, tuple(pal[i * 3:i * 3 + 3])) for c, i in (q.getcolors(64) or [])), reverse=True)
    return k, cols


def runs(mask, axis):
    """Length of the run of True each pixel sits in, along an axis (numpy bool array)."""
    n = np()
    m = mask if axis == 1 else mask.T
    out = n.zeros(m.shape, n.int32)
    for r in range(m.shape[0]):
        row = m[r]
        if not row.any():
            continue
        d = n.diff(n.concatenate(([0], row.view(n.int8), [0])))
        starts, ends = n.where(d == 1)[0], n.where(d == -1)[0]
        for s, e in zip(starts, ends):
            out[r, s:e] = e - s
    return out if axis == 1 else out.T


def outline_metrics(im: Image.Image, outline_rgb=None):
    """Outline share of colour boundaries and typical outline width, measured at 1080 wide."""
    n = np()
    scale = W / im.width
    if abs(scale - 1) > 0.01:
        im = im.resize((W, round(im.height * scale)), Image.LANCZOS)
    a = n.asarray(im.convert("RGB"), n.float32)
    if outline_rgb is None:
        _, cols = palette(im)
        big = [c for c in cols[:12]]
        outline_rgb = min(big, key=lambda t: 0.299 * t[1][0] + 0.587 * t[1][1] + 0.114 * t[1][2])[1]
    dist = n.sqrt(((a - n.array(outline_rgb, n.float32)) ** 2).sum(axis=2))
    ink = dist < 60
    g = a.mean(axis=2)
    gx = n.abs(n.diff(g, axis=1, append=g[:, -1:]))
    gy = n.abs(n.diff(g, axis=0, append=g[-1:, :]))
    edge = (n.maximum(gx, gy) > 24) & ~ink
    near = n.asarray(Image.fromarray((ink * 255).astype(n.uint8)).filter(ImageFilter.MaxFilter(7))) > 0
    share = float((edge & near).sum() / max(1, edge.sum()))
    width = 0.0
    if ink.sum() > 50:
        w = n.minimum(runs(ink, 1), runs(ink, 0))
        width = float(n.median(w[ink]))
    return share, width, outline_rgb


def image_report(path: Path, aspect: str, outline_rgb):
    fails, lines = [], []
    try:
        im = Image.open(path)
        im.load()
    except (OSError, ValueError) as exc:
        return [f"FAIL file: {path}: {exc}"], []
    rgb = im.convert("RGB")
    lines.append(f"{path.name}: {im.width}x{im.height} {im.mode}")
    if aspect != "any":
        aw, ah = (int(x) for x in aspect.split(":"))
        if abs(im.width / im.height - aw / ah) > 0.01 * aw / ah:
            fails.append(f"FAIL aspect: {path.name} is {im.width}x{im.height}, not {aspect}")
    n = np()
    small = rgb.resize((540, round(540 * rgb.height / rgb.width)), Image.LANCZOS)
    fs, _ = flat_share(n.asarray(small, n.float32))
    k, _ = palette(rgb)
    share, width, ink = outline_metrics(rgb, outline_rgb)
    lines.append(f"  flat {fs:.0%}  palette {k} colours cover 95%  outline on {share:.0%} of colour boundaries, "
                 f"width ~{width:.0f} px at 1080 wide, outline colour #{''.join(f'{c:02X}' for c in ink)}")
    return fails, lines


def cmd_image(a):
    ink = hex_rgb(a.outline) if a.outline else None
    fails, lines = [], []
    for p in a.paths:
        f, l = image_report(Path(p).expanduser(), a.aspect, ink)
        fails += f
        lines += l
    finish(lines, fails, a.out)


def finish(lines, fails, out):
    text = "\n".join([*lines, "", *fails, "",
                      f"Result: {'FAIL' if fails else 'PASS'} ({len(fails)} fail) "
                      f"{time.strftime('%Y-%m-%d %H:%M')}"])
    print(text)
    if out:
        Path(out).expanduser().parent.mkdir(parents=True, exist_ok=True)
        Path(out).expanduser().write_text(text + "\n", encoding="utf-8")
    sys.exit(1 if fails else 0)


def palette_distance(p1, p2):
    """Weighted mean distance from each large colour of one palette to the nearest of the other (both ways)."""
    def one(a, b):
        tot = sum(c for c, _ in a[:8]) or 1
        return sum(c * min(sum((x - y) ** 2 for x, y in zip(col, col2)) ** 0.5 for _, col2 in b[:8])
                   for c, col in a[:8]) / tot
    return (one(p1, p2) + one(p2, p1)) / 2


def cmd_sheet(a):
    paths = [Path(p).expanduser() for p in a.images]
    labels = a.labels.split(",") if a.labels else [str(i + 1) for i in range(len(paths))]
    tw, th, pad, cap = 270, 480, 14, 64
    sheet = Image.new("RGB", (pad + len(paths) * (tw + pad), th + 2 * pad + cap), "#20202A")
    d = ImageDraw.Draw(sheet)
    fails, lines, pals = [], [], []
    for i, (p, lab) in enumerate(zip(paths, labels)):
        im = Image.open(p).convert("RGB")
        _, cols = palette(im)
        pals.append(cols)
        cell = im.resize((tw, round(tw * im.height / im.width)), Image.LANCZOS)
        x = pad + i * (tw + pad)
        sheet.paste(cell.crop((0, 0, tw, min(th, cell.height))), (x, pad))
        if abs(im.width / im.height - 9 / 16) < 0.01:
            s = tw / W
            d.rectangle([x + SAFE[0] * s, pad + SAFE[1] * s, x + SAFE[2] * s, pad + SAFE[3] * s], outline="#00E5FF")
        f, l = image_report(p, "any", None)
        d.text((x, pad + th + 6), f"{lab}: {p.name}"[:44], fill="#FFFFFF")
        d.text((x, pad + th + 24), (l[1].strip() if len(l) > 1 else "")[:44], fill="#C8C8D0")
        lines += l
    if a.distinct:
        for i in range(len(pals)):
            for j in range(i + 1, len(pals)):
                dist = palette_distance(pals[i], pals[j])
                lines.append(f"palette distance {labels[i]}-{labels[j]}: {dist:.0f}")
                if dist < 30:
                    fails.append(f"FAIL alike: {labels[i]} and {labels[j]} share their palette (distance {dist:.0f}, "
                                 "at least 30): two looks that differ only in a shade (skills/toon-image-generation/SKILL.md §3)")
    out = Path(a.out).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    out.with_suffix(".json").write_text(json.dumps([str(p.resolve()) for p in paths], ensure_ascii=False), encoding="utf-8")
    lines.insert(0, f"sheet: {out} ({len(paths)} images)")
    finish(lines, fails, out.with_suffix(".txt"))


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def cmd_pick(a):
    sheet_txt = Path(a.sheet).expanduser().with_suffix(".txt")
    if not sheet_txt.is_file():
        raise SystemExit(f"no {sheet_txt}: run toon_check.py sheet first")
    files = [l.split(": ", 1)[0] for l in sheet_txt.read_text(encoding="utf-8").splitlines()
             if l and not l.startswith((" ", "sheet:", "palette", "FAIL", "Result"))]
    if not (1 <= a.choose <= len(files)):
        raise SystemExit(f"--choose {a.choose}: the sheet has {len(files)} images")
    if len((a.why or "").split()) < 4 or (len(files) > 1 and len((a.rejected or "").split()) < 3):
        raise SystemExit("write why the chosen one won (--why) and why each other lost (--rejected)")
    folder = Path(a.sheet).expanduser().parent
    listed = Path(a.sheet).expanduser().with_suffix(".json")
    known = [Path(p) for p in json.loads(listed.read_text(encoding="utf-8"))] if listed.is_file() else []
    if a.image:
        chosen = Path(a.image).expanduser()
    elif len(known) == len(files):          # the very file on the sheet, not one of the same name in another version
        chosen = known[a.choose - 1]
    else:
        chosen = next((p for p in folder.rglob(files[a.choose - 1])), None)
    if chosen is None or not chosen.is_file():
        raise SystemExit(f"pick: {chosen or files[a.choose - 1]} is not there")
    fails, lines = image_report(chosen, "9:16" if a.chosen else "any", hex_rgb(a.outline) if a.outline else None)
    rec = {"chosen": chosen.name, "path": str(chosen), "sha256": sha(chosen), "why": a.why, "rejected": a.rejected,
           "candidates": files, "numbers": [l.strip() for l in lines[1:]], "picked": time.strftime("%Y-%m-%d %H:%M")}
    if a.image:
        rec["edited_from"] = files[a.choose - 1]
    if a.chosen and not fails:
        dest = Path(a.chosen).expanduser()
        dest.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(chosen) as im:
            ImageOps.fit(im.convert("RGB"), (W, H), Image.LANCZOS).save(dest)
        rec["saved"] = str(dest)
        lines.append(f"saved: {dest} (1080x1920)")
    out = Path(a.out).expanduser() if a.out else folder / "pick.json"
    out.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines.insert(0, f"pick: {rec['chosen']} -> {out}")
    finish(lines, fails, Path(a.chosen).expanduser().parent / "check.txt" if a.chosen else None)


def checker(w, h, s=24):
    im = Image.new("RGB", (w, h), "#CFCFD6")
    d = ImageDraw.Draw(im)
    for y in range(0, h, s):
        for x in range((y // s) % 2 * s, w, 2 * s):
            d.rectangle([x, y, x + s - 1, y + s - 1], fill="#ECECF0")
    return im



def edge_band(alpha, width):
    """Opaque pixels within `width` px inward of the alpha edge (numpy bool)."""
    n = np()
    m = Image.fromarray(((alpha >= 128) * 255).astype(n.uint8))
    er = m
    for _ in range(max(1, int(round(width)))):
        er = er.filter(ImageFilter.MinFilter(3))
    return (n.asarray(m) > 0) & ~(n.asarray(er) > 0)


def cmd_layers(a):
    n = np()
    man_path = Path(a.manifest).expanduser()
    base = man_path.parent
    man = json.loads(man_path.read_text(encoding="utf-8"))
    out = Path(a.out).expanduser() if a.out else base / "qa"
    out.mkdir(parents=True, exist_ok=True)
    fails, lines = [], [f"layers: {man_path} (scene {man.get('scene', '?')})"]
    ol = man.get("outline") or {}
    ink = hex_rgb(ol["color"]) if ol.get("color") else None
    min_w = float(a.min_outline or ol.get("width") or 6)
    if ink is None:
        fails.append("FAIL outline: the manifest has no outline colour (style/style-sheet.md)")
    layers = man.get("layers") or []
    names = [l.get("name") for l in layers]
    if len(layers) < 3:
        fails.append(f"FAIL count: {len(layers)} layer(s); a scene is a background plate and at least two elements")
    if len(set(names)) != len(names):
        fails.append("FAIL count: repeated layer names: " + ", ".join(sorted({x for x in names if names.count(x) > 1})))
    loaded = []
    for l in layers:
        p = base / l.get("file", "")
        role = l.get("role")
        if role not in ROLES:
            fails.append(f"FAIL files: {l.get('name')}: role {role!r} is not one of {sorted(ROLES)}")
        if not p.is_file():
            fails.append(f"FAIL files: {l.get('name')}: {p} is missing")
            continue
        im = Image.open(p)
        if im.size != (W, H) or im.mode != "RGBA":
            fails.append(f"FAIL files: {p.name} is {im.size[0]}x{im.size[1]} {im.mode}; layers are exported canvas-sized "
                         "RGBA PNGs (file.export.layersToFiles, trim false)")
            im = im.convert("RGBA").resize((W, H))
        arr = n.asarray(im, n.uint8)
        alpha = arr[:, :, 3]
        loaded.append((l, im, arr, alpha))
        opaque = int((alpha >= 250).sum())
        row = f"  {l.get('name')}: {role}, {opaque / (W * H):.1%} of the frame"
        if role == "background":
            if (alpha >= 250).mean() < 0.995:
                fails.append(f"FAIL plate: {l.get('name')} covers {(alpha >= 250).mean():.1%} of the frame; the background "
                             "plate is opaque everywhere, drawn whole behind every element (rules/STYLE.md §4)")
        else:
            if opaque == 0 or (alpha == 0).sum() == 0:
                fails.append(f"FAIL alpha: {l.get('name')} has {'no opaque' if opaque == 0 else 'no transparent'} pixels")
        if ink is not None and role in ("element", "character-part") and opaque > 0:
            band = edge_band(alpha, min_w)
            px = arr[band][:, :3].astype(n.float32)
            on = float((n.sqrt(((px - n.array(ink, n.float32)) ** 2).sum(axis=1)) < 60).mean()) if len(px) else 0.0
            row += f", outline band {on:.0%}"
            if on < OUTLINE_FAIL:
                fails.append(f"FAIL outline: {l.get('name')}: {on:.0%} of its {min_w:g}-px edge band is the outline colour "
                             f"(at least {OUTLINE_FAIL:.0%}): draw the thick outline into the layer's own pixels "
                             "(rules/STYLE.md §2)")
        if l.get("meaning") and opaque:
            ys, xs = n.where(alpha >= 128)
            x0, x1, y0, y1 = int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())
            if x0 < SAFE[0] or x1 > SAFE[2] or y0 < SAFE[1] or y1 > SAFE[3]:
                fails.append(f"FAIL safe: {l.get('name')} spans x {x0}-{x1}, y {y0}-{y1}; what carries meaning stays in "
                             f"x {SAFE[0]}-{SAFE[2]}, y {SAFE[1]}-{SAFE[3]} (rules/REELS-FORMAT.md §2)")
        if l.get("moves"):
            pv = l.get("pivot")
            if not (isinstance(pv, list) and len(pv) == 2):
                fails.append(f"FAIL pivot: {l.get('name')} moves but has no pivot [x, y] (its joint, where it turns)")
            elif opaque:
                ys, xs = n.where(alpha >= 128)
                dmin = float(n.sqrt((xs - pv[0]) ** 2 + (ys - pv[1]) ** 2).min())
                row += f", pivot {pv} {dmin:.0f} px from its pixels"
        lines.append(row)
    # composite, holes, hidden parts, drift
    comp = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    above = n.zeros((H, W), bool)
    for l, im, arr, alpha in reversed(loaded):
        if l.get("moves"):
            hidden = int(((alpha >= 250) & above).sum())
            lines.append(f"  {l.get('name')}: {hidden} px drawn under the layers above (its hidden part)")
        above |= alpha >= 250
    for l, im, arr, alpha in loaded:
        comp.alpha_composite(im)
    holes = float((n.asarray(comp)[:, :, 3] < 250).mean())
    if loaded and holes > 0.005:
        fails.append(f"FAIL plate: the composite is transparent over {holes:.1%} of the frame")
    ref_img = None
    if man.get("reference"):
        rp = (base / man["reference"]).resolve()
        if rp.is_file():
            ref_img = Image.open(rp).convert("RGB").resize((W, H), Image.LANCZOS)
            sm = lambda im: n.asarray(im.convert("RGB").resize((270, 480), Image.BILINEAR)
                                      .filter(ImageFilter.GaussianBlur(2)), n.float32)
            diff = n.abs(sm(comp) - sm(ref_img)).mean(axis=2)
            keep = n.ones(diff.shape, bool)
            for ch in man.get("characters") or []:  # characters come from the library in EffectCraft, not these layers
                b = ch.get("box")
                if isinstance(b, list) and len(b) == 4:
                    x0, y0, x1, y1 = (int(v / 4) for v in b)
                    keep[max(0, y0):max(0, y1), max(0, x0):max(0, x1)] = False
            drift = float(diff[keep].mean()) if keep.any() else 0.0
            lines.append(f"composite against reference (characters left out): mean difference {drift:.1f}")
        else:
            fails.append(f"FAIL reference: {rp} not found; the manifest's reference is the approved generated image")
    else:
        fails.append("FAIL reference: the manifest names no reference (../gen/chosen.png)")
    # contact sheet
    tw, th, pad = 216, 384, 10
    cells = ([("reference", ref_img)] if ref_img is not None else []) + [("composite", comp)] + \
            [(l.get("name"), im) for l, im, _, _ in loaded]
    cols = min(6, len(cells))
    rows = (len(cells) + cols - 1) // cols
    sheet = Image.new("RGB", (pad + cols * (tw + pad), pad + rows * (th + 26 + pad)), "#20202A")
    d = ImageDraw.Draw(sheet)
    for i, (name, im) in enumerate(cells):
        x, y = pad + (i % cols) * (tw + pad), pad + (i // cols) * (th + 26 + pad)
        bg = checker(tw, th).convert("RGBA")
        bg.alpha_composite(im.convert("RGBA").resize((tw, th), Image.LANCZOS))
        sheet.paste(bg.convert("RGB"), (x, y))
        d.text((x, y + th + 6), str(name)[:34], fill="#FFFFFF")
    sheet.save(out / "contact.png")
    lines.append(f"contact sheet: {out / 'contact.png'}")
    finish(lines, fails, out / "check.txt")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("image")
    p.add_argument("paths", nargs="+")
    p.add_argument("--aspect", default="9:16")
    p.add_argument("--outline", help="the reel's outline colour (#rrggbb, style/style-sheet.md), for the outline numbers")
    p.add_argument("--out")
    p.set_defaults(fn=cmd_image)
    p = sub.add_parser("sheet")
    p.add_argument("--images", nargs="+", required=True)
    p.add_argument("--labels")
    p.add_argument("--distinct", action="store_true", help="the style board: FAIL two images with one palette")
    p.add_argument("--out", required=True)
    p.set_defaults(fn=cmd_sheet)
    p = sub.add_parser("pick")
    p.add_argument("--sheet", required=True)
    p.add_argument("--choose", type=int, required=True)
    p.add_argument("--why", required=True)
    p.add_argument("--rejected", default="")
    p.add_argument("--image", help="the edited image that replaces the chosen candidate")
    p.add_argument("--outline", help="the reel's outline colour (#rrggbb), for the outline numbers")
    p.add_argument("--chosen", help="save the choice here at 1080x1920, with check.txt beside it")
    p.add_argument("--out")
    p.set_defaults(fn=cmd_pick)
    p = sub.add_parser("layers")
    p.add_argument("--manifest", required=True)
    p.add_argument("--min-outline", type=float)
    p.add_argument("--out")
    p.set_defaults(fn=cmd_layers)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
