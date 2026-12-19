"""Default profiles.

Sources for every shortcut (checked 2026-11-24):
  Chrome/Brave  support.google.com/chrome/answer/157179 (Mac):
                cmd+[ / cmd+] back/forward, cmd+t, cmd+w,
                cmd+option+right/left next/previous tab, cmd+1..8, cmd+9 last.
                (Brave is Chromium and keeps Chrome's shortcuts.)
  Safari        support.apple.com/guide/safari/cpsh003: cmd+[ / cmd+],
                Shift-Cmd-] / Shift-Cmd-[ next/prev tab, cmd+1..8, cmd+9, cmd+w.
  YouTube web   support.google.com/youtube/answer/7631406: k, j/l (10 s), f, m,
                Shift+N / Shift+P.
  Netflix web   help.netflix.com/en/node/24855: space, left/right (10 s), f, m.
  VLC 3.0       VLC's AppleScript dictionary (sdef on this Mac): play, next,
                previous, mute, fullscreen, step forward/backward
                (default step = "short" jump, 10 s by default in VLC prefs).
  Spotify       Spotify AppleScript dictionary (playpause, next track,
                previous track, player position). Spotify is not installed on
                the dev Mac -> unverified locally.
  Finder        support.apple.com/102650: cmd+[ / cmd+], cmd+up, shift+cmd+n,
                cmd+1..4, cmd+delete.
  VS Code       code.visualstudio.com/shortcuts/keyboard-shortcuts-macos.pdf.
  Terminal      support.apple.com/guide/terminal/trmlshtcts: cmd+t, cmd+w,
                ctrl+tab / ctrl+shift+tab, cmd+d, cmd+k, cmd+f.
  iTerm2        iterm2.com/documentation-one-page.html: cmd+d / cmd+shift+d,
                cmd+left/right between tabs.
  Full screen   ctrl+cmd+f is the standard macOS "Enter Full Screen" item.
"""
import copy

CHROMIUM_IDS = ["com.brave.Browser", "com.google.Chrome"]


def btn(label, combo=None, icon=None, *, media=None, script=None, shell=None,
        url=None, width=None, color=None, align="center", bid=None):
    if combo:
        action = {"kind": "keyCombo", "combo": combo}
    elif media:
        action = {"kind": "media", "key": media}
    elif script:
        action = {"kind": "appleScript", "script": script}
    elif shell:
        action = {"kind": "shell", "command": shell}
    elif url:
        action = {"kind": "openUrl", "url": url}
    else:
        action = {"kind": "none"}
    b = {"type": "button", "label": label, "icon": {"kind": "sf", "value": icon} if icon else None,
         "color": color, "width": width, "align": align, "bordered": True, "action": action,
         "longAction": {"kind": "none"}}
    if bid:
        b["id"] = bid
    return b


def esc():
    return {"type": "widget", "widget": "escape", "align": "left", "label": "", "width": 64}


def volume():
    return {"type": "volume", "label": "", "align": "right", "width": 160}


def brightness():
    return {"type": "brightness", "label": "", "align": "right", "width": 140}


def media_core():
    return [
        btn("", icon="backward.fill", media="previous", width=44),
        btn("", icon="playpause.fill", media="play", width=52),
        btn("", icon="forward.fill", media="next", width=44),
    ]


def copy_url_script(bundle_id, kind):
    tab = "active tab" if kind == "chromium" else "current tab"
    return (f'tell application id "{bundle_id}" to set theURL to URL of {tab} of front window\n'
            'set the clipboard to theURL')


def browser_buttons(next_tab, prev_tab, copy_script):
    return [
        esc(),
        btn("", "cmd+[", "chevron.left", width=44),
        btn("", "cmd+]", "chevron.right", width=44),
        btn("", "cmd+r", "arrow.clockwise", width=44),
        btn("", prev_tab, "arrow.left.square", width=44),
        btn("", next_tab, "arrow.right.square", width=44),
        btn("1", "cmd+1", width=36),
        btn("2", "cmd+2", width=36),
        btn("3", "cmd+3", width=36),
        btn("last", "cmd+9", width=44),
        btn("", "cmd+t", "plus", width=44),
        btn("", "cmd+w", "xmark", width=44),
        btn("URL", None, "link", script=copy_script, width=70),
        volume(),
    ]


# ---------------------------------------------------------------- player / Claude presets
# Laid out like the reference designs: transport controls, a now-playing card
# (artwork, title, artist, time, progress), like, mute and the volume slider.
def _w(widget, align="center", width=None, color=None, **params):
    b = {"type": "widget", "widget": widget, "label": "", "align": align, "params": params}
    if width:
        b["width"] = width
    if color:
        b["color"] = color
    return b


