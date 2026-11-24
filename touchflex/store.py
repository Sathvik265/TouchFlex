"""~/.touchflex/profiles.json persistence (atomic temp+rename; this file is
ours, nobody watches its inode)."""
import json
import os
import threading

from .defaults import default_store
from .paths import home_dir, profiles_path
from .schema import normalize_store

_lock = threading.RLock()


def load():
    """Return the normalised store, creating defaults on first run."""
    with _lock:
        path = profiles_path()
        if not os.path.exists(path):
            store = normalize_store(default_store())
            save(store)
            return store
        with open(path, "r", encoding="utf-8") as f:
            return normalize_store(json.load(f))


def save(raw):
    """Validate and persist. Returns the normalised store."""
    store = normalize_store(raw)
    with _lock:
        os.makedirs(home_dir(), mode=0o700, exist_ok=True)
        path = profiles_path()
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(store, f, indent=2, ensure_ascii=False)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    return store


def mtime():
    try:
        return os.stat(profiles_path()).st_mtime_ns
    except FileNotFoundError:
        return None
