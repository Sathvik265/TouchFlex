"""Small macOS helpers built only on stock command-line tools, so TouchFlex
needs no third-party Python packages (pyobjc is not installed here).

  lsappinfo  - frontmost app / running apps (no permission prompt)
  plistlib   - installed apps' bundle ids
  osascript  - active browser tab URL (needs Automation permission)
"""
import glob
import os
import plistlib
import re
import subprocess
import time

from .schema import BROWSERS

LSAPPINFO = "/usr/bin/lsappinfo"
OSASCRIPT = "/usr/bin/osascript"


def frontmost_bundle_id():
    try:
        r = subprocess.run([LSAPPINFO, "info", "-only", "bundleid", "front"],
                           capture_output=True, text=True, timeout=2)
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r'"CFBundleIdentifier"="([^"]+)"', r.stdout)
    return m.group(1) if m else None


def running_apps():
    """[{name, bundleId}] for foreground (Dock) apps."""
    try:
        r = subprocess.run([LSAPPINFO, "list"], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return []
    apps = []
    for block in re.split(r"\n\s*\d+\) ", "\n" + r.stdout):
        name = re.match(r'"([^"]*)"', block)
        bid = re.search(r'bundleID="([^"]+)"', block)
        if name and bid and 'type="Foreground"' in block:
            apps.append({"name": name.group(1).lstrip("‎"), "bundleId": bid.group(1)})
    apps.sort(key=lambda a: a["name"].lower())
    return apps


_installed_cache = {"at": 0.0, "apps": []}


def installed_apps(max_age=120):
    if time.time() - _installed_cache["at"] < max_age:
        return _installed_cache["apps"]
    roots = ["/Applications", "/Applications/Utilities", "/System/Applications",
             "/System/Applications/Utilities", os.path.expanduser("~/Applications"),
             "/System/Library/CoreServices/Finder.app/.."]
    seen, apps = set(), []
    for root in roots:
        for app in glob.glob(os.path.join(root, "*.app")):
            try:
                with open(os.path.join(app, "Contents", "Info.plist"), "rb") as f:
                    info = plistlib.load(f)
            except Exception:  # unreadable / malformed plist: skip
                continue
            bid = info.get("CFBundleIdentifier")
            if not isinstance(bid, str) or bid in seen:
                continue
            seen.add(bid)
            name = info.get("CFBundleDisplayName") or info.get("CFBundleName") or os.path.basename(app)[:-4]
            apps.append({"name": str(name), "bundleId": bid})
    apps.sort(key=lambda a: a["name"].lower())
    _installed_cache.update(at=time.time(), apps=apps)
    return apps


class AutomationDenied(RuntimeError):
    pass


def browser_url(bundle_id, timeout=2.0):
    """Active tab URL of a supported browser, or None.

    bundle_id must be one of schema.BROWSERS (a fixed allow-list), so the
    script text is never built from untrusted input."""
    kind = BROWSERS.get(bundle_id)
    if kind is None:
        return None
    tab = "active tab" if kind == "chromium" else "current tab"
    script = (f'tell application id "{bundle_id}"\n'
              f'  if (count of windows) is 0 then return ""\n'
              f'  return URL of {tab} of front window\n'
              'end tell')
    try:
        r = subprocess.run([OSASCRIPT, "-e", script], capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        if "-1743" in r.stderr:  # errAEEventNotPermitted
            raise AutomationDenied(bundle_id)
        return None
    url = r.stdout.strip()
    return url or None
