#!/usr/bin/env python3
"""Check the script (stage 01, before gate 1, without --scenes) and the scene descriptions (stage 02, before gate 2): WORKFLOW.md §3 and
skills/script/SKILL.md §2.
The summary, the script and the report stay outside the repository (in the video folder). Standard library only, so it
also runs in a plain Python sandbox (Gemini web code execution) from this one file.

  python3 tools/script_check.py --source <video>/source/summary.txt --script <video>/script/script-v1.md \
      [--scenes <video>/script/scenes-v1.md] [--out <video>/script/check-v1.md]

Reads the script's line table rows   | L01-07 | <line> | t-body | نص | ... |   (id, line, size token, type نص/اقتباس)
  from the section «## 3. الاسكربت» only: the check table and the other tables of the file carry line ids too
and its header line                  - أسماء وعناوين: <phrase>؛ <phrase>
and the scene table rows             | S07 | <chapter> | L01-03..L01-07, L01-09 | 35 | ... |   (id, chapter, lines, seconds)

FAIL (binding, exit code 1):
  copy        a run of 5 normalised words shared with the summary (quote lines and declared names left out)
  marks       harakat or tanween (only a selective shadda stays), Eastern digits, Latin , ; ? in an Arabic line,
              "..." quotes instead of « », more than one {keyword} in a line, a {keyword} in a line with Latin letters or
              digits (tools/text_cards.py cannot colour it)
  length      a line over 12 words (about 4 s spoken): split it into lines that each stand alone (skills/script/SKILL.md S22)
  hedges      the summary's cautious words (قد، احتمال، خطر، تشير، نحو…) under half as many in the script, unless the
              plan's «التحفظات المتروكة» line says which were left out and why (skills/script/SKILL.md S17)
  number      a number (0–9 or ٠–٩) that is not in the summary: no exception (skills/script/SKILL.md S3). A number the summary writes
              in Arabic words («خمسة»، «خمسة وعشرون»، «ثلاثة آلاف»، «سبع ساعات ونصف») counts as in the summary, because the
              screen writes numbers as digits (rules/ARABIC-TEXT.md §4). Facts without numbers are checked by reading
  ids         a malformed or repeated line id, an unknown size token or line type, an unclosed {keyword}
  total       the whole script outside 180–210 words (skills/script/SKILL.md S19); counted here, never estimated
  scenes      a line in no scene or in two, a reel outside 60–90 seconds by the scene table (rules/REELS-FORMAT.md §1;
              the lengths come from Rafat's voice, recorded after gate 1: tools/voice_check.py --scenes checks them, stage 02)
  system      the scene file without the reel's visual system (rules/DESIGN.md §1): a filled «النظام المختار» line (the
              one visual system and why) and «الهوية» line (one identity for the whole reel). The other questions in
              scenes-template §0 guide the executor and are not checked (Rafat, 2026-12-21)
  visual      a scene card without a filled «كيف تساعد الصورة على فهم الصوت» or «التحول» line (rules/DESIGN.md §2 and §4);
              the card's other lines guide the executor and are not checked (Rafat, 2026-12-21)
  elements    a scene card with fewer than 2 elements in its element table (| E03 | ... | or a cast character | C01 | ... |):
              a scene is built from several layered elements that move on their own (rules/DESIGN.md §2)
  cast        a character (C<nn>) in a scene card that is not in the reel's cast table (scenes-template §0.1), or a cast
              row without its library line (a library id from assets/characters.jsonl, or «جديدة»)
  staging     a scene card without its staging table (| 1.6 | E02 | | «القلق» | pop |: time, enters, leaves, with which
              meaning in the voice or moment, sound), an element or a line of the scene that never enters, a time outside the scene,
              or everything entering in the first 0.5 s, or a scene over 4 s where nothing leaves or turns before its
              end (rules/DESIGN.md §4)
There are no warnings (Rafat, 2026-12-21): a measure either fails or is not made. No reading-time formula: every reel
carries Rafat's voice-over, and his timing file sets when each line shows (rules/ARABIC-TEXT.md §5, tools/voice_check.py).
{word} marks the keyword and // a forced line break
(tools/text_cards.py): both are left out before counting and comparing.
"""
import argparse
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
N = 5                                   # shared run length that counts as copying
TOKENS = ("t-display", "t-quote", "t-body", "t-label", "t-min")   # rules/ARABIC-TEXT.md §3: size only, no word cap
# Hedges and qualifiers that the summary may carry (skills/script/SKILL.md S17): the script keeps each claim as cautious as its source.
HEDGES = ("قد", "ربما", "يحتمل", "احتمال", "يُحتمل", "خطر", "يرجح", "يُرجَّح", "يرجّح", "غالبا", "غالبًا", "أحيانا", "أحيانًا",
          "نحو", "حوالي", "تقريبا", "تقريبًا", "يبدو", "تشير", "يشير", "يرتبط", "مرتبط", "بعض", "معظم", "أغلب", "أكثر من", "أقل من")
