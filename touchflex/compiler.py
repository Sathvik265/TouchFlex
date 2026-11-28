"""profiles.json -> MTMR items.json (MTMR >= 0.28).

Design A: every profile is compiled into the same items.json and every item
carries a `matchAppId` regex. MTMR 0.28 evaluates that regex against the
frontmost app's bundle id on every app activation (TouchBarController
.createItems) and rebuilds the bar when the visible set changes, so the
switch is native and needs no daemon.

Notes taken from MTMR's source (v0.28):
  * matchAppId uses NSRegularExpression.firstMatch -> it is NOT anchored, so
    we always emit ^...$ ourselves.
  * The regex is compiled with `try!`: an invalid ICU pattern crashes MTMR.
    Every pattern we emit is either built from escaped bundle ids or checked
    by `regex_check` (Python `re` + ICU via JXA on macOS) before writing.
  * There is no "else" in MTMR, so the fallback profile gets a negative
    lookahead over every other profile's pattern.
  * With no frontmost app (rare) MTMR shows every item; nothing we can do.

`overrides` ({bundle_id: profile_id}) is used by the URL watcher: it moves
one browser to the profile whose matchUrlPatterns matched the active tab.
"""
import copy
import json
import re

from . import keys
from .schema import BROWSERS, CARD_WIDGETS, TAB_WIDGETS, normalize_store

ITEM_SPACING_PT = 8  # rough gap between MTMR buttons (preview only)


def _escape(bundle_id):
    return re.escape(bundle_id).replace("\\-", "-")


def _alternatives(entries):
    out = []
    for e in entries:
        out.append(e[3:] if e.startswith("re:") else _escape(e))
    return out


def _group(alts):
    return "(?:" + "|".join(f"(?:{a})" if "|" in a else a for a in alts) + ")"


def profile_patterns(store, overrides=None):
    """Return {profile_id: matchAppId regex or None (= never shown)}."""
    overrides = dict(overrides or {})
    enabled = [p for p in store["profiles"] if p["enabled"]]
    ids = {p["id"] for p in enabled}
    overrides = {b: pid for b, pid in overrides.items() if pid in ids}
    result = {}
    every_alt = []
    for p in enabled:
        if p["fallback"]:
            continue
        incl = _alternatives(p["matchBundleIds"]) + [
            _escape(b) for b, pid in overrides.items() if pid == p["id"]]
        excl = [_escape(b) for b, pid in overrides.items() if pid != p["id"]]
        if not incl:
            result[p["id"]] = None
            continue
        every_alt.extend(incl)
        neg = f"(?!{_group(excl)}$)" if excl else ""
        result[p["id"]] = f"^{neg}{_group(incl)}$"
    for p in enabled:
        if p["fallback"]:
            result[p["id"]] = f"^(?!{_group(every_alt)}$)" if every_alt else "^"
    return result


def _image(icon):
    if not icon:
        return None
    if icon["kind"] == "sf":
        return {"systemName": icon["value"]}
    if icon["kind"] == "png":
        return {"base64": icon["value"]}
    return None


def _title(b):
    icon = b.get("icon")
    if icon and icon["kind"] == "emoji":
        return icon["value"] + (" " + b["label"] if b["label"] else "")
    return b["label"]


def compile_action(a, trigger):
    k = a["kind"]
    if k == "none":
        return None
    out = {"trigger": trigger}
    if k == "keyCombo":
        key, mods = keys.parse_combo(a["combo"])
        if mods:
            out.update(action="keyCombo", keycode=keys.KEYCODES[key],
                       modifiers=[keys.MODIFIERS[m] for m in mods])
        else:
            out.update(action="keyPress", keycode=keys.KEYCODES[key])
    elif k == "media":
        out.update(action="hidKey", keycode=keys.MEDIA_KEYS[a["key"]])
    elif k == "shell":
        # Runs exactly the user's text with /bin/sh -c; nothing is interpolated.
        out.update(action="shellScript", executablePath="/bin/sh",
                   shellArguments=["-c", a["command"]])
    elif k == "appleScript":
        out.update(action="appleScript", actionAppleScript={"inline": a["script"]})
    elif k == "openUrl":
        out.update(action="openUrl", url=a["url"])
    return out


WIDGET_TYPES = {"time": "timeButton"}
DEFAULT_SF_PT = 15          # MTMR's hard-coded systemName point size
DEFAULT_ICON_COLOR = "#ffffff"


