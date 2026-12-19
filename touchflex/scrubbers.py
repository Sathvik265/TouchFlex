"""The video timeline and photo slider widgets.

Both are drawn by TouchFlex's built-in MTMR (app/mtmr_scrubber.swift): a real
slider you drag, not a button. Each compiles to an appleScriptTitledButton with
an extra "touchflexScrubber" object; a plain MTMR ignores that key and shows the
button's own script instead (a "1:23 / 4:56" timer for the timeline; the photo
slider hides), so the same items.json works with either.

timeline   The read script returns "position<TAB>duration<TAB>playing" in seconds
           (or "" when nothing is open, which hides the slider); the seek script
           sets the position, with %POSITION% replaced by the seconds to go to.
             quicktime  QuickTime Player's front document (current time, duration, playing)
             tv / music Apple TV and Music (player position, duration of current track)
             spotify    Spotify (duration is in ms)
             vlc        VLC (current time, duration of current item; whole seconds)
             browser    the first finite-length <video> in the browser's front tab
                        (YouTube, Vimeo, most sites; needs the browser's "Allow
                        JavaScript from Apple Events"). Netflix breaks when its
                        video is seeked directly, so it is left out.
           "auto" picks the source from the apps the profile is bound to.
photo      Dragging sends a key press per step (arrow keys by default): Photos,
           Preview and Quick Look step through pictures with them.
"""
from .schema import BROWSERS, TIMELINE_SOURCES  # noqa: F401 (re-exported)

TAB = "(ASCII character 9)"

APP_SOURCES = {
    "quicktime": "com.apple.QuickTimePlayerX",
    "tv": "com.apple.TV",
    "music": "com.apple.Music",
    "spotify": "com.spotify.client",
    "vlc": "org.videolan.vlc",
}
SOURCE_OF_APP = {bid: src for src, bid in APP_SOURCES.items()}
SOURCE_NAMES = {"quicktime": "QuickTime Player", "tv": "TV", "music": "Music", "spotify": "Spotify", "vlc": "VLC",
                "browser": "browser video"}

# keycodes (Carbon virtual key codes): left/right and up/down arrows
JOG_KEYS = {"leftRight": [123, 124], "upDown": [126, 125]}
TIMELINE_WIDTH = 320
PHOTO_WIDTH = 220


def _app_read(source):
    bid = APP_SOURCES[source]
    if source == "quicktime":
        body = ('  if (count of documents) is 0 then return ""\n'
                '  set d to document 1\n'
                f'  return ((current time of d) as text) & {TAB} & ((duration of d) as text) & {TAB} & ((playing of d) as text)\n')
    elif source == "vlc":
        body = ('  try\n'
                '    set du to duration of current item\n'
                '  on error\n    return ""\n  end try\n'
                f'  return ((current time) as text) & {TAB} & (du as text) & {TAB} & ((playing) as text)\n')
    else:
        dur = "((duration of current track) / 1000)" if source == "spotify" else "(duration of current track)"
        body = ('  if player state is stopped then return ""\n'
                f'  return ((player position) as text) & {TAB} & ({dur} as text) & {TAB} & ((player state is playing) as text)\n')
    return (f'if application id "{bid}" is not running then return ""\n'
            f'tell application id "{bid}"\n{body}end tell')


def _app_seek(source):
    bid = APP_SOURCES[source]
    cmd = {"quicktime": "set current time of document 1 to %POSITION%",
           "vlc": "set current time to (%POSITION% as integer)"}.get(source, "set player position to %POSITION%")
    return f'tell application id "{bid}" to {cmd}'


# the first video with a finite length; Netflix's player breaks on direct seeks
_VIDEO = ("const v=/(^|\\.)netflix\\.com$/.test(location.hostname)?null:"
          "[...document.querySelectorAll('video')].find(x=>isFinite(x.duration)&&x.duration>0);")
BROWSER_READ_JS = ("(()=>{" + _VIDEO + "if(!v)return '';"
                   "return v.currentTime+String.fromCharCode(9)+v.duration+String.fromCharCode(9)+!v.paused})()")
