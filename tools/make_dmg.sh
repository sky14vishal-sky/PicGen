#!/bin/zsh
# Package dist/PicGen.app into a DMG.  Not run automatically.
#
# The app bundle points at this repo and at the external Python/PyQt6 install,
# so build it on the machine that will use it.  Engine and models are never
# inside the DMG.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP="$ROOT/dist/PicGen.app"
VERSION="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' \
  "$APP/Contents/Info.plist" 2>/dev/null || echo 0.1.0)"
DMG="$ROOT/dist/PicGen-$VERSION.dmg"
STAGE="$ROOT/dist/dmg-stage"

if [ ! -d "$APP" ]; then
  echo "Missing $APP — run tools/build_app.py first." >&2
  exit 1
fi

rm -rf "$STAGE" "$DMG"
mkdir -p "$STAGE"
cp -R "$APP" "$STAGE/PicGen.app"
ln -s /Applications "$STAGE/Applications"

cat > "$STAGE/Read me.txt" <<'TXT'
PicGen
======

Drag PicGen.app to Applications, then double-click it.

PicGen needs the Python environment with PyQt6 that built it, and the
stable-diffusion.cpp engine + models stay outside the app.  On this machine
the engine is detected automatically; use the gear icon (or Cmd+,) to point
PicGen at a different engine folder or local model files.

Images are saved to ~/Pictures/PicGen.
Settings live in ~/.config/picgen/config.json.
Help is in the app's Help menu.
TXT

hdiutil create \
  -volname "PicGen" \
  -srcfolder "$STAGE" \
  -ov \
  -format UDZO \
  "$DMG"

rm -rf "$STAGE"
echo "Wrote $DMG"
