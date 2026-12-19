"""Validation and normalisation of ~/.touchflex/profiles.json.

Everything that reaches the compiler goes through `normalize_store`, which
either returns a clean copy (unknown keys dropped, defaults filled in) or
raises `ValidationError` with a list of human-readable problems.

Shell / AppleScript sources are user-authored text and are stored verbatim;
nothing is ever concatenated into them by TouchFlex.
"""
import base64
import binascii
import copy
import re

from . import keys

SCHEMA_VERSION = 1

MAX_PROFILES = 100
MAX_BUTTONS = 60
MAX_PRESETS = 8   # Touch Bar presets per profile (switched by the presetToggle widget)
MAX_PRESET_NAME = 30
MAX_LABEL = 40
MAX_NAME = 60
MAX_SCRIPT = 20_000
MAX_PNG_B64 = 300_000
MAX_PATTERNS = 50

ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
BUNDLE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.\-_]{0,199}$")
COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
SF_RE = re.compile(r"^[a-z0-9][a-z0-9.]{0,79}$")
URL_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]{0,30}:\S+$")
HOST_PATTERN_RE = re.compile(r"^(?:\*\.)?[a-z0-9.\-]+(?::\d+)?(?:/[^\s]*)?$")
CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

BUTTON_TYPES = ("button", "volume", "brightness", "scriptTitle", "widget", "mtmr")
MAX_RAW_ITEM = 600_000  # bytes of JSON for one raw MTMR item (embedded images)
ICON_SIZE_RANGE = (8, 24)      # pt; MTMR fits every image into a 24 pt box
WIDTH_SCALE_RANGE = (0.5, 2.0)
ALIGNS = ("left", "center", "right")
# Per element: "fixed" stays put on the Touch Bar (MTMR's pinned left/right
# groups), "scrollable" sits in MTMR's scrolling middle area (its content can
# be swiped). Default: fixed for buttons, scrollable for widgets.
SCROLL_MODES = ("fixed", "scrollable")
# MTMR item types that are plain tap buttons (everything else is a widget)
RAW_BUTTON_TYPES = {"staticButton", "escape", "delete", "brightnessDown", "brightnessUp", "volumeDown", "volumeUp",
                    "mute", "play", "next", "previous", "illuminationUp", "illuminationDown", "sleep", "displaySleep",
                    "exitTouchbar", "close", "dnd", "darkMode", "nightShift", "swipe"}
# What each widget's look can be customised with. Verified against MTMR 0.28's
# widget code: MTMR applies title/image/background/bordered to items built on
# its button class after creating them, but some widgets overwrite one of
# these on every refresh (the clock its title, DnD/dark mode/Night Shift their
# image, CPU its background...), so those are left out.
#   label: own title  icon: own image (+ size/colour)  iconStyle: size/colour of
#   the built-in icon  color: background  border: bordered on/off
_KEY = {"label", "icon", "color", "border"}
_TEXT = {"icon", "color", "border"}
WIDGET_LOOK = {
    "escape": _KEY, "delete": _KEY, "sleep": _KEY, "displaySleep": _KEY, "exitTouchbar": _KEY,
    "time": _TEXT, "battery": _TEXT, "network": _TEXT, "weather": _TEXT, "yandexWeather": _TEXT,
    "currency": _TEXT, "pomodoro": _TEXT,
    "cpu": {"icon", "border"}, "music": {"color", "border"}, "dnd": {"color", "border"},
    "darkMode": {"color", "border"}, "nightShift": {"color", "border"}, "inputsource": {"color", "border"},
    # TouchFlex's own widgets
    "nowPlaying": {"color"}, "tabIcons": {"color"}, "tabPreviews": {"color"}, "claudeUsage": {"color"},
    "player": {"color", "iconStyle", "bordered"}, "presetToggle": {"icon", "color", "bordered"},
    "textSuggest": {"color"}, "timeline": {"color"}, "photoSlider": {"color"},
}
# raw MTMR item types (from presets / your own items.json) whose background and
# border can be set (button-class items not repainting them)
RAW_LOOK_TYPES = {"staticButton", "escape", "delete", "brightnessDown", "brightnessUp", "volumeDown", "volumeUp",
                  "mute", "play", "next", "previous", "illuminationUp", "illuminationDown", "sleep", "displaySleep",
                  "exitTouchbar", "close", "timeButton", "battery", "network", "weather", "yandexWeather", "currency",
                  "pomodoro", "music", "dnd", "darkMode", "nightShift", "inputsource", "appleScriptTitledButton",
                  "shellScriptTitledButton"}