def player_buttons(source, accent):
    return [
        esc(),
        _w("player", source=source, control="previous", width=50),
        _w("player", source=source, control="playPause", width=60, color=accent),
        _w("player", source=source, control="next", width=50),
        _w("nowPlaying", source=source, width=330, showArtwork=True, showTime=True, tap="playPause"),
        _w("player", source=source, control="like", width=56),
        btn("", icon="speaker.slash.fill", media="mute", width=44, align="right"),
        dict(volume(), width=150),
    ]


def builtin_presets():
    """TouchFlex's own presets (also offered in the Presets gallery)."""
    return {
        "spotify-player": {
            "id": "spotify", "name": "Spotify player", "matchBundleIds": ["com.spotify.client"], "matchUrlPatterns": [],
            "description": "Now-playing card with artwork and progress, play/pause, next/previous, like, volume.",
            "buttons": player_buttons("spotify", "#1db954"),
        },
        "music-player": {
            "id": "apple-music", "name": "Apple Music player", "matchBundleIds": ["com.apple.Music"], "matchUrlPatterns": [],
            "description": "Now-playing card with album art, favourite (heart) that follows the track, transport, volume.",
            "buttons": player_buttons("music", "#e0283f"),
        },
        "youtube-player": {
            "id": "youtube-web", "name": "YouTube player (in a browser)",
            "matchBundleIds": [], "matchUrlPatterns": ["youtube.com/watch", "youtube.com/live"],
            "description": "Video card with thumbnail, channel, time and progress; play/pause, ±10 s, next, like. "
                           "Needs the browser's 'Allow JavaScript from Apple Events'.",
            "buttons": [esc(), btn("", "cmd+[", "chevron.left", width=44),
                        _w("player", source="youtube", control="back10", width=50),
                        _w("player", source="youtube", control="playPause", width=60, color="#cc0000"),
                        _w("player", source="youtube", control="forward10", width=50),
                        _w("player", source="youtube", control="next", width=50),
                        _w("nowPlaying", source="youtube", width=330, tap="playPause"),
                        _w("player", source="youtube", control="like", width=56),
                        dict(volume(), width=150)],
        },
        "claude-usage": {
            "id": "claude", "name": "Claude", "matchBundleIds": ["com.anthropic.claudefordesktop"], "matchUrlPatterns": [],
            "description": "Claude plan usage: 5-hour and weekly limits with reset countdown (from Claude Code's status line).",
            "buttons": [esc(), _w("claudeUsage", style="big", show="used", width=260),
                        _w("claudeUsage", style="bars", show="used", width=320),
                        btn("", "cmd+n", "square.and.pencil", width=50),
                        btn("", "cmd+k", "magnifyingglass", width=50),
                        dict(volume(), width=150)],
        },
        **{f"{k}-app": _app_preset(k) for k in APP_PRESETS},
    }


# Ready-made app profiles, picked from the app palettes (palettes.py) by label.
APP_PRESETS = {
    "mail": ("mail", "Mail", "Mail", "Live unread count, compose, reply / reply all / forward, send, archive, flag, delete.",
             ["Unread count (live)", "New message", "Reply", "Reply all", "Forward", "Send", "Archive", "Flag", "Delete",
              "Search mailbox", "Volume slider"]),
    "settings": ("system-settings", "System Settings", "System Settings",
                 "Back / search, and one-tap Wi-Fi, Bluetooth, Displays, Sound, Battery, Privacy panes; dark mode toggle.",
                 ["Back", "Search settings", "Wi-Fi", "Bluetooth", "Displays", "Sound", "Battery", "Notifications",
                  "Privacy & Security", "Dark mode", "Brightness slider"]),
    "notion": ("notion", "Notion", "Notion", "Search, new page, AI, headings, to-do / lists, code, move blocks, sidebar.",
               ["Back", "Forward", "Search", "New page", "Notion AI", "Heading 1", "Heading 2", "To-do", "Bulleted list",
                "Code block", "Move block up", "Move block down", "Toggle sidebar"]),
    "photos": ("photos", "Photos", "Photos", "Live selection count, previous / next, favourite, rotate, enhance, edit, hide, info.",
               ["Selected photos (live)", "Previous photo", "Next photo", "Favorite", "Rotate left", "Rotate right",
                "Enhance", "Edit", "Info", "Hide photo", "Export"]),
    "podcasts": ("podcasts", "Podcasts", "Podcasts", "Skip back 15 s / play / skip forward 30 s, speed, go to show, volume.",
                 ["Skip back", "Play / pause", "Skip forward", "Slower", "Faster", "Go to show", "Search", "Volume slider"]),
}


def _app_preset(key):
    from . import palettes
    pid, name, app, desc, labels = APP_PRESETS[key]
    pal = palettes.apps()[app]
    items = dict(pal["items"])
    return {"id": pid, "name": name, "matchBundleIds": list(pal["bundleIds"]), "matchUrlPatterns": [],
            "description": desc, "buttons": [esc()] + [copy.deepcopy(items[lb]) for lb in labels]}


