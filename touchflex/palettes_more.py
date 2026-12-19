"""More palettes: Apple's own apps (the controls Apple put on the Touch Bar of its
apps, as keyboard shortcuts) and BetterTouchTool-style actions (window snapping,
system toggles, live system info, app launchers).

Shortcut sources: each app's menus on macOS 15 and Apple's support guides
(Notes, Calendar, Reminders, Messages, Preview, QuickTime Player, Pages, Numbers,
Keynote, Xcode, GarageBand, iMovie, Final Cut Pro, Logic Pro keyboard-shortcut
pages). Merged into palettes.categories() / palettes.apps().

Live items here refresh slowly (30 s and up) on purpose: each refresh starts a
shell, and the Touch Bar is for glancing, not monitoring.
"""
from .palettes import BRIGHTNESS_SLIDER, VOLUME_SLIDER, kc, live, md, osa, sh, timeline, txt, wid


def shell_live(label, command, width=90, every=60, action=None):
    """A live shell title (re-run every `every` s by MTMR)."""
    b = {"type": "scriptTitle", "lang": "shell", "source": command, "refreshInterval": every,
         "label": "", "width": width, "align": "center"}
    if action:
        b["action"] = action
        b["longAction"] = {"kind": "none"}
    return [label, b]


def launch(name, bundle_id, icon, width=44):
    return sh(f"Open {name}", f"open -b {bundle_id}", icon, width)


# ---- window management (BetterTouchTool-style) --------------------------------------
# One AppleScript per action. It finds the screen the front window is on (so it
# works with several displays), takes that screen's visible frame (no menu bar or
# Dock) and sets the window's position and size through System Events, which
# needs the Accessibility permission TouchFlex already has. Size is set between
# two position calls because some apps clamp a size that would cross the edge.

_WIN_HEAD = '''use framework "AppKit"
use scripting additions
on rectOf(r)
	try
		return {item 1 of item 1 of r, item 2 of item 1 of r, item 1 of item 2 of r, item 2 of item 2 of r}
	on error
		return {x of origin of r, y of origin of r, width of |size| of r, height of |size| of r}
	end try
end rectOf
tell application "System Events"
	set p to first application process whose frontmost is true
	if (count of windows of p) is 0 then return
	set w to window 1 of p
	set {wx, wy} to position of w
	set {ww, wh} to size of w
end tell
set scr to current application's NSScreen's screens() as list
set H to item 4 of my rectOf((item 1 of scr)'s frame())
set cx to wx + ww / 2
set cy to H - (wy + wh / 2)
set idx to 1
repeat with i from 1 to count of scr
	set f to my rectOf((item i of scr)'s frame())
	if cx >= (item 1 of f) and cx < (item 1 of f) + (item 3 of f) and cy >= (item 2 of f) and cy < (item 2 of f) + (item 4 of f) then
		set idx to i
		exit repeat
	end if
end repeat
set v to my rectOf((item idx of scr)'s visibleFrame())
set vx to item 1 of v
set vw to item 3 of v
set vh to item 4 of v
set vy to H - ((item 2 of v) + vh)
'''

_WIN_TAIL = '''
tell application "System Events"
	tell w
		set position to {round nx, round ny}
		set size to {round nw, round nh}
		set position to {round nx, round ny}
	end tell
end tell'''


def window_script(fx, fy, fw, fh):
    """Fractions of the screen's visible frame: x, y (from the top), width, height."""
    return (_WIN_HEAD + f'set nx to vx + {fx} * vw\nset ny to vy + {fy} * vh\n'
            f'set nw to {fw} * vw\nset nh to {fh} * vh' + _WIN_TAIL)


WINDOW_CENTER = _WIN_HEAD + '''set nw to ww
set nh to wh
if nw > vw then set nw to vw
if nh > vh then set nh to vh
set nx to vx + (vw - nw) / 2
set ny to vy + (vh - nh) / 2''' + _WIN_TAIL

# keeps the window's place relative to its screen, on the next screen
WINDOW_NEXT_DISPLAY = _WIN_HEAD + '''if (count of scr) < 2 then return
set rx to (wx - vx) / vw
set ry to (wy - vy) / vh
set rw to ww / vw
set rh to wh / vh
set v2 to my rectOf((item ((idx mod (count of scr)) + 1) of scr)'s visibleFrame())
set nx to (item 1 of v2) + rx * (item 3 of v2)
set ny to (H - ((item 2 of v2) + (item 4 of v2))) + ry * (item 4 of v2)
set nw to rw * (item 3 of v2)
set nh to rh * (item 4 of v2)''' + _WIN_TAIL


def win(label, frac, icon, width=44):
    return osa(label, window_script(*frac), icon, width)


