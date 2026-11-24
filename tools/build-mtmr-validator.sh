#!/bin/bash
# Builds ~/.touchflex/bin/mtmr-parse: MTMR's own preset parser (ItemsParsing.swift
# + JSONValue.swift from the MTMR source at the given tag) wrapped in a tiny CLI.
# TouchFlex runs it on every generated items.json before installing it.
# Needs git + swiftc (Xcode Command Line Tools). Touches only ~/.touchflex.
set -euo pipefail
TAG="${1:-v0.28}"
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="${TOUCHFLEX_HOME:-$HOME/.touchflex}/bin"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
git clone -q --depth 1 --branch "$TAG" https://github.com/Toxblh/MTMR.git "$WORK/MTMR"
M="$WORK/MTMR/MTMR"
mkdir -p "$OUT"
swiftc -O -o "$OUT/mtmr-parse" "$HERE/mtmr-parse/main.swift" \
  "$M/ItemsParsing.swift" "$M/Customizer/JSONValue.swift" \
  "$M/SupportHelpers.swift" "$M/GeneralExtensions.swift"
echo "built $OUT/mtmr-parse from MTMR $TAG"
