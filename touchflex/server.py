"""Local web UI + JSON API (Python stdlib only).

Security model:
  * binds to 127.0.0.1 only;
  * rejects any Host header other than 127.0.0.1:PORT / localhost:PORT
    (DNS-rebinding protection);
  * every state-changing request must be JSON and carry `X-TouchFlex: 1`;
    a foreign web page cannot add that header without a CORS preflight, and
    no CORS headers are ever sent, so cross-site requests fail;
  * an Origin header, if present, must be this server's origin; the one
    exception is /api/tab-thumb, which also takes the TouchFlex Tab Previews
    browser extension's origin (and only that endpoint answers CORS for it);
  * strict CSP, no inline script, no external resources;
  * all profile data goes through schema.normalize_store.
"""
import base64
import json
import logging
import mimetypes
import os
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import re
import subprocess
from urllib.parse import parse_qs, urlsplit

from . import cards, compiler, icons, keys, macos, mtmr, palettes, power, presets, schema, store, tabs
from .defaults import MY_PROFILE_ID, builtin_presets, builtin_profile, current_mtmr_profile, default_store
from .engine import ENGINE, load_state
from .paths import home_dir
from .schema import ValidationError

log = logging.getLogger("touchflex")

DEFAULT_PORT = 8765
MAX_BODY = 4 * 1024 * 1024
# fixed by the "key" in touchflex/browser_ext/manifest.chromium.json
EXTENSION_CHROMIUM_ID = "gfpgkdbejgmhmhagdkojkmlppeakmfgj"
WEB_ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
       "connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; "
       "frame-ancestors 'none'; form-action 'none'")


def palette():
    return {
        "keys": sorted(keys.KEYCODES),
        "modifiers": ["ctrl", "option", "shift", "cmd"],
        "media": sorted(keys.MEDIA_KEYS),
        "widgets": schema.WIDGETS,
        "buttonTypes": list(schema.BUTTON_TYPES),
        "actionKinds": list(schema.ACTION_KINDS),
        "browsers": schema.BROWSERS,
        "widgetParams": {w: {k: list(v) for k, v in spec.items()} for w, spec in schema.WIDGET_PARAMS.items()},
        "widgetDefaults": schema.WIDGET_PARAM_DEFAULTS,
        "iconSizeRange": schema.ICON_SIZE_RANGE,
        "widthScaleRange": schema.WIDTH_SCALE_RANGE,
        "mtmrTypes": sorted(mtmr.VALID_TYPES),
        "categories": palettes.categories(),
        "apps": palettes.apps(),
        "toggleIcon": compiler.toggle_icon_b64(),
    }


SAFARI_EXTENSION_ID = "local.touchflex.app.tabs"


def browser_extension(browser, reveal=False):
    """Set-up help for the TouchFlex Tab Previews extension.
    chromium: copy it to ~/.touchflex/browser-extension/chromium (a stable folder
    for "Load unpacked") and optionally show it in Finder.
    safari: whether Safari can see it (it ships inside TouchFlex.app)."""
    src = os.path.join(os.path.dirname(os.path.abspath(tabs.__file__)), "browser_ext")
    if browser == "chromium":
        dst = os.path.join(home_dir(), "browser-extension", "chromium")
        os.makedirs(dst, exist_ok=True)
        for name, out in (("manifest.chromium.json", "manifest.json"), ("background.js", "background.js")):
            with open(os.path.join(src, name), "rb") as f:
                data = f.read()
            target = os.path.join(dst, out)
            try:
                with open(target, "rb") as f:
                    same = f.read() == data
            except OSError:
                same = False
            if not same:
                with open(target + ".tmp", "wb") as f:
                    f.write(data)
                os.replace(target + ".tmp", target)
        if reveal:
            subprocess.run(["/usr/bin/open", "-R", os.path.join(dst, "manifest.json")], timeout=10)
        return {"folder": dst}
    if browser == "safari":
        try:
            out = subprocess.run(["/usr/bin/pluginkit", "-m", "-A", "-i", SAFARI_EXTENSION_ID],
                                 capture_output=True, text=True, timeout=10).stdout
        except (OSError, subprocess.TimeoutExpired):
            out = ""
        if reveal:
            subprocess.run(["/usr/bin/open", "-b", "com.apple.Safari"], timeout=10)
        return {"installed": SAFARI_EXTENSION_ID in out}
    raise ValidationError(["browser: chromium or safari"])


def preview(st, bundle_id=None):
    """Widths for the UI's Touch Bar preview."""
    out = {}
    for p in st["profiles"]:
        out[p["id"]] = [compiler.estimate_width(b) for b in p["buttons"]]
    return out


