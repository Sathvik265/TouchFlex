#!/bin/bash
# Builds dist/TouchFlex.app: menu bar app = TouchFlex engine + editor window + MTMR.
#
# MTMR (github.com/Toxblh/MTMR, MIT) is compiled from source into the TouchFlex
# binary, pinned to MTMR_TAG / MTMR_COMMIT below, so no separate MTMR app runs.
# Needs Xcode (swiftc, clang, actool), git and python3.
#
# Usage: tools/build_app.sh [--install] [--release] [--no-mtmr]
#   --install   copy the app to /Applications (or ~/Applications)
#   --release   universal (arm64 + x86_64) and bundle a standalone Python, so the
#               app runs on Macs without python3; used by tools/release.sh
#   --no-mtmr   old layout: no built-in MTMR, drive a separately installed MTMR.app
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$HERE/dist/TouchFlex.app"
CACHE="$HERE/build"

MTMR_TAG="v0.28"
MTMR_COMMIT="74086d40f4e9b0a40f95cfb76c38022610ee3448"   # "Build 457 (0.28 beta 1)"
MTMR_VERSION="0.28"
# python-build-standalone (astral-sh), stripped install_only builds; sha256 from the release
PY_RELEASE="20261201"
PY_VERSION="3.12.16"
PY_SHA_arm64="36a3944fac60849b70a557f7b3ae6bbe71ffd8776a903b836e9517067de83f65"
PY_SHA_x86_64="67787e702e1deee0e5b718668371b122ae3df669298890c47a5a1b03874b1607"

INSTALL=0; RELEASE=0; WITH_MTMR=1
for a in "$@"; do
  case "$a" in
    --install) INSTALL=1 ;;
    --release) RELEASE=1 ;;
    --no-mtmr) WITH_MTMR=0 ;;
    *) echo "unknown option: $a" >&2; exit 2 ;;
  esac
done

PY="$(command -v python3)"
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' || { echo "Python 3.9+ required" >&2; exit 1; }
SDK="$(xcrun --show-sdk-path)"
if [ $RELEASE = 1 ]; then ARCHS="arm64 x86_64"; else ARCHS="$(uname -m)"; fi
MIN_OS=12.0

rm -rf "$OUT"
mkdir -p "$OUT/Contents/MacOS" "$OUT/Contents/Resources/app" "$OUT/Contents/Resources/LICENSES" "$CACHE"

# ---- MTMR source, pinned ----------------------------------------------------
M=""
if [ $WITH_MTMR = 1 ]; then
  SRC="$CACHE/MTMR-$MTMR_TAG"
  if [ ! -d "$SRC/.git" ] || [ "$(git -C "$SRC" rev-parse HEAD)" != "$MTMR_COMMIT" ]; then
    rm -rf "$SRC"
    git clone -q --depth 1 --branch "$MTMR_TAG" https://github.com/Toxblh/MTMR.git "$SRC"
  fi
  [ "$(git -C "$SRC" rev-parse HEAD)" = "$MTMR_COMMIT" ] || { echo "MTMR $MTMR_TAG is not commit $MTMR_COMMIT" >&2; exit 1; }
  # TouchFlex's changes to MTMR (leak, CPU and latency fixes) live in one patch. To change
  # MTMR: edit build/MTMR-<tag>, then save with  git -C build/MTMR-<tag> diff --binary > app/mtmr-patches/touchflex.patch
  PATCH="$HERE/app/mtmr-patches/touchflex.patch"
  CUR="$(git -C "$SRC" diff --binary)"
  if [ "$CUR" != "$(cat "$PATCH")" ]; then
    if [ -n "$CUR" ]; then
      echo "$SRC has edits that are not in app/mtmr-patches/touchflex.patch." >&2
      echo "Save them:    git -C \"$SRC\" diff --binary > \"$PATCH\"" >&2
      echo "or drop them: git -C \"$SRC\" checkout -- ." >&2
      exit 1
    fi
    git -C "$SRC" apply "$PATCH"
  fi
  M="$SRC/MTMR"
  cp "$SRC/LICENSE" "$OUT/Contents/Resources/LICENSES/MTMR-LICENSE.txt"
fi

