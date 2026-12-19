"""Palette contents for the editor: general categories and one palette per app.

Shortcut sources (see defaults.py for links): Chrome help 157179, Apple
Safari cpsh003, Apple Mac shortcuts 102650 (Finder), Apple Terminal
trmlshtcts, iTerm2 docs, VS Code macOS shortcut sheet, YouTube help 7631406,
Netflix help 24855, Spotify support "keyboard shortcuts", and the Claude app's
own menu bindings (read from its app bundle: new session ⌘N, command palette
⌘K, sidebar ⌘B, open folder ⇧⌘O, shortcuts ⌘/, sessions ⇧⌘[ / ⇧⌘]).
"""


def kc(label, combo, icon=None, width=44, color=None):
    return [label, {"type": "button", "label": "" if icon else label[:6] if len(label) <= 6 else "",
                    "icon": {"kind": "sf", "value": icon} if icon else None, "width": width, "align": "center",
                    "bordered": True, "color": color, "action": {"kind": "keyCombo", "combo": combo},
                    "longAction": {"kind": "none"}}]


def txt(label, combo, text=None, width=None):
    """A text-labelled shortcut button."""
    t = text or label
    return [label, {"type": "button", "label": t, "icon": None, "width": width or max(44, 14 + 8 * len(t)),
                    "align": "center", "bordered": True, "color": None,
                    "action": {"kind": "keyCombo", "combo": combo}, "longAction": {"kind": "none"}}]


def md(label, key, icon, width=44):
    return [label, {"type": "button", "label": "", "icon": {"kind": "sf", "value": icon}, "width": width,
                    "align": "center", "bordered": True, "color": None, "action": {"kind": "media", "key": key},
                    "longAction": {"kind": "none"}}]


def sh(label, command, icon, width=50):
    return [label, {"type": "button", "label": "", "icon": {"kind": "sf", "value": icon}, "width": width,
                    "align": "center", "bordered": True, "color": None, "action": {"kind": "shell", "command": command},
                    "longAction": {"kind": "none"}}]


def osa(label, script, icon, width=50, color=None):
    return [label, {"type": "button", "label": "", "icon": {"kind": "sf", "value": icon}, "width": width,
                    "align": "center", "bordered": True, "color": color, "action": {"kind": "appleScript", "script": script},
                    "longAction": {"kind": "none"}}]


def typed(label, text, emoji=None, width=None):
    """A button that types `text` (an emoji or a snippet) into the frontmost app."""
    return [label, {"type": "button", "label": "" if emoji else text[:12], "icon": {"kind": "emoji", "value": emoji} if emoji else None,
                    "width": width or (44 if emoji else max(50, 14 + 8 * min(len(text), 12))), "align": "center",
                    "bordered": True, "color": None, "action": {"kind": "typeText", "text": text},
                    "longAction": {"kind": "none"}}]


def url(label, target, icon, width=50):
    """A button that opens a URL (also x-apple.systempreferences: panes)."""
    return [label, {"type": "button", "label": "", "icon": {"kind": "sf", "value": icon}, "width": width,
                    "align": "center", "bordered": True, "color": None, "action": {"kind": "openUrl", "url": target},
                    "longAction": {"kind": "none"}}]


def live(label, script, width=80, every=10, action=None):
    """A live AppleScript title (re-run every `every` s by MTMR)."""
    return [label, {"type": "scriptTitle", "lang": "appleScript", "source": script, "refreshInterval": every,
                    "label": "", "width": width, "align": "center",
                    "action": action or {"kind": "none"}, "longAction": {"kind": "none"}}]


def pane(label, ext, icon, width=50):
    return url(label, f"x-apple.systempreferences:{ext}", icon, width)


# Live scripts check the app is running first: `tell` would launch it.
MAIL_UNREAD = ('if application id "com.apple.mail" is not running then return ""\n'
               'tell application id "com.apple.mail" to set n to unread count of inbox\n'
               'if n is 0 then return "✓ Inbox"\n'
               'return "✉ " & n & " unread"')
PHOTOS_SELECTED = ('if application id "com.apple.Photos" is not running then return ""\n'
                   'try\n  tell application id "com.apple.Photos" to set n to count of (get selection)\n'
                   'on error\n  return " "\nend try\n'
                   'if n is 0 then return " "\n'
                   'return (n as string) & " selected"')


def wid(label, widget, width=None, align="center", color=None, **params):
    b = {"type": "widget", "widget": widget, "label": "", "align": align, "params": params}
    if width:
        b["width"] = width
    if color:
        b["color"] = color
    return [label, b]


