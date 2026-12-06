import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from helpers import SandboxTest, rb, wb
from touchflex import cards, compiler, defaults, mtmr, palettes, schema, server

DARWIN = sys.platform == "darwin"


def W(widget, **params):
    return {"type": "widget", "widget": widget, "label": "", "params": params}


class ParseTest(unittest.TestCase):
    def test_parse_spotify_ms_and_decimal_comma(self):
        out = "playing\tSong\tArtist\tAlbum\t213000\t99,5\thttps://i.scdn.co/image/abc\tspotify:track:1"
        info = cards.parse_player("spotify", out)
        self.assertEqual((info["duration"], info["elapsed"], info["playing"]), (213.0, 99.5, True))
        self.assertIsNone(cards.parse_player("spotify", "stopped"))
        self.assertIsNone(cards.parse_player("music", ""))

    def test_parse_youtube(self):
        info = cards.parse_youtube(json.dumps({"t": "Title", "ch": "Chan", "id": "abc", "cur": 12, "dur": 100, "paused": True, "liked": True}))
        self.assertEqual((info["playing"], info["extra"], info["liked"]), (False, "https://i.ytimg.com/vi/abc/mqdefault.jpg", True))
        self.assertIsNone(cards.parse_youtube("not json"))
        self.assertIsNone(cards.parse_youtube(json.dumps({"t": "x"})))

    def test_art_url_allow_list(self):
        for bad in ("http://i.scdn.co/x", "https://evil.example/x.png", "file:///etc/passwd", "https://i.scdn.co.evil.io/x"):
            self.assertIsNone(cards.fetch_art_url(bad, "k" + bad))


class StatuslineTest(SandboxTest):
    SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "touchflex", "claude_statusline.py")

    def run_script(self, payload):
        r = subprocess.run([sys.executable, self.SCRIPT], input=json.dumps(payload), capture_output=True, text=True,
                           env=dict(os.environ, TOUCHFLEX_HOME=self.home))
        return r.stdout.strip()

    def test_saves_only_rate_limits_and_prints_status(self):
        now = int(time.time())
        out = self.run_script({"model": {"display_name": "Opus"}, "cwd": "/secret", "transcript_path": "/x",
                               "rate_limits": {"five_hour": {"used_percentage": 42.4, "resets_at": now + 3600},
                                               "seven_day": {"used_percentage": 81.6, "resets_at": now + 90000}}})
        self.assertEqual(out, "Opus · 5h 42% · 7d 82%")
        saved = json.loads(rb(cards.usage_file()))
        self.assertNotIn("/secret", json.dumps(saved))
        u = cards.read_claude_usage()
        self.assertEqual([r["label"] for r in u["rows"]], ["5h", "7d"])
        self.assertAlmostEqual(u["rows"][0]["used"], 42.4)
        self.assertFalse(u["stale"])

    def test_no_rate_limits_writes_nothing(self):
        self.assertEqual(self.run_script({"model": {"display_name": "Sonnet"}}), "Sonnet")
        self.assertFalse(os.path.exists(cards.usage_file()))
        self.assertFalse(cards.read_statusline_seen()["rate_limits"])  # but the run is recorded

    def test_card_text_when_connected_without_usage(self):
        settings = os.environ["TOUCHFLEX_CLAUDE_SETTINGS"]
        wb(settings, json.dumps({"statusLine": {"type": "command", "command": f'python3 "{cards.CLAUDE_SCRIPT}"'}}).encode())
        self.assertTrue(cards.claude_connected())
        self.assertTrue(server.claude_status()["connected"])
        st = schema.normalize_store({"version": 1, "profiles": [
            {"id": "c", "name": "C", "matchBundleIds": ["x"], "buttons": [W("claudeUsage", style="bars")]}]})
        mgr = cards.CardManager()
        mgr.tick(compiler.card_widgets(st), ["c"], "x", now=1000)
        self.assertIn("Terminal", rb(cards.usage_text_file("bars", "used")).decode())  # never ran (desktop app only)
        self.run_script({"model": {"display_name": "Sonnet"}})
        mgr.tick(compiler.card_widgets(st), ["c"], "x", now=1010)
        self.assertIn("No plan usage", rb(cards.usage_text_file("bars", "used")).decode())
        self.assertTrue(mgr.status[next(iter(mgr.status))]["connected"])

    def test_expired_window_reads_as_zero(self):
        os.makedirs(self.home, exist_ok=True)
        wb(cards.usage_file(), json.dumps({"rate_limits": {"five_hour": {"used_percentage": 90, "resets_at": time.time() - 5}},
                                           "updated_at": time.time() - 100}).encode())
        self.assertEqual(cards.read_claude_usage()["rows"][0]["used"], 0.0)

    def test_connect_and_disconnect_claude_code(self):
        settings = os.path.join(self.tmp, "claude", "settings.json")
        os.makedirs(os.path.dirname(settings))
        wb(settings, json.dumps({"model": "opus", "theme": "dark"}).encode())
        with mock.patch.dict(os.environ, {"TOUCHFLEX_CLAUDE_SETTINGS": settings}):
            st = server.claude_connect()
            self.assertTrue(st["connected"])
            d = json.loads(rb(settings))
            self.assertEqual((d["model"], d["theme"]), ("opus", "dark"))  # other settings kept
            self.assertIn("claude_statusline.py", d["statusLine"]["command"])
            self.assertTrue(os.path.exists(settings + ".touchflex-backup"))
            st = server.claude_connect(disconnect=True)
            self.assertFalse(st["connected"])
            self.assertNotIn("statusLine", json.loads(rb(settings)))
            # never replaces someone else's status line
            wb(settings, json.dumps({"statusLine": {"type": "command", "command": "~/my.sh"}}).encode())
            with self.assertRaises(ValueError):
                server.claude_connect()
            self.assertEqual(json.loads(rb(settings))["statusLine"]["command"], "~/my.sh")


