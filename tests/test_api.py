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

    def test_binds_loopback_only(self):
        self.assertEqual(self.srv.server_address[0], "127.0.0.1")

    def test_state_creates_defaults(self):
        st, body, r = self.req("GET", "/api/state")
        self.assertEqual(st, 200)
        self.assertEqual(len(body["store"]["profiles"]), 13)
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

    def test_compiled_and_palette(self):
        st, body, _ = self.req("GET", "/api/compiled")
        self.assertEqual(st, 200)
        self.assertIsInstance(body, list)
        st, body, _ = self.req("GET", "/api/palette")
        self.assertIn("escape", body["widgets"])
        self.assertIn("play", body["media"])


if __name__ == "__main__":
    unittest.main()
