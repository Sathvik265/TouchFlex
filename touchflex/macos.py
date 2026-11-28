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
    # `lsappinfo info ... front` (literal "front") prints nothing: the ASN of
    # the front app has to be looked up first with `lsappinfo front`.
    try:
        asn = subprocess.run([LSAPPINFO, "front"], capture_output=True, text=True, timeout=2).stdout.strip()
        if not asn.startswith("ASN:"):
            return None
        r = subprocess.run([LSAPPINFO, "info", "-only", "bundleid", asn],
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


_all_cache = {"at": 0.0, "apps": []}
_SKIP_PREFIXES = ("/System/Library/PrivateFrameworks", "/System/Library/Frameworks", "/Library/Developer",
                  "/System/Library/Input Methods", "/System/Library/Image Capture", "/usr/")


def all_apps(max_age=300):
    """Every app on this Mac that can be frontmost: Spotlight's application
    bundles (any folder, not only /Applications), minus helpers nested inside
    other bundles and background-only agents. [{name, bundleId, path}]"""
    if time.time() - _all_cache["at"] < max_age and _all_cache["apps"]:
        return _all_cache["apps"]
    paths = []
    try:
        r = subprocess.run(["/usr/bin/mdfind", "kMDItemContentType == 'com.apple.application-bundle'"],
                           capture_output=True, text=True, timeout=20)
        paths = r.stdout.splitlines()
    except (OSError, subprocess.TimeoutExpired):
        pass
    if not paths:  # Spotlight disabled: fall back to the usual folders
        paths = [a["path"] for a in _scan_dirs()]
    seen, apps = {}, []
    for path in paths:
        if path.count(".app/") or path.startswith(_SKIP_PREFIXES) or "/.Trash" in path:
            continue
        info = _plist(path)
        if not info:
            continue
        bid = info.get("CFBundleIdentifier")
        if not isinstance(bid, str) or info.get("LSBackgroundOnly") in (True, "1", 1):
            continue
        if bid in seen:  # prefer /Applications copies over others
            if not path.startswith("/Applications"):
                continue
            apps = [a for a in apps if a["bundleId"] != bid]
        name = info.get("CFBundleDisplayName") or info.get("CFBundleName") or os.path.basename(path)[:-4]
        entry = {"name": str(name), "bundleId": bid, "path": path,
                 "menuBarOnly": info.get("LSUIElement") in (True, "1", 1)}
        seen[bid] = entry
        apps.append(entry)
    apps.sort(key=lambda a: a["name"].lower())
    _all_cache.update(at=time.time(), apps=apps)
    return apps


def _plist(app_path):
    try:
        with open(os.path.join(app_path, "Contents", "Info.plist"), "rb") as f:
            info = plistlib.load(f)
        return info if isinstance(info, dict) else None
    except Exception:  # unreadable/malformed plist
        return None


def _scan_dirs():
    out = []
    for root in ("/Applications", "/Applications/Utilities", "/System/Applications",
                 "/System/Applications/Utilities", os.path.expanduser("~/Applications")):
        out += [{"path": p} for p in glob.glob(os.path.join(root, "*.app"))]
    return out


def app_path_for(bundle_id):
    for a in all_apps():
        if a["bundleId"] == bundle_id:
            return a["path"]
    return None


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


class TabsError(RuntimeError):
    pass


def browser_tabs(bundle_id, timeout=6.0):
    """Tabs of the browser's front window: (active_index (1-based), [(url, title)]).

    Fetches every URL and every title as two lists (one Apple Event each)
    instead of two events per tab, so it stays fast with many tabs. Returns
    None when the browser has no window; raises TabsError (with the reason)
    when the browser could not be asked, so failures are visible."""
    kind = BROWSERS.get(bundle_id)
    if kind is None:
        return None
    active = "active tab index of w" if kind == "chromium" else "index of current tab of w"
    title = "title" if kind == "chromium" else "name"
    script = (f'tell application id "{bundle_id}"\n'
              '  if (count of windows) is 0 then return ""\n'
              '  set w to front window\n'
              f'  set a to ({active}) as text\n'
              '  set us to URL of tabs of w\n'
              f'  set ts to {title} of tabs of w\n'
              'end tell\n'
              'set AppleScript\'s text item delimiters to (ASCII character 30)\n'
              'set uj to us as text\nset tj to ts as text\n'
              'set AppleScript\'s text item delimiters to ""\n'
              'return a & (ASCII character 29) & uj & (ASCII character 29) & tj')
    try:
        r = subprocess.run([OSASCRIPT, "-e", script], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise TabsError(f"{bundle_id} did not answer within {timeout:.0f} s")
    except OSError as e:
        raise TabsError(str(e))
    if r.returncode != 0:
        if "-1743" in r.stderr:
            raise AutomationDenied(bundle_id)
        raise TabsError(r.stderr.strip()[-200:] or f"osascript exit {r.returncode}")
    return parse_tabs(r.stdout)


def parse_tabs(text):
    """Parse browser_tabs output: active \x1d urls(\x1e) \x1d titles(\x1e).
    Also accepts the older line format (active, then url<TAB>title lines)."""
    text = text.rstrip("\n")
    if "\x1d" in text:
        parts = text.split("\x1d")
        if len(parts) != 3 or not parts[0].strip().isdigit():
            return None
        urls = parts[1].split("\x1e") if parts[1] else []
        titles = parts[2].split("\x1e") if parts[2] else []
        titles += [""] * (len(urls) - len(titles))
        clean = lambda v: "" if v.strip() == "missing value" else v.strip()
        return int(parts[0].strip()), [(clean(u), clean(t)) for u, t in zip(urls, titles)]
    lines = text.split("\n")
    if not lines or not lines[0].strip().isdigit():
        return None
    tabs = []
    for line in lines[1:]:
        url, _, title = line.partition("\t")
        tabs.append((url.strip(), title.strip()))
    return int(lines[0].strip()), tabs


_JXA_WINDOW = """
ObjC.import('AppKit'); ObjC.import('CoreGraphics');
function run(argv) {
  var apps = $.NSRunningApplication.runningApplicationsWithBundleIdentifier(argv[0]);
  if (apps.count === 0) return "";
  var pid = apps.objectAtIndex(0).processIdentifier;
  var list = ObjC.deepUnwrap(ObjC.castRefToObject($.CGWindowListCopyWindowInfo(1 | 16, 0)));
  for (var i = 0; i < list.length; i++) {
    var w = list[i];
    if (w.kCGWindowOwnerPID === pid && w.kCGWindowLayer === 0 && w.kCGWindowBounds.Height > 200) return String(w.kCGWindowNumber);
  }
  return "";
}
"""
_JXA_SCREEN = """
ObjC.import('CoreGraphics');
function run(argv) { return argv[0] === "request" ? String($.CGRequestScreenCaptureAccess()) : String($.CGPreflightScreenCaptureAccess()); }
"""


def screen_capture_allowed(request=False):
    """CGPreflightScreenCaptureAccess for this process tree (request=True
    shows the macOS Screen Recording prompt)."""
    try:
        r = subprocess.run([OSASCRIPT, "-l", "JavaScript", "-e", _JXA_SCREEN, "request" if request else "check"],
                           capture_output=True, text=True, timeout=30)
        return r.stdout.strip() == "true"
    except (OSError, subprocess.TimeoutExpired):
        return False


def capture_front_window(bundle_id, out_path):
    """Screenshot of the app's front window (no shadow) -> PNG. Needs Screen
    Recording permission; returns False if it could not capture."""
    try:
        r = subprocess.run([OSASCRIPT, "-l", "JavaScript", "-e", _JXA_WINDOW, bundle_id],
                           capture_output=True, text=True, timeout=5)
        wid = r.stdout.strip()
        if not wid.isdigit():
            return False
        r = subprocess.run(["/usr/sbin/screencapture", "-x", "-o", "-t", "png", "-l", wid, out_path],
                           capture_output=True, timeout=10)
        return r.returncode == 0 and os.path.exists(out_path) and os.path.getsize(out_path) > 0
    except (OSError, subprocess.TimeoutExpired):
        return False
