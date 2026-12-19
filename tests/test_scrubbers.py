"""Video timeline and photo slider (touchflex/scrubbers.py, app/mtmr_scrubber.swift)."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from touchflex import compiler, defaults, mtmr, palettes, schema, scrubbers

DARWIN = sys.platform == "darwin"
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def W(widget, **params):
    return {"type": "widget", "widget": widget, "label": "", "params": params}


def store(*profiles):
    return schema.normalize_store({"version": 1, "profiles": [
        dict({"matchUrlPatterns": []}, **p) for p in profiles]})


def scrubber_items(items):
    return [i for i in items if "touchflexScrubber" in i]


class SchemaTest(unittest.TestCase):
    def test_defaults_and_bad_params(self):
        st = store({"id": "m", "name": "M", "matchBundleIds": ["com.apple.TV"], "buttons": [W("timeline"), W("photoSlider")]})
        tl, ph = st["profiles"][0]["buttons"]
        self.assertEqual(tl["params"], {"source": "auto", "showTime": True, "refreshInterval": 1})
        self.assertEqual(ph["params"], {"keys": "leftRight", "stepWidth": 22})
        for bad in ({"source": "iina"}, {"refreshInterval": 0}, {"stepWidth": 500}, {"keys": "wasd"}):
            w = "photoSlider" if set(bad) & {"stepWidth", "keys"} else "timeline"
            with self.assertRaises(schema.ValidationError):
                schema.normalize_store({"version": 1, "profiles": [
                    {"id": "m", "name": "M", "matchBundleIds": ["com.apple.TV"], "matchUrlPatterns": [], "buttons": [W(w, **bad)]}]})

    def test_sliders_take_no_long_press(self):
        st = store({"id": "m", "name": "M", "matchBundleIds": ["com.apple.TV"], "buttons": [
            dict(W("timeline"), longAction={"kind": "keyCombo", "combo": "cmd+a"})]})
        self.assertEqual(st["profiles"][0]["buttons"][0]["longAction"], {"kind": "none"})
        self.assertFalse(schema.supports_long_press(st["profiles"][0]["buttons"][0]))

    def test_sources_match(self):
        self.assertEqual(set(schema.TIMELINE_SOURCES), {"auto", "browser", *scrubbers.APP_SOURCES})


class CompileTest(unittest.TestCase):
    def test_auto_follows_the_profiles_apps(self):
        st = store({"id": "m", "name": "Media", "buttons": [W("timeline")],
                    "matchBundleIds": ["com.apple.QuickTimePlayerX", "com.apple.TV", "com.colliderli.iina", "com.brave.Browser"]})
        warnings = []
        items = compiler.compile_items(st, warnings=warnings)
        self.assertEqual(mtmr.validate_items(items), [])
        tl = scrubber_items(items)
        # one per player the profile is for (IINA has no AppleScript), each limited to its app
        self.assertEqual(len(tl), 3)
        for it, bid in zip(tl, ["com.apple.QuickTimePlayerX", "com.apple.TV", "com.brave.Browser"]):
            self.assertEqual(it["type"], "appleScriptTitledButton")
            self.assertTrue(re.search(it["matchAppId"], bid))
            self.assertFalse(re.search(it["matchAppId"], "com.colliderli.iina"))
            sc = it["touchflexScrubber"]
            self.assertEqual(sc["mode"], "timeline")
            self.assertIn(bid, sc["read"]["inline"])
            self.assertIn("%POSITION%", sc["seek"]["inline"])
            self.assertEqual(it["width"], scrubbers.TIMELINE_WIDTH)
            # a plain MTMR runs the button's own script: a text timer from the same read script
            self.assertIn(sc["read"]["inline"].splitlines()[0], it["source"]["inline"])
            self.assertIn("tfClock", it["source"]["inline"])
        self.assertIn("execute active tab of front window javascript", tl[2]["touchflexScrubber"]["read"]["inline"])
        self.assertTrue(any("built-in MTMR" in w for w in warnings))

    def test_no_plain_mtmr_warning_inside_the_app(self):
        st = store({"id": "m", "name": "M", "matchBundleIds": ["com.apple.TV"], "buttons": [W("timeline"), W("photoSlider")]})
        warnings = []
        with mock.patch.dict(os.environ, {"TOUCHFLEX_MTMR_EMBEDDED": "0.28"}):
            compiler.compile_items(st, warnings=warnings)
        self.assertEqual(warnings, [])

    def test_explicit_source_and_nothing_to_follow(self):
        st = store({"id": "p", "name": "P", "matchBundleIds": ["com.apple.Photos"], "buttons": [W("timeline", source="vlc")]})
        (it,) = scrubber_items(compiler.compile_items(st))
        self.assertEqual(it["matchAppId"], "^(?:com\\.apple\\.Photos)$")
        self.assertIn("org.videolan.vlc", it["touchflexScrubber"]["read"]["inline"])
        warnings = []
        st = store({"id": "p", "name": "P", "matchBundleIds": ["com.apple.Photos"], "buttons": [W("timeline")]})
        self.assertEqual(scrubber_items(compiler.compile_items(st, warnings=warnings)), [])
        self.assertTrue(any("no player to follow" in w for w in warnings))

    def test_website_profile_waits_for_its_browser(self):
        st = store({"id": "yt", "name": "YouTube", "matchBundleIds": [], "matchUrlPatterns": ["youtube.com/watch"],
                    "buttons": [W("timeline", source="browser")]},
                   {"id": "d", "name": "Default", "fallback": True, "matchBundleIds": [], "buttons": []})
        warnings = []
        self.assertEqual(scrubber_items(compiler.compile_items(st, warnings=warnings)), [])
        self.assertFalse(any("no player" in w for w in warnings))
        items = compiler.compile_items(st, overrides={"com.apple.Safari": "yt"})
        (it,) = scrubber_items(items)
        self.assertTrue(re.search(it["matchAppId"], "com.apple.Safari"))
        self.assertIn("do JavaScript", it["touchflexScrubber"]["read"]["inline"])
        self.assertEqual(mtmr.validate_items(items), [])

    def test_photo_slider(self):
        st = store({"id": "p", "name": "Preview", "matchBundleIds": ["com.apple.Preview"], "buttons": [
            dict(W("photoSlider", keys="upDown", stepWidth=30), width=180, color="#202020")]})
        (it,) = scrubber_items(compiler.compile_items(st))
        self.assertEqual(it["touchflexScrubber"], {"mode": "jog", "stepWidth": 30, "keycodes": [126, 125], "accent": "#ffd60a"})
        self.assertEqual((it["width"], it["background"]), (180, "#202020"))
        self.assertEqual(it["source"]["inline"], 'return ""')  # a plain MTMR hides it

    def test_validator_checks_the_scrubber(self):
        base = {"type": "appleScriptTitledButton", "source": {"inline": 'return ""'}}
        ok = dict(base, touchflexScrubber={"mode": "jog", "keycodes": [123, 124]})
        self.assertEqual(mtmr.validate_items([ok]), [])
        for bad in ({"mode": "spin"}, {"mode": "jog", "keycodes": [123]},
                    {"mode": "timeline", "read": {"inline": "x"}, "seek": {"inline": "no placeholder"}},
                    {"mode": "timeline", "read": "x", "seek": {"inline": "%POSITION%"}}):
            self.assertNotEqual(mtmr.validate_items([dict(base, touchflexScrubber=bad)]), [], bad)
        self.assertNotEqual(mtmr.validate_items([{"type": "staticButton", "title": "", "touchflexScrubber": {"mode": "jog"}}]), [])

    def test_default_media_profile_and_palettes(self):
        st = schema.normalize_store(defaults.default_store())
        media = next(p for p in st["profiles"] if p["id"] == "media-players")
        self.assertIn("timeline", [b.get("widget") for b in media["buttons"]])
        apps = palettes.apps()
        for app, widget in (("QuickTime Player", "timeline"), ("TV", "timeline"), ("VLC", "timeline"),
                            ("YouTube (web)", "timeline"), ("Photos", "photoSlider"), ("Preview", "photoSlider")):
            self.assertIn(widget, [b.get("widget") for _, b in apps[app]["items"]], app)
        # every palette entry is a valid button
        for _, b in apps["Photos"]["items"][:1] + apps["QuickTime Player"]["items"][:1]:
            schema.normalize_store({"version": 1, "profiles": [
                {"id": "x", "name": "x", "matchBundleIds": ["a.b"], "matchUrlPatterns": [], "buttons": [b]}]})


class ScriptTest(unittest.TestCase):
    def test_vlc_seek_is_whole_seconds(self):
        self.assertIn("(%POSITION% as integer)", scrubbers.seek_script("vlc"))

    def test_spotify_duration_in_seconds(self):
        self.assertIn("/ 1000", scrubbers.read_script("spotify"))

    def test_browser_js_skips_netflix_and_live_streams(self):
        self.assertIn("netflix", scrubbers.BROWSER_READ_JS)
        self.assertIn("isFinite(x.duration)", scrubbers.BROWSER_READ_JS)
        # quotes are escaped for the AppleScript string
        script = scrubbers.read_script("browser", "com.google.Chrome")
        self.assertNotIn('"(()=>', script.replace('javascript "(()=>', ""))

    @unittest.skipUnless(DARWIN and os.path.exists("/usr/bin/osacompile"), "needs osacompile")
    def test_scripts_compile(self):
        """Apple's own compiler accepts every script (apps that are not installed are skipped)."""
        tmp = tempfile.mkdtemp(prefix="touchflex-scrub-")
        try:
            scripts = []
            for src in scrubbers.APP_SOURCES:
                scripts += [scrubbers.read_script(src), scrubbers.seek_script(src).replace("%POSITION%", "12.5"),
                            scrubbers.fallback_script(scrubbers.read_script(src))]
            for b in ("com.apple.Safari", "com.google.Chrome"):
                scripts += [scrubbers.read_script("browser", b), scrubbers.seek_script("browser", b).replace("%POSITION%", "1")]
            for i, s in enumerate(scripts):
                path = os.path.join(tmp, f"{i}.applescript")
                with open(path, "w", encoding="utf-8") as f:
                    f.write(s)
                r = subprocess.run(["/usr/bin/osacompile", "-o", os.devnull, path], capture_output=True, text=True, timeout=30)
                if r.returncode and "Can’t get application" in r.stderr:
                    continue  # app not installed on this Mac
                self.assertEqual(r.returncode, 0, f"{r.stderr}\n{s}")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class SwiftTest(unittest.TestCase):
    def test_patch_hooks_the_scrubber_in(self):
        with open(os.path.join(HERE, "app", "mtmr-patches", "touchflex.patch"), encoding="utf-8") as f:
            patch = f.read()
        self.assertIn("TouchFlexScrubberItem.make(identifier: identifier, json: itemJSONs[identifier])", patch)
        with open(os.path.join(HERE, "tools", "build_app.sh"), encoding="utf-8") as f:
            self.assertIn("app/mtmr_scrubber.swift", f.read())

    def test_swift_reads_what_python_writes(self):
        with open(os.path.join(HERE, "app", "mtmr_scrubber.swift"), encoding="utf-8") as f:
            swift = f.read()
        item = scrubbers.timeline_item("tv", None, 300, {"refreshInterval": 1, "showTime": True})
        for key in item["touchflexScrubber"]:
            self.assertIn(f'"{key}"', swift)
        for key in scrubbers.photo_item(200, {})["touchflexScrubber"]:
            self.assertIn(f'"{key}"', swift)
        self.assertIn("%POSITION%", swift)
        self.assertTrue(json.dumps(item))


if __name__ == "__main__":
    unittest.main()
