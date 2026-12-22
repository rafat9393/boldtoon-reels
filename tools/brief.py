#!/usr/bin/env python3
"""Print, in one command, exactly what the executor needs to read, and nothing else.

  python3 tools/brief.py stage 06 [--have 03,05] [--part cast]
  python3 tools/brief.py scene <video> S03
  python3 tools/brief.py sounds <video>

stage   the stage's card (stages/<NN>-*/STAGE.md), then every file or section its «## اقرأ» list names, whole. --have:
        stages already read in this task; what their lists hold is not printed again. --part cast: only the card's second
        list, «## اقرأ ... --part cast», for a scene or a reel with characters. The last line is «نهاية القراءة»: an
        output without it was cut, and the files are then opened one by one.
scene   one scene from the video folder: its row and card in the newest script/scenes-v<k>.md, its cast rows, the state
        the scene before it ends in, its lines with their times inside the scene (voice/timings.json), its text cards
        with the numbers their typing takes in EffectCraft, its layers and pivots (layers.json), and what is not there yet.
sounds  every moment of the staging tables that has a sound, with its time in the whole reel (stage 08).

It only reads, and it invents nothing: every number comes from the approved files. Standard library only.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from script_check import cells, expand, parse_script, western  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
FPS, TYPE_MAX_FRAMES = 30, 24          # rules/ARABIC-TEXT.md §6: a line is typed in 0.8 s at most
BULLET = re.compile(r"^- `([^`]+)`(.*)$")
SECTION = re.compile(r"^(#{2,4})\s+(\d+(?:\.\d+)?)(?:\.)?\s")


def die(msg):
    sys.exit("brief: " + msg)


# ---------- stage ----------

def card_of(stage: str) -> Path:
    hits = sorted((REPO / "stages").glob(f"{stage}-*/STAGE.md"))
    if not hits:
        die(f"no stage {stage}: 01 to 08")
    return hits[0]


def reading(card: Path, part: str | None = None) -> list[tuple[str, str | None]]:
    """(path, section) pairs of the card's reading list, a section being None for a whole file. part None is the main
    list, headed «## اقرأ» alone; otherwise the list whose heading names --part <part>."""
    out, on = [], False
    for line in card.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            head = line[3:].strip()
            on = head == "اقرأ" if part is None else head.startswith("اقرأ") and f"--part {part}" in head
            continue
        m = BULLET.match(line) if on else None
        if not m:
            continue
        path, rest = m.group(1), m.group(2)
        found = re.findall(r"§(\d+(?:\.\d+)?)(?:\s*–\s*§(\d+(?:\.\d+)?))?", rest)
        if not found:
            out.append((path, None))
        for a, b in found:
            if b:
                out += [(path, str(n)) for n in range(int(a.split(".")[0]), int(b.split(".")[0]) + 1)]
            else:
                out.append((path, a))
    return out


def sections(path: Path) -> tuple[list[str], dict[str, tuple[int, int]]]:
    """The file's lines without a skill's front matter, and the line range of each numbered heading."""
    lines = path.read_text(encoding="utf-8").splitlines()
    if lines and lines[0] == "---" and "---" in lines[1:]:
        lines = lines[lines.index("---", 1) + 1:]
    heads, fence = [], False
    for i, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            fence = not fence
        m = None if fence else re.match(r"^(#{1,6})\s", line)
        if m:
            s = SECTION.match(line)
            heads.append((i, len(m.group(1)), s.group(2) if s else None))
    out = {}
    for k, (i, level, num) in enumerate(heads):
        if num and num not in out:
            end = next((j for j, lv, _ in heads[k + 1:] if lv <= level), len(lines))
            out[num] = (i, end)
    return lines, out


