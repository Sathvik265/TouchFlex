"""Shared items (one MTMR instance across apps), fixed/scrollable placement,
the preset element library and the AppleScript helper client."""
import json
import os
import re
import sys
import unittest

from touchflex import compiler, defaults, macos, presets, schema

BRIGHT = {"type": "brightness", "width": 140, "align": "right"}


def btn(label, **kw):
    b = {"type": "button", "label": label, "action": {"kind": "keyCombo", "combo": "cmd+c"}}
    b.update(kw)
    return b


def store_with(*profiles):
    return schema.normalize_store({"version": 1, "profiles": list(profiles)})


def prof(pid, ids, buttons, fallback=False):
    return {"id": pid, "name": pid, "matchBundleIds": list(ids), "matchUrlPatterns": [], "fallback": fallback,
            "enabled": True, "buttons": buttons}


def visible(items, bid):
    out = {"left": [], "center": [], "right": []}
    for it in items:
        if re.search(it["matchAppId"], bid):
            out[it["align"]].append(compiler._item_sig(it))
    return out


class ShareTest(unittest.TestCase):
    def unshared(self, st, ov=None):
        orig = compiler.share_items
        compiler.share_items = lambda e: [it for _, it in e]
        try:
            return compiler.compile_items(st, ov)
        finally:
            compiler.share_items = orig

    def test_identical_widget_written_once_for_all_apps(self):
        st = store_with(prof("a", ["com.a"], [btn("A"), dict(BRIGHT)]), prof("b", ["com.b"], [btn("B"), dict(BRIGHT)]),
                        prof("c", ["com.c"], [dict(BRIGHT), btn("C")]))
        items = compiler.compile_items(st)
        bright = [i for i in items if i["type"] == "brightness"]
        self.assertEqual(len(bright), 1)
        for bid in ("com.a", "com.b", "com.c"):
            self.assertTrue(re.search(bright[0]["matchAppId"], bid))
        self.assertFalse(re.search(bright[0]["matchAppId"], "com.d"))
        self.assertTrue(bright[0]["matchAppId"].startswith("^"))

    def test_sharing_never_changes_what_an_app_shows(self):
        st = schema.normalize_store(defaults.default_store(include_mine=False))
        apps = {b for p in st["profiles"] for b in p["matchBundleIds"] if not b.startswith("re:")} | {"com.example.x"}
        for ov in ({}, {"com.brave.Browser": "youtube-web"}):
            shared, plain = compiler.compile_items(st, ov), self.unshared(st, ov)
            self.assertLess(len(shared), len(plain))
            for bid in apps:
                self.assertEqual(visible(shared, bid), visible(plain, bid), bid)

    def test_conflicting_order_is_not_merged(self):
        x, y = btn("X", align="left"), btn("Y", align="left")
        st = store_with(prof("a", ["com.a"], [dict(x), dict(y)]), prof("b", ["com.b"], [dict(y), dict(x)]))
        items = compiler.compile_items(st)
        for bid in ("com.a", "com.b"):
            self.assertEqual(visible(items, bid), visible(self.unshared(st), bid))
        self.assertEqual(len(items), 3)  # one of X/Y is shared, the other cannot be

    def test_shared_patterns_pass_icu(self):
        from touchflex import mtmr
        st = schema.normalize_store(defaults.default_store(include_mine=False))
        pats = sorted({i["matchAppId"] for i in compiler.compile_items(st)})
        icu = mtmr.icu_check(pats)
        if icu is None:
            self.skipTest("ICU check needs macOS")
        self.assertEqual([p for p, ok in icu.items() if not ok], [])


