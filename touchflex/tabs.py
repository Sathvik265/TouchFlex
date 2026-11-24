"""Browser tab widgets: tab icons (favicons) and tab previews (thumbnails).

How it reaches the Touch Bar without rewriting items.json:
  Each tab slot is an MTMR appleScriptTitledButton. Its script asks the
  browser for tab N's title every second and returns {title, "img"}; MTMR
  then loads alternativeImages["img"], a *filePath* source, which MTMR
  re-reads from disk on every refresh (Source.data -> String.fileData). The
  TouchFlex agent keeps those per-slot PNGs current:
      ~/.touchflex/tabs/<bundle id>/icon-<N>.png     favicon (+ ring if active)
      ~/.touchflex/tabs/<bundle id>/preview-<N>.png  thumbnail (+ ring if active)
  An empty title makes MTMR collapse the button to width 0, so slots past the
  last tab disappear.

Favicons: read locally from the browser's own favicon cache (Chromium
  "Favicons" SQLite DB: Brave, Chrome, Edge, Vivaldi, Chromium). Safari keeps
  its cache in a protected container, so Safari tabs get a letter tile.
  No network requests.
Previews: a screenshot of the front browser window, taken when a tab has been
  active for ~1.5 s, scaled down and cached per URL. Previews of tabs you have
  not looked at since TouchFlex started fall back to a large favicon. Needs
  the Screen Recording permission (opt-in per widget).
"""
import hashlib
import os
import shutil
import sqlite3
import tempfile
import threading
import time
from urllib.parse import urlsplit

from . import icons
from .paths import home_dir
from .schema import BROWSERS

FAVICON_DBS = {
    "com.brave.Browser": "BraveSoftware/Brave-Browser",
    "com.google.Chrome": "Google/Chrome",
    "com.google.Chrome.beta": "Google/Chrome Beta",
    "com.microsoft.edgemac": "Microsoft Edge",
    "com.vivaldi.Vivaldi": "Vivaldi",
    "org.chromium.Chromium": "Chromium",
}
ICON_PT = 18
PREVIEW_PT = 24          # thumbnail height in points (Touch Bar is 30 pt)
LETTER_COLORS = ["#c4302b", "#1565c0", "#2e7d32", "#6a1b9a", "#c25e00", "#00695c", "#4527a0", "#ad1457"]
_lock = threading.Lock()


def tabs_dir(bundle_id=None):
    d = os.path.join(home_dir(), "tabs")
    if bundle_id:
        d = os.path.join(d, "".join(c for c in bundle_id if c.isalnum() or c in ".-_"))
    os.makedirs(d, mode=0o700, exist_ok=True)
    return d


def slot_path(bundle_id, kind, n):
    """kind: 'icon' | 'preview'; n is 1-based."""
    return os.path.join(tabs_dir(bundle_id), f"{kind}-{n}.png")


def host_of(url):
    try:
        h = urlsplit(url).hostname or ""
    except ValueError:
        h = ""
    return h[4:] if h.startswith("www.") else h


def _h(text):
    return hashlib.sha256(text.encode()).hexdigest()[:24]


# ------------------------------------------------------------- favicons

class FaviconSource:
    """Reads favicons from a Chromium profile's Favicons DB (copied first:
    the browser keeps it locked)."""

    def __init__(self, bundle_id):
        rel = FAVICON_DBS.get(bundle_id)
        self.db = os.path.expanduser(f"~/Library/Application Support/{rel}/Default/Favicons") if rel else None
        self.copy_at = 0.0
        self.copy = None

    def _conn(self):
        if not self.db or not os.path.exists(self.db):
            return None
        if self.copy is None or time.time() - self.copy_at > 60:
            tmp = os.path.join(tempfile.gettempdir(), f"touchflex-fav-{os.getuid()}-{_h(self.db)}.db")
            try:
                shutil.copy2(self.db, tmp)
                os.chmod(tmp, 0o600)
            except OSError:
                return None
            self.copy, self.copy_at = tmp, time.time()
        try:
            return sqlite3.connect(f"file:{self.copy}?mode=ro", uri=True)
        except sqlite3.Error:
            return None

    def png_for(self, url):
        conn = self._conn()
        if conn is None:
            return None
        try:
            row = conn.execute(
                "SELECT b.image_data FROM icon_mapping m JOIN favicon_bitmaps b ON b.icon_id = m.icon_id "
                "WHERE m.page_url = ? ORDER BY b.width DESC LIMIT 1", (url,)).fetchone()
            if row is None:  # same site, other page
                host = host_of(url)
                if host:
                    row = conn.execute(
                        "SELECT b.image_data FROM icon_mapping m JOIN favicon_bitmaps b ON b.icon_id = m.icon_id "
                        "WHERE m.page_url LIKE ? OR m.page_url LIKE ? ORDER BY b.width DESC LIMIT 1",
                        (f"https://{host}/%", f"https://www.{host}/%")).fetchone()
            return bytes(row[0]) if row and row[0] else None
        except sqlite3.Error:
            return None
        finally:
            conn.close()


