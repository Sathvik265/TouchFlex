"""The community preset library (vendored from github.com/Toxblh/MTMR-presets,
public-domain / Unlicense; see presets/LICENSE and presets/UPSTREAM_COMMIT).

Presets are imported as *raw MTMR items* (button type "mtmr") so nothing is
lost, after these fix-ups:
  * image `filePath`s that point to the author's machine (e.g.
    ~/Pictures/mtmr/esc.png) are looked up by file name inside the preset's
    folder and embedded as base64; if not found the image is dropped;
  * script `filePath`s are inlined when the file is a text script, or pointed
    at the vendored copy (compiled .scpt); missing ones are reported;
  * items of unknown type (typos like "detele") are dropped and reported;
  * every preset is analysed for shell/AppleScript, network widgets and API
    keys so the UI can warn before you enable it. Imported profiles start
    DISABLED - third-party scripts only run after you review and enable them.
"""
import base64
import copy
import json
import os
import re
import struct

from . import lenient_json
from .mtmr import VALID_TYPES, validate_items

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "presets")
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".gif", ".tiff", ".tif", ".icns")
TEXT_SCRIPT_MAX = 200_000
NETWORK_TYPES = {"weather", "yandexWeather", "currency"}


# ---------------------------------------------------------------- helpers

def image_size(path):
    """(w, h) for PNG/JPEG/GIF without third-party libraries, else None."""
    try:
        with open(path, "rb") as f:
            head = f.read(26)
            if head[:8] == b"\x89PNG\r\n\x1a\n":
                return struct.unpack(">II", head[16:24])
            if head[:6] in (b"GIF87a", b"GIF89a"):
                return struct.unpack("<HH", head[6:10])
            if head[:2] == b"\xff\xd8":
                f.seek(2)
                while True:
                    m = f.read(4)
                    if len(m) < 4 or m[0] != 0xFF:
                        return None
                    seg = struct.unpack(">H", m[2:4])[0]
                    if m[1] in (0xC0, 0xC1, 0xC2):
                        d = f.read(5)
                        h, w = struct.unpack(">HH", d[1:5])
                        return (w, h)
                    f.seek(seg - 2, 1)
    except (OSError, struct.error):
        return None
    return None


def _slug(text):
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return (s or "preset")[:56]


def _author_dir(rel):
    parts = rel.split("/")
    return parts[0] if len(parts) > 1 else ""


def _files_in(author):
    base = os.path.join(ROOT, author) if author else ROOT
    out = {}
    for dirpath, _, files in os.walk(base):
        if not author and dirpath != ROOT:
            continue
        for f in files:
            out.setdefault(f.lower(), os.path.join(dirpath, f))
    return out


# ---------------------------------------------------------------- listing

_cache = {"list": None}


def list_presets(refresh=False):
    if _cache["list"] is not None and not refresh:
        return _cache["list"]
    found, used_ids = [], set()
    for dirpath, dirs, files in os.walk(ROOT):
        dirs.sort()
        for f in sorted(files):
            if not f.lower().endswith(".json") or f.startswith("package"):
                continue
            path = os.path.join(dirpath, f)
            rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
            author = _author_dir(rel) or "MTMR-presets"
            base = _slug(author if f.lower() in ("items.json",) or _slug(f[:-5]) == _slug(author)
                         else f"{author}-{f[:-5]}")
            pid, n = base, 2
            while pid in used_ids:
                pid, n = f"{base}-{n}", n + 1
            used_ids.add(pid)
            entry = {"id": pid, "author": author, "file": rel,
                     "name": author if pid == _slug(author) else f"{author} · {f[:-5]}"}
            try:
                with open(path, encoding="utf-8", errors="replace") as fh:
                    items = lenient_json.loads(fh.read())
                if not isinstance(items, list):
                    raise ValueError("not an array of items")
                entry.update(analyse(items))
            except ValueError as e:
                entry["error"] = f"cannot parse: {str(e)[:120]}"
            entry["screenshot"] = _screenshot(os.path.dirname(rel), f[:-5])
            found.append(entry)
    _cache["list"] = found
    return found


