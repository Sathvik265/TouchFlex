#!/usr/bin/env python3
"""Builds web/icons/: the icon picker's library.

  web/icons/preset/<hash>.png  every distinct icon found in the vendored
                               MTMR-presets (embedded base64 images and small
                               image files), de-duplicated, converted to PNG
  web/icons/sf/<name>.png      preview renders of a curated SF Symbol list
                               (the real button uses the symbol itself, or a
                               fresh render at your chosen size/colour)
  web/icons/index.json         manifest

The SF list is the curated one below plus every symbol a palette uses, so the
editor never previews a palette button as blank.

macOS only (uses sips + osascript). Run from the repo root:
  python3 tools/build_icon_library.py            # everything
  python3 tools/build_icon_library.py --sf-only  # add missing SF Symbols, keep everything else
"""
import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
from touchflex import icons, lenient_json, palettes, presets  # noqa: E402

OUT = os.path.join(HERE, "web", "icons")
MAX_H = 64          # px; larger icons are downscaled for the library
SF_SYMBOLS = """
applelogo apple.logo command option control shift capslock escape delete.left delete.right return keyboard
chevron.left chevron.right chevron.up chevron.down arrow.left arrow.right arrow.up arrow.down arrow.clockwise
arrow.counterclockwise arrow.uturn.backward arrow.uturn.forward arrow.left.square arrow.right.square
arrow.up.left.and.arrow.down.right arrow.down.right.and.arrow.up.left arrow.triangle.2.circlepath
house magnifyingglass plus minus xmark checkmark star star.fill heart heart.fill bookmark bookmark.fill
link paperclip pin pin.fill flag flag.fill tag bell bell.fill bell.slash gear gearshape gearshape.2
slider.horizontal.3 square.grid.2x2 list.bullet sidebar.left sidebar.right rectangle.split.2x1 rectangle.split.1x2
rectangle.split.3x1 macwindow macwindow.badge.plus plus.rectangle xmark.rectangle square.and.arrow.up
square.and.arrow.down doc doc.text doc.on.doc doc.on.clipboard folder folder.badge.plus folder.fill trash trash.fill
pencil square.and.pencil scissors paintbrush eyedropper wand.and.stars crop camera camera.fill photo
play.fill pause.fill playpause.fill stop.fill backward.fill forward.fill backward.end.fill forward.end.fill
gobackward.10 goforward.10 gobackward.15 goforward.15 gobackward.30 goforward.30 shuffle repeat repeat.1
speaker.fill speaker.slash.fill speaker.wave.1.fill speaker.wave.2.fill speaker.wave.3.fill music.note music.note.list
headphones airpods mic mic.fill mic.slash.fill video video.fill video.slash.fill tv display laptopcomputer
desktopcomputer iphone ipad applewatch printer externaldrive internaldrive cpu memorychip battery.100 battery.50
battery.25 bolt bolt.fill power powersleep moon moon.fill moon.zzz sun.max sun.max.fill sun.min sun.min.fill
sparkles cloud cloud.fill cloud.rain cloud.sun cloud.bolt snowflake thermometer drop wind umbrella
wifi wifi.slash antenna.radiowaves.left.and.right dot.radiowaves.left.and.right network globe safari
lock lock.fill lock.open key person person.fill person.2 person.crop.circle envelope envelope.fill paperplane
paperplane.fill message message.fill bubble.left bubble.left.and.bubble.right phone phone.fill calendar clock
clock.fill alarm timer stopwatch hourglass terminal chevron.left.forwardslash.chevron.right curlybraces
ladybug hammer wrench screwdriver shippingbox cart creditcard bag gift gamecontroller puzzlepiece
eye eye.slash info.circle questionmark.circle exclamationmark.triangle checkmark.circle xmark.circle
plus.circle minus.circle record.circle circle.fill square.fill triangle.fill
textformat bold italic underline text.alignleft text.aligncenter text.alignright list.number
map location location.fill car airplane tram bicycle figure.walk leaf flame atom brain
""".split()


