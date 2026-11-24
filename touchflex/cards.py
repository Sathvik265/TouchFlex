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
CARD_WIDTHS = {"nowPlaying": 300, "claudeUsage": 150}


def cards_dir():
    d = os.path.join(home_dir(), "cards")
    os.makedirs(d, mode=0o700, exist_ok=True)
    return d


def card_base(kind, source, width, style=""):
    name = f"{kind}-{source}-{int(width)}{('-' + style) if style else ''}"
    return os.path.join(cards_dir(), name)


def usage_file():
    return os.path.join(home_dir(), "claude-usage.json")


def _osa(script, timeout=3.0):
    try:
        r = subprocess.run([OSASCRIPT, "-e", script], capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None, "timeout"
    return (r.stdout.rstrip("\n"), None) if r.returncode == 0 else (None, r.stderr.strip())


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
  return (player state as text) & tab & (name of t) & tab & (artist of t) & tab & (album of t) & tab & ((duration of t) as text) & tab & ((player position) as text) & tab & (artwork url of t) & tab & (id of t)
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
  return (player state as text) & tab & (name of t) & tab & (artist of t) & tab & (album of t) & tab & ((duration of t) as text) & tab & ((player position) as text) & tab & (fav as text) & tab & (persistent ID of t)
end tell'''


YOUTUBE_JS = ("(()=>{const v=document.querySelector('video');if(!v||!location.hostname.endsWith('youtube.com'))return '';"
              "const q=(s)=>document.querySelector(s);"
              "const t=(q('h1.ytd-watch-metadata yt-formatted-string')||{}).textContent||document.title.replace(/ - YouTube$/,'');"
              "const ch=(q('#owner #channel-name a')||q('ytd-channel-name a')||{}).textContent||'';"
              "const lb=q('like-button-view-model button')||q('#segmented-like-button button');"
              "const id=new URLSearchParams(location.search).get('v')||location.pathname.split('/').pop();"
              "return JSON.stringify({t:t.trim(),ch:ch.trim(),id,cur:v.currentTime,dur:v.duration||0,paused:v.paused,"
              "liked:!!lb&&lb.getAttribute('aria-pressed')==='true'});})()")


def browser_js_script(bundle_id, js):
    """AppleScript that runs `js` in the browser's active tab. bundle_id must
    be in the BROWSERS allow-list; js is a TouchFlex constant."""
    js_q = js.replace("\\", "\\\\").replace('"', '\\"')
    if BROWSERS[bundle_id] == "chromium":
        run = f'execute active tab of front window javascript "{js_q}"'
    else:
        run = f'do JavaScript "{js_q}" in current tab of front window'
    return (f'if application id "{bundle_id}" is not running then return ""\n'
            f'tell application id "{bundle_id}"\n'
            '  if (count of windows) is 0 then return ""\n'
            f'  return {run}\n'
            'end tell')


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
    if source == "youtube" and browser in BROWSERS:
        out, _ = _osa(browser_js_script(browser, YOUTUBE_JS))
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

def _card_script(state_path):
    return (f'try\n  set s to read POSIX file "{state_path}"\non error\n  return ""\nend try\n'
            'if s does not start with "show" then return ""\n'
            f'return {{({ZWSP}), "img"}}')


def card_item(kind, source, width, align, tap_script, style=""):
    base = card_base(kind, source, width, style)
    item = {"type": "appleScriptTitledButton", "source": {"inline": _card_script(base + ".state")},
            "refreshInterval": 1.0, "image": {"filePath": base + ".png"},
            "alternativeImages": {"img": {"filePath": base + ".png"}}, "width": width, "align": align}
    if tap_script:
        item["actions"] = [{"trigger": "singleTap", "action": "appleScript", "actionAppleScript": {"inline": tap_script}}]
    return item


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
    if source == "youtube" and browser in BROWSERS:
        js = {"playPause": "(()=>{const v=document.querySelector('video');if(v){v.paused?v.play():v.pause();}return ''})()",
              "next": "(()=>{const b=document.querySelector('.ytp-next-button');if(b)b.click();return ''})()",
              "previous": "(()=>{const b=document.querySelector('.ytp-prev-button');if(b&&b.offsetParent)b.click();else history.back();return ''})()",
              "back10": "(()=>{const v=document.querySelector('video');if(v)v.currentTime=Math.max(0,v.currentTime-10);return ''})()",
              "forward10": "(()=>{const v=document.querySelector('video');if(v)v.currentTime+=10;return ''})()",
              "like": "(()=>{const b=document.querySelector('like-button-view-model button')||document.querySelector('#segmented-like-button button');if(b)b.click();return ''})()"}[control]
        return browser_js_script(browser, js)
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
    if source == "youtube" and browser in BROWSERS:
        inner = browser_js_script(browser, js).replace("  return execute", "  set r to execute").replace("  return do JavaScript", "  set r to do JavaScript")
        inner = inner.replace("end tell", f'end tell\nif r is "b" then return {{({ZWSP}), "b"}}\nreturn {{({ZWSP}), "a"}}')
        return inner
    return None


# ------------------------------------------------------------------ agent side

def _write_state(base, show):
    tmp = base + ".state.tmp"
    with open(tmp, "w") as f:
        f.write("show" if show else "hide")
    os.replace(tmp, base + ".state")


def render_now_playing(card, info, art_path):
    base = card_base("nowPlaying", card["source"], card["width"])
    p = card["params"]
    job = {"op": "nowplaying", "w": card["width"], "art": art_path, "title": info["title"], "artist": info["artist"],
           "elapsed": info["elapsed"], "duration": info["duration"], "playing": info["playing"],
           "accent": ACCENT[card["source"]].lstrip("#"), "showArtwork": p.get("showArtwork", True),
           "showTime": p.get("showTime", True), "out": base + ".png"}
    res = icons.run_jobs([job])
    return res[0].startswith("ok")


def usage_rows(usage, show):
    rows = []
    for r in (usage or {}).get("rows", []):
        pct = r["used"] if show == "used" else 100 - r["used"]
        rows.append({"label": r["label"], "pct": max(0.0, min(100.0, pct)), "reset": r["reset"]})
    return rows


def render_usage(card, usage):
    style, show = card["style"].split("-")
    base = card_base("claudeUsage", "claude", card["width"], card["style"])
    job = {"op": "usage", "w": card["width"], "style": style, "showLeft": show == "left",
           "rows": usage_rows(usage, show), "stale": bool(usage and usage.get("stale")),
           "message": "connect Claude Code" if usage is None else "no data", "out": base + ".png"}
    return icons.run_jobs([job])[0].startswith("ok")


class CardManager:
    """Polls players / the usage file and redraws card images when they change.
    A card whose profile is on screen is refreshed every second; others every
    5 s (players) or 30 s (usage), so cards are current when you switch."""

    def __init__(self):
        self.sig = {}
        self.next_at = {}
        self.status = {}

    def tick(self, cards_cfg, active_profiles, frontmost, now=None):
        now = now or time.time()
        for card in cards_cfg:
            key = (card["kind"], card["source"], card["width"], card["style"])
            visible = bool(card["profiles"] & set(active_profiles))
            if now < self.next_at.get(key, 0):
                continue
            if card["kind"] == "claudeUsage":
                self.next_at[key] = now + (5 if visible else 30)
                usage = read_claude_usage()
                sig = json.dumps(usage_rows(usage, card["style"].split("-")[1]), sort_keys=True) + str(bool(usage and usage["stale"])) + str(usage is None)
                if sig != self.sig.get(key):
                    if render_usage(card, usage):
                        self.sig[key] = sig
                        _write_state(card_base("claudeUsage", "claude", card["width"], card["style"]), True)
                self.status[key] = {"connected": usage is not None, "updated": usage and usage["updated"]}
                continue
            self.next_at[key] = now + (1 if visible else 5)
            browser = frontmost if card["source"] == "youtube" and frontmost in card["browsers"] else None
            if card["source"] == "youtube" and not browser:
                continue  # keep the last picture; it is only shown while the browser is in front
            info = read_player(card["source"], browser)
            base = card_base("nowPlaying", card["source"], card["width"])
            if not info:
                if self.sig.get(key) != "hidden":
                    _write_state(base, False)
                    self.sig[key] = "hidden"
                self.status[key] = {"playing": False}
                continue
            art = None
            if card["params"].get("showArtwork", True):
                if card["source"] == "music":
                    art = music_art(info["key"])
                else:
                    art = fetch_art_url(info["extra"], info["key"])
            sig = (info["title"], info["artist"], int(info["elapsed"]), int(info["duration"]), info["playing"], art)
            if sig != self.sig.get(key):
                if render_now_playing(card, info, art):
                    self.sig[key] = sig
                    _write_state(base, True)
            self.status[key] = {"playing": info["playing"], "title": info["title"]}
