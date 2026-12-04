#!/bin/bash
# Builds a TouchFlex release: dist/TouchFlex-<version>.dmg (+ .sha256), and with
# --publish tags v<version> and uploads both to a GitHub Release (needs `gh`).
#
# The app inside is universal (Apple silicon + Intel), has MTMR built in and
# carries its own Python, so users install nothing else. It is signed ad-hoc,
# not notarized: on first launch macOS asks users to allow it (see the notes).
#
# Usage: tools/release.sh [--publish] [--notes FILE] [--no-build]
#   --no-build  package the existing dist/TouchFlex.app (skips tests and build)
#   version: touchflex/__init__.py __version__ (bump it first)
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
cd "$HERE"
PUBLISH=0; NOTES=""; BUILD=1
while [ $# -gt 0 ]; do
  case "$1" in
    --publish) PUBLISH=1 ;;
    --notes) NOTES="$2"; shift ;;
    --no-build) BUILD=0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

VERSION="$(python3 -c "import sys; sys.path.insert(0, '.'); import touchflex; print(touchflex.__version__)")"
TAG="v$VERSION"
APP="dist/TouchFlex.app"
DMG="dist/TouchFlex-$VERSION.dmg"
echo "== TouchFlex $VERSION"

if [ $PUBLISH = 1 ]; then
  command -v gh >/dev/null || { echo "gh (GitHub CLI) is required for --publish" >&2; exit 1; }
  [ -z "$(git status --porcelain)" ] || { echo "commit or stash your changes first: the release is tagged from HEAD" >&2; exit 1; }
  if gh release view "$TAG" >/dev/null 2>&1; then echo "release $TAG already exists: bump __version__" >&2; exit 1; fi
fi

if [ $BUILD = 1 ]; then
  echo "== tests"
  scripts/run_tests.sh
  echo "== build"
  tools/build_app.sh --release
fi
[ -x "$APP/Contents/Resources/python/bin/python3" ] || { echo "$APP is not a release build (run without --no-build)" >&2; exit 1; }

echo "== check the app"
ARCHS="$(lipo -archs "$APP/Contents/MacOS/TouchFlex")"
case "$ARCHS" in *arm64*x86_64*|*x86_64*arm64*) ;; *) echo "not universal: $ARCHS" >&2; exit 1 ;; esac
PYB="$APP/Contents/Resources/python/bin/python3"
for ARCH in arm64 x86_64; do
  # x86_64 runs under Rosetta on Apple silicon; arm64 can't run on Intel, so skip it there
  if [ $ARCH = arm64 ] && [ "$(uname -m)" != arm64 ]; then continue; fi
  arch -$ARCH "$PYB" -c 'import ssl, sqlite3, json, plistlib, urllib.request, sys; print("python", sys.version.split()[0], "ok")'
done
TMPH="$(mktemp -d)"
( cd "$APP/Contents/Resources/app" && TOUCHFLEX_HOME="$TMPH" TOUCHFLEX_MTMR_ITEMS="$TMPH/items.json" TOUCHFLEX_MTMR_EMBEDDED=0.28 \
    PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 "$HERE/$PYB" -m touchflex status >/dev/null ) && echo "engine ok"
rm -rf "$TMPH"
codesign --verify --deep --strict "$APP" && echo "signature ok"

echo "== dmg"
STAGE="$(mktemp -d)/TouchFlex"
mkdir -p "$STAGE"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
cat > "$STAGE/If macOS blocks TouchFlex.txt" <<'TXT'
TouchFlex is not notarized by Apple, so the first time you open it macOS says it
"cannot be opened" or "cannot verify" it. To allow it:

  1. Drag TouchFlex to Applications and open it once (click Done / Cancel).
  2. Open System Settings > Privacy & Security, scroll down, and click
     "Open Anyway" next to TouchFlex. Confirm with your password.

TouchFlex includes MTMR. If you also have the separate MTMR app, TouchFlex
offers to quit it, since two copies would fight over the Touch Bar.

Then allow TouchFlex under Privacy & Security > Accessibility (its keys send
key presses). Updates are signed ad-hoc, so you may need to allow it again
after installing a new version.
TXT
rm -f "$DMG" "$DMG.sha256"
hdiutil create -quiet -volname "TouchFlex $VERSION" -srcfolder "$STAGE" -fs HFS+ -format UDZO -imagekey zlib-level=9 -ov "$DMG"
rm -rf "$(dirname "$STAGE")"
( cd dist && shasum -a 256 "$(basename "$DMG")" > "$(basename "$DMG").sha256" )
echo "built $DMG ($(du -h "$DMG" | cut -f1))"
cat "$DMG.sha256"

if [ $PUBLISH = 0 ]; then
  echo "dry run: nothing published. Run tools/release.sh --publish to tag $TAG and create the GitHub Release."
  exit 0
fi

echo "== publish $TAG"
BODY="$(mktemp)"
{
  [ -n "$NOTES" ] && cat "$NOTES" && echo
  cat <<MD
## Install

1. Download **TouchFlex-$VERSION.dmg**, open it and drag **TouchFlex** to Applications.
2. Open TouchFlex. macOS blocks it the first time because it isn't notarized: open
   **System Settings → Privacy & Security** and click **Open Anyway**.
3. Allow TouchFlex under **Privacy & Security → Accessibility**.

TouchFlex includes [MTMR](https://github.com/Toxblh/MTMR) $(plutil -extract TFMTMRVersion raw "$APP/Contents/Info.plist") and its own Python,
so there is nothing else to install. If the separate MTMR app is running, TouchFlex offers to quit it.

Universal: Apple silicon and Intel MacBook Pros with a Touch Bar, macOS 12 or later.

SHA-256: \`$(cut -d' ' -f1 "$DMG.sha256")\`
MD
} > "$BODY"
git tag -a "$TAG" -m "TouchFlex $VERSION" 2>/dev/null || echo "tag $TAG exists locally, reusing it"
git push origin "$TAG"
gh release create "$TAG" "$DMG" "$DMG.sha256" --title "TouchFlex $VERSION" --notes-file "$BODY"
rm -f "$BODY"
