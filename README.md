# TouchFlex

TouchFlex gives you context-aware Touch Bar layouts on top of [MTMR](https://github.com/Toxblh/MTMR): a different layout for each frontmost app, plus per-site layouts inside browsers (YouTube, Netflix…). You edit everything in a local web UI on `127.0.0.1`, and TouchFlex compiles it into MTMR's `items.json`.

Everything runs locally. It has no Python dependencies: stdlib only, no pip, and no CDN.

## Requirements

| | |
|---|---|
| Mac with a Touch Bar | Checked on this Mac: MacBookPro15,1, `TouchBarServer` running |
| **MTMR 0.28 or newer** | **This Mac currently has MTMR 0.27.** Update it yourself from the MTMR menu-bar icon → *Check for Updates…* (MTMR's Sparkle feed serves 0.28). TouchFlex refuses to write `items.json` for older MTMR, because 0.27 has no `matchAppId`/`keyCombo` and crashes (`try!`) on keys it doesn't know. |
| Python 3.9+ | Uses only `/usr/bin` tools (`lsappinfo`, `osascript`, `launchctl`) |
| Optional: Xcode Command Line Tools | Needed only for `tools/build-mtmr-validator.sh` (see *Validation*) |

## How it works (the design choice)

I chose **Design A (one `items.json`, per-item `matchAppId`), plus a minimal Design B only for browser URLs.**

MTMR 0.28 already re-evaluates `matchAppId` on every app activation and rebuilds the bar when the visible set changes, so per-app switching is native: no daemon and no file rewrite. MTMR can't see browser tab URLs, though. A small watcher therefore rewrites `items.json` only when a browser's active tab moves into or out of a URL profile.

```
profiles.json ──compile──▶ items.json (all profiles; each item has matchAppId="^(?:bundle\.id)$")
                               │
                MTMR file watcher reloads ─▶ MTMR shows the items whose regex matches the frontmost app

URL watcher (only for browsers, only if a profile has URL patterns):
  frontmost = Brave & tab = youtube.com/watch  ─▶ recompile with override {Brave → "YouTube"} ─▶ items.json
```

### What I verified in MTMR's source (v0.28, `Toxblh/MTMR`)

| Question | Finding | Where |
|---|---|---|
| items.json location | `~/Library/Application Support/MTMR/items.json`. MTMR copies its default preset there if the file is missing. | `TouchBarController.swift` (`standardConfigPath`, `reloadStandardConfig`) |
| Hot reload | Yes. MTMR opens the file **once at launch** (`O_EVTONLY`) and watches `.write` events. 0.28 debounces reloads by 150 ms (`scheduleReload`); 0.27 had no debounce. | `AppDelegate.reloadOnDefaultConfigChanged` |
| ⚠️ Atomic rename | **Breaks hot reload.** After a rename, MTMR's watcher still points at the old, deleted inode, so it stops seeing changes. TouchFlex validates a temp file and then overwrites `items.json` **in place** (single `pwrite` + `ftruncate` + `fsync`). `tests/test_mtmr.py` reproduces both behaviours with a kqueue watcher identical to MTMR's. | — |
| Broken file | 0.28 shows a "bad preset" button. 0.27 crashed (`try!`). TouchFlex never writes a file that fails validation. | `ItemsParsing.swift` `barItemDefinitions()` |
| `matchAppId` | Added in **0.28**. It's an ICU regex checked with `firstMatch` against the frontmost bundle ID, and it's **unanchored**, so TouchFlex always emits `^…$`. It is compiled with `try!`, so an invalid regex would crash MTMR; TouchFlex checks every regex with `NSRegularExpression` through JXA first. With no frontmost app, every item shows. | `TouchBarController.createItems` |
| Reflow | Yes. The item set is recomputed on each app activation, and if it changed, a new bar is built and presented, so hidden items leave no gaps. If nothing matches, MTMR dismisses itself and the system bar returns. | `prepareTouchBar`, `updateActiveApp` |
| Item types | `staticButton`, `appleScriptTitledButton`, `shellScriptTitledButton`, `timeButton`, `battery`, `cpu`, `codexToday`, `codexQuota`, `dock`, `volume`, `brightness`, `weather`, `yandexWeather`, `currency`, `inputsource`, `music`, `group` (+`close`), `nightShift`, `dnd`, `pomodoro`, `network`, `darkMode`, `swipe`, `upnext`. Presets: `escape`, `delete`, `brightnessUp/Down`, `illuminationUp/Down`, `volumeUp/Down`, `mute`, `previous`, `play`, `next`, `sleep`, `displaySleep`, `exitTouchbar` | `ItemsParsing.swift` |
| Actions | `hidKey`, `keyPress`, `keyCombo` (0.28: modifiers `command`/`option`/`control`/`shift`), `appleScript`, `shellScript` (`executablePath` + `shellArguments`), `openUrl` | `Action` |
| Triggers | `singleTap`, `doubleTap`, `tripleTap`, `longTap` | `Action.Trigger` |
| Common params | `width`, `image` (`base64`/`filePath`/`inline`/**`systemName`** = SF Symbol, 0.28), `align` (left/center/right), `bordered`, `background` (hex), `title`, `matchAppId` | `GeneralParameters` |
| Native plugins | MTMR has no plugin API. "Plugins" are just the built-in item types above. | — |

## Install: TouchFlex.app (recommended)

```bash
tools/build_app.sh --install   # builds dist/TouchFlex.app, copies it to /Applications
```

TouchFlex.app lives in the menu bar (icon: a cut-corner frame with two bars). While the editor window is open it also has a Dock icon and shows in ⌘Tab;
closing the editor removes both and frees the editor's web view. It bundles the engine and
uses your `python3` (path recorded at build time), so no LaunchAgent is installed.

Inside the app the engine runs AppleScript through `Contents/Helpers/touchflex-osa-helper` (the app binary run with `--osa-helper`), one long-lived process that keeps the
scripts compiled and answers "which app is in front", instead of launching `osascript`/`lsappinfo` several times a
second (≈1-5 ms per call instead of 40-80 ms of CPU).

* **Launch:** starts the engine on 127.0.0.1:8765 and applies your profiles to MTMR.
  The editor opens in its own window the first time (menu: *Open Editor*).
* **Pause:** puts your plain MTMR `items.json` back without quitting; *Resume* re-applies.
* **Quit TouchFlex (⌘Q, `kill`, logout):** restores your plain MTMR config and stops the
  engine, so only normal MTMR is left running. Edits you make to `items.json` while
  TouchFlex is quit are kept and become the new "original".
* If the app crashes (no clean quit) the TouchFlex layout stays in MTMR; run
  `python3 -m touchflex restore` or open and quit the app.
* If an engine is already running on port 8765 (e.g. `python3 -m touchflex serve` in a
  terminal), the app uses it instead of starting its own; stop the terminal one first.
* Automation prompts now name **TouchFlex** (e.g. "TouchFlex wants to control Brave Browser").
* Logs: `~/.touchflex/logs/app.log` (menu: *Show Log*). To start at login, add
  TouchFlex in System Settings → General → Login Items.

## Install (CLI / LaunchAgent)

```bash
cd touchflex
scripts/run_tests.sh
```

```bash
scripts/install.sh            # asks first; add --build-validator to also build MTMR's parser
```

The install script only creates `~/Library/LaunchAgents/com.touchflex.agent.plist` and `~/.touchflex/`. **It does not touch MTMR.** Open <http://127.0.0.1:8765>, review the profiles, then press **Update Touch Bar**. The first apply copies your current `items.json` to `~/.touchflex/backup/original-items.json`, which is never overwritten.

Without the agent:

```bash
python3 -m touchflex serve    # UI + URL watcher in the foreground
```

```bash
python3 -m touchflex apply    # compile + install once
```

```bash
python3 -m touchflex validate # checks profiles.json; regexes are checked with ICU
```

```bash
python3 -m touchflex restore  # put the original items.json back
```

Uninstall: `scripts/uninstall.sh`. It asks before restoring the original `items.json` and before deleting `~/.touchflex`.

## macOS permissions: what will pop up

| Prompt | Triggered by | Approve? |
|---|---|---|
| **Accessibility** for *MTMR* (System Settings → Privacy & Security → Accessibility) | MTMR asks at launch (`AXIsProcessTrustedWithOptions`). Required for `keyCombo`/`keyPress`, i.e. nearly every button. | Yes |
| **Automation**: "*MTMR* wants access to control *Brave Browser / Google Chrome / Safari*" | The first tap of a **URL** (copy URL) button | Yes, if you want that button |
| **Automation**: "*MTMR* wants access to control *VLC* / *Spotify*" | The first tap of a VLC/Spotify button (they use AppleScript) | Yes |
| **Automation**: "*MTMR* wants access to control *Brave Browser*…" (again, for tab slots) | Tab icon/preview slots: each slot's AppleScript asks the browser for tab *N*'s title and switches tabs on tap | Yes, for tab widgets |
| **Screen Recording** for the process running TouchFlex (Terminal, or Python for the LaunchAgent) | Only if you turn on *Live thumbnails* in a Tab previews widget (*Ask for permission* in the inspector) | Optional. Without it, previews show the tab's icon |
| **Automation**: "*python3.x* (or *Python*) wants access to control *Brave Browser*…" | The URL watcher reading the active tab (and the tab list for tab widgets). ⚠️ Unverified: the exact process name macOS shows for a LaunchAgent-started Python. | Yes, for URL profiles. If you deny, the UI shows "Automation denied" and only URL switching stops. |

TouchFlex never asks for Accessibility itself, and the watcher only *reads* the tab URL. Safari's "Allow JavaScript from Apple Events" is **not** needed. To reset a denied prompt: System Settings → Privacy & Security → Automation.

## Your current MTMR setup is the default

On first run, TouchFlex turns the `items.json` you already have into a profile called **My MTMR setup** and makes it the **fallback**. Every app without its own profile keeps showing exactly what you have today: esc, the close-MTMR logo button, the dock, your custom AppleScript button, the clock, battery, and the brightness and volume controls.

Your items are kept verbatim as raw MTMR items, so nothing is translated or lost. TouchFlex's generic fallback is still there, but disabled.

After the first Apply, the source is `~/.touchflex/backup/original-items.json`, because MTMR's `items.json` then holds TouchFlex's output. To rebuild the profile from that backup, use *More → Re-import my MTMR setup*.

## Preset library, icons, logos, widgets, themes

- **Presets.** All of [Toxblh/MTMR-presets](https://github.com/Toxblh/MTMR-presets) is vendored in `presets/`: 80 files from 70+ authors, public domain (Unlicense; commit in `presets/UPSTREAM_COMMIT`).
  - The **Presets** button opens the presets taken apart into single elements: a *Buttons* and a *Widgets* tab (about 1,000 unique items; identical ones are listed once with every preset that has them), each flagged for shell commands, AppleScript, URLs and network use. **Add** puts one on the profile you're editing. Items that run shell commands ask first. The index is cached in `~/.touchflex/cache/`.
  - *TouchFlex presets* (complete bars for one app) are on the third tab.
  - 78 of the 80 import cleanly. Two contain invalid JSON (`Alister_cutomtoolbar`, `lnugraha`) and are shown as broken.
  - Import fixes:
    - Image paths that point at the author's disk (e.g. `~/Pictures/mtmr/esc.png`) are found in the preset folder and embedded.
    - Text scripts are inlined.
    - Items with misspelled or empty types are dropped, and a warning lists each one.
- **Icons and logos.**
  - `web/icons/` holds 132 icons and logos extracted from the presets (app logos, Apple logo, system glyphs).
  - It also holds previews of 235 SF Symbols.
  - Plus an emoji set.
  - Rebuild it with `python3 tools/build_icon_library.py`.
- **Widgets.** Every MTMR widget is now a first-class item with its own settings:
  - dock (auto-resize, app filter)
  - clock (format, time zone, locale)
  - weather and Yandex weather
  - currency
  - pomodoro
  - next calendar events (`upnext`)
  - CPU, network (units), now playing, battery
  - Do Not Disturb, dark mode, Night Shift, input source, sleep, delete
  - volume/brightness sliders, which can take a custom knob icon

  Anything else, such as groups and swipe gestures, works as a raw MTMR item with a JSON editor.
- **Themes.** The profile's *Look* card applies a colour theme to every button: MTMR default, Borderless, Graphite, Ocean, Sunset, Forest, Rose, Neon, Mono light, Rainbow. A theme sets background colour, border and SF icon colour.

## Editor: what you see is what the Touch Bar shows

- **Faithful preview.** The strip is drawn to MTMR's real metrics, measured from its source:
  - a 1085 × 30 pt black bar, 30 pt items with a rounded grey bezel, and 15 pt white system text;
  - pinned left/right items 8 pt apart and centre items 1 pt apart;
  - images at their true point size (PNG dpi is read, as MTMR does) and clipped like MTMR clips them;
  - SF Symbols rendered by the same AppKit renderer the compiler uses (`/api/render/sf`);
  - the dock with your real running apps and their icons, live clock and battery, and sliders with knobs;
  - AppleScript buttons borderless (MTMR forces that).

  The meter shows the used width and warns when the centre area will scroll.
- **Drag and drop** uses pointer events, so it's reliable in Brave, Chrome and Safari.
  - Drag items to reorder.
  - Drag them between *left · pinned*, *centre · scrolls* and *right · pinned*; the drop marker is labelled. Dropping in the middle makes an item scrollable, dropping on a side makes it fixed.
- **Fixed or scrollable.** Every button and widget has *Scrolling: Fixed / Scrollable*. Fixed items stay in place (MTMR's pinned groups); scrollable items sit in the middle area, which you swipe to scroll. Defaults: buttons are fixed, widgets are scrollable. A fixed item in the middle is pinned beside the scroll area: on its left, or on its right if it comes after every scrollable item. If a profile's fixed items are wider than the bar, its fixed middle items scroll instead, with a warning. In the preview a blue underline means fixed and orange means scrollable.
- **Presets (several Touch Bars per app).** Each profile starts with one preset. **+ Add preset** (above the Touch Bar preview) adds a copy of the preset you're viewing, up to 8. The first time, it also puts a **Preset toggle** (your MTMR default preset's rainbow Apple; its *Show number* option adds a "2/3" label) after Esc in every preset. Tapping it on the Touch Bar shows the next preset: 1 → 2 → 3 → 1. It calls `POST /api/presets/cycle` on the local TouchFlex server, which re-applies `items.json`; MTMR reloads it in well under a second. In the editor, click a preset to edit it, rename it, *Show on Touch Bar*, or delete it; *on bar* marks the live one. The toggle is also in the Widgets palette and can take your own icon.
- **Widget look.** Select a widget to get a *Look* section with what that widget lets you change: label, icon (plus size and colour), background colour and border. The clock, battery, network, weather, currency and pomodoro take an icon, background and border. Esc, Delete, Sleep and Exit also take a label. DnD, Dark Mode, Night Shift, music and input source take a background and border, but swap in their own icon. CPU takes an icon and border, but colours its own background by load. TouchFlex's cards and tab widgets take a colour. The dock and calendar can't be styled, because MTMR doesn't treat them as buttons. Preset items get background and border for the same set of types.
- **Text tools** (palette tab *Text*):
  - **Text suggestions** works like QuickType. It shows corrections and completions for the word you're typing, from macOS's spell checker; tap one to replace the word. Apple's own QuickType bar can't appear on MTMR's bar, because macOS only gives it to the app you're typing in.
  - It needs TouchFlex under *Privacy & Security › Accessibility*. The widget's settings show the status and an *Allow Accessibility…* button. Each rebuild of the ad-hoc-signed app may need that permission granted again.
  - TouchFlex reads only the 48 characters before the cursor, ~4 times a second, and only while a profile with the widget is in front. It skips password fields and writes only the suggestions to disk.
  - **Type text** buttons and actions type an emoji or snippet into the app in front: 😂 👍 ❤️ 🙏 🎉 🔥 ✅ 😊, or your own text. There's also the Emoji & Symbols picker. The server only types texts that are configured on your buttons.
  - Editing shortcuts: copy, cut, paste, paste as plain text, undo/redo, select all, bold/italic/underline, find/next/previous/replace, check spelling, word and line navigation and selection, delete word, delete to line start, forward delete, indent/outdent, toggle comment, new line without sending.
- **Long press on widgets.** Widgets built on MTMR's button class can run an action on long press (one-click: Lock screen, Screen saver, Sleep, Sleep display). Sliders, the app dock, the calendar and groups can't, because MTMR doesn't run actions on them.
- **Palette search** finds buttons across every category and app palette (e.g. "screenshot"). *Screenshot & System* has screenshot buttons that use macOS's own shortcuts (area or screen, to the clipboard or a file, plus the ⇧⌘5 toolbar), so MTMR needs no Screen Recording permission.
  - Drag palette items straight onto the bar.
  - Drag an item's **right edge** to resize it; double-click the edge for auto width.
  - Keyboard: Alt+←/→ moves the selected item, Delete removes it.
- **Width slider** for every button, widget, slider, raw preset item and tab slot. The bar updates while you drag; the change is saved when you let go.
- **Colours update live.**
  - *Button colour* is the bezel.
  - *Icon colour* recolours SF Symbols, and also PNG and preset images when set on that button. Themes and profile colours deliberately only touch SF Symbols, so colourful logos survive.
- **All apps.** The sidebar's *All apps* tab lists every app Spotlight knows on this Mac (≈250 here, from any folder), with real icons and which profile each uses.
  - *Customize* creates a profile for that app, starting as a copy of your normal bar plus tab icons for browsers, or opens the existing one.

## Player and Claude usage widgets

There are four TouchFlex presets: **Spotify player**, **Apple Music player**, **YouTube player** and **Claude**. They're in the default profiles, and *Presets → TouchFlex presets → Add / replace* installs one into an existing setup; it takes its app over from whichever profile had it.

| Widget | What it shows / does | Data |
|---|---|---|
| **Now playing** | Card with artwork, title, artist, elapsed/total time and a progress bar, tinted by the artwork; tap = play/pause (or open the app) | Spotify/Music AppleScript; YouTube via JavaScript in the active tab |
| **Player button** | play/pause (icon follows the player), like/favourite (Music & YouTube show the real state), next, previous, ±10 s | Same, and AppleScript-driven, so no Accessibility needed |
| **Claude usage** | 5-hour and weekly plan usage (*used* or *left*) with colour levels and reset countdown; *bars* or *big* style; tap opens Claude | Claude Code status line (see below) |

How it works:
- **MTMR's limits shape the cards** (verified by running MTMR 0.28's own code):
  - every file or base64 image is scaled to fit **24 × 24 pt**;
  - a title is **one line of 15 pt white text**.

  So a card can't be one big picture: a 300 pt image would be drawn 24 × 2 pt. Instead, a now-playing card is three buttons sharing a tint: 24 pt artwork, `Title — Artist`, and `▶ 1:39 ━━━──── 3:33`. Claude usage is the Claude logo plus a line like `🟢 5h ━━── 42%  🟡 7d ━━━─ 81%`.
- **The text is live.** TouchFlex writes it to small files in `~/.touchflex/cards/` about once a second while visible. MTMR's buttons read them, so nothing reloads, and TouchFlex no longer redraws images every second.
- **If TouchFlex isn't running** (its heartbeat file `~/.touchflex/agent.alive` is older than 15 s), cards hide, the Claude card says *TouchFlex is not running*, and tab slots show their tab's title instead of a possibly stale icon.
- **Spotify.**
  - Artwork is downloaded from Spotify's image server (`i.scdn.co` only); Apple Music artwork is read locally.
  - Spotify's AppleScript has no "liked" property, so its heart sends Spotify's own ⌥⇧B shortcut, which needs Accessibility.
  - **Spotify is not installed on the dev Mac, so its scripts are unverified.** The Music, Brave, Chrome and Safari scripts compile against those apps' dictionaries.
- **YouTube** works in a normal tab or as an installed web app (e.g. `com.brave.Browser.app.…`); TouchFlex finds the window that's showing YouTube. Without JavaScript the card still shows the title and thumbnail, but no time, progress or like state; its time slot cycles through "Turn on Allow JS / View › Developer ›". It needs the browser's *Allow JavaScript from Apple Events*. This is a menu item, separate from the normal JavaScript setting in Settings:
  - Brave/Chrome: in the menu bar, View › Developer › Allow JavaScript from Apple Events.
  - Safari: Settings › Advanced › Show features for web developers, then Develop › Allow JavaScript from Apple Events.

  The thumbnail comes from `i.ytimg.com`.
- **Claude usage.** In the Claude usage widget's settings, press *Connect Claude Code*. This adds a `statusLine` to `~/.claude/settings.json` (backed up first; it never replaces an existing status line). Claude Code then passes its documented `rate_limits` data to `touchflex/claude_statusline.py`, which keeps only the percentages and reset times.
  - The limits are account-wide, shared by the Claude app and Claude Code. They update whenever Claude Code refreshes its status line, and the card dims when the data is more than 6 h old.
  - TouchFlex does **not** read your Claude login token or call undocumented APIs.

## Palette

- **Categories:** Navigation, Tabs, Media, Volume, Shell, AppleScript, Players and Widgets.
- **App palettes:** a *Buttons for* picker adds a palette per app with verified shortcuts: Brave/Chrome, Safari, Finder, VS Code, Terminal, iTerm2, Netflix, YouTube, Spotify, Apple Music, VLC, Claude, Mail, System Settings, Notion, Photos and Podcasts. Claude's shortcuts were read from its app bundle; Photos and Podcasts come from Apple's support guides, Notion from Notion's help centre, and System Settings panes are `x-apple.systempreferences:` links checked against the pane extensions on this Mac.
- **Live app widgets:** Mail shows a live unread count (tap → inbox), and Photos a live "N selected". Both check the app is running first, so they never launch it. The first refresh asks for Automation access to Mail / Photos.
- **One-click app presets** (*Presets → TouchFlex presets*): Mail, System Settings, Notion, Photos and Podcasts.
- **Auto-switching:** the picker follows the profile you're editing.

## Browser tab widgets (Safari-style)

There are two separate widgets, usable in any profile bound to Brave, Chrome, Edge, Vivaldi, Chromium or Safari:

| Widget | Shows | Tap |
|---|---|---|
| **Tab icons** | One slot per tab with the site's favicon (optional short title); the active tab has a ring | Switches to that tab |
| **Tab previews** | Wider slots with a thumbnail of the page and its title | Switches to that tab |

How it works without making the bar flicker (tested end-to-end: TouchFlex's tab code against your real favicon cache, feeding MTMR 0.28's own button code, with tabs reordered, added and switched):
- Each slot is an MTMR `appleScriptTitledButton` whose image is a file, `~/.touchflex/tabs/<browser>/icon-N.png` or `preview-N.png`. MTMR re-reads that file on every refresh (1 s), and the TouchFlex agent rewrites only the files that changed. `items.json` is never rewritten for tab changes.
- An empty title collapses a slot to width 0, so slots past your last tab disappear.
- **TouchFlex is the only thing that asks the browser.** Once a second it fetches every tab's URL and title in a single request, writes `slots.txt` (tab count and titles) and the icon files, and the slot buttons read those files. If the browser can't be read (timeout, Automation denied), the tab widget's settings show the reason.
- **Favicons** come from the browser's own local icon cache (Chromium `Favicons` database), with no network requests. Safari's cache is in a protected container, so Safari tabs get a coloured letter tile.
- **Thumbnails are at most 24 pt wide**, because of MTMR's image limit. They're a screenshot of the browser window, taken after a tab has been in front for ~1.5 s, scaled to the Touch Bar and cached per page for 2 minutes. They're opt-in (*Live thumbnails*) and need Screen Recording permission. Tabs you haven't looked at yet show their icon. There is no way to get thumbnails of background tabs: browsers don't expose them to other apps.
- The agent (`python3 -m touchflex serve` or the LaunchAgent) must be running for icons and previews to update. Titles and tab switching work even without it.

### Suggestions while typing (tab widgets)

Turn on *Suggestions while typing* on a Tab icons / Tab previews widget (or add *Tab icons ⇄ suggestions while typing* from the palette). While you type in a text field, whether the address bar, a search box or a comment box, the tab slots make way for QuickType-style suggestions. They come back when the cursor leaves the field, or after *Stop after idle* seconds without typing (default 4; 0 = only when the cursor leaves).
- **Detection:** while the browser profile is in front, the helper polls the focused element 4× a second (Accessibility). Typing has *started* when the text or cursor of the focused field changes, and *stopped* on idle or when focus moves out of a text field. Only a hash of the caret state is compared; no keystrokes are watched, so no Input Monitoring is needed. The state goes to `~/.touchflex/cards/typing.txt`.
- **On the bar:** tab slots return an empty title while typing (MTMR collapses them), and the suggestion slots return an empty title unless typing. So nothing in `items.json` is rewritten and MTMR never reloads.
- **Speed:** suggestions appear within ~0.5 s; tabs step aside within ~1 s (their normal refresh).
- **Cost:** about +3–5 % MTMR CPU while Brave is in front (measured 10 % → 13–15 %).
- Built and tested for Brave (web text areas and the address bar). Chromium only exposes web fields to Accessibility once an assistive client asks, so the very first field you focus after launching Brave may take a moment to be detected.

## AI builder (Groq)

*✨ Build with AI* in the header: describe buttons, a live widget or a whole Touch Bar ("a Touch Bar for Figma: zoom, frames, present") and a Groq-hosted model designs it.
- **Key:** paste a Groq API key in the dialog (stored in `~/.touchflex/secrets.json`, mode 600), or set `GROQ_API_KEY` in the environment (`launchctl setenv GROQ_API_KEY …` for apps started from Finder) or in `~/.touchflex/.env`. The key goes only to `api.groq.com`, and the editor only ever sees its last 4 characters.
- **Model:** picked from the models your key can use (default `openai/gpt-oss-120b`, else Llama 3.3 70B …); change it in the dialog.
- **System prompt** (`touchflex/ai.py: system_prompt()`), generated from the live schema:
  - the exact JSON output shape and every button type, action kind, key name, media key and widget parameter;
  - design rules: real documented shortcuts only, SF Symbol icons, Touch Bar size, AppleScript that checks the app is running, sensible refresh intervals, no destructive / privileged code;
  - worked examples.
  When you're adding to a profile, its existing buttons are sent too, so it doesn't duplicate them.
- **Nothing is trusted:**
  - every element goes through the same validation as `profiles.json`;
  - invalid ones are listed as "left out" with the reason;
  - raw MTMR items, `sudo`, `rm -rf`, download-and-run and similar are blocked;
  - anything that runs shell / AppleScript is flagged, with *Show code* and a confirmation before it's added.
  Nothing reaches the Touch Bar until you press *Update Touch Bar*.
- Results can be added one by one, all at once, or (when the AI proposes an app/website profile) as a new profile.

## Sizes

MTMR has no icon-size key. It draws images at their own size and SF Symbols at a fixed 15 pt. TouchFlex therefore re-renders the icon itself:

- **SF Symbols** are drawn to PNG at the chosen point size and colour, with AppKit via `osascript`.
- **Images** are resampled with `sips`.

Both come out at 2× pixels and 144 dpi, so they stay sharp on the Touch Bar. Results are cached in `~/.touchflex/cache/icons`.

| Setting | Where | Effect |
|---|---|---|
| Icon size (8–24 pt; MTMR's image box is 24 pt, so icons are drawn centred in it) | *More → Global sizes & colours*, a profile's *Look* card, or one button | Re-renders SF Symbols, PNGs and preset images |
| Width scale (50–200 %) | global or per profile | Multiplies every item's width: buttons, dock, sliders, widgets |
| Icon colour | global, profile or button | Colour of SF Symbols (only when a size or colour is set) |
| Width (pt) | per button/widget | Exact width before scaling |

Each level inherits from the one above: button → profile → global. Leave a setting empty to keep MTMR's native behaviour.

## Profiles (`~/.touchflex/profiles.json`)

```jsonc
{
  "version": 1,
  "settings": { "urlPollSeconds": 1.0 },
  "profiles": [{
    "id": "brave", "name": "Brave", "enabled": true, "fallback": false,
    "matchBundleIds": ["com.brave.Browser", "re:com\\.brave\\.Browser\\.beta"], // exact, or re: + regex (full match)
    "matchUrlPatterns": [],                       // "youtube.com/watch" = host (+subdomains) + path prefix, or re:<regex on full URL>
    "buttons": [{
      "id": "b1", "type": "button",               // button | volume | brightness | scriptTitle | widget
      "label": "", "icon": {"kind": "sf", "value": "chevron.left"},   // sf | emoji | png (base64)
      "color": "#3a3a3c", "width": 44, "align": "center", "bordered": true,
      "action":     {"kind": "keyCombo", "combo": "cmd+["},  // none | keyCombo | media | shell | appleScript | openUrl
      "longAction": {"kind": "none"}
    }]
  }]
}
```

Exactly one enabled profile may be `"fallback": true`. It compiles to `^(?!(?:every other bundle id)$)`, because MTMR has no "else".

You can't list the same exact bundle ID in two enabled profiles: both layouts would show at once.

Shell and AppleScript text is stored exactly as you typed it and run as-is. Shell runs as `/bin/sh -c <your text>`. TouchFlex never builds scripts from other data. The only generated AppleScript is the URL reader, and its bundle IDs come from a fixed allow-list.

## Default profiles and where each shortcut comes from

| Profile | Matches | Buttons | Source |
|---|---|---|---|
| YouTube (URL) | `youtube.com/watch`, `/shorts`, `/live` in a browser | back, prev (⇧P), −10 (`j`), play (`k`), +10 (`l`), next (⇧N), mute (`m`), fullscreen (`f`), volume | support.google.com/youtube/answer/7631406 |
| Netflix (URL) | `netflix.com/watch` | back, −10 (←), play (space), +10 (→), mute (`m`), fullscreen (`f`), volume | help.netflix.com/en/node/24855 |
| Brave, Chrome | `com.brave.Browser`, `com.google.Chrome` | ⌘[ ⌘] ⌘R, prev/next tab ⌥⌘← / ⌥⌘→, ⌘1 ⌘2 ⌘3, ⌘9 last, ⌘T, ⌘W, copy URL, volume | support.google.com/chrome/answer/157179 (Mac) |
| Safari | `com.apple.Safari` | same, with tabs ⇧⌘[ / ⇧⌘] | support.apple.com/guide/safari/cpsh003 |
| VLC | `org.videolan.vlc` | AppleScript `previous`, `step backward/forward` (VLC's "short" jump, 10 s by default), `play`, `next`, `mute`, `fullscreen` | VLC's scripting dictionary on this Mac |
| Spotify | `com.spotify.client` | AppleScript `previous track`, `player position ±10`, `playpause`, `next track`; mute | Spotify AppleScript dictionary (**not installed here, unverified**) |
| Other media players | IINA, Music, TV, QuickTime | media keys, mute, ⌃⌘F, volume | macOS standard |
| Finder | `com.apple.finder` | ⌘[ ⌘] ⌘↑ ⌘N ⇧⌘N ⌘I space ⌘1/2/3 ⇧⌘. ⌘⌫ | support.apple.com/102650 |
| VS Code | `com.microsoft.VSCode` | ⌃- / ⌃⇧- nav, ⌘P, ⇧⌘P, ⌘B, ⌃\`, ⇧⌘F, ⌘/, ⌘\\, ⌘S, F5 | VS Code macOS shortcut PDF |
| Terminal | `com.apple.Terminal` | ⌘T ⌘W, ⌃⇧⇥ / ⌃⇥ tabs, ⌘D, ⌘K, ⌘F, ⌃C | support.apple.com/guide/terminal/trmlshtcts |
| iTerm2 | `com.googlecode.iterm2` | ⌘T ⌘W, ⌘← / ⌘→ tabs, ⌘D, ⇧⌘D, ⌘K, ⌘F, ⌃C | iterm2.com docs (**not installed here**) |
| Everything else | fallback | esc, media keys, mute, clock, DND, brightness, volume | — |

Note on your brief: it suggested ⇧⌘] for next tab in Chrome/Brave. Google's Mac shortcut page documents **⌥⌘→ / ⌥⌘←**, so those are the defaults. ⇧⌘] is Safari's documented shortcut.

## Validation pipeline (nothing broken ever reaches MTMR)

1. `schema.normalize_store` rejects bad IDs, colours, widths, unknown keys and modifiers, non-PNG images, `javascript:`/`file:` URLs, invalid regexes, duplicate bundle IDs and multiple fallbacks.
2. The compiler output is checked against a Python mirror of MTMR 0.28's decoder (`mtmr.validate_items`).
3. Every `matchAppId` regex is compiled with the real `NSRegularExpression` through `osascript -l JavaScript`. Python's `re` and ICU disagree on some syntax (e.g. `(?P<name>)`), so this matters.
4. Optional: **MTMR's own parser.** `tools/build-mtmr-validator.sh` compiles MTMR v0.28's `ItemsParsing.swift` and `JSONValue.swift` into `~/.touchflex/bin/mtmr-parse`. If it exists, every apply runs it and aborts on failure.
5. TouchFlex fsyncs the temp file, re-reads and re-validates it, saves the previous `items.json` to `backup/previous-items.json`, writes in place, and reads it back. If verification fails, it restores the previous bytes.

## Limitations (honest list)

- **MTMR 0.28+ is required**, and this Mac has 0.27 (see Requirements).
- **No per-tab dynamic icons or live favicons.** MTMR images are static (`base64`/file/SF Symbol). The closest workaround is a `scriptTitle` button, whose AppleScript output (e.g. the tab title) becomes the button text, refreshed every N seconds.
- **URL profiles poll.** MTMR gets no event when a tab changes, so the watcher polls the frontmost browser's URL about every 1 s and switches after two identical readings (~1–2 s). It doesn't poll at all when no browser is in front.
- **Each URL switch rewrites `items.json`, and MTMR rebuilds the bar.** Expect a short redraw. Plain app switches don't write anything.
- **Web shortcuts (`j`, `k`, `f`…) go to the page.** They do nothing if a text field (e.g. YouTube search) has focus, or before the player has focus on some sites.
- **If `items.json` didn't exist when MTMR started,** MTMR isn't watching it; quit and reopen MTMR once.
- **MTMR's own Customizer** (0.28) edits the same file. Saving there gets overwritten by TouchFlex's next apply. Use one or the other.
- **The preview strip is approximate:** widths are estimated, and SF Symbols are drawn as similar Unicode glyphs because browsers can't render SF Symbols.
- Firefox and Arc are not supported for URL profiles or tab widgets (no AppleScript tab access). App-level profiles work for any app.
- **Tab widgets need TouchFlex running.** They also poll once per second while a browser is in front (one AppleScript call per slot from MTMR, plus one tab-list call from TouchFlex).
- **Tab icons follow the front window only.** The ring and icons can lag the browser by ~1 s.
- **Text size and text colour can't be changed.** MTMR has no font or title-colour setting (one preset's `fontSize` key is ignored by MTMR). Height is fixed at the Touch Bar's 30 pt.
- **A resized or recoloured SF Symbol becomes a fixed-colour PNG.** It no longer follows the system's template tint. Leave size and colour unset to keep the native symbol.
- **Preset scripts are third-party code.** Some presets call tools you may not have (e.g. `blueutil`, `/Users/Shared/MTMR/spotify.scpt`). The import warnings list them, and those buttons do nothing until the tool exists.
- **Weather, Yandex weather and currency widgets make network requests from MTMR,** not from TouchFlex.
- **Logos in the icon library come from the public-domain presets.** The brands they depict (Apple, Spotify…) are their owners' trademarks; fine for personal use on your own Touch Bar.

## Manual Touch Bar checklist (things only you can verify on the Mac)

1. Update MTMR to 0.28 (menu-bar icon → *Check for Updates…*), then check that `python3 -m touchflex status` shows `"mtmrSupported": true`.
2. Install, open the UI, press **Update Touch Bar**. The Touch Bar should change within ~0.5 s, without restarting MTMR. *(This confirms in-place writes trigger MTMR's reload.)*
3. Switch between Brave, Chrome, Safari, Finder, VS Code and Terminal. Each should show its own layout, with no leftover buttons or gaps from other profiles.
4. Switch to an unlisted app (e.g. Mail). The fallback layout should appear.
5. In Brave: tap back, forward, reload, new tab, close tab, prev/next tab, 1/2/3/last. Then tap **URL** and paste: the current URL should paste (approve the Automation prompt for MTMR the first time).
6. Open `youtube.com/watch?v=…` in Brave. Within ~2 s the YouTube layout should appear. Check −10/+10, play, mute, fullscreen, next. Then go to the YouTube home page: the Brave layout should come back. Approve the Python Automation prompt on first use.
7. Repeat step 6 in Safari and Chrome, and with `netflix.com/watch/…`.
8. VLC: play a file, then check ±10 s, play/pause, fullscreen and mute (approve the Automation prompt for MTMR → VLC).
9. Volume and brightness sliders move the system volume and brightness.
10. Edit a button in the UI and press **Update Touch Bar**: the change should appear without restarting MTMR. Press Apply again: the result should say "Already up to date" and the bar shouldn't flicker.
11. *More → Restore original MTMR config*: your old layout should come back, and TouchFlex shows "paused" until the next Apply.
12. With an app that has no profile in front (e.g. Mail), the bar should look exactly like your current MTMR setup.
13. Set *Look → Icon size* to 22 on "My MTMR setup", then Apply. Its icons should grow, and Width 80% should tighten the layout. Reset both to inherit.
14. Presets → import one (e.g. *minimalistic*), bind it to an app, enable it, Apply. It should appear for that app only.
15. In *All apps*, click *Customize* on an app you use, change something, Apply, then switch to that app.
16. Add **Tab icons** to Brave, Apply, open a few tabs: favicons should appear within ~2 s and the ring should follow the active tab. Tapping a slot switches tabs, and closing tabs removes slots.
17. Add **Tab previews**, turn on *Live thumbnails*, allow Screen Recording, and look at each tab for 2 s: thumbnails should appear.
18. Log out and back in: `http://127.0.0.1:8765` should be up again, and the agent log at `~/.touchflex/logs/agent.log` should show no errors.

## Repo layout

```
touchflex/        Python package: schema, compiler, mtmr (validate/write/backup), engine (URL watcher), server,
                  presets (library import), icons + render.js (AppKit rendering), tabs (tab widgets), lenient_json, macos helpers
web/              UI (index.html, app.js, touchbar.js = faithful renderer + drag engine, style.css) + icons/ library
presets/          vendored Toxblh/MTMR-presets (public domain)
scripts/          install.sh, uninstall.sh, run_tests.sh
tools/            build-mtmr-validator.sh + mtmr-parse harness (MTMR's real parser), build_icon_library.py
tests/            unit, writer (kqueue), API/security, watcher, presets, icon, tab, card/palette tests (115)
```

## CPU and memory notes

- **Shared items.** MTMR 0.28 creates a new item each time one comes back on screen. Its brightness slider, clock, Do Not Disturb, Night Shift and dark-mode widgets start a repeating timer that is never stopped, so every re-creation leaked a timer. The brightness one makes a synchronous DisplayServices call on MTMR's main thread every 0.5 s. After a few days of app switching, MTMR sat at ~15% CPU and ~280 MB. TouchFlex now writes an item that is identical in several profiles **once**, matching all their apps, so MTMR keeps one instance while you move between them (the default setup goes from 166 to ~110 items). The leak still happens when you switch between profiles whose versions of a widget differ, e.g. different widths; giving them the same settings avoids it, and restarting MTMR clears leaked timers.
- **Cards.** A now-playing or Claude-usage card is refreshed every second while its profile is on screen, immediately when its app comes to the front, and every 15 s (players) or 30 s (usage) otherwise.
- **Editor.** Closing the editor window frees its web view. In a browser tab, the editor stops polling while the tab is hidden.