def cmd_stage(a):
    card = card_of(a.stage)
    want = reading(card, a.part)
    if a.part and not want:
        die(f"{card.relative_to(REPO)} has no reading list for --part {a.part}")
    have: set[tuple[str, str | None]] = set()
    for st in [x.strip() for x in (a.have or "").split(",") if x.strip()]:
        num, _, part = st.partition("-")
        have |= set(reading(card_of(num), part or None))
    if a.part:
        have |= set(reading(card))      # the main list was read before the second one
    chunks = []
    if not a.part:
        chunks.append((str(card.relative_to(REPO)), card.read_text(encoding="utf-8").strip()))
    skipped = []
    for path in dict.fromkeys(p for p, _ in want):
        f = REPO / path
        if not f.is_file():
            die(f"{card.relative_to(REPO)} names {path}, which is not in the repository")
        lines, secs = sections(f)
        nums = [s for p, s in want if p == path]
        done = [s for p, s in have if p == path]
        if None in done or all(n in done for n in nums):
            skipped.append(path)
            continue
        if None in nums:
            chunks.append((path, "\n".join(lines).strip()))
            continue
        for n in nums:
            if n not in secs:
                die(f"{card.relative_to(REPO)} names {path} §{n}, which is not there")
        todo = [n for n in nums if n not in done]
        body = "\n\n".join("\n".join(lines[slice(*secs[n])]).strip() for n in todo)
        chunks.append((f"{path} §{'، §'.join(todo)}", body))
    for title, body in chunks:
        print(f"===== {title} =====\n\n{body}\n")
    if skipped:
        print("قُرئ من قبل ولم يُطبع: " + "، ".join(skipped))
    print(f"نهاية القراءة. الملفات: {len(chunks)}، الحروف: {sum(len(b) for _, b in chunks)}.")


# ---------- the video folder ----------

def newest(folder: Path, pattern: str, kind: str) -> Path | None:
    """The highest version v<k> of a file or a folder."""
    hits = [(int(m.group(1)), p) for p in folder.glob(pattern) if (m := re.search(r"v(\d+)(?:\.md)?$", p.name))]
    hits = [(k, p) for k, p in hits if (p.is_file() if kind == "file" else p.is_dir())]
    return max(hits)[1] if hits else None


def field(text: str, label: str) -> str:
    m = re.search(r"^\s*(?:-\s*)?\*\*" + re.escape(label) + r"\*\*[^:\n]*:[ \t]*(.*(?:\n(?![-#|]|\s*$).*)*)", text, flags=re.M)
    return re.sub(r"\s+", " ", m.group(1)).strip() if m else ""


def load_scenes(video: Path):
    f = newest(video / "script", "scenes-v*.md", "file")
    if f is None:
        die(f"no script/scenes-v<k>.md in {video}")
    text = f.read_text(encoding="utf-8")
    parts = re.split(r"^###\s+(S\d{2,3})\b(.*)$", text, flags=re.M)
    cards = {}
    for sid, title, body in zip(parts[1::3], parts[2::3], parts[3::3]):
        cards[sid] = (title.strip(" :"), re.split(r"^#{1,2}\s", body, maxsplit=1, flags=re.M)[0].strip())
    rows = {}
    for r in text.splitlines():
        c = cells(r) if r.strip().startswith("|") else []
        if c and re.fullmatch(r"S\d{2,3}", c[0]) and len(c) >= 4 and c[0] not in rows:
            rows[c[0]] = (r.strip(), c)
    return f, parts[0], rows, cards


def load_timings(video: Path) -> dict:
    f = video / "voice" / "timings.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}


def span(timings: dict, sid: str) -> tuple[int, int] | None:
    """A scene's first frame and the frame after its last, on the whole reel's frame grid: the scenes' frames add up to
    the reel's, with nothing lost in rounding each length alone."""
    s = (timings.get("scenes") or {}).get(sid)
    return (round(s["start"] * FPS), round(s["end"] * FPS)) if s else None