TYPES = {"نص", "اقتباس"}
VIDEO_MIN, VIDEO_MAX = 60, 90                       # rules/REELS-FORMAT.md §1
TYPE_S = 0.8          # rules/ARABIC-TEXT.md §6: a line is typed in 0.8 s at most, from the start of its spoken cue
# skills/script/SKILL.md S19 (Rafat, 2026-12-20): the whole script is 180-210 words, the room a fast voice-over has in a 60-90 s reel
# (180 words at 180 a minute is 60 s; 210 words fit within 90 s because Rafat trims breaths and pauses from his recording).
WORDS_MIN, WORDS_MAX = 180, 210
LINE_WORDS_MAX = 12    # skills/script/SKILL.md S22: about 4 s of fast speech; a longer line is split into lines that each stand alone

HARAKAT = re.compile("[\u064e\u064f\u0650\u0652\u0670]")   # fatha, damma, kasra, sukun, dagger alef
TANWEEN = re.compile("[\u064b\u064c\u064d]")
EASTERN = re.compile("[\u0660-\u0669\u06f0-\u06f9]")
LATIN_PUNCT = re.compile(r"[,;?]")
ID_LINE = re.compile(r"L\d{2}-\d{2}")
ID_SCENE = re.compile(r"S\d{2,3}")


def die(msg):
    sys.exit("script_check: " + msg)


def western(s):
    return s.translate({c: str(i) for i, c in enumerate(range(0x0660, 0x066A))} |
                       {c: str(i) for i, c in enumerate(range(0x06F0, 0x06FA))})


def norm_word(w):
    w = re.sub("[\u064b-\u0652\u0670\u0640]", "", w)            # harakat, dagger alef, tatweel
    w = re.sub("[أإآٱ]", "ا", w).replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    w = re.sub(r"[^\w]", "", western(w))
    if len(w) > 3 and w[0] in "وف":                              # a joined و / ف does not hide a copied run
        w = w[1:]
    return w


def words(text):
    return [w for w in (norm_word(x) for x in text.split()) if w]


def count_words(text):
    return sum(1 for x in text.split() if re.search(r"\w", x))


def cells(row):
    return [c.strip() for c in row.strip().strip("|").split("|")]


SCRIPT_HEAD = re.compile(r"^#{1,6}\s*3\s*\.\s*الاسكربت")
HEADING = re.compile(r"^#{1,6}\s")


def script_section(text):
    """The lines of «## 3. الاسكربت» up to the next heading, and whether that heading was found. The check table
    (§4.1 of the script template) and the idea map carry line ids too, and are not script lines."""
    rows = text.splitlines()
    for i, raw in enumerate(rows):
        if SCRIPT_HEAD.match(raw.strip()):
            out = []
            for r in rows[i + 1:]:
                if HEADING.match(r.strip()):
                    break
                out.append(r)
            return out, True
    return rows, False


def parse_script(text):
    lines, names = [], []
    for raw in text.splitlines():
        m = re.match(r"^[-*]\s*أسماء وعناوين\s*:(.*)$", raw.strip())
        if m:
            names += [x.strip() for x in re.split("[؛;]", m.group(1)) if x.strip() and "<" not in x]
    for raw in script_section(text)[0]:
        s = raw.strip()
        if s.startswith("|"):
            c = cells(s)
            if c and re.fullmatch(r"L[\d-]+", c[0]):
                lines.append(c)
    return lines, names


