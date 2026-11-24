import json
import os
import re
import subprocess
import sys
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
        pp, card, like, nxt, mlike, mcard, usage = items
        self.assertEqual(set(pp["alternativeImages"]), {"a", "b"})
        self.assertIn("player state is playing", pp["source"]["inline"])
        self.assertIn("playpause", pp["actions"][0]["actionAppleScript"]["inline"])
        self.assertTrue(card["image"]["filePath"].endswith("nowPlaying-spotify-300.png"))
        self.assertIn('does not start with "show"', card["source"]["inline"])
        self.assertEqual(like["actions"][0]["action"], "keyCombo")                 # Spotify: own shortcut
        self.assertIn("favorited", mlike["actions"][0]["actionAppleScript"]["inline"])  # Music: real state
        self.assertIn("activate", mcard["actions"][0]["actionAppleScript"]["inline"])
        self.assertTrue(usage["image"]["filePath"].endswith("claudeUsage-claude-170-big-used.png"))
        self.assertTrue(re.search(usage["matchAppId"], "com.anthropic.claudefordesktop"))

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
    def test_card_manager_renders_and_hides(self):
        st = schema.normalize_store({"version": 1, "profiles": [
            {"id": "am", "name": "M", "matchBundleIds": ["com.apple.Music"],
             "buttons": [W("nowPlaying", source="music", showArtwork=False), W("claudeUsage", style="bars")]}]})
        cfg = compiler.card_widgets(st)
        mgr = cards.CardManager()
        playing = {"state": "playing", "playing": True, "title": "Song", "artist": "Band", "album": "", "duration": 200,
                   "elapsed": 50, "extra": "false", "key": "1"}
        with mock.patch.object(cards, "read_player", return_value=playing):
            mgr.tick(cfg, ["am"], "com.apple.Music", now=1000)
        base = cards.card_base("nowPlaying", "music", 300)
        self.assertEqual(rb(base + ".state"), b"show")
        self.assertEqual(rb(base + ".png")[:4], b"\x89PNG")
        usage_base = cards.card_base("claudeUsage", "claude", 150, "bars-used")
        self.assertEqual(rb(usage_base + ".png")[:4], b"\x89PNG")  # "connect Claude Code" placeholder
        m1 = os.path.getmtime(base + ".png")
        with mock.patch.object(cards, "read_player", return_value=playing):
            mgr.tick(cfg, ["am"], "com.apple.Music", now=1002)  # same second of the song -> no redraw
        self.assertEqual(os.path.getmtime(base + ".png"), m1)
        with mock.patch.object(cards, "read_player", return_value=None):
            mgr.tick(cfg, ["am"], "com.apple.Music", now=1004)
        self.assertEqual(rb(base + ".state"), b"hide")


class BuiltinPresetsTest(SandboxTest):
    def test_builtins_valid_and_in_defaults(self):
        st = schema.normalize_store(defaults.default_store(include_mine=False))
        ids = [p["id"] for p in st["profiles"]]
        for pid in ("spotify", "apple-music", "youtube-web", "claude"):
            self.assertIn(pid, ids)
        self.assertEqual(compiler.resolve_profile(st, "com.apple.Music"), ["apple-music"])


if __name__ == "__main__":
    unittest.main()