class Ctx:
    """Effective size settings for one profile + pre-rendered icons."""

    def __init__(self, settings, profile, rendered, warnings):
        self.settings, self.profile = settings, profile
        self.rendered, self.warnings = rendered, warnings

    def pick(self, b, key):
        for src in (b, self.profile, self.settings):
            v = src.get(key) if src else None
            if v not in (None, ""):
                return v
        return None

    def scale_width(self, w):
        s = self.pick({}, "widthScale") or 1
        return max(10, int(round(w * s))) if w else w

    def warn(self, msg):
        if self.warnings is not None and msg not in self.warnings:
            self.warnings.append(msg)


def _sf_job(ctx, b):
    size, color = ctx.pick(b, "iconSize"), ctx.pick(b, "iconColor")
    if size is None and color is None:
        return None
    return (b["icon"]["value"], size or DEFAULT_SF_PT, (color or DEFAULT_ICON_COLOR).lower())


def _sized_b64(ctx, b64, size):
    from . import icons
    try:
        return icons.resize_image(b64, size)
    except icons.IconError as e:
        ctx.warn(f"icon not resized ({e}); using original size")
        return b64


def _image_for(ctx, b):
    icon = b.get("icon")
    if not icon or icon["kind"] == "emoji":
        return None
    if icon["kind"] == "sf":
        job = _sf_job(ctx, b)
        if job:
            png = ctx.rendered.get(job)
            if png:
                return {"base64": png}
            ctx.warn(f"SF Symbol '{icon['value']}' could not be rendered at a custom size/colour; using MTMR's default")
        return {"systemName": icon["value"]}
    size = ctx.pick(b, "iconSize")
    data = _sized_b64(ctx, icon["value"], size) if size else icon["value"]
    return {"base64": _tinted_b64(ctx, data, b.get("iconColor"))}


def _tinted_b64(ctx, b64, color):
    """Only an explicit, button-level icon colour recolours images: themes and
    profile colours apply to SF Symbols, so colourful logos stay intact."""
    if not color:
        return b64
    from . import icons
    try:
        return icons.tint_image(b64, color)
    except icons.IconError as e:
        ctx.warn(f"icon not recoloured ({e})")
        return b64


def combine_match(profile_pattern, item_pattern):
    """AND a preset item's own (unanchored) matchAppId with the profile's."""
    if not item_pattern:
        return profile_pattern
    return "^(?=.*?(?:" + item_pattern + "))" + profile_pattern[1:]


def _raw_item(ctx, b, match):
    item = copy.deepcopy(b["item"])
    if isinstance(item.get("width"), (int, float)) and not isinstance(item.get("width"), bool):
        item["width"] = ctx.scale_width(item["width"])
    size = b.get("iconSize") or ctx.pick({}, "iconSize")
    img = item.get("image")
    if isinstance(img, dict) and "base64" in img and (size or b.get("iconColor")):
        data = _sized_b64(ctx, img["base64"], size) if size else img["base64"]
        item["image"] = {"base64": _tinted_b64(ctx, data, b.get("iconColor"))}
    elif isinstance(img, dict) and "systemName" in img and (size or b.get("iconColor")):
        color = ctx.pick(b, "iconColor") or DEFAULT_ICON_COLOR
        png = ctx.rendered.get((img["systemName"], size or DEFAULT_SF_PT, color.lower()))
        if png:
            item["image"] = {"base64": png}
    item["matchAppId"] = combine_match(match, item.get("matchAppId"))
    return item


def compile_button(b, match, ctx=None):
    ctx = ctx or Ctx({}, {}, {}, None)
    t = b["type"]
    if t == "mtmr":
        return _raw_item(ctx, b, match)
    item = {}
    if t == "button":
        item["type"] = "staticButton"
        item["title"] = _title(b)
    elif t == "volume":
        item["type"] = "volume"
    elif t == "brightness":
        item["type"] = "brightness"
    elif t == "scriptTitle":
        item["type"] = "appleScriptTitledButton" if b["lang"] == "appleScript" else "shellScriptTitledButton"
        item["source"] = {"inline": b["source"]}
        item["refreshInterval"] = b["refreshInterval"]
    elif t == "widget":
        item["type"] = WIDGET_TYPES.get(b["widget"], b["widget"])
        item.update(b.get("params") or {})
    else:  # pragma: no cover - schema guarantees the type
        raise ValueError(t)
    if t != "widget":
        img = _image_for(ctx, b)
        if img:
            item["image"] = img
    if b.get("width"):
        item["width"] = ctx.scale_width(b["width"])
    item["align"] = b["align"]
    if t in ("button", "scriptTitle"):
        item["bordered"] = b["bordered"]
        if b.get("color"):
            item["background"] = b["color"]
        actions = [x for x in (compile_action(b["action"], "singleTap"),
                               compile_action(b["longAction"], "longTap")) if x]
        if actions:
            item["actions"] = actions
    item["matchAppId"] = match
    return item