class CompileTest(unittest.TestCase):
    def store(self):
        return schema.normalize_store({"version": 1, "profiles": [
            {"id": "sp", "name": "S", "matchBundleIds": ["com.spotify.client"], "buttons": [
                W("player", source="spotify", control="playPause"), W("nowPlaying", source="spotify"),
                W("player", source="spotify", control="like"), W("player", source="spotify", control="next")]},
            {"id": "am", "name": "M", "matchBundleIds": ["com.apple.Music"], "buttons": [
                W("player", source="music", control="like"), W("nowPlaying", source="music", tap="open")]},
            {"id": "cl", "name": "C", "matchBundleIds": ["com.anthropic.claudefordesktop"], "buttons": [W("claudeUsage", style="big")]}]})

    @unittest.skipUnless(DARWIN, "renders SF Symbols")
    def test_items(self):
        items = compiler.compile_items(self.store())
        self.assertEqual(mtmr.validate_items(items), [])
        # spotify: playPause, 3 now-playing buttons (art, title, time), like, next; music: like, 3; claude: 1
        self.assertEqual(len(items), 6 + 4 + 1)
        pp, art, title, tm, like, nxt = items[:6]
        self.assertEqual(set(pp["alternativeImages"]), {"a", "b"})
        self.assertIn("player state is playing", pp["source"]["inline"])
        self.assertIn("playpause", pp["actions"][0]["actionAppleScript"]["inline"])
        self.assertTrue(art["image"]["filePath"].endswith("nowPlaying-spotify-330-art.png"))
        self.assertIn("nowPlaying-spotify-330.title.txt", title["source"]["inline"])
        self.assertIn("nowPlaying-spotify-330.time.txt", tm["source"]["inline"])
        for it in (art, title, tm):
            self.assertIn("tfAlive()", it["source"]["inline"])          # hidden when TouchFlex is not running
            self.assertEqual(it["background"], cards.NP_TINT["spotify"])
        self.assertEqual(sum(i["width"] for i in (art, title, tm)) + 2, 330)
        self.assertEqual(like["actions"][0]["action"], "keyCombo")       # Spotify: own shortcut
        mlike = items[6]
        self.assertIn("favorited", mlike["actions"][0]["actionAppleScript"]["inline"])
        usage = items[-1]
        self.assertIn("claudeUsage-big-used.txt", usage["source"]["inline"])
        self.assertIn("base64", usage["image"])                          # Claude logo
        self.assertTrue(re.search(usage["matchAppId"], "com.anthropic.claudefordesktop"))

    @unittest.skipUnless(DARWIN, "osacompile")
    def test_card_scripts_compile(self):
        out = os.path.join(tempfile.mkdtemp(), "x.scpt")
        for it in compiler.compile_items(self.store()):
            for src in [it["source"]["inline"]] if it.get("source") else []:
                if "com.spotify.client" in src and not os.path.exists("/Applications/Spotify.app"):
                    continue  # needs Spotify's dictionary to compile
                r = subprocess.run(["/usr/bin/osacompile", "-o", out, "-e", src], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, (src[:200], r.stderr))

    def test_youtube_app_profile(self):
        """YouTube installed as a Brave app is its own bundle id; the card must still compile for it."""
        pwa = "com.brave.Browser.app.agimnkijcaahngcdmfeangaknmldooml"
        st = schema.normalize_store({"version": 1, "profiles": [{"id": "yt", "name": "YT", "matchBundleIds": [pwa],
                                                                 "buttons": [W("nowPlaying", source="youtube")]}]})
        w = []
        items = compiler.compile_items(st, warnings=w)
        self.assertEqual((len(items), w), (3, []))
        self.assertTrue(all(re.search(i["matchAppId"], pwa) for i in items))
        self.assertEqual(cards.parent_browser(pwa), "com.brave.Browser")
        self.assertIsNone(cards.parent_browser("com.evil.Browser.app.x"))

    def test_card_widgets_summary(self):
        cw = compiler.card_widgets(self.store())
        self.assertEqual(sorted((c["kind"], c["source"]) for c in cw),
                         [("claudeUsage", "claude"), ("nowPlaying", "music"), ("nowPlaying", "spotify")])

    def test_bad_params(self):
        for bad in ({"source": "tidal"}, {"control": "eject"}):
            with self.assertRaises(schema.ValidationError):
                schema.normalize_store({"version": 1, "profiles": [{"id": "p", "name": "P", "matchBundleIds": ["a.b"],
                                                                    "buttons": [W("player", **bad)]}]})