BORDER_MODES = ("default", "on", "off")

# MTMR runs tap/long-press actions only on items built on its button class;
# these are not (sliders, scrubbers, popovers, gestures), so no long press.
NO_ACTION_RAW_TYPES = {"volume", "brightness", "dock", "upnext", "group", "swipe", "codexToday", "codexQuota"}
NO_ACTION_WIDGETS = {"dock", "upnext", "textSuggest", "timeline", "photoSlider"}  # suggestions: tap = accept; sliders: drag
# TouchFlex widgets that behave like buttons (a key or a toggle)
BUTTON_LIKE_WIDGETS = {"escape", "exitTouchbar", "sleep", "displaySleep", "delete", "dnd", "darkMode", "nightShift", "player",
                       "presetToggle"}
ACTION_KINDS = ("none", "keyCombo", "media", "shell", "appleScript", "openUrl", "typeText")
MAX_TYPE_TEXT = 200
# Built-in MTMR item types that need no extra parameters (MTMR 0.28,
# ItemsParsing.swift ItemType + SupportedTypesHolder + TouchBarController).
WIDGETS = {
    "escape": "esc key",
    "exitTouchbar": "hide MTMR (show system bar)",
    "time": "clock (timeButton)",
    "battery": "battery",
    "cpu": "CPU load",
    "music": "now playing",
    "dnd": "Do Not Disturb toggle",
    "darkMode": "dark mode toggle",
    "nightShift": "Night Shift toggle",
    "inputsource": "keyboard input source",
    "network": "network speed",
    "sleep": "sleep Mac",
    "displaySleep": "sleep display",
    "delete": "forward delete key",
    "dock": "app dock (running apps)",
    "weather": "weather (OpenWeatherMap, network)",
    "yandexWeather": "Yandex weather (network)",
    "currency": "currency rate (network)",
    "pomodoro": "pomodoro timer",
    "upnext": "next calendar events",
    "tabIcons": "browser tab icons (favicons, tap to switch)",
    "tabPreviews": "browser tab previews (thumbnails, tap to switch)",
    "nowPlaying": "now playing card (artwork, title, progress)",
    "player": "player button (play/pause, like, next, previous, ±10 s)",
    "claudeUsage": "Claude usage (5-hour / 7-day limits)",
    "presetToggle": "preset toggle (switch this app's Touch Bar presets: 1 → 2 → 3 → 1)",
    "textSuggest": "text suggestions (QuickType-style corrections and completions; needs Accessibility)",
    "timeline": "video timeline (drag to seek: QuickTime, TV, VLC, Music, Spotify, YouTube and other web video)",
    "photoSlider": "photo slider (drag to step through photos in Photos, Preview, Quick Look)",
}
# drawn by TouchFlex's built-in MTMR (app/mtmr_scrubber.swift); see scrubbers.py
SCRUBBER_WIDGETS = ("timeline", "photoSlider")
TIMELINE_SOURCES = ("auto", "quicktime", "tv", "music", "spotify", "vlc", "browser")
TAB_WIDGETS = ("tabIcons", "tabPreviews")
CARD_WIDGETS = ("nowPlaying", "player", "claudeUsage")
PLAYER_SOURCES = ("spotify", "music", "youtube")
PLAYER_CONTROLS = ("playPause", "like", "next", "previous", "back10", "forward10")
# Tab widgets can make way for text suggestions while you type (see text.py):
# swapWhileTyping on/off, how many suggestion slots, and how many seconds
# without typing count as "stopped" (0 = until the cursor leaves the field).
TYPING_SWAP_PARAMS = {"swapWhileTyping": ("bool",), "suggestSlots": ("num", 1, 5), "typingIdle": ("num", 0, 60)}
TYPING_IDLE_DEFAULT = 4
# Per-widget parameters, mirroring MTMR 0.28 ItemType decoding.
# kind: num(lo, hi) | bool | str(maxlen) | enum(values) | regex
WIDGET_PARAMS = {
    "time": {"formatTemplate": ("str", 40), "timeZone": ("str", 60), "locale": ("str", 20)},
    "cpu": {"refreshInterval": ("num", 0.5, 3600)},
    "music": {"refreshInterval": ("num", 0.5, 3600), "disableMarquee": ("bool",)},
    "network": {"flip": ("bool",), "units": ("enum", ("dynamic", "B/s", "KB/s", "MB/s", "GB/s"))},
    "dock": {"autoResize": ("bool",), "filter": ("regex",)},
    "weather": {"refreshInterval": ("num", 60, 86400), "units": ("enum", ("metric", "imperial")),
                "api_key": ("str", 64), "icon_type": ("enum", ("text", "images"))},
    "yandexWeather": {"refreshInterval": ("num", 60, 86400)},
    "currency": {"refreshInterval": ("num", 60, 86400), "from": ("str", 8), "to": ("str", 8), "full": ("bool",)},
    "pomodoro": {"workTime": ("num", 60, 14400), "restTime": ("num", 60, 14400)},
    "upnext": {"from": ("num", -48, 48), "to": ("num", 0, 168), "maxToShow": ("num", 1, 10), "autoResize": ("bool",)},
    "tabIcons": {"maxTabs": ("num", 1, 16), "showTitles": ("bool",), "titleChars": ("num", 4, 40),
                 "refreshInterval": ("num", 0.5, 10), **TYPING_SWAP_PARAMS},
    "tabPreviews": {"maxTabs": ("num", 1, 16), "showTitles": ("bool",), "titleChars": ("num", 4, 40),
                    "refreshInterval": ("num", 0.5, 10), "capture": ("bool",), **TYPING_SWAP_PARAMS},
    "nowPlaying": {"source": ("enum", PLAYER_SOURCES), "showArtwork": ("bool",), "showTime": ("bool",),
                   "tap": ("enum", ("playPause", "open", "none"))},
    "player": {"source": ("enum", PLAYER_SOURCES), "control": ("enum", PLAYER_CONTROLS)},
    "claudeUsage": {"style": ("enum", ("bars", "big")), "show": ("enum", ("used", "left"))},
    "presetToggle": {"showNumber": ("bool",)},
    "textSuggest": {"slots": ("num", 1, 5), "refreshInterval": ("num", 0.2, 2)},
    "timeline": {"source": ("enum", TIMELINE_SOURCES), "showTime": ("bool",), "refreshInterval": ("num", 0.25, 5)},
    "photoSlider": {"keys": ("enum", ("leftRight", "upDown")), "stepWidth": ("num", 8, 80)},
}
WIDGET_PARAM_DEFAULTS = {
    "time": {"formatTemplate": "HH:mm"}, "network": {"units": "dynamic"},
    "weather": {"units": "metric", "icon_type": "text"}, "currency": {"from": "USD", "to": "EUR"},
    "tabIcons": {"maxTabs": 8, "showTitles": False, "titleChars": 12},
    "tabPreviews": {"maxTabs": 6, "showTitles": True, "titleChars": 14, "capture": False},
    "nowPlaying": {"source": "spotify", "showArtwork": True, "showTime": True, "tap": "playPause"},
    "player": {"source": "spotify", "control": "playPause"},
    "claudeUsage": {"style": "bars", "show": "used"},
    "presetToggle": {"showNumber": False},
    "textSuggest": {"slots": 3, "refreshInterval": 0.5},
    "timeline": {"source": "auto", "showTime": True, "refreshInterval": 1},
    "photoSlider": {"keys": "leftRight", "stepWidth": 22},
}
# Browsers whose active-tab URL can be read via AppleScript (verified in the
# apps' scripting dictionaries: Chromium "active tab"/"URL", Safari
# "current tab"/"URL").
BROWSERS = {
    "com.brave.Browser": "chromium",
    "com.google.Chrome": "chromium",
    "com.google.Chrome.beta": "chromium",
    "com.microsoft.edgemac": "chromium",
    "com.vivaldi.Vivaldi": "chromium",
    "org.chromium.Chromium": "chromium",
    "com.apple.Safari": "safari",
    "com.apple.SafariTechnologyPreview": "safari",
}


