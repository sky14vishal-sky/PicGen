#!/bin/zsh
# Build assets/PicGen.icns from assets/icon.png using macOS tools.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$ROOT/assets/icon.png"
OUT="$ROOT/assets/PicGen.icns"

if [ ! -f "$SRC" ]; then
  echo "Missing $SRC"
  exit 1
fi

TMP="$(mktemp -d)/PicGen.iconset"
mkdir -p "$TMP"

make_size() {
  local size="$1"
  local name="$2"
  sips -z "$size" "$size" "$SRC" --out "$TMP/$name" >/dev/null
}

make_size 16   icon_16x16.png
make_size 32   icon_16x16@2x.png
make_size 32   icon_32x32.png
make_size 64   icon_32x32@2x.png
make_size 128  icon_128x128.png
make_size 256  icon_128x128@2x.png
make_size 256  icon_256x256.png
make_size 512  icon_256x256@2x.png
make_size 512  icon_512x512.png
make_size 1024 icon_512x512@2x.png

iconutil -c icns "$TMP" -o "$OUT"
echo "Wrote $OUT ($(du -h "$OUT" | cut -f1))"
