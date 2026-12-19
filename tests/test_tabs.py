import base64
import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
import unittest
from unittest import mock

from helpers import SandboxTest, rb, wb
from touchflex import compiler, engine, icons, macos, mtmr, schema, store, tabs

DARWIN = sys.platform == "darwin"


def png_bytes():
    """A real 32x32 PNG made with sips from an SF render (darwin only)."""
    return base64.b64decode(icons.render_sf("star.fill", 16, "#ffcc00"))


def profile_with(widgets, ids=("com.brave.Browser",)):
    return schema.normalize_store({"version": 1, "profiles": [{
        "id": "b", "name": "Brave", "matchBundleIds": list(ids),
        "buttons": [{"type": "widget", "widget": w, "label": "", "params": params} for w, params in widgets]}]})


class TabScriptTest(unittest.TestCase):
    def test_slot_items_compile_validate_and_hide_empty(self):
        st = profile_with([("tabIcons", {"maxTabs": 4}), ("tabPreviews", {"maxTabs": 3, "showTitles": True})],
                          ids=("com.brave.Browser", "com.apple.Safari"))
        items = compiler.compile_items(st)
        self.assertEqual(len(items), (4 + 3) * 2)
        self.assertEqual(mtmr.validate_items(items), [])
        it = items[0]
        self.assertEqual(it["type"], "appleScriptTitledButton")
        self.assertEqual(it["alternativeImages"]["img"], it["image"])
        self.assertTrue(it["image"]["filePath"].endswith("/com.brave.Browser/icon-1.png"))
        self.assertIn('return ""', it["source"]["inline"])           # empty title -> MTMR hides the slot
        self.assertIn('return {t, "img"}', it["source"]["inline"])    # icon label -> alternativeImages
        self.assertTrue(re.search(it["matchAppId"], "com.brave.Browser"))
        self.assertFalse(re.search(it["matchAppId"], "com.apple.Safari"))
        safari = [i for i in items if "Safari" in i["source"]["inline"]]
        self.assertIn("current tab of front window to tab 1", safari[0]["actions"][0]["actionAppleScript"]["inline"])

    def test_tab_widget_in_non_browser_profile_warns(self):
        st = profile_with([("tabIcons", {})], ids=("com.apple.finder",))
        w = []
        self.assertEqual(compiler.compile_items(st, warnings=w), [])
        self.assertTrue(any("not bound to a supported browser" in x for x in w))

    def test_url_override_routes_tab_widget(self):
        st = schema.normalize_store({"version": 1, "profiles": [
            {"id": "yt", "name": "YT", "matchUrlPatterns": ["youtube.com"],
             "buttons": [{"type": "widget", "widget": "tabIcons", "label": "", "params": {"maxTabs": 2}}]},
            {"id": "brave", "name": "Brave", "matchBundleIds": ["com.brave.Browser"], "buttons": [{"type": "widget", "widget": "escape"}]}]})
        self.assertEqual(compiler.compile_items(st, overrides={}), [{"type": "escape", "align": "left",
                                                                    "matchAppId": "^(?:com\\.brave\\.Browser)$"}])
        items = compiler.compile_items(st, overrides={"com.brave.Browser": "yt"})
        self.assertEqual(sum(1 for i in items if i["type"] == "appleScriptTitledButton"), 2)

    def test_tab_widgets_summary(self):
        st = profile_with([("tabIcons", {"maxTabs": 5}), ("tabPreviews", {"maxTabs": 9, "capture": True})])
        self.assertEqual(compiler.tab_widgets(st), {"com.brave.Browser": {"kinds": {"icon", "preview"}, "max": 9, "capture": True}})

    def test_params_validated(self):
        for bad in ({"maxTabs": 0}, {"maxTabs": 99}, {"capture": "yes"}, {"titleChars": 1}):
            with self.assertRaises(schema.ValidationError):
                profile_with([("tabPreviews", bad)])

    def test_parse_tabs(self):
        self.assertEqual(macos.parse_tabs("2\nhttps://a.b/\tA\n\tno url\n"), (2, [("https://a.b/", "A"), ("", "no url")]))
        self.assertIsNone(macos.parse_tabs(""))
        self.assertIsNone(macos.parse_tabs("error\n"))

    @unittest.skipUnless(DARWIN and os.path.exists("/usr/bin/osacompile"), "macOS")
    def test_generated_applescript_compiles(self):
        import tempfile
        out = os.path.join(tempfile.mkdtemp(), "x.scpt")
        for bid in ("com.brave.Browser", "com.google.Chrome", "com.apple.Safari"):
            for src in (tabs.slot_script(bid, 3, True, 12), tabs.slot_script(bid, 1, False, 12), tabs.tap_script(bid, 3)):
                r = subprocess.run(["/usr/bin/osacompile", "-o", out, "-e", src], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, (bid, src, r.stderr))