def _render_jobs(store, patterns):
    jobs = set()
    st = store.get("settings", {})
    for p in store["profiles"]:
        if not p["enabled"] or patterns.get(p["id"]) is None:
            continue
        ctx = Ctx(st, p, {}, None)
        for b in p["buttons"]:
            if b.get("icon") and b["icon"]["kind"] == "sf" and b["type"] != "widget":
                job = _sf_job(ctx, b)
                if job:
                    jobs.add(job)
            if b["type"] == "widget" and b["widget"] == "player":
                for job in _player_icon_jobs(ctx, b):
                    jobs.add(job)
            if b["type"] == "mtmr" and isinstance(b["item"].get("image"), dict) and "systemName" in b["item"]["image"]:
                size = b.get("iconSize") or ctx.pick({}, "iconSize")
                if size or b.get("iconColor"):
                    jobs.add((b["item"]["image"]["systemName"], size or DEFAULT_SF_PT,
                              (ctx.pick(b, "iconColor") or DEFAULT_ICON_COLOR).lower()))
    return jobs


def compile_items(store, overrides=None, warnings=None):
    """Return the list of MTMR item dicts. `store` must be normalised.
    Non-fatal problems (e.g. an icon that could not be resized) are appended
    to `warnings` when given."""
    patterns = profile_patterns(store, overrides)
    rendered = {}
    jobs = _render_jobs(store, patterns)
    if jobs:
        from . import icons
        try:
            rendered = icons.render_sf_many(sorted(jobs))
        except icons.IconError as e:
            if warnings is not None:
                warnings.append(f"SF Symbols not resized: {e}")
    items = []
    for p in store["profiles"]:
        pat = patterns.get(p["id"])
        if not p["enabled"] or pat is None:
            continue
        ctx = Ctx(store.get("settings", {}), p, rendered, warnings)
        for b in p["buttons"]:
            if b["type"] == "widget" and b["widget"] in TAB_WIDGETS:
                items.extend(_tab_items(ctx, b, p, pat, overrides or {}))
            elif b["type"] == "widget" and b["widget"] in CARD_WIDGETS:
                items.extend(_card_items(ctx, b, p, pat, overrides or {}))
            else:
                items.append(compile_button(b, pat, ctx))
    return items


TAB_DEFAULT_WIDTH = {"tabIcons": 40, "tabPreviews": 110}


def tab_browsers(profile, overrides=None):
    """Browsers a profile's tab widget serves: its own browser bundle ids,
    browsers the URL watcher currently routes to it, or (fallback) all."""
    if profile["fallback"]:
        return list(BROWSERS)
    out = [b for b in profile["matchBundleIds"] if b in BROWSERS]
    out += [b for b, pid in (overrides or {}).items() if pid == profile["id"] and b not in out]
    return out


def _tab_items(ctx, b, p, pattern, overrides):
    from . import tabs
    browsers = tab_browsers(p, overrides)
    if not browsers and not p["matchUrlPatterns"]:
        ctx.warn(f"{b['widget']} in '{p['name']}' does nothing: the profile is not bound to a supported browser")
        return []
    width = ctx.scale_width(b.get("width") or TAB_DEFAULT_WIDTH[b["widget"]])
    out = []
    for bid in browsers:
        match = combine_match(pattern, "^" + _escape(bid) + "$")
        for it in tabs.slot_items(bid, b["widget"], b.get("params") or {}, width, b.get("color"), b["align"]):
            it["matchAppId"] = match
            out.append(it)
    return out


PLAYER_ICONS = {"playPause": ("play.fill", "pause.fill"), "like": ("heart", "heart.fill"),
                "next": ("forward.end.fill",), "previous": ("backward.end.fill",),
                "back10": ("gobackward.10",), "forward10": ("goforward.10",)}


