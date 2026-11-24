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
from .schema import normalize_store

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
    return {"base64": _sized_b64(ctx, icon["value"], size) if size else icon["value"]}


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
    if size and isinstance(img, dict):
        if "base64" in img:
            item["image"] = {"base64": _sized_b64(ctx, img["base64"], size)}
        elif "systemName" in img:
            color = ctx.pick(b, "iconColor") or DEFAULT_ICON_COLOR
            png = ctx.rendered.get((img["systemName"], size, color.lower()))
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
            if b["type"] == "mtmr" and isinstance(b["item"].get("image"), dict) and "systemName" in b["item"]["image"]:
                size = b.get("iconSize") or ctx.pick({}, "iconSize")
                if size:
                    jobs.add((b["item"]["image"]["systemName"], size,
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
            items.append(compile_button(b, pat, ctx))
    return items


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