class ValidationError(ValueError):
    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


def _str(v, path, problems, *, maxlen, required=False, allow_empty=True):
    if v is None:
        if required:
            problems.append(f"{path}: required")
        return None if not required else ""
    if not isinstance(v, str):
        problems.append(f"{path}: must be a string")
        return ""
    if len(v) > maxlen:
        problems.append(f"{path}: longer than {maxlen} characters")
    if not allow_empty and not v.strip():
        problems.append(f"{path}: must not be empty")
    return v


def _python_regex_ok(pattern):
    try:
        re.compile(pattern)
        return True
    except re.error:
        return False


def normalize_action(a, path, problems):
    if a is None:
        return {"kind": "none"}
    if not isinstance(a, dict):
        problems.append(f"{path}: must be an object")
        return {"kind": "none"}
    kind = a.get("kind", "none")
    if kind not in ACTION_KINDS:
        problems.append(f"{path}.kind: unknown action kind {kind!r}")
        return {"kind": "none"}
    if kind == "none":
        return {"kind": "none"}
    if kind == "keyCombo":
        combo = a.get("combo")
        try:
            key, mods = keys.parse_combo(combo)
            return {"kind": "keyCombo", "combo": keys.format_combo(key, mods)}
        except ValueError as e:
            problems.append(f"{path}.combo: {e}")
            return {"kind": "none"}
    if kind == "media":
        k = a.get("key")
        if k not in keys.MEDIA_KEYS:
            problems.append(f"{path}.key: unknown media key {k!r}")
            return {"kind": "none"}
        return {"kind": "media", "key": k}
    if kind == "shell":
        cmd = _str(a.get("command"), f"{path}.command", problems,
                   maxlen=MAX_SCRIPT, required=True, allow_empty=False)
        if cmd and "\x00" in cmd:
            problems.append(f"{path}.command: contains NUL")
        return {"kind": "shell", "command": cmd or ""}
    if kind == "appleScript":
        src = _str(a.get("script"), f"{path}.script", problems,
                   maxlen=MAX_SCRIPT, required=True, allow_empty=False)
        if src and "\x00" in src:
            problems.append(f"{path}.script: contains NUL")
        return {"kind": "appleScript", "script": src or ""}
    if kind == "openUrl":
        url = _str(a.get("url"), f"{path}.url", problems, maxlen=2000, required=True)
        if url and not URL_SCHEME_RE.match(url):
            problems.append(f"{path}.url: must look like scheme:target with no spaces")
        if url and url.lower().startswith(("javascript:", "file:")):
            problems.append(f"{path}.url: javascript:/file: URLs are not allowed")
        return {"kind": "openUrl", "url": url or ""}
    if kind == "typeText":
        text = _str(a.get("text"), f"{path}.text", problems, maxlen=MAX_TYPE_TEXT, required=True, allow_empty=False)
        if text and CONTROL_CHARS_RE.search(text):
            problems.append(f"{path}.text: contains control characters")
        return {"kind": "typeText", "text": text or ""}
    return {"kind": "none"}  # pragma: no cover