def _player_icon_jobs(ctx, b):
    from . import cards
    params = b.get("params") or {}
    control, source = params.get("control", "playPause"), params.get("source", "spotify")
    size = ctx.pick(b, "iconSize") or 16
    color = (ctx.pick(b, "iconColor") or "#ffffff").lower()
    names = PLAYER_ICONS[control]
    if source == "spotify" and control == "like":
        return [("heart.fill", size, "#1ed760")]
    if len(names) == 2:
        on = cards.ACCENT[source] if control == "like" else color
        return [(names[0], size, color), (names[1], size, on.lower())]
    return [(names[0], size, color)]


def _sf(ctx, job):
    from . import icons
    png = ctx.rendered.get(job)
    return png if png else icons.render_sf(*job)


def card_width(ctx, b):
    from . import cards
    params = b.get("params") or {}
    w = b.get("width") or (260 if b["widget"] == "claudeUsage" and params.get("style") == "big"
                           else cards.CARD_WIDTHS.get(b["widget"], 44))
    return ctx.scale_width(w)


def _card_items(ctx, b, p, pattern, overrides):
    """nowPlaying / player / claudeUsage -> MTMR items (see cards.py)."""
    from . import cards, icons
    params = b.get("params") or {}
    kind = b["widget"]
    if kind == "claudeUsage":
        it = cards.usage_item(params.get("style", "bars"), params.get("show", "used"), card_width(ctx, b), b["align"],
                              icons.claude_logo(18), b.get("color"))
        it["matchAppId"] = pattern
        return [it]
    source = params.get("source", "spotify")
    if source == "youtube":
        targets = media_browsers(p, overrides)
        if not targets and not p["matchUrlPatterns"]:
            ctx.warn(f"YouTube {kind} in '{p['name']}' does nothing: bind the profile to a browser, YouTube installed as an app, or a YouTube URL")
            return []
        targets = [(bid, combine_match(pattern, "^" + _escape(bid) + "$")) for bid in targets]
    else:
        targets = [(None, pattern)]
    out = []
    for browser, match in targets:
        if kind == "nowPlaying":
            w = card_width(ctx, b)
            tap = params.get("tap", "playPause")
            play = cards.control_script(source, "playPause", browser)
            open_app = f'tell application id "{cards.APP_IDS[source]}" to activate' if source in cards.APP_IDS else None
            items = cards.np_items(source, w, b["align"], params, b.get("color"),
                                   play if tap == "playPause" else (open_app if tap == "open" else None),
                                   open_app if tap != "none" else None)
        else:
            control = params.get("control", "playPause")
            size = ctx.pick(b, "iconSize") or 16
            color = ctx.pick(b, "iconColor") or "#ffffff"
            names = PLAYER_ICONS[control]
            if source == "spotify" and control == "like":
                # Spotify's AppleScript has no "liked" property: use its own shortcut (needs Accessibility).
                it = {"type": "staticButton", "title": "", "image": {"base64": _sf(ctx, ("heart.fill", size, "#1ed760")) or ""},
                      "actions": [{"trigger": "singleTap", "action": "keyCombo", "keycode": 11, "modifiers": ["option", "shift"]}]}
            elif len(names) == 2:
                j = _player_icon_jobs(ctx, b)
                imgs = [_sf(ctx, j[0]), _sf(ctx, j[1])]
                it = {"type": "appleScriptTitledButton", "source": {"inline": cards.state_script(source, control, browser)},
                      "refreshInterval": 1.0, "image": {"base64": imgs[0]},
                      "alternativeImages": {"a": {"base64": imgs[0]}, "b": {"base64": imgs[1]}},
                      "actions": [{"trigger": "singleTap", "action": "appleScript",
                                   "actionAppleScript": {"inline": cards.control_script(source, control, browser)}}]}
            else:
                it = {"type": "staticButton", "title": "", "image": {"base64": _sf(ctx, _player_icon_jobs(ctx, b)[0])},
                      "actions": [{"trigger": "singleTap", "action": "appleScript",
                                   "actionAppleScript": {"inline": cards.control_script(source, control, browser)}}]}
            it["width"] = ctx.scale_width(b.get("width") or (56 if control == "playPause" else 44))
            it["align"] = b["align"]
            it["bordered"] = b.get("bordered", True)
            if b.get("color"):
                it["background"] = b["color"]
            items = [it]
        for it in items:
            it["matchAppId"] = match
            out.append(it)
    return out


def media_browsers(profile, overrides=None):
    """Browsers (and sites installed as browser apps) a YouTube widget serves."""
    from .cards import PWA_RE
    if profile["fallback"]:
        return list(BROWSERS)
    out = [b for b in profile["matchBundleIds"] if b in BROWSERS or PWA_RE.match(b)]
    out += [b for b, pid in (overrides or {}).items() if pid == profile["id"] and b not in out]
    return out