class PaletteTest(unittest.TestCase):
    def test_every_palette_item_is_a_valid_button(self):
        allb = []
        for items in list(palettes.categories().values()) + [a["items"] for a in palettes.apps().values()]:
            for label, b in items:
                self.assertIsInstance(label, str)
                allb.append(dict(b))
        self.assertGreater(len(allb), 250)
        for i, b in enumerate(allb):
            b["id"] = f"b{i}"
        for i in range(0, len(allb), 50):
            schema.normalize_store({"version": 1, "profiles": [{"id": "p", "name": "P", "matchBundleIds": ["com.brave.Browser"],
                                                                "buttons": allb[i:i + 50]}]})

    def test_app_palettes_cover_requested_apps(self):
        names = set(palettes.apps())
        for want in ("Finder", "VS Code", "Terminal", "iTerm2", "Netflix (web)", "YouTube (web)", "Spotify", "Apple Music", "Claude", "Safari"):
            self.assertIn(want, names)


@unittest.skipUnless(DARWIN, "renders with AppKit")
class AgentTest(SandboxTest):
    def test_card_manager_writes_text_and_hides(self):
        st = schema.normalize_store({"version": 1, "profiles": [
            {"id": "am", "name": "M", "matchBundleIds": ["com.apple.Music"],
             "buttons": [W("nowPlaying", source="music", showArtwork=False), W("claudeUsage", style="bars")]}]})
        cfg = compiler.card_widgets(st)
        mgr = cards.CardManager()
        playing = {"state": "playing", "playing": True, "title": "Song", "artist": "Band", "album": "", "duration": 200,
                   "elapsed": 50, "extra": "false", "key": "1"}
        with mock.patch.object(cards, "read_player", return_value=playing):
            mgr.tick(cfg, ["am"], "com.apple.Music", now=1000)
        f = cards.np_files("music", 330)
        self.assertEqual(rb(f["state"]), b"show")
        self.assertEqual(rb(f["title"]).decode(), "Song — Band")
        self.assertIn("0:50", rb(f["time"]).decode())
        self.assertIn("━", rb(f["time"]).decode())
        self.assertTrue(os.path.exists(cards.alive_file()))
        self.assertEqual(rb(cards.usage_text_file("bars", "used")), b"")     # not connected yet
        m1 = os.path.getmtime(f["title"])
        with mock.patch.object(cards, "read_player", return_value=playing):
            mgr.tick(cfg, ["am"], "com.apple.Music", now=1002)  # unchanged -> no rewrite
        self.assertEqual(os.path.getmtime(f["title"]), m1)
        with mock.patch.object(cards, "read_player", return_value=None):
            mgr.tick(cfg, ["am"], "com.apple.Music", now=1004)
        self.assertEqual(rb(f["state"]), b"hide")

    def test_text_fits_buttons(self):
        info = {"playing": True, "title": "A very long song title that cannot possibly fit", "artist": "Artist",
                "elapsed": 61, "duration": 3700}
        art, title_w, time_w = cards.np_layout(330)
        self.assertLessEqual(cards.text_width(cards.title_text(info, title_w)), title_w - 12)
        self.assertLessEqual(cards.text_width(cards.progress_text(info, time_w)), time_w - 12)
        self.assertTrue(cards.title_text(info, title_w).endswith("…"))
        self.assertIn("1:01:40", cards.progress_text(info, time_w))

    def test_usage_text(self):
        u = {"rows": [{"label": "5h", "used": 95.0, "reset": "1h"}, {"label": "7d", "used": 10.0, "reset": "3d"}], "stale": True}
        bars = cards.usage_text(u, "bars", "used")
        self.assertTrue(bars.startswith("🔴 5h") and "🟢 7d" in bars and bars.endswith("(old)"))
        self.assertIn("5%", cards.usage_text(u, "big", "left"))
        self.assertEqual(cards.usage_text(None, "bars", "used"), "")
        self.assertIn("Terminal", cards.usage_text(None, "bars", "used", connected=True))


