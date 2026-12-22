#!/usr/bin/env bash
# Install the BoldToon Reels tools once into the executor's fixed tools folder (WORKFLOW.md §2.1, setup in stage 01).
#
#   bash tools/install_tools.sh            # install what is missing, then run tools_check.py
#   bash tools/install_tools.sh --check    # install nothing; only report what is there
#
# Where: ${BOLDTOON_ROOT:-$HOME/boldtoon}/tools. Never inside a video folder or the character library.
# Needs network access. Linux x86_64 or aarch64 (the Gemini Task remote computer, or a Linux machine).
#
# Sources (official only, each checked before use):
#   PhotoCraft, EffectCraft and FilmCraft: GitHub releases of storytold/<app>, the Linux tar.gz, checked against the
#   release's SHA256SUMS.txt; the archive holds bin/<app>-cli (each app's docs/mcp.md and packaging/linux).
#   Cairo and Readex Pro: google/fonts at the pinned commit, checked against the hashes in rules/ARABIC-TEXT.md §2.
#   Pillow and numpy (PyPI) in a venv; ffmpeg/ffprobe from the system package manager.
# The image generator is the executor's own (stages 03-04) and is not installed here.
# A step that fails is reported as missing, and the stages that need that tool stop (WORKFLOW.md §3.1).
set -u -o pipefail   # no -e: every step runs and reports; pipefail keeps a check's status through tee

ROOT="${BOLDTOON_ROOT:-$HOME/boldtoon}"
T="$ROOT/tools"
HERE="$(cd "$(dirname "$0")" && pwd)"
CHECK_ONLY=0
[ "${1:-}" = "--check" ] && CHECK_ONLY=1

# Pinned versions (project/STATUS.md §2). Change them here only, with a line in STATUS.md.
PHOTOCRAFT_VERSION="${PHOTOCRAFT_VERSION:-0.24.6}"
EFFECTCRAFT_VERSION="${EFFECTCRAFT_VERSION:-0.27.0}"
FILMCRAFT_VERSION="${FILMCRAFT_VERSION:-0.21.1}"
PILLOW_VERSION="13.0.0"
NUMPY_VERSION="2.5.3"
FONTS_COMMIT="ba5b6e57f9ba58c967fbe54dafb5eaa12fcc77c9"
CAIRO_SHA="667c987182391c91f4e57a2f455b1794fb5e3ee6ca4ef3383e86bb690fa9c964"
READEX_SHA="268bba7e1e8f3b14d798b3fb0e40ebaa3fc39308c9ac0020e2faf6df181cc30e"

case "$(uname -m)" in
  x86_64|amd64) ARCH=x86_64 ;;
  aarch64|arm64) ARCH=aarch64 ;;
  *) ARCH="$(uname -m)" ;;
esac

mkdir -p "$T/bin" "$T/fonts" "$T/downloads"
REPORT="$T/install-report.txt"
: >"$REPORT"
say() { echo "$*" | tee -a "$REPORT"; }
fetch() { curl -fsSL --retry 3 -o "$2" "$1"; }

install_craft() {  # app version
  local app="$1" ver="$2" dest="$T/$1/$2" base="$1-$2-linux-$ARCH"
  local url="https://github.com/storytold/$app/releases/download/v$ver"
  if [ -x "$dest/bin/$app-cli" ]; then
    ln -sf "$dest/bin/$app-cli" "$T/bin/$app-cli"
    say "ok      $app $ver already installed: $dest/bin/$app-cli"
    return 0
  fi
  if [ "$CHECK_ONLY" = 1 ]; then say "missing $app $ver"; return 1; fi
  local dl="$T/downloads/$app-$ver"
  mkdir -p "$dl"
  if ! fetch "$url/SHA256SUMS.txt" "$dl/SHA256SUMS.txt" || ! fetch "$url/$base.tar.gz" "$dl/$base.tar.gz"; then
    say "FAILED  $app $ver: download from $url failed (network access on? release asset $base.tar.gz present?)"
    return 1
  fi
  if ! (cd "$dl" && grep " \*\?$base.tar.gz\$" SHA256SUMS.txt | sha256sum -c --status -); then
    say "FAILED  $app $ver: $base.tar.gz does not match SHA256SUMS.txt; not installed"
    return 1
  fi
  mkdir -p "$dest"
  tar -xzf "$dl/$base.tar.gz" -C "$dest" --strip-components=1
  if [ ! -x "$dest/bin/$app-cli" ]; then
    say "FAILED  $app $ver: bin/$app-cli not found in the tarball (list it: tar -tzf $dl/$base.tar.gz | head)"
    return 1
  fi
  ln -sf "$dest/bin/$app-cli" "$T/bin/$app-cli"
  say "ok      $app $ver installed: $dest/bin/$app-cli (sha256 checked)"
}

