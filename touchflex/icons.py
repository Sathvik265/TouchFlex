"""Icon rendering and sizing.

MTMR draws button images with imageScaling = .scaleNone (CustomButton-
TouchBarItem) at the image's own point size, renders `systemName` symbols at a
hard-coded 15 pt and tints template images white (contentTintColor = .white).
There is no icon-size or icon-colour key in items.json, so TouchFlex changes
the image itself:
  * SF Symbol + size/colour  -> rendered to PNG by render.js (AppKit via osascript)
  * PNG/JPEG + size          -> resampled with /usr/bin/sips
  * PNG + explicit colour    -> recoloured by render.js (keeps the alpha shape)
All outputs are 2x pixels with 144 dpi, so NSImage reports the requested point
size and they stay sharp on the Retina Touch Bar. Results are cached in
~/.touchflex/cache/icons by content hash.
"""
import base64
import hashlib
import json
import os
import subprocess
import tempfile
import threading

from .paths import home_dir

RENDERER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "render.js")
OSASCRIPT = "/usr/bin/osascript"
SIPS = "/usr/bin/sips"
_lock = threading.Lock()


class IconError(RuntimeError):
    pass


def cache_dir(sub="icons"):
    d = os.path.join(home_dir(), "cache", sub)
    os.makedirs(d, mode=0o700, exist_ok=True)
    return d


def _key(*parts):
    h = hashlib.sha256()
    for p in parts:
        h.update(p if isinstance(p, bytes) else str(p).encode())
        h.update(b"\0")
    return h.hexdigest()[:32]


def read_b64(path):
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode()


def available():
    return os.access(OSASCRIPT, os.X_OK) and os.access(SIPS, os.X_OK)


def run_jobs(jobs, timeout=120):
    """Run render.js jobs; returns one result string per job ('ok …' / 'fail …')."""
    if not jobs:
        return []
    if not available():
        raise IconError("osascript/sips not available")
    out = []
    for i in range(0, len(jobs), 200):  # keep argv a sane size
        chunk = jobs[i:i + 200]
        try:
            r = subprocess.run([OSASCRIPT, "-l", "JavaScript", RENDERER, json.dumps(chunk)],
                               capture_output=True, text=True, timeout=timeout)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise IconError(f"renderer failed: {e}")
        lines = r.stdout.strip().splitlines()
        if r.returncode != 0 or len(lines) != len(chunk):
            raise IconError("renderer failed: " + (r.stderr.strip()[-200:] or "no output"))
        out += lines
    return out


def _hex(color):
    c = (color or "#ffffff").lstrip("#")
    return c[-6:] if len(c) in (6, 8) else "ffffff"


MTMR_BOX = 24  # pt: MTMR fits every file/base64 image into 24x24 (Data.image -> resize(maxSize:))


def sf_path(name, size, color):
    return os.path.join(cache_dir(), "sf24-" + _key(name, size, color.lower()) + ".png")


def render_sf_many(jobs):
    """jobs: [(name, size_pt, '#rrggbb')] -> {job: base64 png or None (unknown symbol)}"""
    out, todo = {}, []
    for job in jobs:
        path = sf_path(*job)
        if os.path.exists(path):
            out[job] = read_b64(path)
        elif os.path.exists(path + ".missing"):
            out[job] = None
        else:
            todo.append((job, path))
    if todo:
        with _lock:
            res = run_jobs([{"op": "sf", "name": n, "pt": s, "color": _hex(c), "canvas": MTMR_BOX, "out": p}
                            for (n, s, c), p in todo])
        for (job, path), line in zip(todo, res):
            if line.startswith("ok") and os.path.exists(path):
                out[job] = read_b64(path)
            else:
                open(path + ".missing", "w").close()
                out[job] = None
    return out


def render_sf(name, size, color="#ffffff"):
    return render_sf_many([(name, size, color)])[(name, size, color)]


def sf_png_file(name, size, color="#ffffff"):
    """Path to the rendered PNG (for the UI preview), or None."""
    render_sf(name, size, color)
    p = sf_path(name, size, color)
    return p if os.path.exists(p) else None