def _screenshot(rel_dir, stem):
    """Pick a Touch-Bar-shaped image (very wide) next to the preset."""
    base = os.path.join(ROOT, rel_dir)
    best = None
    for dirpath, _, files in os.walk(base):
        if not rel_dir and dirpath != ROOT:
            continue
        for f in files:
            if not f.lower().endswith(IMAGE_EXT[:3]):
                continue
            p = os.path.join(dirpath, f)
            wh = image_size(p)
            if not wh or wh[1] == 0 or wh[0] / wh[1] < 6:
                continue
            score = (stem.lower() in f.lower(), wh[0])
            if best is None or score > best[0]:
                best = (score, os.path.relpath(p, ROOT).replace(os.sep, "/"))
    return best[1] if best else None


def _walk_items(items):
    for it in items:
        if isinstance(it, dict):
            yield it
            if it.get("type") == "group" and isinstance(it.get("items"), list):
                yield from _walk_items(it["items"])


def analyse(items):
    info = {"items": 0, "types": [], "shell": 0, "appleScript": 0, "openUrl": 0,
            "network": [], "apiKey": False, "unknownTypes": [], "externalFiles": 0}
    types = set()
    for it in _walk_items(items):
        info["items"] += 1
        t = it.get("type")
        types.add(str(t))
        if t not in VALID_TYPES:
            info["unknownTypes"].append(str(t))
        if t == "shellScriptTitledButton" or it.get("action") == "shellScript" or it.get("longAction") == "shellScript" or "sourceBash" in it:
            info["shell"] += 1
        if t == "appleScriptTitledButton" or it.get("action") == "appleScript" or it.get("longAction") == "appleScript" or "sourceApple" in it:
            info["appleScript"] += 1
            if "do shell script" in json.dumps(it):
                info["shell"] += 1
        for a in it.get("actions") or []:
            if isinstance(a, dict):
                info["shell"] += a.get("action") == "shellScript"
                info["appleScript"] += a.get("action") == "appleScript"
                info["openUrl"] += a.get("action") == "openUrl"
        info["openUrl"] += (it.get("action") == "openUrl") + (it.get("longAction") == "openUrl")
        if t in NETWORK_TYPES:
            info["network"].append(t)
        if it.get("api_key"):
            info["apiKey"] = True
        info["externalFiles"] += json.dumps(it).count('"filePath"')
    info["types"] = sorted(types)
    info["network"] = sorted(set(info["network"]))
    info["unknownTypes"] = sorted(set(info["unknownTypes"]))
    return info


def get(preset_id):
    for p in list_presets():
        if p["id"] == preset_id:
            return p
    raise KeyError(preset_id)


# ---------------------------------------------------------------- import

def _resolve_source(src, files, warnings, what, kind):
    """kind: 'image' | 'script'. Returns a fixed Source dict or None to drop."""
    if not isinstance(src, dict) or "filePath" not in src:
        return src
    fp = str(src.get("filePath"))
    hit = files.get(os.path.basename(fp).lower())
    if kind == "image":
        if hit and hit.lower().endswith(IMAGE_EXT):
            with open(hit, "rb") as f:
                return {"base64": base64.b64encode(f.read()).decode()}
        warnings.append(f"{what}: image {fp} is not in the preset; image removed")
        return None
    if hit:
        with open(hit, "rb") as f:
            data = f.read(TEXT_SCRIPT_MAX + 1)
        if not hit.lower().endswith(".scpt") and len(data) <= TEXT_SCRIPT_MAX:
            try:
                return {"inline": data.decode("utf-8")}
            except UnicodeDecodeError:
                pass
        return {"filePath": hit}
    warnings.append(f"{what}: script {fp} is not in the preset; this action will not work")
    return src


