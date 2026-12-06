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
  * typing detection (tab widgets with "swap while typing"): the same poll
    says whether the cursor is in a text field and gives a hash that changes
    as the text / cursor change. Typing has *started* when that hash changes
    in the focused field, and *stopped* when the cursor leaves the field or
    nothing changed for `typingIdle` seconds. The state goes to
    cards/typing.txt ("1"/"0"): the tab slots hide on "1", the suggestion
    slots show on "1". No keystrokes are watched (no Input Monitoring).
"""
import logging
import os
import threading
import time

from . import power
from .cards import cards_dir

log = logging.getLogger("touchflex")
POLL_S = 0.25          # while the widget is on screen
MAX_SLOTS = 5


def suggest_file():
    return os.path.join(cards_dir(), "suggest.txt")


def typing_file():
    return os.path.join(cards_dir(), "typing.txt")


def _write(text, path=None):
    path = path or suggest_file()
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
        self.watch_idle = None   # None: no typing detection; else seconds idle = "stopped" (0: until the cursor leaves)
        self.typing = False
        self._fid = self._sig = None
        self._changed_at = 0.0
        self._typing_written = None
        self.editing = None      # last poll: was the cursor in a text field? (diagnostics; no text kept)
        self.polls = 0

    def set_visible(self, slots, watch_typing=None):
        """Called by the watcher: slots > 0 while a profile with the widget is in
        front; watch_typing (idle seconds) while one swaps tabs for suggestions."""
        slots = max(0, min(MAX_SLOTS, int(slots or 0)))
        if slots and not self.slots:
            self.wake.set()
        self.slots = slots
        self.watch_idle = watch_typing if slots else None
        if self.watch_idle is None:
            self._set_typing(False)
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
        ok = bool(r and r.get("ok"))
        self.polls += 1
        self.editing = ok and bool(r.get("edit"))
        sugg = [s for s in (r or {}).get("out", "").split("\n") if s] if ok else []
        if self.watch_idle is not None:
            self.track(ok and bool(r.get("edit")), r.get("fid") if ok else None, r.get("sig") if ok else None)
        self._publish(sugg[: self.slots])

    def track(self, editing, fid, sig, now=None):
        """Typing started / stopped, from successive polls of the focused field."""
        now = time.monotonic() if now is None else now
        typing = self.typing
        if not editing:
            typing, self._fid, self._sig = False, None, None          # cursor left the text field
        elif fid != self._fid:
            self._fid, self._sig = fid, sig                           # another field: new baseline
        elif sig != self._sig:
            self._sig, self._changed_at, typing = sig, now, True      # text / cursor changed: typing
        elif typing and self.watch_idle and now - self._changed_at >= self.watch_idle:
            typing = False                                            # stopped typing
        self._set_typing(typing)

    def _set_typing(self, typing):
        self.typing = typing
        text = "1\n" if typing else "0\n"
        if text != self._typing_written:
            try:
                _write(text, typing_file())
                self._typing_written = text
            except OSError as e:
                log.warning("could not write typing state: %s", e)

    def _loop(self):
        while True:
            power.wait_awake()  # lid closed: sleep until resumed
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
    return {"helper": True, "trusted": trusted, "watching": SUGGESTER.slots > 0,
            "typingWatch": SUGGESTER.watch_idle is not None, "inTextField": SUGGESTER.editing,
            "typing": SUGGESTER.typing, "polls": SUGGESTER.polls}
