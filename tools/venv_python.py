"""Run a tool in the Python that tools/install_tools.sh made (Pillow with libraqm, and numpy), when it exists, so that
`python3 tools/<tool>.py` works whatever the system Python lacks."""
import os
import sys
from pathlib import Path


def use():
    """Call it first thing in a tool that needs Pillow or numpy: it restarts the same command in the venv's Python."""
    venv = Path(os.environ.get("BOLDTOON_ROOT", "~/boldtoon")).expanduser() / "tools" / "venv"
    py = venv / "bin" / "python"
    if py.is_file() and Path(sys.prefix).resolve() != venv.resolve():
        os.execv(str(py), [str(py), *sys.argv])
