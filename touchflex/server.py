"""Local web UI + JSON API (Python stdlib only).

Security model:
  * binds to 127.0.0.1 only;
  * rejects any Host header other than 127.0.0.1:PORT / localhost:PORT
    (DNS-rebinding protection);
  * every state-changing request must be JSON and carry `X-TouchFlex: 1`;
    a foreign web page cannot add that header without a CORS preflight, and
    no CORS headers are ever sent, so cross-site requests fail;
  * an Origin header, if present, must be this server's origin;
  * strict CSP, no inline script, no external resources;
  * all profile data goes through schema.normalize_store.
"""
import json
import logging
import mimetypes
import os
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from . import compiler, keys, macos, mtmr, presets, schema, store
from .defaults import MY_PROFILE_ID, current_mtmr_profile, default_store
from .engine import ENGINE, load_state
from .schema import ValidationError

log = logging.getLogger("touchflex")

DEFAULT_PORT = 8765
MAX_BODY = 4 * 1024 * 1024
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
    }


def preview(st, bundle_id=None):
    """Widths for the UI's Touch Bar preview."""
    out = {}
    for p in st["profiles"]:
        out[p["id"]] = [compiler.estimate_width(b) for b in p["buttons"]]
    return out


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
                    "widths": preview(st),
                })
            if path == "/api/palette":
                return self._json(palette())
            if path == "/api/apps":
                return self._json({"running": macos.running_apps(), "installed": macos.installed_apps(),
                                   "frontmost": macos.frontmost_bundle_id()})
            if path == "/api/compiled":
                return self._send(HTTPStatus.OK, ENGINE.compiled_bytes())
            if path == "/api/presets":
                return self._json({"presets": presets.list_presets(), "license": "Unlicense (public domain)",
                                   "source": "https://github.com/Toxblh/MTMR-presets"})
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
        if not self._mutation_ok():
            return self._error(HTTPStatus.FORBIDDEN, "missing X-TouchFlex header, wrong Origin or not JSON")
        path = urlsplit(self.path).path
        try:
            body = self._body()
        except (ValueError, UnicodeDecodeError) as e:
            return self._error(HTTPStatus.BAD_REQUEST, f"invalid JSON body: {e}")
        try:
            if path == "/api/profiles" and self.command == "PUT":
                st = store.save(body)
                return self._json({"store": st, "widths": preview(st)})
            if path == "/api/validate":
                st = schema.normalize_store(body)
                items = compiler.compile_items(st)
                return self._json({"ok": True, "items": len(items)})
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
                return self._json({"store": st, "widths": preview(st)})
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
                return self._json({"store": st, "widths": preview(st), "warnings": warnings, "profileId": MY_PROFILE_ID})
            if path == "/api/reset-defaults":
                if body.get("confirm") is not True:
                    return self._error(HTTPStatus.BAD_REQUEST, "confirm: true required")
                st = store.save(default_store())
                return self._json({"store": st, "widths": preview(st)})
            return self._error(HTTPStatus.NOT_FOUND, "no such endpoint")
        except ValidationError as e:
            return self._error(HTTPStatus.UNPROCESSABLE_ENTITY, "validation failed", e.problems)
        except (ValueError, FileNotFoundError, OSError) as e:
            return self._error(HTTPStatus.CONFLICT, str(e))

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
        return self._json({"store": st, "widths": preview(st), "warnings": warnings, "profileId": prof["id"]})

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


def serve(port=DEFAULT_PORT, watch=True):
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