WINDOW = [
    win("Left half", (0, 0, 0.5, 1), "rectangle.lefthalf.filled"),
    win("Right half", (0.5, 0, 0.5, 1), "rectangle.righthalf.filled"),
    win("Top half", (0, 0, 1, 0.5), "rectangle.tophalf.filled"),
    win("Bottom half", (0, 0.5, 1, 0.5), "rectangle.bottomhalf.filled"),
    win("Maximize", (0, 0, 1, 1), "rectangle.fill"),
    osa("Center", WINDOW_CENTER, "rectangle.center.inset.filled", 44),
    win("Almost maximize", (0.05, 0.05, 0.9, 0.9), "rectangle.inset.filled"),
    win("Left third", (0, 0, 1 / 3, 1), "rectangle.leadingthird.inset.filled"),
    win("Center third", (1 / 3, 0, 1 / 3, 1), "rectangle.center.inset.filled"),
    win("Right third", (2 / 3, 0, 1 / 3, 1), "rectangle.trailingthird.inset.filled"),
    win("Left two thirds", (0, 0, 2 / 3, 1), "rectangle.leadinghalf.inset.filled"),
    win("Right two thirds", (1 / 3, 0, 2 / 3, 1), "rectangle.trailinghalf.inset.filled"),
    win("Top left quarter", (0, 0, 0.5, 0.5), "rectangle.inset.topleft.filled"),
    win("Top right quarter", (0.5, 0, 0.5, 0.5), "rectangle.inset.topright.filled"),
    win("Bottom left quarter", (0, 0.5, 0.5, 0.5), "rectangle.inset.bottomleft.filled"),
    win("Bottom right quarter", (0.5, 0.5, 0.5, 0.5), "rectangle.inset.bottomright.filled"),
    osa("Move to next display", WINDOW_NEXT_DISPLAY, "display.2", 44),
    kc("Minimize", "cmd+m", "minus.square"), kc("Minimize all of app", "cmd+option+m", "minus.square.fill"),
    kc("Full screen", "ctrl+cmd+f", "arrow.up.left.and.arrow.down.right"),
    kc("Close window", "cmd+w", "xmark.square"), kc("Quit app", "cmd+q", "power"),
    kc("Hide app", "cmd+h", "eye.slash"), kc("Hide others", "cmd+option+h", "eye.slash.fill"),
    kc("Next window of app", "cmd+`", "macwindow.on.rectangle"),
    kc("Mission Control", "ctrl+up", "rectangle.3.group"), kc("App windows", "ctrl+down", "rectangle.stack"),
    kc("Space left", "ctrl+left", "arrow.left.to.line"), kc("Space right", "ctrl+right", "arrow.right.to.line"),
]

# ---- system toggles and actions (BetterTouchTool / Control Strip) -------------------
WIFI_TOGGLE = ('dev=$(networksetup -listallhardwareports | awk \'/Wi-Fi|AirPort/{getline; print $2; exit}\'); '
               '[ -n "$dev" ] || exit 0; '
               'if networksetup -getairportpower "$dev" | grep -q On; then networksetup -setairportpower "$dev" off; '
               'else networksetup -setairportpower "$dev" on; fi')
HIDDEN_FILES_TOGGLE = ('if [ "$(defaults read com.apple.finder AppleShowAllFiles 2>/dev/null)" = "1" ] || '
                       '[ "$(defaults read com.apple.finder AppleShowAllFiles 2>/dev/null)" = "YES" ]; '
                       'then defaults write com.apple.finder AppleShowAllFiles -bool false; '
                       'else defaults write com.apple.finder AppleShowAllFiles -bool true; fi; killall Finder')
DESKTOP_ICONS_TOGGLE = ('if [ "$(defaults read com.apple.finder CreateDesktop 2>/dev/null)" = "0" ]; '
                        'then defaults delete com.apple.finder CreateDesktop; '
                        'else defaults write com.apple.finder CreateDesktop -bool false; fi; killall Finder')
KEEP_AWAKE_TOGGLE = ('if pgrep -qf "caffeinate -dims"; then pkill -f "caffeinate -dims"; '
                     'else nohup caffeinate -dims >/dev/null 2>&1 & fi')
MIC_MUTE_TOGGLE = ('set s to get volume settings\n'
                   'if input volume of s > 0 then\n'
                   '  do shell script "defaults write local.touchflex.app micVolume -int " & (input volume of s)\n'
                   '  set volume input volume 0\n'
                   '  display notification "Microphone muted" with title "TouchFlex"\n'
                   'else\n'
                   '  set v to 75\n'
                   '  try\n    set v to (do shell script "defaults read local.touchflex.app micVolume") as integer\n  end try\n'
                   '  if v < 1 then set v to 75\n'
                   '  set volume input volume v\n'
                   '  display notification "Microphone on" with title "TouchFlex"\n'
                   'end if')
