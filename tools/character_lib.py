#!/usr/bin/env python3
"""The character library: characters drawn once in PhotoCraft as layered parts, expressions and poses, rigged once in
EffectCraft, and reused in every scene and every reel (skills/character-library/SKILL.md).

  python3 tools/character_lib.py lookup <words> [--registry assets/characters.jsonl]
  python3 tools/character_lib.py check <library>/characters/<id> [--parts-only] [--out <report.txt>]
  python3 tools/character_lib.py sheet <library>/characters/<id> [--out <sheet.png>]
  python3 tools/character_lib.py register <library>/characters/<id> --drive "BOLDTOON-library/characters/<id>" \
      [--registry assets/characters.jsonl] [--reel <video-id>]

lookup    search the registry (assets/characters.jsonl in this repository) by id, name, description, expression or
          pose, before any new character is made (stage 03). Prints one line per match, newest version first.
check     the character's manifest.json against its files. FAIL (exit 1):
            manifest   a missing key (id, name, version, description, style.outline.color, style.outline.width, canvas,
                       views), an id that is not lower-case latin letters, digits and dashes, or a version under 1
            parts      a view with fewer than 4 parts, a part file that is missing, not RGBA or not the canvas size, a
                       parent that is not a part of the same view, a parent loop, a part with a parent and no pivot, or
                       a pivot over 40 px from its part's pixels (a part turns at its joint, which lies on the part:
                       skills/character-library/SKILL.md §3)
            flat       a part whose pixels are not flat fills (tools/toon_check.py, the same limit as scene layers)
            outline    a part whose edge band is under half outline-coloured (draw the outline into the part's pixels)
            faces      a view without a «neutral» expression, or an expression file missing or not RGBA
            poses      a pose that turns a part the view lacks
            master     the layered master (.pcraft) of a view missing
            refs       no generated reference sheet in ref/ (the sheet the parts were redrawn over)
            rig        no EffectCraft rig (.ecproj); --parts-only checks the parts before the rig is built
                       (skills/character-library/SKILL.md §3) and says in its report that the rig was not checked
          There are no warnings (Rafat, 2026-12-21): a measure either fails or is not made.
sheet     a contact sheet: every view assembled from its parts in manifest order, each part on a checker with its
          pivot, and the head with each expression laid over it. Written beside the manifest (sheet.png).
register  append the character's current version to the registry (one JSON line: id, name, description, version,
          Drive folder, views, expressions, poses, outline, the reel it was made or extended for, date). The lines
          go to the repository in a small pull request after the gate approves the character (stage 03).

manifest.json (skills/character-library/SKILL.md §3), paths relative to the character folder:
  {"id": "maya", "name": "مايا", "version": 1, "description": "<one line, what she looks like>",
   "style": {"outline": {"color": "#1E1A2B", "width": 10}, "colors": {"skin": "#F2C9A0", ...}},
   "canvas": [1080, 1920], "refs": ["ref/turnaround.png", "ref/faces.png"],
   "views": {"front": {"master": "v1/front.pcraft",
                       "parts": [{"name": "torso", "file": "v1/front/torso.png", "parent": null, "pivot": [540, 1180]},
                                 {"name": "head", "file": "v1/front/head.png", "parent": "torso", "pivot": [540, 900]}],
                       "expressions": {"neutral": ["v1/front/face-neutral-eyes.png", "v1/front/face-neutral-mouth.png"]},
                       "poses": [{"name": "points-up", "rotations": {"arm-r-upper": -70, "arm-r-lower": -20}}]}},
   "rig": "v1/rig.ecproj", "used_in": ["2027-sleep-science"]}
Needs Pillow and numpy (and tools/toon_check.py beside it).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import toon_check as tc  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
REGISTRY = REPO / "assets" / "characters.jsonl"


def load(folder: Path) -> dict:
    p = folder / "manifest.json"
    if not p.is_file():
        raise SystemExit(f"no manifest.json in {folder}")
    return json.loads(p.read_text(encoding="utf-8"))


def cmd_lookup(a):
    reg = Path(a.registry).expanduser()
    if not reg.is_file():
        print(f"no registry at {reg}: no characters yet")
        return
    words = [w.lower() for w in a.words]
    rows = [json.loads(l) for l in reg.read_text(encoding="utf-8").splitlines() if l.strip()]
    hits = [r for r in rows if all(w in json.dumps(r, ensure_ascii=False).lower() for w in words)]
    hits.sort(key=lambda r: (r.get("id", ""), -int(r.get("version", 0))))
    seen = set()
    for r in hits:
        tag = "" if r["id"] not in seen else "  (older)"
        seen.add(r["id"])
        print(f"{r['id']} v{r.get('version')}: {r.get('name')} | {r.get('description')} | views {', '.join(r.get('views', []))} | "
              f"expressions {', '.join(r.get('expressions', []))} | poses {', '.join(r.get('poses', []))} | "
              f"{r.get('drive')}{tag}")
    if not hits:
        print("no match: a new character (stage 03, skills/character-library/SKILL.md §2)")


def cmd_check(a):
    n = tc.np()
    folder = Path(a.folder).expanduser()
    m = load(folder)
    fails, lines = [], [f"character: {folder}"]
    for key in ("id", "name", "version", "description", "canvas", "views"):
        if key not in m:
            fails.append(f"FAIL manifest: no {key}")
    ol = (m.get("style") or {}).get("outline") or {}
    if not ol.get("color") or not ol.get("width"):
        fails.append("FAIL manifest: style.outline.color and style.outline.width are required")
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", str(m.get("id", ""))):
        fails.append(f"FAIL manifest: id {m.get('id')!r}: lower-case latin letters, digits and dashes")
    if int(m.get("version", 0) or 0) < 1:
        fails.append("FAIL manifest: version starts at 1")
    cw, ch = (m.get("canvas") or [1080, 1920])[:2]
    ink = tc.hex_rgb(ol["color"]) if ol.get("color") else None
    width = float(ol.get("width") or 6)
    for vname, v in (m.get("views") or {}).items():
        parts = v.get("parts") or []
        names = {p.get("name") for p in parts}
        lines.append(f"view {vname}: {len(parts)} parts, {len(v.get('expressions') or {})} expressions, "
                     f"{len(v.get('poses') or [])} poses")
        if not v.get("master") or not (folder / v["master"]).is_file():
            fails.append(f"FAIL master: {vname}: the layered master (.pcraft) {v.get('master')} is missing")
        if len(parts) < 4:
            fails.append(f"FAIL parts: {vname} has {len(parts)} parts; a character that moves is at least head, torso and "
                         "two limbs (skills/character-library/SKILL.md §3)")
        parent = {p.get("name"): p.get("parent") for p in parts}
        for p in parts:
            nm, f = p.get("name"), folder / str(p.get("file", ""))
            if p.get("parent") and p["parent"] not in names:
                fails.append(f"FAIL parts: {vname}/{nm}: parent {p['parent']!r} is not a part of this view")
            seen, cur = set(), nm
            while cur and parent.get(cur):
                if cur in seen:
                    fails.append(f"FAIL parts: {vname}/{nm}: a parent loop")
                    break
                seen.add(cur)
                cur = parent.get(cur)
            if not f.is_file():
                fails.append(f"FAIL parts: {vname}/{nm}: {f} is missing")
                continue
            im = Image.open(f)
            if im.mode != "RGBA" or im.size != (cw, ch):
                fails.append(f"FAIL parts: {vname}/{nm}: {im.size[0]}x{im.size[1]} {im.mode}, not {cw}x{ch} RGBA")
                im = im.convert("RGBA").resize((cw, ch))
            arr = n.asarray(im, n.uint8)
            alpha = arr[:, :, 3]
            opaque = int((alpha >= 250).sum())
            row = f"  {vname}/{nm}: {opaque} px"
            if opaque >= 5000:
                share, k = tc.layer_flat(arr, alpha)
                row += f", flat {share:.0%} in {k} colours"
                if share < tc.FLAT_MAJOR:
                    fails.append(f"FAIL flat: {vname}/{nm}: {share:.0%} in its large colours (at least {tc.FLAT_MAJOR:.0%})")
            if ink is not None and opaque:
                band = tc.edge_band(alpha, width)
                px = arr[band][:, :3].astype(n.float32)
                on = float((n.sqrt(((px - n.array(ink, n.float32)) ** 2).sum(axis=1)) < 60).mean()) if len(px) else 0.0
                row += f", outline band {on:.0%}"
                if on < tc.OUTLINE_FAIL:
                    fails.append(f"FAIL outline: {vname}/{nm}: {on:.0%} of its edge band is the outline colour")
            if p.get("parent"):
                pv = p.get("pivot")
                if not (isinstance(pv, list) and len(pv) == 2):
                    fails.append(f"FAIL parts: {vname}/{nm} hangs from {p['parent']} but has no pivot [x, y]")
                elif opaque:
                    ys, xs = n.where(alpha >= 128)
                    d = float(n.sqrt((xs - pv[0]) ** 2 + (ys - pv[1]) ** 2).min())
                    if d > 40:
                        fails.append(f"FAIL parts: {vname}/{nm} pivot {pv} is {d:.0f} px from its pixels; a part turns at "
                                     "its joint, on the part itself")
            lines.append(row)
        faces = v.get("expressions") or {}
        if "neutral" not in faces:
            fails.append(f"FAIL faces: {vname} has no «neutral» expression")
        for ename, files in faces.items():
            for f in files if isinstance(files, list) else [files]:
                fp = folder / f
                if not fp.is_file():
                    fails.append(f"FAIL faces: {vname}/{ename}: {fp} is missing")
                elif Image.open(fp).mode != "RGBA":
                    fails.append(f"FAIL faces: {vname}/{ename}: {fp.name} is not RGBA")
        for pose in v.get("poses") or []:
            for part in (pose.get("rotations") or {}):
                if part not in names:
                    fails.append(f"FAIL poses: {vname}/{pose.get('name')} turns {part!r}, which this view lacks")
    if a.parts_only:
        lines.append("rig: not checked (--parts-only); check again without it once the rig is saved")
    elif not m.get("rig") or not (folder / m["rig"]).is_file():
        fails.append("FAIL rig: no EffectCraft rig (.ecproj) (skills/character-library/SKILL.md §5)")
    if not any((folder / r).is_file() for r in m.get("refs") or []):
        fails.append("FAIL refs: no reference sheet in ref/ (the generated sheet the parts were redrawn over)")
    tc.finish(lines, fails, a.out or folder / "check.txt")


def cmd_sheet(a):
    folder = Path(a.folder).expanduser()
    m = load(folder)
    cw, ch = (m.get("canvas") or [1080, 1920])[:2]
    tw, th, pad = 180, round(180 * ch / cw), 10
    cells = []
    for vname, v in (m.get("views") or {}).items():
        parts = [p for p in v.get("parts") or [] if (folder / str(p.get("file", ""))).is_file()]
        whole = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        for p in parts:
            whole.alpha_composite(Image.open(folder / p["file"]).convert("RGBA"))
        cells.append((f"{vname}: assembled", whole, None))
        for p in parts:
            cells.append((f"{vname}/{p['name']}", Image.open(folder / p["file"]).convert("RGBA"), p.get("pivot")))
        for ename, files in (v.get("expressions") or {}).items():
            face = whole.copy()
            for f in files if isinstance(files, list) else [files]:
                if (folder / f).is_file():
                    face.alpha_composite(Image.open(folder / f).convert("RGBA"))
            cells.append((f"{vname} face: {ename}", face, None))
    cols = min(6, max(1, len(cells)))
    rows = (len(cells) + cols - 1) // cols
    sheet = Image.new("RGB", (pad + cols * (tw + pad), pad + rows * (th + 24 + pad)), "#20202A")
    d = ImageDraw.Draw(sheet)
    for i, (name, im, pv) in enumerate(cells):
        x, y = pad + (i % cols) * (tw + pad), pad + (i // cols) * (th + 24 + pad)
        bg = tc.checker(tw, th).convert("RGBA")
        bg.alpha_composite(im.resize((tw, th), Image.LANCZOS))
        sheet.paste(bg.convert("RGB"), (x, y))
        if pv:
            s = tw / cw
            d.ellipse([x + pv[0] * s - 4, y + pv[1] * s - 4, x + pv[0] * s + 4, y + pv[1] * s + 4], outline="#FF2D55", width=2)
        d.text((x, y + th + 5), name[:30], fill="#FFFFFF")
    out = Path(a.out).expanduser() if a.out else folder / "sheet.png"
    sheet.save(out)
    print(f"sheet: {out} ({len(cells)} cells)")


def cmd_register(a):
    folder = Path(a.folder).expanduser()
    m = load(folder)
    views = m.get("views") or {}
    row = {"id": m.get("id"), "name": m.get("name"), "description": m.get("description"), "version": m.get("version"),
           "drive": a.drive, "views": sorted(views),
           "expressions": sorted({e for v in views.values() for e in (v.get("expressions") or {})}),
           "poses": sorted({p.get("name") for v in views.values() for p in (v.get("poses") or [])}),
           "outline": (m.get("style") or {}).get("outline"), "reel": a.reel,
           "registered": time.strftime("%Y-%m-%d")}
    reg = Path(a.registry).expanduser()
    reg.parent.mkdir(parents=True, exist_ok=True)
    with reg.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"registered {row['id']} v{row['version']} in {reg}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("lookup")
    p.add_argument("words", nargs="+")
    p.add_argument("--registry", default=str(REGISTRY))
    p.set_defaults(fn=cmd_lookup)
    p = sub.add_parser("check")
    p.add_argument("folder")
    p.add_argument("--parts-only", action="store_true", help="the parts before the rig is built: the rig is not checked")
    p.add_argument("--out")
    p.set_defaults(fn=cmd_check)
    p = sub.add_parser("sheet")
    p.add_argument("folder")
    p.add_argument("--out")
    p.set_defaults(fn=cmd_sheet)
    p = sub.add_parser("register")
    p.add_argument("folder")
    p.add_argument("--drive", required=True)
    p.add_argument("--registry", default=str(REGISTRY))
    p.add_argument("--reel")
    p.set_defaults(fn=cmd_register)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
