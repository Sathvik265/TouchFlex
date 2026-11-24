#!/usr/bin/env python3
"""Claude Code status line command for TouchFlex.

Claude Code runs this on every status line update and passes session JSON on
stdin (documented at code.claude.com/docs/en/statusline). We keep only the
`rate_limits` block (5-hour and 7-day used_percentage / resets_at) plus the
model name in ~/.touchflex/claude-usage.json for the Touch Bar card, and print
a short status line. Nothing else from the session (paths, transcript) is
stored. Standalone: no TouchFlex imports, stdlib only.
"""
import json
import os
import sys
import time


def main():
    try:
        data = json.load(sys.stdin)
    except ValueError:
        data = {}
    rl = data.get("rate_limits") if isinstance(data, dict) else None
    model = ((data.get("model") or {}).get("display_name") if isinstance(data, dict) else None) or "Claude"
    home = os.environ.get("TOUCHFLEX_HOME") or os.path.expanduser("~/.touchflex")
    keep = {}
    if isinstance(rl, dict):
        for k in ("five_hour", "seven_day"):
            w = rl.get(k)
            if isinstance(w, dict):
                keep[k] = {"used_percentage": w.get("used_percentage"), "resets_at": w.get("resets_at")}
    if keep:
        try:
            os.makedirs(home, mode=0o700, exist_ok=True)
            path = os.path.join(home, "claude-usage.json")
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"rate_limits": keep, "model": model, "updated_at": time.time()}, f)
            os.replace(tmp, path)
        except OSError:
            pass
    parts = [model]
    for k, label in (("five_hour", "5h"), ("seven_day", "7d")):
        p = (keep.get(k) or {}).get("used_percentage")
        if isinstance(p, (int, float)):
            parts.append(f"{label} {round(p)}%")
    print(" · ".join(parts))


if __name__ == "__main__":
    main()
