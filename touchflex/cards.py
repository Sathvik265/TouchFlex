"""Rich Touch Bar widgets drawn by TouchFlex: a now-playing card (Spotify,
Apple Music, YouTube in a browser), stateful player buttons (play/pause and
like icons that follow the player) and a Claude usage card.

Same delivery trick as the tab widgets (see tabs.py): each widget is an MTMR
appleScriptTitledButton whose image is a file the TouchFlex agent rewrites;
MTMR re-reads it on every refresh, so nothing reloads or flickers.
  * cards:   ~/.touchflex/cards/<kind>-<source>-<width>.png  (+ .state: "show"/"hide")
  * buttons: their AppleScript asks the player for its state itself and picks
             one of two pre-rendered images (alternativeImages), so they work
             even without the agent.

Player controls use the players' AppleScript dictionaries (Spotify, Music)
or JavaScript in the browser tab (YouTube), not synthetic key presses, so they
need only the Automation permission.

Data sources
  Spotify   AppleScript: player state, current track name/artist/album/
            duration(ms)/artwork url, player position. Artwork is downloaded
            from Spotify's image CDN (i.scdn.co only). Spotify's dictionary has
            no "liked" property, so the heart is a plain button (option+shift+B,
            Spotify's own shortcut).
  Music     AppleScript: same fields, `favorited`, artwork `raw data` (local).
  YouTube   JavaScript in the browser's active tab (needs the browser's
            "Allow JavaScript from Apple Events" option): video time, title,
            channel, like state. Thumbnail from i.ytimg.com.
  Claude    Claude Code's status line JSON (documented): rate_limits.five_hour /
            seven_day .used_percentage / .resets_at, saved by
            touchflex/claude_statusline.py to ~/.touchflex/claude-usage.json.
            These are account-wide limits (the Claude app and Claude Code share
            them); they refresh whenever Claude Code updates its status line.
"""
import hashlib
import json
import os
import re
import subprocess
import time
import urllib.request
from urllib.parse import urlsplit

from . import icons
from .paths import home_dir
from .schema import BROWSERS

OSASCRIPT = "/usr/bin/osascript"
SOURCES = ("spotify", "music", "youtube")
APP_IDS = {"spotify": "com.spotify.client", "music": "com.apple.Music"}
ACCENT = {"spotify": "#1ed760", "music": "#fa2d48", "youtube": "#ff0033"}
ART_HOSTS = {"i.scdn.co", "i.ytimg.com", "mosaic.scdn.co"}
ZWSP = "character id 8203"  # zero-width title: MTMR hides buttons whose title is ""
CARD_WIDTHS = {"nowPlaying": 330, "claudeUsage": 320}


def cards_dir():
    d = os.path.join(home_dir(), "cards")
    os.makedirs(d, mode=0o700, exist_ok=True)
    return d


def card_base(kind, source, width, style=""):
    name = f"{kind}-{source}-{int(width)}{('-' + style) if style else ''}"
    return os.path.join(cards_dir(), name)


def usage_file():
    return os.path.join(home_dir(), "claude-usage.json")


def statusline_seen_file():
    return os.path.join(home_dir(), "claude-statusline-seen.json")


CLAUDE_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "claude_statusline.py")


def claude_settings_path():
    return os.environ.get("TOUCHFLEX_CLAUDE_SETTINGS") or os.path.expanduser("~/.claude/settings.json")