def normalize_icon(icon, path, problems):
    if icon in (None, "", {}):
        return None
    if isinstance(icon, str):  # shorthand: "sf:play.fill", "emoji:🎬", "png:..."
        if ":" not in icon:
            problems.append(f"{path}: use sf:NAME, emoji:X or png:BASE64")
            return None
        kind, value = icon.split(":", 1)
        icon = {"kind": kind, "value": value}
    if not isinstance(icon, dict):
        problems.append(f"{path}: must be an object")
        return None
    kind, value = icon.get("kind"), icon.get("value")
    if kind == "sf":
        if not isinstance(value, str) or not SF_RE.match(value):
            problems.append(f"{path}.value: invalid SF Symbol name")
            return None
        return {"kind": "sf", "value": value}
    if kind == "emoji":
        if not isinstance(value, str) or not (0 < len(value) <= 8) or CONTROL_CHARS_RE.search(value):
            problems.append(f"{path}.value: emoji must be 1-8 characters")
            return None
        return {"kind": "emoji", "value": value}
    if kind == "png":
        if not isinstance(value, str) or len(value) > MAX_PNG_B64:
            problems.append(f"{path}.value: PNG must be base64 under {MAX_PNG_B64} chars")
            return None
        v = value.split(",", 1)[1] if value.startswith("data:") else value
        try:
            raw = base64.b64decode(v, validate=True)
        except (binascii.Error, ValueError):
            problems.append(f"{path}.value: not valid base64")
            return None
        if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
            problems.append(f"{path}.value: not a PNG image")
            return None
        return {"kind": "png", "value": v}
    problems.append(f"{path}.kind: must be sf, emoji or png")
    return None