def layout(st):
    """Where each element lands on the bar (fixed left/right or the scroll
    area), as the compiler places it: {profile id: {zones, overflow, presets}}
    (zones/overflow of the live preset; `presets` = overflow of each preset)."""
    out = {}
    for p in st["profiles"]:
        zones, overflow = compiler.button_zones(compiler.with_active({"profiles": [p]})["profiles"][0])
        per = [compiler.button_zones(dict(p, buttons=schema.preset_buttons(p, i)))[1]
               for i in range(schema.preset_count(p))]
        out[p["id"]] = {"zones": zones, "overflow": overflow, "presets": per}
    return out


def cycle_preset(profile_id, to=None):
    """Show the profile's next preset (or preset `to`) and re-apply. Called by
    the presetToggle button on the Touch Bar and by the editor."""
    with ENGINE.lock:
        cur = store.load()
        p = next((q for q in cur["profiles"] if q["id"] == profile_id), None)
        if p is None:
            raise KeyError(profile_id)
        n = schema.preset_count(p)
        if to is None:
            p["activePreset"] = (p.get("activePreset", 0) + 1) % n
        elif isinstance(to, int) and not isinstance(to, bool) and 0 <= to < n:
            p["activePreset"] = to
        else:
            raise ValueError(f"to: must be 0..{n - 1}")
        st = store.save(cur)
        res = ENGINE.apply()
    return st, {"active": p["activePreset"], "count": n, "applied": bool(res.get("changed")), "paused": bool(res.get("paused"))}