def _sips_png(raw, size=None):
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "in")
        dst = os.path.join(tmp, "out.png")
        with open(src, "wb") as f:
            f.write(raw)
        args = [SIPS, "-s", "format", "png", "-s", "dpiWidth", "144", "-s", "dpiHeight", "144"]
        if size:
            args += ["--resampleHeight", str(int(round(size * 2)))]
        try:
            r = subprocess.run(args + [src, "--out", dst], capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise IconError(f"sips failed: {e}")
        if r.returncode != 0 or not os.path.exists(dst):
            raise IconError("sips could not read this image")
        with open(dst, "rb") as f:
            return f.read()


def pad_file(src, out, size, radius=0, ring=None):
    """Fit an image into size x size pt, centred on a 24 pt canvas, so MTMR
    (which scales every image to fit 24x24) shows it at `size`."""
    job = {"op": "pad", "in": src, "size": size, "canvas": MTMR_BOX, "out": out}
    if radius:
        job["radius"] = radius
    if ring:
        job["ring"] = _hex(ring)
    with _lock:
        res = run_jobs([job])
    if not res[0].startswith("ok"):
        raise IconError("could not resize image: " + res[0])
    return out


def resize_image(b64, size):
    """Image (base64, any format) shown at `size` pt on the Touch Bar."""
    raw = base64.b64decode(b64)
    path = os.path.join(cache_dir(), "img24-" + _key(raw, size) + ".png")
    if os.path.exists(path):
        return read_b64(path)
    if not available():
        raise IconError("osascript/sips not available to resize images")
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "in.png")
        with open(src, "wb") as f:
            f.write(raw if raw[:8] == b"\x89PNG\r\n\x1a\n" else _sips_png(raw))
        pad_file(src, path, size)
    return read_b64(path)


def claude_logo(size=18, color="#d97757"):
    path = os.path.join(cache_dir(), "claude-" + _key(size, color) + ".png")
    if not os.path.exists(path):
        with _lock:
            run_jobs([{"op": "claudelogo", "size": size, "canvas": MTMR_BOX, "color": _hex(color), "out": path}])
    return read_b64(path)


def tint_image(b64, color):
    """Recolour an image's opaque pixels with `color` (shape kept)."""
    raw = base64.b64decode(b64)
    path = os.path.join(cache_dir(), "tint-" + _key(raw, color.lower()) + ".png")
    if not os.path.exists(path):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "in.png")
            with open(src, "wb") as f:
                f.write(raw if raw[:8] == b"\x89PNG\r\n\x1a\n" else _sips_png(raw))
            with _lock:
                res = run_jobs([{"op": "tint", "in": src, "color": _hex(color), "out": path}])
            if not res[0].startswith("ok"):
                raise IconError("could not recolour image: " + res[0])
    return read_b64(path)


def letter_icons(items):
    """items: [(text, size_pt, '#bg', out_path)] -> rendered in one call."""
    jobs = [{"op": "letter", "text": t[:1].upper() or "?", "pt": s, "bg": _hex(bg), "out": p}
            for t, s, bg, p in items if not os.path.exists(p)]
    with _lock:
        run_jobs(jobs)


def ring(in_path, out_path, color="#ffffff"):
    with _lock:
        res = run_jobs([{"op": "ring", "in": in_path, "color": _hex(color), "out": out_path}])
    return res[0].startswith("ok")


def app_icon_path(bundle_id, app_path, size=32):
    safe = "".join(c for c in bundle_id if c.isalnum() or c in ".-_")[:120]
    return os.path.join(cache_dir("appicons"), f"{safe}-{size}.png")


def app_icons(apps, size=32):
    """apps: [(bundle_id, app_path)] -> renders missing icons in one batch."""
    todo = []
    for bid, path in apps:
        out = app_icon_path(bid, path, size)
        if not os.path.exists(out) and not os.path.exists(out + ".missing"):
            todo.append((out, os.path.realpath(path)))
    if not todo:
        return
    with _lock:
        res = run_jobs([{"op": "app", "path": p, "pt": size, "out": o} for o, p in todo], timeout=300)
    for (out, _), line in zip(todo, res):
        if not line.startswith("ok"):
            open(out + ".missing", "w").close()


def png_from_bytes(raw, size_pt):
    """Any image bytes -> PNG at size_pt (2x, 144 dpi)."""
    return _sips_png(raw, size_pt)