def normalize_button(b, path, problems):
    if not isinstance(b, dict):
        problems.append(f"{path}: must be an object")
        return None
    t = b.get("type", "button")
    if t not in BUTTON_TYPES:
        problems.append(f"{path}.type: unknown type {t!r}")
        return None
    out = {"type": t}
    bid = b.get("id")
    if bid is not None:
        if not isinstance(bid, str) or not ID_RE.match(bid):
            problems.append(f"{path}.id: must match {ID_RE.pattern}")
        else:
            out["id"] = bid
    label = _str(b.get("label", ""), f"{path}.label", problems, maxlen=MAX_LABEL) or ""
    if CONTROL_CHARS_RE.search(label):
        problems.append(f"{path}.label: contains control characters")
    out["label"] = label
    out["icon"] = normalize_icon(b.get("icon"), f"{path}.icon", problems)
    color = b.get("color")
    if color in (None, ""):
        out["color"] = None
    elif isinstance(color, str) and COLOR_RE.match(color):
        out["color"] = color.lower()
    else:
        problems.append(f"{path}.color: must be #RRGGBB or #AARRGGBB")
        out["color"] = None
    width = b.get("width")
    if width in (None, ""):
        out["width"] = None
    elif isinstance(width, (int, float)) and not isinstance(width, bool) and 10 <= width <= 1000:
        out["width"] = int(width)
    else:
        problems.append(f"{path}.width: must be a number between 10 and 1000")
        out["width"] = None
    align = b.get("align", "center")
    if align not in ALIGNS:
        problems.append(f"{path}.align: must be left, center or right")
        align = "center"
    out["align"] = align
    bordered = b.get("bordered", True)
    if not isinstance(bordered, bool):
        problems.append(f"{path}.bordered: must be true/false")
        bordered = True
    out["bordered"] = bordered
    scroll = b.get("scroll")
    if scroll not in (None, "") and scroll not in SCROLL_MODES:
        problems.append(f"{path}.scroll: must be fixed or scrollable")
        scroll = None

    if t == "button":
        out["action"] = normalize_action(b.get("action"), f"{path}.action", problems)
        out["longAction"] = normalize_action(b.get("longAction"), f"{path}.longAction", problems)
        if not label and out["icon"] is None:
            problems.append(f"{path}: a button needs a label or an icon")
    elif t == "scriptTitle":
        lang = b.get("lang", "appleScript")
        if lang not in ("appleScript", "shell"):
            problems.append(f"{path}.lang: must be appleScript or shell")
            lang = "appleScript"
        out["lang"] = lang
        out["source"] = _str(b.get("source"), f"{path}.source", problems,
                             maxlen=MAX_SCRIPT, required=True, allow_empty=False) or ""
        ri = b.get("refreshInterval", 5)
        if not isinstance(ri, (int, float)) or isinstance(ri, bool) or not (0.5 <= ri <= 86400):
            problems.append(f"{path}.refreshInterval: must be 0.5..86400 seconds")
            ri = 5
        out["refreshInterval"] = ri
        out["action"] = normalize_action(b.get("action"), f"{path}.action", problems)
        out["longAction"] = normalize_action(b.get("longAction"), f"{path}.longAction", problems)
    elif t == "widget":
        w = b.get("widget")
        if w not in WIDGETS:
            problems.append(f"{path}.widget: unknown widget {w!r}")
            w = "escape"
        out["widget"] = w
        out["params"] = normalize_widget_params(w, b.get("params"), f"{path}.params", problems)
        out["longAction"] = (normalize_action(b.get("longAction"), f"{path}.longAction", problems)
                             if w not in NO_ACTION_WIDGETS else {"kind": "none"})
        # MTMR's own widgets: "default" keeps the widget's own border (the clock has none)
        border = b.get("border", "default")
        if border not in BORDER_MODES:
            problems.append(f"{path}.border: must be default, on or off")
            border = "default"
        out["border"] = border
    elif t == "mtmr":
        out["item"] = normalize_raw_item(b.get("item"), f"{path}.item", problems)
        out["longAction"] = (normalize_action(b.get("longAction"), f"{path}.longAction", problems)
                             if out["item"].get("type") not in NO_ACTION_RAW_TYPES else {"kind": "none"})
        note = b.get("note")
        if isinstance(note, str) and note:
            out["note"] = note[:200]

    size = b.get("iconSize")
    if size in (None, ""):
        out["iconSize"] = None
    elif _num_in(size, *ICON_SIZE_RANGE):
        out["iconSize"] = size
    else:
        problems.append(f"{path}.iconSize: must be {ICON_SIZE_RANGE[0]}..{ICON_SIZE_RANGE[1]} pt")
        out["iconSize"] = None
    out["iconColor"] = _color(b.get("iconColor"), f"{path}.iconColor", problems)
    out["scroll"] = scroll or default_scroll(out)
    return out


