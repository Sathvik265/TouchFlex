"""Text tools: the QuickType-like suggestions widget and "type text" actions
(emoji, snippets).

Both go through the TouchFlex helper (`touchflex-osa-helper`, see macos.py),
which needs TouchFlex to be allowed under System Settings > Privacy &
Security > Accessibility:
  * suggestions: while a profile with the widget is on screen, the helper is
    asked ~4x a second for suggestions for the word before the caret
    (macOS's spell checker; password fields are skipped). Only the
    suggestions are written to disk (cards/suggest.txt), never your text.
  * tapping a slot asks the helper to replace the word being typed with it;
    "type text" buttons type their (fixed) text into the frontmost app.
"""
import logging
import os
import threading

from .cards import cards_dir

log = logging.getLogger("touchflex")
POLL_S = 0.25          # while the widget is on screen
MAX_SLOTS = 5


def suggest_file():
    return os.path.join(cards_dir(), "suggest.txt")


def _write(text):
    path = suggest_file()
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(path + ".tmp", path)


class Suggester:
    def __init__(self):
        self.current = []
        self.slots = 0          # 0 = no suggestions widget on screen
        self.wake = threading.Event()
        self.thread = None
        self.lock = threading.Lock()
        self.trusted = None
        self._written = None

    def set_visible(self, slots):
        """Called by the watcher: slots > 0 while a profile with the widget is in front."""
        slots = max(0, min(MAX_SLOTS, int(slots or 0)))
        if slots and not self.slots:
            self.wake.set()
        self.slots = slots
        if slots and self.thread is None:
            self.thread = threading.Thread(target=self._loop, name="text-suggest", daemon=True)
            self.thread.start()

    def _publish(self, sugg):
        with self.lock:
            self.current = sugg
        text = "\n".join(sugg) + "\n"
        if text != self._written:
            _write(text)
            self._written = text

    def refresh(self):
        from . import macos
        h = macos.helper()
        if h is None or not self.slots:
            self._publish([])
            return
        r = h.call({"op": "suggest", "limit": self.slots}, 1.5)
        sugg = [s for s in (r or {}).get("out", "").split("\n") if s] if r and r.get("ok") else []
        self._publish(sugg[: self.slots])

    def _loop(self):
        while True:
            try:
                if self.slots:
                    self.refresh()
                    self.wake.wait(POLL_S)
                else:
                    if self.current or self._written is None:
                        self._publish([])
                    self.wake.wait(2.0)
                self.wake.clear()
            except Exception as e:  # never die: the widget would freeze
                log.warning("text suggestions failed: %s", e)
                self.wake.wait(2.0)

    def accept(self, slot):
        from . import macos
        with self.lock:
            text = self.current[slot] if 0 <= slot < len(self.current) else None
        if not text:
            return False
        h = macos.helper()
        r = h.call({"op": "accept", "text": text}, 3.0) if h else None
        self._publish([])
        self.wake.set()
        return bool(r and r.get("ok"))


SUGGESTER = Suggester()


def type_text(text):
    from . import macos
    h = macos.helper()
    if h is None:
        raise RuntimeError("typing needs TouchFlex.app (its helper)")
    r = h.call({"op": "type", "text": text}, 5.0)
    if not (r and r.get("ok")):
        raise RuntimeError((r or {}).get("err") or "helper failed")


def status(prompt=False):
    from . import macos
    h = macos.helper()
    if h is None:
        return {"helper": False, "trusted": None}
    r = h.call({"op": "axTrusted", "prompt": bool(prompt)}, 5.0)
    trusted = bool(r and r.get("ok") and r.get("out") == "yes")
    SUGGESTER.trusted = trusted
    return {"helper": True, "trusted": trusted}
