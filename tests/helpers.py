import os
import plistlib
import shutil
import tempfile
import unittest


class SandboxTest(unittest.TestCase):
    """Points every TouchFlex path at a temp dir. Never touches real files."""

    mtmr_version = "0.28"

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="touchflex-test-")
        self.home = os.path.join(self.tmp, "home")
        self.items = os.path.join(self.tmp, "MTMR", "items.json")
        app = os.path.join(self.tmp, "MTMR.app", "Contents")
        os.makedirs(app)
        with open(os.path.join(app, "Info.plist"), "wb") as f:
            plistlib.dump({"CFBundleShortVersionString": self.mtmr_version}, f)
        self._env = {k: os.environ.get(k) for k in
                     ("TOUCHFLEX_HOME", "TOUCHFLEX_MTMR_ITEMS", "TOUCHFLEX_MTMR_APP", "TOUCHFLEX_MTMR_PARSE",
                      "TOUCHFLEX_CLAUDE_SETTINGS")}
        os.environ["TOUCHFLEX_HOME"] = self.home
        os.environ["TOUCHFLEX_MTMR_ITEMS"] = self.items
        os.environ["TOUCHFLEX_MTMR_APP"] = os.path.join(self.tmp, "MTMR.app")
        os.environ["TOUCHFLEX_CLAUDE_SETTINGS"] = os.path.join(self.tmp, "claude-settings.json")
        # Use MTMR's real parser only if the developer built/pointed at it.
        if not self._env["TOUCHFLEX_MTMR_PARSE"]:
            os.environ["TOUCHFLEX_MTMR_PARSE"] = os.path.join(self.tmp, "no-parser")

    def tearDown(self):
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write_original(self, text='[ { "type": "escape" }, // comment\n]'):
        os.makedirs(os.path.dirname(self.items), exist_ok=True)
        with open(self.items, "w") as f:
            f.write(text)


def rb(path):
    with open(path, "rb") as f:
        return f.read()


def wb(path, data):
    with open(path, "wb") as f:
        f.write(data)
