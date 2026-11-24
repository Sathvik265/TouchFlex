"""Key tables used by the compiler.

Virtual keycodes are the ANSI-layout values from
HIToolbox/Events.h (kVK_*). HID media keys are the NX_KEYTYPE_* values from
IOKit/hidsystem/ev_keymap.h. tests/test_keys.py cross-checks both tables
against the SDK headers when Xcode / Command Line Tools are installed.

MTMR 0.28 `keyCombo` accepts the modifier names "command", "option"
("alternate"), "control" and "shift" (MTMR/KeyPress.swift, GenericKeyCombo).
"""

# kVK_ANSI_* / kVK_* (HIToolbox/Events.h). Positional codes: on non-US
# layouts the *physical* key is pressed, which is what apps' shortcuts use.
KEYCODES = {
    "a": 0x00, "s": 0x01, "d": 0x02, "f": 0x03, "h": 0x04, "g": 0x05,
    "z": 0x06, "x": 0x07, "c": 0x08, "v": 0x09, "b": 0x0B, "q": 0x0C,
    "w": 0x0D, "e": 0x0E, "r": 0x0F, "y": 0x10, "t": 0x11,
    "1": 0x12, "2": 0x13, "3": 0x14, "4": 0x15, "6": 0x16, "5": 0x17,
    "=": 0x18, "9": 0x19, "7": 0x1A, "-": 0x1B, "8": 0x1C, "0": 0x1D,
    "]": 0x1E, "o": 0x1F, "u": 0x20, "[": 0x21, "i": 0x22, "p": 0x23,
    "l": 0x25, "j": 0x26, "'": 0x27, "k": 0x28, ";": 0x29, "\\": 0x2A,
    ",": 0x2B, "/": 0x2C, "n": 0x2D, "m": 0x2E, ".": 0x2F, "`": 0x32,
    "return": 0x24, "tab": 0x30, "space": 0x31, "delete": 0x33,
    "escape": 0x35, "forwarddelete": 0x75,
    "home": 0x73, "end": 0x77, "pageup": 0x74, "pagedown": 0x79,
    "left": 0x7B, "right": 0x7C, "down": 0x7D, "up": 0x7E,
    "f1": 0x7A, "f2": 0x78, "f3": 0x63, "f4": 0x76, "f5": 0x60, "f6": 0x61,
    "f7": 0x62, "f8": 0x64, "f9": 0x65, "f10": 0x6D, "f11": 0x67, "f12": 0x6F,
}

# Header names, used by the SDK cross-check test.
KEYCODE_HEADER_NAMES = {
    "[": "kVK_ANSI_LeftBracket", "]": "kVK_ANSI_RightBracket",
    "=": "kVK_ANSI_Equal", "-": "kVK_ANSI_Minus", "'": "kVK_ANSI_Quote",
    ";": "kVK_ANSI_Semicolon", "\\": "kVK_ANSI_Backslash", ",": "kVK_ANSI_Comma",
    "/": "kVK_ANSI_Slash", ".": "kVK_ANSI_Period", "`": "kVK_ANSI_Grave",
    "return": "kVK_Return", "tab": "kVK_Tab", "space": "kVK_Space",
    "delete": "kVK_Delete", "escape": "kVK_Escape",
    "forwarddelete": "kVK_ForwardDelete", "home": "kVK_Home", "end": "kVK_End",
    "pageup": "kVK_PageUp", "pagedown": "kVK_PageDown",
    "left": "kVK_LeftArrow", "right": "kVK_RightArrow",
    "down": "kVK_DownArrow", "up": "kVK_UpArrow",
}
for _k in KEYCODES:
    if _k not in KEYCODE_HEADER_NAMES:
        if len(_k) == 1:
            KEYCODE_HEADER_NAMES[_k] = "kVK_ANSI_" + _k.upper()
        else:  # f1..f12
            KEYCODE_HEADER_NAMES[_k] = "kVK_" + _k.upper()

# NX_KEYTYPE_* (IOKit/hidsystem/ev_keymap.h), sent by MTMR's "hidKey" action.
MEDIA_KEYS = {
    "volumeUp": 0,         # NX_KEYTYPE_SOUND_UP
    "volumeDown": 1,       # NX_KEYTYPE_SOUND_DOWN
    "brightnessUp": 2,     # NX_KEYTYPE_BRIGHTNESS_UP
    "brightnessDown": 3,   # NX_KEYTYPE_BRIGHTNESS_DOWN
    "mute": 7,             # NX_KEYTYPE_MUTE
    "play": 16,            # NX_KEYTYPE_PLAY  (play/pause)
    "next": 17,            # NX_KEYTYPE_NEXT
    "previous": 18,        # NX_KEYTYPE_PREVIOUS
    "fast": 19,            # NX_KEYTYPE_FAST
    "rewind": 20,          # NX_KEYTYPE_REWIND
    "illuminationUp": 21,  # NX_KEYTYPE_ILLUMINATION_UP
    "illuminationDown": 22,  # NX_KEYTYPE_ILLUMINATION_DOWN
}
MEDIA_HEADER_NAMES = {
    "volumeUp": "NX_KEYTYPE_SOUND_UP", "volumeDown": "NX_KEYTYPE_SOUND_DOWN",
    "brightnessUp": "NX_KEYTYPE_BRIGHTNESS_UP",
    "brightnessDown": "NX_KEYTYPE_BRIGHTNESS_DOWN", "mute": "NX_KEYTYPE_MUTE",
    "play": "NX_KEYTYPE_PLAY", "next": "NX_KEYTYPE_NEXT",
    "previous": "NX_KEYTYPE_PREVIOUS", "fast": "NX_KEYTYPE_FAST",
    "rewind": "NX_KEYTYPE_REWIND",
    "illuminationUp": "NX_KEYTYPE_ILLUMINATION_UP",
    "illuminationDown": "NX_KEYTYPE_ILLUMINATION_DOWN",
}

# Our canonical modifier names -> MTMR's names.
MODIFIERS = {"cmd": "command", "shift": "shift", "option": "option", "ctrl": "control"}
MODIFIER_ALIASES = {
    "command": "cmd", "cmd": "cmd", "⌘": "cmd",
    "shift": "shift", "⇧": "shift",
    "option": "option", "opt": "option", "alt": "option", "alternate": "option", "⌥": "option",
    "control": "ctrl", "ctrl": "ctrl", "⌃": "ctrl",
}
MODIFIER_ORDER = ["ctrl", "option", "shift", "cmd"]


def parse_combo(text):
    """Parse 'cmd+shift+]' into (key, [mods]) using canonical names.

    Raises ValueError on unknown keys/modifiers. '+' as a key is not
    supported (use '=' with shift)."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("empty key combo")
    parts = [p.strip().lower() for p in text.strip().split("+")]
    if any(p == "" for p in parts):
        raise ValueError(f"malformed key combo: {text!r}")
    *mods, key = parts
    canon = []
    for m in mods:
        if m not in MODIFIER_ALIASES:
            raise ValueError(f"unknown modifier {m!r} in {text!r}")
        c = MODIFIER_ALIASES[m]
        if c not in canon:
            canon.append(c)
    if key not in KEYCODES:
        raise ValueError(f"unknown key {key!r} in {text!r}")
    canon.sort(key=MODIFIER_ORDER.index)
    return key, canon


def format_combo(key, mods):
    return "+".join(list(sorted(mods, key=MODIFIER_ORDER.index)) + [key])