def resolve_item(item, files, warnings, label="item"):
    if not isinstance(item, dict):
        return None
    it = copy.deepcopy(item)
    t = it.get("type")
    if t not in VALID_TYPES:
        warnings.append(f"{label}: dropped unknown item type {t!r}")
        return None
    what = f"{label} ({it.get('title') or t})"
    if "image" in it:
        fixed = _resolve_source(it["image"], files, warnings, what, "image")
        if fixed is None:
            del it["image"]
        else:
            it["image"] = fixed
    if isinstance(it.get("alternativeImages"), dict):
        for k in list(it["alternativeImages"]):
            fixed = _resolve_source(it["alternativeImages"][k], files, warnings, what, "image")
            if fixed is None:
                del it["alternativeImages"][k]
            else:
                it["alternativeImages"][k] = fixed
    for key in ("source", "actionAppleScript", "longActionAppleScript", "sourceApple", "sourceBash"):
        if key in it:
            it[key] = _resolve_source(it[key], files, warnings, what, "script")
    for a in it.get("actions") or []:
        if isinstance(a, dict) and "actionAppleScript" in a:
            a["actionAppleScript"] = _resolve_source(a["actionAppleScript"], files, warnings, what, "script")
    for key in ("executablePath", "longExecutablePath"):
        p = it.get(key)
        if isinstance(p, str) and not os.path.exists(os.path.expanduser(p)):
            hit = files.get(os.path.basename(p).lower())
            if hit:
                it[key] = hit
            else:
                warnings.append(f"{what}: program {p} does not exist on this Mac")
    if t == "group":
        inner = [resolve_item(x, files, warnings, f"{label} > group") for x in it.get("items") or []]
        it["items"] = [x for x in inner if x is not None]
    if "matchAppId" in it:
        try:
            re.compile(str(it["matchAppId"]))
            if not isinstance(it["matchAppId"], str):
                raise re.error("not a string")
        except re.error:
            warnings.append(f"{what}: removed invalid matchAppId")
            del it["matchAppId"]
    problems = validate_items([it])
    if problems:
        warnings.append(f"{what}: dropped, MTMR would reject it ({problems[0]})")
        return None
    return it


FRIENDLY = {
    "staticButton": "button", "appleScriptTitledButton": "AppleScript button",
    "shellScriptTitledButton": "shell button", "timeButton": "clock", "exitTouchbar": "close MTMR",
    "close": "close group", "group": "group", "escape": "esc", "brightnessDown": "brightness −",
    "brightnessUp": "brightness +", "volumeDown": "volume −", "volumeUp": "volume +",
    "brightness": "brightness slider", "volume": "volume slider", "play": "play/pause",
    "illuminationUp": "keyboard light +", "illuminationDown": "keyboard light −",
    "dnd": "Do Not Disturb", "inputsource": "input source", "displaySleep": "display sleep",
    "yandexWeather": "Yandex weather", "nightShift": "Night Shift", "darkMode": "dark mode",
}


def describe_item(it):
    t = it.get("type")
    title = it.get("title")
    if isinstance(title, str) and title.strip():
        return title.strip()[:40]
    return FRIENDLY.get(t, t)[:40]


def items_to_buttons(items, files, warnings):
    buttons = []
    for i, raw in enumerate(items):
        it = resolve_item(raw, files, warnings, f"item {i + 1}")
        if it is None:
            continue
        b = {"id": f"b{len(buttons) + 1}", "type": "mtmr", "label": describe_item(it),
             "align": it.get("align", "center") if it.get("align") in ("left", "center", "right") else "center",
             "item": it}
        buttons.append(b)
    return buttons


def load_items(preset_id):
    p = get(preset_id)
    if p.get("error"):
        raise ValueError(f"preset {preset_id} {p['error']}")
    with open(os.path.join(ROOT, p["file"]), encoding="utf-8", errors="replace") as fh:
        return p, lenient_json.loads(fh.read())


def to_profile(preset_id, profile_id=None):
    """Convert a preset into a (disabled) TouchFlex profile.
    Returns (profile_dict, warnings)."""
    p, items = load_items(preset_id)
    warnings = []
    files = _files_in(_author_dir(p["file"]))
    buttons = items_to_buttons(items, files, warnings)
    prof = {"id": profile_id or f"preset-{p['id']}"[:64], "name": f"{p['name']} (preset)"[:60],
            "enabled": False, "fallback": False, "matchBundleIds": [], "matchUrlPatterns": [],
            "source": f"MTMR-presets/{p['file']}", "buttons": buttons}
    return prof, warnings


def items_json_to_profile(items, profile_id, name, base_dir=None):
    """Your own items.json (or any MTMR preset file) -> profile."""
    warnings = []
    files = {}
    if base_dir and os.path.isdir(base_dir):
        for f in os.listdir(base_dir):
            files.setdefault(f.lower(), os.path.join(base_dir, f))
    prof = {"id": profile_id, "name": name, "enabled": True, "fallback": False,
            "matchBundleIds": [], "matchUrlPatterns": [],
            "buttons": items_to_buttons(items, files, warnings)}
    return prof, warnings
