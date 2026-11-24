import os
import re
import subprocess
import unittest

from touchflex import keys


def sdk_header(rel):
    try:
        sdk = subprocess.run(["xcrun", "--show-sdk-path"], capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return None
    p = os.path.join(sdk, rel)
    return p if sdk and os.path.exists(p) else None


class KeyTableTest(unittest.TestCase):
    def test_keycodes_match_sdk(self):
        h = sdk_header("System/Library/Frameworks/Carbon.framework/Frameworks/HIToolbox.framework/Headers/Events.h")
        if not h:
            self.skipTest("macOS SDK not available")
        text = open(h).read()
        for key, name in keys.KEYCODE_HEADER_NAMES.items():
            m = re.search(rf"\b{name}\s*=\s*0x([0-9A-Fa-f]+)", text)
            self.assertIsNotNone(m, name)
            self.assertEqual(int(m.group(1), 16), keys.KEYCODES[key], f"{key} ({name})")

    def test_media_keys_match_sdk(self):
        h = sdk_header("System/Library/Frameworks/IOKit.framework/Headers/hidsystem/ev_keymap.h")
        if not h:
            self.skipTest("macOS SDK not available")
        text = open(h).read()
        for key, name in keys.MEDIA_HEADER_NAMES.items():
            m = re.search(rf"#define\s+{name}\s+(\d+)", text)
            self.assertIsNotNone(m, name)
            self.assertEqual(int(m.group(1)), keys.MEDIA_KEYS[key], name)

    def test_parse_combo(self):
        self.assertEqual(keys.parse_combo("cmd+["), ("[", ["cmd"]))
        self.assertEqual(keys.parse_combo("Shift+CMD+]"), ("]", ["shift", "cmd"]))
        self.assertEqual(keys.parse_combo("alt+command+right"), ("right", ["option", "cmd"]))
        self.assertEqual(keys.parse_combo("⌃⇧+tab".replace("⌃⇧", "ctrl+shift")), ("tab", ["ctrl", "shift"]))
        self.assertEqual(keys.parse_combo("j"), ("j", []))
        for bad in ("", "cmd+", "hyper+a", "cmd+notakey", "+", None, 5):
            with self.assertRaises(ValueError):
                keys.parse_combo(bad)

    def test_format_combo_is_canonical(self):
        self.assertEqual(keys.format_combo("]", ["cmd", "shift"]), "shift+cmd+]")