def png_bytes(raw, tmp):
    """Return PNG bytes no taller than MAX_H px (144 dpi), or None."""
    src = os.path.join(tmp, "in")
    dst = os.path.join(tmp, "out.png")
    with open(src, "wb") as f:
        f.write(raw)
    args = ["/usr/bin/sips", "-s", "format", "png", "-s", "dpiWidth", "144", "-s", "dpiHeight", "144"]
    r = subprocess.run(["/usr/bin/sips", "-g", "pixelHeight", "-g", "pixelWidth", src], capture_output=True, text=True)
    try:
        h = int(r.stdout.split("pixelHeight:")[1].split()[0])
        w = int(r.stdout.split("pixelWidth:")[1].split()[0])
    except (IndexError, ValueError):
        return None, None
    if h == 0 or w / h > 4 or h > 512:  # screenshots / banners, not icons
        return None, None
    if h > MAX_H:
        args += ["--resampleHeight", str(MAX_H)]
    r = subprocess.run(args + [src, "--out", dst], capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(dst):
        return None, None
    with open(dst, "rb") as f:
        data = f.read()
    r = subprocess.run(["/usr/bin/sips", "-g", "pixelHeight", "-g", "pixelWidth", dst], capture_output=True, text=True)
    h = int(r.stdout.split("pixelHeight:")[1].split()[0])
    w = int(r.stdout.split("pixelWidth:")[1].split()[0])
    return data, (w, h)


import re as _re


def icon_name(it):
    """A useful name: what the button controls, else its title/type."""
    blob = json.dumps({k: v for k, v in it.items() if k not in ("image", "alternativeImages")})
    for pat in (r'application \\?"([^"\\]+)', r'open -a \\?"?([A-Za-z0-9 .]+)', r'https?://(?:www\.)?([a-z0-9.-]+)', r'"source":\s*\{"inline":\s*"([a-z0-9_-]+)'):
        m = _re.search(pat, blob)
        if m:
            return m.group(1).strip()[:30]
    return presets.describe_item(it)


def collect_preset_images():
    found = []  # (raw bytes, name, preset)
    for p in presets.list_presets():
        if p.get("error"):
            continue
        _, items = presets.load_items(p["id"])
        for it in presets._walk_items(items):
            srcs = [it.get("image")] + list((it.get("alternativeImages") or {}).values())
            for s in srcs:
                if isinstance(s, dict) and isinstance(s.get("base64"), str):
                    try:
                        raw = base64.b64decode(s["base64"].split(",")[-1], validate=False)
                    except ValueError:
                        continue
                    found.append((raw, icon_name(it), p["author"]))
        base = os.path.join(presets.ROOT, presets._author_dir(p["file"]))
        if presets._author_dir(p["file"]):
            for dirpath, _, files in os.walk(base):
                for f in files:
                    if f.lower().endswith((".png", ".jpg", ".jpeg")):
                        with open(os.path.join(dirpath, f), "rb") as fh:
                            found.append((fh.read(), os.path.splitext(f)[0], p["author"]))
    return found


def palette_symbols():
    items = [b for v in palettes.categories().values() for _, b in v]
    items += [b for a in palettes.apps().values() for _, b in a["items"]]
    return [b["icon"]["value"] for b in items if b.get("icon") and b["icon"]["kind"] == "sf"]


def main():
    if sys.platform != "darwin":
        sys.exit("macOS only")
    if "--sf-only" in sys.argv[1:]:
        with open(os.path.join(OUT, "index.json")) as f:
            manifest = {"preset": json.load(f)["preset"], "sf": []}
        build_sf(manifest, keep_existing=True)
        return
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(os.path.join(OUT, "preset"))
    os.makedirs(os.path.join(OUT, "sf"))
    manifest = {"preset": [], "sf": []}
    seen = {}
    with tempfile.TemporaryDirectory() as tmp:
        for raw, name, author in collect_preset_images():
            key = hashlib.sha256(raw).hexdigest()
            if key in seen:
                if author not in seen[key]["presets"]:
                    seen[key]["presets"].append(author)
                continue
            data, wh = png_bytes(raw, tmp)
            if not data:
                seen[key] = {"presets": [author], "skip": True}
                continue
            fid = hashlib.sha256(data).hexdigest()[:16]
            fname = f"preset/{fid}.png"
            path = os.path.join(OUT, fname)
            if not os.path.exists(path):
                with open(path, "wb") as f:
                    f.write(data)
            entry = {"file": fname, "name": name[:40], "presets": [author], "w": wh[0], "h": wh[1]}
            seen[key] = entry
            manifest["preset"].append(entry)
    # merge duplicates that became identical after conversion
    by_file = {}
    for e in manifest["preset"]:
        if e["file"] in by_file:
            by_file[e["file"]]["presets"] = sorted(set(by_file[e["file"]]["presets"] + e["presets"]))
        else:
            by_file[e["file"]] = e
    manifest["preset"] = sorted(by_file.values(), key=lambda e: (e["name"].lower(), e["file"]))
    build_sf(manifest)


def build_sf(manifest, keep_existing=False):
    names = list(dict.fromkeys(SF_SYMBOLS + palette_symbols()))
    if keep_existing:
        have = [n for n in names if os.path.exists(os.path.join(OUT, "sf", n + ".png"))]
        manifest["sf"].extend(have)
        names = [n for n in names if n not in have]
    jobs = [(n, 18, "#ffffff") for n in names]
    rendered = icons.render_sf_many(jobs)
    for (name, _, _), b64 in rendered.items():
        if b64:
            with open(os.path.join(OUT, "sf", name + ".png"), "wb") as f:
                f.write(base64.b64decode(b64))
            manifest["sf"].append(name)
    manifest["sf"].sort()
    with open(os.path.join(OUT, "index.json"), "w") as f:
        json.dump(manifest, f, indent=1)
    print(f"{len(manifest['preset'])} preset icons, {len(manifest['sf'])} SF Symbols -> {OUT}")


if __name__ == "__main__":
    main()