@unittest.skipUnless(DARWIN, "uses AppKit renderer + sips")
class TabAssetsTest(SandboxTest):
    def fake_favicon_db(self, url, png):
        path = os.path.join(self.tmp, "Favicons")
        c = sqlite3.connect(path)
        c.executescript("CREATE TABLE icon_mapping(id INTEGER PRIMARY KEY, page_url TEXT, icon_id INTEGER);"
                        "CREATE TABLE favicon_bitmaps(id INTEGER PRIMARY KEY, icon_id INTEGER, image_data BLOB, width INTEGER);")
        c.execute("INSERT INTO icon_mapping(page_url, icon_id) VALUES (?, 1)", (url,))
        c.execute("INSERT INTO favicon_bitmaps(icon_id, image_data, width) VALUES (1, ?, 32)", (png,))
        c.commit()
        c.close()
        return path

    def test_favicon_from_db_letter_fallback_and_slots(self):
        png = png_bytes()
        src = tabs.FaviconSource("com.brave.Browser")
        src.db = self.fake_favicon_db("https://www.youtube.com/watch?v=1", png)
        sources = {"com.brave.Browser": src}
        tab_list = [("https://www.youtube.com/watch?v=1", "YT"), ("https://example.org/", "Ex")]
        n = tabs.update_slots("com.brave.Browser", 2, tab_list, {"icon"}, 4, sources)
        self.assertEqual(n, 3)  # two icons + slots.txt
        p1, p2 = tabs.slot_path("com.brave.Browser", "icon", 1), tabs.slot_path("com.brave.Browser", "icon", 2)
        self.assertTrue(os.path.exists(p1) and os.path.exists(p2))
        self.assertFalse(os.path.exists(tabs.slot_path("com.brave.Browser", "icon", 3)))
        self.assertEqual(rb(p1)[:8], b"\x89PNG\r\n\x1a\n")
        # unchanged state -> no rewrites (MTMR reads these every second)
        self.assertEqual(tabs.update_slots("com.brave.Browser", 2, tab_list, {"icon"}, 4, sources), 0)
        # active tab moves -> both slots change (ring moves) + slots.txt (active index)
        self.assertEqual(tabs.update_slots("com.brave.Browser", 1, tab_list, {"icon"}, 4, sources), 3)
        # tab closed -> slot file removed
        tabs.update_slots("com.brave.Browser", 1, tab_list[:1], {"icon"}, 4, sources)
        self.assertFalse(os.path.exists(p2))

    def test_file_driven_scripts_name_their_files(self):
        """Every generated script that reads agent files lists them in
        "-- touchflex-watch" lines (TouchFlex's MTMR then runs it on change),
        and the agent replaces those files atomically."""
        from touchflex import cards
        st = profile_with([("tabIcons", {"maxTabs": 2, "swapWhileTyping": True}), ("tabPreviews", {"maxTabs": 2})])
        scripts = [it["source"]["inline"] for it in compiler.compile_items(st)
                   if it.get("type") == "appleScriptTitledButton"]
        scripts += [it["source"]["inline"] for it in cards.np_items("spotify", 300, "left", {}, None, None, None)]
        scripts.append(cards.usage_item("bars", "used", 200, "left", "")["source"]["inline"])
        self.assertTrue(scripts)
        for src in scripts:
            watched = [l[len("-- touchflex-watch "):] for l in src.split("\n") if l.startswith("-- touchflex-watch ")]
            self.assertIn(cards.started_file(), watched)
            for path in re.findall(r'POSIX file "([^"]+)"|tfRead\("([^"]+)"\)', src):
                p = path[0] or path[1]
                if p != cards.alive_file():  # time-based: the 15 s heartbeat and agent-started cover it
                    self.assertIn(os.path.dirname(p), {os.path.dirname(w) for w in watched}, p)
        # an unchanged update writes nothing into the slot folder (no directory event)
        if DARWIN:
            url = "https://a.example/"
            tl = [(url, "A"), ("https://b.example/", "B")]
            tabs.update_slots("com.brave.Browser", 1, tl, {"icon"}, 2, {})
            d = tabs.tabs_dir("com.brave.Browser")
            before = (os.stat(d).st_mtime_ns, sorted(os.listdir(d)))
            self.assertEqual(tabs.update_slots("com.brave.Browser", 1, tl, {"icon"}, 2, {}), 0)
            self.assertEqual((os.stat(d).st_mtime_ns, sorted(os.listdir(d))), before)
        # agent start replaces the signal file (a directory event), a running agent only touches agent.alive
        cards.touch_alive()
        first = os.stat(cards.started_file()).st_ino
        cards.touch_alive()
        self.assertEqual(os.stat(cards.started_file()).st_ino, first)

    def test_preview_uses_capture_then_falls_back_to_icon(self):
        shot = os.path.join(self.tmp, "shot.png")
        wb(shot, base64.b64decode(icons.render_sf("photo", 28, "#3399ff")))
        url = "https://a.example/"
        tabs.store_preview(url, shot)
        self.assertTrue(os.path.exists(tabs.preview_cache(url)))
        tabs.update_slots("com.apple.Safari", 1, [(url, "A"), ("https://b.example/", "B")], {"preview"}, 3, {})
        self.assertTrue(os.path.exists(tabs.slot_path("com.apple.Safari", "preview", 1)))
        self.assertTrue(os.path.exists(tabs.slot_path("com.apple.Safari", "preview", 2)))  # letter tile fallback

    def test_engine_tab_loop_updates_slots_without_writing_items(self):
        self.write_original()
        raw = store.load()
        raw["profiles"].insert(0, {"id": "bt", "name": "BT", "matchBundleIds": ["com.vivaldi.Vivaldi"],
                                   "buttons": [{"type": "widget", "widget": "tabIcons", "label": "", "params": {"maxTabs": 3}}]})
        store.save(raw)
        engine.save_state(activated=True, paused=False)
        eng = engine.Engine()
        stop = threading.Event()
        steps = iter([1, 2, 3])
        writes = []

        def front():
            try:
                next(steps)
                return "com.vivaldi.Vivaldi"
            except StopIteration:
                stop.set()
                return "com.vivaldi.Vivaldi"

        with mock.patch.object(macos, "frontmost_bundle_id", front), \
             mock.patch.object(macos, "browser_tabs", lambda b, timeout=3.0: (1, [("https://x.org/", "X"), ("https://y.org/", "Y")])), \
             mock.patch("touchflex.mtmr.write_items", lambda *a, **k: writes.append(1) or {"changed": True}), \
             mock.patch.object(stop, "wait", lambda t=None: stop.is_set()):
            eng.watch_loop(stop)
        self.assertEqual(writes, [])  # tab changes never rewrite items.json
        self.assertTrue(os.path.exists(tabs.slot_path("com.vivaldi.Vivaldi", "icon", 2)))
        self.assertEqual(eng.watch["tabs"]["com.vivaldi.Vivaldi"]["tabs"][1]["host"], "y.org")


