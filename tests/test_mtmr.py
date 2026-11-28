import json
import os
import select
import shutil
import subprocess
import sys
import unittest

from helpers import SandboxTest, rb, wb
from touchflex import compiler, defaults, mtmr


def compiled():
    return compiler.dumps(compiler.compile_store(defaults.default_store(include_mine=False)))


class KqueueWatcher:
    """Same mechanism as MTMR's AppDelegate.reloadOnDefaultConfigChanged:
    open(path, O_EVTONLY) once + EVFILT_VNODE/NOTE_WRITE on that fd."""

    def __init__(self, path):
        self.fd = os.open(path, getattr(os, "O_EVTONLY", 0x8000))
        self.kq = select.kqueue()
        self.ev = select.kevent(self.fd, filter=select.KQ_FILTER_VNODE,
                                flags=select.KQ_EV_ADD | select.KQ_EV_CLEAR,
                                fflags=select.KQ_NOTE_WRITE)
        self.kq.control([self.ev], 0, 0)

    def fired(self, timeout=0.5):
        return bool(self.kq.control(None, 4, timeout))

    def close(self):
        self.kq.close()
        os.close(self.fd)


@unittest.skipUnless(sys.platform == "darwin", "macOS only")
class WriterTest(SandboxTest):
    def test_first_write_backs_up_original_byte_for_byte(self):
        self.write_original()
        orig = rb(self.items)
        res = mtmr.write_items(compiled())
        self.assertTrue(res["changed"])
        self.assertEqual(open(mtmr.original_backup_path(), "rb").read(), orig)
        # second apply never overwrites the original backup
        mtmr.write_items(compiler.dumps([{"type": "escape", "matchAppId": "^"}]))
        self.assertEqual(open(mtmr.original_backup_path(), "rb").read(), orig)

    def test_unchanged_content_is_not_rewritten(self):
        self.write_original()
        mtmr.write_items(compiled())
        m1 = os.stat(self.items).st_mtime_ns
        self.assertFalse(mtmr.write_items(compiled())["changed"])
        self.assertEqual(os.stat(self.items).st_mtime_ns, m1)

    def test_in_place_write_keeps_inode_and_fires_mtmr_style_watcher(self):
        self.write_original("[" + " " * 50000 + "]")  # longer than the new file -> truncation path
        ino = os.stat(self.items).st_ino
        w = KqueueWatcher(self.items)
        try:
            mtmr.write_items(compiled())
            self.assertTrue(w.fired(), "MTMR-style watcher did not see the write")
        finally:
            w.close()
        self.assertEqual(os.stat(self.items).st_ino, ino)
        self.assertEqual(rb(self.items), compiled())
        json.loads(rb(self.items))

    def test_rename_would_break_mtmr_watcher(self):
        """Documents why we do not use temp+rename for items.json."""
        self.write_original()
        w = KqueueWatcher(self.items)
        try:
            tmp = self.items + ".tmp"
            wb(tmp, b"[]")
            os.replace(tmp, self.items)
            w.fired(0.2)  # drain (rename of the target may or may not notify)
            with open(self.items, "a") as f:  # a later edit to the *new* file
                f.write(" ")
            self.assertFalse(w.fired(0.3), "watcher on old inode should miss later writes")
        finally:
            w.close()

    def test_invalid_output_never_touches_items(self):
        self.write_original()
        before = rb(self.items)
        for bad in (b"[{]", compiler.dumps([{"type": "nope"}]),
                    compiler.dumps([{"type": "staticButton", "title": "x", "matchAppId": "("}]),
                    compiler.dumps([{"type": "staticButton", "title": "x",
                                     "actions": [{"trigger": "singleTap", "action": "keyCombo", "keycode": 1, "modifiers": ["hyper"]}]}])):
            with self.assertRaises(ValueError):
                mtmr.write_items(bad)
            self.assertEqual(rb(self.items), before)

    def test_icu_rejects_pattern_python_accepts(self):
        # Python accepts (?P<n>x); ICU (NSRegularExpression) needs (?<n>x).
        res = mtmr.icu_check(["(?P<n>x)", "^(?!(?:a\\.b)$)"])
        if res is None:
            self.skipTest("osascript unavailable")
        self.assertEqual(res, {"(?P<n>x)": False, "^(?!(?:a\\.b)$)": True})

    def test_creates_file_when_missing(self):
        mtmr.write_items(compiled())
        self.assertEqual(rb(self.items), compiled())
        self.assertFalse(os.path.exists(mtmr.original_backup_path()))

    def test_restore_original(self):
        self.write_original()
        orig = rb(self.items)
        mtmr.write_items(compiled())
        ino = os.stat(self.items).st_ino
        mtmr.restore_original()
        self.assertEqual(rb(self.items), orig)
        self.assertEqual(os.stat(self.items).st_ino, ino)

    def test_restore_without_backup_fails_cleanly(self):
        with self.assertRaises(FileNotFoundError):
            mtmr.restore_original()

    def test_real_mtmr_parser_if_built(self):
        exe = os.environ.get("TOUCHFLEX_MTMR_PARSE_REAL") or os.path.expanduser("~/.touchflex/bin/mtmr-parse")
        if not os.access(exe, os.X_OK):
            self.skipTest("build it with tools/build-mtmr-validator.sh")
        path = os.path.join(self.tmp, "out.json")
        wb(path, compiled())
        r = subprocess.run([exe, path], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("unknown=0", r.stdout)


class OldMtmrTest(SandboxTest):
    mtmr_version = "0.27"

    def test_refuses_to_write_for_mtmr_027(self):
        self.write_original()
        before = rb(self.items)
        with self.assertRaises(ValueError) as cm:
            mtmr.write_items(compiled())
        self.assertIn("0.28", str(cm.exception))
        self.assertEqual(rb(self.items), before)

    def test_status(self):
        st = mtmr.status()
        self.assertEqual(st["mtmrVersion"], "0.27")
        self.assertFalse(st["mtmrSupported"])


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(sys.platform == "darwin", "macOS only")
class OriginalFollowsUserEditsTest(SandboxTest):
    def test_edit_while_touchflex_quit_becomes_new_original(self):
        self.write_original('[{"type": "escape"}]')
        mtmr.write_items(compiled())                   # TouchFlex active
        mtmr.restore_original()                        # TouchFlex quit
        self.assertEqual(rb(self.items), b'[{"type": "escape"}]')
        wb(self.items, b'[{"type": "dock"}]')          # you edit MTMR's config while TouchFlex is quit
        mtmr.write_items(compiled())                   # TouchFlex starts again
        self.assertEqual(rb(mtmr.original_backup_path()), b'[{"type": "dock"}]')
        mtmr.restore_original()                        # quit again -> your edit comes back
        self.assertEqual(rb(self.items), b'[{"type": "dock"}]')

    def test_touchflex_output_never_becomes_the_original(self):
        self.write_original('[{"type": "escape"}]')
        mtmr.write_items(compiled())
        mtmr.write_items(compiler.dumps([{"type": "escape", "matchAppId": "^"}]))
        self.assertEqual(rb(mtmr.original_backup_path()), b'[{"type": "escape"}]')