def typing(start: int, end: int, steps: int, most: int) -> tuple[int, int]:
    """(frames a step holds, frame after the last step) for a line spoken from start to end: 0.8 s at most, done when
    the speech ends if that is sooner, one frame a step at least (rules/ARABIC-TEXT.md §6)."""
    room = min(TYPE_MAX_FRAMES, end - start)
    per = max(1, min(most, room // max(1, steps)))
    return per, start + per * steps


def cmd_scene(a):
    video = Path(a.video).expanduser().resolve()
    sid = a.scene
    f, head, rows, cards = load_scenes(video)
    if sid not in rows or sid not in cards:
        die(f"{sid} is not in {f.name}: " + "، ".join(rows))
    missing = []
    title, body = cards[sid]
    header = next((r.strip() for r in head.splitlines() if r.strip().startswith("| المشهد")), "")
    print(f"# {sid}: {title}   (من {f.relative_to(video)})\n")
    print("النظام المختار: " + field(head, "النظام المختار"))
    print("الهوية: " + field(head, "الهوية") + "\n")
    print(header + "\n" + rows[sid][0] + "\n")
    order = list(rows)
    k = order.index(sid)
    if k and order[k - 1] in cards:
        print(f"آخر المشهد الذي قبله ({order[k - 1]}): " + field(cards[order[k - 1]][1], "الحالة في آخر المشهد") + "\n")
    print(body + "\n")
    used = set(re.findall(r"\bC\d{2,3}\b", body))
    for r in head.splitlines():
        c = cells(r) if r.strip().startswith("|") else []
        if c and c[0] in used:
            print("الطاقم: " + r.strip())

    # the lines, in the voice's time
    script = newest(video / "script", "script-v*.md", "file")
    texts = {}
    if script:
        texts = {c[0]: c for c in parse_script(script.read_text(encoding="utf-8"))[0] if len(c) >= 3}
    ids = expand(rows[sid][1][2], list(texts)) or []
    timings = load_timings(video)
    sp = span(timings, sid)
    times = timings.get("lines") or {}
    print("\n## الأزمنة داخل المشهد (ث)\n")
    if sp is None:
        missing.append("voice/timings.json بلا أزمنة المشاهد: شغّل voice_check.py ومعه --scenes")
        for i in ids:
            print(f"- {i}: {texts[i][1] if i in texts else ''}")
    else:
        s0, s1 = sp
        audio = timings.get("audio") or {}
        print(f"مدة المشهد {(s1 - s0) / FPS:.3f} ث = {s1 - s0} إطارًا. يبدأ في الريل عند {s0 / FPS:.3f} ث. "
              f"الصوت: {audio.get('file', '')}")
        hold = (timings.get("reel") or {}).get("hold_after_voice") or 0
        last = k == len(order) - 1
        if last and hold:
            print(f"آخر {hold:g} ث بعد الصوت: الصورة الأخيرة وآخر سطر يبقيان.")
        print("\n| السطر | النص | الرمز | يبدأ نطقه | ينتهي نطقه |\n|---|---|---|---|---|")
        for i in ids:
            t = times.get(i)
            if t is None:
                missing.append(f"زمن السطر {i} في voice/timings.json")
                continue
            print(f"| {i} | {texts[i][1] if i in texts else ''} | {texts[i][2] if i in texts else ''} | "
                  f"{(round(t['start'] * FPS) - s0) / FPS:.3f} | {(round(t['end'] * FPS) - s0) / FPS:.3f} |")

    # the text cards and their typing
    tv = newest(video / "text", "v*", "dir") if (video / "text").is_dir() else None
    made = {}
    for cj in sorted(tv.rglob("cards.json")) if tv else []:
        d = json.loads(cj.read_text(encoding="utf-8"))
        for c in d.get("cards") or []:
            made[c["id"]] = (cj.parent, d, c)
    if any(i in made for i in ids):
        print("\n## بطاقات النص\n\n| السطر | الملف | المقاس | الخطوات | `frameRate` للتسلسل | تبدأ الكتابة | تنتهي وتبدأ البطاقة | لون النص والمفتاحية |"
              "\n|---|---|---|---|---|---|---|---|")
        for i in ids:
            if i not in made:
                missing.append(f"بطاقة السطر {i}")
                continue
            folder, d, c = made[i]
            t, ty = times.get(i), c.get("type") or {}
            steps, rate, b, e = ty.get("steps", 0), "", "", ""
            if t and sp and steps:
                st, en = round(t["start"] * FPS) - sp[0], round(t["end"] * FPS) - sp[0]
                per, stop = typing(st, en, steps, ty.get("max_frames_per_step", 1))
                rate, b, e = f"{FPS / per:g}", f"{st / FPS:.3f}", f"{stop / FPS:.3f}"
            print(f"| {i} | {folder / c['file']} | {c['size'][0]}×{c['size'][1]} | {steps} | {rate} | {b} | {e} | "
                  f"{d.get('ink')}، {d.get('accent')} |")
    elif ids:
        missing.append("بطاقات النص (المرحلة 05)")

    # the layers
    layers = video / "scenes" / sid / "layers"
    lj = layers / "layers.json"
    if lj.is_file():
        m = json.loads(lj.read_text(encoding="utf-8"))
        print(f"\n## الطبقات (من الأسفل إلى الأعلى)، {layers / (sid + '.pcraft')}\n\nالحد: {json.dumps(m.get('outline'), ensure_ascii=False)}\n"
              "\n| الطبقة | الدور | تتحرك | المفصل | تحمل معنى |\n|---|---|---|---|---|")
        for x in m.get("layers") or []:
            print(f"| {x.get('name')} | {x.get('role')} | {'نعم' if x.get('moves') else '-'} | {x.get('pivot') or '-'} | "
                  f"{'نعم' if x.get('meaning') else '-'} |")
        lib = Path(os.environ.get("BOLDTOON_ROOT", "~/boldtoon")).expanduser() / "library" / "characters"
        for c in m.get("characters") or []:
            rig = lib / str(c.get("id")) / f"v{c.get('version')}" / "rig.ecproj"
            print(f"\nشخصية: {json.dumps(c, ensure_ascii=False)}\nهيكلها: {rig}")
            if not rig.is_file():
                missing.append(f"{rig}: اجلبه من المكتبة على Drive")
    else:
        missing.append("layers/layers.json (المرحلة 05)")
    if not (video / "scenes" / sid / "gen" / "chosen.png").is_file():
        missing.append("gen/chosen.png (المرحلة 04)")
    if missing:
        print("\nلا يوجد بعد: " + "؛ ".join(missing) + ".")


def cmd_sounds(a):
    video = Path(a.video).expanduser().resolve()
    f, head, rows, cards = load_scenes(video)
    timings = load_timings(video)
    if not timings.get("scenes"):
        die("voice/timings.json has no scenes: run voice_check.py with --scenes")
    print("جو الموسيقى للريل: " + field(head, "جو الموسيقى للريل"))
    print(f"مدة الريل: {(timings.get('reel') or {}).get('length')} ث\n")
    print(f"لحظات الصوت من {f.relative_to(video)}، بزمنها في الريل:\n\n| في الريل (ث) | المشهد | في المشهد (ث) | يدخل | يخرج أو يتحول | الصوت |\n|---|---|---|---|---|---|")
    n = 0
    for sid in rows:
        sp = span(timings, sid)
        for r in cards.get(sid, ("", ""))[1].splitlines():
            c = cells(r) if r.strip().startswith("|") else []
            if len(c) >= 5 and re.fullmatch(r"\d+(\.\d+)?", western(c[0])) and c[4].strip("-– ") and sp:
                t = float(western(c[0]))
                print(f"| {sp[0] / FPS + t:.2f} | {sid} | {t:g} | {c[1]} | {c[2]} | {c[4]} |")
                n += 1
    print(f"\n{n} لحظة.")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("stage", help="the stage's card and everything its reading list names")
    p.add_argument("stage", choices=[f"{i:02d}" for i in range(1, 9)])
    p.add_argument("--have", help="stages already read in this task: 03,05 (03-cast for a card's second list)")
    p.add_argument("--part", help="the card's second list alone, e.g. cast")
    p.set_defaults(fn=cmd_stage)
    p = sub.add_parser("scene", help="everything one scene needs from the video folder")
    p.add_argument("video"); p.add_argument("scene")
    p.set_defaults(fn=cmd_scene)
    p = sub.add_parser("sounds", help="the reel's sound moments with their times")
    p.add_argument("video")
    p.set_defaults(fn=cmd_sounds)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