def player(source, accent):
    return [
        wid("Now playing card", "nowPlaying", 330, source=source, showArtwork=True, showTime=True, tap="playPause"),
        wid("Play / pause (live icon)", "player", 60, color=accent, source=source, control="playPause"),
        wid("Previous", "player", 50, source=source, control="previous"),
        wid("Next", "player", 50, source=source, control="next"),
        wid("Back 10 s", "player", 50, source=source, control="back10"),
        wid("Forward 10 s", "player", 50, source=source, control="forward10"),
        wid("Like / favourite", "player", 56, source=source, control="like"),
    ]


VOLUME_SLIDER = ["Volume slider", {"type": "volume", "label": "", "align": "right", "width": 160}]


def timeline(source="auto", label="Video timeline (drag to seek)"):
    return wid(label, "timeline", 320, source=source, showTime=True)


PHOTO_SLIDER = wid("Photo slider (drag through photos)", "photoSlider", 220, keys="leftRight", stepWidth=22)
BRIGHTNESS_SLIDER = ["Brightness slider", {"type": "brightness", "label": "", "align": "right", "width": 140}]


def _base_categories():
    return {
        "Navigation": [
            kc("Back", "cmd+[", "chevron.left"), kc("Forward", "cmd+]", "chevron.right"),
            kc("Reload", "cmd+r", "arrow.clockwise"), wid("Esc", "escape", 64, align="left"),
            kc("Up / enclosing folder", "cmd+up", "arrow.up"), txt("Undo", "cmd+z"), txt("Redo", "cmd+shift+z"),
            txt("Copy", "cmd+c"), txt("Cut", "cmd+x"), txt("Paste", "cmd+v"), txt("Select all", "cmd+a", "All"),
            kc("Save", "cmd+s", "square.and.arrow.down"), kc("Find", "cmd+f", "magnifyingglass"),
            kc("New window", "cmd+n", "macwindow.badge.plus"), kc("Close window", "cmd+w", "xmark.square"),
            kc("Print", "cmd+p", "printer"), kc("Hide app", "cmd+h", "eye.slash"),
            kc("Full screen", "ctrl+cmd+f", "arrow.up.left.and.arrow.down.right"),
            kc("Spotlight", "cmd+space", "magnifyingglass.circle"), kc("Return", "return", "return"),
            kc("Tab key", "tab", "arrow.right.to.line"), kc("Delete", "delete", "delete.left"),
            kc("Arrow left", "left", "arrowtriangle.left.fill"), kc("Arrow right", "right", "arrowtriangle.right.fill"),
            kc("Arrow up", "up", "arrowtriangle.up.fill"), kc("Arrow down", "down", "arrowtriangle.down.fill"),
        ],
        "Text": [
            wid("Text suggestions (QuickType-style)", "textSuggest", slots=3),
            wid("Tab icons ⇄ suggestions while typing (browsers)", "tabIcons", maxTabs=8, showTitles=False, titleChars=12,
                swapWhileTyping=True, suggestSlots=3, typingIdle=4),
            kc("Emoji & symbols picker", "ctrl+cmd+space", "face.smiling"),
            *[typed(f"Type {e}", e, emoji=e) for e in ("😂", "👍", "❤️", "🙏", "🎉", "🔥", "✅", "😊")],
            typed("Type a snippet", "Thanks!"),
            txt("Copy", "cmd+c"), txt("Cut", "cmd+x"), txt("Paste", "cmd+v"),
            txt("Paste as plain text", "cmd+option+shift+v", "Paste ¶", 70),
            txt("Undo", "cmd+z"), txt("Redo", "cmd+shift+z"), txt("Select all", "cmd+a", "All"),
            kc("Bold", "cmd+b", "bold"), kc("Italic", "cmd+i", "italic"), kc("Underline", "cmd+u", "underline"),
            kc("Find", "cmd+f", "magnifyingglass"), kc("Find next", "cmd+g", "chevron.down"),
            kc("Find previous", "cmd+shift+g", "chevron.up"), kc("Find & replace", "cmd+option+f", "arrow.2.squarepath"),
            kc("Check spelling", "cmd+;", "textformat.abc.dottedunderline"),
            txt("Word left", "option+left", "← word", 66), txt("Word right", "option+right", "word →", 66),
            txt("Line start", "cmd+left", "⇤", 44), txt("Line end", "cmd+right", "⇥", 44),
            txt("Top of document", "cmd+up", "⤒", 44), txt("End of document", "cmd+down", "⤓", 44),
            txt("Select word left", "option+shift+left", "⇧← word", 74), txt("Select word right", "option+shift+right", "⇧word →", 74),
            txt("Select to line start", "cmd+shift+left", "⇧⇤", 44), txt("Select to line end", "cmd+shift+right", "⇧⇥", 44),
            kc("Delete word", "option+delete", "delete.backward"), txt("Delete to line start", "cmd+delete", "⌫ line", 60),
            kc("Forward delete", "forwarddelete", "delete.forward"),
            kc("Indent", "cmd+]", "increase.indent"), kc("Outdent", "cmd+[", "decrease.indent"),
            txt("Toggle comment", "cmd+/", "//", 44), txt("New line (no send)", "shift+return", "⇧⏎", 44),
        ],
        "Screenshot & System": [
            # macOS's own screenshot shortcuts: no Screen Recording permission needed for MTMR
            kc("Screenshot area → clipboard", "ctrl+cmd+shift+4", "camera.viewfinder", 50),
            kc("Screenshot area → file", "cmd+shift+4", "crop", 50),
            kc("Screenshot screen → file", "cmd+shift+3", "camera", 50),
            kc("Screenshot & recording toolbar", "cmd+shift+5", "camera.on.rectangle", 50),
            sh("Screenshot a window → clipboard", "screencapture -iWc", "macwindow"),  # shell: MTMR needs Screen Recording
            kc("Lock screen", "ctrl+cmd+q", "lock"),
            sh("Sleep display", "pmset displaysleepnow", "moon.zzz"),
            wid("Do Not Disturb", "dnd", 44), wid("Dark mode", "darkMode", 44), wid("Night Shift", "nightShift", 44),
            kc("Mission Control", "ctrl+up", "rectangle.3.group"), kc("App windows", "ctrl+down", "rectangle.stack"),
            kc("Show desktop", "cmd+f3", "menubar.dock.rectangle"),
            kc("Emoji & symbols", "ctrl+cmd+space", "face.smiling"),
            kc("Force quit…", "cmd+option+escape", "xmark.octagon"),
        ],
        "Tabs": [
            kc("New tab", "cmd+t", "plus"), kc("Close tab", "cmd+w", "xmark"),
            kc("Reopen closed tab", "cmd+shift+t", "arrow.uturn.backward"),
            kc("Prev tab (Chrome/Brave)", "cmd+option+left", "arrow.left.square"),
            kc("Next tab (Chrome/Brave)", "cmd+option+right", "arrow.right.square"),
            kc("Prev tab (Safari/Terminal)", "cmd+shift+[", "arrow.left.square"),
            kc("Next tab (Safari/Terminal)", "cmd+shift+]", "arrow.right.square"),
            kc("Next tab (ctrl+tab)", "ctrl+tab", "arrow.right.to.line"),
            txt("Tab 1", "cmd+1", "1", 36), txt("Tab 2", "cmd+2", "2", 36), txt("Tab 3", "cmd+3", "3", 36),
            txt("Tab 4", "cmd+4", "4", 36), txt("Tab 5", "cmd+5", "5", 36), txt("Last tab", "cmd+9", "last", 44),
            kc("Address bar", "cmd+l", "link"), kc("Bookmark page", "cmd+d", "bookmark"),
            wid("Tab icons (live)", "tabIcons", maxTabs=8, showTitles=False, titleChars=12),
            wid("Tab previews (live)", "tabPreviews", maxTabs=6, showTitles=True, titleChars=14, capture=False),
            wid("Tab icons ⇄ suggestions while typing", "tabIcons", maxTabs=8, showTitles=False, titleChars=12,
                swapWhileTyping=True, suggestSlots=3, typingIdle=4),
        ],
        "Media": [
            md("Play / pause", "play", "playpause.fill", 52), md("Previous", "previous", "backward.fill"),
            md("Next", "next", "forward.fill"), md("Rewind", "rewind", "backward.circle"),
            md("Fast forward", "fast", "forward.circle"), md("Mute", "mute", "speaker.slash.fill"),
            kc("Fullscreen (f)", "f", "arrow.up.left.and.arrow.down.right"),
            kc("Full screen (⌃⌘F)", "ctrl+cmd+f", "arrow.up.left.and.arrow.down.right"),
            *player("spotify", "#1db954")[:2], *player("music", "#e0283f")[:2], *player("youtube", "#cc0000")[:2],
            timeline(), PHOTO_SLIDER,
        ],
        "Volume": [
            VOLUME_SLIDER, BRIGHTNESS_SLIDER,
            md("Volume −", "volumeDown", "speaker.wave.1.fill"), md("Volume +", "volumeUp", "speaker.wave.3.fill"),
            md("Mute", "mute", "speaker.slash.fill"),
            md("Brightness −", "brightnessDown", "sun.min"), md("Brightness +", "brightnessUp", "sun.max"),
            md("Keyboard light −", "illuminationDown", "light.min"), md("Keyboard light +", "illuminationUp", "light.max"),
        ],
        "Shell": [
            sh("Screenshot to clipboard", "screencapture -ic", "camera.viewfinder"),
            sh("Screenshot window", "screencapture -iWc", "macwindow"),
            sh("Sleep display", "pmset displaysleepnow", "moon.zzz"),
            sh("Keep awake 1 h", "caffeinate -d -t 3600 >/dev/null 2>&1 &", "cup.and.saucer"),
            sh("Open Downloads", "open ~/Downloads", "arrow.down.circle"),
            sh("Open Calculator", "open -a Calculator", "plusminus"),
            sh("Open Activity Monitor", "open -a 'Activity Monitor'", "waveform.path.ecg"),
            ["Shell title (live)", {"type": "scriptTitle", "lang": "shell", "source": "date +%H:%M", "refreshInterval": 30,
                                    "label": "", "width": 70, "align": "center"}],
            ["Open URL", {"type": "button", "label": "Docs", "width": 60, "align": "center", "bordered": True, "color": None,
                          "action": {"kind": "openUrl", "url": "https://example.com"}, "longAction": {"kind": "none"}}],
        ],
        "AppleScript": [
            osa("Toggle dark mode", 'tell application "System Events" to tell appearance preferences to set dark mode to not dark mode',
                "circle.lefthalf.filled"),
            osa("Notification", 'display notification "Hello" with title "TouchFlex"', "bell"),
            ["AppleScript title (live)", {"type": "scriptTitle", "lang": "appleScript", "source": "return (time string of (current date))",
                                          "refreshInterval": 10, "label": "", "width": 90, "align": "center"}],
        ],
        "Players": [*player("spotify", "#1db954"), *player("music", "#e0283f"), *player("youtube", "#cc0000")],
    }