class BuiltinPresetsTest(SandboxTest):
    def test_builtins_valid_and_in_defaults(self):
        st = schema.normalize_store(defaults.default_store(include_mine=False))
        ids = [p["id"] for p in st["profiles"]]
        for pid in ("spotify", "apple-music", "youtube-web", "claude"):
            self.assertIn(pid, ids)
        self.assertEqual(compiler.resolve_profile(st, "com.apple.Music"), ["apple-music"])


if __name__ == "__main__":
    unittest.main()


class AppleScriptSeparatorTest(unittest.TestCase):
    """Regression: inside `tell application "Brave"`, the bare word `tab` is the
    browser's tab class, not a tab character - replies came back as 'NOJStab…'."""

    def test_no_bare_tab_keyword(self):
        scripts = [cards.spotify_script(), cards.music_script()]
        for b in ("com.brave.Browser", "com.apple.Safari"):
            scripts.append(cards.youtube_read_script(b))
        for s in scripts:
            self.assertNotRegex(s, r"&\s*tab\s*&")

    def test_nojs_reply_parses(self):
        info = cards.parse_youtube("NOJS\tWhy Xbox is Dying - YouTube\thttps://www.youtube.com/watch?v=qV-JDd4V41k")
        self.assertEqual((info["title"], info["nojs"]), ("Why Xbox is Dying", True))
        self.assertTrue(info["extra"].endswith("/qV-JDd4V41k/mqdefault.jpg"))