def favicon_file(bundle_id, url, sources):
    """Cached PNG (ICON_PT, 2x) for the URL's favicon, or a letter tile."""
    host = host_of(url) or "?"
    out = os.path.join(icons.cache_dir("favicons"), _h(bundle_id + "|" + host) + ".png")
    if os.path.exists(out) and time.time() - os.path.getmtime(out) < 24 * 3600:
        return out
    src = sources.setdefault(bundle_id, FaviconSource(bundle_id))
    raw = src.png_for(url) if url.startswith("http") else None
    if raw:
        try:
            data = icons.png_from_bytes(raw, ICON_PT)
            with open(out + ".tmp", "wb") as f:
                f.write(data)
            os.replace(out + ".tmp", out)
            return out
        except icons.IconError:
            pass
    letter = os.path.join(icons.cache_dir("favicons"), "L-" + _h(host) + ".png")
    color = LETTER_COLORS[int(_h(host), 16) % len(LETTER_COLORS)]
    icons.letter_icons([(host[:1] if host != "?" else "•", ICON_PT, color, letter)])
    return letter if os.path.exists(letter) else None


# ------------------------------------------------------------- previews

def preview_cache(url):
    return os.path.join(icons.cache_dir("tabpreviews"), _h(url) + ".png")


def store_preview(url, screenshot_path):
    """Scale a window screenshot to a Touch Bar thumbnail and cache it."""
    with open(screenshot_path, "rb") as f:
        raw = f.read()
    data = icons.png_from_bytes(raw, PREVIEW_PT)
    out = preview_cache(url)
    with open(out + ".tmp", "wb") as f:
        f.write(data)
    os.replace(out + ".tmp", out)
    return out


# ------------------------------------------------------------- slots

def _install(src, dst, active):
    """Copy (or ring-highlight) src to the slot file if it changed."""
    tmp = dst + ".new.png"
    if src and active:
        if not icons.ring(src, tmp):
            shutil.copyfile(src, tmp)
    elif src:
        shutil.copyfile(src, tmp)
    else:
        if os.path.exists(dst):
            os.remove(dst)
            return True
        return False
    with open(tmp, "rb") as f:
        new = f.read()
    try:
        with open(dst, "rb") as f:
            if f.read() == new:
                os.remove(tmp)
                return False
    except FileNotFoundError:
        pass
    os.replace(tmp, dst)  # atomic: MTMR never reads half a PNG
    return True


def update_slots(bundle_id, active, tabs, kinds, max_slots, sources):
    """Write icon-N / preview-N files for the first max_slots tabs.
    kinds: set of 'icon'/'preview'. Returns number of files changed."""
    changed = 0
    with _lock:
        for n in range(1, max_slots + 1):
            url = tabs[n - 1][0] if n <= len(tabs) else None
            is_active = n == active
            if "icon" in kinds:
                src = favicon_file(bundle_id, url, sources) if url is not None else None
                changed += _install(src, slot_path(bundle_id, "icon", n), is_active)
            if "preview" in kinds:
                src = None
                if url is not None:
                    p = preview_cache(url)
                    src = p if os.path.exists(p) else favicon_file(bundle_id, url, sources)
                changed += _install(src, slot_path(bundle_id, "preview", n), is_active)
    return changed


# ------------------------------------------------------------- compiler side

def slot_script(bundle_id, n, show_title, chars):
    """AppleScript for slot n: returns {title, "img"}; "" hides the slot."""
    kind = BROWSERS[bundle_id]
    active = "active tab index of w" if kind == "chromium" else "index of current tab of w"
    name = "title" if kind == "chromium" else "name"
    lines = [
        f'if application id "{bundle_id}" is not running then return ""',
        f'tell application id "{bundle_id}"',
        '  if (count of windows) is 0 then return ""',
        '  set w to front window',
        f'  if (count of tabs of w) < {n} then return ""',
    ]
    if show_title:
        lines += [
            '  set t to ""',
            f'  try\n    set t to {name} of tab {n} of w\n  end try',
            f'  if (length of t) > {chars} then set t to (text 1 thru {chars} of t) & "…"',
            '  if t is "" then set t to " "',
        ]
    else:
        lines.append('  set t to " "')
    lines += ['  return {t, "img"}', 'end tell']
    return "\n".join(lines)


def tap_script(bundle_id, n):
    if BROWSERS[bundle_id] == "chromium":
        return f'tell application id "{bundle_id}" to set active tab index of front window to {n}'
    return f'tell application id "{bundle_id}" to set current tab of front window to tab {n} of front window'


def slot_items(bundle_id, kind, params, width, color, align):
    """MTMR items for a tabIcons/tabPreviews widget in one browser."""
    file_kind = "icon" if kind == "tabIcons" else "preview"
    show_title = params.get("showTitles", kind == "tabPreviews")
    chars = int(params.get("titleChars", 14))
    items = []
    for n in range(1, int(params.get("maxTabs", 8)) + 1):
        path = slot_path(bundle_id, file_kind, n)
        item = {
            "type": "appleScriptTitledButton",
            "source": {"inline": slot_script(bundle_id, n, show_title, chars)},
            "refreshInterval": float(params.get("refreshInterval", 1)),
            "image": {"filePath": path},
            "alternativeImages": {"img": {"filePath": path}},
            "align": align,
            "actions": [{"trigger": "singleTap", "action": "appleScript",
                         "actionAppleScript": {"inline": tap_script(bundle_id, n)}}],
        }
        if width:
            item["width"] = width
        if color:
            item["background"] = color
        items.append(item)
    return items
