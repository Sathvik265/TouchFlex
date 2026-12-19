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
Previews: thumbnails of a tab, cached per URL, taken once a tab has been in
  front for ~1.5 s. Tabs you have not looked at since fall back to their icon.
  Two sources:
    * the TouchFlex Tab Previews browser extension (touchflex/browser_ext/):
      the browser snapshots its own page, as Safari's own Touch Bar does, and
      posts it to /api/tab-thumb. No Screen Recording permission;
    * optionally (param "capture"), a screenshot of the browser window, which
      needs the Screen Recording permission.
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
ICON_PT = 16            # favicon size inside MTMR's 24 pt image box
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
    out = os.path.join(icons.cache_dir("favicons"), "p24-" + _h(bundle_id + "|" + host) + ".png")
    if os.path.exists(out) and time.time() - os.path.getmtime(out) < 24 * 3600:
        return out
    src = sources.setdefault(bundle_id, FaviconSource(bundle_id))
    raw = src.png_for(url) if url.startswith("http") else None
    if raw:
        try:
            data = icons.png_from_bytes(raw, ICON_PT * 2)
            with open(out + ".src.png", "wb") as f:
                f.write(data)
            icons.pad_file(out + ".src.png", out, ICON_PT, radius=3)
            os.remove(out + ".src.png")
            return out
        except icons.IconError:
            pass
    letter = os.path.join(icons.cache_dir("favicons"), "L24-" + _h(host) + ".png")
    color = LETTER_COLORS[int(_h(host), 16) % len(LETTER_COLORS)]
    if not os.path.exists(letter):
        icons.letter_icons([(host[:1] if host != "?" else "•", ICON_PT, color, letter + ".src.png")])
        if os.path.exists(letter + ".src.png"):
            icons.pad_file(letter + ".src.png", letter, ICON_PT)
            os.remove(letter + ".src.png")
    return letter if os.path.exists(letter) else None


# ------------------------------------------------------------- previews

def preview_cache(url):
    return os.path.join(icons.cache_dir("tabpreviews"), _h(url) + ".png")


PREVIEW_FRESH_S = 120     # re-snapshot a page you come back to after this long


def preview_fresh(url):
    p = preview_cache(url)
    try:
        return time.time() - os.path.getmtime(p) < PREVIEW_FRESH_S
    except OSError:
        return False


def store_preview(url, screenshot_path):
    """Scale a window screenshot to a Touch Bar thumbnail and cache it."""
    with open(screenshot_path, "rb") as f:
        return store_preview_bytes(url, f.read())


def store_preview_bytes(url, raw):
    """Scale an image (PNG/JPEG bytes) to a Touch Bar thumbnail and cache it."""
    # MTMR fits images into 24x24 pt, so a thumbnail is at most 24 pt wide
    data = icons.png_from_bytes(raw, PREVIEW_PT * 2)
    out = preview_cache(url)
    tmp = f"{out}.{threading.get_ident()}"  # the server and the watcher may both store one
    try:
        with open(tmp + ".src.png", "wb") as f:
            f.write(data)
        icons.pad_file(tmp + ".src.png", tmp + ".png", 24, radius=2)
        os.replace(tmp + ".png", out)
    finally:
        for leftover in (tmp + ".src.png", tmp + ".png"):
            if os.path.exists(leftover):
                os.remove(leftover)
    return out


# ------------------------------------------------------------- slots

def _ringed(src):
    """src with the active-tab ring, cached next to the other icon caches (one
    file per source image, redrawn only when the source changes)."""
    out = os.path.join(icons.cache_dir("tabrings"), _h(src) + ".png")
    try:
        if os.path.getmtime(out) >= os.path.getmtime(src):
            return out
    except OSError:
        pass
    tmp = f"{out}.{threading.get_ident()}.png"
    if icons.ring(src, tmp):
        os.replace(tmp, out)
        return out
    return src


def _install(src, dst, active):
    """Copy (or ring-highlight) src to the slot file if it changed.
    Nothing is written next to dst unless it changes: TouchFlex's MTMR re-runs
    the slot buttons whenever their folder changes (see cards.watch_lines)."""
    if not src:
        if os.path.exists(dst):
            os.remove(dst)
            return True
        return False
    if active:
        src = _ringed(src)
    with open(src, "rb") as f:
        new = f.read()
    try:
        with open(dst, "rb") as f:
            if f.read() == new:
                return False
    except FileNotFoundError:
        pass
    tmp = dst + ".new.png"
    with open(tmp, "wb") as f:
        f.write(new)
    os.replace(tmp, dst)  # atomic: MTMR never reads half a PNG
    return True


def slots_file(bundle_id):
    return os.path.join(tabs_dir(bundle_id), "slots.txt")