install_font() {  # repo-path file sha
  local path="$1" file="$2" sha="$3"
  if [ -f "$T/fonts/$file" ] && [ "$(sha256sum "$T/fonts/$file" | cut -d' ' -f1)" = "$sha" ]; then
    say "ok      font $file (sha256 matches)"
    return 0
  fi
  if [ "$CHECK_ONLY" = 1 ]; then say "missing font $file"; return 1; fi
  local enc="${path//\[/%5B}"; enc="${enc//\]/%5D}"
  local raw="https://raw.githubusercontent.com/google/fonts/$FONTS_COMMIT"
  if ! fetch "$raw/$enc" "$T/fonts/$file.part"; then say "FAILED  font $file: download failed"; return 1; fi
  if [ "$(sha256sum "$T/fonts/$file.part" | cut -d' ' -f1)" != "$sha" ]; then
    rm -f "$T/fonts/$file.part"; say "FAILED  font $file: sha256 differs from rules/ARABIC-TEXT.md §2"; return 1
  fi
  mv "$T/fonts/$file.part" "$T/fonts/$file"
  say "ok      font $file installed (sha256 checked)"
}

say "BoldToon tools: $T  (arch $ARCH, $(date '+%Y-%m-%d %H:%M'))"
install_craft photocraft "$PHOTOCRAFT_VERSION"
install_craft effectcraft "$EFFECTCRAFT_VERSION"
install_craft filmcraft "$FILMCRAFT_VERSION"
install_font "ofl/cairo/Cairo[slnt,wght].ttf" "Cairo[slnt,wght].ttf" "$CAIRO_SHA"
install_font "ofl/readexpro/ReadexPro[HEXP,wght].ttf" "ReadexPro[HEXP,wght].ttf" "$READEX_SHA"

# Pillow with libraqm, and numpy, in a venv
PY="$T/venv/bin/python"
if [ -x "$PY" ] && "$PY" -c "import PIL, numpy" 2>/dev/null; then
  say "ok      Pillow and numpy in $T/venv"
elif [ "$CHECK_ONLY" = 1 ]; then
  say "missing venv with Pillow and numpy"
elif python3 -m venv "$T/venv" && "$T/venv/bin/pip" install -q "Pillow==$PILLOW_VERSION" "numpy==$NUMPY_VERSION"; then
  say "ok      Pillow $PILLOW_VERSION and numpy $NUMPY_VERSION installed in $T/venv"
else
  say "FAILED  venv or pip install failed"
fi
[ -x "$PY" ] || PY=python3

# ffmpeg from the system (the checks and the review preview of stages 06-08)
if command -v ffmpeg >/dev/null 2>&1 && command -v ffprobe >/dev/null 2>&1; then
  say "ok      $(ffmpeg -version | head -1)"
else
  say "missing ffmpeg/ffprobe: install them with the system package manager (apt-get install ffmpeg)"
fi

say ""
"$PY" "$HERE/tools_check.py" --root "$ROOT" | tee -a "$REPORT"
exit $?   # tools_check.py's status: 1 when a tool is missing, so a failed install never reads as done
