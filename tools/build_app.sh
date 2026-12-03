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

# icon: the brand mark from the editor's nav (a chamfered frame with an ink bar
# and an orange bar) on grey paper ruled like the editor's grid
ICONSET="$(mktemp -d)/AppIcon.iconset"; mkdir -p "$ICONSET"
osascript -l JavaScript - "$ICONSET/icon_512x512@2x.png" <<'JXA'
ObjC.import('AppKit');
function run(argv) {
  var S = 1024, rep = $.NSBitmapImageRep.alloc.initWithBitmapDataPlanesPixelsWidePixelsHighBitsPerSampleSamplesPerPixelHasAlphaIsPlanarColorSpaceNameBytesPerRowBitsPerPixel($(), S, S, 8, 4, true, false, $.NSDeviceRGBColorSpace, 0, 0);
  $.NSGraphicsContext.saveGraphicsState;
  $.NSGraphicsContext.setCurrentContext($.NSGraphicsContext.graphicsContextWithBitmapImageRep(rep));
  var c = function (r, g, b, a) { return $.NSColor.colorWithSRGBRedGreenBlueAlpha(r / 255, g / 255, b / 255, a === undefined ? 1 : a); };
  var poly = function (pts) { var p = $.NSBezierPath.bezierPath; p.moveToPoint($.NSMakePoint(pts[0][0], pts[0][1]));
    for (var i = 1; i < pts.length; i++) p.lineToPoint($.NSMakePoint(pts[i][0], pts[i][1])); p.closePath; return p; };
  var rect = function (x, y, w, h) { return $.NSBezierPath.bezierPathWithRect($.NSMakeRect(x, y, w, h)); };
  var INK = c(17, 17, 16), PAPER = c(227, 227, 224), CELL = c(244, 244, 242), ACC = c(255, 106, 26), LINE = c(17, 17, 16, 0.16);
  // the tile: grey paper in macOS's squircle (a superellipse, n = 5) on the 824 pt icon grid
  var L = 100, R = 924, B = 100, T = 924, half = 412, sq = [];
  for (var i = 0; i < 360; i++) {
    var t = i / 360 * 2 * Math.PI, ct = Math.cos(t), st = Math.sin(t);
    sq.push([512 + half * (ct < 0 ? -1 : 1) * Math.pow(Math.abs(ct), 0.4), 512 + half * (st < 0 ? -1 : 1) * Math.pow(Math.abs(st), 0.4)]);
  }
  var tile = poly(sq);
  // soft drop shadow, then the paper
  $.NSGraphicsContext.saveGraphicsState;
  var sh = $.NSShadow.alloc.init; sh.shadowColor = c(0, 0, 0, 0.28); sh.shadowBlurRadius = 28; sh.shadowOffset = $.NSMakeSize(0, -12); sh.set;
  PAPER.set; tile.fill;
  $.NSGraphicsContext.restoreGraphicsState;
  // inside the tile: the hairline grid (4 columns, rows), a lighter header cell
  $.NSGraphicsContext.saveGraphicsState;
  tile.addClip;
  CELL.set; rect(L, 718, R - L, T - 718).fill;
  LINE.set;
  [306, 512, 718].forEach(function (x) { rect(x - 2, B, 4, T - B).fill; });
  rect(L, 716, R - L, 4).fill; rect(L, 304, R - L, 4).fill;
  $.NSGraphicsContext.restoreGraphicsState;
  // the brand mark (26-unit drawing, 18 px per unit), centred: chamfered frame, ink bar, orange bar
  var u = 18, ox = 512 - 13 * u, oy = 512 + 13 * u;
  var P = function (x, y) { return [ox + x * u, oy - y * u]; };
  var frame = poly([P(5, 2), P(21, 2), P(24, 5), P(24, 21), P(21, 24), P(5, 24), P(2, 21), P(2, 5)]);
  PAPER.set; frame.fill;
  frame.lineWidth = 1.6 * u; frame.lineJoinStyle = $.NSMiterLineJoinStyle; INK.set; frame.stroke;
  INK.set; rect(ox + 8 * u, oy - 15.5 * u, 3.2 * u, 5.5 * u).fill;
  ACC.set; rect(ox + 14.8 * u, oy - 15.5 * u, 3.2 * u, 5.5 * u).fill;
  // orange squares on two grid crossings, as on the footer wordmark's corners
  ACC.set; var q = 28;
  rect(306 - q / 2, 718 - q / 2, q, q).fill; rect(718 - q / 2, 306 - q / 2, q, q).fill;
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
