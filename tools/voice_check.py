#!/usr/bin/env python3
"""Read Rafat's voice-over (his own recording of the approved script) and his text-timing file, match every timed cue to
a script line, and work out when each line and each scene starts and ends (stage 06, stages/06-first-scene/STAGE.md §0).

  python3 tools/voice_check.py --script <video>/script/script-v2.md --scenes <video>/script/scenes-v1.md \
      --audio <video>/voice/voice.wav --timings <video>/voice/<his timing file> --out <video>/voice

Timing files it reads, as Rafat sends them:
  SRT or WebVTT       00:00:01,200 --> 00:00:03,050 then the spoken text (a cue may start with a line id: L01-02)
  CSV, TSV or a markdown table with a header: start and end (seconds, or mm:ss.ms, or hh:mm:ss.ms), and an id column
                      (L01-02) or a text column. Header names in English or Arabic: id/المعرف، start/البداية، end/النهاية،
                      text/النص.
Cues are matched to script lines by their id when they carry one, otherwise in order, one cue per line, and each match
is checked by the words it shares with its line.

FAIL (exit 1): a script line with no cue, more or fewer cues than lines when cues carry no ids, a cue whose words share
less than a third with its line, a cue ending before it starts, cues out of order or overlapping by more than 0.1 s,
cues ending after the audio, a voice outside 60–90 s (rules/REELS-FORMAT.md §1).
WARN: a cue sharing under two thirds of its line's words (a reworded line: say so at the gate), a line spoken in less
time than its typing (0.8 s, rules/ARABIC-TEXT.md §6), a first line spoken over 3 s (rules/REELS-FORMAT.md §3), any line spoken over 4 s (split it, SKILL.md S22), a scene
whose length from the voice differs from scenes-v<k>.md by more than 0.3 s (write a new scenes version with these).
Writes <out>/timings.json (lines and scenes with start, end and length in seconds) and <out>/voice-check.txt.
Needs ffprobe for the audio length.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from script_check import ID_LINE, ID_SCENE, TYPE_S, cells, count_words, expand, parse_script, words  # noqa: E402

VIDEO_MIN, VIDEO_MAX = 60, 90
HEAD = {"id": "id", "المعرف": "id", "المعرّف": "id", "line": "id", "start": "start", "البداية": "start", "from": "start",
        "end": "end", "النهاية": "end", "to": "end", "text": "text", "النص": "text"}


def seconds(t: str) -> float:
    t = t.strip().replace(",", ".")
    parts = t.split(":")
    if not all(re.fullmatch(r"\d+(\.\d+)?", p) for p in parts) or len(parts) > 3:
        raise ValueError(f"not a time: {t!r}")
    s = 0.0
    for p in parts:
        s = s * 60 + float(p)
    return s


def clean(text: str) -> str:
    return re.sub(r"[{}]|//|<[^>]+>", " ", text)


def read_cues(path: Path) -> list[dict]:
    raw = path.read_text(encoding="utf-8-sig")
    arrow = re.compile(r"^\s*([\d:.,]+)\s*-->\s*([\d:.,]+)")
    if arrow.search(raw, re.M) or "-->" in raw:
        cues, cur = [], None
        for line in raw.splitlines():
            m = arrow.match(line)
            if m:
                cur = {"start": seconds(m.group(1)), "end": seconds(m.group(2)), "text": ""}
                cues.append(cur)
            elif cur is not None and line.strip() and not line.strip().isdigit():
                cur["text"] = (cur["text"] + " " + line.strip()).strip()
            elif not line.strip():
                cur = None
    else:
        rows = []
        if raw.lstrip().startswith("|"):
            rows = [cells(r) for r in raw.splitlines() if r.strip().startswith("|")]
            rows = [r for r in rows if not all(re.fullmatch(r":?-+:?", c) for c in r if c)]
        else:
            dialect = csv.Sniffer().sniff(raw[:2000], delimiters=",\t;")
            rows = list(csv.reader(io.StringIO(raw), dialect))
        if not rows:
            sys.exit("voice_check: no rows in the timing file")
        head = [HEAD.get(c.strip().lower(), HEAD.get(c.strip(), "")) for c in rows[0]]
        if "start" not in head or "end" not in head:
            sys.exit("voice_check: the timing table needs start and end columns (start/end or البداية/النهاية)")
        cues = []
        for r in rows[1:]:
            if not any(c.strip() for c in r):
                continue
            d = {h: (r[i].strip() if i < len(r) else "") for i, h in enumerate(head) if h}
            cues.append({"start": seconds(d["start"]), "end": seconds(d["end"]), "text": d.get("text", ""),
                         "id": d.get("id", "")})
    for c in cues:
        if c.get("id"):
            m = ID_LINE.match(c["id"])
            c["id"] = m.group(0) if m else ""
        else:
            m = ID_LINE.match(c["text"])
            c["id"] = m.group(0) if m else ""
            if m:
                c["text"] = c["text"][m.end():].strip(" :-–")
    return cues


def overlap(a: str, b: str) -> float:
    wa, wb = words(clean(a)), words(clean(b))
    if not wb:
        return 1.0
    pool = list(wa)
    hit = 0
    for w in wb:
        if w in pool:
            pool.remove(w)
            hit += 1
    return hit / len(wb)


def audio_length(path: Path) -> float | None:
    if not shutil.which("ffprobe"):
        return None
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--script", required=True); ap.add_argument("--scenes", required=True)
    ap.add_argument("--audio", required=True); ap.add_argument("--timings", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    fails, warns, report = [], [], []
    F = lambda m: fails.append("FAIL " + m)
    W = lambda m: warns.append("WARN " + m)

    rows, _ = parse_script(Path(a.script).read_text(encoding="utf-8"))
    lines = {c[0]: c[1] for c in rows if ID_LINE.fullmatch(c[0])}
    order = list(lines)
    cues = read_cues(Path(a.timings))
    report.append(f"script lines: {len(order)}   timed cues: {len(cues)}")

    timed: dict[str, dict] = {}
    if cues and all(c.get("id") for c in cues):
        for c in cues:
            if c["id"] not in lines:
                F(f"cue {c['id']}: no such line in the script")
            elif c["id"] in timed:
                F(f"cue {c['id']}: timed twice")
            else:
                timed[c["id"]] = c
    elif len(cues) != len(order):
        F(f"{len(cues)} cues for {len(order)} lines and no line ids in the cues: give one cue per line, in order, or add ids")
    else:
        timed = dict(zip(order, cues))

    for lid in order:
        if lid not in timed:
            F(f"{lid}: no cue in the timing file")
            continue
        c = timed[lid]
        if c["end"] <= c["start"]:
            F(f"{lid}: ends at {c['end']:.2f} s, before it starts at {c['start']:.2f} s")
        if c.get("text"):
            ov = overlap(c["text"], lines[lid])
            if ov < 1 / 3:
                F(f"{lid}: the cue «{c['text'][:40]}» shares {ov:.0%} of the line's words: wrong order or wrong line")
            elif ov < 2 / 3:
                W(f"{lid}: the cue shares {ov:.0%} of the line's words: the recording rewords the line")
        if c["end"] - c["start"] < TYPE_S:
            W(f"{lid}: spoken in {c['end'] - c['start']:.2f} s, shorter than its typing ({TYPE_S} s): the line finishes typing after its words")
        if c["end"] - c["start"] > 4.0:
            W(f"{lid}: spoken in {c['end'] - c['start']:.2f} s; a line is spoken in about 4 s at most: split it (skills/script-and-scenes/SKILL.md S22)")
        if lid == order[0] and c["end"] - c["start"] > 3.0:
            W(f"{lid}: the first line is spoken in {c['end'] - c['start']:.2f} s; the first line lands within 3 s (rules/REELS-FORMAT.md §3)")
    seq = [(lid, timed[lid]) for lid in order if lid in timed]
    for (l1, c1), (l2, c2) in zip(seq, seq[1:]):
        if c2["start"] < c1["start"]:
            F(f"{l2} starts before {l1}: cues out of script order")
        elif c2["start"] < c1["end"] - 0.1:
            F(f"{l2} starts {c1['end'] - c2['start']:.2f} s before {l1} ends")

    length = audio_length(Path(a.audio))
    end = max((c["end"] for c in timed.values()), default=0.0)
    if length is None:
        W("ffprobe could not read the audio length; the reel length is taken from the last cue")
        length = end
    elif end > length + 0.2:
        F(f"the last cue ends at {end:.2f} s, after the audio's {length:.2f} s")
    report.append(f"audio: {Path(a.audio).name}, {length:.2f} s   last cue ends: {end:.2f} s")
    if not VIDEO_MIN <= length <= VIDEO_MAX:
        F(f"the voice is {length:.2f} s; a reel is {VIDEO_MIN}–{VIDEO_MAX} s (rules/REELS-FORMAT.md §1)")

    srows = [cells(r) for r in Path(a.scenes).read_text(encoding="utf-8").splitlines() if r.strip().startswith("|")]
    srows = [c for c in srows if c and ID_SCENE.fullmatch(c[0])]
    scenes = {}
    starts = []
    for c in srows:
        ids = [i for i in (expand(c[2], order) or []) if i in timed]
        if ids:
            starts.append((c[0], min(timed[i]["start"] for i in ids), c[3] if len(c) > 3 else ""))
    report.append("\n| scene | start (s) | end (s) | length from voice (s) | length in scenes file (s) |\n|---|---|---|---|---|")
    for k, (sid, st, declared) in enumerate(starts):
        st = 0.0 if k == 0 else st
        en = starts[k + 1][1] if k + 1 < len(starts) else length
        scenes[sid] = {"start": round(st, 3), "end": round(en, 3), "length": round(en - st, 3)}
        report.append(f"| {sid} | {st:.2f} | {en:.2f} | {en - st:.2f} | {declared} |")
        try:
            if abs(float(declared) - (en - st)) > 0.3:
                W(f"{sid}: {en - st:.2f} s from the voice, {declared} s in the scenes file: write the voice lengths in a new scenes version")
        except ValueError:
            pass

    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    data = {"audio": {"file": str(Path(a.audio)), "length": round(length, 3)},
            "lines": {lid: {"start": round(c["start"], 3), "end": round(c["end"], 3)} for lid, c in seq},
            "scenes": scenes}
    (out / "timings.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    result = "FAIL" if fails else "PASS"
    text = "\n".join(report + ["", f"Result: {result} ({len(fails)} fail, {len(warns)} warn)", ""] + fails + warns) + "\n"
    (out / "voice-check.txt").write_text(text, encoding="utf-8")
    print(text)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
