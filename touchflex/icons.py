"""Icon sizing.

MTMR draws button images with imageScaling = .scaleNone (CustomButton-
TouchBarItem) at the image's own point size, and renders `systemName`
symbols at a hard-coded 15 pt (ItemsParsing.swift Source.image). There is no
icon-size key in items.json. So TouchFlex changes icon size by changing the
image itself:
  * SF Symbol + size/colour -> rendered to PNG (render_sf.js via osascript)
  * PNG/JPEG + size          -> resampled with /usr/bin/sips
Both produce 2x pixels with 144 dpi, so NSImage reports the requested point
size and the icon stays sharp on the Retina Touch Bar.
Results are cached in ~/.touchflex/cache/icons by content hash.
"""
import base64
import hashlib
import os
import subprocess
import tempfile

from .paths import home_dir

RENDERER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "render_sf.js")
OSASCRIPT = "/usr/bin/osascript"
SIPS = "/usr/bin/sips"


class IconError(RuntimeError):
    pass


def _cache_dir():
    d = os.path.join(home_dir(), "cache", "icons")
    os.makedirs(d, mode=0o700, exist_ok=True)
    return d


def _key(*parts):
    h = hashlib.sha256()
    for p in parts:
        h.update(p if isinstance(p, bytes) else str(p).encode())
        h.update(b"\0")
    return h.hexdigest()[:32]


def _read_b64(path):
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode()


def available():
    return os.access(OSASCRIPT, os.X_OK) and os.access(SIPS, os.X_OK)


def render_sf_many(jobs):
    """jobs: [(name, size_pt, '#rrggbb')] -> {job: base64 png or None (unknown symbol)}"""
    out, todo = {}, []
    for job in jobs:
        name, size, color = job
        path = os.path.join(_cache_dir(), "sf-" + _key(name, size, color.lower()) + ".png")
        if os.path.exists(path):
            out[job] = _read_b64(path)
        elif os.path.exists(path + ".missing"):
            out[job] = None
        else:
            todo.append((job, path))
    if todo:
        if not available():
            raise IconError("osascript not available to render SF Symbols")
        args = []
        for (name, size, color), path in todo:
            args += [name, str(size), color.lstrip("#")[-6:], path]
        try:
            r = subprocess.run([OSASCRIPT, "-l", "JavaScript", RENDERER, *args],
                               capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise IconError(f"SF Symbol renderer failed: {e}")
        lines = r.stdout.strip().splitlines()
        if r.returncode != 0 or len(lines) != len(todo):
            raise IconError("SF Symbol renderer failed: " + (r.stderr.strip()[-200:] or "no output"))
        for ((job, path), line) in zip(todo, lines):
            if line.startswith("ok") and os.path.exists(path):
                out[job] = _read_b64(path)
            else:
                open(path + ".missing", "w").close()
                out[job] = None
    return out


def render_sf(name, size, color="#ffffff"):
    return render_sf_many([(name, size, color)])[(name, size, color)]


def resize_image(b64, size):
    """Scale an image (base64, any format sips reads) to `size` pt tall."""
    raw = base64.b64decode(b64)
    path = os.path.join(_cache_dir(), "img-" + _key(raw, size) + ".png")
    if os.path.exists(path):
        return _read_b64(path)
    if not available():
        raise IconError("sips not available to resize images")
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "in")
        with open(src, "wb") as f:
            f.write(raw)
        dst = os.path.join(tmp, "out.png")
        px = str(int(round(size * 2)))
        try:
            r = subprocess.run([SIPS, "-s", "format", "png", "--resampleHeight", px,
                                "-s", "dpiWidth", "144", "-s", "dpiHeight", "144", src, "--out", dst],
                               capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise IconError(f"sips failed: {e}")
        if r.returncode != 0 or not os.path.exists(dst):
            raise IconError("sips could not read this image")
        os.replace(dst, path)
    return _read_b64(path)
