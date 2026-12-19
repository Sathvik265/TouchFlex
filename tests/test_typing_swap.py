"""Tab widgets that make way for text suggestions while you type."""
import os
import unittest

from helpers import SandboxTest
from touchflex import compiler, palettes, schema, text

BRAVE = "com.brave.Browser"


def store(params, bids=(BRAVE,)):
    return schema.normalize_store({"version": 1, "profiles": [
        {"id": "brave", "name": "Brave", "matchBundleIds": list(bids),
         "buttons": [{"type": "widget", "widget": "tabIcons", "params": params}]}]})


class CompileSwapTest(SandboxTest):
    def test_off_by_default(self):
        st = store({"maxTabs": 3})
        items = compiler.compile_items(st)
        self.assertEqual(len(items), 3)
        self.assertNotIn("typing.txt", items[0]["source"]["inline"])
        self.assertEqual(items[0]["refreshInterval"], 1.0)
        self.assertEqual(compiler.text_widgets(st), {})
        self.assertEqual(compiler.typing_watch(st), {})

    def test_swap_adds_gated_suggestion_slots(self):
        st = store({"maxTabs": 3, "swapWhileTyping": True, "suggestSlots": 2, "typingIdle": 6})
        items = compiler.compile_items(st)
        tabs, sugg = items[:3], items[3:]
        self.assertEqual(len(sugg), 2)
        for it in tabs:  # tabs hide while typing
            self.assertIn(f"-- touchflex-watch {text.typing_file()}\n", it["source"]["inline"])
            self.assertEqual(it["refreshInterval"], 1.0)
        for i, it in enumerate(sugg):  # suggestions show only while typing
            src = it["source"]["inline"]
            code = "".join(l + "\n" for l in src.split("\n") if not l.startswith("-- touchflex-watch "))
            self.assertTrue(code.startswith("set ok to false"))
            # re-run when the suggestions or typing state change, not on a timer
            self.assertIn(f"-- touchflex-watch {text.suggest_file()}\n", src)
            self.assertIn(f"-- touchflex-watch {text.typing_file()}\n", src)
            self.assertIn(text.typing_file(), src)
            self.assertIn('if not ok then return ""', src)
            self.assertIn(f"item {i + 1} of ls", src)
            self.assertIn("com\\.brave\\.Browser", it["matchAppId"])
        self.assertEqual(compiler.text_widgets(st), {"brave": 2})
        self.assertEqual(compiler.typing_watch(st), {"brave": 6.0})

    def test_param_validation(self):
        for bad in ({"suggestSlots": 9}, {"typingIdle": -1}, {"swapWhileTyping": "yes"}):
            with self.assertRaises(schema.ValidationError):
                store(bad)

    def test_palette_entry_is_valid(self):
        probs = []
        b = dict(palettes.apps()["Brave / Chrome"]["items"])["Tab icons ⇄ suggestions while typing"]
        nb = schema.normalize_button(b, "x", probs)
        self.assertEqual(probs, [])
        self.assertTrue(nb["params"]["swapWhileTyping"])


class TrackTest(SandboxTest):
    def read(self):
        with open(text.typing_file()) as f:
            return f.read()

    def test_started_and_stopped(self):
        s = text.Suggester()
        s.watch_idle = 4
        s.track(True, 1, "a", now=0)        # cursor arrives in a field: not typing yet
        self.assertFalse(s.typing)
        self.assertEqual(self.read(), "0\n")
        s.track(True, 1, "b", now=1)        # text changed: typing started
        self.assertTrue(s.typing)
        self.assertEqual(self.read(), "1\n")
        s.track(True, 1, "b", now=4.5)      # quiet, but under the idle time
        self.assertTrue(s.typing)
        s.track(True, 1, "b", now=5.1)      # stopped
        self.assertFalse(s.typing)
        self.assertEqual(self.read(), "0\n")
        s.track(True, 1, "c", now=6)        # starts again
        self.assertTrue(s.typing)
        s.track(False, None, None, now=6.2)  # cursor left the field: back to tabs at once
        self.assertFalse(s.typing)

    def test_idle_zero_waits_for_the_cursor_to_leave(self):
        s = text.Suggester()
        s.watch_idle = 0
        s.track(True, 1, "a", now=0)
        s.track(True, 1, "b", now=1)
        s.track(True, 1, "b", now=500)
        self.assertTrue(s.typing)
        s.track(True, 2, "z", now=501)       # another field: same state, new baseline
        self.assertTrue(s.typing)
        s.track(False, None, None, now=502)
        self.assertFalse(s.typing)

    def test_turning_the_watch_off_resets(self):
        s = text.Suggester()
        s.thread = object()  # no poller thread in tests
        s.set_visible(3, 4)
        s.track(True, 1, "a", now=0)
        s.track(True, 1, "b", now=1)
        self.assertTrue(s.typing)
        s.set_visible(0)
        self.assertFalse(s.typing)
        self.assertEqual(self.read(), "0\n")


if __name__ == "__main__":
    unittest.main()