DOCK_AUTOHIDE_TOGGLE = ('tell application "System Events" to tell dock preferences to '
                        'set autohide to not autohide')
EJECT_ALL = 'tell application "Finder" to eject (every disk whose ejectable is true)'
CLIPBOARD_PLAIN = 'set the clipboard to (the clipboard as text)'
CLIPBOARD_CLEAR = 'set the clipboard to ""'
COPY_FINDER_PATHS = ('tell application "Finder" to set sel to selection as alias list\n'
                     'if sel is {} then return\n'
                     'set out to {}\n'
                     'repeat with f in sel\n  set end of out to POSIX path of f\nend repeat\n'
                     "set text item delimiters to linefeed\n"
                     'set the clipboard to (out as text)')
TYPE_DATE = ('set d to do shell script "date +%Y-%m-%d"\n'
             'tell application "System Events" to keystroke d')
TYPE_TIME = ('set d to do shell script "date +%H:%M"\n'
             'tell application "System Events" to keystroke d')
OPEN_CLIPBOARD_URL = 'u=$(pbpaste | head -n 1); case "$u" in http://*|https://*) open "$u";; esac'


def volume_preset(pct):
    return osa(f"Volume {pct}%", f"set volume output volume {pct}", "speaker.wave.2", 50)


SYSTEM = [
    sh("Wi-Fi on / off", WIFI_TOGGLE, "wifi"),
    osa("Mute microphone on / off", MIC_MUTE_TOGGLE, "mic.slash"),
    sh("Keep awake on / off", KEEP_AWAKE_TOGGLE, "cup.and.saucer"),
    sh("Hidden files on / off", HIDDEN_FILES_TOGGLE, "eye"),
    sh("Desktop icons on / off", DESKTOP_ICONS_TOGGLE, "menubar.dock.rectangle"),
    osa("Dock auto-hide on / off", DOCK_AUTOHIDE_TOGGLE, "dock.rectangle"),
    wid("Dark mode", "darkMode", 44), wid("Night Shift", "nightShift", 44), wid("Do Not Disturb", "dnd", 44),
    volume_preset(25), volume_preset(50), volume_preset(100),
    osa("Eject all disks", EJECT_ALL, "eject"),
    sh("Launchpad", "open -a Launchpad || open -a Apps", "square.grid.3x3"),
    sh("Siri", "open -a Siri", "mic.circle"),
    kc("Spotlight", "cmd+space", "magnifyingglass.circle"),
    kc("Show desktop", "cmd+f3", "menubar.dock.rectangle"),
    kc("Force quit…", "cmd+option+escape", "xmark.octagon"),
    kc("Lock screen", "ctrl+cmd+q", "lock"),
    sh("Screen saver", "open -b com.apple.ScreenSaver.Engine", "sparkles.tv"),
    sh("Sleep display", "pmset displaysleepnow", "moon.zzz"),
    sh("Sleep Mac", "pmset sleepnow", "powersleep"),
    sh("Relaunch Finder", "killall Finder", "arrow.clockwise.circle"),
    sh("Relaunch Dock", "killall Dock", "arrow.clockwise.square"),
    osa("Clipboard → plain text", CLIPBOARD_PLAIN, "doc.plaintext"),
    osa("Clear clipboard", CLIPBOARD_CLEAR, "clear"),
    osa("Copy Finder selection's path", COPY_FINDER_PATHS, "doc.on.clipboard"),
    sh("Open URL on clipboard", OPEN_CLIPBOARD_URL, "safari"),
    osa("Type today's date", TYPE_DATE, "calendar"),
    osa("Type the time", TYPE_TIME, "clock"),
    kc("Emoji & symbols", "ctrl+cmd+space", "face.smiling"),
    kc("Screenshot area → clipboard", "ctrl+cmd+shift+4", "camera.viewfinder", 50),
    kc("Screenshot & recording toolbar", "cmd+shift+5", "camera.on.rectangle", 50),
]

# ---- live info (BetterTouchTool widgets) --------------------------------------------
LIVE = [
    wid("Date", "time", 92, formatTemplate="EEE d MMM"),
    wid("Clock with seconds", "time", 80, formatTemplate="HH:mm:ss"),
    wid("Battery", "battery"), wid("CPU load", "cpu"), wid("Network speed", "network"),
    wid("Pomodoro timer", "pomodoro"), wid("Next calendar events", "upnext"),
    shell_live("Free disk space", "df -h / | awk 'NR==2 {print $4 \" free\"}'", 90, 300),
    shell_live("Memory free", "memory_pressure -Q | awk -F': ' '/percentage/ {print \"RAM \" $2 \" free\"}'", 110, 30,
               {"kind": "shell", "command": "open -a 'Activity Monitor'"}),
    shell_live("Local IP address", "ipconfig getifaddr en0 || ipconfig getifaddr en1 || echo offline", 110, 120),
    shell_live("Uptime", "uptime | sed -E 's/.*up +([^,]*),.*/up \\1/'", 90, 300),
    shell_live("Battery % (text)", "pmset -g batt | grep -Eo '[0-9]+%' | head -n 1", 50, 120),
]

