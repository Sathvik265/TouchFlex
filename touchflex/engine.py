"""Glue between the store, the compiler and MTMR, plus the URL watcher
(the only "Design B" part: MTMR cannot see browser URLs, so a profile with
matchUrlPatterns is switched in by recompiling with an override)."""
import json
import logging
import os
import threading
import time

from . import compiler, macos, mtmr, power, store
from .paths import home_dir
from .schema import BROWSERS

log = logging.getLogger("touchflex")


def _state_path():
    return os.path.join(home_dir(), "state.json")


def load_state():
    try:
        with open(_state_path(), "r", encoding="utf-8") as f:
            s = json.load(f)
            return s if isinstance(s, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(**kw):
    s = load_state()
    s.update(kw)
    os.makedirs(home_dir(), mode=0o700, exist_ok=True)
    tmp = _state_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f)
    os.replace(tmp, _state_path())
    return s


class Engine:
    def __init__(self):
        self.lock = threading.RLock()
        self.overrides = {}          # {browser bundle id: url profile id}
        self.last_apply = None
        self.last_error = None
        self.watch = {"running": False, "frontmost": None, "url": None,
                      "automationDenied": [], "lastWrite": None, "tabs": {}, "screenCapture": None,
                      "tabsError": None, "slotsWritten": {}}
        self._fav_sources = {}
        from .cards import CardManager
        self.cards = CardManager()
        self._active_tab = {}   # bid -> (url, since)
        self._screen_checked = 0.0
        self._wants_previews = None  # (profiles.json mtime, bool)

    # ---- apply -----------------------------------------------------------
    def compiled_bytes(self, st=None, overrides=None, warnings=None):
        st = st or store.load()
        return compiler.dumps(compiler.compile_items(
            st, self.overrides if overrides is None else overrides, warnings))

    def apply(self, *, user=False, **kw):
        """Compile and install. user=True also un-pauses after a restore."""
        with self.lock:
            if not user:
                s = load_state()
                # The watcher never writes before the user's first explicit
                # Apply, nor after "Restore original MTMR config".
                if s.get("paused") or not s.get("activated"):
                    return {"changed": False, "paused": True}
            warnings = []
            try:
                res = mtmr.write_items(self.compiled_bytes(warnings=warnings), **kw)
                res["warnings"] = warnings
            except Exception as e:
                self.last_error = str(e)
                raise
            if user:
                save_state(paused=False, activated=True)
            self.last_error = None
            self.last_apply = dict(res, overrides=dict(self.overrides))
            return res

    def restore(self):
        with self.lock:
            res = mtmr.restore_original()
            save_state(paused=True)
            return res

    # ---- URL watcher -----------------------------------------------------
    def watch_loop(self, stop: threading.Event):
        self.watch["running"] = True
        _unset = object()  # profiles.json may not exist yet (mtime None), so None can't mean "not loaded"
        cache = {"mtime": _unset, "store": None}
        pending, pending_count = None, 0
        denied = set()
        while not stop.is_set():
            if power.is_suspended():
                # lid closed: no polling at all until TouchFlex.app resumes us
                self.watch["suspended"] = True
                power.wait_awake()
                self.watch["suspended"] = False
                pending, pending_count = None, 0
                continue
            try:
                mt = store.mtime()
                if mt != cache["mtime"]:
                    st0 = store.load()
                    cache.update(mtime=mt, store=st0, tabw=compiler.tab_widgets(st0))
                    cache["cards_ov"] = None
                st = cache["store"]
                tabw = cache["tabw"]
                poll = st["settings"]["urlPollSeconds"]
                has_url_profiles = any(p["enabled"] and p["matchUrlPatterns"] for p in st["profiles"])
                bid = macos.frontmost_bundle_id()
                self.watch["frontmost"] = bid
                from .cards import touch_alive
                touch_alive()  # MTMR scripts check this to know the icon/text files are current
                desired = dict(self.overrides)
                if bid in BROWSERS:
                    url = None
                    if (has_url_profiles or bid in tabw) and bid not in denied:
                        try:
                            if bid in tabw:
                                try:
                                    res = macos.browser_tabs(bid)
                                    self.watch["tabsError"] = None
                                except macos.TabsError as e:
                                    res = None
                                    self.watch["tabsError"] = {"browser": bid, "error": str(e), "at": time.time()}
                                    log.warning("could not read %s tabs: %s", bid, e)
                                if res:
                                    active, tab_list = res
                                    if 0 < active <= len(tab_list):
                                        url = tab_list[active - 1][0] or None
                                    self._tabs_update(bid, active, tab_list, tabw[bid], url)
                            else:
                                url = macos.browser_url(bid)
                        except macos.AutomationDenied:
                            denied.add(bid)
                            self.watch["automationDenied"] = sorted(denied)
                            log.warning("Automation permission denied for %s", bid)
                    self.watch["url"] = url
                    pid = compiler.url_profile_for(st, url) if url else None
                    if pid:
                        desired[bid] = pid
                    else:
                        desired.pop(bid, None)
                # drop overrides that point at deleted / disabled profiles
                valid = {p["id"] for p in st["profiles"] if p["enabled"]}
                desired = {b: p for b, p in desired.items() if p in valid}
                # debounce: the new state must be seen on two consecutive polls
                if desired != self.overrides:
                    if desired == pending:
                        pending_count += 1
                    else:
                        pending, pending_count = desired, 1
                    if pending_count >= 2:
                        with self.lock:
                            self.overrides = desired
                        pending, pending_count = None, 0
                        self._apply_quietly()
                else:
                    pending, pending_count = None, 0
                self._cards_tick(st, bid, cache)
                self._text_tick(st, bid, cache)
                stop.wait(poll if bid in BROWSERS else max(poll, 1.0))
            except Exception as e:  # keep the agent alive
                log.exception("watcher error: %s", e)
                self.last_error = str(e)
                stop.wait(3)
        self.watch["running"] = False

    def _cards_tick(self, st, bid, cache):
        """Keep now-playing / Claude usage card images current."""
        try:
            ov = dict(self.overrides)
            if cache.get("cards_ov") != ov:
                cache["cards"] = compiler.card_widgets(st, ov)
                cache["cards_ov"] = ov
            if not cache["cards"]:
                return
            active = compiler.resolve_profile(st, bid, overrides=ov) if bid else []
            self.cards.tick(cache["cards"], active, bid)
            self.watch["cards"] = {"/".join(map(str, k)): v for k, v in self.cards.status.items()}
        except Exception as e:  # never break app switching because of cards
            log.warning("card update failed: %s", e)

    def _text_tick(self, st, bid, cache):
        """Run the suggestions poller only while a profile with the widget is in front."""
        from .text import SUGGESTER
        try:
            ov = dict(self.overrides)
            if cache.get("text_ov") != ov or "textw" not in cache or cache.get("text_st") is not st:
                cache.update(textw=compiler.text_widgets(st, ov), typew=compiler.typing_watch(st), text_ov=ov, text_st=st)
            if not cache["textw"] and not SUGGESTER.slots:
                return
            active = compiler.resolve_profile(st, bid, overrides=ov) if bid else []
            idle = [cache["typew"][p] for p in active if p in cache["typew"]]
            SUGGESTER.set_visible(max([cache["textw"].get(p, 0) for p in active] or [0]), min(idle) if idle else None)
        except Exception as e:
            log.warning("text suggestions update failed: %s", e)

    def wants_previews(self):
        """True if a tab-preview widget is on any enabled profile and the Mac is
        awake: the browser extension sends thumbnails only then."""
        if power.is_suspended():
            return False
        mt = (home_dir(), store.mtime())
        if self._wants_previews is None or self._wants_previews[0] != mt:
            tw = compiler.tab_widgets(store.load())
            self._wants_previews = (mt, any("preview" in w["kinds"] for w in tw.values()))
        return self._wants_previews[1]

    def _tabs_update(self, bid, active, tab_list, cfg, url):
        """Refresh the per-slot favicon/preview files MTMR reads, and take a
        preview screenshot once a tab has been active for ~1.5 s."""
        from . import tabs
        self.watch["tabs"][bid] = {"active": active, "at": time.time(), "count": len(tab_list),
                                   "tabs": [{"url": u, "title": t, "host": tabs.host_of(u)} for u, t in tab_list[:16]]}
        try:
            changed = tabs.update_slots(bid, active, tab_list, cfg["kinds"], cfg["max"], self._fav_sources)
            if changed:
                self.watch["slotsWritten"][bid] = time.time()
            if not (cfg["capture"] and url and "preview" in cfg["kinds"]):
                return
            now = time.time()
            prev = self._active_tab.get(bid)
            if not prev or prev[0] != url:
                self._active_tab[bid] = (url, now)
                return
            if tabs.preview_fresh(url) or now - prev[1] < 1.5:
                return
            if now - self._screen_checked > 60 or self.watch["screenCapture"] is None:
                self.watch["screenCapture"] = macos.screen_capture_allowed()
                self._screen_checked = now
            if not self.watch["screenCapture"]:
                return
            shot = os.path.join(tabs.tabs_dir(bid), "capture.png")
            if macos.capture_front_window(bid, shot):
                tabs.store_preview(url, shot)
                os.remove(shot)
                tabs.update_slots(bid, active, tab_list, cfg["kinds"], cfg["max"], self._fav_sources)
        except Exception as e:  # never break URL switching because of icons
            log.warning("tab icons update failed: %s", e)

    def _apply_quietly(self):
        try:
            res = self.apply()
            if res.get("changed"):
                self.watch["lastWrite"] = time.time()
                log.info("items.json updated (overrides=%s)", self.overrides)
        except Exception as e:
            log.error("apply failed: %s", e)


ENGINE = Engine()
