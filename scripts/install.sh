#!/bin/bash
# Installs the TouchFlex LaunchAgent for the current user only.
#   - writes ~/Library/LaunchAgents/com.touchflex.agent.plist
#   - starts `python3 -m touchflex serve` (web UI on 127.0.0.1 + URL watcher)
#   - creates ~/.touchflex/ (profiles, backups, logs)
# It does NOT touch MTMR's items.json; nothing changes on the Touch Bar until
# you press "Apply now" in the UI (or run `python3 -m touchflex apply`).
#
# Usage: scripts/install.sh [--port 8765] [--no-watch] [--build-validator] [--yes]
set -euo pipefail

LABEL="com.touchflex.agent"
PORT=8765
WATCH=1
BUILD_VALIDATOR=0
ASSUME_YES=0
while [ $# -gt 0 ]; do
  case "$1" in
    --port) PORT="$2"; shift 2 ;;
    --no-watch) WATCH=0; shift ;;
    --build-validator) BUILD_VALIDATOR=1; shift ;;
    --yes|-y) ASSUME_YES=1; shift ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done
case "$PORT" in (*[!0-9]*|'') echo "invalid port" >&2; exit 2 ;; esac

[ "$(uname)" = "Darwin" ] || { echo "macOS only" >&2; exit 1; }
REPO="$(cd "$(dirname "$0")/.." && pwd)"
PY="$(command -v python3 || true)"
[ -n "$PY" ] || { echo "python3 not found" >&2; exit 1; }
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' || { echo "Python 3.9+ required" >&2; exit 1; }

DATA="$HOME/.touchflex"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
MTMR_VER="$(defaults read /Applications/MTMR.app/Contents/Info.plist CFBundleShortVersionString 2>/dev/null || echo 'not installed')"

cat <<EOF
TouchFlex install
  repo        $REPO
  python      $PY
  LaunchAgent $PLIST  (user-level, starts at login)
  web UI      http://127.0.0.1:$PORT  (loopback only)
  URL watcher $([ $WATCH = 1 ] && echo on || echo off)
  data        $DATA
  MTMR        $MTMR_VER
EOF
case "$MTMR_VER" in
  0.2[89]*|0.[3-9]*|[1-9]*) ;;
  *) echo
     echo "WARNING: TouchFlex needs MTMR 0.28+. Update MTMR from its menu-bar icon"
     echo "         -> 'Check for Updates…'. Apply stays disabled until then." ;;
esac
if [ $ASSUME_YES = 0 ]; then
  read -r -p "Proceed? [y/N] " ans
  case "$ans" in y|Y|yes) ;; *) echo "aborted"; exit 1 ;; esac
fi

mkdir -p "$DATA/logs" "$HOME/Library/LaunchAgents"
chmod 700 "$DATA"

ARGS="<string>$PY</string><string>-m</string><string>touchflex</string><string>serve</string><string>--port</string><string>$PORT</string>"
[ $WATCH = 1 ] || ARGS="$ARGS<string>--no-watch</string>"

TMP="$(mktemp)"
cat > "$TMP" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array>$ARGS</array>
  <key>WorkingDirectory</key><string>$REPO</string>
  <key>EnvironmentVariables</key><dict><key>PYTHONPATH</key><string>$REPO</string></dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict>
  <key>ThrottleInterval</key><integer>10</integer>
  <key>ProcessType</key><string>Background</string>
  <key>StandardOutPath</key><string>$DATA/logs/agent.log</string>
  <key>StandardErrorPath</key><string>$DATA/logs/agent.log</string>
</dict>
</plist>
EOF
plutil -lint "$TMP" >/dev/null
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
mv "$TMP" "$PLIST"
chmod 644 "$PLIST"
launchctl bootstrap "gui/$(id -u)" "$PLIST"

if [ $BUILD_VALIDATOR = 1 ]; then
  "$REPO/tools/build-mtmr-validator.sh" v0.28 || echo "validator build failed (optional) — continuing"
fi

for _ in 1 2 3 4 5 6 7 8 9 10; do
  if curl -fsS -o /dev/null "http://127.0.0.1:$PORT/api/palette"; then
    echo "TouchFlex is running: http://127.0.0.1:$PORT"
    echo "Next: open it, review profiles, then press 'Apply now'."
    exit 0
  fi
  sleep 0.5
done
echo "Agent installed but the UI did not answer yet; see $DATA/logs/agent.log" >&2
exit 1
