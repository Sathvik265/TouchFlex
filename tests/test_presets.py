import base64
import json
import os
import re
import struct
import sys
import unittest

from helpers import SandboxTest, rb
from touchflex import compiler, defaults, lenient_json, mtmr, presets, schema


def png_size(b64):
    raw = base64.b64decode(b64)
    assert raw[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", raw[16:24])


class LenientJsonTest(unittest.TestCase):
    def test_comments_and_trailing_commas(self):
        text = '''[ // first
          { "type": "escape", /* inline */ "title": "a // not a comment", },
          { "url": "https://x.y/*z*/", "q": "say \\"hi\\" // ok" },
        ]'''
        d = lenient_json.loads(text)
        self.assertEqual(d[0]["title"], "a // not a comment")
        self.assertEqual(d[1]["url"], "https://x.y/*z*/")
        self.assertEqual(d[1]["q"], 'say "hi" // ok')

    def test_bom_and_errors(self):
        self.assertEqual(lenient_json.loads("﻿[]"), [])
        with self.assertRaises(ValueError):
            lenient_json.loads("[{]")


class PresetLibraryTest(SandboxTest):
    def test_library_is_vendored_with_license(self):
        self.assertTrue(os.path.exists(os.path.join(presets.ROOT, "LICENSE")))
        self.assertIn(b"unencumbered", rb(os.path.join(presets.ROOT, "LICENSE")))

    def test_every_parseable_preset_imports_compiles_and_validates(self):
        listed = presets.list_presets(refresh=True)
        self.assertGreaterEqual(len(listed), 78)
        ok = [p for p in listed if not p.get("error")]
        self.assertGreaterEqual(len(ok), 78)
        all_items = []
        for i, p in enumerate(ok):
            prof, _ = presets.to_profile(p["id"])
            self.assertFalse(prof["enabled"], "imported presets must start disabled")
            prof = dict(prof, enabled=True, matchBundleIds=[f"test.app{i}"])
            st = schema.normalize_store({"version": 1, "profiles": [prof]})
            items = compiler.compile_items(st)
            self.assertEqual(mtmr.validate_items(items), [], p["id"])
            all_items += items
        self.assertGreater(len(all_items), 800)
        if sys.platform == "darwin":
            self.assertTrue(mtmr.regex_check({i["matchAppId"] for i in all_items}))

    def test_broken_presets_are_reported_not_imported(self):
        broken = [p for p in presets.list_presets() if p.get("error")]
        self.assertTrue(broken)
        with self.assertRaises(ValueError):
            presets.to_profile(broken[0]["id"])

    def test_external_images_are_inlined_from_the_preset_folder(self):
        # minimalistic.json points at ~/Pictures/mtmr/*.png; the files ship in minimalistic/mtmr/
        prof, warnings = presets.to_profile("minimalistic")
        imgs = [b["item"]["image"] for b in prof["buttons"] if "image" in b["item"]]
        self.assertTrue(imgs)
        self.assertTrue(all("base64" in i for i in imgs), imgs[:1])
        self.assertFalse(any("filePath" in json.dumps(b["item"]) and "Pictures" in json.dumps(b["item"]) for b in prof["buttons"]))

    def test_unknown_types_are_dropped_with_warning(self):
        warnings = []
        b = presets.items_to_buttons([{"type": "detele"}, {"type": "escape"}], {}, warnings)
        self.assertEqual([x["item"]["type"] for x in b], ["escape"])
        self.assertTrue(any("detele" in w for w in warnings))

    def test_analysis_flags_scripts_and_network(self):
        info = presets.analyse([
            {"type": "shellScriptTitledButton", "source": {"inline": "date"}},
            {"type": "staticButton", "title": "x", "action": "appleScript",
             "actionAppleScript": {"inline": 'do shell script "rm x"'}},
            {"type": "weather", "api_key": "k"},
            {"type": "group", "items": [{"type": "currency"}]},
        ])
        self.assertEqual(info["shell"], 2)
        self.assertEqual(info["appleScript"], 1)
        self.assertEqual(info["network"], ["currency", "weather"])
        self.assertTrue(info["apiKey"])


class CurrentSetupTest(SandboxTest):
    MINE = '[ {"type": "escape", "width": 60}, // mine\n {"type": "dock", "width": 220, "align": "left"}, ]'

    def test_live_items_become_enabled_fallback(self):
        self.write_original(self.MINE)
        st = schema.normalize_store(defaults.default_store())
        mine = next(p for p in st["profiles"] if p["id"] == "my-mtmr")
        self.assertTrue(mine["fallback"] and mine["enabled"])
        self.assertEqual([b["item"]["type"] for b in mine["buttons"]], ["escape", "dock"])
        self.assertEqual(compiler.resolve_profile(st, "com.apple.mail"), ["my-mtmr"])
        self.assertEqual(compiler.resolve_profile(st, "com.brave.Browser"), ["brave"])
        glob = next(p for p in st["profiles"] if p["id"] == "global")
        self.assertFalse(glob["enabled"])

    def test_backup_preferred_after_first_apply(self):
        self.write_original(self.MINE)
        mtmr.write_items(compiler.dumps(compiler.compile_store(defaults.default_store(include_mine=False))))
        prof, _ = defaults.current_mtmr_profile()
        self.assertEqual([b["item"]["type"] for b in prof["buttons"]], ["escape", "dock"])
        self.assertTrue(prof["source"].endswith("original-items.json"))

    def test_without_items_json_uses_generic_fallback(self):
        st = schema.normalize_store(defaults.default_store())
        self.assertNotIn("my-mtmr", [p["id"] for p in st["profiles"]])
        self.assertTrue(next(p for p in st["profiles"] if p["id"] == "global")["enabled"])

    def test_whole_setup_roundtrips_through_compiler(self):
        self.write_original(self.MINE)
        items = compiler.compile_store(defaults.default_store())
        # what an app without its own profile sees (identical items may be shared with other profiles)
        mine = [i for i in items if re.search(i["matchAppId"], "com.example.no-profile")]
        # the escape key is a button: fixed, so it is pinned (MTMR's left group) instead of scrolling
        self.assertEqual(mine[0], {"type": "escape", "width": 60, "align": "left", "matchAppId": mine[0]["matchAppId"]})


class RawItemAndWidgetTest(unittest.TestCase):
    def store(self, buttons, **profile):
        p = {"id": "p", "name": "P", "matchBundleIds": ["com.x.y"], "buttons": buttons}
        p.update(profile)
        return schema.normalize_store({"version": 1, "profiles": [p]})

    def test_raw_item_validation(self):
        with self.assertRaises(schema.ValidationError):
            self.store([{"type": "mtmr", "item": {"type": "staticButton"}}])  # no title
        with self.assertRaises(schema.ValidationError):
            self.store([{"type": "mtmr", "item": {"type": "group", "items": [{"type": "bogus"}]}}])
        with self.assertRaises(schema.ValidationError):
            self.store([{"type": "mtmr", "item": "escape"}])
        st = self.store([{"type": "mtmr", "item": {"type": "group", "title": "g", "items": [{"type": "escape"}, {"type": "close"}]}}])
        self.assertEqual(compiler.compile_items(st)[0]["items"][1], {"type": "close"})

    def test_item_matchappid_is_anded_with_profile(self):
        st = self.store([{"type": "mtmr", "item": {"type": "escape", "matchAppId": "Safari|y"}}],
                        matchBundleIds=["com.x.y", "com.apple.Safari"])
        pat = compiler.compile_items(st)[0]["matchAppId"]
        self.assertTrue(re.search(pat, "com.apple.Safari"))
        self.assertTrue(re.search(pat, "com.x.y"))
        self.assertFalse(re.search(pat, "org.Safari.other"))  # item matches, profile does not
        st = self.store([{"type": "mtmr", "item": {"type": "escape", "matchAppId": "Safari"}}],
                        matchBundleIds=["com.x.y", "com.apple.Safari"])
        self.assertFalse(re.search(compiler.compile_items(st)[0]["matchAppId"], "com.x.y"))

    def test_widget_params(self):
        st = self.store([
            {"type": "widget", "widget": "dock", "params": {"autoResize": True, "filter": "^(Safari|Mail)$"}, "width": 220},
            {"type": "widget", "widget": "time", "params": {"formatTemplate": "EEE HH:mm", "timeZone": "Europe/Rome"}},
            {"type": "widget", "widget": "weather", "params": {"units": "imperial", "icon_type": "images"}},
            {"type": "widget", "widget": "pomodoro", "params": {"workTime": 1200}},
        ])
        items = compiler.compile_items(st)
        self.assertEqual(items[0]["filter"], "^(Safari|Mail)$")
        self.assertEqual(items[1]["type"], "timeButton")
        self.assertEqual(items[1]["formatTemplate"], "EEE HH:mm")
        self.assertEqual((items[2]["units"], items[2]["icon_type"]), ("imperial", "images"))
        self.assertEqual(items[3]["workTime"], 1200)
        self.assertEqual(mtmr.validate_items(items), [])
        for bad in ({"units": "kelvin"}, {"nope": 1}, {"refreshInterval": 1}):
            with self.assertRaises(schema.ValidationError):
                self.store([{"type": "widget", "widget": "weather", "params": bad}])

    def test_width_scale_inheritance(self):
        btn = {"type": "button", "label": "x", "width": 100}
        raw = {"type": "mtmr", "item": {"type": "escape", "width": 60}}
        st = self.store([btn, raw], widthScale=0.5)
        self.assertEqual([i["width"] for i in compiler.compile_items(st)], [50, 30])
        st["settings"]["widthScale"] = 2.0
        st["profiles"][0]["widthScale"] = None
        self.assertEqual([i["width"] for i in compiler.compile_items(st)], [200, 120])
        with self.assertRaises(schema.ValidationError):
            self.store([btn], widthScale=5)
        with self.assertRaises(schema.ValidationError):
            self.store([dict(btn, iconSize=40)])


@unittest.skipUnless(sys.platform == "darwin", "uses osascript + sips")
class IconSizeTest(SandboxTest):
    def store(self, buttons, **profile):
        p = {"id": "p", "name": "P", "matchBundleIds": ["com.x.y"], "buttons": buttons}
        p.update(profile)
        return schema.normalize_store({"version": 1, "profiles": [p]})

    def test_sf_symbol_default_stays_native(self):
        st = self.store([{"type": "button", "label": "", "icon": "sf:play.fill"}])
        self.assertEqual(compiler.compile_items(st)[0]["image"], {"systemName": "play.fill"})

    def test_sf_symbol_rendered_at_size_on_mtmr_canvas(self):
        """MTMR fits every image into 24x24 pt, so custom sizes are drawn on a 24 pt (48 px) canvas."""
        big = self.store([{"type": "button", "label": "", "icon": "sf:play.fill", "iconSize": 22, "iconColor": "#ff8800"}])
        small = self.store([{"type": "button", "label": "", "icon": "sf:play.fill", "iconSize": 10}])
        a = compiler.compile_items(big)[0]["image"]["base64"]
        b = compiler.compile_items(small)[0]["image"]["base64"]
        self.assertEqual((png_size(a), png_size(b)), ((48, 48), (48, 48)))
        self.assertNotEqual(a, b)

    def test_profile_icon_size_resizes_raw_item_images(self):
        prof, _ = presets.to_profile("minimalistic")
        st = schema.normalize_store({"version": 1, "profiles": [dict(prof, enabled=True, matchBundleIds=["a.b"], iconSize=10)]})
        sizes = {png_size(i["image"]["base64"]) for i in compiler.compile_items(st) if "base64" in i.get("image", {})}
        self.assertEqual(sizes, {(48, 48)})  # 10 pt icon centred on MTMR's 24 pt box

    def test_unknown_symbol_falls_back_with_warning(self):
        st = self.store([{"type": "button", "label": "", "icon": "sf:no.such.symbol.xyz", "iconSize": 20}])
        warnings = []
        item = compiler.compile_items(st, warnings=warnings)[0]
        self.assertEqual(item["image"], {"systemName": "no.such.symbol.xyz"})
        self.assertTrue(warnings)


if __name__ == "__main__":
    unittest.main()