# numbers the summary writes in words (rules/ARABIC-TEXT.md §4 writes them as digits on screen)
def _ar(w):
    w = re.sub("[\u064b-\u0652\u0670\u0640]", "", w)
    return re.sub("[أإآٱ]", "ا", w).replace("ى", "ي").replace("ة", "ه")


_STEMS = {"ثلاث": 3, "اربع": 4, "خمس": 5, "ست": 6, "سبع": 7, "ثمان": 8, "ثماني": 8, "تسع": 9}
NUM_WORDS = {"واحد": ("unit", 1), "واحده": ("unit", 1), "اثنان": ("unit", 2), "اثنين": ("unit", 2),
             "اثنتان": ("unit", 2), "اثنتين": ("unit", 2), "ثلاثه": ("unit", 3), "اربعه": ("unit", 4),
             "خمسه": ("unit", 5), "سته": ("unit", 6), "سبعه": ("unit", 7), "ثمانيه": ("unit", 8), "تسعه": ("unit", 9),
             "عشر": ("unit", 10), "عشره": ("unit", 10),
             "احد": ("teen", 1), "احدي": ("teen", 1), "اثنا": ("teen", 2), "اثني": ("teen", 2), "اثنتا": ("teen", 2),
             "اثنتي": ("teen", 2),
             "مئه": ("hund", 100), "مائه": ("hund", 100), "مايه": ("hund", 100), "مئتان": ("hund", 200),
             "مئتين": ("hund", 200), "مائتان": ("hund", 200), "مائتين": ("hund", 200),
             "مئتي": ("hund", 200), "مائتي": ("hund", 200), "الفي": ("big2", 1000),
             "الف": ("big", 1000), "الفا": ("big", 1000), "الفان": ("big2", 1000), "الفين": ("big2", 1000),
             "الاف": ("big", 1000), "مليون": ("big", 10 ** 6), "مليونا": ("big", 10 ** 6), "مليونان": ("big2", 10 ** 6),
             "مليونين": ("big2", 10 ** 6), "ملايين": ("big", 10 ** 6), "مليار": ("big", 10 ** 9),
             "مليارا": ("big", 10 ** 9), "مليارات": ("big", 10 ** 9)}
for _s, _v in _STEMS.items():
    NUM_WORDS.setdefault(_s, ("unit", _v))
    NUM_WORDS.update({_s + "ون": ("tens", _v * 10), _s + "ين": ("tens", _v * 10)})
    NUM_WORDS.update({_s + "مئه": ("hund", _v * 100), _s + "مائه": ("hund", _v * 100)})
NUM_WORDS.update({"عشرون": ("tens", 20), "عشرين": ("tens", 20), "ستون": ("tens", 60), "ستين": ("tens", 60),
                  "ثمانون": ("tens", 80), "ثمانين": ("tens", 80)})


def _num_word(tok):
    if tok in NUM_WORDS:
        return NUM_WORDS[tok]
    for p in ("و", "وب", "ب", "ل", "وال", "ال", "بال", "لل"):
        rest = tok[len(p):]
        if tok.startswith(p) and rest in NUM_WORDS and len(rest) >= 3:
            if "ال" in p and NUM_WORDS[rest][0] == "hund":     # «بالمئة»، «في المئة»: percent, not a hundred
                return None
            return NUM_WORDS[rest]
    return None