class PlacementTest(unittest.TestCase):
    def test_defaults_fixed_buttons_scrollable_widgets(self):
        p = store_with(prof("a", ["com.a"], [
            btn("one"), {"type": "widget", "widget": "tabIcons"}, {"type": "widget", "widget": "time", "align": "right"},
            {"type": "widget", "widget": "escape"}, {"type": "mtmr", "item": {"type": "staticButton", "title": "x"}},
            {"type": "mtmr", "item": {"type": "cpu"}}]))["profiles"][0]
        self.assertEqual([b["scroll"] for b in p["buttons"]],
                         ["fixed", "scrollable", "fixed", "fixed", "fixed", "scrollable"])

    def test_fixed_middle_pins_beside_scroll_area(self):
        p = store_with(prof("a", ["com.a"], [
            {"type": "widget", "widget": "escape", "align": "left"}, btn("before"),
            {"type": "widget", "widget": "tabIcons"}, btn("between"), btn("swipe me", scroll="scrollable"),
            btn("after"), btn("pinned", align="right")]))["profiles"][0]
        zones, overflow = compiler.button_zones(p)
        self.assertEqual(zones, ["left", "left", "center", "left", "center", "right", "right"])
        self.assertFalse(overflow)

    def test_too_wide_fixed_items_scroll_instead(self):
        p = store_with(prof("a", ["com.a"], [btn(f"b{i}", width=120) for i in range(12)]))["profiles"][0]
        zones, overflow = compiler.button_zones(p)
        self.assertTrue(overflow)
        self.assertEqual(set(zones), {"center"})

    def test_compiled_align_follows_zone(self):
        st = store_with(prof("a", ["com.a"], [btn("k"), btn("s", scroll="scrollable")]))
        self.assertEqual([i["align"] for i in compiler.compile_items(st)], ["left", "center"])

    def test_invalid_scroll_rejected(self):
        with self.assertRaises(schema.ValidationError):
            store_with(prof("a", ["com.a"], [btn("k", scroll="sideways")]))


class LongPressTest(unittest.TestCase):
    LOCK = {"kind": "keyCombo", "combo": "ctrl+cmd+q"}

    def compiled(self, *buttons):
        return compiler.compile_items(store_with(prof("a", ["com.a"], list(buttons))))

    def test_widget_long_press_compiles_to_longtap(self):
        (clock,) = self.compiled({"type": "widget", "widget": "time", "longAction": self.LOCK})
        self.assertEqual(clock["actions"], [{"trigger": "longTap", "action": "keyCombo", "keycode": 12,
                                             "modifiers": ["control", "command"]}])

    def test_card_segments_and_raw_items_get_it(self):
        sleep = {"kind": "shell", "command": "pmset sleepnow"}
        items = self.compiled({"type": "widget", "widget": "nowPlaying", "params": {"source": "music"}, "longAction": sleep},
                              {"type": "mtmr", "item": {"type": "battery"}, "longAction": sleep})
        self.assertEqual(len(items), 4)  # 3 card segments + battery
        for it in items:
            self.assertEqual(it["actions"][-1]["trigger"], "longTap")
            self.assertEqual(it["actions"][-1]["shellArguments"], ["-c", "pmset sleepnow"])

    def test_unsupported_items_have_none(self):
        st = store_with(prof("a", ["com.a"], [{"type": "widget", "widget": "dock", "longAction": self.LOCK},
                                              {"type": "mtmr", "item": {"type": "volume"}, "longAction": self.LOCK}]))
        self.assertEqual([b["longAction"] for b in st["profiles"][0]["buttons"]], [{"kind": "none"}] * 2)
        self.assertTrue(all("actions" not in it for it in compiler.compile_items(st)))
        self.assertFalse(schema.supports_long_press(st["profiles"][0]["buttons"][0]))

    def test_existing_widget_actions_kept(self):
        (esc,) = self.compiled({"type": "mtmr", "item": {"type": "staticButton", "title": "x", "actions": [
            {"trigger": "singleTap", "action": "keyPress", "keycode": 53}]}, "longAction": self.LOCK})
        self.assertEqual([a["trigger"] for a in esc["actions"]], ["singleTap", "longTap"])