# ---- the binary: TouchFlex (+ MTMR), one slice per arch, then lipo ------------
SLICES=()
for ARCH in $ARCHS; do
  T="$ARCH-apple-macos$MIN_OS"
  OBJ="$CACHE/obj-$ARCH"; rm -rf "$OBJ"; mkdir -p "$OBJ"
  SWIFT=("$HERE/app/main.swift")
  EXTRA=()
  if [ $WITH_MTMR = 1 ]; then
    for f in "$M"/CBridge/*.m "$M"/CBridge/*.c; do
      clang -c -O2 -fobjc-arc -fmodules -target "$T" -isysroot "$SDK" -I"$M/CBridge" "$f" -o "$OBJ/$(basename "$f").o"
    done
    SWIFT+=("$HERE/app/mtmr_host.swift" "$HERE/app/mtmr_perf.swift" "$HERE/app/mtmr_scrubber.swift")
    while IFS= read -r f; do SWIFT+=("$f"); done < <(find "$M" -name '*.swift' ! -name AppDelegate.swift | sort)
    EXTRA=(-D BUILTIN_MTMR -import-objc-header "$M/CBridge/TouchBarPrivateApi-Bridging.h" -I "$M/CBridge"
           -F "$SDK/System/Library/PrivateFrameworks"
           -framework DFRFoundation -framework CoreBrightness -framework MultitouchSupport -framework CoreDisplay
           "$OBJ"/*.o)
  fi
  swiftc -O -swift-version 5 -target "$T" -sdk "$SDK" ${EXTRA[@]+"${EXTRA[@]}"} "${SWIFT[@]}" -o "$OBJ/TouchFlex"
  SLICES+=("$OBJ/TouchFlex")
done
lipo -create "${SLICES[@]}" -output "$OUT/Contents/MacOS/TouchFlex"
# the engine's AppleScript helper: the same binary, run with --osa-helper. Kept out of
# Contents/MacOS so LaunchServices does not register it as a second TouchFlex app.
mkdir -p "$OUT/Contents/Helpers"
cp "$OUT/Contents/MacOS/TouchFlex" "$OUT/Contents/Helpers/touchflex-osa-helper"

# MTMR's resources: its image assets (widget icons) and the default preset it
# copies to items.json when there is none
if [ $WITH_MTMR = 1 ]; then
  xcrun actool "$M/Assets.xcassets" --compile "$OUT/Contents/Resources" --platform macosx \
    --minimum-deployment-target "$MIN_OS" --output-format human-readable-text --notices --warnings >/dev/null
  cp "$M/defaultPreset.json" "$OUT/Contents/Resources/"
fi

# engine, editor and preset library
rsync -a --exclude __pycache__ --exclude '*.pyc' "$HERE/touchflex" "$HERE/web" "$HERE/presets" "$OUT/Contents/Resources/app/"
cp "$HERE/presets/LICENSE" "$OUT/Contents/Resources/LICENSES/MTMR-presets-LICENSE.txt" 2>/dev/null || true

# ---- bundled Python (release builds) -------------------------------------------
if [ $RELEASE = 1 ]; then
  PYDIR="$CACHE/python-$PY_VERSION"
  if [ ! -x "$PYDIR/universal/bin/python3" ]; then
    rm -rf "$PYDIR"; mkdir -p "$PYDIR"
    for ARCH in arm64 x86_64; do
      [ $ARCH = arm64 ] && TRIPLE=aarch64-apple-darwin || TRIPLE=x86_64-apple-darwin
      SHA_VAR="PY_SHA_$ARCH"; WANT="${!SHA_VAR}"
      TGZ="$PYDIR/py-$ARCH.tar.gz"
      curl -fsSL -o "$TGZ" "https://github.com/astral-sh/python-build-standalone/releases/download/$PY_RELEASE/cpython-$PY_VERSION+$PY_RELEASE-$TRIPLE-install_only_stripped.tar.gz"
      GOT="$(shasum -a 256 "$TGZ" | awk '{print $1}')"
      [ "$GOT" = "$WANT" ] || { echo "Python $ARCH checksum mismatch: $GOT" >&2; exit 1; }
      mkdir -p "$PYDIR/$ARCH"; tar -xzf "$TGZ" -C "$PYDIR/$ARCH"
    done
    # one universal tree: arm64's files, with every Mach-O merged with its x86_64 twin
    cp -R "$PYDIR/arm64/python" "$PYDIR/universal"
    ( cd "$PYDIR/arm64/python" && find . -type f ) | while IFS= read -r f; do
      if file -b "$PYDIR/arm64/python/$f" | grep -q Mach-O; then
        lipo -create "$PYDIR/arm64/python/$f" "$PYDIR/x86_64/python/$f" -output "$PYDIR/universal/$f"
      fi
    done
    # trim what an engine never imports
    L="$PYDIR/universal/lib/python${PY_VERSION%.*}"
    rm -rf "$L/test" "$L/idlelib" "$L/tkinter" "$L/turtledemo" "$L/ensurepip" "$L/lib2to3" "$L/pydoc_data" \
      "$L"/lib-dynload/_tkinter* "$PYDIR/universal/lib"/libtcl* "$PYDIR/universal/lib"/libtk* "$PYDIR/universal/lib"/tcl* \
      "$PYDIR/universal/lib"/tk* "$PYDIR/universal/include" "$PYDIR/universal/share"
    find "$PYDIR/universal" -name __pycache__ -prune -exec rm -rf {} +
  fi
  cp -R "$PYDIR/universal" "$OUT/Contents/Resources/python"
  cp "$PYDIR/arm64/python/lib/python${PY_VERSION%.*}/LICENSE.txt" "$OUT/Contents/Resources/LICENSES/Python-LICENSE.txt" 2>/dev/null || true
fi

# ---- Info.plist ----------------------------------------------------------------
VERSION="$("$PY" -c "import sys; sys.path.insert(0, '$HERE'); import touchflex; print(touchflex.__version__)")"
"$PY" - "$OUT/Contents/Info.plist" "$VERSION" "$PY" "$WITH_MTMR" "$MTMR_VERSION" <<'PYPLIST'
import plistlib, sys
out, version, py, with_mtmr, mtmr_version = sys.argv[1:6]
info = {
    "CFBundleIdentifier": "local.touchflex.app",
    "CFBundleName": "TouchFlex", "CFBundleDisplayName": "TouchFlex", "CFBundleExecutable": "TouchFlex",
    "CFBundlePackageType": "APPL", "CFBundleShortVersionString": version, "CFBundleVersion": version,
    "CFBundleIconFile": "AppIcon", "LSMinimumSystemVersion": "12.0", "LSUIElement": True,
    "NSHighResolutionCapable": True,
    "NSAppleEventsUsageDescription": "TouchFlex reads your browser's tabs and what is playing in Spotify, Music "
        "or YouTube to show them on the Touch Bar, and runs the AppleScript buttons you add.",
    "NSHumanReadableCopyright": "TouchFlex. Includes MTMR (MIT, Anton Palgunov) and Python (PSF License).",
    "TFPython": py,
}
if with_mtmr == "1":
    info["TFMTMRVersion"] = mtmr_version
    # what MTMR's widgets may ask macOS for, worded for TouchFlex
    info.update({
        "NSCalendarsUsageDescription": "TouchFlex shows your next calendar events on the Touch Bar (Up Next widget).",
        "NSLocationUsageDescription": "The Touch Bar weather widget uses your location.",
        "NSLocationWhenInUseUsageDescription": "The Touch Bar weather widget uses your location.",
        "NSLocationAlwaysAndWhenInUseUsageDescription": "The Touch Bar weather widget uses your location.",
        "NSBluetoothAlwaysUsageDescription": "TouchFlex shows the battery level of Bluetooth devices on the Touch Bar.",
        "NSBluetoothPeripheralUsageDescription": "TouchFlex shows the battery level of Bluetooth devices on the Touch Bar.",
        "NSAppleMusicUsageDescription": "TouchFlex shows what is playing in Music on the Touch Bar.",
    })
with open(out, "wb") as f:
    plistlib.dump(info, f)
PYPLIST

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

# ---- Safari extension: TouchFlex Tab Previews ------------------------------------
# Tab thumbnails without the Screen Recording permission: the browser snapshots its
# own page (as Safari's own Touch Bar does) and posts it to TouchFlex on 127.0.0.1.
# Safari loads web extensions only from an app extension inside an app, so the
# same JavaScript the Brave/Chrome build uses is wrapped in TouchFlexTabs.appex.
EXT="$HERE/touchflex/browser_ext"
APPEX="$OUT/Contents/PlugIns/TouchFlexTabs.appex"
mkdir -p "$APPEX/Contents/MacOS" "$APPEX/Contents/Resources"
EXT_SLICES=()
for ARCH in $ARCHS; do
  swiftc -O -swift-version 5 -parse-as-library -module-name TouchFlexTabs -target "$ARCH-apple-macos$MIN_OS" -sdk "$SDK" \
    -Xlinker -e -Xlinker _NSExtensionMain "$EXT/SafariWebExtensionHandler.swift" -o "$CACHE/obj-$ARCH/TouchFlexTabs"
  EXT_SLICES+=("$CACHE/obj-$ARCH/TouchFlexTabs")
done
lipo -create "${EXT_SLICES[@]}" -output "$APPEX/Contents/MacOS/TouchFlexTabs"
cp "$EXT/background.js" "$APPEX/Contents/Resources/"
cp "$EXT/manifest.safari.json" "$APPEX/Contents/Resources/manifest.json"
for s in 48 96 128 256; do
  sips -z $s $s "$ICONSET/icon_512x512@2x.png" --out "$APPEX/Contents/Resources/icon-$s.png" >/dev/null
done
"$PY" - "$APPEX/Contents/Info.plist" "$VERSION" <<'PYPLIST'
import plistlib, sys
out, version = sys.argv[1:3]
with open(out, "wb") as f:
    plistlib.dump({
        "CFBundleIdentifier": "local.touchflex.app.tabs",
        "CFBundleName": "TouchFlex Tab Previews", "CFBundleDisplayName": "TouchFlex Tab Previews",
        "CFBundleExecutable": "TouchFlexTabs", "CFBundlePackageType": "XPC!",
        "CFBundleShortVersionString": version, "CFBundleVersion": version,
        "CFBundleInfoDictionaryVersion": "6.0", "LSMinimumSystemVersion": "12.0",
        "NSHumanReadableDescription": "Tab thumbnails for the TouchFlex Touch Bar, without Screen Recording.",
        "NSExtension": {"NSExtensionPointIdentifier": "com.apple.Safari.web-extension",
                        "NSExtensionPrincipalClass": "SafariWebExtensionHandler"},
    }, f)
PYPLIST
APPEX_ENT="$CACHE/TouchFlexTabs.entitlements"   # app extensions must be sandboxed
"$PY" -c "import plistlib,sys; plistlib.dump({'com.apple.security.app-sandbox': True}, open(sys.argv[1], 'wb'))" "$APPEX_ENT"

# Sign with a stable identity if there is one (TOUCHFLEX_SIGN_ID, else the first
# "Apple Development" certificate): macOS ties the Accessibility / Automation
# permissions to it, so they survive rebuilds. Release builds are always signed
# ad-hoc (-): an Apple Development signature only works on this Mac.
SIGN_ID="${TOUCHFLEX_SIGN_ID:-}"
if [ $RELEASE = 0 ] && [ -z "$SIGN_ID" ]; then
  SIGN_ID="$(security find-identity -v -p codesigning 2>/dev/null | awk -F'"' '/Apple Development/ {print $2; exit}')"
fi
# The extension is signed on its own first (with its sandbox entitlement), then the
# app around it; --deep would re-sign the extension without the entitlement.
sign() {  # identity
  codesign --force -s "$1" --entitlements "$APPEX_ENT" "$APPEX" &&
  codesign --force -s "$1" "$OUT/Contents/Helpers/touchflex-osa-helper" &&
  codesign --force -s "$1" "$OUT"
}
if [ -n "$SIGN_ID" ] && sign "$SIGN_ID" >/dev/null 2>&1; then
  echo "signed with $SIGN_ID"
else
  sign - >/dev/null
  echo "signed ad-hoc (permissions reset on every rebuild; Safari needs Develop > Allow Unsigned Extensions)"
fi
echo "built $OUT ($(lipo -archs "$OUT/Contents/MacOS/TouchFlex"); MTMR built in: $([ $WITH_MTMR = 1 ] && echo "$MTMR_VERSION" || echo no); bundled Python: $([ $RELEASE = 1 ] && echo "$PY_VERSION" || echo no))"

if [ $INSTALL = 1 ]; then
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
  # let Safari find the installed copy's extension, not the one in dist/
  pluginkit -r "$APPEX" 2>/dev/null || true
  pluginkit -a "$DEST/TouchFlex.app/Contents/PlugIns/TouchFlexTabs.appex" 2>/dev/null || true
  echo "installed $DEST/TouchFlex.app"
fi