def spoken_numbers(text):
    """Numbers written in Arabic words in the text, as digit strings: «خمسة وعشرون» → 25, «ثلاثة آلاف» → 3000,
    «بين خمس وسبع» → 5 and 7, «سبع ساعات ونصف» → 7.5."""
    toks = [_ar(w) for w in re.split(r"[^\w]+", text) if w]
    found = set()
    i = 0
    while i < len(toks):
        if not _num_word(toks[i]):
            i += 1
            continue
        total, cur, j = 0, 0, i
        while j < len(toks):
            k = _num_word(toks[j])
            if not k:
                break
            kind, v = k
            nxt = _num_word(toks[j + 1]) if j + 1 < len(toks) else None
            ten_next = nxt is not None and nxt == ("unit", 10)
            if kind == "teen":
                if not ten_next or cur % 100:
                    break
                cur += v + 10
                j += 2
                continue
            if kind == "unit":
                if cur % 100:                     # a unit after a unit or a tens starts a new number
                    break
                if ten_next and v < 10:           # خمسة عشر
                    cur += v + 10
                    j += 2
                    continue
                cur += v
            elif kind == "tens":
                if cur % 100 >= 10:
                    break
                cur += v
            elif kind == "hund":
                if v == 100 and 0 < cur < 10:     # ثلاث مئة
                    cur *= 100
                elif cur:
                    break
                else:
                    cur = v
            else:                                 # thousand, million, billion
                total += (cur or 1) * v * (2 if kind == "big2" and not cur else 1)
                cur = 0
            j += 1
        n = total + cur
        if n:
            found.add(str(n))
            if any(t in ("ونصف", "نصف") for t in toks[j:j + 2]):     # «سبع ساعات ونصف»
                found.add(f"{n}.5")
        i = j if j > i else i + 1
    for m in re.finditer(r"(\d+)\s*(?:ونصف)", western(text)):    # 7 ونصف
        found.add(m.group(1) + ".5")
    return found


def expand(spec, order):
    out = []
    for part in re.split("[,،]", spec):
        part = part.strip()
        if not part:
            continue
        if ".." in part:
            a, b = (x.strip() for x in part.split("..", 1))
            if a not in order or b not in order or order.index(a) > order.index(b):
                return None
            out += order[order.index(a):order.index(b) + 1]
        else:
            out.append(part)
    return out


ITEM = re.compile(r"\b(E\d{2,3}|C\d{2,3}|L\d{2}-\d{2})\b")


SYSTEM_FIELDS = ("النظام المختار", "الهوية")
SCENE_FIELDS = ("كيف تساعد الصورة على فهم الصوت", "التحول")


def field(text, label):
    """The text after the colon of a «**label** (hint): text» line, or None when there is no such line."""
    m = re.search(r"^\s*(?:-\s*)?\*\*" + re.escape(label) + r"\*\*[^:\n]*:[ \t]*(.*)$", text, flags=re.M)
    return None if m is None else m.group(1).strip()


def filled(value):
    return value is not None and len(words(value)) >= 3


def visual_system(text, F, report):
    """The reel's visual system at the head of the scene file (rules/DESIGN.md §1, scenes-template §0): the chosen system
    with its reason and the reel's identity are required; the other questions are not checked."""
    head = re.split(r"^###\s+S\d{2,3}\b", text, maxsplit=1, flags=re.M)[0]
    missing = [f for f in SYSTEM_FIELDS if not filled(field(head, f))]
    for f in missing:
        F("system", f"«{f}» is missing or empty in the reel's visual system (rules/DESIGN.md §1)")
    report.append(f"visual system: {len(SYSTEM_FIELDS) - len(missing)}/{len(SYSTEM_FIELDS)} required lines written")


def cast_table(text, F, report):
    """The reel's cast table (scenes-template §0.1): | C01 | name | role | library id or «جديدة» | expressions | poses |.
    Returns the set of cast ids. A reel without characters has an empty table and no C ids in its scenes."""
    head = re.split(r"^###\s+S\d{2,3}\b", text, maxsplit=1, flags=re.M)[0]
    ids = set()
    for r in head.splitlines():
        if not r.strip().startswith("|"):
            continue
        c = cells(r)
        if c and re.fullmatch(r"C\d{2,3}", c[0]):
            ids.add(c[0])
            if len(c) < 4 or not c[3].strip("-– "):
                F("cast", f"{c[0]}: no library line (a library id from assets/characters.jsonl, or «جديدة»)")
    report.append(f"cast: {len(ids)} character(s) {', '.join(sorted(ids)) or ''}".rstrip())
    return ids


