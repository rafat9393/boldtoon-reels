#!/usr/bin/env python3
"""Check what leaves EffectCraft (a scene's PNG sequence) and what leaves FilmCraft (the reel), by the numbers.

  python3 tools/media_check.py scene <video> S03 [--allow static --why "..."]
  python3 tools/media_check.py seq <video>/scenes/S03/frames --frames 270 [--size 1080x1920] [--out <qa folder>]
  python3 tools/media_check.py video <video>/renders/reel-v1.mp4 [--scenes <video>/script/scenes-v2.md] [--timings <video>/voice/timings.json] [--out <qa folder>]
  python3 tools/media_check.py preview <video> --out <video>/renders/preview-v1.mp4 [--scenes S01,S02] [--scale 0.5]

scene (stages 06 and 07, skills/effectcraft-scenes/SKILL.md §7): seq and preview for one scene in one command, with what
      they need taken from the video folder: the frame count and the scene's place in the voice from voice/timings.json,
      the call log scenes/S<nn>/effectcraft-calls.jsonl, Rafat's voice, and the output in scenes/S<nn>/qa/.
seq   (called by scene; alone for an overlay with --alpha): the frame count, numbering without gaps, one size, and
      frozen (more than --freeze identical frames in a row: a moving hold is never frozen). --alpha: an overlay layer
      exported with channels rgba has transparent pixels and something drawn (a glow or a shadow that never reaches full
      opacity passes). Unless --alpha, also the look of the scene (rules/DESIGN.md §7), each a FAIL:
      flat (one colour covers over 60% of the frame: flat fills are the style, rules/STYLE.md, so only a frame that is
      mostly one empty fill fails; uncalibrated until the first real reel), empty (content in under 20% of
      the frame), static (mean change under 0.35 per frame, or more than 15 frames in a row that barely change),
      all-on (fewer than 2 moments after the first 0.4 s where something enters or leaves the frame: everything sat
      on screen from the first frame to the last; a swing, drifting particles or a camera push are not entrances).
      no-change (the scene's end differs from its state a quarter in by under 3 levels: entrances, pulses, sways and
      camera drift with no change of state; rules/DESIGN.md §4). On made-up scenes decorative motion measured 0–0.9 and
      a growth, split or move 7–8.9, so 3 leaves a wide margin on both sides.
      There are no warnings (Rafat, 2026-12-21): a measure either fails or is not made.
      Darkness is allowed (Rafat, 2026-12-20): mean luma is reported, never failed, and a dark or low-contrast frame is
      measured against its own range (stretch(): its 2nd-98th percentile luma stretched toward a 200-level range, at
      most 4.2×), so flat, empty, static and the entrances read a dim scene as they read a lit one. Frames with a full
      range are measured as they are.
      --allow frozen|flat|empty|static|all-on|no-change with --why "<the scene card's reason>" passes that one, and the
      report keeps it as an ALLOWED line with the reason.
      --calls <effectcraft-calls.jsonl>: FAIL when the call log shows no import of the scene's redrawn layers
      (scenes/S<nn>/layers/, or a library character's files), when it imports a generated image (gen/: a reference to
      redraw over, never a picture in the scene, rules/STYLE.md §4), or when fewer than 2 distinct layers get keyframes
      (a scene is built from several layered elements that move on their own, rules/DESIGN.md §2). Only commands that
      ran count: a failed call counts nothing, and a failed batch counts nothing (EffectCraft rolls a batch back when a
      step fails) unless it was sent with atomic false, where the steps before the failed one count.
      Writes contact.png: 16 moments of the scene with their times (--alpha: 8, on a dark and on a light surface).
video (stage 08, rules/REELS-FORMAT.md §1): 1080×1920, 30 fps, 60–90 s, H.264 yuv420p, bt709 where tagged,
      an AAC audio stream (music and sound effects), integrated loudness -14 LUFS ±1 and true peak ≤ -1 dBTP. Writes contact.png:
      a frame every 5 s with the safe area of rules/REELS-FORMAT.md §2 drawn over it.
      --scenes (the approved scene table) or --timings (voice/timings.json, which wins when both are given): the scene
      lengths add up to the reel's length within 2 frames (FAIL otherwise: a scene was cut short, stretched or left out).
      --timings also FAILs a reel that ends before the voice's last line ends, or less than 2 s after the last line
      starts (rules/REELS-FORMAT.md §3: the last picture is held after the voice until then, voice/timings.json "reel"). A check that cannot run (no colour
      primaries tagged, no loudness reading) FAILs: an unmeasured reel does not pass. The order of the clips is read in
      FilmCraft itself (sequence_inspect, skills/filmcraft-assembly/SKILL.md §2).
preview (stages 06 and 07): the scenes' PNG sequences (scenes/S<nn>/frames, in scene order) one after another as an
      H.264 file at half size, with Rafat's voice-over under it (--audio, --audio-start from voice/timings.json), for reviewing motion and cuts at a gate. A review aid only: it is never the reel,
      which is assembled and exported in FilmCraft alone (stage 08). Needs ffmpeg.
FAIL exits 1. Needs Pillow (and numpy for the look checks); video also needs ffprobe and ffmpeg.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

if __name__ == "__main__":     # Pillow and numpy live in the tools' venv (tools/install_tools.sh)
    import venv_python
    venv_python.use()

from PIL import Image, ImageDraw, ImageFilter

LAST_HOLD = 2.0              # rules/REELS-FORMAT.md §3: the last line stays on screen at least 2 s
SAFE = (150, 220, 930, 1480)  # rules/REELS-FORMAT.md §2 (Rafat, 2026-12-21: both side margins, the button column flips with the app language)
# rules/DESIGN.md §7: failure thresholds, not targets. A scene that measures past one of them reads as flat,
# empty or still on a phone. Flat (2026-12-21, BoldToon): raised from 0.45 to 0.60, because flat fills are the style
# (rules/STYLE.md); uncalibrated on a flat-cartoon scene. Mean luma is reported only: dark scenes are allowed (Rafat, 2026-12-20). Calibrated 2026-12-19 on the dull S01 preview (luma 18.6, one colour 91%, content 17.5%,
# change 0.12 per frame, 104 still frames) and on a relit mock of it (53.8, 11%, 27%, 0.68, 1).
LOOK = {"flat": 0.60, "content": 0.20, "motion": 0.35, "still_diff": 0.25, "still_run": 15}
# rules/DESIGN.md §4 (Rafat, 2026-12-21): a scene whose end differs from its state a quarter in by under 3 levels (mean
# change of a blurred, stretched small copy) has not transformed. Calibrated 2026-12-21 on synthetic 3 s scenes over a
# grained gradient: an element pulsing, swaying or held after its entrance scored 0.0-0.9, an element growing, splitting
# or moving to a new state 7.0-8.9.
SYSTEM = {"change": 3.0}
# rules/DESIGN.md §4 and §7: staging. Calibrated 2026-12-20 on a frame of Rafat's second Gemini run (one scale and one
# text card on screen from start to end, with a swing, drifting particles or a camera push: 0-1 moments) and on a
# scene where five elements enter and leave with the words (5 moments).
STAGE = {"cell_std": 9.0, "hold_s": 0.5, "cluster_s": 0.4, "net_cells": 2, "min_events": 2, "start_s": 0.4}
# Dark scenes (Rafat, 2026-12-20): a frame whose luma spans under REF_RANGE levels is stretched toward it before the
# look and staging checks, by at most REF_RANGE / MIN_RANGE (grain alone is never blown up into detail).
REF_RANGE, MIN_RANGE = 200.0, 48.0


def stretch(a):
    """A dim or low-contrast frame (numpy array, luma or RGB, 0-255) stretched toward a full range, measured on its own
    luma percentiles; a frame that already spans REF_RANGE comes back unchanged."""
    import numpy as np
    y = a @ np.array([0.299, 0.587, 0.114], np.float32) if a.ndim == 3 else a
    lo, hi = np.percentile(y, (2, 98))
    k = REF_RANGE / max(float(hi - lo), MIN_RANGE)
    if k <= 1.0:
        return a
    return np.clip((a - lo) * k, 0, 255)


def staging(files: list[Path], fps: int = 30) -> list[tuple[float, int]]:
    """Moments where something enters (+) or leaves (-) the frame: a 16 x 9 grid of cells with real detail on a
    blurred quarter-size copy (the blur hides drifting particles), sampled every 3 frames, a dim frame stretched first.
    A cell that switches and holds the new state for half a second is a change; changes within 0.4 s of a moment's
    first change are one moment (so an element that keeps moving never swallows a later entrance), which counts when
    the cells turning on and those turning off differ by 2 or more (a swing or a sway turns as many on as off)."""
    import numpy as np
    step = 3
    idx = list(range(0, len(files), step))
    occ = []
    for i in idx:
        with Image.open(files[i]) as im:
            g = im.convert("L").resize((270, 480), Image.BILINEAR).filter(ImageFilter.GaussianBlur(2.5))
        occ.append(stretch(np.asarray(g, np.float32)).reshape(16, 30, 9, 30).std(axis=(1, 3)) > STAGE["cell_std"])
    occ = np.array(occ)
    n, T = max(1, round(STAGE["hold_s"] * fps / step)), len(idx)
    changes = []
    for r in range(16):
        for c in range(9):
            s, state = occ[:, r, c], occ[0, r, c]
            for k in range(1, T - n + 1):
                if s[k] != state and (s[k:k + n] == s[k]).all():
                    changes.append((idx[k] / fps, 1 if s[k] else -1))
                    state = s[k]
    changes.sort()
    groups: list[list[tuple[float, int]]] = []
    for t, d in changes:
        if groups and t - groups[-1][0][0] <= STAGE["cluster_s"]:
            groups[-1].append((t, d))
        else:
            groups.append([(t, d)])
    return [(round(g[0][0], 2), sum(d for _, d in g)) for g in groups if abs(sum(d for _, d in g)) >= STAGE["net_cells"]]


KEY_TOOLS = {"add_keyframe", "set_property"}
KEY_COMMANDS = {"prop.addKey", "prop.set", "keys.set", "puppet.addPin", "puppet.movePin", "puppet.recordPin", "puppet.follow"}


def effectcraft_build(calls: Path) -> tuple[set[str], set[str], set[str]]:
    """Read the EffectCraft call log: the redrawn-layer files the scene imported (scenes/S<nn>/layers/... or a library
    character's files under characters/), any generated image it imported (a path with /gen/), and the layers that got
    keyframes or puppet pins (keyed with a time, or a pin command)."""
    layers, gen, keyed = set(), set(), set()

    def steps(e):
        """The commands of one logged call that ran. A failed call ran nothing, but for a batch sent with atomic false,
        whose steps before the failed one stay applied (engine.batch: «step N (command): ...; steps 1–N-1 were
        applied»)."""
        args = e.get("arguments") or {}
        tool = e.get("tool", "")
        if tool in ("batch", "command_batch"):
            todo = args.get("steps") or []
            if isinstance(todo, str):
                try:
                    todo = json.loads(todo)
                except json.JSONDecodeError:
                    todo = []
            if e.get("isError"):
                m = re.search(r"step (\d+)", e.get("text") or "")
                todo = todo[: int(m.group(1)) - 1] if (args.get("atomic") is False and m) else []
            for st in todo:
                if isinstance(st, dict):
                    yield st.get("command") or st.get("id"), st.get("params") or {}
        elif e.get("isError"):
            return
        elif tool in ("execute_command", "command_run"):
            yield args.get("command") or args.get("id"), args.get("params") or {}
        else:
            yield tool, args

    for line in calls.read_text(encoding="utf-8").splitlines():
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if e.get("event") != "call":
            continue
        for cmd, params in steps(e):
            blob = json.dumps(params, ensure_ascii=False)
            if cmd and ("import" in cmd or cmd == "open_project"):
                for path in re.findall(r'"([^"]+\.(?:pcraft|psd|png|ecproj))"', blob):
                    if "/gen/" in path:
                        gen.add(path)
                    elif "/layers/" in path or "/characters/" in path:
                        layers.add(path)
            timed = cmd in KEY_TOOLS and ("time" in params or "keys" in params)
            if timed or cmd in KEY_COMMANDS and (cmd.startswith("puppet") or "time" in params or "frame" in params):
                if params.get("layer") is not None:
                    keyed.add(str(params.get("layer")))
    return layers, gen, keyed


def look_metrics(files: list[Path]) -> dict:
    """Mean luma, largest single-colour share, content share and motion, measured on small copies of the frames; a dim
    or low-contrast frame is measured stretched (stretch()), so darkness alone never reads as flat, empty or still."""
    import numpy as np
    w = np.array([0.299, 0.587, 0.114], np.float32)
    lum, prev, diffs = [], None, []
    for p in files:
        with Image.open(p) as im:
            small = np.asarray(im.convert("RGB").resize((270, 480), Image.BILINEAR), np.float32)
        y = small @ w
        lum.append(float(y.mean()))
        y = stretch(y)
        if prev is not None:
            diffs.append(float(np.abs(y - prev).mean()))
        prev = y
    run = worst = 0
    for v in diffs:
        run = run + 1 if v < LOOK["still_diff"] else 0
        worst = max(worst, run)
    with Image.open(files[len(files) // 2]) as im:
        mid = im.convert("RGB")
    q = stretch(np.asarray(mid.resize((270, 480), Image.BILINEAR), np.float32)).astype(np.int32) >> 3
    _, counts = np.unique(q[..., 0] * 1024 + q[..., 1] * 32 + q[..., 2], return_counts=True)
    content = content_mask(mid)
    # transformation: the scene's state at its end against its state a quarter in (rules/DESIGN.md §4)
    def state(i):
        with Image.open(files[i]) as im:
            return stretch(np.asarray(im.convert("L").resize((135, 240), Image.BILINEAR).filter(ImageFilter.GaussianBlur(1)), np.float32))
    change = float(np.abs(state(round((len(files) - 1) * 0.97)) - state(round((len(files) - 1) * 0.25))).mean())
    return {"luma": float(np.median(lum)), "flat": float(counts.max() / q[..., 0].size), "content": float(content.mean()),
            "motion": float(np.mean(diffs)) if diffs else 0.0, "still_run": worst, "change": change}


def content_mask(img):
    """32 x 18 cells (30 px on a half-size copy) with real detail, plus the cells they enclose: True where there is content."""
    import numpy as np
    a = stretch(np.asarray(img.convert("L").resize((540, 960), Image.BILINEAR).filter(ImageFilter.GaussianBlur(1.5)), np.float32))
    occ = a.reshape(32, 30, 18, 30).std(axis=(1, 3)) > 6
    outside = np.zeros_like(occ)
    stack = [(r, c) for r in range(32) for c in range(18) if (r in (0, 31) or c in (0, 17)) and not occ[r, c]]
    for rc in stack:
        outside[rc] = True
    while stack:
        r, c = stack.pop()
        for nr, nc in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
            if 0 <= nr < 32 and 0 <= nc < 18 and not occ[nr, nc] and not outside[nr, nc]:
                outside[nr, nc] = True
                stack.append((nr, nc))
    return ~outside


def frame_key(p: Path):
    """Frames in the order of their number (frame2 before frame10), whatever the zero padding."""
    m = re.search(r"(\d+)\.png$", p.name, re.I)
    return (int(m.group(1)) if m else -1, p.name)


def out_dir(a, default: Path) -> Path:
    o = Path(a.out).expanduser() if a.out else default
    o.mkdir(parents=True, exist_ok=True)
    return o


def cmd_seq(a):
    sys.exit(1 if seq_check(a) else 0)


def seq_check(a) -> list[str]:
    """The checks of one PNG sequence, printed and written to seq-check.txt; returns the FAIL lines."""
    d = Path(a.dir).expanduser()
    if not d.is_dir():
        sys.exit(f"media_check: no folder {d}")
    files = sorted((p for p in d.iterdir() if p.suffix.lower() == ".png"), key=frame_key)
    fails, notes = [], []
    if not files:
        sys.exit(f"media_check: no PNG in {d}")
    nums = [int(m.group(1)) for m in (re.search(r"(\d+)\.png$", p.name, re.I) for p in files) if m]
    if len(nums) != len(files) or nums != list(range(nums[0], nums[0] + len(nums))):
        fails.append("FAIL numbering: frames are not numbered one after another without gaps")
    if a.frames and len(files) != a.frames:
        fails.append(f"FAIL count: {len(files)} frames, the scene needs {a.frames}")
    want = tuple(int(x) for x in a.size.lower().split("x"))
    sizes, modes, digests = set(), set(), []
    lo, hi = 255, 0
    for p in files:
        with Image.open(p) as im:
            sizes.add(im.size)
            modes.add(im.mode)
            if im.mode == "RGBA":
                mn, mx = im.getchannel("A").getextrema()
                lo, hi = min(lo, mn), max(hi, mx)
            digests.append(hashlib.sha1(im.tobytes()).hexdigest())
    if sizes != {want}:
        fails.append(f"FAIL size: {sorted(sizes)}, the frame is {want[0]}×{want[1]}")
    if a.alpha:
        if modes != {"RGBA"}:
            fails.append(f"FAIL alpha: modes {sorted(modes)}; export with background false")
        elif lo > 0:
            fails.append(f"FAIL alpha: the lowest alpha is {lo}, so nothing is transparent; export with channels rgba")
        elif hi == 0:
            fails.append("FAIL alpha: every pixel is transparent, so the layer is empty")
    run, worst = 1, (1, 0)
    for i in range(1, len(digests)):
        run = run + 1 if digests[i] == digests[i - 1] else 1
        if run > worst[0]:
            worst = (run, i - run + 1)
    allowed = set(a.allow or [])
    if allowed and not (a.why and len(a.why.split()) >= 3):
        fails.append("FAIL allow: --allow needs --why with the scene card's reason")
    found = []
    if worst[0] > a.freeze:
        found.append(("frozen", f"{worst[0]} identical frames from frame index {worst[1]} (at most {a.freeze}): "
                                "a still element keeps a moving hold"))
    look = None
    if not a.alpha and len(files) > 1:
        look = look_metrics(files)
        if look["flat"] > LOOK["flat"]:
            found.append(("flat", f"one colour covers {look['flat']:.0%} of the frame: the frame is mostly one empty "
                                  "fill, with no shapes of the world in it (rules/DESIGN.md §3 and §5)"))
        if look["content"] < LOOK["content"]:
            found.append(("empty", f"content covers {look['content']:.0%} of the frame, under {LOOK['content']:.0%}: "
                                   "the frame is mostly empty (rules/DESIGN.md §3)"))
        events = staging(files)
        look["events"] = events
        later = [t for t, _ in events if t > STAGE["start_s"]]
        if len(later) < STAGE["min_events"]:
            found.append(("all-on", f"{len(later)} moment(s) after the first {STAGE['start_s']} s where an element or a "
                                    "line enters or leaves: everything stays on screen from start to end. Bring text and "
                                    "elements in and out during the scene, in the order of its words (rules/DESIGN.md §4)"))
        if look["change"] < SYSTEM["change"]:
            found.append(("no-change", f"the scene ends as it stood a quarter in (change {look['change']:.1f}, at least "
                                       f"{SYSTEM['change']}): entrances, pulses, sways and camera drift are not a "
                                       "transformation; the state of the scene changes before the eye (rules/DESIGN.md §4)"))
        if look["motion"] < LOOK["motion"] or look["still_run"] > LOOK["still_run"]:
            found.append(("static", f"change {look['motion']:.2f} per frame (at least {LOOK['motion']}), and "
                                    f"{look['still_run']} frames in a row barely change (at most {LOOK['still_run']}): "
                                    "the scene looks still (rules/DESIGN.md §4)"))
    for key, msg in found:
        if key in allowed:
            notes.append(f"ALLOWED {key} ({a.why}): {msg}")
        else:
            fails.append(f"FAIL {key}: {msg}")
    if a.calls and not Path(a.calls).expanduser().is_file():
        fails.append(f"FAIL elements: no call log at {a.calls}: it proves the scene was built in EffectCraft, layer by "
                     "layer (WORKFLOW.md §3.2)")
    elif a.calls:
        layers, gen, keyed = effectcraft_build(Path(a.calls).expanduser())
        if not layers:
            fails.append("FAIL elements: the call log imports none of the scene's redrawn layers (scenes/S<nn>/layers/ "
                         "or a library character): the scene is built from its PhotoCraft layers (rules/STYLE.md §4)")
        if gen:
            fails.append(f"FAIL generated: the scene imports a generated image ({', '.join(sorted(gen))}); it is the "
                         "reference the layers were redrawn over, never a picture in the scene (rules/STYLE.md §4)")
        if len(keyed) < 2:
            fails.append(f"FAIL elements: {len(keyed)} layer(s) get keyframes or puppet pins ({', '.join(sorted(keyed)) or 'none'}); "
                         "a scene is built from several elements that move on their own (rules/DESIGN.md §2)")
    o = out_dir(a, d.parent / "qa")
    tw, th = want[0] // 6, want[1] // 6
    if a.alpha:     # the same 8 frames on a dark and on a light surface
        n = min(8, len(files))
        cells = [(i, r, round(i * (len(files) - 1) / max(1, n - 1)), col) for r, col in enumerate(("#241A3A", "#EFE6D8")) for i in range(n)]
    else:           # 16 moments of the scene, in order
        n = min(16, len(files))
        cells = [(i % 8, i // 8, round(i * (len(files) - 1) / max(1, n - 1)), "#241A3A") for i in range(n)]
    sheet = Image.new("RGB", (8 * (tw + 10) + 10, 2 * (th + 26) + 10), "#1A1225")
    dr = ImageDraw.Draw(sheet)
    for c, r, k, col in cells:
        bg = Image.new("RGBA", (tw, th), col)
        bg.alpha_composite(Image.open(files[k]).convert("RGBA").resize((tw, th), Image.LANCZOS))
        x, y = 10 + c * (tw + 10), 10 + r * (th + 26)
        sheet.paste(bg.convert("RGB"), (x, y))
        dr.text((x, y + th + 4), f"{k / 30:.2f} s", fill="#FFFDF9")
    sheet.save(o / "contact.png")
    rep = [f"frames: {len(files)} in {d}", f"modes: {sorted(modes)}  alpha range: {lo}–{hi}"]
    if look:
        rep.append(f"look: luma {look['luma']:.1f}, largest colour {look['flat']:.0%}, content {look['content']:.0%}, "
                   f"change {look['motion']:.2f}/frame, longest near-still run {look['still_run']}, "
                   f"end against a quarter in {look['change']:.1f}")
        rep.append("enter (+) / leave (-) moments: " + (", ".join(f"{t:g} s ({d:+d})" for t, d in look["events"]) or "none"))
    rep += [*fails, *notes,
           f"contact sheet: {o / 'contact.png'}", f"Result: {'FAIL' if fails else 'PASS'} ({len(fails)} fail)"]
    print("\n".join(rep))
    (o / "seq-check.txt").write_text("\n".join(rep) + "\n", encoding="utf-8")
    return fails


def cmd_scene(a):
    from brief import FPS, load_timings, span
    video = Path(a.video).expanduser().resolve()
    timings = load_timings(video)
    sp = span(timings, a.scene)
    if sp is None:
        sys.exit(f"media_check: {a.scene} has no times in voice/timings.json: run voice_check.py with --scenes")
    folder = video / "scenes" / a.scene
    audio = Path((timings.get("audio") or {}).get("file") or "")
    if not audio.is_file():
        audio = video / "voice" / audio.name       # the folder was moved or made again
    if not audio.is_file():
        sys.exit(f"media_check: Rafat's voice is not at {audio}")
    fails = seq_check(argparse.Namespace(dir=str(folder / "frames"), frames=sp[1] - sp[0], size="1080x1920", alpha=False,
                                         freeze=15, out=str(folder / "qa"), allow=a.allow, why=a.why,
                                         calls=a.calls or str(folder / "effectcraft-calls.jsonl")))
    cmd_preview(argparse.Namespace(video=str(video), out=str(folder / "qa" / "preview.mp4"), scenes=a.scene, scale=0.5,
                                   audio=str(audio), audio_start=sp[0] / FPS))
    sys.exit(1 if fails else 0)


def probe(path: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)],
                       capture_output=True, text=True)
    if r.returncode:
        sys.exit("media_check: ffprobe failed: " + r.stderr.strip()[-300:])
    return json.loads(r.stdout)


def loudness(path: Path) -> tuple[float | None, float | None]:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True)
    txt = r.stderr
    i = re.findall(r"I:\s+(-?\d+(?:\.\d+)?) LUFS", txt)
    p = re.findall(r"Peak:\s+(-?\d+(?:\.\d+)?) dBFS", txt)
    return (float(i[-1]) if i else None, float(p[-1]) if p else None)


def scene_bounds(a) -> tuple[list[tuple[str, float]], float | None]:
    """(scene id, start s) in order and the voice's last line (start, end), from voice/timings.json or the scene table."""
    if a.timings:
        t = json.loads(Path(a.timings).expanduser().read_text(encoding="utf-8"))
        sc = sorted(((k, float(v["start"]), float(v["end"])) for k, v in t.get("scenes", {}).items()), key=lambda x: x[1])
        ln = sorted((float(v["start"]), float(v["end"])) for v in t.get("lines", {}).values())
        last = (ln[-1][0], max(e for _, e in ln)) if ln else None
        return [(k, s) for k, s, _ in sc] + [("end", sc[-1][2] if sc else 0.0)], last
    rows = []
    for r in Path(a.scenes).expanduser().read_text(encoding="utf-8").splitlines():
        c = [x.strip() for x in r.strip().strip("|").split("|")] if r.strip().startswith("|") else []
        if len(c) >= 4 and re.fullmatch(r"S\d{2,3}", c[0]) and re.fullmatch(r"\d+(\.\d+)?", c[3]):
            rows.append((c[0], float(c[3])))
    out, t0 = [], 0.0
    for sid, d in rows:
        out.append((sid, t0))
        t0 += d
    return out + [("end", t0)], None


def length_check(bounds: list[tuple[str, float]], dur: float, fails: list, last_line: tuple[float, float] | None):
    """Scene lengths against the reel, and the reel against the voice's last line. The order of the clips on the
    timeline is read in FilmCraft itself (sequence_inspect, skills/filmcraft-assembly/SKILL.md §2), not here."""
    total = bounds[-1][1]
    if abs(total - dur) > 2 / 30:
        fails.append(f"FAIL scenes: the scenes add up to {total:.2f} s, the reel is {dur:.2f} s: a scene was cut, stretched "
                     "or left out (skills/filmcraft-assembly/SKILL.md §2)")
    if last_line is not None:
        start, end = last_line
        if dur + 1 / 30 < end:
            fails.append(f"FAIL voice: the reel ends at {dur:.2f} s, before the voice's last line ends at {end:.2f} s")
        elif dur + 1 / 30 < start + LAST_HOLD:
            fails.append(f"FAIL last line: the reel ends {dur - start:.2f} s after the last line starts; it stays {LAST_HOLD:g} s: "
                         "hold the last picture after the voice (rules/REELS-FORMAT.md §3)")


def cmd_video(a):
    f = Path(a.file).expanduser()
    info = probe(f)
    fails = []
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    au = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    if not v:
        sys.exit("media_check: no video stream")
    dur = float(info["format"].get("duration", 0))
    num, den = (int(x) for x in v.get("r_frame_rate", "0/1").split("/"))
    fps = num / den if den else 0
    if (v.get("width"), v.get("height")) != (1080, 1920):
        fails.append(f"FAIL size: {v.get('width')}×{v.get('height')}, a reel is 1080×1920")
    if abs(fps - 30) > 0.01:
        fails.append(f"FAIL fps: {fps:.3f}, the series runs at 30")
    if not 60 <= dur <= 90.5:
        fails.append(f"FAIL length: {dur:.2f} s, a reel is 60–90 s")
    if v.get("codec_name") != "h264":
        fails.append(f"FAIL codec: {v.get('codec_name')}, deliver H.264")
    if v.get("pix_fmt") != "yuv420p":
        fails.append(f"FAIL pixel format: {v.get('pix_fmt')}, deliver yuv420p")
    prim = v.get("color_primaries")
    if prim and prim != "bt709":
        fails.append(f"FAIL colour: primaries {prim}, deliver bt709")
    elif not prim:
        fails.append("FAIL colour: no colour primaries tagged; export with the preset that tags bt709")
    lufs = peak = None
    if au:
        if au.get("codec_name") != "aac":
            fails.append(f"FAIL audio codec: {au.get('codec_name')}, deliver AAC")
        lufs, peak = loudness(f)
        if lufs is None:
            fails.append("FAIL loudness: ffmpeg gave no reading, so the loudness is unmeasured")
        else:
            if abs(lufs + 14) > 1:
                fails.append(f"FAIL loudness: {lufs} LUFS integrated, the target is -14 ±1 (rules/REELS-FORMAT.md §1)")
            if peak is not None and peak > -1:
                fails.append(f"FAIL true peak: {peak} dBFS, keep it at -1 or below")
    else:
        fails.append("FAIL audio: no audio stream; a reel has music and sound effects (rules/REELS-FORMAT.md §1, "
                     "skills/filmcraft-assembly/SKILL.md §4)")
    if a.scenes or a.timings:
        bounds, last_line = scene_bounds(a)
        if len(bounds) < 2:
            fails.append("FAIL scenes: no scene lengths found in --scenes or --timings")
        else:
            length_check(bounds, dur, fails, last_line)
    o = out_dir(a, f.parent / "qa")
    times = [t for t in range(0, int(dur), 5)] or [0]
    tw, th = 216, 384
    sheet = Image.new("RGB", (len(times) * (tw + 10) + 10, th + 40), "#1A1225")
    dr = ImageDraw.Draw(sheet)
    with tempfile.TemporaryDirectory() as tmp:
        for i, t in enumerate(times):
            png = Path(tmp) / f"{i}.png"
            subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(f), "-frames:v", "1", str(png)], check=False)
            if not png.is_file():
                continue
            im = Image.open(png).convert("RGB").resize((tw, th), Image.LANCZOS)
            ImageDraw.Draw(im).rectangle([SAFE[0] * tw // 1080, SAFE[1] * th // 1920, SAFE[2] * tw // 1080, SAFE[3] * th // 1920],
                                         outline="#F6C927")
            sheet.paste(im, (10 + i * (tw + 10), 10))
            dr.text((10 + i * (tw + 10), th + 16), f"{t}s", fill="#FFFDF9")
    sheet.save(o / "contact.png")
    rep = [f"file: {f}", f"{v.get('width')}×{v.get('height')}  {fps:.2f} fps  {dur:.2f} s  {v.get('codec_name')} {v.get('pix_fmt')} "
           f"primaries {prim or '-'}", f"audio: {au.get('codec_name') if au else 'none'}  loudness {lufs} LUFS  peak {peak} dBFS",
           *fails, f"contact sheet: {o / 'contact.png'}", f"Result: {'FAIL' if fails else 'PASS'} ({len(fails)} fail)"]
    print("\n".join(rep))
    (o / "video-check.txt").write_text("\n".join(rep) + "\n", encoding="utf-8")
    sys.exit(1 if fails else 0)


def cmd_preview(a):
    import os
    import shutil
    root = Path(a.video).expanduser()
    names = [n.strip() for n in a.scenes.split(",")] if a.scenes else sorted(
        p.name for p in (root / "scenes").glob("S[0-9]*") if (p / "frames").is_dir())
    if not names:
        sys.exit(f"no scenes/S<nn>/frames under {root}")
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg not found")
    out = Path(a.out).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    w, h = int(round(1080 * a.scale / 2) * 2), int(round(1920 * a.scale / 2) * 2)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        n, lines = 0, []
        for name in names:
            files = sorted((root / "scenes" / name / "frames").glob("*.png"), key=frame_key)
            if not files:
                sys.exit(f"FAIL {name}: no PNG frames")
            for f in files:
                n += 1
                os.symlink(f.resolve(), Path(tmp) / f"{n:07d}.png")
            lines.append(f"{name}: {len(files)} frames, {len(files) / 30:.2f} s")
        cmd = ["ffmpeg", "-v", "error", "-y", "-framerate", "30", "-i", str(Path(tmp) / "%07d.png")]
        if a.audio:
            cmd += ["-ss", f"{a.audio_start:.3f}", "-i", str(Path(a.audio).expanduser())]
        cmd += ["-vf", f"scale={w}:{h}:flags=bicubic,format=yuv420p", "-c:v", "libx264", "-crf", "23"]
        cmd += ["-map", "0:v", "-map", "1:a", "-c:a", "aac"] if a.audio else ["-an"]
        cmd += ["-t", f"{n / 30:.3f}"]   # every frame shows; the voice is cut to the pictures, never the pictures to the voice
        cmd.append(str(out))
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode:
            sys.exit(f"FAIL ffmpeg: {r.stderr.strip()[-400:]}")
    print("\n".join(lines))
    sound = f"with Rafat's voice from {a.audio_start:g} s" if a.audio else "silent"
    print(f"preview {out}: {n} frames, {n / 30:.2f} s, {w}x{h}, {sound}. A review aid, not the reel (stage 08 is FilmCraft).")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    allow = argparse.ArgumentParser(add_help=False)
    allow.add_argument("--allow", action="append", choices=["frozen", "flat", "empty", "static", "all-on", "no-change"],
                       help="pass one check the scene card gives a reason for; needs --why")
    allow.add_argument("--why", help="the scene card's reason for --allow")
    p = sub.add_parser("scene", parents=[allow], help="one scene: its frames, its failure limits and its preview with the voice")
    p.add_argument("video"); p.add_argument("scene")
    p.add_argument("--calls", help="the EffectCraft call log, when it is not scenes/S<nn>/effectcraft-calls.jsonl")
    p.set_defaults(fn=cmd_scene)
    p = sub.add_parser("seq", parents=[allow], help="a PNG sequence alone")
    p.add_argument("dir"); p.add_argument("--frames", type=int); p.add_argument("--size", default="1080x1920")
    p.add_argument("--alpha", action="store_true", help="an overlay layer: RGBA with transparent pixels and something drawn")
    p.add_argument("--freeze", type=int, default=15); p.add_argument("--out")
    p.add_argument("--calls", help="the scene's EffectCraft call log: FAIL with no redrawn layers imported, a generated "
                   "image imported, or under 2 animated layers")
    p.set_defaults(fn=cmd_seq)
    p = sub.add_parser("video", help="the exported reel")
    p.add_argument("file"); p.add_argument("--out")
    p.add_argument("--scenes", help="the approved scene table: the scene lengths add up to the reel's length")
    p.add_argument("--timings", help="voice/timings.json: scene starts from Rafat's voice (wins over --scenes)")
    p.set_defaults(fn=cmd_video)
    p = sub.add_parser("preview", help="the scenes one after another with the voice, for review")
    p.add_argument("video", help="the video folder (scenes/S<nn>/frames inside it)")
    p.add_argument("--out", required=True); p.add_argument("--scenes", help="comma-separated, default every scene in order")
    p.add_argument("--scale", type=float, default=0.5)
    p.add_argument("--audio", help="Rafat's voice file, laid under the preview to check that text and voice meet")
    p.add_argument("--audio-start", type=float, default=0.0, help="where in the voice the first scene starts (timings.json)")
    p.set_defaults(fn=cmd_preview)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