class WidgetLookTest(unittest.TestCase):
    def compile_one(self, **b):
        b.setdefault("type", "widget")
        st = store_with(prof("a", ["com.a"], [b]))
        return compiler.compile_items(st)[0]

    def test_key_widget_takes_label_icon_background_border(self):
        it = self.compile_one(widget="escape", label="ESC", color="#ff0000", border="off",
                              icon={"kind": "sf", "value": "escape"})
        self.assertEqual((it["title"], it["background"], it["bordered"], it["image"]),
                         ("ESC", "#ff0000", False, {"systemName": "escape"}))

    def test_only_what_the_widget_keeps(self):
        clock = self.compile_one(widget="time", label="x", color="#00ff00", icon={"kind": "sf", "value": "clock"})
        self.assertNotIn("title", clock)  # the clock rewrites its title every second
        self.assertEqual((clock["background"], clock["image"]), ("#00ff00", {"systemName": "clock"}))
        dnd = self.compile_one(widget="dnd", color="#0000ff", icon={"kind": "sf", "value": "moon"})
        self.assertNotIn("image", dnd)    # DnD swaps its own on/off image
        cpu = self.compile_one(widget="cpu", color="#0000ff")
        self.assertNotIn("background", cpu)  # CPU colours its background by load
        dock = self.compile_one(widget="dock", color="#0000ff", icon={"kind": "sf", "value": "moon"}, border="on")
        self.assertEqual(set(dock) - {"matchAppId", "align", "type"}, set())

    def test_defaults_leave_widgets_unchanged(self):
        clock = self.compile_one(widget="time")
        self.assertEqual(set(clock) - {"matchAppId"}, {"type", "formatTemplate", "align"})

    def test_bad_border_rejected(self):
        with self.assertRaises(schema.ValidationError):
            store_with(prof("a", ["com.a"], [{"type": "widget", "widget": "time", "border": "thick"}]))


class ElementLibraryTest(unittest.TestCase):
    def test_presets_split_into_valid_elements(self):
        els = presets.list_elements()
        self.assertGreater(len(els), 500)
        kinds = {e["kind"] for e in els}
        self.assertEqual(kinds, {"button", "widget"})
        self.assertEqual(len({e["id"] for e in els}), len(els))
        for e in els[:: max(1, len(els) // 40)]:
            b = presets.element_button(e["id"])
            self.assertNotIn("matchAppId", b["item"])
            self.assertNotIn("__hint", b["item"])
            st = store_with(prof("a", ["com.a"], [b]))  # validates against MTMR's decoder rules
            self.assertEqual(len(st["profiles"][0]["buttons"]), 1)
            self.assertEqual(schema.element_kind(st["profiles"][0]["buttons"][0]), e["kind"])

    def test_screenshot_buttons_in_palette(self):
        from touchflex import palettes
        cat = palettes.categories()["Screenshot & System"]
        combos = {b["action"].get("combo") for _, b in cat if b["type"] == "button"}
        self.assertTrue({"ctrl+cmd+shift+4", "cmd+shift+4", "cmd+shift+3", "cmd+shift+5"} <= combos)


FAKE_HELPER = r'''#!/usr/bin/env python3
import json, sys, time
for line in sys.stdin:
    req = json.loads(line)
    if req.get("op") == "front":
        out = {"ok": True, "out": "com.example.front"}
    elif "hang" in req.get("src", ""):
        time.sleep(30); continue
    elif "deny" in req.get("src", ""):
        out = {"ok": False, "err": "Not authorized", "num": -1743}
    else:
        out = {"ok": True, "out": "echo:" + req.get("src", "")}
    sys.stdout.write(json.dumps(out) + "\n"); sys.stdout.flush()
'''


@unittest.skipIf(sys.platform == "win32", "posix only")
class HelperClientTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.dir = tempfile.mkdtemp()
        self.exe = os.path.join(self.dir, "helper")
        with open(self.exe, "w") as f:
            f.write(FAKE_HELPER.replace("#!/usr/bin/env python3", "#!" + sys.executable))
        os.chmod(self.exe, 0o755)
        self.old = os.environ.get("TOUCHFLEX_HELPER")
        os.environ["TOUCHFLEX_HELPER"] = self.exe

    def tearDown(self):
        h = macos.helper()
        if h:
            with h.lock:
                h._kill()
        if self.old is None:
            os.environ.pop("TOUCHFLEX_HELPER", None)
        else:
            os.environ["TOUCHFLEX_HELPER"] = self.old
        macos._helper = None

    def test_runs_scripts_and_frontmost_through_helper(self):
        self.assertEqual(macos.run_applescript("return 1"), (True, "echo:return 1", ""))
        self.assertEqual(macos.frontmost_bundle_id(), "com.example.front")
        ok, _, err = macos.run_applescript("deny")
        self.assertFalse(ok)
        self.assertIn("-1743", err)

    def test_hung_script_times_out_and_helper_restarts(self):
        import subprocess
        with self.assertRaises(subprocess.TimeoutExpired):
            macos.run_applescript("hang", timeout=0.5)
        self.assertEqual(macos.run_applescript("again"), (True, "echo:again", ""))


if __name__ == "__main__":
    unittest.main()
