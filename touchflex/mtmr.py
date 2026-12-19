"""Everything that touches MTMR's files.

Why the write is "validate a temp file, then overwrite in place" and not
"temp file + rename":
  MTMR watches items.json with DispatchSource.makeFileSystemObjectSource on a
  file descriptor opened once at launch (AppDelegate.reloadOnDefaultConfig-
  Changed, eventMask .write). rename() swaps the inode, so MTMR would keep
  watching the old, unlinked file and never reload again until restarted.
  So we (1) build and fully validate the new content in ~/.touchflex/tmp,
  (2) fsync it, (3) keep a copy of the previous items.json, and only then
  (4) overwrite items.json in place with a single pwrite + ftruncate.
  MTMR 0.28 coalesces watcher events for 150 ms (scheduleReload) and shows a
  "bad preset" button instead of crashing if it ever reads a partial file,
  and the next watcher event reloads the complete file.
"""
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import time

from .paths import home_dir, items_path, mtmr_app_path

MIN_VERSION = (0, 28)

VALID_TYPES = {
    "staticButton", "appleScriptTitledButton", "shellScriptTitledButton",
    "timeButton", "battery", "cpu", "codexToday", "codexQuota", "dock",
    "volume", "brightness", "weather", "yandexWeather", "currency",
    "inputsource", "music", "group", "nightShift", "dnd", "pomodoro",
    "network", "darkMode", "swipe", "upnext",
    # SupportedTypesHolder / TouchBarController registrations
    "escape", "delete", "brightnessUp", "brightnessDown", "illuminationUp",
    "illuminationDown", "volumeDown", "volumeUp", "mute", "previous", "play",
    "next", "sleep", "displaySleep", "exitTouchbar", "close",
}
VALID_ACTIONS = {"hidKey", "keyPress", "keyCombo", "appleScript", "shellScript", "openUrl"}
VALID_TRIGGERS = {"singleTap", "doubleTap", "tripleTap", "longTap"}
VALID_MODIFIERS = {"command", "option", "alternate", "control", "shift"}
SOURCE_KEYS = {"filePath", "base64", "inline", "systemName"}


# --------------------------------------------------------------------------
# MTMR version

def parse_version(s):
    nums = re.findall(r"\d+", s or "")
    return tuple(int(n) for n in nums[:3]) if nums else None


def embedded_version():
    """MTMR's version when it is built into TouchFlex.app (the app sets
    TOUCHFLEX_MTMR_EMBEDDED for its engine), else None."""
    return os.environ.get("TOUCHFLEX_MTMR_EMBEDDED") or None


def installed_version():
    if embedded_version():
        return embedded_version()
    app = mtmr_app_path()
    try:
        with open(os.path.join(app, "Contents", "Info.plist"), "rb") as f:
            return plistlib.load(f).get("CFBundleShortVersionString")
    except (OSError, plistlib.InvalidFileException):
        return None


def mtmr_running():
    if embedded_version():
        return True   # MTMR is the app that started this engine
    try:
        r = subprocess.run(["/usr/bin/pgrep", "-x", "MTMR"], capture_output=True, timeout=3)
        return r.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return None


def status():
    v = installed_version()
    pv = parse_version(v)
    p = items_path()
    return {
        "mtmrVersion": v,
        "mtmrSupported": bool(pv and pv[:2] >= MIN_VERSION),
        "mtmrRunning": mtmr_running(),
        "mtmrBuiltIn": bool(embedded_version()),
        "itemsPath": p,
        "itemsExists": os.path.exists(p),
        "originalBackup": os.path.exists(original_backup_path()),
    }


# --------------------------------------------------------------------------
# Regex validation (MTMR compiles matchAppId with NSRegularExpression + try!)