def read_claude_settings():
    try:
        with open(claude_settings_path(), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except FileNotFoundError:
        return {}


def claude_connected():
    """Is TouchFlex's status line script in Claude Code's settings?"""
    try:
        sl = read_claude_settings().get("statusLine")
    except (OSError, ValueError):
        return False
    return isinstance(sl, dict) and CLAUDE_SCRIPT in str(sl.get("command", ""))


def read_statusline_seen():
    """-> {"ran_at": epoch, "rate_limits": bool} from the last status line run, or None."""
    try:
        with open(statusline_seen_file(), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def _osa(script, timeout=3.0):
    from .macos import run_applescript  # persistent helper inside TouchFlex.app, else osascript
    try:
        ok, out, err = run_applescript(script, timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None, "timeout"
    return (out, None) if ok else (None, err)


def _num(s):
    try:
        return float(str(s).strip().replace(",", "."))  # locales with decimal commas
    except ValueError:
        return 0.0


# ------------------------------------------------------------------ players

def spotify_script():
    return f'''if application id "{APP_IDS["spotify"]}" is not running then return ""
tell application id "{APP_IDS["spotify"]}"
  if player state is stopped then return "stopped"
  set t to current track
  return (player state as text) & (ASCII character 9) & (name of t) & (ASCII character 9) & (artist of t) & (ASCII character 9) & (album of t) & (ASCII character 9) & ((duration of t) as text) & (ASCII character 9) & ((player position) as text) & (ASCII character 9) & (artwork url of t) & (ASCII character 9) & (id of t)
end tell'''


def music_script():
    return f'''if application id "{APP_IDS["music"]}" is not running then return ""
tell application id "{APP_IDS["music"]}"
  if player state is stopped then return "stopped"
  set t to current track
  set fav to false
  try
    set fav to favorited of t
  end try
  return (player state as text) & (ASCII character 9) & (name of t) & (ASCII character 9) & (artist of t) & (ASCII character 9) & (album of t) & (ASCII character 9) & ((duration of t) as text) & (ASCII character 9) & ((player position) as text) & (ASCII character 9) & (fav as text) & (ASCII character 9) & (persistent ID of t)
end tell'''


YOUTUBE_JS = ("(()=>{const v=document.querySelector('video');if(!v||!location.hostname.endsWith('youtube.com'))return '';"
              "const q=(s)=>document.querySelector(s);"
              "const t=(q('h1.ytd-watch-metadata yt-formatted-string')||{}).textContent||document.title.replace(/ - YouTube$/,'');"
              "const ch=(q('#owner #channel-name a')||q('ytd-channel-name a')||{}).textContent||'';"
              "const lb=q('like-button-view-model button')||q('#segmented-like-button button');"
              "const id=new URLSearchParams(location.search).get('v')||location.pathname.split('/').pop();"
              "return JSON.stringify({t:t.trim(),ch:ch.trim(),id,cur:v.currentTime,dur:v.duration||0,paused:v.paused,"
              "liked:!!lb&&lb.getAttribute('aria-pressed')==='true'});})()")


PWA_RE = re.compile(r"^(com\.brave\.Browser|com\.google\.Chrome|com\.microsoft\.edgemac|com\.vivaldi\.Vivaldi|org\.chromium\.Chromium)\.app\.[A-Za-z0-9]+$")


def parent_browser(bundle_id):
    """com.brave.Browser.app.<id> (a site installed as an app) -> com.brave.Browser."""
    if bundle_id in BROWSERS:
        return bundle_id
    m = PWA_RE.match(bundle_id or "")
    return m.group(1) if m else None


def _esc(js):
    return js.replace("\\", "\\\\").replace('"', '\\"')


def youtube_tell(bundle_id, js, fallback=None):
    """AppleScript: run `js` in the first window (front to back) whose active tab
    is on youtube.com - a normal tab or YouTube installed as an app. If the
    browser refuses JavaScript (its "Allow JavaScript from Apple Events" is off),
    return `fallback` (an AppleScript expression) instead."""
    kind = BROWSERS[bundle_id]
    tab = "active tab of w" if kind == "chromium" else "current tab of w"
    title = "title of active tab of w" if kind == "chromium" else "name of current tab of w"
    run = (f'execute active tab of w javascript "{_esc(js)}"' if kind == "chromium"
           else f'do JavaScript "{_esc(js)}" in current tab of w')
    on_err = f"return {fallback}" if fallback else 'return ""'
    return (f'if application id "{bundle_id}" is not running then return ""\n'
            f'tell application id "{bundle_id}"\n'
            '  repeat with w in windows\n'
            '    set u to ""\n'
            f'    try\n      set u to URL of {tab}\n    end try\n'
            '    if u contains "youtube.com/" then\n'
            f'      try\n        return {run}\n      on error\n        {on_err}\n      end try\n'
            '    end if\n'
            '  end repeat\n'
            'end tell\n'
            'return ""').replace("{TITLE}", title)


def browser_js_script(bundle_id, js):
    """Back-compat name: run js in the YouTube window of this browser."""
    return youtube_tell(bundle_id, js)


def youtube_read_script(bundle_id):
    kind = BROWSERS[bundle_id]
    title = "(title of active tab of w)" if kind == "chromium" else "(name of current tab of w)"
    return youtube_tell(bundle_id, YOUTUBE_JS, fallback=f'"NOJS" & (ASCII character 9) & {title} & (ASCII character 9) & u')


def parse_player(source, out):
    """-> None (not running/stopped) or dict(state, title, artist, album, duration, elapsed, extra, key)."""
    if not out or out == "stopped":
        return None
    p = out.split("\t")
    if len(p) < 8:
        return None
    dur = _num(p[4])
    if source == "spotify":
        dur /= 1000.0  # Spotify reports milliseconds
    return {"state": p[0].strip(), "playing": p[0].strip() == "playing", "title": p[1], "artist": p[2], "album": p[3],
            "duration": dur, "elapsed": _num(p[5]), "extra": p[6], "key": p[7]}


def parse_youtube(out):
    if not out:
        return None
    if out.startswith("NOJS\t"):
        # JavaScript from Apple Events is off: title and thumbnail from the tab only
        _, title, url = (out.split("\t") + ["", ""])[:3]
        vid = re.search(r"[?&]v=([A-Za-z0-9_-]{6,20})", url) or re.search(r"/(?:shorts|live)/([A-Za-z0-9_-]{6,20})", url)
        t = re.sub(r"^\(\d+\)\s*", "", title).replace(" - YouTube", "").strip()
        return {"state": "unknown", "playing": True, "title": t[:200] or "YouTube", "artist": "", "album": "",
                "duration": 0.0, "elapsed": 0.0, "nojs": True,
                "extra": f"https://i.ytimg.com/vi/{vid.group(1)}/mqdefault.jpg" if vid else "",
                "key": "yt:" + (vid.group(1) if vid else t[:40]), "liked": False}
    try:
        d = json.loads(out)
    except ValueError:
        return None
    if not isinstance(d, dict) or not d.get("id"):
        return None
    return {"state": "paused" if d.get("paused") else "playing", "playing": not d.get("paused"),
            "title": str(d.get("t", ""))[:200], "artist": str(d.get("ch", ""))[:200], "album": "",
            "duration": _num(d.get("dur", 0)), "elapsed": _num(d.get("cur", 0)),
            "extra": f"https://i.ytimg.com/vi/{d['id']}/mqdefault.jpg", "key": "yt:" + str(d["id"])[:40],
            "liked": bool(d.get("liked"))}


def read_player(source, browser=None):
    if source == "spotify":
        out, _ = _osa(spotify_script())
        return parse_player("spotify", out)
    if source == "music":
        out, _ = _osa(music_script())
        return parse_player("music", out)
    browser = parent_browser(browser)
    if source == "youtube" and browser in BROWSERS:
        out, _ = _osa(youtube_read_script(browser), timeout=4)
        return parse_youtube(out)
    return None


# ------------------------------------------------------------------ artwork

def _art_path(key):
    return os.path.join(icons.cache_dir("artwork"), hashlib.sha256(key.encode()).hexdigest()[:24] + ".png")


def fetch_art_url(url, key):
    """Download https artwork from an allow-listed CDN, cache as PNG."""
    out = _art_path(key)
    if os.path.exists(out):
        return out
    try:
        u = urlsplit(url)
    except ValueError:
        return None
    if u.scheme != "https" or u.hostname not in ART_HOSTS:
        return None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "TouchFlex"})
        with urllib.request.urlopen(req, timeout=4) as r:
            raw = r.read(2_000_000)
        data = icons.png_from_bytes(raw, 26)
    except Exception:  # network / decode errors: card shows a placeholder
        return None
    with open(out + ".tmp", "wb") as f:
        f.write(data)
    os.replace(out + ".tmp", out)
    return out


def music_art(key):
    """Current Apple Music track artwork (local `raw data`), cached as PNG."""
    out = _art_path("music:" + key)
    if os.path.exists(out):
        return out
    tmp = out + ".raw"
    script = (f'tell application id "{APP_IDS["music"]}"\n'
              '  if (count of artworks of current track) is 0 then return "none"\n'
              '  set d to raw data of artwork 1 of current track\n'
              'end tell\n'
              f'set f to open for access (POSIX file "{tmp}") with write permission\n'
              'set eof f to 0\nwrite d to f\nclose access f\nreturn "ok"')
    res, _ = _osa(script, timeout=6)
    if res != "ok" or not os.path.exists(tmp):
        return None
    try:
        with open(tmp, "rb") as f:
            data = icons.png_from_bytes(f.read(), 26)
        with open(out, "wb") as f:
            f.write(data)
        return out
    except (OSError, icons.IconError):
        return None
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


# ------------------------------------------------------------------ Claude usage

def _countdown(ts):
    try:
        left = float(ts) - time.time()
    except (TypeError, ValueError):
        return ""
    if left <= 0:
        return "now"
    d, rem = divmod(int(left), 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    return f"{d}d{h}h" if d else f"{h}h{m:02d}m" if h else f"{m}m"


def read_claude_usage():
    """-> dict(rows=[...], updated=epoch, stale=bool) or None."""
    try:
        with open(usage_file(), encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    rl = d.get("rate_limits") if isinstance(d, dict) else None
    if not isinstance(rl, dict):
        return None
    rows = []
    for key, label in (("five_hour", "5h"), ("seven_day", "7d")):
        w = rl.get(key)
        if isinstance(w, dict) and isinstance(w.get("used_percentage"), (int, float)):
            rows.append({"label": label, "used": float(w["used_percentage"]), "reset": _countdown(w.get("resets_at")),
                         "resets_at": w.get("resets_at")})
    updated = d.get("updated_at", 0)
    # a window whose reset time has passed is back to 0 even if Claude Code has not run since
    for r in rows:
        if isinstance(r["resets_at"], (int, float)) and r["resets_at"] < time.time():
            r["used"], r["reset"] = 0.0, ""
    return {"rows": rows, "updated": updated, "stale": time.time() - float(updated or 0) > 6 * 3600}


# ------------------------------------------------------------------ MTMR items

# MTMR draws file/base64 images at most 24x24 pt and titles as one line of 15 pt
# white text (verified against MTMR 0.28's own code), so a "card" is built from
# MTMR buttons: a 24 pt artwork/logo image plus live text the agent writes.
NP_TINT = {"spotify": "#183d27", "music": "#46141d", "youtube": "#401313"}
ALIVE_SECONDS = 15


def alive_file():
    return os.path.join(home_dir(), "agent.alive")


def started_file():
    """Replaced whenever the agent (re)starts, so file-driven Touch Bar scripts
    notice at once that agent.alive is fresh again (see watch_lines)."""
    return os.path.join(home_dir(), "signal", "agent-started")


def watch_lines(*paths):
    """AppleScript comment lines naming the files a script reads. TouchFlex's
    built-in MTMR then runs the script when one of them changes (and every 15 s)
    instead of every refreshInterval; a plain MTMR ignores the comments.
    The files must be replaced atomically (write + rename), as _write does."""
    return "".join(f"-- touchflex-watch {p}\n" for p in (started_file(),) + paths)


def _as_lib():
    """AppleScript helpers prepended to card scripts: read a UTF-8 text file
    (or "" if missing/empty) and check that the TouchFlex agent is running
    (it touches agent.alive every second)."""
    return (f'on tfRead(p)\n  try\n    return read (POSIX file p) as «class utf8»\n  on error\n    return ""\n  end try\nend tfRead\n'
            f'on tfAlive()\n  try\n    return ((current date) - (modification date of (info for (POSIX file "{alive_file()}")))) < {ALIVE_SECONDS}\n'
            f'  on error\n    return false\n  end try\nend tfAlive\n')


def np_layout(width, show_art=True, show_time=True):
    """Split a now-playing card's width into (art, title, time) buttons."""
    art = 30 if show_art else 0
    time_w = min(220, max(130, int(width * 0.46))) if show_time else 0
    title = max(60, width - art - time_w - 2)
    return art, title, time_w


def np_files(source, width):
    base = card_base("nowPlaying", source, width)
    return {"state": base + ".state", "title": base + ".title.txt", "time": base + ".time.txt", "art": base + "-art.png"}


def np_items(source, width, align, params, color, tap_script, open_script):
    """MTMR items for one now-playing card (shown only while something plays)."""
    f = np_files(source, width)
    art_w, title_w, time_w = np_layout(width, params.get("showArtwork", True), params.get("showTime", True))
    tint = color or NP_TINT[source]
    gate = (watch_lines(f["state"], f["title"], f["time"], f["art"]) + _as_lib() + 'if not tfAlive() then return ""\n'
            f'if tfRead("{f["state"]}") does not start with "show" then return ""\n')
    items = []

    def btn(script, w, tap, image=None):
        it = {"type": "appleScriptTitledButton", "source": {"inline": script}, "refreshInterval": 1.0,
              "width": w, "align": align, "background": tint}
        if image:
            it["image"] = {"filePath": image}
            it["alternativeImages"] = {"img": {"filePath": image}}
        if tap:
            it["actions"] = [{"trigger": "singleTap", "action": "appleScript", "actionAppleScript": {"inline": tap}}]
        return it

    if art_w:
        items.append(btn(gate + f'return {{({ZWSP}), "img"}}', art_w, tap_script, f["art"]))
    items.append(btn(gate + f'set t to tfRead("{f["title"]}")\nif t is "" then return ""\nreturn t', title_w,
                     open_script or tap_script))
    if time_w:
        items.append(btn(gate + f'set t to tfRead("{f["time"]}")\nif t is "" then return ""\nreturn t', time_w, tap_script))
    return items


def usage_text_file(style, show):
    return os.path.join(cards_dir(), f"claudeUsage-{style}-{show}.txt")


def usage_item(style, show, width, align, logo_b64, color=None):
    """Claude logo (24 pt) + one line of live usage text."""
    script = (watch_lines(usage_text_file(style, show)) + _as_lib() + 'if not tfAlive() then return "TouchFlex is not running"\n'
              f'set t to tfRead("{usage_text_file(style, show)}")\n'
              'if t is "" then return "Connect Claude Code in TouchFlex"\nreturn t')
    it = {"type": "appleScriptTitledButton", "source": {"inline": script}, "refreshInterval": 2.0,
          "width": width, "align": align, "image": {"base64": logo_b64},
          "actions": [{"trigger": "singleTap", "action": "appleScript",
                       "actionAppleScript": {"inline": 'tell application id "com.anthropic.claudefordesktop" to activate'}}]}
    if color:
        it["background"] = color
    return it


def _app_tell(source, cmd):
    return f'tell application id "{APP_IDS[source]}" to {cmd}'


def control_script(source, control, browser=None):
    """AppleScript for a player control (tap action)."""
    if source in APP_IDS:
        cmds = {"playPause": "playpause", "next": "next track", "previous": "previous track",
                "back10": "set player position to ((player position) - 10)",
                "forward10": "set player position to ((player position) + 10)",
                "like": "set favorited of current track to not (favorited of current track)" if source == "music" else None}
        c = cmds.get(control)
        return _app_tell(source, c) if c else None
    browser = parent_browser(browser)
    if source == "youtube" and browser in BROWSERS:
        js = {"playPause": "(()=>{const v=document.querySelector('video');if(v){v.paused?v.play():v.pause();}return ''})()",
              "next": "(()=>{const b=document.querySelector('.ytp-next-button');if(b)b.click();return ''})()",
              "previous": "(()=>{const b=document.querySelector('.ytp-prev-button');if(b&&b.offsetParent)b.click();else history.back();return ''})()",
              "back10": "(()=>{const v=document.querySelector('video');if(v)v.currentTime=Math.max(0,v.currentTime-10);return ''})()",
              "forward10": "(()=>{const v=document.querySelector('video');if(v)v.currentTime+=10;return ''})()",
              "like": "(()=>{const b=document.querySelector('like-button-view-model button')||document.querySelector('#segmented-like-button button');if(b)b.click();return ''})()"}[control]
        return youtube_tell(browser, js)
    return None


def state_script(source, control, browser=None):
    """AppleScript returning {zero-width title, "a"|"b"} for stateful buttons."""
    if control == "playPause":
        if source in APP_IDS:
            return (f'if application id "{APP_IDS[source]}" is not running then return {{({ZWSP}), "a"}}\n'
                    f'tell application id "{APP_IDS[source]}"\n'
                    f'  if player state is playing then return {{({ZWSP}), "b"}}\n'
                    'end tell\n'
                    f'return {{({ZWSP}), "a"}}')
        js = "(()=>{const v=document.querySelector('video');return v&&!v.paused?'b':'a'})()"
    elif control == "like":
        if source == "music":
            return (f'if application id "{APP_IDS["music"]}" is not running then return {{({ZWSP}), "a"}}\n'
                    f'tell application id "{APP_IDS["music"]}"\n'
                    '  try\n    if favorited of current track then return {(' + ZWSP + '), "b"}\n  end try\n'
                    'end tell\n'
                    f'return {{({ZWSP}), "a"}}')
        js = ("(()=>{const b=document.querySelector('like-button-view-model button')||document.querySelector('#segmented-like-button button');"
              "return b&&b.getAttribute('aria-pressed')==='true'?'b':'a'})()")
    else:
        return None
    browser = parent_browser(browser)
    if source == "youtube" and browser in BROWSERS:
        return _yt_state(browser, js)
    return None


def _yt_state(browser, js):
    """Stateful YouTube button: image "b" when the page's js returns 'b', else "a"."""
    body = youtube_tell(browser, js)
    body = body.replace("return execute", "set r to execute").replace("return do JavaScript", "set r to do JavaScript")
    body = body.replace('      on error\n        return ""\n      end try', '      on error\n        set r to "a"\n      end try\n      exit repeat')
    body = body[: body.rindex('\nreturn ""')]
    return ('set r to "a"\n' + body + f'\nif r is "b" then return {{({ZWSP}), "b"}}\nreturn {{({ZWSP}), "a"}}')


# ------------------------------------------------------------------ agent side

def _write(path, text):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


_signalled = False


def touch_alive():
    global _signalled
    path = alive_file()
    try:
        fresh = _signalled and time.time() - os.path.getmtime(path) < ALIVE_SECONDS
    except OSError:
        fresh = False
    try:
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        with open(path, "a"):
            pass
        os.utime(path, None)
        if not fresh:  # (re)started: wake the file-driven scripts
            os.makedirs(os.path.dirname(started_file()), mode=0o700, exist_ok=True)
            _write(started_file(), f"{time.time()}\n")
            _signalled = True
    except OSError:
        pass


def fmt_time(s):
    s = max(0, int(s or 0))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


# Widths of 15 pt system-font glyphs as MTMR draws titles (measured with
# NSString.sizeWithAttributes on macOS 15). Used to fit text to a button.
GLYPH_W = {" ": 4.0, ":": 4.1, ".": 4.0, ",": 4.0, "'": 3.6, "·": 4.2, "—": 15.0, "-": 6.0, "…": 11.8,
           "━": 15.0, "─": 15.0, "▶": 11.8, "❚": 6.2, "↻": 12.0, "%": 12.0, "\ufe0e": 0.0}
for _d in "0123456789":
    GLYPH_W[_d] = 9.2
BAR_FULL, BAR_EMPTY, BAR_CELL = "━", "─", 15.0


def text_width(text):
    w = 0.0
    for ch in text:
        if ch in GLYPH_W:
            w += GLYPH_W[ch]
        elif ord(ch) >= 0x1F000:      # emoji
            w += 21.0
        elif ch.isupper():
            w += 9.6
        else:
            w += 7.4
    return w


def clip(text, width, pad=12):
    """Trim text so MTMR (which centres and clips titles) shows it whole."""
    room = width - pad
    if text_width(text) <= room:
        return text
    while text and text_width(text + "…") > room:
        text = text[:-1]
    return text.rstrip() + "…"


def progress_text(info, width):
    if info.get("nojs"):
        # the browser blocks JavaScript from Apple Events: say where to turn it on
        # (alternating, since the full menu path does not fit in one slot)
        return clip(("Turn on Allow JS", "View › Developer ›", "Allow JavaScript…")[int(time.time() // 2) % 3], width)
    el, du = fmt_time(info["elapsed"]), fmt_time(info["duration"])
    icon = "▶\ufe0e" if info["playing"] else "❚❚"
    fixed = text_width(f"{icon} {el}  {du}")
    cells = int((width - 14 - fixed) // BAR_CELL)
    if cells < 2:
        return clip(f"{icon} {el} / {du}", width)
    cells = min(cells, 14)
    frac = info["elapsed"] / info["duration"] if info["duration"] else 0
    done = int(round(max(0.0, min(1.0, frac)) * cells))
    return f"{icon} {el} {BAR_FULL * done}{BAR_EMPTY * (cells - done)} {du}"


def title_text(info, width):
    t = info["title"] + (f" — {info['artist']}" if info.get("artist") else "")
    return clip(t, width)


def usage_rows(usage, show):
    rows = []
    for r in (usage or {}).get("rows", []):
        pct = r["used"] if show == "used" else 100 - r["used"]
        rows.append({"label": r["label"], "pct": max(0.0, min(100.0, pct)), "used": r["used"], "reset": r["reset"]})
    return rows


def _dot(used):
    return "🔴" if used >= 90 else "🟡" if used >= 70 else "🟢"


def _bar(pct, cells=4):
    done = int(round(pct / 100 * cells))
    return BAR_FULL * done + BAR_EMPTY * (cells - done)


def waiting_text(seen):
    """Card text while connected but no usage has arrived. Only the Claude Code
    CLI runs status lines; the Claude desktop app never does."""
    if not seen:
        return "Run claude in Terminal for usage"
    return "No plan usage from Claude Code yet"


def usage_text(usage, style, show, connected=False, seen=None):
    if usage is None:
        # "" makes the Touch Bar say "Connect Claude Code in TouchFlex"
        return waiting_text(seen) if connected else ""
    rows = usage_rows(usage, show)
    if not rows:
        return "No usage data yet"
    word = "" if show == "used" else " left"
    if style == "big":
        main = rows[0]
        parts = [f"{_dot(main['used'])} {round(main['pct'])}%{word} {main['label']}"]
        parts += [f"{r['label']} {round(r['pct'])}%" for r in rows[1:]]
        if main["reset"]:
            parts.append(f"↻ {main['reset']}")
        text = "  ·  ".join(parts)
    else:
        text = "  ".join(f"{_dot(r['used'])} {r['label']} {_bar(r['pct'])} {round(r['pct'])}%" for r in rows)
    return text + ("  (old)" if usage.get("stale") else "")


class CardManager:
    """Keeps the text/artwork files behind now-playing and Claude usage cards
    current. A card whose profile is on screen is refreshed every second;
    others every 15 s (players) or 30 s (usage) - and immediately when their
    profile comes on screen, so a card never shows stale text after an app
    switch. Writes only on change."""

    HIDDEN_PLAYER_S = 15
    HIDDEN_USAGE_S = 30

    def __init__(self):
        self.sig = {}
        self.next_at = {}
        self.status = {}
        self.visible = {}

    def _put(self, path, text):
        if self.sig.get(path) != text:
            _write(path, text)
            self.sig[path] = text

    def tick(self, cards_cfg, active_profiles, frontmost, now=None):
        now = now or time.time()
        touch_alive()
        for card in cards_cfg:
            key = (card["kind"], card["source"], card["width"], card["style"])
            visible = bool(card["profiles"] & set(active_profiles))
            if visible and not self.visible.get(key):
                self.next_at[key] = 0  # just came on screen: refresh now
            self.visible[key] = visible
            if now < self.next_at.get(key, 0):
                continue
            if card["kind"] == "claudeUsage":
                self.next_at[key] = now + (5 if visible else self.HIDDEN_USAGE_S)
                style, show = card["style"].split("-")
                usage = read_claude_usage()
                connected = usage is not None or claude_connected()
                seen = None if usage else read_statusline_seen()
                self._put(usage_text_file(style, show), usage_text(usage, style, show, connected, seen))
                self.status[key] = {"connected": connected, "updated": usage and usage["updated"]}
                continue
            self.next_at[key] = now + (1 if visible else self.HIDDEN_PLAYER_S)
            f = np_files(card["source"], card["width"])
            browser = None
            if card["source"] == "youtube":
                fb = parent_browser(frontmost) if frontmost and (frontmost in card["browsers"] or parent_browser(frontmost) in card["browsers"]) else None
                if not fb:
                    continue  # only shown while that browser / YouTube app is in front; keep the last state
                browser = fb
            info = read_player(card["source"], browser)
            if not info:
                self._put(f["state"], "hide")
                self.status[key] = {"playing": False}
                continue
            p = card["params"]
            art_w, title_w, time_w = np_layout(card["width"], p.get("showArtwork", True), p.get("showTime", True))
            if art_w:
                if self.sig.get("art:" + f["art"]) != info["key"]:
                    src = music_art(info["key"]) if card["source"] == "music" else fetch_art_url(info["extra"], info["key"])
                    try:
                        if src:
                            icons.pad_file(src, f["art"] + ".tmp.png", 24, radius=4)
                            os.replace(f["art"] + ".tmp.png", f["art"])  # atomic: see watch_lines
                        elif os.path.exists(f["art"]):
                            os.remove(f["art"])
                        self.sig["art:" + f["art"]] = info["key"]
                    except icons.IconError:
                        pass
            self._put(f["title"], title_text(info, title_w))
            if time_w:
                self._put(f["time"], progress_text(info, time_w))
            self._put(f["state"], "show")
            self.status[key] = {"playing": info["playing"], "title": info["title"], "nojs": bool(info.get("nojs")),
                                "browser": browser}