def supports_long_press(b):
    """Can MTMR run a long-press action on this widget / raw item?"""
    if b["type"] == "widget":
        return b.get("widget") not in NO_ACTION_WIDGETS
    if b["type"] == "mtmr":
        return (b.get("item") or {}).get("type") not in NO_ACTION_RAW_TYPES
    return b["type"] in ("button", "scriptTitle")


def element_kind(b):
    """'button' or 'widget' for a normalised button."""
    t = b["type"]
    if t == "button":
        return "button"
    if t == "widget":
        return "button" if b.get("widget") in BUTTON_LIKE_WIDGETS else "widget"
    if t == "mtmr":
        return "button" if (b.get("item") or {}).get("type") in RAW_BUTTON_TYPES else "widget"
    return "widget"  # volume / brightness sliders, live script titles


def element_align(b):
    a = (b.get("item") or {}).get("align") if b["type"] == "mtmr" else b.get("align")
    return a if a in ALIGNS else "center"


def default_scroll(b):
    """Elements already pinned left/right stay fixed; otherwise buttons are
    fixed and widgets scrollable."""
    if element_align(b) != "center":
        return "fixed"
    return "fixed" if element_kind(b) == "button" else "scrollable"


def _num_in(v, lo, hi):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi


def _color(v, path, problems):
    if v in (None, ""):
        return None
    if isinstance(v, str) and COLOR_RE.match(v):
        return v.lower()
    problems.append(f"{path}: must be #RRGGBB or #AARRGGBB")
    return None


def normalize_widget_params(widget, params, path, problems):
    spec = WIDGET_PARAMS.get(widget, {})
    out = dict(WIDGET_PARAM_DEFAULTS.get(widget, {}))
    if params in (None, {}):
        return out
    if not isinstance(params, dict):
        problems.append(f"{path}: must be an object")
        return out
    for k, v in params.items():
        if k not in spec:
            problems.append(f"{path}.{k}: not a parameter of {widget}")
            continue
        if v in (None, ""):
            out.pop(k, None)
            continue
        kind = spec[k][0]
        if kind == "num" and _num_in(v, spec[k][1], spec[k][2]):
            out[k] = int(v) if k in ("maxToShow", "maxTabs", "titleChars") else v
        elif kind == "bool" and isinstance(v, bool):
            out[k] = v
        elif kind == "str" and isinstance(v, str) and len(v) <= spec[k][1] and not CONTROL_CHARS_RE.search(v):
            out[k] = v
        elif kind == "enum" and v in spec[k][1]:
            out[k] = v
        elif kind == "regex" and isinstance(v, str) and len(v) <= 300 and _python_regex_ok(v):
            out[k] = v
        else:
            problems.append(f"{path}.{k}: invalid value {v!r}")
    return out


def normalize_raw_item(item, path, problems):
    """A verbatim MTMR item (used for imported presets / your own items.json).
    Validated against MTMR 0.28's decoder; TouchFlex adds matchAppId."""
    from .mtmr import validate_items  # local import: mtmr does not import schema
    import json as _json
    if not isinstance(item, dict):
        problems.append(f"{path}: must be an MTMR item object")
        return {"type": "staticButton", "title": "?"}
    try:
        size = len(_json.dumps(item))
    except (TypeError, ValueError):
        problems.append(f"{path}: not JSON-serialisable")
        return {"type": "staticButton", "title": "?"}
    if size > MAX_RAW_ITEM:
        problems.append(f"{path}: item larger than {MAX_RAW_ITEM // 1000} KB")
    for p in validate_items([item]):
        problems.append(f"{path}: {p.split(': ', 1)[-1]} ({p.split(':', 1)[0].replace('items[0]', 'item')})")
    m = item.get("matchAppId")
    if isinstance(m, str) and not _python_regex_ok(m):
        problems.append(f"{path}.matchAppId: invalid regular expression")
    return copy.deepcopy(item)