@unittest.skipUnless(DARWIN, "uses AppKit renderer")
class IconOpsTest(SandboxTest):
    def test_tint_keeps_shape_and_changes_colour(self):
        star = icons.render_sf("star.fill", 16, "#ffffff")
        tinted = icons.tint_image(star, "#ff0000")
        self.assertNotEqual(tinted, star)
        self.assertEqual(base64.b64decode(tinted)[16:24], base64.b64decode(star)[16:24])  # same pixel size

    def test_button_icon_colour_recolours_png_but_theme_colour_does_not(self):
        star = icons.render_sf("star.fill", 16, "#ffffff")
        base = {"type": "button", "label": "", "icon": {"kind": "png", "value": star}}
        st = schema.normalize_store({"version": 1, "profiles": [{"id": "p", "name": "P", "matchBundleIds": ["a.b"], "iconColor": "#00ff00",
                                     "buttons": [base, dict(base, iconColor="#ff0000")]}]})
        a, b = compiler.compile_items(st)
        self.assertEqual(a["image"]["base64"], star)        # profile/theme colour leaves logos alone
        self.assertNotEqual(b["image"]["base64"], star)     # explicit button colour recolours

    def test_app_icons_batch(self):
        apps = [a for a in macos.all_apps() if a["bundleId"] in ("com.apple.finder", "com.apple.Safari", "com.apple.TextEdit")][:2]
        if not apps:
            self.skipTest("no standard apps found")
        icons.app_icons([(a["bundleId"], a["path"]) for a in apps], 32)
        for a in apps:
            p = icons.app_icon_path(a["bundleId"], a["path"], 32)
            self.assertEqual(rb(p)[:8], b"\x89PNG\r\n\x1a\n")


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(DARWIN, "macOS only")
class RealSystemTest(unittest.TestCase):
    """Unmocked: the watcher is useless if it cannot see the frontmost app."""

    def test_frontmost_bundle_id_is_real(self):
        bid = macos.frontmost_bundle_id()
        self.assertIsInstance(bid, str)
        self.assertRegex(bid, r"^[A-Za-z0-9.\-_]+$")


class SlotsFileTest(SandboxTest):
    def test_agent_writes_slot_titles_and_slots_read_them_first(self):
        tabs.write_slots_text("com.brave.Browser", 2, [("https://a.org/", "A\nb"), ("https://b.org/", "B")], 4)
        self.assertEqual(rb(tabs.slots_file("com.brave.Browser")).decode().splitlines(), ["2", "2", "A b", "B", "", ""])
        self.assertFalse(tabs.write_slots_text("com.brave.Browser", 2, [("https://a.org/", "A\nb"), ("https://b.org/", "B")], 4))
        script = tabs.slot_script("com.brave.Browser", 2, True, 12)
        self.assertLess(script.index("slots.txt"), script.index('tell application id "com.brave.Browser"'))
        self.assertIn('return {t, "off"}', script)  # TouchFlex not running: title text, blank image

    def test_bulk_tab_parse_and_errors(self):
        self.assertEqual(macos.parse_tabs("1\x1dhttps://x/\x1emissing value\x1dX\x1eY"), (1, [("https://x/", "X"), ("", "Y")]))
        with mock.patch.object(macos.subprocess, "run", side_effect=subprocess.TimeoutExpired("osascript", 6)):
            with self.assertRaises(macos.TabsError):
                macos.browser_tabs("com.brave.Browser")
