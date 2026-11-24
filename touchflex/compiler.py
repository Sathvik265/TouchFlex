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


def compile_button(b, match):
    t = b["type"]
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
    else:  # pragma: no cover - schema guarantees the type
        raise ValueError(t)
    img = _image(b.get("icon"))
    if img and t != "widget":
        item["image"] = img
    if b.get("width"):
        item["width"] = b["width"]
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


def compile_items(store, overrides=None):
    """Return the list of MTMR item dicts. `store` must be normalised."""
    patterns = profile_patterns(store, overrides)
    items = []
    for p in store["profiles"]:
        pat = patterns.get(p["id"])
        if not p["enabled"] or pat is None:
            continue
        for b in p["buttons"]:
            items.append(compile_button(b, pat))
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
    if t in ("volume", "brightness"):
        return 180
    if t == "widget":
        return {"escape": 64, "time": 70, "music": 160, "network": 80}.get(b["widget"], 50)
    text = _title(b) if t == "button" else "…"
    return max(44, 16 + 8 * len(text) + (22 if b.get("icon") and b["icon"]["kind"] != "emoji" else 0))