LAUNCHERS = [
    launch("Finder", "com.apple.finder", "folder"),
    launch("Safari", "com.apple.Safari", "safari"),
    launch("Mail", "com.apple.mail", "envelope"),
    launch("Messages", "com.apple.MobileSMS", "message"),
    launch("Notes", "com.apple.Notes", "note.text"),
    launch("Calendar", "com.apple.iCal", "calendar"),
    launch("Reminders", "com.apple.reminders", "checklist"),
    launch("Music", "com.apple.Music", "music.note"),
    launch("Photos", "com.apple.Photos", "photo"),
    launch("Maps", "com.apple.Maps", "map"),
    launch("Terminal", "com.apple.Terminal", "terminal"),
    launch("System Settings", "com.apple.systempreferences", "gearshape"),
    launch("App Store", "com.apple.AppStore", "bag"),
    launch("Activity Monitor", "com.apple.ActivityMonitor", "waveform.path.ecg"),
    launch("Calculator", "com.apple.calculator", "plusminus"),
]


def categories():
    return {
        "Window (BetterTouchTool)": WINDOW,
        "System toggles (BetterTouchTool)": SYSTEM,
        "Live info": LIVE,
        "App launcher": LAUNCHERS,
    }


# ---- Apple's apps -----------------------------------------------------------------
def _fmt():
    return [kc("Bold", "cmd+b", "bold"), kc("Italic", "cmd+i", "italic"), kc("Underline", "cmd+u", "underline")]


def _align():
    return [kc("Align left", "cmd+shift+[", "text.alignleft"), kc("Align center", "cmd+shift+\\", "text.aligncenter"),
            kc("Align right", "cmd+shift+]", "text.alignright")]


def _player_keys(back="left", fwd="right"):
    return [kc("Back", back, "gobackward"), kc("Play / pause", "space", "playpause.fill", 56), kc("Forward", fwd, "goforward")]


FINDER_TAG_COLOURS = [("Red", 2, "#e5484d"), ("Orange", 1, "#f76b15"), ("Yellow", 3, "#ffc53d"), ("Green", 6, "#30a46c"),
                      ("Blue", 4, "#0090ff"), ("Purple", 5, "#8e4ec6"), ("Grey", 7, "#8b8d98"), ("No tag", 0, None)]


def finder_tag(name, index, colour):
    script = ('tell application "Finder"\n  repeat with f in (get selection)\n'
              f'    set label index of f to {index}\n  end repeat\nend tell')
    return osa(f"Tag {name}" if index else "Remove colour tag", script, "circle.fill" if index else "circle.slash", 36, colour)


