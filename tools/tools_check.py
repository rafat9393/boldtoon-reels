#!/usr/bin/env python3
"""Tool check by real calls (WORKFLOW.md §3.1): one row per tool, ready to paste into the state file.

    python3 tools/tools_check.py                      # every tool
    python3 tools/tools_check.py --stage 06           # only the tools stage 06 needs
    python3 tools/tools_check.py --root ~/boldtoon    # where tools/install_tools.sh put them

Each check is a real call, never a guess: PhotoCraft's, EffectCraft's and FilmCraft's MCP servers are started and answer
initialize and tools/list through tools/mcp_call.py (PhotoCraft and EffectCraft with --headless and their two roots;
FilmCraft takes neither and rejects --headless); Pillow shapes Arabic with libraqm; each font is hashed against
rules/ARABIC-TEXT.md §2; ffmpeg and ffprobe print their versions.
The image generator is the executor's own (stages 03 and 04): no command line reaches it, so this tool cannot call it.
Its check is one real generation at the start of stage 03, written in the state file (stages/03-style-cast/STAGE.md).
Exit code 0 when every checked tool is there, 1 otherwise: a stage whose tool is missing stops.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if __name__ == "__main__":     # the tools run in this Python, so it is the one to check
    import venv_python
    venv_python.use()
FONTS = {"Cairo[slnt,wght].ttf": "667c987182391c91f4e57a2f455b1794fb5e3ee6ca4ef3383e86bb690fa9c964",
         "ReadexPro[HEXP,wght].ttf": "268bba7e1e8f3b14d798b3fb0e40ebaa3fc39308c9ac0020e2faf6df181cc30e"}
STAGES = {"01": ["python", "git"], "02": ["python", "ffmpeg"], "03": ["python", "pillow", "numpy", "photocraft", "effectcraft"],
          "04": ["python", "pillow", "numpy"], "05": ["photocraft", "pillow", "fonts", "numpy"],
          "06": ["effectcraft", "pillow", "numpy", "ffmpeg"], "07": ["effectcraft", "pillow", "numpy", "ffmpeg"],
          "08": ["filmcraft", "ffmpeg", "numpy"]}
ORDER = ["python", "git", "pillow", "numpy", "fonts", "photocraft", "effectcraft", "filmcraft", "ffmpeg"]


def run(argv, timeout=120):
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        return r.returncode == 0, (r.stdout + r.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)


def find(exe, root):
    cand = root / "tools" / "bin" / exe
    return str(cand) if cand.exists() else shutil.which(exe)


def mcp_check(server):
    ok, out = run([sys.executable, str(HERE / "mcp_call.py"), "check", "--server", server], timeout=180)
    first = out.splitlines()[-1] if out else ""
    return ok, first[:160]


def check(tool, root):
    if tool == "python":
        return sys.version_info >= (3, 9), sys.version.split()[0]
    if tool == "git":
        ok, out = run(["git", "--version"])
        return ok, out
    if tool == "pillow":
        try:
            from PIL import Image, ImageDraw, ImageFont, features, __version__
        except ImportError:
            return False, "Pillow not installed"
        if not features.check("raqm"):
            return False, f"Pillow {__version__} without libraqm: Arabic would be unjoined"
        return True, f"Pillow {__version__} with raqm {features.version('raqm')}"
    if tool == "numpy":  # the look checks of tools/media_check.py and tools/toon_check.py
        try:
            import numpy  # type: ignore
        except ImportError:
            return False, "numpy not installed (python3 -m pip install numpy)"
        return True, f"numpy {numpy.__version__}"
    if tool == "fonts":
        d = root / "tools" / "fonts"
        rows = []
        for name, sha in FONTS.items():
            p = d / name
            if not p.is_file():
                return False, f"missing {p}"
            if hashlib.sha256(p.read_bytes()).hexdigest() != sha:
                return False, f"{name}: sha256 differs from rules/ARABIC-TEXT.md §2"
            rows.append(name.split("[")[0])
        return True, f"{', '.join(rows)} in {d}, sha256 match"
    if tool in ("photocraft", "effectcraft", "filmcraft"):
        exe = find(f"{tool}-cli", root)
        if not exe:
            return False, f"{tool}-cli not found (tools/install_tools.sh)"
        ok, ver = run([exe, "--version"])
        if not ok:
            return False, f"{exe} --version failed: {ver[:120]}"
        tmp = Path(tempfile.mkdtemp(prefix=f"{tool}-check-"))
        # PhotoCraft and EffectCraft: --headless (no window, no desktop bridge) and both roots, as their docs/mcp.md say.
        # FilmCraft runs without a window by default, rejects --headless, and has no roots yet.
        if tool == "filmcraft":
            server = f"{exe} mcp"
        else:
            server = f"{exe} mcp --headless --automation-read-root {tmp} --automation-write-root {tmp}"
        ok, out = mcp_check(server)
        shutil.rmtree(tmp, ignore_errors=True)
        return ok, f"{ver.splitlines()[0]}; MCP: {out}"
    if tool == "ffmpeg":
        a, va = run(["ffmpeg", "-version"])
        b, vb = run(["ffprobe", "-version"])
        return a and b, (va.splitlines()[0] if a else "ffmpeg missing") + "; " + (vb.splitlines()[0] if b else "ffprobe missing")
    return False, "unknown tool"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--stage", choices=sorted(STAGES))
    ap.add_argument("--root", default=os.environ.get("BOLDTOON_ROOT", "~/boldtoon"))
    a = ap.parse_args()
    root = Path(a.root).expanduser()
    tools = STAGES[a.stage] if a.stage else ORDER
    stamp = time.strftime("%Y-%m-%d %H:%M")
    bad = 0
    print("| الأداة | النتيجة | التفاصيل | التاريخ |\n|---|---|---|---|")
    for t in tools:
        ok, msg = check(t, root)
        bad += not ok
        print(f"| {t} | {'متاحة' if ok else 'غائبة'} | {msg} | {stamp} |")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