def builtin_profile(preset_id):
    pr = copy.deepcopy(builtin_presets()[preset_id])
    pr.pop("description", None)
    pr.setdefault("enabled", True)
    pr.setdefault("fallback", False)
    for i, b in enumerate(pr["buttons"]):
        b["id"] = f"b{i + 1}"
    return pr


def default_store(include_mine=True):
    profiles = [
        builtin_profile("youtube-player"),
        {
            "id": "netflix-web", "name": "Netflix (in a browser)",
            "matchBundleIds": [], "matchUrlPatterns": ["netflix.com/watch"],
            "buttons": [
                esc(),
                btn("", "cmd+[", "chevron.left", width=44),
                btn("", "left", "gobackward.10", width=50),
                btn("", "space", "playpause.fill", width=56),
                btn("", "right", "goforward.10", width=50),
                btn("", "m", "speaker.slash.fill", width=44),
                btn("", "f", "arrow.up.left.and.arrow.down.right", width=44),
                volume(),
            ],
        },
        {
            "id": "brave", "name": "Brave",
            "matchBundleIds": ["com.brave.Browser"], "matchUrlPatterns": [],
            "buttons": browser_buttons("cmd+option+right", "cmd+option+left",
                                       copy_url_script("com.brave.Browser", "chromium")),
        },
        {
            "id": "chrome", "name": "Google Chrome",
            "matchBundleIds": ["com.google.Chrome"], "matchUrlPatterns": [],
            "buttons": browser_buttons("cmd+option+right", "cmd+option+left",
                                       copy_url_script("com.google.Chrome", "chromium")),
        },
        {
            "id": "safari", "name": "Safari",
            "matchBundleIds": ["com.apple.Safari"], "matchUrlPatterns": [],
            "buttons": browser_buttons("cmd+shift+]", "cmd+shift+[",
                                       copy_url_script("com.apple.Safari", "safari")),
        },
        {
            "id": "vlc", "name": "VLC",
            "matchBundleIds": ["org.videolan.vlc"], "matchUrlPatterns": [],
            "buttons": [
                esc(),
                btn("", icon="backward.end.fill", script='tell application id "org.videolan.vlc" to previous', width=44),
                btn("", icon="gobackward.10", script='tell application id "org.videolan.vlc" to step backward', width=50),
                btn("", icon="playpause.fill", script='tell application id "org.videolan.vlc" to play', width=56),
                btn("", icon="goforward.10", script='tell application id "org.videolan.vlc" to step forward', width=50),
                btn("", icon="forward.end.fill", script='tell application id "org.videolan.vlc" to next', width=44),
                btn("", icon="speaker.slash.fill", script='tell application id "org.videolan.vlc" to mute', width=44),
                btn("", icon="arrow.up.left.and.arrow.down.right", script='tell application id "org.videolan.vlc" to fullscreen', width=44),
                volume(),
            ],
        },
        builtin_profile("spotify-player"),
        builtin_profile("music-player"),
        builtin_profile("claude-usage"),
        {
            "id": "media-players", "name": "Other media players",
            "matchBundleIds": ["com.colliderli.iina", "com.apple.TV", "com.apple.QuickTimePlayerX"],
            "matchUrlPatterns": [],
            "buttons": [esc()] + media_core() + [
                _w("timeline", source="auto", width=320, showTime=True),
                btn("", icon="speaker.slash.fill", media="mute", width=44),
                btn("", "ctrl+cmd+f", "arrow.up.left.and.arrow.down.right", width=44),
                volume(),
            ],
        },
        {
            "id": "finder", "name": "Finder",
            "matchBundleIds": ["com.apple.finder"], "matchUrlPatterns": [],
            "buttons": [
                esc(),
                btn("", "cmd+[", "chevron.left", width=44),
                btn("", "cmd+]", "chevron.right", width=44),
                btn("", "cmd+up", "arrow.up", width=44),
                btn("", "cmd+n", "macwindow.badge.plus", width=44),
                btn("", "cmd+shift+n", "folder.badge.plus", width=44),
                btn("", "cmd+i", "info.circle", width=44),
                btn("", "space", "eye", width=44),
                btn("", "cmd+1", "square.grid.2x2", width=44),
                btn("", "cmd+2", "list.bullet", width=44),
                btn("", "cmd+3", "rectangle.split.3x1", width=44),
                btn(".*", "cmd+shift+.", width=44),
                btn("", "cmd+delete", "trash", width=44),
                volume(),
            ],
        },
        {
            "id": "vscode", "name": "VS Code",
            "matchBundleIds": ["com.microsoft.VSCode"], "matchUrlPatterns": [],
            "buttons": [
                esc(),
                btn("", "ctrl+-", "chevron.left", width=44),
                btn("", "ctrl+shift+-", "chevron.right", width=44),
                btn("⌘P", "cmd+p", "doc.text.magnifyingglass", width=70),
                btn("", "cmd+shift+p", "command", width=44),
                btn("", "cmd+b", "sidebar.left", width=44),
                btn("", "ctrl+`", "terminal", width=44),
                btn("", "cmd+shift+f", "magnifyingglass", width=44),
                btn("//", "cmd+/", width=44),
                btn("", "cmd+\\", "rectangle.split.2x1", width=44),
                btn("", "cmd+s", "square.and.arrow.down", width=44),
                btn("", "f5", "ladybug", width=44),
                volume(),
            ],
        },
        {
            "id": "terminal", "name": "Terminal",
            "matchBundleIds": ["com.apple.Terminal"], "matchUrlPatterns": [],
            "buttons": [
                esc(),
                btn("", "cmd+t", "plus.rectangle", width=44),
                btn("", "cmd+w", "xmark.rectangle", width=44),
                btn("", "ctrl+shift+tab", "arrow.left.square", width=44),
                btn("", "ctrl+tab", "arrow.right.square", width=44),
                btn("", "cmd+d", "rectangle.split.1x2", width=44),
                btn("", "cmd+k", "eraser", width=44),
                btn("", "cmd+f", "magnifyingglass", width=44),
                btn("^C", "ctrl+c", width=44, color="#8b1e1e"),
                volume(),
            ],
        },
        {
            "id": "iterm2", "name": "iTerm2",
            "matchBundleIds": ["com.googlecode.iterm2"], "matchUrlPatterns": [],
            "buttons": [
                esc(),
                btn("", "cmd+t", "plus.rectangle", width=44),
                btn("", "cmd+w", "xmark.rectangle", width=44),
                btn("", "cmd+left", "arrow.left.square", width=44),
                btn("", "cmd+right", "arrow.right.square", width=44),
                btn("", "cmd+d", "rectangle.split.2x1", width=44),
                btn("", "cmd+shift+d", "rectangle.split.1x2", width=44),
                btn("", "cmd+k", "eraser", width=44),
                btn("", "cmd+f", "magnifyingglass", width=44),
                btn("^C", "ctrl+c", width=44, color="#8b1e1e"),
                volume(),
            ],
        },
        {
            "id": "global", "name": "Everything else (fallback)", "fallback": True,
            "matchBundleIds": [], "matchUrlPatterns": [],
            "buttons": [esc()] + media_core() + [
                btn("", icon="speaker.slash.fill", media="mute", width=44),
                {"type": "widget", "widget": "time", "label": "", "align": "center"},
                {"type": "widget", "widget": "dnd", "label": "", "align": "center"},
                brightness(),
                volume(),
            ],
        },
    ]
    mine, _ = current_mtmr_profile() if include_mine else (None, [])
    if mine:
        # Your own MTMR layout is the default for every app without a profile;
        # TouchFlex's generic fallback is kept, disabled, for reference.
        for p in profiles:
            if p["id"] == "global":
                p["enabled"] = False
                p["name"] = "TouchFlex basic fallback"
        profiles.insert(len(profiles) - 1, mine)
    for p in profiles:
        p.setdefault("enabled", True)
        p.setdefault("fallback", False)
        for i, b in enumerate(p["buttons"]):
            b.setdefault("id", f"b{i + 1}")
    return {"version": 1, "settings": {"urlPollSeconds": 1.0, "iconSize": None, "widthScale": None, "iconColor": None},
            "profiles": copy.deepcopy(profiles)}


MY_PROFILE_ID = "my-mtmr"


def current_mtmr_profile():
    """Your MTMR configuration from before TouchFlex as a fallback profile.

    Uses ~/.touchflex/backup/original-items.json when it exists (after the
    first apply, items.json holds TouchFlex's compiled output), otherwise
    MTMR's live items.json (TouchFlex always backs up before its first
    write, so a missing backup means items.json is still yours).
    Returns (profile or None, warnings)."""
    import os
    from . import lenient_json
    from .mtmr import original_backup_path
    from .paths import items_path
    from .presets import items_json_to_profile
    for path in (original_backup_path(), items_path()):
        if not os.path.exists(path):
            continue
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                items = lenient_json.loads(f.read())
        except (OSError, ValueError):
            return None, [f"could not parse {path}"]
        if not isinstance(items, list) or not items:
            return None, [f"{path} has no items"]
        prof, warnings = items_json_to_profile(
            items, MY_PROFILE_ID, "My MTMR setup", base_dir=os.path.dirname(items_path()))
        prof["fallback"] = True
        prof["source"] = path
        return (prof if prof["buttons"] else None), warnings
    return None, []
