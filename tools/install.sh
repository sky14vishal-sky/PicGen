#!/bin/zsh
# One-time setup: create a dedicated venv (outside the repo) and build PicGen.app.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENV="$HOME/.local/share/picgen/venv"

if [ ! -x "$VENV/bin/python" ]; then
  echo "Creating Python environment at $VENV"
  /usr/bin/python3 -m venv "$VENV"
  "$VENV/bin/python" -m pip install --upgrade pip >/dev/null
  "$VENV/bin/python" -m pip install "PyQt6>=6.6" "Pillow>=10"
fi

if ! "$VENV/bin/python" -c 'import PyQt6, PIL' >/dev/null 2>&1; then
  "$VENV/bin/python" -m pip install "PyQt6>=6.6" "Pillow>=10"
fi

PICGEN_PYTHON="$VENV/bin/python" "$VENV/bin/python" "$ROOT/tools/build_app.py"

mkdir -p "$HOME/Applications"
ln -sfn "$ROOT/dist/PicGen.app" "$HOME/Applications/PicGen.app"
echo
echo "Installed $HOME/Applications/PicGen.app"
echo "Edit config at ~/.config/picgen/config.json if your engine lives elsewhere."