BROWSER_COMMON = [
    kc("Back", "cmd+[", "chevron.left"), kc("Forward", "cmd+]", "chevron.right"), kc("Reload", "cmd+r", "arrow.clockwise"),
    kc("New tab", "cmd+t", "plus"), kc("Close tab", "cmd+w", "xmark"), kc("Reopen closed tab", "cmd+shift+t", "arrow.uturn.backward"),
    kc("Address bar", "cmd+l", "link"), kc("Find", "cmd+f", "magnifyingglass"), kc("Bookmark", "cmd+d", "bookmark"),
    txt("Tab 1", "cmd+1", "1", 36), txt("Tab 2", "cmd+2", "2", 36), txt("Tab 3", "cmd+3", "3", 36), txt("Last tab", "cmd+9", "last", 44),
    kc("Zoom in", "cmd+=", "plus.magnifyingglass"), kc("Zoom out", "cmd+-", "minus.magnifyingglass"), txt("Actual size", "cmd+0", "100%"),
    wid("Tab icons (live)", "tabIcons", maxTabs=8, showTitles=False, titleChars=12),
    wid("Tab previews (live)", "tabPreviews", maxTabs=6, showTitles=True, titleChars=14, capture=False),
    wid("Tab icons ⇄ suggestions while typing", "tabIcons", maxTabs=8, showTitles=False, titleChars=12,
        swapWhileTyping=True, suggestSlots=3, typingIdle=4),
    VOLUME_SLIDER,
]