def write_slots_text(bundle_id, active, tabs, max_slots):
    """count, active index, then one title per slot - read by the slot buttons
    so they do not have to ask the browser themselves every second."""
    lines = [str(len(tabs)), str(active)]
    for n in range(max_slots):
        t = tabs[n][1] if n < len(tabs) else ""
        lines.append(" ".join(t.split()))  # no newlines inside a title
    text = "\n".join(lines) + "\n"
    path = slots_file(bundle_id)
    try:
        with open(path, encoding="utf-8") as f:
            if f.read() == text:
                return False
    except OSError:
        pass
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(path + ".tmp", path)
    return True


def update_slots(bundle_id, active, tabs, kinds, max_slots, sources):
    """Write icon-N / preview-N files for the first max_slots tabs.
    kinds: set of 'icon'/'preview'. Returns number of files changed."""
    changed = int(write_slots_text(bundle_id, active, tabs, max_slots))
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

TRANSPARENT_PNG = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")


def slot_script(bundle_id, n, show_title, chars, hide_while_typing=False):
    """AppleScript for slot n: returns {title, image key}; "" hides the slot.

    While the TouchFlex agent runs (heartbeat newer than 15 s) the slot reads the
    tab count and its title from slots.txt and shows its icon file ("img");
    the agent is the only thing asking the browser, once a second.
    If the agent is not running the icon files would be stale, so the slot asks
    the browser for its title and shows it as text with a blank image ("off").
    hide_while_typing: the slot also hides while the agent says you are typing
    (text suggestions take its place; see text.py)."""
    from .cards import alive_file, watch_lines, ALIVE_SECONDS
    from .text import typing_file
    watch = watch_lines(slots_file(bundle_id), *((typing_file(),) if hide_while_typing else ()))
    typing = (f'  try\n    if (read (POSIX file "{typing_file()}") as «class utf8») starts with "1" then return ""\n'
              '  end try\n') if hide_while_typing else ""
    kind = BROWSERS[bundle_id]
    name = "title" if kind == "chromium" else "name"
    short = max(4, min(chars, 10))
    shown = (f'  if (length of t) > {chars} then set t to (text 1 thru {chars} of t) & "…"\n'
             '  if t is "" then set t to " "\n') if show_title else '  set t to " "\n'
    return (
        watch +
        'set ok to false\n'
        'try\n'
        f'  set ok to ((current date) - (modification date of (info for (POSIX file "{alive_file()}")))) < {ALIVE_SECONDS}\n'
        'end try\n'
        'if ok then\n'
        + typing +
        '  set s to ""\n'
        f'  try\n    set s to read (POSIX file "{slots_file(bundle_id)}") as «class utf8»\n  end try\n'
        '  if s is not "" then\n'
        '    set ls to paragraphs of s\n'
        f'    if (count of ls) < {n + 2} then return ""\n'
        f'    if ((item 1 of ls) as integer) < {n} then return ""\n'
        f'    set t to item {n + 2} of ls\n'
        + shown.replace("\n  ", "\n    ").replace("  if", "    if", 1).replace("  set t to \" \"", "    set t to \" \"") +
        '    return {t, "img"}\n'
        '  end if\n'
        'end if\n'
        f'if application id "{bundle_id}" is not running then return ""\n'
        f'tell application id "{bundle_id}"\n'
        '  if (count of windows) is 0 then return ""\n'
        '  set w to front window\n'
        f'  if (count of tabs of w) < {n} then return ""\n'
        '  set t to ""\n'
        f'  try\n    set t to {name} of tab {n} of w\n  end try\n'
        'end tell\n'
        f'if (length of t) > {short} then set t to (text 1 thru {short} of t) & "…"\n'
        'if t is "" then set t to "tab"\n'
        'return {t, "off"}')


def tap_script(bundle_id, n):
    if BROWSERS[bundle_id] == "chromium":
        return f'tell application id "{bundle_id}" to set active tab index of front window to {n}'
    return f'tell application id "{bundle_id}" to set current tab of front window to tab {n} of front window'


def slot_items(bundle_id, kind, params, width, color, align):
    """MTMR items for a tabIcons/tabPreviews widget in one browser."""
    file_kind = "icon" if kind == "tabIcons" else "preview"
    swap = bool(params.get("swapWhileTyping"))
    every = float(params.get("refreshInterval", 1))  # 0.5 s doubles MTMR's CPU for ~0.5 s faster swaps
    show_title = params.get("showTitles", kind == "tabPreviews")
    chars = int(params.get("titleChars", 14))
    items = []
    for n in range(1, int(params.get("maxTabs", 8)) + 1):
        path = slot_path(bundle_id, file_kind, n)
        item = {
            "type": "appleScriptTitledButton",
            "source": {"inline": slot_script(bundle_id, n, show_title, chars, swap)},
            "refreshInterval": every,
            "image": {"filePath": path},
            "alternativeImages": {"img": {"filePath": path}, "off": {"base64": TRANSPARENT_PNG}},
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