def apps():
    """Extra app palettes and additions to existing ones ({name: {"bundleIds", "items"}})."""
    return {
        "Notes": {"bundleIds": ["com.apple.Notes"], "items": [
            kc("New note", "cmd+n", "square.and.pencil", 50), kc("New folder", "cmd+shift+n", "folder.badge.plus"),
            kc("Checklist", "cmd+shift+l", "checklist"), kc("Mark as checked", "cmd+shift+u", "checkmark.circle"),
            txt("Title", "cmd+shift+t", "Title", 50), txt("Heading", "cmd+shift+h", "Head", 50),
            txt("Subheading", "cmd+shift+j", "Sub", 44), txt("Body", "cmd+shift+b", "Body", 50),
            txt("Monostyled", "cmd+shift+m", "Mono", 50),
            kc("Bulleted list", "cmd+shift+7", "list.bullet"), kc("Dashed list", "cmd+shift+8", "list.dash"),
            kc("Numbered list", "cmd+shift+9", "list.number"), kc("Table", "cmd+option+t", "tablecells"),
            kc("Block quote", "cmd+'", "text.quote"), kc("Add link", "cmd+k", "link"), *_fmt(),
            kc("Indent", "cmd+]", "increase.indent"), kc("Outdent", "cmd+[", "decrease.indent"),
            kc("List view", "cmd+1", "list.bullet.rectangle"), kc("Gallery view", "cmd+2", "square.grid.2x2"),
            kc("Attachments", "cmd+3", "paperclip"), kc("Search", "cmd+option+f", "magnifyingglass"),
            kc("Emoji", "ctrl+cmd+space", "face.smiling"), VOLUME_SLIDER]},
        "Calendar": {"bundleIds": ["com.apple.iCal"], "items": [
            kc("Previous", "cmd+left", "chevron.left"), txt("Today", "cmd+t", "Today", 56), kc("Next", "cmd+right", "chevron.right"),
            txt("Day", "cmd+1", "Day", 44), txt("Week", "cmd+2", "Week", 50), txt("Month", "cmd+3", "Month", 56),
            txt("Year", "cmd+4", "Year", 44), kc("New event", "cmd+n", "plus", 44), kc("Go to date", "cmd+shift+t", "calendar"),
            kc("Event info", "cmd+i", "info.circle"), kc("Refresh", "cmd+r", "arrow.clockwise"),
            kc("Search", "cmd+option+f", "magnifyingglass"), wid("Next events (live)", "upnext"), VOLUME_SLIDER]},
        "Reminders": {"bundleIds": ["com.apple.reminders"], "items": [
            kc("New reminder", "cmd+n", "plus.circle", 50), kc("New list", "cmd+shift+n", "list.bullet.rectangle"),
            kc("Mark completed", "cmd+shift+c", "checkmark.circle"), kc("Flag", "cmd+shift+f", "flag"),
            kc("Show info", "cmd+i", "info.circle"), kc("Indent (subtask)", "cmd+]", "increase.indent"),
            kc("Outdent", "cmd+[", "decrease.indent"), kc("Find", "cmd+f", "magnifyingglass"),
            kc("Delete", "delete", "trash"), VOLUME_SLIDER]},
        "Messages": {"bundleIds": ["com.apple.MobileSMS"], "items": [
            kc("New message", "cmd+n", "square.and.pencil", 50), kc("Emoji", "ctrl+cmd+space", "face.smiling"),
            kc("Tapback", "cmd+t", "heart.text.square"), kc("Reply", "cmd+r", "arrowshape.turn.up.left"),
            kc("Details", "cmd+i", "info.circle"), kc("Previous conversation", "ctrl+shift+tab", "chevron.up"),
            kc("Next conversation", "ctrl+tab", "chevron.down"), kc("Search", "cmd+f", "magnifyingglass"),
            wid("Text suggestions", "textSuggest", slots=3), VOLUME_SLIDER]},
        "FaceTime": {"bundleIds": ["com.apple.FaceTime"], "items": [
            kc("Mute", "cmd+shift+m", "mic.slash.fill", 50, "#8b1e1e"), kc("Full screen", "ctrl+cmd+f", "arrow.up.left.and.arrow.down.right"),
            md("Volume −", "volumeDown", "speaker.wave.1.fill"), md("Volume +", "volumeUp", "speaker.wave.3.fill"), VOLUME_SLIDER]},
        "Contacts": {"bundleIds": ["com.apple.AddressBook"], "items": [
            kc("New contact", "cmd+n", "person.crop.circle.badge.plus", 50), kc("New group", "cmd+shift+n", "person.2"),
            kc("Edit", "cmd+l", "pencil"), kc("Search", "cmd+option+f", "magnifyingglass"), kc("Delete", "delete", "trash")]},
        "Maps": {"bundleIds": ["com.apple.Maps"], "items": [
            kc("Search", "cmd+f", "magnifyingglass"), kc("Directions", "cmd+r", "arrow.triangle.turn.up.right.diamond"),
            kc("Current location", "cmd+l", "location.fill"), kc("Zoom in", "cmd+=", "plus.magnifyingglass"),
            kc("Zoom out", "cmd+-", "minus.magnifyingglass"), txt("Explore", "cmd+1", "Map", 44), txt("Driving", "cmd+2", "Drive", 50),
            txt("Transit", "cmd+3", "Transit", 56), txt("Satellite", "cmd+4", "Sat", 44), txt("3D", "cmd+d", "3D", 40),
            kc("Rotate left", "cmd+left", "rotate.left"), kc("Rotate right", "cmd+right", "rotate.right"),
            kc("Face north", "cmd+shift+up", "location.north.line"), kc("Sidebar", "ctrl+cmd+s", "sidebar.left")]},
        "Preview": {"bundleIds": ["com.apple.Preview"], "items": [
            wid("Photo slider (drag through images)", "photoSlider", 220, keys="upDown", stepWidth=22),
            kc("Sidebar off", "cmd+option+1", "rectangle"), kc("Thumbnails", "cmd+option+2", "sidebar.left"),
            kc("Previous page", "option+up", "chevron.up"), kc("Next page", "option+down", "chevron.down"),
            kc("Go to page", "cmd+option+g", "number"),
            kc("Zoom out", "cmd+-", "minus.magnifyingglass"), txt("Actual size", "cmd+0", "100%"),
            kc("Zoom in", "cmd+=", "plus.magnifyingglass"), kc("Zoom to fit", "cmd+9", "arrow.up.left.and.down.right.magnifyingglass"),
            kc("Rotate left", "cmd+l", "rotate.left"), kc("Rotate right", "cmd+r", "rotate.right"),
            kc("Markup toolbar", "cmd+shift+a", "pencil.tip.crop.circle"), kc("Highlight", "ctrl+cmd+h", "highlighter", 44, "#9a7b00"),
            kc("Adjust colour", "cmd+option+c", "slider.horizontal.3"), kc("Inspector", "cmd+i", "info.circle"),
            kc("Slideshow", "cmd+shift+f", "play.rectangle"), kc("Find", "cmd+f", "magnifyingglass"),
            kc("Share / export as PDF", "cmd+p", "square.and.arrow.up")]},
        "QuickTime Player": {"bundleIds": ["com.apple.QuickTimePlayerX"], "items": [
            timeline("quicktime"), *_player_keys(), kc("Loop", "cmd+option+l", "repeat"), kc("Trim", "cmd+t", "timeline.selection"),
            kc("Rotate left", "cmd+shift+l", "rotate.left"), kc("Rotate right", "cmd+shift+r", "rotate.right"),
            kc("Full screen", "ctrl+cmd+f", "arrow.up.left.and.arrow.down.right"),
            kc("New screen recording", "ctrl+cmd+n", "record.circle", 44, "#8b1e1e"),
            kc("New movie recording", "cmd+option+n", "video"), kc("New audio recording", "ctrl+option+cmd+n", "waveform"),
            VOLUME_SLIDER]},
        "TV": {"bundleIds": ["com.apple.TV"], "items": [
            timeline("tv"), *_player_keys(), kc("Full screen", "ctrl+cmd+f", "arrow.up.left.and.arrow.down.right"),
            kc("Volume down", "cmd+down", "speaker.wave.1.fill"), kc("Volume up", "cmd+up", "speaker.wave.3.fill"),
            kc("Search", "cmd+f", "magnifyingglass"), VOLUME_SLIDER, BRIGHTNESS_SLIDER]},
        "Books": {"bundleIds": ["com.apple.iBooksX"], "items": [
            kc("Previous page", "left", "chevron.left"), kc("Next page", "right", "chevron.right"),
            kc("Smaller text", "cmd+-", "textformat.size.smaller"), kc("Bigger text", "cmd+=", "textformat.size.larger"),
            kc("Bookmark", "cmd+d", "bookmark"), kc("Library", "cmd+shift+l", "books.vertical"),
            kc("Search", "cmd+f", "magnifyingglass"), kc("Full screen", "ctrl+cmd+f", "arrow.up.left.and.arrow.down.right"),
            BRIGHTNESS_SLIDER]},
        "Pages": {"bundleIds": ["com.apple.iWork.Pages"], "items": [
            *_fmt(), *_align(), kc("Justify", "cmd+option+\\", "text.justify"),
            kc("Bigger", "cmd+=", "textformat.size.larger"), kc("Smaller", "cmd+-", "textformat.size.smaller"),
            kc("Comment", "cmd+shift+k", "text.bubble"), kc("Track changes", "cmd+shift+e", "pencil.and.list.clipboard"),
            kc("Paste and match style", "cmd+option+shift+v", "doc.on.clipboard"), kc("Inspector", "cmd+option+i", "paintbrush"),
            kc("Find", "cmd+f", "magnifyingglass"), VOLUME_SLIDER]},
        "Numbers": {"bundleIds": ["com.apple.iWork.Numbers"], "items": [
            kc("Row above", "option+up", "arrow.up.to.line"), kc("Row below", "option+down", "arrow.down.to.line"),
            kc("Column before", "option+left", "arrow.left.to.line"), kc("Column after", "option+right", "arrow.right.to.line"),
            txt("Formula", "=", "=", 40), kc("Copy style", "cmd+option+c", "paintbrush"), kc("Paste style", "cmd+option+v", "paintbrush.fill"),
            *_fmt(), kc("Inspector", "cmd+option+i", "slider.horizontal.3"), kc("Find", "cmd+f", "magnifyingglass"), VOLUME_SLIDER]},
        "Keynote": {"bundleIds": ["com.apple.iWork.Keynote"], "items": [
            kc("Play slideshow", "cmd+option+p", "play.fill", 50, "#1e5bb8"), kc("New slide", "cmd+shift+n", "plus.rectangle"),
            kc("Duplicate", "cmd+d", "plus.square.on.square"), kc("Group", "cmd+option+g", "square.on.square"),
            kc("Ungroup", "cmd+option+shift+g", "square.on.square.dashed"), kc("Bring forward", "cmd+option+shift+f", "square.2.layers.3d.top.filled"),
            kc("Send backward", "cmd+option+shift+b", "square.2.layers.3d.bottom.filled"), *_fmt(), *_align(),
            kc("Inspector", "cmd+option+i", "paintbrush"), VOLUME_SLIDER]},
        "TextEdit": {"bundleIds": ["com.apple.TextEdit"], "items": [
            *_fmt(), *_align(), kc("Fonts", "cmd+t", "textformat"), kc("Colours", "cmd+shift+c", "paintpalette"),
            kc("Bigger", "cmd+=", "textformat.size.larger"), kc("Smaller", "cmd+-", "textformat.size.smaller"),
            kc("Make plain / rich text", "cmd+shift+t", "doc.plaintext"), kc("Find", "cmd+f", "magnifyingglass"),
            kc("Emoji", "ctrl+cmd+space", "face.smiling"), wid("Text suggestions", "textSuggest", slots=3)]},
        "Calculator": {"bundleIds": ["com.apple.calculator"], "items": [
            txt("Clear", "escape", "C", 44), txt("Percent", "shift+5", "%", 40), txt("Divide", "/", "÷", 40),
            txt("Multiply", "shift+8", "×", 40), txt("Minus", "-", "−", 40), txt("Plus", "shift+=", "+", 40),
            txt("Equals", "return", "=", 44), txt("Basic", "cmd+1", "Basic", 50), txt("Scientific", "cmd+2", "Sci", 44),
            txt("Programmer", "cmd+3", "Prog", 50), kc("Paper tape", "cmd+t", "scroll"), kc("Copy result", "cmd+c", "doc.on.doc")]},
        "Xcode": {"bundleIds": ["com.apple.dt.Xcode"], "items": [
            kc("Run", "cmd+r", "play.fill", 44, "#1e7b34"), kc("Stop", "cmd+.", "stop.fill"), kc("Build", "cmd+b", "hammer"),
            kc("Test", "cmd+u", "checkmark.diamond"), kc("Clean build folder", "cmd+shift+k", "trash"),
            kc("Open quickly", "cmd+shift+o", "magnifyingglass"), kc("Find in project", "cmd+shift+f", "doc.text.magnifyingglass"),
            kc("Jump to definition", "ctrl+cmd+j", "arrow.right.circle"), txt("Comment", "cmd+/", "//"),
            kc("Re-indent", "ctrl+i", "text.alignleft"), kc("Back", "ctrl+cmd+left", "chevron.left"),
            kc("Forward", "ctrl+cmd+right", "chevron.right"), kc("Navigator", "cmd+0", "sidebar.left"),
            kc("Debug area", "cmd+shift+y", "rectangle.bottomthird.inset.filled"), kc("Inspectors", "cmd+option+0", "sidebar.right"),
            kc("Canvas", "cmd+option+return", "rectangle.split.2x1"), kc("Library", "cmd+shift+l", "plus.square"),
            kc("Breakpoint", "cmd+\\", "arrowtriangle.right.fill"), kc("Continue", "ctrl+cmd+y", "playpause"),
            kc("Step over", "f6", "arrow.turn.down.right"), kc("Step into", "f7", "arrow.down.to.line"),
            kc("Step out", "f8", "arrow.up.to.line")]},
        "GarageBand": {"bundleIds": ["com.apple.garageband10"], "items": [
            txt("To start", "return", "|◀", 44), kc("Play", "space", "playpause.fill", 50), kc("Record", "r", "record.circle", 44, "#8b1e1e"),
            kc("Cycle", "c", "repeat"), kc("Metronome", "k", "metronome"), kc("Smart Controls", "b", "slider.horizontal.3"),
            kc("Editors", "e", "pianokeys"), kc("Library", "y", "books.vertical"), kc("Loops", "o", "infinity"),
            kc("Musical typing", "cmd+k", "keyboard"), kc("Tuner", "cmd+u", "tuningfork"), kc("New track", "cmd+option+n", "plus"),
            VOLUME_SLIDER]},
        "Logic Pro": {"bundleIds": ["com.apple.logic10"], "items": [
            txt("To start", "return", "|◀", 44), kc("Play", "space", "playpause.fill", 50), kc("Record", "r", "record.circle", 44, "#8b1e1e"),
            kc("Cycle", "c", "repeat"), kc("Metronome", "k", "metronome"), kc("Mixer", "x", "slider.vertical.3"),
            kc("Smart Controls", "b", "slider.horizontal.3"), kc("Editors", "e", "pianokeys"), kc("Library", "y", "books.vertical"),
            kc("Loops", "o", "infinity"), kc("Musical typing", "cmd+k", "keyboard"), VOLUME_SLIDER]},
        "iMovie": {"bundleIds": ["com.apple.iMovieApp"], "items": [
            kc("Play", "space", "playpause.fill", 50), kc("Split clip", "cmd+b", "scissors"), kc("Detach audio", "cmd+option+b", "waveform"),
            kc("Freeze frame", "option+f", "pause.rectangle"), kc("Import", "cmd+i", "square.and.arrow.down"),
            kc("Zoom in", "cmd+=", "plus.magnifyingglass"), kc("Zoom out", "cmd+-", "minus.magnifyingglass"),
            kc("Full screen", "cmd+shift+f", "arrow.up.left.and.arrow.down.right"), kc("Share", "cmd+e", "square.and.arrow.up"),
            VOLUME_SLIDER]},
        "Final Cut Pro": {"bundleIds": ["com.apple.FinalCut"], "items": [
            kc("Play", "space", "playpause.fill", 50), txt("Select (A)", "a", "A", 36), txt("Trim (T)", "t", "T", 36),
            txt("Position (P)", "p", "P", 36), txt("Range (R)", "r", "R", 36), kc("Blade (B)", "b", "scissors"),
            txt("Mark in (I)", "i", "In", 40), txt("Mark out (O)", "o", "Out", 44), kc("Append (E)", "e", "text.append"),
            kc("Connect (Q)", "q", "arrow.up.to.line"), kc("Insert (W)", "w", "text.insert"), kc("Overwrite (D)", "d", "square.and.pencil"),
            kc("Blade at playhead", "cmd+b", "scissors.badge.ellipsis"), kc("Marker (M)", "m", "bookmark"),
            kc("Snapping (N)", "n", "pin"), kc("Skimming (S)", "s", "hand.point.right"),
            kc("Previous edit", "up", "arrow.up"), kc("Next edit", "down", "arrow.down"),
            kc("Zoom in", "cmd+=", "plus.magnifyingglass"), kc("Zoom out", "cmd+-", "minus.magnifyingglass"),
            kc("Zoom to fit", "shift+z", "arrow.left.and.right")]},
        "Voice Memos": {"bundleIds": ["com.apple.VoiceMemos"], "items": [
            kc("New recording", "cmd+n", "record.circle", 50, "#8b1e1e"), kc("Play / pause", "space", "playpause.fill", 50),
            kc("Trim", "cmd+t", "timeline.selection"), kc("Delete", "delete", "trash"), VOLUME_SLIDER]},
        "Activity Monitor": {"bundleIds": ["com.apple.ActivityMonitor"], "items": [
            wid("CPU load", "cpu"),
            shell_live("Memory free", "memory_pressure -Q | awk -F': ' '/percentage/ {print \"RAM \" $2 \" free\"}'", 110, 30),
            kc("Inspect process", "cmd+i", "info.circle"), kc("Quit process", "cmd+option+q", "xmark.octagon", 44, "#8b1e1e"),
            kc("Filter", "cmd+option+f", "magnifyingglass")]},
        "Photo Booth": {"bundleIds": ["com.apple.PhotoBooth"], "items": [
            kc("Take photo", "cmd+t", "camera.fill", 56, "#8b1e1e"), kc("Full screen", "ctrl+cmd+f", "arrow.up.left.and.arrow.down.right"),
            kc("Delete", "delete", "trash")]},
        "Freeform": {"bundleIds": ["com.apple.freeform"], "items": [
            kc("New board", "cmd+n", "plus.rectangle"), kc("Zoom in", "cmd+=", "plus.magnifyingglass"),
            kc("Zoom out", "cmd+-", "minus.magnifyingglass"), txt("Zoom 100%", "cmd+0", "100%"),
            kc("Group", "cmd+option+g", "square.on.square"), kc("Duplicate", "cmd+d", "plus.square.on.square"), *_fmt()]},
    }


