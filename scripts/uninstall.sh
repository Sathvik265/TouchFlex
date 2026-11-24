#!/bin/bash
# Removes the TouchFlex LaunchAgent. Asks before restoring MTMR's original
# items.json and before deleting ~/.touchflex (both default to "no").
# Usage: scripts/uninstall.sh [--restore-original] [--purge] [--yes]
set -euo pipefail
LABEL="com.touchflex.agent"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
DATA="$HOME/.touchflex"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
RESTORE=ask; PURGE=ask; YES=0
for a in "$@"; do
  case "$a" in
    --restore-original) RESTORE=yes ;;
    --purge) PURGE=yes ;;
    --yes|-y) YES=1 ;;
    *) echo "unknown option: $a" >&2; exit 2 ;;
  esac
done
ask() { [ $YES = 1 ] && return 1; read -r -p "$1 [y/N] " r; case "$r" in y|Y|yes) return 0 ;; *) return 1 ;; esac; }

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null && echo "stopped $LABEL" || echo "$LABEL was not running"
if [ -f "$PLIST" ]; then rm -f "$PLIST"; echo "removed $PLIST"; fi

if [ -f "$DATA/backup/original-items.json" ]; then
  if [ "$RESTORE" = yes ] || { [ "$RESTORE" = ask ] && ask "Restore MTMR's original items.json from $DATA/backup?"; }; then
    (cd "$REPO" && PYTHONPATH="$REPO" python3 -m touchflex restore) && echo "original MTMR config restored"
  else
    echo "left MTMR's items.json as it is (original kept in $DATA/backup/original-items.json)"
  fi
fi

if [ -d "$DATA" ]; then
  if [ "$PURGE" = yes ] || { [ "$PURGE" = ask ] && ask "Delete $DATA (profiles, backups, logs)?"; }; then
    rm -rf "$DATA"; echo "deleted $DATA"
  else
    echo "kept $DATA"
  fi
fi