def stage_cards(text, scenes, F, report, cast=None):
    """The scene cards (### S01: ...): their element table (| E01 | ... |, | C01 | ... |) and staging table
    (| 1.6 | E02 | | ... |)."""
    parts = re.split(r"^###\s+(S\d{2,3})\b.*$", text, flags=re.M)
    # a card ends at the next scene card or at the next section heading (## 3. the gathered elements, ## 4. the check),
    # so the last card never takes in the tables after it
    cards = {sid: re.split(r"^#{1,2}\s", body, maxsplit=1, flags=re.M)[0] for sid, body in zip(parts[1::2], parts[2::2])}
    report.append("\n| scene | elements | moments | first entrance after 0.5 s | exits before the end |\n|---|---|---|---|---|")
    for sid, (lines, dur) in scenes.items():
        body = cards.get(sid)
        if body is None:
            F("staging", f"{sid}: no scene card (### {sid}: ...)")
            continue
        rows = [cells(r) for r in body.splitlines() if r.strip().startswith("|")]
        needs = {c[0] for c in rows if re.fullmatch(r"[EC]\d{2,3}", c[0])}
        moments = [c for c in rows if len(c) >= 3 and re.fullmatch(r"\d+(\.\d+)?", western(c[0]))]
        try:
            dur = float(western(dur))
        except ValueError:
            dur = 0.0
        for f in SCENE_FIELDS:
            if not filled(field(body, f)):
                F("visual", f"{sid}: «{f}» is missing or empty (rules/DESIGN.md §2 and §4)")
        if len(needs) < 2:
            F("elements", f"{sid}: {len(needs)} element(s); a scene is built from several layered elements that move on "
                          "their own: what carries the idea, what supports it, where it happens (rules/DESIGN.md §2)")
        for c_id in sorted(x for x in needs if x.startswith("C")):
            if cast is not None and c_id not in cast:
                F("cast", f"{sid}: {c_id} is not in the reel's cast table (scenes-template §0.1)")
        if not moments:
            F("staging", f"{sid}: no staging table (time | enters | leaves | with which word or moment | sound)")
            report.append(f"| {sid} | {len(needs)} | 0 | – | – |")
            continue
        enters, leaves = {}, {}
        for c in moments:
            t = float(western(c[0]))
            if t > dur + 0.01:
                F("staging", f"{sid}: a moment at {t:g} s, after the scene's {dur:g} s")
            for it in ITEM.findall(c[1]):
                enters.setdefault(it, t)
            for it in ITEM.findall(c[2]) if len(c) > 2 else []:
                leaves.setdefault(it, t)
        for it in sorted(needs | set(lines)):
            if it not in enters:
                F("staging", f"{sid}: {it} never enters in the staging table")
        late = any(t > 0.5 for t in enters.values())
        early_exit = any(t < dur - 0.05 for t in leaves.values())
        if enters and not late:
            F("staging", f"{sid}: everything enters in the first 0.5 s and stays; bring lines and elements in during the "
                         "scene, in the order of its words (rules/DESIGN.md §4)")
        if dur > 4 and not early_exit:
            F("staging", f"{sid}: a scene over 4 s where nothing leaves before its end; what has done its part leaves or "
                         "turns into its next state (write the turn in the leaves column) (rules/DESIGN.md §4)")
        report.append(f"| {sid} | {len(needs)} | {len(moments)} | {'yes' if late else 'no'} | {'yes' if early_exit else 'no'} |")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--source", required=True)
    ap.add_argument("--script", required=True)
    ap.add_argument("--scenes")
    ap.add_argument("--out")
    a = ap.parse_args()
    paths = [Path(p) for p in (a.source, a.script, a.scenes, a.out) if p]
    if (REPO / "WORKFLOW.md").is_file() and any(p.resolve().is_relative_to(REPO) for p in paths):
        die("the summary, the script and the report stay outside the repository (WORKFLOW.md §2)")
    src = Path(a.source).read_text(encoding="utf-8")
    script_text_all = Path(a.script).read_text(encoding="utf-8")
    rows, names = parse_script(script_text_all)
    if not rows:
        die("no line rows found under «## 3. الاسكربت»: script rows look like | L01-07 | <line> | t-body | نص | ... |")

    fails, report = [], []
    F = lambda kind, msg: fails.append(f"FAIL {kind}: {msg}")
    if not script_section(script_text_all)[1]:
        F("ids", "no «## 3. الاسكربت» heading: the script's lines are read from that section alone (stages/01-script/script-template.md)")

    # names and titles are removed from both texts before looking for copied runs
    def strip_names(t):
        for nm in sorted(names, key=len, reverse=True):
            t = re.sub(r"\s+".join(map(re.escape, nm.split())), " ", t)
        return t
    src_w = words(strip_names(src))
    src_grams = {tuple(src_w[i:i + N]) for i in range(len(src_w) - N + 1)}
    src_numbers = set(re.findall(r"\d+(?:\.\d+)?", western(src))) | spoken_numbers(src)

    seen, order, info = set(), [], {}
    for c in rows:
        lid = c[0]
        if len(c) < 4:
            F("ids", f"{lid}: a row needs id, line, size token and type")
            continue
        raw_line, tok, typ = c[1], c[2].strip("` "), c[3]
        if raw_line.count("{") != raw_line.count("}"):
            F("ids", f"{lid}: an unclosed {{keyword}} mark")
        if raw_line.count("{") > 1:
            F("marks", f"{lid}: more than one {{keyword}}; one keyword per line (skills/script/SKILL.md S8)")
        if "{" in raw_line and re.search(r"[A-Za-z0-9\u0660-\u0669]", raw_line):
            F("marks", f"{lid}: a {{keyword}} in a line with Latin letters or digits: text_cards.py cannot colour it; "
                       "keep the keyword to a line without them, or leave this line without one")
        line = re.sub(r"\s+", " ", raw_line.replace("{", "").replace("}", "").replace("//", " ")).strip()
        if not ID_LINE.fullmatch(lid):
            F("ids", f"{lid}: line ids look like L01-07 (chapter, line)")
        if lid in seen:
            F("ids", f"{lid}: repeated")
        seen.add(lid)
        order.append(lid)
        if tok not in TOKENS:
            F("ids", f"{lid}: size token {tok!r} is not one of {', '.join(TOKENS)}")
        if typ not in TYPES:
            F("ids", f"{lid}: type {typ!r} is not نص or اقتباس")
        n = count_words(line)
        info[lid] = n
        if n > LINE_WORDS_MAX:
            F("length", f"{lid}: {n} words, about {n / 3:.0f} s spoken; a line has {LINE_WORDS_MAX} words at most: split it into "
                        "lines that each stand alone (skills/script/SKILL.md S22)")
        if HARAKAT.search(line):
            F("marks", f"{lid}: harakat on screen (rules/ARABIC-TEXT.md §4)")
        if TANWEEN.search(line):
            F("marks", f"{lid}: tanween on screen; only a selective shadda is kept (rules/ARABIC-TEXT.md §4)")
        if EASTERN.search(line):
            F("marks", f"{lid}: Eastern digits; numbers on screen are 0–9")
        if re.search("[\u0600-\u06ff]", line) and LATIN_PUNCT.search(line):
            F("marks", f"{lid}: Latin , ; ? in an Arabic line; use ، ؛ ؟")
        if '"' in line:
            F("marks", f"{lid}: \" \" quotation marks; use « » (skills/script/SKILL.md S8)")
        for num in re.findall(r"\d+(?:\.\d+)?", western(line)):
            if num not in src_numbers:
                F("number", f"{lid}: {num} is not in the summary; every number comes from the txt alone")
        if typ != "اقتباس":
            lw = words(strip_names(line))
            hits = {" ".join(g) for g in (tuple(lw[i:i + N]) for i in range(len(lw) - N + 1)) if g in src_grams}
            for g in sorted(hits):
                F("copy", f"{lid}: «{g}» is in the summary (rewrite it, or mark the line اقتباس if it is a quotation from the text)")

    total_words = sum(count_words(re.sub(r"\s+", " ", c[1].replace("{", "").replace("}", "").replace("//", " "))) for c in rows if len(c) > 1)
    report.append(f"words: {total_words} (the script is {WORDS_MIN}–{WORDS_MAX} words)")
    report.append(f"lines: {len(order)}   (timing comes from Rafat's voice-over and timing file, recorded after gate 1: no estimate here)")
    if not WORDS_MIN <= total_words <= WORDS_MAX:
        F("total", f"the script has {total_words} words; a reel script is {WORDS_MIN}–{WORDS_MAX} words (skills/script/SKILL.md S19)")
    report.append(f"declared names left out of the copy check: {len(names)}")
    # hedges: the summary's cautious words, against the script's (skills/script/SKILL.md S17)
    def hedge_re(h):
        return re.compile(r"(?:^|(?<=[\s،؛.«(]))[وفبل]?(?:ال)?" + re.escape(h) + r"(?=$|[\s،؛.»):؟])")
    def hedge_count(t):
        return sum(len(hedge_re(h).findall(t)) for h in HEDGES)
    script_text = " ".join(c[1] for c in rows if len(c) > 1)
    hs, hl = hedge_count(src), hedge_count(script_text)
    found = sorted({h for h in HEDGES if hedge_re(h).search(src)})
    report.append(f"hedges in the summary: {hs} ({'، '.join(found) or '-'}); in the script: {hl}")
    dropped = field(script_text_all, "التحفظات المتروكة")
    if hs and hl < hs / 2:
        if filled(dropped):
            report.append(f"hedges left out, and why (script §2): {dropped}")
        else:
            F("hedges", f"the summary has {hs} hedges and the script {hl}: keep each claim's caution in its line, or write in "
                        "the plan's «التحفظات المتروكة» line which were left out and why (skills/script/SKILL.md S17)")

    if a.scenes:
        srows = [cells(r) for r in Path(a.scenes).read_text(encoding="utf-8").splitlines() if r.strip().startswith("|")]
        srows = [c for c in srows if c and ID_SCENE.fullmatch(c[0])]
        if not srows:
            F("scenes", "no scene rows found: | S07 | <chapter> | L01-03..L01-07 | 35 | ... |")
        owner, video = {}, 0.0
        report.append("\n| scene | seconds | lines | words |\n|---|---|---|---|")
        for c in srows:
            sid = c[0]
            if len(c) < 4:
                F("scenes", f"{sid}: a row needs id, chapter, lines and seconds")
                continue
            ids = expand(c[2], order)
            dur = western(c[3])
            if ids is None:
                F("scenes", f"{sid}: line range {c[2]!r} does not run forward through existing ids")
                continue
            if not re.fullmatch(r"\d+(\.\d+)?", dur):
                F("scenes", f"{sid}: seconds {c[3]!r} is not a number")
                continue
            dur = float(dur)
            video += dur
            wsum = 0
            for i in ids:
                if i not in info:
                    F("scenes", f"{sid}: {i} is not a line of the script")
                    continue
                if i in owner:
                    F("scenes", f"{i}: in {owner[i]} and {sid}")
                owner[i] = sid
                wsum += info[i]
            report.append(f"| {sid} | {dur:g} | {len(ids)} | {wsum} |")
        for i in order:
            if i not in owner:
                F("scenes", f"{i}: in no scene")
        scenes_text = Path(a.scenes).read_text(encoding="utf-8")
        visual_system(scenes_text, F, report)
        cast = cast_table(scenes_text, F, report)
        stage_cards(scenes_text, {c[0]: (expand(c[2], order) or [], c[3]) for c in srows if len(c) >= 4}, F, report, cast)
        report.insert(1, f"reel length from the scene table: {video:g} s")
        if not VIDEO_MIN <= video <= VIDEO_MAX:
            F("scenes", f"the reel is {video:g} s; a reel is 60–90 s (rules/REELS-FORMAT.md §1)")

    out = ["# Script check", "", *report, "", f"Result: {'FAIL' if fails else 'PASS'} ({len(fails)} fail)", ""]
    out += fails
    text = "\n".join(out) + "\n"
    # on screen: the numbers, the result and every FAIL; the per-scene tables stay in the report file
    print("\n".join(l for l in text.splitlines() if l.strip() and not (a.out and l.startswith(("|", "# ")))))
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(text, encoding="utf-8")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
