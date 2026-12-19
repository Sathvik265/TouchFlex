import http.client
import json
import os
import sys
import threading
import unittest

from helpers import SandboxTest, rb, wb
from touchflex import server


class ApiTest(SandboxTest):
    def setUp(self):
        super().setUp()
        self.write_original()
        self.srv = server.make_server(0)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def req(self, method, path, body=None, headers=None, raw=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = {"Host": f"127.0.0.1:{self.port}"}
        data = raw
        if body is not None:
            data = json.dumps(body).encode()
            h.update({"Content-Type": "application/json", "X-TouchFlex": "1"})
        h.update(headers or {})
        c.request(method, path, body=data, headers=h)
        r = c.getresponse()
        payload = r.read()
        ctype = r.getheader("Content-Type", "")
        c.close()
        return r.status, (json.loads(payload) if "json" in ctype and payload else payload), r

    def test_power_suspend_resume(self):
        from touchflex import power
        self.addCleanup(power.set_suspended, False)
        self.assertEqual(self.req("POST", "/api/power", {"suspended": "yes"})[0], 400)
        code, res, _ = self.req("POST", "/api/power", {"suspended": True})
        self.assertEqual(code, 200)
        self.assertTrue(res["suspended"] and res["changed"])
        self.assertTrue(power.is_suspended())
        # a background loop blocks while suspended and continues on resume
        ran = threading.Event()
        threading.Thread(target=lambda: (power.wait_awake(), ran.set()), daemon=True).start()
        self.assertFalse(ran.wait(0.3))
        self.assertFalse(self.req("POST", "/api/power", {"suspended": True})[1]["changed"])
        self.assertTrue(self.req("GET", "/api/state")[1]["power"]["suspended"])
        code, res, _ = self.req("POST", "/api/power", {"suspended": False})
        self.assertFalse(res["suspended"])
        self.assertTrue(ran.wait(2))

    def test_tab_thumb_from_browser_extension(self):
        import base64
        from touchflex import icons, power, schema, store, tabs
        from touchflex.server import EXTENSION_CHROMIUM_ID
        url = "https://example.com/page"
        chrome = {"Origin": "chrome-extension://" + EXTENSION_CHROMIUM_ID}
        safari = {"Origin": "safari-web-extension://0F1E2D3C-4B5A-6978-8796-A5B4C3D2E1F0"}
        # no tab-preview widget yet: nothing wanted, no image stored
        code, res, r = self.req("POST", "/api/tab-thumb", {"url": url}, headers=chrome)
        self.assertEqual((code, res["want"]), (200, False))
        self.assertEqual(r.getheader("Access-Control-Allow-Origin"), chrome["Origin"])
        raw = store.load()
        raw["profiles"].insert(0, {"id": "viv", "name": "Vivaldi", "matchBundleIds": ["com.vivaldi.Vivaldi"], "buttons": [
            {"type": "widget", "widget": "tabPreviews", "label": "", "params": {}}]})
        store.save(raw)
        self.assertEqual(self.req("POST", "/api/tab-thumb", {"url": url}, headers=safari)[1], {"want": True, "fresh": False})
        png = base64.b64decode(icons.render_sf("photo", 28, "#3399ff"))
        code, res, _ = self.req("POST", "/api/tab-thumb", {"url": url, "image": base64.b64encode(png).decode()}, headers=safari)
        self.assertEqual((code, res["fresh"]), (200, True))
        self.assertTrue(os.path.exists(tabs.preview_cache(url)))
        self.assertTrue(tabs.preview_fresh(url))
        self.assertIn("safari", self.req("GET", "/api/state")[1]["watch"]["extension"])
        # asleep (lid closed): the extension is told to stop
        power.set_suspended(True)
        self.addCleanup(power.set_suspended, False)
        self.assertFalse(self.req("POST", "/api/tab-thumb", {"url": url}, headers=chrome)[1]["want"])
        power.set_suspended(False)
        # web pages, other extensions, non-images and odd URLs are refused
        for origin in ("https://evil.example", "chrome-extension://abcdefghijklmnopabcdefghijklmnop", "null"):
            self.assertEqual(self.req("POST", "/api/tab-thumb", {"url": url}, headers={"Origin": origin})[0], 403)
        self.assertEqual(self.req("POST", "/api/tab-thumb", {"url": url, "image": base64.b64encode(b"GIF89a").decode()},
                                  headers=chrome)[0], 400)
        self.assertEqual(self.req("POST", "/api/tab-thumb", {"url": "file:///etc/passwd"}, headers=chrome)[0], 400)
        self.assertEqual(self.req("POST", "/api/tab-thumb", raw=b"{}", headers={**chrome, "Content-Type": "text/plain"})[0], 403)
        # CORS preflight only for the extension, only on this endpoint
        self.assertEqual(self.req("OPTIONS", "/api/tab-thumb", headers=safari)[0], 204)
        self.assertEqual(self.req("OPTIONS", "/api/tab-thumb", headers={"Origin": "https://evil.example"})[0], 403)
        self.assertEqual(self.req("OPTIONS", "/api/store", headers=chrome)[0], 403)
        # the extension's origin does not open the other endpoints
        self.assertEqual(self.req("POST", "/api/power", {"suspended": True}, headers=chrome)[0], 403)

    def test_browser_extension_setup_copies_chromium_build(self):
        from touchflex.paths import home_dir
        code, res, _ = self.req("POST", "/api/browser-extension", {"browser": "chromium"})
        self.assertEqual(code, 200)
        self.assertEqual(res["folder"], os.path.join(home_dir(), "browser-extension", "chromium"))
        with open(os.path.join(res["folder"], "manifest.json")) as f:
            m = json.load(f)
        self.assertEqual((m["manifest_version"], m["background"]), (3, {"service_worker": "background.js"}))
        self.assertTrue(os.path.exists(os.path.join(res["folder"], "background.js")))
        self.assertEqual(self.req("POST", "/api/browser-extension", {"browser": "lynx"})[0], 422)

    def test_binds_loopback_only(self):
        self.assertEqual(self.srv.server_address[0], "127.0.0.1")

    def test_state_creates_defaults(self):
        st, body, r = self.req("GET", "/api/state")
        self.assertEqual(st, 200)
        profiles = {p["id"]: p for p in body["store"]["profiles"]}
        self.assertEqual(len(profiles), 16)
        self.assertIn("apple-music", profiles)
        self.assertIn("claude", profiles)
        # the sandbox's original items.json became the enabled fallback
        self.assertTrue(profiles["my-mtmr"]["fallback"] and profiles["my-mtmr"]["enabled"])
        self.assertEqual(profiles["my-mtmr"]["buttons"][0]["item"]["type"], "escape")
        self.assertFalse(profiles["global"]["enabled"])
        self.assertTrue(os.path.exists(os.path.join(self.home, "profiles.json")))
        self.assertIn("default-src 'self'", r.getheader("Content-Security-Policy"))
        self.assertIsNone(r.getheader("Access-Control-Allow-Origin"))

    def test_host_header_rebinding_blocked(self):
        st, _, _ = self.req("GET", "/api/state", headers={"Host": f"evil.example:{self.port}"})
        self.assertEqual(st, 403)

    def test_mutations_need_header_json_and_same_origin(self):
        st, _, _ = self.req("POST", "/api/apply", raw=b"{}", headers={"Content-Type": "application/json"})
        self.assertEqual(st, 403)
        st, _, _ = self.req("POST", "/api/apply", body={}, headers={"Origin": "https://evil.example"})
        self.assertEqual(st, 403)
        st, _, _ = self.req("POST", "/api/apply", raw=b"a=b",
                            headers={"Content-Type": "application/x-www-form-urlencoded", "X-TouchFlex": "1"})
        self.assertEqual(st, 403)
        # same origin is fine
        st, _, _ = self.req("POST", "/api/validate", body={"version": 1, "profiles": []},
                            headers={"Origin": f"http://localhost:{self.port}"})
        self.assertEqual(st, 200)

    def test_body_limit(self):
        st, _, _ = self.req("PUT", "/api/profiles", raw=b"x", headers={
            "Content-Type": "application/json", "X-TouchFlex": "1", "Content-Length": str(server.MAX_BODY + 1)})
        self.assertEqual(st, 400)

    def test_static_and_traversal(self):
        st, body, r = self.req("GET", "/")
        self.assertEqual(st, 200)
        self.assertIn(b"TouchFlex", body)
        for p in ("/../touchflex/server.py", "/%2e%2e/touchflex/server.py", "/api/../../etc/passwd", "/nope.js"):
            st, _, _ = self.req("GET", p)
            self.assertIn(st, (404,), p)

    def test_put_validates_and_saves(self):
        _, body, _ = self.req("GET", "/api/state")
        store = body["store"]
        store["profiles"][2]["buttons"].append({"type": "button", "label": "New", "action": {"kind": "keyCombo", "combo": "cmd+shift+t"}})
        st, body, _ = self.req("PUT", "/api/profiles", body=store)
        self.assertEqual(st, 200)
        self.assertEqual(body["store"]["profiles"][2]["buttons"][-1]["action"]["combo"], "shift+cmd+t")
        store["profiles"][2]["buttons"].append({"type": "button", "label": "Bad", "action": {"kind": "keyCombo", "combo": "cmd+??"}})
        st, body, _ = self.req("PUT", "/api/profiles", body=store)
        self.assertEqual(st, 422)
        self.assertTrue(any("unknown key" in p for p in body["problems"]))
        # the bad version was not persisted
        _, body, _ = self.req("GET", "/api/state")
        self.assertEqual(body["store"]["profiles"][2]["buttons"][-1]["label"], "New")

    @unittest.skipUnless(sys.platform == "darwin", "uses osascript ICU check")
    def test_apply_restore_cycle(self):
        orig = rb(self.items)
        st, body, _ = self.req("POST", "/api/apply", body={})
        self.assertEqual(st, 200, body)
        self.assertTrue(body["result"]["changed"])
        items = json.loads(rb(self.items))
        self.assertTrue(all("matchAppId" in i for i in items))
        _, state, _ = self.req("GET", "/api/state")
        self.assertTrue(state["state"]["activated"])
        st, _, _ = self.req("POST", "/api/restore", body={})
        self.assertEqual(st, 400)  # confirm required
        st, _, _ = self.req("POST", "/api/restore", body={"confirm": True})
        self.assertEqual(st, 200)
        self.assertEqual(rb(self.items), orig)
        _, state, _ = self.req("GET", "/api/state")
        self.assertTrue(state["state"]["paused"])

    def test_export_import_roundtrip(self):
        st, exported, r = self.req("GET", "/api/export")
        self.assertEqual(st, 200)
        self.assertIn("attachment", r.getheader("Content-Disposition"))
        exported["profiles"] = [p for p in exported["profiles"] if p["id"] in ("finder", "global")]
        st, body, _ = self.req("POST", "/api/import", body={"data": exported, "mode": "replace"})
        self.assertEqual(st, 200)
        self.assertEqual([p["id"] for p in body["store"]["profiles"]], ["finder", "global"])
        extra = {"version": 1, "profiles": [{"id": "notes", "name": "Notes", "matchBundleIds": ["com.apple.Notes"],
                                             "buttons": [{"type": "widget", "widget": "escape"}]}]}
        st, body, _ = self.req("POST", "/api/import", body={"data": extra, "mode": "merge"})
        self.assertEqual([p["id"] for p in body["store"]["profiles"]], ["finder", "global", "notes"])
        st, body, _ = self.req("POST", "/api/import", body={"data": {"profiles": "nope"}, "mode": "merge"})
        self.assertEqual(st, 422)

    def test_reset_defaults_needs_confirm(self):
        st, _, _ = self.req("POST", "/api/reset-defaults", body={})
        self.assertEqual(st, 400)
        st, body, _ = self.req("POST", "/api/reset-defaults", body={"confirm": True})
        self.assertEqual(st, 200)

    def test_presets_list_and_screenshot_serving(self):
        st, body, _ = self.req("GET", "/api/presets")
        self.assertEqual(st, 200)
        self.assertGreaterEqual(len(body["presets"]), 78)
        shot = next(p["screenshot"] for p in body["presets"] if p.get("screenshot"))
        st, data, r = self.req("GET", "/presets/" + "/".join(__import__("urllib.parse").parse.quote(x) for x in shot.split("/")))
        self.assertEqual(st, 200)
        self.assertTrue(r.getheader("Content-Type").startswith("image/"))
        for bad in ("/presets/../touchflex/server.py", "/presets/%2e%2e/README.md", "/presets/AS/items.json",
                    "/presets/patcheco/scripts/fanAuto"):
            st, _, _ = self.req("GET", bad)
            self.assertEqual(st, 404, bad)

    def test_import_preset_new_and_fallback(self):
        st, body, _ = self.req("POST", "/api/presets/import", body={"id": "minimalistic", "mode": "new"})
        self.assertEqual(st, 200, body)
        p = next(x for x in body["store"]["profiles"] if x["id"] == body["profileId"])
        self.assertFalse(p["enabled"])
        self.assertTrue(all(b["type"] == "mtmr" for b in p["buttons"]))
        # importing twice gives a new id
        _, body2, _ = self.req("POST", "/api/presets/import", body={"id": "minimalistic", "mode": "new"})
        self.assertNotEqual(body2["profileId"], body["profileId"])
        st, body, _ = self.req("POST", "/api/presets/import", body={"id": "simplest", "mode": "fallback"})
        self.assertEqual(st, 200, body)
        enabled_fb = [x["id"] for x in body["store"]["profiles"] if x["fallback"] and x["enabled"]]
        self.assertEqual(enabled_fb, [body["profileId"]])
        st, _, _ = self.req("POST", "/api/presets/import", body={"id": "nope", "mode": "new"})
        self.assertEqual(st, 404)
        st, _, _ = self.req("POST", "/api/presets/import", body={"id": "simplest", "mode": "evil"})
        self.assertEqual(st, 400)

    def test_reimport_current_mtmr(self):
        self.req("GET", "/api/state")  # creates defaults incl. my-mtmr
        st, body, _ = self.req("POST", "/api/import-current-mtmr", body={"confirm": True})
        self.assertEqual(st, 200, body)
        self.assertEqual(body["profileId"], "my-mtmr")
        mine = [p for p in body["store"]["profiles"] if p["id"] == "my-mtmr"]
        self.assertEqual(len(mine), 1)

    @unittest.skipUnless(sys.platform == "darwin", "AppKit renderer")
    def test_render_sf_endpoint(self):
        st, body, r = self.req("GET", "/api/render/sf?name=play.fill&size=20&color=%23ff8800")
        self.assertEqual(st, 200)
        self.assertEqual(r.getheader("Content-Type"), "image/png")
        self.assertEqual(body[:8], b"\x89PNG\r\n\x1a\n")
        for bad in ("name=Bad Name", "name=play.fill&size=99", "name=play.fill&color=red", "name=../../x"):
            st, _, _ = self.req("GET", "/api/render/sf?" + bad.replace(" ", "%20"))
            self.assertEqual(st, 400, bad)
        st, _, _ = self.req("GET", "/api/render/sf?name=no.such.symbol.zz")
        self.assertEqual(st, 404)

    @unittest.skipUnless(sys.platform == "darwin", "needs Spotlight / apps")
    def test_apps_icons_and_customize(self):
        st, body, _ = self.req("GET", "/api/apps")
        self.assertEqual(st, 200)
        self.assertGreater(len(body["installed"]), 20)
        self.assertNotIn("path", body["installed"][0])  # paths stay server-side
        app = next(a for a in body["installed"] if a["bundleId"] == "com.apple.finder" or a["name"] == "Calculator")
        st, data, _ = self.req("GET", "/api/appicon?bundle=" + app["bundleId"])
        self.assertEqual((st, data[:4]), (200, b"\x89PNG"))
        st, _, _ = self.req("GET", "/api/appicon?bundle=../../etc")
        self.assertEqual(st, 404)
        calc = next((a for a in body["installed"] if a["bundleId"] == "com.apple.calculator"), None)
        if calc:
            st, res, _ = self.req("POST", "/api/apps/customize", body={"bundleId": "com.apple.calculator"})
            self.assertEqual(st, 200, res)
            self.assertTrue(res["created"])
            prof = next(p for p in res["store"]["profiles"] if p["id"] == res["profileId"])
            self.assertEqual(prof["matchBundleIds"], ["com.apple.calculator"])
            st, res2, _ = self.req("POST", "/api/apps/customize", body={"bundleId": "com.apple.calculator"})
            self.assertEqual((res2["created"], res2["profileId"]), (False, res["profileId"]))
        st, _, _ = self.req("POST", "/api/apps/customize", body={"bundleId": "not.an.app"})
        self.assertEqual(st, 404)

    def test_tabslot_and_system(self):
        for bad in ("bundle=com.evil&kind=icon&n=1", "bundle=com.brave.Browser&kind=x&n=1",
                    "bundle=com.brave.Browser&kind=icon&n=99", "bundle=com.brave.Browser&kind=icon&n=../1"):
            st, _, _ = self.req("GET", "/api/tabslot?" + bad)
            self.assertEqual(st, 400, bad)
        st, _, _ = self.req("GET", "/api/tabslot?bundle=com.brave.Browser&kind=icon&n=1")
        self.assertEqual(st, 404)
        st, body, _ = self.req("GET", "/api/system")
        self.assertEqual(st, 200)
        self.assertIn("tabs", body)

    def test_builtin_preset_takes_over_app(self):
        _, body, _ = self.req("GET", "/api/presets")
        self.assertEqual({b["id"] for b in body["builtin"]}, {"spotify-player", "music-player", "youtube-player", "claude-usage",
                                                             "mail-app", "settings-app", "notion-app", "photos-app", "podcasts-app"})
        # make another profile own Apple Music first
        _, state, _ = self.req("GET", "/api/state")
        store = state["store"]
        store["profiles"] = [p for p in store["profiles"] if p["id"] != "apple-music"]
        mp = next(p for p in store["profiles"] if p["id"] == "media-players")
        mp["matchBundleIds"].append("com.apple.Music")
        self.assertEqual(self.req("PUT", "/api/profiles", body=store)[0], 200)
        st, res, _ = self.req("POST", "/api/presets/builtin", body={"id": "music-player"})
        self.assertEqual(st, 200, res)
        prof = {p["id"]: p for p in res["store"]["profiles"]}
        self.assertEqual(prof["apple-music"]["matchBundleIds"], ["com.apple.Music"])
        self.assertNotIn("com.apple.Music", prof["media-players"]["matchBundleIds"])
        self.assertTrue(any("com.apple.Music" in n for n in res["notes"]))
        st, _, _ = self.req("POST", "/api/presets/builtin", body={"id": "nope"})
        self.assertEqual(st, 404)

    def test_card_endpoint_validation(self):
        for bad in ("kind=x&width=300", "kind=nowPlaying&width=5&source=spotify", "kind=nowPlaying&width=300&source=tidal",
                    "kind=claudeUsage&width=150&style=../x"):
            st, _, _ = self.req("GET", "/api/card?" + bad)
            self.assertEqual(st, 400, bad)

    def test_compiled_and_palette(self):
        st, body, _ = self.req("GET", "/api/compiled")
        self.assertEqual(st, 200)
        self.assertIsInstance(body, list)
        st, body, _ = self.req("GET", "/api/palette")
        self.assertIn("escape", body["widgets"])
        self.assertIn("play", body["media"])


if __name__ == "__main__":
    unittest.main()
