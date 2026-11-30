"""Several Touch Bar presets per profile, switched by the presetToggle button."""
import json
import re
import shlex
import unittest

from helpers import rb
import threading

import test_api
from helpers import SandboxTest
from touchflex import server
from touchflex import compiler, schema

TOG = {"type": "widget", "widget": "presetToggle", "align": "left", "params": {"showNumber": True}}


def key(label, combo):
    return {"type": "button", "label": label, "action": {"kind": "keyCombo", "combo": combo}}


def brave(active=0):
    return {"id": "brave", "name": "Brave", "matchBundleIds": ["com.brave.Browser"],
            "buttons": [dict(TOG), key("one", "cmd+1")],
            "morePresets": [{"name": "Media", "buttons": [dict(TOG), key("two", "cmd+2")]},
                            {"buttons": [dict(TOG), key("three", "cmd+3")]}],
            "activePreset": active}


def titles(items):
    return [i.get("title") for i in items if i["type"] == "staticButton"]


class PresetModelTest(unittest.TestCase):
    def test_defaults_single_preset(self):
        p = schema.normalize_store({"version": 1, "profiles": [
            {"id": "a", "name": "A", "buttons": [key("x", "cmd+x")]}]})["profiles"][0]
        self.assertEqual((p["presetName"], p["morePresets"], p["activePreset"]), ("Preset 1", [], 0))

    def test_names_and_clamping(self):
        b = dict(brave(), activePreset=9)
        p = schema.normalize_store({"version": 1, "profiles": [b]})["profiles"][0]
        self.assertEqual([m["name"] for m in p["morePresets"]], ["Media", "Preset 3"])
        self.assertEqual(p["activePreset"], 2)

    def test_too_many_presets_rejected(self):
        b = dict(brave(), morePresets=[{"buttons": []}] * schema.MAX_PRESETS)
        with self.assertRaises(schema.ValidationError):
            schema.normalize_store({"version": 1, "profiles": [b]})

    def test_compiles_only_the_live_preset(self):
        for active, label in ((0, "one"), (1, "two"), (2, "three")):
            st = schema.normalize_store({"version": 1, "profiles": [brave(active)]})
            items = compiler.compile_items(st)
            self.assertEqual(titles(items), [f"{active + 1}/3", label])

    def test_toggle_button_rainbow_apple_and_callback(self):
        st = schema.normalize_store({"version": 1, "profiles": [brave()]})
        tog = compiler.compile_items(st)[0]
        self.assertEqual(tog["image"], {"base64": compiler.toggle_icon_b64()})
        self.assertEqual(tog["actions"][0]["action"], "shellScript")
        cmd = shlex.split(tog["actions"][0]["shellArguments"][1])
        self.assertEqual(json.loads(cmd[cmd.index("-d") + 1]), {"profile": "brave"})
        self.assertTrue(re.match(r"http://127\.0\.0\.1:\d+/api/presets/cycle", cmd[cmd.index("-d") + 2]))

    def test_number_is_off_by_default(self):
        b = brave()
        for bs in [b["buttons"]] + [m["buttons"] for m in b["morePresets"]]:
            bs[0] = {"type": "widget", "widget": "presetToggle", "align": "left"}
        items = compiler.compile_items(schema.normalize_store({"version": 1, "profiles": [b]}))
        self.assertEqual(titles(items), ["", "one"])
        self.assertEqual(items[0]["width"], 44)

    def test_single_preset_toggle_has_no_number(self):
        st = schema.normalize_store({"version": 1, "profiles": [
            {"id": "a", "name": "A", "matchBundleIds": ["com.a"], "buttons": [dict(TOG)]}]})
        self.assertEqual(titles(compiler.compile_items(st)), [""])


class CycleApiTest(SandboxTest):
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

    req = test_api.ApiTest.req

    def test_toggle_cycles_1_2_3_1_and_applies(self):
        st, body, _ = self.req("PUT", "/api/profiles", body={"version": 1, "profiles": [brave()]})
        self.assertEqual(st, 200, body)
        self.req("POST", "/api/apply", body={})
        seen = []
        for _ in range(4):
            st, body, _ = self.req("POST", "/api/presets/cycle", body={"profile": "brave"})
            self.assertEqual(st, 200, body)
            seen.append(body["active"])
            self.assertEqual(titles(json.loads(rb(self.items)))[0], f"{body['active'] + 1}/3")
        self.assertEqual(seen, [1, 2, 0, 1])

    def test_jump_to_preset_and_errors(self):
        self.req("PUT", "/api/profiles", body={"version": 1, "profiles": [brave()]})
        st, body, _ = self.req("POST", "/api/presets/cycle", body={"profile": "brave", "to": 2})
        self.assertEqual((st, body["active"]), (200, 2))
        self.assertEqual(self.req("POST", "/api/presets/cycle", body={"profile": "brave", "to": 5})[0], 409)
        self.assertEqual(self.req("POST", "/api/presets/cycle", body={"profile": "nope"})[0], 404)
        self.assertEqual(self.req("POST", "/api/presets/cycle", raw=b"{}",
                                  headers={"Content-Type": "application/json"})[0], 403)  # needs X-TouchFlex

    def test_editor_save_keeps_live_preset(self):
        self.req("PUT", "/api/profiles", body={"version": 1, "profiles": [brave()]})
        self.req("POST", "/api/presets/cycle", body={"profile": "brave"})
        stale = brave(active=0)  # editor still has the old copy
        stale["buttons"][1]["label"] = "edited"
        st, body, _ = self.req("PUT", "/api/profiles", body={"version": 1, "profiles": [stale]})
        p = body["store"]["profiles"][0]
        self.assertEqual((p["activePreset"], p["buttons"][1]["label"]), (1, "edited"))
        # deleting a preset in the editor sends its own (re-indexed) activePreset
        stale = brave(active=0)
        stale["morePresets"] = stale["morePresets"][:1]
        _, body, _ = self.req("PUT", "/api/profiles", body={"version": 1, "profiles": [stale]})
        self.assertEqual(body["store"]["profiles"][0]["activePreset"], 0)
        self.assertEqual(len(body["layout"]["brave"]["presets"]), 2)


if __name__ == "__main__":
    unittest.main()
