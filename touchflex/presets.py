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


# ---------------------------------------------------------------- elements
# The presets broken into single elements (buttons and widgets) you add one at
# a time. Only a small index is kept in memory; an element's item (and its
# image) is re-resolved from the vendored preset file when it is needed.

from .schema import RAW_BUTTON_TYPES  # noqa: E402  (schema does not import presets)

_elements = {"list": None, "by_id": None}
_LIVE_TYPES = {"appleScriptTitledButton", "shellScriptTitledButton"}


def _resolved_walk(preset_id):
    """[(index, resolved item)] for every item of a preset (group children too)."""
    meta, items = load_items(preset_id)
    files = _files_in(_author_dir(meta["file"]))
    out = []
    for i, it in enumerate(_walk_items(items)):
        r = resolve_item(it, files, [])
        if r is not None:
            r.pop("matchAppId", None)  # the preset author's app binding; your profile decides
            img = it.get("image")
            if isinstance(img, dict) and isinstance(img.get("filePath"), str):
                r["__hint"] = os.path.splitext(os.path.basename(img["filePath"]))[0]
            out.append((i, r))
    return meta, out


def _element_name(it):
    """A readable name for an untitled preset button (its image file name,
    the app its script talks to, the URL host, the key...)."""
    t = it.get("type")
    title = it.get("title")
    if isinstance(title, str) and title.strip():
        return title.strip()[:40]
    if t in _LIVE_TYPES:
        src = (it.get("source") or {}).get("inline") if isinstance(it.get("source"), dict) else None
        what = ""
        if isinstance(src, str) and src.strip():
            m = re.search(r'tell application (?:id )?"([^"]+)"', src)
            if m:
                what = m.group(1)
            else:
                line = next((ln.strip() for ln in src.splitlines() if ln.strip() and not ln.strip().startswith(("#", "--"))), "")
                what = line[:28]
        elif isinstance(it.get("source"), dict) and it["source"].get("filePath"):
            what = os.path.basename(str(it["source"]["filePath"]))
        return (("live AppleScript" if t.startswith("apple") else "live shell") + (f" · {what}" if what else ""))[:40]
    if t != "staticButton":
        return FRIENDLY.get(t, t)[:40]
    hint = it.get("__hint")
    if hint and not re.fullmatch(r"(?i)(icon|image|img|button|untitled)?[-_ ]?\d*", hint):
        return re.sub(r"[-_]+", " ", hint)[:40]
    acts = [a for a in it.get("actions") or [] if isinstance(a, dict)] or [it]
    for a in acts:
        kind = a.get("action")
        if kind == "openUrl" and isinstance(a.get("url"), str):
            m = re.match(r"^[a-z]+://(?:www\.)?([^/?#]+)", a["url"])
            return ("open " + (m.group(1) if m else a["url"]))[:40]
        src = a.get("actionAppleScript") or it.get("actionAppleScript")
        if kind == "appleScript" and isinstance(src, dict) and isinstance(src.get("inline"), str):
            m = re.search(r'tell application (?:id )?"([^"]+)"', src["inline"])
            return ("AppleScript · " + (m.group(1) if m else src["inline"].strip().splitlines()[0][:24]))[:40]
        if kind == "shellScript":
            args = a.get("shellArguments") or []
            cmd = " ".join(str(x) for x in args if x != "-c")[:30] or str(a.get("executablePath", ""))
            return ("shell · " + cmd)[:40]
        if kind in ("keyPress", "keyCombo", "hidKey"):
            return f"key {a.get('keycode', '')}".strip()
    return "button"


def element_kind(item):
    return "button" if item.get("type") in RAW_BUTTON_TYPES else "widget"


def _flags(item):
    a = analyse([item])
    return {"shell": a["shell"], "appleScript": a["appleScript"], "openUrl": a["openUrl"],
            "network": a["network"], "apiKey": a["apiKey"]}


