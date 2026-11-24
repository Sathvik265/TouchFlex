import json
import threading
import unittest
from unittest import mock

from helpers import SandboxTest
from touchflex import engine, macos, store


class WatcherTest(SandboxTest):
    """Drives Engine.watch_loop with a fake frontmost app / tab URL."""

    def run_loop(self, script, activated=True):
        self.url_queries = []
        self.write_original()
        store.load()
        if activated:
            engine.save_state(activated=True, paused=False)
        eng = engine.Engine()
        stop = threading.Event()
        steps = iter(script)
        current = {"bid": None, "url": None}
        writes = []

        def fake_front():
            try:
                current["bid"], current["url"] = next(steps)
            except StopIteration:
                stop.set()
            return current["bid"]

        def fake_url(bid, timeout=2.0):
            self.url_queries.append(bid)
            if current["url"] == "DENIED":
                raise macos.AutomationDenied(bid)
            return current["url"]

        def fake_write(data, **kw):
            writes.append(json.loads(data))
            return {"changed": True}

        with mock.patch.object(macos, "frontmost_bundle_id", fake_front), \
             mock.patch.object(macos, "browser_url", fake_url), \
             mock.patch("touchflex.mtmr.write_items", fake_write), \
             mock.patch.object(stop, "wait", lambda t=None: stop.is_set()):
            eng.watch_loop(stop)
        return eng, writes

    def test_debounced_override_switch(self):
        yt = "https://www.youtube.com/watch?v=1"
        eng, writes = self.run_loop([
            ("com.brave.Browser", "https://example.com"),
            ("com.brave.Browser", yt),          # seen once: not yet
            ("com.brave.Browser", yt),          # seen twice: switch
            ("com.brave.Browser", yt),
            ("com.apple.finder", None),         # leaving the browser keeps the override (no churn)
            ("com.brave.Browser", "https://example.com"),
            ("com.brave.Browser", "https://example.com"),  # back to normal
        ])
        self.assertEqual(len(writes), 2)
        # first write: the YouTube "k" (play/pause) button now matches Brave
        k = [i for i in writes[0] if i.get("actions", [{}])[0] == {"trigger": "singleTap", "action": "keyPress", "keycode": 0x28}
             and i["matchAppId"] == "^(?:com\\.brave\\.Browser)$"]
        self.assertEqual(len(k), 1)
        # second write: back to normal, YouTube profile not emitted at all
        self.assertFalse(any(i.get("actions", [{}])[0] == {"trigger": "singleTap", "action": "keyPress", "keycode": 0x28} for i in writes[1]))
        self.assertEqual(eng.overrides, {})

    def test_first_run_without_profiles_json(self):
        """Regression: watcher crashed when ~/.touchflex/profiles.json did not exist yet."""
        self.write_original()
        eng = engine.Engine()
        stop = threading.Event()
        steps = iter([("com.apple.finder", None)] * 2)

        def fake_front():
            try:
                return next(steps)[0]
            except StopIteration:
                stop.set()

        errors = []
        with mock.patch.object(macos, "frontmost_bundle_id", fake_front), \
             mock.patch.object(stop, "wait", lambda t=None: stop.is_set()), \
             mock.patch.object(engine.log, "exception", lambda *a, **k: errors.append(a)):
            eng.watch_loop(stop)
        self.assertEqual(errors, [])

    def test_flapping_url_does_not_write(self):
        yt = "https://www.youtube.com/watch?v=1"
        _, writes = self.run_loop([
            ("com.brave.Browser", yt), ("com.brave.Browser", "https://a.com"),
            ("com.brave.Browser", yt), ("com.brave.Browser", "https://a.com"),
        ])
        self.assertEqual(writes, [])

    def test_no_writes_before_first_user_apply(self):
        yt = "https://www.youtube.com/watch?v=1"
        _, writes = self.run_loop([("com.brave.Browser", yt)] * 4, activated=False)
        self.assertEqual(writes, [])

    def test_automation_denied_is_reported_not_retried(self):
        eng, writes = self.run_loop([("com.google.Chrome", "DENIED")] * 3)
        self.assertEqual(eng.watch["automationDenied"], ["com.google.Chrome"])
        self.assertEqual(writes, [])

    def test_non_browser_never_queries_url(self):
        _, writes = self.run_loop([("com.apple.finder", "https://www.youtube.com/watch?v=1")] * 3)
        self.assertEqual(writes, [])
        self.assertEqual(self.url_queries, [])


if __name__ == "__main__":
    unittest.main()