def normalize_match_ids(ids, path, problems):
    if ids is None:
        return []
    if not isinstance(ids, list) or len(ids) > MAX_PATTERNS:
        problems.append(f"{path}: must be a list (max {MAX_PATTERNS})")
        return []
    out = []
    for i, s in enumerate(ids):
        p = f"{path}[{i}]"
        if not isinstance(s, str) or not s.strip():
            problems.append(f"{p}: must be a non-empty string")
            continue
        s = s.strip()
        if s.startswith("re:"):
            rx = s[3:]
            if not rx or len(rx) > 300 or CONTROL_CHARS_RE.search(rx) or not _python_regex_ok(rx):
                problems.append(f"{p}: invalid regular expression")
                continue
        elif not BUNDLE_ID_RE.match(s):
            problems.append(f"{p}: not a bundle identifier (prefix regexes with 're:')")
            continue
        if s not in out:
            out.append(s)
    return out


def normalize_url_patterns(pats, path, problems):
    if pats is None:
        return []
    if not isinstance(pats, list) or len(pats) > MAX_PATTERNS:
        problems.append(f"{path}: must be a list (max {MAX_PATTERNS})")
        return []
    out = []
    for i, s in enumerate(pats):
        p = f"{path}[{i}]"
        if not isinstance(s, str) or not s.strip():
            problems.append(f"{p}: must be a non-empty string")
            continue
        s = s.strip()
        if s.startswith("re:"):
            if len(s) > 300 or not _python_regex_ok(s[3:]):
                problems.append(f"{p}: invalid regular expression")
                continue
        else:
            s = s.lower()
            if not HOST_PATTERN_RE.match(s):
                problems.append(f"{p}: use a host like 'youtube.com' or 'youtube.com/watch'")
                continue
        if s not in out:
            out.append(s)
    return out


def normalize_sizes(obj, path, problems):
    """iconSize / widthScale / iconColor, shared by settings and profiles
    (None = inherit / MTMR default)."""
    out = {}
    v = obj.get("iconSize")
    if v in (None, ""):
        out["iconSize"] = None
    elif _num_in(v, *ICON_SIZE_RANGE):
        out["iconSize"] = v
    else:
        problems.append(f"{path}.iconSize: must be {ICON_SIZE_RANGE[0]}..{ICON_SIZE_RANGE[1]} pt")
        out["iconSize"] = None
    v = obj.get("widthScale")
    if v in (None, ""):
        out["widthScale"] = None
    elif _num_in(v, *WIDTH_SCALE_RANGE):
        out["widthScale"] = v
    else:
        problems.append(f"{path}.widthScale: must be {WIDTH_SCALE_RANGE[0]}..{WIDTH_SCALE_RANGE[1]}")
        out["widthScale"] = None
    out["iconColor"] = _color(obj.get("iconColor"), f"{path}.iconColor", problems)
    return out


def normalize_profile(p, path, problems):
    if not isinstance(p, dict):
        problems.append(f"{path}: must be an object")
        return None
    out = {}
    pid = p.get("id")
    if not isinstance(pid, str) or not ID_RE.match(pid):
        problems.append(f"{path}.id: must match {ID_RE.pattern}")
        pid = "invalid"
    out["id"] = pid
    name = _str(p.get("name"), f"{path}.name", problems, maxlen=MAX_NAME,
                required=True, allow_empty=False) or pid
    if CONTROL_CHARS_RE.search(name):
        problems.append(f"{path}.name: contains control characters")
    out["name"] = name
    enabled = p.get("enabled", True)
    out["enabled"] = enabled if isinstance(enabled, bool) else True
    fb = p.get("fallback", False)
    out["fallback"] = fb if isinstance(fb, bool) else False
    out["matchBundleIds"] = normalize_match_ids(p.get("matchBundleIds"), f"{path}.matchBundleIds", problems)
    out["matchUrlPatterns"] = normalize_url_patterns(p.get("matchUrlPatterns"), f"{path}.matchUrlPatterns", problems)
    out.update(normalize_sizes(p, path, problems))
    src = p.get("source")
    if isinstance(src, str) and src:
        out["source"] = src[:200]
    out["buttons"] = normalize_buttons(p.get("buttons", []), f"{path}.buttons", problems)
    # Presets: `buttons` is preset 1; morePresets are presets 2..n; activePreset
    # (0-based) is the one on the Touch Bar. The presetToggle widget cycles it.
    out["presetName"] = _preset_name(p.get("presetName"), "Preset 1", f"{path}.presetName", problems)
    more = p.get("morePresets") or []
    if not isinstance(more, list):
        problems.append(f"{path}.morePresets: must be a list")
        more = []
    if len(more) > MAX_PRESETS - 1:
        problems.append(f"{path}.morePresets: at most {MAX_PRESETS} presets per profile")
    out["morePresets"] = []
    for i, m in enumerate(more[:MAX_PRESETS - 1]):
        if not isinstance(m, dict):
            problems.append(f"{path}.morePresets[{i}]: must be an object")
            continue
        out["morePresets"].append({
            "name": _preset_name(m.get("name"), f"Preset {i + 2}", f"{path}.morePresets[{i}].name", problems),
            "buttons": normalize_buttons(m.get("buttons", []), f"{path}.morePresets[{i}].buttons", problems)})
    active = p.get("activePreset", 0)
    if not isinstance(active, int) or isinstance(active, bool):
        active = 0
    out["activePreset"] = max(0, min(active, len(out["morePresets"])))
    return out