def icu_check(patterns):
    """Return {pattern: bool} using NSRegularExpression through JXA.
    Returns None when not on macOS / osascript unavailable."""
    if sys.platform != "darwin" or not os.path.exists("/usr/bin/osascript"):
        return None
    script = (
        "ObjC.import('Foundation');"
        "function run(argv){var out=[];"
        "for (var i=0;i<argv.length;i++){var e=Ref();"
        "var r=$.NSRegularExpression.regularExpressionWithPatternOptionsError(argv[i],0,e);"
        "out.push(r.isNil()?'0':'1');}return out.join('');}"
    )
    pats = list(patterns)
    if not pats:
        return {}
    try:
        r = subprocess.run(["/usr/bin/osascript", "-l", "JavaScript", "-e", script, "--", *pats],
                           capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        return None
    flags = r.stdout.strip()
    if r.returncode != 0 or len(flags) != len(pats):
        return None
    return {p: f == "1" for p, f in zip(pats, flags)}


_ICU_OK = set()  # patterns NSRegularExpression already accepted (switching presets re-uses them)


def regex_check(patterns, require_icu=False):
    """Raise ValueError if any pattern would not compile in MTMR."""
    pats = sorted(set(patterns))
    for p in pats:
        try:
            re.compile(p)
        except re.error as e:
            raise ValueError(f"invalid regex {p!r}: {e}")
    pats = [p for p in pats if p not in _ICU_OK]
    if not pats:
        return True
    icu = icu_check(pats)
    if icu is None:
        if require_icu:
            raise ValueError("could not verify regexes with ICU (osascript unavailable)")
        return False
    bad = [p for p, ok in icu.items() if not ok]
    if bad:
        raise ValueError(f"regex rejected by NSRegularExpression: {bad}")
    _ICU_OK.update(icu)
    return True


# --------------------------------------------------------------------------
# Output validation, mirroring MTMR 0.28 ItemsParsing.swift

def _check_source(src, path, problems):
    if not isinstance(src, dict) or not (set(src) & SOURCE_KEYS) or set(src) - SOURCE_KEYS:
        problems.append(f"{path}: must be an object with one of {sorted(SOURCE_KEYS)}")
        return
    for k, v in src.items():
        if not isinstance(v, str):
            problems.append(f"{path}.{k}: must be a string")


def _check_action(a, path, problems):
    if not isinstance(a, dict):
        problems.append(f"{path}: must be an object")
        return
    if a.get("trigger") not in VALID_TRIGGERS:
        problems.append(f"{path}.trigger: invalid")
    act = a.get("action")
    if act is None:
        return
    if act not in VALID_ACTIONS:
        problems.append(f"{path}.action: unknown {act!r}")
        return
    if act in ("hidKey", "keyPress", "keyCombo"):
        kc = a.get("keycode")
        if not isinstance(kc, int) or isinstance(kc, bool) or not (0 <= kc <= 0xFFFF):
            problems.append(f"{path}.keycode: must be an integer")
    if act == "keyCombo":
        mods = a.get("modifiers", [])
        if not isinstance(mods, list) or any(m not in VALID_MODIFIERS for m in mods):
            problems.append(f"{path}.modifiers: invalid")
    if act == "appleScript":
        _check_source(a.get("actionAppleScript"), f"{path}.actionAppleScript", problems)
    if act == "shellScript":
        if not isinstance(a.get("executablePath"), str):
            problems.append(f"{path}.executablePath: required")
        args = a.get("shellArguments", [])
        if not isinstance(args, list) or any(not isinstance(x, str) for x in args):
            problems.append(f"{path}.shellArguments: must be a list of strings")
    if act == "openUrl" and not isinstance(a.get("url"), str):
        problems.append(f"{path}.url: required")


def _check_scrubber(it, path, problems):
    """TouchFlex's slider (app/mtmr_scrubber.swift) on an appleScriptTitledButton;
    MTMR's decoder ignores the key, the built-in MTMR draws it."""
    sc = it["touchflexScrubber"]
    if it.get("type") != "appleScriptTitledButton" or not isinstance(sc, dict):
        problems.append(f"{path}: must be an object on an appleScriptTitledButton")
        return
    mode = sc.get("mode")
    if mode not in ("timeline", "jog"):
        problems.append(f"{path}.mode: must be timeline or jog")
    if mode == "timeline":
        for k in ("read", "seek"):
            _check_source(sc.get(k), f"{path}.{k}", problems)
        if "%POSITION%" not in str((sc.get("seek") or {}).get("inline", "")):
            problems.append(f"{path}.seek: must contain %POSITION%")
    if mode == "jog":
        codes = sc.get("keycodes")
        if not (isinstance(codes, list) and len(codes) == 2
                and all(isinstance(c, int) and not isinstance(c, bool) and 0 <= c <= 0xFF for c in codes)):
            problems.append(f"{path}.keycodes: must be two key codes")
    for k in ("refreshInterval", "stepWidth"):
        if k in sc and (not isinstance(sc[k], (int, float)) or isinstance(sc[k], bool)):
            problems.append(f"{path}.{k}: must be a number")


def validate_items(items, prefix="items"):
    """Return a list of problems ([] = MTMR 0.28 will decode it)."""
    problems = []
    if not isinstance(items, list):
        return [f"{prefix}: must be an array"]
    for i, it in enumerate(items):
        p = f"{prefix}[{i}]"
        if not isinstance(it, dict):
            problems.append(f"{p}: must be an object")
            continue
        t = it.get("type")
        if t not in VALID_TYPES:
            problems.append(f"{p}.type: unknown {t!r}")
            continue
        if t == "staticButton" and not isinstance(it.get("title"), str):
            problems.append(f"{p}.title: staticButton requires a title string")
        if t in ("appleScriptTitledButton", "shellScriptTitledButton"):
            _check_source(it.get("source"), f"{p}.source", problems)
        if t == "group":
            problems.extend(validate_items(it.get("items"), f"{p}.items"))
        if t == "swipe":
            if not isinstance(it.get("direction"), str):
                problems.append(f"{p}.direction: swipe requires a direction")
            if not isinstance(it.get("fingers"), int) or isinstance(it.get("fingers"), bool):
                problems.append(f"{p}.fingers: swipe requires an integer")
            for k in ("sourceApple", "sourceBash"):
                if k in it:
                    _check_source(it[k], f"{p}.{k}", problems)
        if "alternativeImages" in it:
            if not isinstance(it["alternativeImages"], dict):
                problems.append(f"{p}.alternativeImages: must be an object")
            else:
                for k, v in it["alternativeImages"].items():
                    _check_source(v, f"{p}.alternativeImages.{k}", problems)
        if "touchflexScrubber" in it:
            _check_scrubber(it, f"{p}.touchflexScrubber", problems)
        for k in ("longActionAppleScript",):
            if it.get("longAction") == "appleScript":
                _check_source(it.get(k), f"{p}.{k}", problems)
        if it.get("action") == "appleScript":
            _check_source(it.get("actionAppleScript"), f"{p}.actionAppleScript", problems)
        for k in ("action", "longAction"):
            if k in it and it[k] not in VALID_ACTIONS:
                problems.append(f"{p}.{k}: unknown {it[k]!r}")
        if it.get("action") in ("hidKey", "keyPress", "keyCombo") and not isinstance(it.get("keycode"), int):
            problems.append(f"{p}.keycode: required")
        if it.get("action") == "shellScript" and not isinstance(it.get("executablePath"), str):
            problems.append(f"{p}.executablePath: required")
        if it.get("action") == "openUrl" and not isinstance(it.get("url"), str):
            problems.append(f"{p}.url: required")
        if "refreshInterval" in it and (not isinstance(it["refreshInterval"], (int, float)) or isinstance(it["refreshInterval"], bool)):
            problems.append(f"{p}.refreshInterval: must be a number")
        if "width" in it and (not isinstance(it["width"], (int, float)) or isinstance(it["width"], bool)):
            problems.append(f"{p}.width: must be a number")
        if "align" in it and it["align"] not in ("left", "center", "right"):
            problems.append(f"{p}.align: invalid")
        if "bordered" in it and not isinstance(it["bordered"], bool):
            problems.append(f"{p}.bordered: must be boolean")
        if "background" in it and not re.fullmatch(r"#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})", str(it["background"])):
            problems.append(f"{p}.background: invalid hex colour")
        if "title" in it and not isinstance(it["title"], str):
            problems.append(f"{p}.title: must be a string")
        if "image" in it:
            _check_source(it["image"], f"{p}.image", problems)
        if "matchAppId" in it and not isinstance(it["matchAppId"], str):
            problems.append(f"{p}.matchAppId: must be a string")
        if "actions" in it:
            if not isinstance(it["actions"], list):
                problems.append(f"{p}.actions: must be a list")
            else:
                for j, a in enumerate(it["actions"]):
                    _check_action(a, f"{p}.actions[{j}]", problems)
    return problems


def parser_path():
    return os.environ.get("TOUCHFLEX_MTMR_PARSE") or os.path.join(home_dir(), "bin", "mtmr-parse")


def mtmr_parser_check(path):
    """Run MTMR's real parser (tools/build-mtmr-validator.sh) if built.
    Returns (None, reason) when unavailable, else (bool, output)."""
    exe = parser_path()
    if not os.access(exe, os.X_OK):
        return None, "mtmr-parse not built"
    try:
        r = subprocess.run([exe, path], capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, str(e)
    return r.returncode == 0, (r.stdout + r.stderr).strip()[-500:]


# --------------------------------------------------------------------------
# Backup / write / restore

def backup_dir():
    return os.path.join(home_dir(), "backup")


def original_backup_path():
    return os.path.join(backup_dir(), "original-items.json")


def _sha(data):
    import hashlib
    return hashlib.sha256(data).hexdigest()


def _last_written_path():
    return os.path.join(backup_dir(), "last-written.sha256")


def ensure_original_backup():
    """Keep ~/.touchflex/backup/original-items.json = your plain MTMR config.

    Saved before TouchFlex first writes items.json. Later, if items.json holds
    something TouchFlex did not write (you edited MTMR's config while
    TouchFlex was quit, or used MTMR's own Customizer), that becomes the new
    original, so quitting TouchFlex restores *that* and nothing is lost."""
    os.makedirs(backup_dir(), mode=0o700, exist_ok=True)
    dst = original_backup_path()
    src = items_path()
    if not os.path.exists(src):
        return False
    with open(src, "rb") as f:
        current = f.read()
    if os.path.exists(dst):
        try:
            with open(_last_written_path()) as f:
                last = f.read().strip()
        except OSError:
            last = None
        with open(dst, "rb") as f:
            orig = f.read()
        if last is None or _sha(current) in (last, _sha(orig)):
            return False
    shutil.copy2(src, dst)
    os.chmod(dst, 0o600)
    return True


def _remember_written(data):
    with open(_last_written_path(), "w") as f:
        f.write(_sha(data))


def _write_in_place(path, data):
    if not os.path.exists(path):
        # Nothing is watching a file that does not exist; create atomically.
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".touchflex-tmp"
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        return
    fd = os.open(path, os.O_WRONLY)
    try:
        n = os.pwrite(fd, data, 0)
        if n != len(data):
            raise OSError(f"short write ({n}/{len(data)})")
        os.ftruncate(fd, len(data))
        os.fsync(fd)
    finally:
        os.close(fd)


def write_items(data, *, check_icu=True, check_version=True):
    """Validate `data` (bytes of items.json) and install it for MTMR.

    Returns {"changed": bool, ...}. Raises ValueError without touching
    items.json if anything is wrong."""
    if check_version:
        v = installed_version()
        pv = parse_version(v)
        if not pv or pv[:2] < MIN_VERSION:
            raise ValueError(
                f"MTMR {v or 'not found'} is installed; TouchFlex needs MTMR >= 0.28 "
                "(matchAppId, keyCombo, systemName). Older MTMR would crash on this file.")
    items = json.loads(data.decode("utf-8"))
    problems = validate_items(items)
    if problems:
        raise ValueError("generated items.json failed validation: " + "; ".join(problems[:10]))
    if check_icu:
        regex_check({it["matchAppId"] for it in items if "matchAppId" in it})

    path = items_path()
    try:
        with open(path, "rb") as f:
            current = f.read()
    except FileNotFoundError:
        current = None
    if current == data:
        return {"changed": False, "path": path}

    ensure_original_backup()
    tmpdir = os.path.join(home_dir(), "tmp")
    os.makedirs(tmpdir, exist_ok=True)
    tmp = os.path.join(tmpdir, "items.json.new")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    with open(tmp, "rb") as f:  # re-read what is on disk and re-validate
        if validate_items(json.loads(f.read().decode("utf-8"))):
            raise ValueError("temp file did not round-trip")
    ok, detail = mtmr_parser_check(tmp)
    if ok is False:
        raise ValueError("MTMR's own parser rejected the file: " + detail)
    if current is not None:
        prev = os.path.join(backup_dir(), "previous-items.json")
        with open(prev, "wb") as f:
            f.write(current)
    _write_in_place(path, data)
    _remember_written(data)
    with open(path, "rb") as f:
        if f.read() != data:
            # Extremely unlikely; put the previous bytes back.
            if current is not None:
                _write_in_place(path, current)
            raise OSError("items.json verification failed; previous file restored")
    os.remove(tmp)
    return {"changed": True, "path": path, "at": time.time()}


def restore_original():
    src = original_backup_path()
    if not os.path.exists(src):
        raise FileNotFoundError("no original backup in " + backup_dir())
    with open(src, "rb") as f:
        data = f.read()
    _write_in_place(items_path(), data)
    _remember_written(data)  # the restored file is the original, not a user edit
    return {"restored": True, "path": items_path()}