def copy_url(bid, kind):
    tab = "active tab" if kind == "chromium" else "current tab"
    return osa("Copy page URL", f'tell application id "{bid}" to set theURL to URL of {tab} of front window\nset the clipboard to theURL',
               "link.badge.plus", 56)


def _base_apps():
    """{app name: {"bundleIds": [...], "items": [[label, button], ...]}}"""
    chromium_tabs = [kc("Previous tab", "cmd+option+left", "arrow.left.square"), kc("Next tab", "cmd+option+right", "arrow.right.square"),
                     kc("History", "cmd+y", "clock.arrow.circlepath"), kc("Downloads", "cmd+shift+j", "arrow.down.circle"),
                     kc("Developer tools", "cmd+option+i", "hammer")]
    return {
        "Brave / Chrome": {"bundleIds": ["com.brave.Browser", "com.google.Chrome", "com.microsoft.edgemac", "com.vivaldi.Vivaldi"],
                           "items": BROWSER_COMMON[:6] + chromium_tabs + BROWSER_COMMON[6:] + [copy_url("com.brave.Browser", "chromium")]},
        "Safari": {"bundleIds": ["com.apple.Safari"],
                   "items": BROWSER_COMMON[:6] + [kc("Previous tab", "cmd+shift+[", "arrow.left.square"),
                                                  kc("Next tab", "cmd+shift+]", "arrow.right.square"),
                                                  kc("Show all tabs", "cmd+shift+\\", "square.grid.2x2"),
                                                  kc("Reader", "cmd+shift+r", "doc.plaintext"),
                                                  kc("History", "cmd+y", "clock.arrow.circlepath"),
                                                  kc("Downloads", "cmd+option+l", "arrow.down.circle")]
                   + BROWSER_COMMON[6:] + [copy_url("com.apple.Safari", "safari")]},
        "Finder": {"bundleIds": ["com.apple.finder"], "items": [
            kc("Back", "cmd+[", "chevron.left"), kc("Forward", "cmd+]", "chevron.right"),
            kc("Enclosing folder", "cmd+up", "arrow.up"), kc("Open selection", "cmd+down", "arrow.down"),
            kc("New window", "cmd+n", "macwindow.badge.plus"), kc("New folder", "cmd+shift+n", "folder.badge.plus"),
            kc("Get info", "cmd+i", "info.circle"), kc("Quick Look", "space", "eye"), kc("Duplicate", "cmd+d", "plus.square.on.square"),
            kc("Icon view", "cmd+1", "square.grid.2x2"), kc("List view", "cmd+2", "list.bullet"),
            kc("Column view", "cmd+3", "rectangle.split.3x1"), kc("Gallery view", "cmd+4", "photo.on.rectangle"),
            txt("Show hidden files", "cmd+shift+.", ".*"), kc("Go to folder", "cmd+shift+g", "folder"),
            kc("Home", "cmd+shift+h", "house"), kc("Desktop", "cmd+shift+d", "menubar.dock.rectangle"),
            kc("Downloads", "cmd+option+l", "arrow.down.circle"), kc("Applications", "cmd+shift+a", "square.grid.3x3"),
            kc("Move to Trash", "cmd+delete", "trash"), kc("Empty Trash", "cmd+shift+delete", "trash.slash", color="#8b1e1e"),
            kc("Find", "cmd+f", "magnifyingglass"), VOLUME_SLIDER]},
        "VS Code": {"bundleIds": ["com.microsoft.VSCode"], "items": [
            kc("Go back", "ctrl+-", "chevron.left"), kc("Go forward", "ctrl+shift+-", "chevron.right"),
            txt("Quick open", "cmd+p", "⌘P"), kc("Command palette", "cmd+shift+p", "command"),
            kc("Toggle sidebar", "cmd+b", "sidebar.left"), kc("Explorer", "cmd+shift+e", "doc.on.doc"),
            kc("Search in files", "cmd+shift+f", "magnifyingglass"), kc("Source control", "ctrl+shift+g", "arrow.triangle.branch"),
            kc("Extensions", "cmd+shift+x", "puzzlepiece"), kc("Terminal", "ctrl+`", "terminal"),
            txt("Toggle comment", "cmd+/", "//"), kc("Split editor", "cmd+\\", "rectangle.split.2x1"),
            kc("Close editor", "cmd+w", "xmark"), kc("Previous editor", "cmd+option+left", "arrow.left.square"),
            kc("Next editor", "cmd+option+right", "arrow.right.square"), kc("Save", "cmd+s", "square.and.arrow.down"),
            kc("Format document", "shift+option+f", "text.alignleft"), kc("Go to definition", "f12", "arrow.right.circle"),
            kc("Rename symbol", "f2", "pencil"), txt("Go to line", "ctrl+g", "Ln"), kc("Start debugging", "f5", "ladybug"),
            VOLUME_SLIDER]},
        "Terminal": {"bundleIds": ["com.apple.Terminal"], "items": [
            kc("New tab", "cmd+t", "plus.rectangle"), kc("New window", "cmd+n", "macwindow.badge.plus"),
            kc("Close tab", "cmd+w", "xmark.rectangle"), kc("Previous tab", "ctrl+shift+tab", "arrow.left.square"),
            kc("Next tab", "ctrl+tab", "arrow.right.square"), kc("Split pane", "cmd+d", "rectangle.split.1x2"),
            kc("Clear to start", "cmd+k", "eraser"), kc("Find", "cmd+f", "magnifyingglass"),
            txt("Interrupt (^C)", "ctrl+c", "^C"), txt("End of input (^D)", "ctrl+d", "^D"), txt("Suspend (^Z)", "ctrl+z", "^Z"),
            txt("Clear line (^U)", "ctrl+u", "^U"), txt("Line start (^A)", "ctrl+a", "^A"), txt("Line end (^E)", "ctrl+e", "^E"),
            kc("History up", "up", "arrow.up"), kc("History down", "down", "arrow.down"), kc("Complete (tab)", "tab", "arrow.right.to.line"),
            VOLUME_SLIDER]},
        "iTerm2": {"bundleIds": ["com.googlecode.iterm2"], "items": [
            kc("New tab", "cmd+t", "plus.rectangle"), kc("Close", "cmd+w", "xmark.rectangle"),
            kc("Previous tab", "cmd+left", "arrow.left.square"), kc("Next tab", "cmd+right", "arrow.right.square"),
            kc("Split vertically", "cmd+d", "rectangle.split.2x1"), kc("Split horizontally", "cmd+shift+d", "rectangle.split.1x2"),
            kc("Clear buffer", "cmd+k", "eraser"), kc("Find", "cmd+f", "magnifyingglass"),
            txt("Interrupt (^C)", "ctrl+c", "^C"), txt("End of input (^D)", "ctrl+d", "^D"), txt("Clear line (^U)", "ctrl+u", "^U"),
            VOLUME_SLIDER]},
        "Netflix (web)": {"bundleIds": [], "items": [
            kc("Back", "cmd+[", "chevron.left"), kc("Play / pause", "space", "playpause.fill", 56),
            kc("Back 10 s", "left", "gobackward.10", 50), kc("Forward 10 s", "right", "goforward.10", 50),
            kc("Mute", "m", "speaker.slash.fill"), kc("Fullscreen", "f", "arrow.up.left.and.arrow.down.right"),
            txt("Skip intro", "s", "Skip", 56), VOLUME_SLIDER]},
        "YouTube (web)": {"bundleIds": [], "items": [
            *player("youtube", "#cc0000"), timeline("browser"),
            kc("Play / pause (k)", "k", "playpause.fill", 56), kc("Back 10 s (j)", "j", "gobackward.10", 50),
            kc("Forward 10 s (l)", "l", "goforward.10", 50), kc("Next video", "shift+n", "forward.end.fill"),
            kc("Previous video", "shift+p", "backward.end.fill"), kc("Mute (m)", "m", "speaker.slash.fill"),
            kc("Fullscreen (f)", "f", "arrow.up.left.and.arrow.down.right"), txt("Captions (c)", "c", "CC"),
            kc("Theater mode (t)", "t", "rectangle.expand.vertical"), kc("Mini player (i)", "i", "pip"),
            txt("Faster (>)", "shift+.", "»"), txt("Slower (<)", "shift+,", "«"), VOLUME_SLIDER]},
        "Spotify": {"bundleIds": ["com.spotify.client"], "items": [
            *player("spotify", "#1db954"), timeline("spotify", "Song timeline (drag to seek)"), kc("Search", "cmd+k", "magnifyingglass"),
            kc("Shuffle", "option+s", "shuffle"), kc("Repeat", "option+r", "repeat"), md("Mute", "mute", "speaker.slash.fill"),
            VOLUME_SLIDER]},
        "Apple Music": {"bundleIds": ["com.apple.Music"], "items": [
            *player("music", "#e0283f"), timeline("music", "Song timeline (drag to seek)"), md("Mute", "mute", "speaker.slash.fill"),
            VOLUME_SLIDER]},
        "VLC": {"bundleIds": ["org.videolan.vlc"], "items": [
            timeline("vlc"),
            osa("Previous", 'tell application id "org.videolan.vlc" to previous', "backward.end.fill"),
            osa("Back 10 s", 'tell application id "org.videolan.vlc" to step backward', "gobackward.10"),
            osa("Play / pause", 'tell application id "org.videolan.vlc" to play', "playpause.fill", 56),
            osa("Forward 10 s", 'tell application id "org.videolan.vlc" to step forward', "goforward.10"),
            osa("Next", 'tell application id "org.videolan.vlc" to next', "forward.end.fill"),
            osa("Mute", 'tell application id "org.videolan.vlc" to mute', "speaker.slash.fill"),
            osa("Fullscreen", 'tell application id "org.videolan.vlc" to fullscreen', "arrow.up.left.and.arrow.down.right"),
            osa("Volume −", 'tell application id "org.videolan.vlc" to volumeDown', "speaker.wave.1.fill"),
            osa("Volume +", 'tell application id "org.videolan.vlc" to volumeUp', "speaker.wave.3.fill"), VOLUME_SLIDER]},
        # Shortcuts: Apple Mail menus, Apple support guides for Photos (pht9b4411b24) and
        # Podcasts (podcd31cff4), Notion help "keyboard-shortcuts"; Settings panes are
        # x-apple.systempreferences: URLs of the System Settings extensions.
        "Mail": {"bundleIds": ["com.apple.mail"], "items": [
            live("Unread count (live)", MAIL_UNREAD, 110, 15, {"kind": "keyCombo", "combo": "cmd+1"}),
            kc("New message", "cmd+n", "square.and.pencil", 50), kc("Get mail", "cmd+shift+n", "tray.and.arrow.down"),
            kc("Reply", "cmd+r", "arrowshape.turn.up.left"), kc("Reply all", "cmd+shift+r", "arrowshape.turn.up.left.2"),
            kc("Forward", "cmd+shift+f", "arrowshape.turn.up.right"), kc("Send", "cmd+shift+d", "paperplane.fill", 50, "#1e5bb8"),
            kc("Archive", "ctrl+cmd+a", "archivebox"), kc("Delete", "cmd+delete", "trash"),
            kc("Mark read / unread", "cmd+shift+u", "envelope.badge"), kc("Flag", "cmd+shift+l", "flag"),
            kc("Junk", "cmd+shift+j", "xmark.bin"), kc("Attach file", "cmd+shift+a", "paperclip"),
            kc("Search mailbox", "cmd+option+f", "magnifyingglass"), kc("Inbox", "cmd+1", "tray"),
            kc("Toggle sidebar", "ctrl+cmd+s", "sidebar.left"), VOLUME_SLIDER]},
        "System Settings": {"bundleIds": ["com.apple.systempreferences"], "items": [
            kc("Back", "cmd+[", "chevron.left"), kc("Forward", "cmd+]", "chevron.right"), kc("Search settings", "cmd+f", "magnifyingglass"),
            pane("Wi-Fi", "com.apple.wifi-settings-extension", "wifi"),
            pane("Bluetooth", "com.apple.BluetoothSettings", "dot.radiowaves.left.and.right"),
            pane("Network", "com.apple.Network-Settings.extension", "network"),
            pane("Displays", "com.apple.Displays-Settings.extension", "display"),
            pane("Sound", "com.apple.Sound-Settings.extension", "speaker.wave.2"),
            pane("Battery", "com.apple.Battery-Settings.extension", "battery.75percent"),
            pane("Appearance", "com.apple.Appearance-Settings.extension", "circle.lefthalf.filled"),
            pane("Notifications", "com.apple.Notifications-Settings.extension", "bell.badge"),
            pane("Focus", "com.apple.Focus-Settings.extension", "moon"),
            pane("Keyboard", "com.apple.Keyboard-Settings.extension", "keyboard"),
            pane("Trackpad", "com.apple.Trackpad-Settings.extension", "rectangle.and.hand.point.up.left"),
            pane("Privacy & Security", "com.apple.settings.PrivacySecurity.extension", "hand.raised"),
            pane("Accessibility permission list", "com.apple.preference.security?Privacy_Accessibility", "accessibility"),
            pane("Software Update", "com.apple.Software-Update-Settings.extension", "arrow.triangle.2.circlepath"),
            wid("Dark mode", "darkMode", 44), wid("Night Shift", "nightShift", 44), wid("Do Not Disturb", "dnd", 44),
            BRIGHTNESS_SLIDER]},
        "Notion": {"bundleIds": ["notion.id"], "items": [
            kc("Back", "cmd+[", "chevron.left"), kc("Forward", "cmd+]", "chevron.right"),
            kc("Search", "cmd+p", "magnifyingglass"), kc("New page", "cmd+n", "doc.badge.plus", 50),
            kc("Toggle sidebar", "cmd+\\", "sidebar.left"), kc("Notion AI", "cmd+j", "sparkles"),
            kc("Copy page link", "cmd+l", "link"), kc("Comment", "cmd+shift+m", "text.bubble"),
            txt("Heading 1", "cmd+option+1", "H1", 40), txt("Heading 2", "cmd+option+2", "H2", 40),
            txt("Heading 3", "cmd+option+3", "H3", 40), kc("To-do", "cmd+option+4", "checkmark.square"),
            kc("Bulleted list", "cmd+option+5", "list.bullet"), kc("Numbered list", "cmd+option+6", "list.number"),
            kc("Toggle list", "cmd+option+7", "list.triangle"), kc("Code block", "cmd+option+8", "chevron.left.forwardslash.chevron.right"),
            kc("Inline code", "cmd+e", "curlybraces"), kc("Strikethrough", "cmd+shift+s", "strikethrough"),
            kc("Bold", "cmd+b", "bold"), kc("Italic", "cmd+i", "italic"),
            kc("Duplicate block", "cmd+d", "plus.square.on.square"), kc("Move block up", "cmd+shift+up", "arrow.up.square"),
            kc("Move block down", "cmd+shift+down", "arrow.down.square"), kc("Dark mode", "cmd+shift+l", "circle.lefthalf.filled"),
            kc("New window", "cmd+shift+n", "macwindow.badge.plus"), VOLUME_SLIDER]},
        "Photos": {"bundleIds": ["com.apple.Photos"], "items": [
            PHOTO_SLIDER,
            live("Selected photos (live)", PHOTOS_SELECTED, 90, 2),
            kc("Years", "cmd+1", "calendar"), kc("Months", "cmd+2", "calendar.badge.clock"), kc("All photos", "cmd+3", "photo.on.rectangle"),
            kc("Back (stop viewing)", "cmd+up", "chevron.left"), kc("Previous photo", "left", "arrowtriangle.left.fill"),
            kc("Next photo", "right", "arrowtriangle.right.fill"), kc("Favorite", ".", "heart", 44, "#a8326e"),
            kc("Edit", "return", "slider.horizontal.3"), kc("Enhance", "cmd+e", "wand.and.stars"),
            kc("Rotate left", "cmd+r", "rotate.left"), kc("Rotate right", "cmd+option+r", "rotate.right"),
            kc("Crop (editing)", "c", "crop"), kc("Adjust (editing)", "a", "dial.medium"), kc("Filters (editing)", "f", "camera.filters"),
            kc("Info", "cmd+i", "info.circle"), kc("Hide photo", "cmd+l", "eye.slash"), kc("Duplicate", "cmd+d", "plus.square.on.square"),
            kc("Delete", "delete", "trash"), kc("Export", "cmd+shift+e", "square.and.arrow.up"), kc("Import", "cmd+shift+i", "square.and.arrow.down"),
            kc("Play video / Live Photo", "option+space", "play.circle"), kc("Search", "cmd+f", "magnifyingglass"),
            kc("Zoom in", "cmd+=", "plus.magnifyingglass"), kc("Zoom out", "cmd+-", "minus.magnifyingglass")]},
        "Podcasts": {"bundleIds": ["com.apple.podcasts"], "items": [
            kc("Skip back", "cmd+shift+left", "gobackward.15", 50), kc("Play / pause", "space", "playpause.fill", 56, "#8e44ad"),
            kc("Skip forward", "cmd+shift+right", "goforward.30", 50),
            kc("Slower", "cmd+option+down", "tortoise"), kc("Faster", "cmd+option+up", "hare"),
            kc("Volume down", "cmd+down", "speaker.wave.1.fill"), kc("Volume up", "cmd+up", "speaker.wave.3.fill"),
            kc("Go to show", "cmd+l", "rectangle.stack"), kc("Search", "cmd+f", "magnifyingglass"),
            kc("Refresh feeds", "cmd+r", "arrow.clockwise"), md("Play / pause (media key)", "play", "playpause"),
            VOLUME_SLIDER]},
        "Claude": {"bundleIds": ["com.anthropic.claudefordesktop"], "items": [
            wid("Usage (big)", "claudeUsage", 260, style="big", show="used"),
            wid("Usage (bars)", "claudeUsage", 320, style="bars", show="used"),
            wid("Usage left (bars)", "claudeUsage", 320, style="bars", show="left"),
            kc("New session", "cmd+n", "square.and.pencil", 50), kc("Command palette", "cmd+k", "command", 50),
            kc("Toggle sidebar", "cmd+b", "sidebar.left"), kc("Open folder", "cmd+shift+o", "folder"),
            kc("Previous session", "cmd+shift+[", "arrow.left.square"), kc("Next session", "cmd+shift+]", "arrow.right.square"),
            kc("Back", "cmd+[", "chevron.left"), kc("Forward", "cmd+]", "chevron.right"),
            kc("Keyboard shortcuts", "cmd+/", "keyboard"), VOLUME_SLIDER]},
    }


def categories():
    from . import palettes_more
    out = _base_categories()
    out.update(palettes_more.categories())
    return out


def apps():
    """{app name: {"bundleIds": [...], "items": [[label, button], ...]}}: the palettes
    above plus Apple's other apps (palettes_more), with Finder and Safari extended by
    the rest of Apple's Touch Bar controls for them."""
    from . import palettes_more
    out = _base_apps()
    out["Finder"]["items"] = out["Finder"]["items"][:-1] + palettes_more.finder_extras() + out["Finder"]["items"][-1:]
    out["Safari"]["items"] = out["Safari"]["items"] + palettes_more.safari_extras()
    for name, pal in palettes_more.apps().items():
        out.setdefault(name, pal)
    return out