def _preset_name(v, default, path, problems):
    if v in (None, ""):
        return default
    name = _str(v, path, problems, maxlen=MAX_PRESET_NAME) or default
    return default if CONTROL_CHARS_RE.search(name) else name


def normalize_buttons(buttons, path, problems):
    if not isinstance(buttons, list):
        problems.append(f"{path}: must be a list")
        buttons = []
    if len(buttons) > MAX_BUTTONS:
        problems.append(f"{path}: at most {MAX_BUTTONS} buttons")
    out = [nb for i, b in enumerate(buttons[:MAX_BUTTONS])
           if (nb := normalize_button(b, f"{path}[{i}]", problems))]
    ids = [b["id"] for b in out if "id" in b]
    if len(ids) != len(set(ids)):
        problems.append(f"{path}: duplicate button ids")
    return out


def preset_count(p):
    return 1 + len(p.get("morePresets") or [])


def preset_buttons(p, index):
    """Buttons of preset `index` (0 = the profile's own `buttons`)."""
    more = p.get("morePresets") or []
    return more[index - 1]["buttons"] if 0 < index <= len(more) else p["buttons"]


def normalize_store(data):
    """Validate a whole profiles document. Returns a normalised deep copy."""
    problems = []
    if not isinstance(data, dict):
        raise ValidationError(["document must be a JSON object"])
    version = data.get("version", SCHEMA_VERSION)
    if version != SCHEMA_VERSION:
        problems.append(f"version: unsupported schema version {version!r}")
    profiles = data.get("profiles")
    if not isinstance(profiles, list):
        raise ValidationError(problems + ["profiles: must be a list"])
    if len(profiles) > MAX_PROFILES:
        problems.append(f"profiles: at most {MAX_PROFILES}")
    out_profiles = [np for i, p in enumerate(profiles[:MAX_PROFILES])
                    if (np := normalize_profile(p, f"profiles[{i}]", problems))]
    ids = [p["id"] for p in out_profiles]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        problems.append(f"profiles: duplicate ids {sorted(dupes)}")
    fallbacks = [p["id"] for p in out_profiles if p["fallback"] and p["enabled"]]
    if len(fallbacks) > 1:
        problems.append(f"profiles: only one enabled fallback profile allowed (got {fallbacks})")
    for p in out_profiles:
        if p["fallback"] and (p["matchBundleIds"] or p["matchUrlPatterns"]):
            problems.append(f"profile {p['id']}: a fallback profile cannot have match rules")
    # The same exact bundle id in two enabled profiles would show both
    # layouts at once in MTMR (items from both pass matchAppId).
    seen = {}
    for p in out_profiles:
        if not p["enabled"]:
            continue
        for bid in p["matchBundleIds"]:
            if bid.startswith("re:"):
                continue
            if bid in seen:
                problems.append(f"bundle id {bid} is used by both '{seen[bid]}' and '{p['id']}'")
            seen[bid] = p["id"]
    settings = data.get("settings") or {}
    if not isinstance(settings, dict):
        problems.append("settings: must be an object")
        settings = {}
    poll = settings.get("urlPollSeconds", 1.0)
    if not isinstance(poll, (int, float)) or isinstance(poll, bool) or not (0.3 <= poll <= 30):
        problems.append("settings.urlPollSeconds: must be 0.3..30")
        poll = 1.0
    sizes = normalize_sizes(settings, "settings", problems)
    if problems:
        raise ValidationError(problems)
    return {"version": SCHEMA_VERSION, "settings": dict({"urlPollSeconds": poll}, **sizes),
            "profiles": copy.deepcopy(out_profiles)}
