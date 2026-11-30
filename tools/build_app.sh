#!/bin/bash
# Builds dist/TouchFlex.app (menu bar app: engine + editor window; quitting
# restores plain MTMR). Needs Xcode Command Line Tools (swiftc) and python3.
# Usage: tools/build_app.sh [--install]   (--install copies it to /Applications)
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$HERE/dist/TouchFlex.app"
PY="$(command -v python3)"
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' || { echo "Python 3.9+ required" >&2; exit 1; }
rm -rf "$OUT"
mkdir -p "$OUT/Contents/MacOS" "$OUT/Contents/Resources/app"

swiftc -O -o "$OUT/Contents/MacOS/TouchFlex" "$HERE/app/main.swift"
# the engine's AppleScript helper: the same binary, run with --osa-helper. Kept out of
# Contents/MacOS so LaunchServices does not register it as a second TouchFlex app.
mkdir -p "$OUT/Contents/Helpers"
cp "$OUT/Contents/MacOS/TouchFlex" "$OUT/Contents/Helpers/touchflex-osa-helper"

# engine, editor and preset library
rsync -a --exclude __pycache__ --exclude '*.pyc' "$HERE/touchflex" "$HERE/web" "$HERE/presets" "$OUT/Contents/Resources/app/"

VERSION="$("$PY" -c "import sys; sys.path.insert(0, '$HERE'); import touchflex; print(touchflex.__version__)")"
cat > "$OUT/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleIdentifier</key><string>local.touchflex.app</string>
  <key>CFBundleName</key><string>TouchFlex</string>
  <key>CFBundleDisplayName</key><string>TouchFlex</string>
  <key>CFBundleExecutable</key><string>TouchFlex</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>$VERSION</string>
  <key>CFBundleVersion</key><string>$VERSION</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>LSUIElement</key><true/>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSAppleEventsUsageDescription</key>
  <string>TouchFlex reads your browser's tabs and what is playing in Spotify, Music or YouTube to show them on the Touch Bar.</string>
  <key>TFPython</key><string>$PY</string>
</dict>
</plist>
PLIST

# icon: a Touch Bar strip on a rounded tile
ICONSET="$(mktemp -d)/AppIcon.iconset"; mkdir -p "$ICONSET"
osascript -l JavaScript - "$ICONSET/icon_512x512@2x.png" <<'JXA'
ObjC.import('AppKit');
function run(argv) {
  var S = 1024, rep = $.NSBitmapImageRep.alloc.initWithBitmapDataPlanesPixelsWidePixelsHighBitsPerSampleSamplesPerPixelHasAlphaIsPlanarColorSpaceNameBytesPerRowBitsPerPixel($(), S, S, 8, 4, true, false, $.NSDeviceRGBColorSpace, 0, 0);
  $.NSGraphicsContext.saveGraphicsState;
  $.NSGraphicsContext.setCurrentContext($.NSGraphicsContext.graphicsContextWithBitmapImageRep(rep));
  var c = function (r, g, b, a) { return $.NSColor.colorWithSRGBRedGreenBlueAlpha(r / 255, g / 255, b / 255, a === undefined ? 1 : a); };
  var tile = $.NSBezierPath.bezierPathWithRoundedRectXRadiusYRadius($.NSMakeRect(100, 100, 824, 824), 185, 185);
  $.NSGradient.alloc.initWithStartingColorEndingColor(c(10, 102, 255), c(125, 60, 255)).drawInBezierPathAngle(tile, -60);
  c(0, 0, 0).set; $.NSBezierPath.bezierPathWithRoundedRectXRadiusYRadius($.NSMakeRect(170, 420, 684, 184), 40, 40).fill;
  var keys = [[200, c(72, 72, 74)], [330, c(29, 185, 84)], [460, c(72, 72, 74)], [590, c(255, 61, 113)], [720, c(72, 72, 74)]];
  keys.forEach(function (k) { k[1].set; $.NSBezierPath.bezierPathWithRoundedRectXRadiusYRadius($.NSMakeRect(k[0], 452, 104, 120), 22, 22).fill; });
  $.NSGraphicsContext.restoreGraphicsState;
  rep.representationUsingTypeProperties($.NSBitmapImageFileTypePNG, $()).writeToFileAtomically(argv[0], true);
  return "ok";
}
JXA
for s in 16 32 128 256 512; do
  sips -z $s $s "$ICONSET/icon_512x512@2x.png" --out "$ICONSET/icon_${s}x${s}.png" >/dev/null
  d=$((s * 2)); sips -z $d $d "$ICONSET/icon_512x512@2x.png" --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o "$OUT/Contents/Resources/AppIcon.icns"

# Sign with a stable identity if there is one (TOUCHFLEX_SIGN_ID, else the first
# "Apple Development" certificate): macOS ties the Accessibility / Automation
# permissions to it, so they survive rebuilds. Ad-hoc signing (-) works too, but
# every rebuild then looks like a new app and the permissions must be re-granted.
SIGN_ID="${TOUCHFLEX_SIGN_ID:-$(security find-identity -v -p codesigning 2>/dev/null | awk -F'"' '/Apple Development/ {print $2; exit}')}"
if [ -n "$SIGN_ID" ] && codesign --force --deep -s "$SIGN_ID" "$OUT" >/dev/null 2>&1; then
  echo "signed with $SIGN_ID"
else
  codesign --force --deep -s - "$OUT" >/dev/null 2>&1
  echo "signed ad-hoc (permissions reset on every rebuild)"
fi
echo "built $OUT"

if [ "${1:-}" = "--install" ]; then
  DEST=/Applications
  [ -w "$DEST" ] || DEST="$HOME/Applications"
  mkdir -p "$DEST"
  if pgrep -x TouchFlex >/dev/null; then
    # quit (restores plain MTMR); SIGTERM does the same if Apple Events can't reach it
    osascript -e 'quit app id "local.touchflex.app"' 2>/dev/null || pkill -TERM -x TouchFlex || true
    for _ in 1 2 3 4 5 6 7 8 9 10; do pgrep -x TouchFlex >/dev/null || break; sleep 1; done
  fi
  rm -rf "$DEST/TouchFlex.app"
  cp -R "$OUT" "$DEST/TouchFlex.app"
  echo "installed $DEST/TouchFlex.app"
fi