class Handler(BaseHTTPRequestHandler):
    server_version = "TouchFlex"
    sys_version = ""

    # ---- helpers ---------------------------------------------------------
    def log_message(self, fmt, *args):
        log.debug("%s - %s", self.address_string(), fmt % args)

    def _allowed_hosts(self):
        port = self.server.server_address[1]
        return {f"127.0.0.1:{port}", f"localhost:{port}"}

    def _send(self, status, body=b"", ctype="application/json; charset=utf-8", extra=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if "Cache-Control" not in (extra or {}):
            self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", CSP)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, obj, status=HTTPStatus.OK, extra=None):
        self._send(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"), extra=extra)

    def _error(self, status, message, problems=None):
        self._json({"error": message, "problems": problems or []}, status)

    def _host_ok(self):
        return self.headers.get("Host", "") in self._allowed_hosts()

    def _extension_origin(self):
        """The TouchFlex Tab Previews extension's Origin, or None."""
        origin = self.headers.get("Origin", "")
        if origin == "chrome-extension://" + EXTENSION_CHROMIUM_ID or re.fullmatch(
                r"safari-web-extension://[0-9A-Fa-f-]{36}", origin):
            return origin
        return None

    def do_OPTIONS(self):
        # CORS preflight, answered only for the browser extension's thumbnail endpoint
        origin = self._extension_origin()
        if not self._host_ok() or urlsplit(self.path).path != "/api/tab-thumb" or not origin:
            return self._error(HTTPStatus.FORBIDDEN, "no CORS here")
        self._send(HTTPStatus.NO_CONTENT, extra={
            "Access-Control-Allow-Origin": origin, "Access-Control-Allow-Methods": "POST",
            "Access-Control-Allow-Headers": "Content-Type, X-TouchFlex", "Access-Control-Max-Age": "86400",
            "Vary": "Origin"})

    def _tab_thumb(self):
        """POST from the browser extension: {url} asks whether a thumbnail is
        wanted, {url, image: base64 JPEG/PNG} stores one."""
        origin = self._extension_origin()
        if self.headers.get("Origin") and not origin:
            return self._error(HTTPStatus.FORBIDDEN, "wrong Origin")
        ctype = self.headers.get("Content-Type", "").split(";")[0].strip()
        if self.headers.get("X-TouchFlex") != "1" or ctype != "application/json":
            return self._error(HTTPStatus.FORBIDDEN, "missing X-TouchFlex header or not JSON")
        cors = {"Access-Control-Allow-Origin": origin, "Vary": "Origin"} if origin else None
        try:
            body = self._body()
        except (ValueError, UnicodeDecodeError) as e:
            return self._error(HTTPStatus.BAD_REQUEST, f"invalid JSON body: {e}")
        url = body.get("url") if isinstance(body, dict) else None
        if not isinstance(url, str) or len(url) > 4096 or not url.startswith(("http://", "https://")):
            return self._error(HTTPStatus.BAD_REQUEST, "url: http(s) URL required")
        want = ENGINE.wants_previews()
        img = body.get("image")
        if img is None or not want:
            return self._json({"want": want, "fresh": tabs.preview_fresh(url)}, extra=cors)
        try:
            raw = base64.b64decode(img, validate=True) if isinstance(img, str) else b""
        except ValueError:
            raw = b""
        if not (raw.startswith(b"\xff\xd8\xff") or raw.startswith(b"\x89PNG\r\n\x1a\n")) or len(raw) > 1024 * 1024:
            return self._error(HTTPStatus.BAD_REQUEST, "image: base64 JPEG or PNG under 1 MB required")
        try:
            tabs.store_preview_bytes(url, raw)
        except icons.IconError as e:
            return self._error(HTTPStatus.BAD_REQUEST, str(e))
        browser = "safari" if (origin or "").startswith("safari") else "chromium"
        ENGINE.watch.setdefault("extension", {})[browser] = time.time()
        return self._json({"want": True, "fresh": True}, extra=cors)

    def _mutation_ok(self):
        if self.headers.get("X-TouchFlex") != "1":
            return False
        origin = self.headers.get("Origin")
        if origin and urlsplit(origin).netloc not in self._allowed_hosts():
            return False
        ctype = self.headers.get("Content-Type", "").split(";")[0].strip()
        return ctype == "application/json"

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise ValueError("bad Content-Length")
        if n < 0 or n > MAX_BODY:
            raise ValueError("request body too large")
        raw = self.rfile.read(n) if n else b"{}"
        return json.loads(raw.decode("utf-8"))

    # ---- routing ---------------------------------------------------------
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if not self._host_ok():
            return self._error(HTTPStatus.FORBIDDEN, "bad Host header")
        path = urlsplit(self.path).path
        try:
            if path == "/api/state":
                st = store.load()
                return self._json({
                    "store": st, "status": mtmr.status(), "state": load_state(),
                    "overrides": ENGINE.overrides, "watch": ENGINE.watch,
                    "lastApply": ENGINE.last_apply, "lastError": ENGINE.last_error,
                    "widths": preview(st), "layout": layout(st), "power": power.status(),
                })
            if path == "/api/palette":
                return self._json(palette())
            if path == "/api/apps":
                all_apps = macos.all_apps()
                return self._json({"running": macos.running_apps(),
                                   "installed": [{"name": a["name"], "bundleId": a["bundleId"], "menuBarOnly": a["menuBarOnly"]}
                                                 for a in all_apps],
                                   "frontmost": macos.frontmost_bundle_id()})
            if path == "/api/appicon":
                return self._app_icon(parse_qs(urlsplit(self.path).query))
            if path == "/api/render/sf":
                return self._render_sf(parse_qs(urlsplit(self.path).query))
            if path == "/api/tabslot":
                return self._tab_slot(parse_qs(urlsplit(self.path).query))
            if path == "/api/system":
                return self._json({"battery": battery(), "tabs": ENGINE.watch.get("tabs", {}),
                                   "screenCapture": ENGINE.watch.get("screenCapture")})
            if path == "/api/compiled":
                return self._send(HTTPStatus.OK, ENGINE.compiled_bytes())
            if path == "/api/presets":
                builtin = [{"id": k, "name": v["name"], "description": v["description"],
                            "binds": v["matchBundleIds"] or v["matchUrlPatterns"]} for k, v in builtin_presets().items()]
                return self._json({"presets": presets.list_presets(), "builtin": builtin, "license": "Unlicense (public domain)",
                                   "source": "https://github.com/Toxblh/MTMR-presets"})
            if path == "/api/preset-elements":
                els = presets.list_elements()
                builtin = [{"id": k, "name": v["name"], "description": v["description"],
                            "binds": v["matchBundleIds"] or v["matchUrlPatterns"]} for k, v in builtin_presets().items()]
                return self._json({"elements": els, "builtin": builtin, "source": "https://github.com/Toxblh/MTMR-presets",
                                   "presetCount": len({n for e in els for n in e["presets"]})})
            if path in ("/api/preset-elements/item", "/api/preset-elements/image"):
                eid = (parse_qs(urlsplit(self.path).query).get("id") or [""])[0]
                try:
                    if path.endswith("/item"):
                        return self._json({"button": presets.element_button(eid)})
                    data = presets.element_image(eid)
                except KeyError:
                    return self._error(HTTPStatus.NOT_FOUND, "no such element")
                if not data:
                    return self._error(HTTPStatus.NOT_FOUND, "element has no image")
                ctype = "image/png" if data[:4] == b"\x89PNG" else "image/jpeg" if data[:2] == b"\xff\xd8" else "application/octet-stream"
                return self._send(HTTPStatus.OK, data, ctype, extra={"Cache-Control": "max-age=3600"})
            if path == "/api/card":
                return self._card(parse_qs(urlsplit(self.path).query))
            if path == "/api/cardart":
                return self._card_art(parse_qs(urlsplit(self.path).query))
            if path == "/api/claudelogo":
                try:
                    data = base64.b64decode(icons.claude_logo(18))
                except icons.IconError as e:
                    return self._error(HTTPStatus.SERVICE_UNAVAILABLE, str(e))
                return self._send(HTTPStatus.OK, data, "image/png", extra={"Cache-Control": "max-age=3600"})
            if path == "/api/text/status":
                from . import text
                return self._json(text.status())
            if path == "/api/ai/status":
                from . import ai
                return self._json(ai.status())
            if path == "/api/ai/models":
                from . import ai
                try:
                    ids = ai.list_models()
                except ai.AIError as e:
                    return self._error(e.status, str(e))
                return self._json({"models": ids, "model": ai.pick_model(ids)})
            if path == "/api/claude":
                return self._json(claude_status())
            if path.startswith("/presets/"):
                return self._preset_file(path[len("/presets/"):])
            if path == "/api/export":
                body = json.dumps(store.load(), indent=2, ensure_ascii=False).encode("utf-8")
                return self._send(HTTPStatus.OK, body, extra={
                    "Content-Disposition": 'attachment; filename="touchflex-profiles.json"'})
            if path.startswith("/api/"):
                return self._error(HTTPStatus.NOT_FOUND, "no such endpoint")
            return self._static(path)
        except ValidationError as e:
            return self._error(HTTPStatus.INTERNAL_SERVER_ERROR, "profiles.json is invalid", e.problems)

    def do_POST(self):
        self._mutate()

    def do_PUT(self):
        self._mutate()

    def _mutate(self):
        if not self._host_ok():
            return self._error(HTTPStatus.FORBIDDEN, "bad Host header")
        if urlsplit(self.path).path == "/api/tab-thumb" and self.command == "POST":
            return self._tab_thumb()
        if not self._mutation_ok():
            return self._error(HTTPStatus.FORBIDDEN, "missing X-TouchFlex header, wrong Origin or not JSON")
        path = urlsplit(self.path).path
        try:
            body = self._body()
        except (ValueError, UnicodeDecodeError) as e:
            return self._error(HTTPStatus.BAD_REQUEST, f"invalid JSON body: {e}")
        try:
            if path == "/api/text/accept":
                from .text import SUGGESTER
                slot = body.get("slot")
                if not isinstance(slot, int) or isinstance(slot, bool):
                    return self._error(HTTPStatus.BAD_REQUEST, "slot: number required")
                return self._json({"ok": SUGGESTER.accept(slot)})
            if path == "/api/text/type":
                from . import text
                t = body.get("text")
                # only texts configured on your buttons: this endpoint must not become a
                # way for other programs to type with TouchFlex's Accessibility permission
                if not isinstance(t, str) or t not in compiler.type_texts(store.load()):
                    return self._error(HTTPStatus.FORBIDDEN, "not a text configured on a TouchFlex button")
                try:
                    text.type_text(t)
                except RuntimeError as e:
                    return self._error(HTTPStatus.CONFLICT, str(e))
                return self._json({"ok": True})
            if path.startswith("/api/ai/"):
                return self._ai(path, body)
            if path == "/api/text/permission":
                from . import text
                return self._json(text.status(prompt=True))
            if path == "/api/presets/cycle":
                try:
                    st, res = cycle_preset(body.get("profile"), body.get("to"))
                except KeyError:
                    return self._error(HTTPStatus.NOT_FOUND, "no such profile")
                return self._json(dict(res, store=st, widths=preview(st), layout=layout(st)))
            if path == "/api/profiles" and self.command == "PUT":
                # Which preset is live is changed only by /api/presets/cycle (the Touch Bar
                # toggle can switch it while the editor is open with an older copy).
                try:
                    disk = {q["id"]: q for q in store.load()["profiles"]}
                except (ValidationError, OSError, ValueError):
                    disk = {}
                for q in body.get("profiles") or [] if isinstance(body, dict) else []:
                    d = disk.get(q.get("id")) if isinstance(q, dict) else None
                    if d and len(q.get("morePresets") or []) == len(d.get("morePresets") or []):
                        q["activePreset"] = d.get("activePreset", 0)
                st = store.save(body)
                return self._json({"store": st, "widths": preview(st), "layout": layout(st)})
            if path == "/api/validate":
                st = schema.normalize_store(body)
                items = compiler.compile_items(st)
                return self._json({"ok": True, "items": len(items)})
            if path == "/api/power":
                # TouchFlex.app: suspend while the lid is closed, resume when it opens
                on = body.get("suspended")
                if not isinstance(on, bool):
                    return self._error(HTTPStatus.BAD_REQUEST, "suspended: true or false required")
                changed = power.set_suspended(on)
                return self._json(dict(power.status(), changed=changed))
            if path == "/api/apply":
                res = ENGINE.apply(user=True)
                return self._json({"ok": True, "result": res})
            if path == "/api/restore":
                if body.get("confirm") is not True:
                    return self._error(HTTPStatus.BAD_REQUEST, "confirm: true required")
                return self._json({"ok": True, "result": ENGINE.restore()})
            if path == "/api/import":
                mode = body.get("mode", "replace")
                incoming = schema.normalize_store(body.get("data"))
                if mode == "merge":
                    cur = store.load()
                    have = {p["id"] for p in cur["profiles"]}
                    for p in incoming["profiles"]:
                        if p["id"] in have:
                            cur["profiles"] = [p if q["id"] == p["id"] else q for q in cur["profiles"]]
                        else:
                            cur["profiles"].append(p)
                    incoming = cur
                elif mode != "replace":
                    return self._error(HTTPStatus.BAD_REQUEST, "mode must be replace or merge")
                st = store.save(incoming)
                return self._json({"store": st, "widths": preview(st), "layout": layout(st)})
            if path == "/api/apps/customize":
                return self._customize_app(body)
            if path == "/api/browser-extension":
                return self._json(browser_extension(body.get("browser"), body.get("reveal") is True))
            if path == "/api/screen-capture":
                ok = macos.screen_capture_allowed(request=True)
                ENGINE.watch["screenCapture"] = ok
                return self._json({"allowed": ok})
            if path == "/api/presets/builtin":
                return self._install_builtin(body)
            if path == "/api/claude/connect":
                if body.get("confirm") is not True:
                    return self._error(HTTPStatus.BAD_REQUEST, "confirm: true required")
                return self._json(claude_connect(body.get("disconnect") is True))
            if path == "/api/presets/import":
                return self._import_preset(body)
            if path == "/api/import-current-mtmr":
                prof, warnings = current_mtmr_profile()
                if not prof:
                    return self._error(HTTPStatus.CONFLICT, "no MTMR items.json (or backup) to import", warnings)
                cur = store.load()
                old = next((p for p in cur["profiles"] if p["id"] == MY_PROFILE_ID), None)
                if old:
                    old["buttons"] = prof["buttons"]
                    old["source"] = prof.get("source")
                else:
                    has_fb = any(p["fallback"] and p["enabled"] for p in cur["profiles"])
                    prof["fallback"] = not has_fb
                    prof["enabled"] = not has_fb
                    cur["profiles"].append(prof)
                st = store.save(cur)
                return self._json({"store": st, "widths": preview(st), "layout": layout(st), "warnings": warnings, "profileId": MY_PROFILE_ID})
            if path == "/api/reset-defaults":
                if body.get("confirm") is not True:
                    return self._error(HTTPStatus.BAD_REQUEST, "confirm: true required")
                st = store.save(default_store())
                return self._json({"store": st, "widths": preview(st), "layout": layout(st)})
            return self._error(HTTPStatus.NOT_FOUND, "no such endpoint")
        except ValidationError as e:
            return self._error(HTTPStatus.UNPROCESSABLE_ENTITY, "validation failed", e.problems)
        except (ValueError, FileNotFoundError, OSError) as e:
            return self._error(HTTPStatus.CONFLICT, str(e))

    def _ai(self, path, body):
        from . import ai
        try:
            if path == "/api/ai/key":
                ai.set_key(body.get("key"))
                return self._json(ai.status())
            if path == "/api/ai/model":
                ai.set_model(body.get("model") or None)
                return self._json(ai.status())
            if path == "/api/ai/generate":
                prof = None
                pid = body.get("profile")
                if isinstance(pid, str):
                    prof = next((q for q in store.load()["profiles"] if q["id"] == pid), None)
                    if prof is not None:
                        prof = compiler.with_active({"profiles": [prof]})["profiles"][0]
                return self._json(ai.generate(body.get("prompt"), prof, body.get("model") or None))
        except ai.AIError as e:
            return self._error(e.status, str(e))
        return self._error(HTTPStatus.NOT_FOUND, "no such endpoint")

    def _import_preset(self, body):
        pid = body.get("id")
        mode = body.get("mode", "new")
        if not isinstance(pid, str) or mode not in ("new", "fallback"):
            return self._error(HTTPStatus.BAD_REQUEST, "id and mode (new|fallback) required")
        try:
            prof, warnings = presets.to_profile(pid)
        except KeyError:
            return self._error(HTTPStatus.NOT_FOUND, "no such preset")
        cur = store.load()
        ids = {p["id"] for p in cur["profiles"]}
        base, n = prof["id"], 2
        while prof["id"] in ids:
            prof["id"] = f"{base[:60]}-{n}"
            n += 1
        if mode == "fallback":
            for p in cur["profiles"]:
                if p["fallback"] and p["enabled"]:
                    p["enabled"] = False
            prof["fallback"] = True
            prof["enabled"] = True
            cur["profiles"].append(prof)
        else:
            fb = next((i for i, p in enumerate(cur["profiles"]) if p["fallback"]), len(cur["profiles"]))
            cur["profiles"].insert(fb, prof)
        st = store.save(cur)
        return self._json({"store": st, "widths": preview(st), "layout": layout(st), "warnings": warnings, "profileId": prof["id"]})

    def _png(self, path):
        with open(path, "rb") as f:
            return self._send(HTTPStatus.OK, f.read(), "image/png", extra={"Cache-Control": "max-age=600"})

    def _app_icon(self, q):
        bid = (q.get("bundle") or [""])[0]
        try:
            size = int((q.get("size") or ["32"])[0])
        except ValueError:
            size = 32
        size = 64 if size > 32 else 32
        app = next((a for a in macos.all_apps() if a["bundleId"] == bid), None)
        if not app:
            return self._error(HTTPStatus.NOT_FOUND, "unknown app")
        out = icons.app_icon_path(bid, app["path"], size)
        if not os.path.exists(out):
            try:
                icons.app_icons([(bid, app["path"])], size)
            except icons.IconError as e:
                return self._error(HTTPStatus.SERVICE_UNAVAILABLE, str(e))
        if not os.path.exists(out):
            return self._error(HTTPStatus.NOT_FOUND, "no icon")
        return self._png(out)

    def _render_sf(self, q):
        """Exactly what the compiler will put on the Touch Bar for an SF Symbol."""
        name = (q.get("name") or [""])[0]
        color = (q.get("color") or ["#ffffff"])[0]
        try:
            size = float((q.get("size") or ["15"])[0])
        except ValueError:
            size = 15
        if not schema.SF_RE.match(name) or not schema.COLOR_RE.match(color) or not (8 <= size <= 28):
            return self._error(HTTPStatus.BAD_REQUEST, "bad symbol, size or colour")
        size = int(size) if size == int(size) else size
        try:
            path = icons.sf_png_file(name, size, color.lower())
        except icons.IconError as e:
            return self._error(HTTPStatus.SERVICE_UNAVAILABLE, str(e))
        if not path:
            return self._error(HTTPStatus.NOT_FOUND, "no such SF Symbol")
        return self._png(path)

    def _tab_slot(self, q):
        bid = (q.get("bundle") or [""])[0]
        kind = (q.get("kind") or [""])[0]
        n = (q.get("n") or [""])[0]
        if bid not in schema.BROWSERS or kind not in ("icon", "preview") or not n.isdigit() or not 1 <= int(n) <= 16:
            return self._error(HTTPStatus.BAD_REQUEST, "bad slot")
        path = tabs.slot_path(bid, kind, int(n))
        if not os.path.exists(path):
            return self._error(HTTPStatus.NOT_FOUND, "no image yet")
        return self._png(path)

    def _customize_app(self, body):
        """Open (or create) the profile for an app. New profiles start from a
        copy of the current fallback (your normal bar), plus tab icons for browsers."""
        bid = body.get("bundleId")
        app = next((a for a in macos.all_apps() if a["bundleId"] == bid), None) if isinstance(bid, str) else None
        if not app:
            return self._error(HTTPStatus.NOT_FOUND, "unknown app")
        cur = store.load()
        for p in cur["profiles"]:
            if bid in p["matchBundleIds"]:
                if not p["enabled"]:
                    p["enabled"] = True
                    cur = store.save(cur)
                return self._json({"store": cur, "widths": preview(cur), "layout": layout(cur), "profileId": p["id"], "created": False})
        fb = next((p for p in cur["profiles"] if p["fallback"] and p["enabled"]), None)
        buttons = [dict(b) for b in (fb["buttons"] if fb else [])] or [
            {"id": "b1", "type": "widget", "widget": "escape", "label": "", "align": "left", "width": 64}]
        if bid in schema.BROWSERS:
            buttons.insert(1, {"type": "widget", "widget": "tabIcons", "label": "", "align": "center",
                               "params": dict(schema.WIDGET_PARAM_DEFAULTS["tabIcons"])})
        for i, b in enumerate(buttons):
            b["id"] = f"b{i + 1}"
        ids = {p["id"] for p in cur["profiles"]}
        base = re.sub(r"[^a-z0-9]+", "-", app["name"].lower()).strip("-")[:50] or "app"
        pid, n = base, 2
        while pid in ids:
            pid, n = f"{base}-{n}", n + 1
        prof = {"id": pid, "name": app["name"][:60], "enabled": True, "fallback": False,
                "matchBundleIds": [bid], "matchUrlPatterns": [], "buttons": buttons}
        at = next((i for i, p in enumerate(cur["profiles"]) if p["fallback"]), len(cur["profiles"]))
        cur["profiles"].insert(at, prof)
        st = store.save(cur)
        return self._json({"store": st, "widths": preview(st), "layout": layout(st), "profileId": pid, "created": True})

    def _install_builtin(self, body):
        """Add a TouchFlex preset; it takes over its app/URL from other profiles."""
        pid = body.get("id")
        if pid not in builtin_presets():
            return self._error(HTTPStatus.NOT_FOUND, "no such preset")
        prof = builtin_profile(pid)
        cur = store.load()
        notes = []
        for p in cur["profiles"]:
            if p["id"] == prof["id"]:
                continue
            taken = [b for b in p["matchBundleIds"] if b in prof["matchBundleIds"]]
            same_url = [u for u in p["matchUrlPatterns"] if u in prof["matchUrlPatterns"]]
            if taken:
                p["matchBundleIds"] = [b for b in p["matchBundleIds"] if b not in taken]
                notes.append(f"moved {', '.join(taken)} from '{p['name']}'")
            if same_url:
                p["matchUrlPatterns"] = [u for u in p["matchUrlPatterns"] if u not in same_url]
                notes.append(f"moved {', '.join(same_url)} from '{p['name']}'")
            if (taken or same_url) and not p["matchBundleIds"] and not p["matchUrlPatterns"] and not p["fallback"] and p["enabled"]:
                p["enabled"] = False
                notes.append(f"disabled '{p['name']}' (nothing left to match)")
        existing = next((i for i, p in enumerate(cur["profiles"]) if p["id"] == prof["id"]), None)
        if existing is not None:
            cur["profiles"][existing] = prof
        else:
            fb = next((i for i, p in enumerate(cur["profiles"]) if p["fallback"]), len(cur["profiles"]))
            cur["profiles"].insert(fb, prof)
        st = store.save(cur)
        return self._json({"store": st, "widths": preview(st), "layout": layout(st), "profileId": prof["id"], "notes": notes})

    def _card(self, q):
        """What a now-playing / Claude usage card shows: live text written by
        the agent when available, otherwise a sample (JSON for the preview)."""
        kind = (q.get("kind") or [""])[0]
        source = (q.get("source") or [""])[0]
        style = (q.get("style") or ["bars-used"])[0]
        try:
            width = int(float((q.get("width") or ["0"])[0]))
        except ValueError:
            width = 0
        if kind not in ("nowPlaying", "claudeUsage") or not (40 <= width <= 1000):
            return self._error(HTTPStatus.BAD_REQUEST, "bad card")
        if kind == "claudeUsage":
            if not re.fullmatch(r"(bars|big)-(used|left)", style):
                return self._error(HTTPStatus.BAD_REQUEST, "bad style")
            st, show = style.split("-")
            usage = cards.read_claude_usage()
            text = cards.usage_text(usage, st, show) if usage else ""
            live = bool(text)
            if not live:
                sample = {"rows": [{"label": "5h", "used": 42.0, "reset": "2h13m"}, {"label": "7d", "used": 18.0, "reset": "4d2h"}], "stale": False}
                text = cards.usage_text(sample, st, show)
            return self._json({"live": live, "text": text, "logo": "/api/claudelogo"})
        if source not in schema.PLAYER_SOURCES:
            return self._error(HTTPStatus.BAD_REQUEST, "bad source")
        f = cards.np_files(source, width)
        art_w, title_w, time_w = cards.np_layout(width)

        def rd(p):
            try:
                with open(p, encoding="utf-8") as fh:
                    return fh.read()
            except OSError:
                return ""
        live = rd(f["state"]).startswith("show")
        if live:
            title, time_t = rd(f["title"]), rd(f["time"])
        else:
            demo = {"spotify": ("I Can't Wait To Get There", "The Weeknd"), "music": ("infinite source", "Deftones"),
                    "youtube": ("Video title", "Channel")}[source]
            info = {"title": demo[0], "artist": demo[1], "elapsed": 99, "duration": 213, "playing": True}
            title, time_t = cards.title_text(info, title_w), cards.progress_text(info, time_w)
        art = f"/api/cardart?source={source}&width={width}" if live and os.path.exists(f["art"]) else None
        return self._json({"live": live, "title": title, "time": time_t, "art": art,
                           "widths": [art_w, title_w, time_w], "tint": cards.NP_TINT[source]})

    def _card_art(self, q):
        source = (q.get("source") or [""])[0]
        try:
            width = int((q.get("width") or ["0"])[0])
        except ValueError:
            width = 0
        if source not in schema.PLAYER_SOURCES or not (40 <= width <= 1000):
            return self._error(HTTPStatus.BAD_REQUEST, "bad card")
        path = cards.np_files(source, width)["art"]
        if not os.path.exists(path):
            return self._error(HTTPStatus.NOT_FOUND, "no artwork")
        return self._png(path)

    def _preset_file(self, rel):
        """Screenshots/icons from the vendored preset library (images only)."""
        from urllib.parse import unquote
        rel = os.path.normpath(unquote(rel))
        full = os.path.join(presets.ROOT, rel)
        if (rel.startswith("..") or os.path.isabs(rel)
                or not os.path.realpath(full).startswith(os.path.realpath(presets.ROOT) + os.sep)
                or not rel.lower().endswith((".png", ".jpg", ".jpeg", ".gif")) or not os.path.isfile(full)):
            return self._error(HTTPStatus.NOT_FOUND, "not found")
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        with open(full, "rb") as f:
            return self._send(HTTPStatus.OK, f.read(), ctype, extra={"Cache-Control": "max-age=3600"})

    def _static(self, path):
        if path in ("", "/"):
            path = "/index.html"
        rel = os.path.normpath(path.lstrip("/"))
        if rel.startswith("..") or os.path.isabs(rel):
            return self._error(HTTPStatus.NOT_FOUND, "not found")
        full = os.path.join(WEB_ROOT, rel)
        if not os.path.realpath(full).startswith(os.path.realpath(WEB_ROOT) + os.sep) or not os.path.isfile(full):
            return self._error(HTTPStatus.NOT_FOUND, "not found")
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript",):
            ctype += "; charset=utf-8"
        with open(full, "rb") as f:
            return self._send(HTTPStatus.OK, f.read(), ctype)


def make_server(port=DEFAULT_PORT):
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    srv.daemon_threads = True
    return srv


CLAUDE_SCRIPT = cards.CLAUDE_SCRIPT
claude_settings_path = cards.claude_settings_path
_read_claude_settings = cards.read_claude_settings


def claude_status():
    try:
        sl = _read_claude_settings().get("statusLine")
    except ValueError:
        sl = None
    ours = isinstance(sl, dict) and CLAUDE_SCRIPT in str(sl.get("command", ""))
    return {"connected": ours, "otherStatusLine": bool(sl) and not ours, "usage": cards.read_claude_usage(),
            "statusLineSeen": cards.read_statusline_seen(), "settingsPath": claude_settings_path()}


def claude_connect(disconnect=False):
    """Add (or remove) TouchFlex's status line in Claude Code's user settings.
    Refuses to replace a status line the user already has; keeps a backup."""
    import shutil
    import sys
    path = claude_settings_path()
    d = _read_claude_settings()
    st = claude_status()
    if disconnect:
        if st["connected"]:
            d.pop("statusLine", None)
    else:
        if st["otherStatusLine"]:
            raise ValueError("Claude Code already has a statusLine; TouchFlex will not replace it. "
                             f"Add `{sys.executable} {CLAUDE_SCRIPT}` to your own status line script instead.")
        d["statusLine"] = {"type": "command", "command": f'"{sys.executable}" "{CLAUDE_SCRIPT}"'}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        shutil.copy2(path, path + ".touchflex-backup")
    tmp = path + ".touchflex-tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)
    return claude_status()


def battery():
    try:
        out = subprocess.run(["/usr/bin/pmset", "-g", "batt"], capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r"(\d+)%;\s*(\w+)", out)
    return {"percent": int(m.group(1)), "state": m.group(2)} if m else None


def prewarm_icons():
    """Render every app's icon once in the background so the Apps list and
    dock preview load instantly."""
    try:
        apps = macos.all_apps()
        icons.app_icons([(a["bundleId"], a["path"]) for a in apps], 32)
    except Exception as e:  # cosmetic only
        log.info("app icon prewarm skipped: %s", e)


def serve(port=DEFAULT_PORT, watch=True):
    os.environ["TOUCHFLEX_API_PORT"] = str(port)  # the preset toggle button calls back on this port
    threading.Thread(target=prewarm_icons, daemon=True, name="icon-prewarm").start()
    srv = make_server(port)
    stop = threading.Event()
    t = None
    if watch:
        t = threading.Thread(target=ENGINE.watch_loop, args=(stop,), daemon=True, name="url-watcher")
        t.start()
    log.info("TouchFlex UI on http://127.0.0.1:%d", port)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        srv.server_close()