def _thumb(item):
    img = item.get("image")
    if isinstance(img, dict):
        if "systemName" in img:
            return "sf:" + str(img["systemName"])
        if "base64" in img:
            return "img"
    return None


def _elements_cache_path():
    from .paths import home_dir
    return os.path.join(home_dir(), "cache", "preset-elements.json")


def _library_stamp():
    """Changes whenever a vendored preset file or this module changes."""
    import hashlib
    h = hashlib.sha1(str(os.path.getmtime(__file__)).encode())
    for dirpath, dirs, files in os.walk(ROOT):
        dirs.sort()
        for f in sorted(files):
            st = os.stat(os.path.join(dirpath, f))
            h.update(f"{dirpath}/{f}:{st.st_size}:{int(st.st_mtime)}".encode())
    return h.hexdigest()


def list_elements(refresh=False):
    """Unique elements across all presets (identical ones listed once, with
    every preset that has them). Cached on disk: building it parses every
    preset (a few seconds), reading the cache takes milliseconds."""
    if _elements["list"] is not None and not refresh:
        return _elements["list"]
    stamp = _library_stamp()
    try:
        with open(_elements_cache_path(), encoding="utf-8") as f:
            cached = json.load(f)
        if cached.get("stamp") == stamp and not refresh:
            _elements.update(list=cached["list"], by_id={k: tuple(v) for k, v in cached["by_id"].items()})
            return _elements["list"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    import hashlib
    out, by_sig, by_id = [], {}, {}
    for p in list_presets():
        if p.get("error"):
            continue
        try:
            meta, walked = _resolved_walk(p["id"])
        except (ValueError, OSError):
            continue
        for i, it in walked:
            name = _element_name(it)
            it.pop("__hint", None)
            sig = hashlib.sha1(json.dumps(it, sort_keys=True).encode()).hexdigest()
            if sig in by_sig:
                e = by_sig[sig]
                if p["name"] not in e["presets"]:
                    e["presets"].append(p["name"])
                continue
            eid = f"{p['id']}:{i}"
            t = it.get("type")
            title = it.get("title") if isinstance(it.get("title"), str) else ""
            e = {"id": eid, "name": name, "type": t, "kind": element_kind(it),
                 "live": t in _LIVE_TYPES, "title": title.strip()[:40], "thumb": _thumb(it),
                 "presets": [p["name"]], "flags": _flags(it),
                 "count": len(it.get("items") or []) if t == "group" else None}
            by_sig[sig] = e
            by_id[eid] = (p["id"], i)
            out.append(e)
    # most widely used first; bare single characters (calculator keys) last
    out.sort(key=lambda e: (-len(e["presets"]), len(e["name"]) <= 1, e["name"] in ("button", ""), e["name"].lower()))
    _elements.update(list=out, by_id=by_id)
    try:
        path = _elements_cache_path()
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"stamp": stamp, "list": out, "by_id": by_id}, f)
        os.replace(path + ".tmp", path)
    except OSError:
        pass
    return out


def element_item(eid):
    """-> resolved MTMR item for an element id (raises KeyError)."""
    if _elements["by_id"] is None:
        list_elements()
    pid, idx = _elements["by_id"][eid]
    _, walked = _resolved_walk(pid)
    for i, it in walked:
        if i == idx:
            it.pop("__hint", None)
            return it
    raise KeyError(eid)


def element_button(eid):
    it = element_item(eid)
    align = it.get("align") if it.get("align") in ("left", "center", "right") else "center"
    name = next((e["name"] for e in list_elements() if e["id"] == eid), describe_item(it))
    return {"type": "mtmr", "label": name[:40], "align": align, "item": it,
            "note": f"from MTMR-presets ({eid.split(':')[0]})"}


def element_image(eid):
    """PNG/JPEG bytes of the element's image, or None."""
    img = element_item(eid).get("image")
    if isinstance(img, dict) and "base64" in img:
        try:
            return base64.b64decode(img["base64"])
        except ValueError:
            return None
    return None
