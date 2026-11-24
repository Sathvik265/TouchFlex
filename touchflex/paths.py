"""Filesystem locations. Environment overrides exist so tests never touch the
real ~/.touchflex or MTMR's items.json."""
import os


def home_dir():
    return os.environ.get("TOUCHFLEX_HOME") or os.path.expanduser("~/.touchflex")


def profiles_path():
    return os.path.join(home_dir(), "profiles.json")


def items_path():
    return os.environ.get("TOUCHFLEX_MTMR_ITEMS") or os.path.expanduser(
        "~/Library/Application Support/MTMR/items.json")


def mtmr_app_path():
    return os.environ.get("TOUCHFLEX_MTMR_APP") or "/Applications/MTMR.app"
