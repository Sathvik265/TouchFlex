import copy
import json
import re
import unittest

from touchflex import compiler, defaults, mtmr, schema


def store_with(*profiles):
    return schema.normalize_store({"version": 1, "profiles": list(profiles)})


def prof(pid, ids=(), urls=(), buttons=None, fallback=False, enabled=True):
    return {"id": pid, "name": pid, "matchBundleIds": list(ids), "matchUrlPatterns": list(urls),
            "fallback": fallback, "enabled": enabled,
            "buttons": buttons if buttons is not None else [
                {"type": "button", "label": pid, "action": {"kind": "keyCombo", "combo": "cmd+["}}]}


class CompilerTest(unittest.TestCase):
    def setUp(self):
        self.default = schema.normalize_store(defaults.default_store(include_mine=False))

    def test_defaults_compile_and_validate(self):
        items = compiler.compile_items(self.default)
        self.assertGreater(len(items), 50)
        self.assertEqual(mtmr.validate_items(items), [])
        for it in items:
            self.assertIn("matchAppId", it)
            self.assertTrue(it["matchAppId"].startswith("^"), it["matchAppId"])
            re.compile(it["matchAppId"])

    def test_every_app_resolves_to_exactly_one_profile(self):
        apps = {"com.brave.Browser": "brave", "com.google.Chrome": "chrome", "com.apple.Safari": "safari",
                "org.videolan.vlc": "vlc", "com.spotify.client": "spotify", "com.colliderli.iina": "media-players",
                "com.apple.finder": "finder", "com.microsoft.VSCode": "vscode", "com.apple.Terminal": "terminal",
                "com.googlecode.iterm2": "iterm2", "com.apple.mail": "global", "com.apple.Notes": "global",
                # prefix/suffix tricks must not leak into a profile (regexes are anchored)
                "com.apple.SafariTechnologyPreview": "global", "xcom.apple.finder": "global",
                "com.apple.finder.helper": "global"}
        for bid, want in apps.items():
            self.assertEqual(compiler.resolve_profile(self.default, bid), [want], bid)

    def test_matchappid_semantics_mirror_mtmr(self):
        # MTMR: regex.firstMatch(in: frontApp) == nil -> hidden (unanchored search).
        st = store_with(prof("a", ["com.x.A"]), prof("fb", fallback=True, buttons=[
            {"type": "widget", "widget": "escape"}]))
        pats = compiler.profile_patterns(st)
        self.assertIsNotNone(re.search(pats["a"], "com.x.A"))
        self.assertIsNone(re.search(pats["a"], "com.xxA"))  # '.' is escaped
        self.assertIsNone(re.search(pats["fb"], "com.x.A"))
        self.assertIsNotNone(re.search(pats["fb"], "com.other"))

    def test_regex_entries(self):
        st = store_with(prof("jb", ["re:com\\.jetbrains\\..*"]), prof("fb", fallback=True))
        self.assertEqual(compiler.resolve_profile(st, "com.jetbrains.pycharm"), ["jb"])
        self.assertEqual(compiler.resolve_profile(st, "com.apple.mail"), ["fb"])

    def test_regex_with_alternation_is_grouped(self):
        st = store_with(prof("x", ["re:a\\.b|c\\.d", "com.e"]), prof("fb", fallback=True))
        self.assertEqual(compiler.resolve_profile(st, "c.d"), ["x"])
        self.assertEqual(compiler.resolve_profile(st, "zzc.d"), ["fb"])

    def test_fallback_without_others_matches_everything(self):
        st = store_with(prof("fb", fallback=True))
        self.assertEqual(compiler.profile_patterns(st)["fb"], "^")

    def test_url_only_profile_is_hidden_until_override(self):
        pats = compiler.profile_patterns(self.default)
        self.assertIsNone(pats["youtube-web"])
        items = compiler.compile_items(self.default)
        self.assertFalse(any("youtube" in json.dumps(i) for i in items if i.get("type") == "staticButton"
                             and i.get("matchAppId") is None))

    def test_override_moves_browser_to_url_profile(self):
        ov = {"com.brave.Browser": "youtube-web"}
        self.assertEqual(compiler.resolve_profile(self.default, "com.brave.Browser", overrides=ov), ["youtube-web"])
        self.assertEqual(compiler.resolve_profile(self.default, "com.google.Chrome", overrides=ov), ["chrome"])
        self.assertEqual(compiler.resolve_profile(self.default, "com.apple.mail", overrides=ov), ["global"])

    def test_override_to_unknown_profile_is_ignored(self):
        self.assertEqual(compiler.resolve_profile(self.default, "com.brave.Browser",
                                                  overrides={"com.brave.Browser": "nope"}), ["brave"])

    def test_disabled_profile_falls_back(self):
        raw = copy.deepcopy(defaults.default_store(include_mine=False))
        for p in raw["profiles"]:
            if p["id"] == "finder":
                p["enabled"] = False
        st = schema.normalize_store(raw)
        self.assertEqual(compiler.resolve_profile(st, "com.apple.finder"), ["global"])

    def test_action_mapping(self):
        b = lambda a: {"type": "button", "label": "x", "action": a}
        st = store_with(prof("p", ["a.b"], buttons=[
            b({"kind": "keyCombo", "combo": "cmd+shift+]"}),
            b({"kind": "keyCombo", "combo": "j"}),
            b({"kind": "media", "key": "play"}),
            b({"kind": "shell", "command": "echo 'a // b' && say hi"}),
            b({"kind": "appleScript", "script": 'tell application "Finder" to activate'}),
            b({"kind": "openUrl", "url": "https://example.com/?a=1"}),
            {"type": "volume"}, {"type": "brightness"},
            {"type": "widget", "widget": "time"},
            {"type": "scriptTitle", "lang": "shell", "source": "date", "refreshInterval": 2},
        ]))
        items = compiler.compile_items(st)
        a = [i.get("actions", [None])[0] for i in items]
        self.assertEqual(a[0], {"trigger": "singleTap", "action": "keyCombo", "keycode": 0x1E, "modifiers": ["shift", "command"]})
        self.assertEqual(a[1], {"trigger": "singleTap", "action": "keyPress", "keycode": 0x26})
        self.assertEqual(a[2], {"trigger": "singleTap", "action": "hidKey", "keycode": 16})
        self.assertEqual(a[3]["executablePath"], "/bin/sh")
        self.assertEqual(a[3]["shellArguments"], ["-c", "echo 'a // b' && say hi"])
        self.assertEqual(a[4]["actionAppleScript"], {"inline": 'tell application "Finder" to activate'})
        self.assertEqual(a[5], {"trigger": "singleTap", "action": "openUrl", "url": "https://example.com/?a=1"})
        self.assertEqual([i["type"] for i in items[6:]], ["volume", "brightness", "timeButton", "shellScriptTitledButton"])
        self.assertEqual(items[9]["source"], {"inline": "date"})
        self.assertEqual(mtmr.validate_items(items), [])

    def test_icons_and_style(self):
        st = store_with(prof("p", ["a.b"], buttons=[
            {"type": "button", "label": "Hi", "icon": "sf:play.fill", "color": "#FF0000", "width": 80, "align": "left", "bordered": False},
            {"type": "button", "label": "Go", "icon": {"kind": "emoji", "value": "🚀"}},
        ]))
        i0, i1 = compiler.compile_items(st)
        self.assertEqual(i0["image"], {"systemName": "play.fill"})
        self.assertEqual((i0["background"], i0["width"], i0["align"], i0["bordered"]), ("#ff0000", 80, "left", False))
        self.assertEqual(i1["title"], "🚀 Go")
        self.assertNotIn("image", i1)

    def test_long_action(self):
        st = store_with(prof("p", ["a.b"], buttons=[
            {"type": "button", "label": "x", "action": {"kind": "media", "key": "next"},
             "longAction": {"kind": "media", "key": "previous"}}]))
        acts = compiler.compile_items(st)[0]["actions"]
        self.assertEqual([a["trigger"] for a in acts], ["singleTap", "longTap"])

    def test_url_matching(self):
        m = compiler.url_matches
        self.assertTrue(m("youtube.com/watch", "https://www.youtube.com/watch?v=abc"))
        self.assertTrue(m("youtube.com", "https://m.youtube.com/"))
        self.assertFalse(m("youtube.com", "https://notyoutube.com/"))
        self.assertFalse(m("youtube.com", "https://youtube.com.evil.io/"))
        self.assertFalse(m("youtube.com/watch", "https://www.youtube.com/"))
        self.assertFalse(m("youtube.com", "https://evil.io/?u=https://youtube.com"))
        self.assertTrue(m("youtube.com", "https://user@youtube.com/x"))
        self.assertTrue(m("re:^https://example\\.org/", "https://example.org/a"))
        self.assertFalse(m("example.org", "about:blank"))
        self.assertEqual(compiler.url_profile_for(self.default, "https://www.netflix.com/watch/8001"), "netflix-web")
        self.assertIsNone(compiler.url_profile_for(self.default, "https://www.netflix.com/browse"))


if __name__ == "__main__":
    unittest.main()