BROWSER_SEEK_JS = "(()=>{" + _VIDEO + "if(v)v.currentTime=%POSITION%;return ''})()"


def _esc(js):
    return js.replace("\\", "\\\\").replace('"', '\\"')


def browser_tell(bundle_id, js):
    """AppleScript: run js in the active tab of the browser's front window; "" if
    the browser is not running, has no window or refuses JavaScript."""
    run = (f'execute active tab of front window javascript "{_esc(js)}"' if BROWSERS[bundle_id] == "chromium"
           else f'do JavaScript "{_esc(js)}" in current tab of front window')
    return (f'if application id "{bundle_id}" is not running then return ""\n'
            f'tell application id "{bundle_id}"\n'
            '  if (count of windows) is 0 then return ""\n'
            f'  try\n    return {run}\n  on error\n    return ""\n  end try\n'
            'end tell')


def read_script(source, browser=None):
    if source == "browser":
        return browser_tell(browser, BROWSER_READ_JS)
    return _app_read(source)


def seek_script(source, browser=None):
    if source == "browser":
        return browser_tell(browser, BROWSER_SEEK_JS)
    return _app_seek(source)


def fallback_script(read):
    """What a plain MTMR shows instead of the slider: "1:23 / 4:56"."""
    handler = "\n".join("  " + line for line in read.splitlines())
    return ("on tfRead()\n" + handler + "\nend tfRead\n"
            "on tfClock(s)\n"
            "  set s to (s as real) as integer\n"
            "  set m to s div 60\n  set x to s mod 60\n"
            '  if x < 10 then set x to "0" & x\n'
            '  return (m as text) & ":" & x\n'
            "end tfClock\n"
            "set r to tfRead()\n"
            'if r is "" then return ""\n'
            "set AppleScript's text item delimiters to (ASCII character 9)\n"
            "set p to text items of r\n"
            "set AppleScript's text item delimiters to \"\"\n"
            "if (count of p) < 2 then return \"\"\n"
            'return tfClock(item 1 of p) & " / " & tfClock(item 2 of p)')


def timeline_targets(profile, source, overrides=None):
    """[(source, browser bundle id or None, bundle id the item is limited to or None)]."""
    from .compiler import media_browsers
    if source == "browser":
        return [("browser", b, b) for b in _plain_browsers(media_browsers(profile, overrides))]
    if source != "auto":
        return [(source, None, None)]
    if profile["fallback"]:
        apps = list(APP_SOURCES.values())
    else:
        apps = [b for b in profile["matchBundleIds"] if b in SOURCE_OF_APP]
    out = [(SOURCE_OF_APP[b], None, b) for b in apps]
    out += [("browser", b, b) for b in _plain_browsers(media_browsers(profile, overrides))]
    return out


def _plain_browsers(bids):
    """Sites installed as browser apps (com.brave.Browser.app.<id>) are not
    scriptable themselves; their browser is. Keep the scriptable ones."""
    return [b for b in bids if b in BROWSERS]


def timeline_item(source, browser, width, params, color=None):
    read = read_script(source, browser)
    it = {"type": "appleScriptTitledButton", "source": {"inline": fallback_script(read)},
          "refreshInterval": 1.0, "width": width,
          "touchflexScrubber": {"mode": "timeline", "read": {"inline": read}, "seek": {"inline": seek_script(source, browser)},
                                "refreshInterval": params.get("refreshInterval", 1),
                                "showTime": params.get("showTime", True),
                                "accent": "#ffffff"}}
    if color:
        it["background"] = color
    return it


def photo_item(width, params, color=None):
    it = {"type": "appleScriptTitledButton", "source": {"inline": 'return ""'}, "refreshInterval": 3600.0,
          "width": width,
          "touchflexScrubber": {"mode": "jog", "stepWidth": params.get("stepWidth", 22),
                                "keycodes": JOG_KEYS[params.get("keys", "leftRight")],
                                "accent": "#ffd60a"}}
    if color:
        it["background"] = color
    return it