def finder_extras():
    """Apple's Finder Touch Bar: colour tags, Quick Look, share targets."""
    return [*[finder_tag(n, i, c) for n, i, c in FINDER_TAG_COLOURS],
            kc("AirDrop", "cmd+shift+r", "airplayaudio"), kc("iCloud Drive", "cmd+shift+i", "icloud"),
            kc("Recents", "cmd+shift+f", "clock"), kc("Connect to server", "cmd+k", "server.rack"),
            kc("Path bar", "cmd+option+p", "point.topleft.down.curvedto.point.bottomright.up"),
            kc("Preview pane", "cmd+shift+p", "sidebar.right"), kc("Copy path", "cmd+option+c", "doc.on.clipboard"),
            kc("Make alias", "ctrl+cmd+a", "arrowshape.turn.up.right"), kc("Eject", "cmd+e", "eject")]


def safari_extras():
    """Apple's Safari Touch Bar: sidebar, private window, reading list, inspector."""
    return [kc("Sidebar", "cmd+shift+l", "sidebar.left"), kc("Bookmarks sidebar", "ctrl+cmd+1", "book"),
            kc("Reading list", "ctrl+cmd+2", "eyeglasses"), kc("Add to reading list", "cmd+shift+d", "eyeglasses"),
            kc("Private window", "cmd+shift+n", "hand.raised"), kc("Web inspector", "cmd+option+i", "hammer"),
            kc("Emoji", "ctrl+cmd+space", "face.smiling")]
