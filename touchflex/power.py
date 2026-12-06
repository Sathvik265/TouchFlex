"""Suspend / resume the engine's background work.

TouchFlex.app suspends the engine while the MacBook's lid is closed (clamshell
mode with an external display: the Touch Bar can't be seen or touched, so
there is nothing to keep current). While suspended the URL watcher and the
suggestions poller block on AWAKE instead of polling, and the AppleScript
helper process is stopped; only the idle HTTP server is left, so the menu and
the editor still work and resuming is one request.
"""
import logging
import threading
import time

log = logging.getLogger("touchflex")

AWAKE = threading.Event()
AWAKE.set()
_since = None


def is_suspended():
    return not AWAKE.is_set()


def status():
    return {"suspended": is_suspended(), "since": _since}


def set_suspended(on):
    """-> True if the state changed."""
    global _since
    if bool(on) == is_suspended():
        return False
    if on:
        _since = time.time()
        AWAKE.clear()
        from . import macos
        macos.stop_helper()   # restarted on the first call after resuming
        log.info("suspended (lid closed): background polling stopped")
    else:
        _since = None
        AWAKE.set()
        log.info("resumed: background polling restarted")
    return True


def wait_awake():
    """Block while suspended (no timeout: no wake-ups at all until resumed)."""
    AWAKE.wait()