def card_widgets(store, overrides=None):
    """Cards the agent must keep drawn: [{kind, source, width, style, params, profile, browsers}]."""
    out, seen = [], set()
    st = store.get("settings", {})
    for p in store["profiles"]:
        if not p["enabled"]:
            continue
        ctx = Ctx(st, p, {}, None)
        for b in p["buttons"]:
            if b["type"] != "widget" or b["widget"] not in ("nowPlaying", "claudeUsage"):
                continue
            params = b.get("params") or {}
            w = card_width(ctx, b)
            if b["widget"] == "claudeUsage":
                src, style = "claude", params.get("style", "bars") + "-" + params.get("show", "used")
            else:
                src, style = params.get("source", "spotify"), ""
            key = (b["widget"], src, w, style)
            entry = {"kind": b["widget"], "source": src, "width": w, "style": style, "params": params,
                     "profile": p["id"], "browsers": media_browsers(p, overrides) or (list(BROWSERS) if p["matchUrlPatterns"] else [])}
            if key in seen:
                for e in out:
                    if (e["kind"], e["source"], e["width"], e["style"]) == key:
                        e.setdefault("profiles", {e["profile"]}).add(p["id"])
                        e["browsers"] = sorted(set(e["browsers"]) | set(entry["browsers"]))
                continue
            seen.add(key)
            entry["profiles"] = {p["id"]}
            out.append(entry)
    return out


def tab_widgets(store):
    """{browser bundle id: {"kinds": {...}, "max": n, "capture": bool}} for the URL/tab watcher."""
    out = {}
    for p in store["profiles"]:
        if not p["enabled"]:
            continue
        for b in p["buttons"]:
            if b["type"] == "widget" and b["widget"] in TAB_WIDGETS:
                params = b.get("params") or {}
                browsers = tab_browsers(p) or (list(BROWSERS) if p["matchUrlPatterns"] else [])
                for bid in browsers:
                    w = out.setdefault(bid, {"kinds": set(), "max": 0, "capture": False})
                    w["kinds"].add("icon" if b["widget"] == "tabIcons" else "preview")
                    w["max"] = max(w["max"], int(params.get("maxTabs", 8)))
                    w["capture"] = w["capture"] or bool(params.get("capture"))
    return out


def compile_store(raw_store, overrides=None):
    store = normalize_store(raw_store)
    return compile_items(store, overrides)


def dumps(items):
    return (json.dumps(items, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def resolve_profile(store, bundle_id, url=None, overrides=None):
    """Which profile would MTMR show for this app? (Python-side mirror used
    by the UI and the tests; MTMR itself uses ICU, see regex_check.)"""
    pats = profile_patterns(store, overrides)
    hits = [pid for pid, pat in pats.items() if pat and re.search(pat, bundle_id)]
    return hits


def url_matches(pattern, url):
    if pattern.startswith("re:"):
        return re.search(pattern[3:], url) is not None
    m = re.match(r"^[a-z][a-z0-9+.\-]*://([^/?#]*)([^?#]*)", url.lower())
    if not m:
        return False
    host = m.group(1).rsplit("@", 1)[-1]
    path = m.group(2) or "/"
    phost, _, ppath = pattern.partition("/")
    if phost.startswith("*."):
        phost = phost[2:]
    host_only = host.split(":")[0] if ":" not in phost else host
    if not (host_only == phost or host_only.endswith("." + phost)):
        return False
    return path.startswith("/" + ppath) if ppath else True


def url_profile_for(store, url):
    for p in store["profiles"]:
        if p["enabled"] and not p["fallback"]:
            if any(url_matches(pat, url) for pat in p["matchUrlPatterns"]):
                return p["id"]
    return None


def estimate_width(b):
    """Approximate width in points, used by the UI preview only."""
    if b.get("width"):
        return b["width"]
    t = b["type"]
    if t == "mtmr":
        w = b["item"].get("width")
        return w if isinstance(w, (int, float)) and not isinstance(w, bool) else 60
    if t in ("volume", "brightness"):
        return 180
    if t == "widget":
        return {"escape": 64, "time": 70, "music": 160, "network": 80}.get(b["widget"], 50)
    text = _title(b) if t == "button" else "…"
    return max(44, 16 + 8 * len(text) + (22 if b.get("icon") and b["icon"]["kind"] != "emoji" else 0))
