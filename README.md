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

## Install

```bash
cd touchflex
scripts/run_tests.sh
```

```bash
scripts/install.sh            # asks first; add --build-validator to also build MTMR's parser
```

The install script only creates `~/Library/LaunchAgents/com.touchflex.agent.plist` and `~/.touchflex/`. **It does not touch MTMR.** Open <http://127.0.0.1:8765>, review the profiles, then press **Apply now**. The first apply copies your current `items.json` to `~/.touchflex/backup/original-items.json`, which is never overwritten.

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
| **Automation**: "*python3.x* (or *Python*) wants access to control *Brave Browser*…" | The URL watcher reading the active tab. ⚠️ Unverified: the exact process name macOS shows for a LaunchAgent-started Python. | Yes, for URL profiles. If you deny, the UI shows "Automation denied" and only URL switching stops. |

TouchFlex never asks for Accessibility itself, and the watcher only *reads* the tab URL. Safari's "Allow JavaScript from Apple Events" is **not** needed. To reset a denied prompt: System Settings → Privacy & Security → Automation.

## Your current MTMR setup is the default

On first run, TouchFlex turns the `items.json` you already have into a profile called **My MTMR setup** and makes it the **fallback**. Every app without its own profile keeps showing exactly what you have today: esc, the close-MTMR logo button, the dock, your custom AppleScript button, the clock, battery, and the brightness and volume controls.

Your items are kept verbatim as raw MTMR items, so nothing is translated or lost. TouchFlex's generic fallback is still there, but disabled.

After the first Apply, the source is `~/.touchflex/backup/original-items.json`, because MTMR's `items.json` then holds TouchFlex's output. To rebuild the profile from that backup, use *More → Re-import my MTMR setup*.

## Preset library, icons, logos, widgets, themes

- **Presets.** All of [Toxblh/MTMR-presets](https://github.com/Toxblh/MTMR-presets) is vendored in `presets/`: 80 files from 70+ authors, public domain (Unlicense; commit in `presets/UPSTREAM_COMMIT`).
  - The **Presets** button opens a gallery with screenshots and flags for shell commands, AppleScript, network widgets, API keys and external files.
  - **Import as profile** adds a preset as a *disabled* profile, so you can review third-party scripts before binding it to apps. **Use for all other apps** makes it the fallback instead.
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

## Sizes

MTMR has no icon-size key. It draws images at their own size and SF Symbols at a fixed 15 pt. TouchFlex therefore re-renders the icon itself:

- **SF Symbols** are drawn to PNG at the chosen point size and colour, with AppKit via `osascript`.
- **Images** are resampled with `sips`.

Both come out at 2× pixels and 144 dpi, so they stay sharp on the Touch Bar. Results are cached in `~/.touchflex/cache/icons`.

| Setting | Where | Effect |
|---|---|---|
| Icon size (8–28 pt) | *More → Global sizes & colours*, a profile's *Look* card, or one button | Re-renders SF Symbols, PNGs and preset images |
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
- Firefox and Arc are not supported for URL profiles (no AppleScript tab URL). App-level profiles work for any app.
- **Text size and text colour can't be changed.** MTMR has no font or title-colour setting (one preset's `fontSize` key is ignored by MTMR). Height is fixed at the Touch Bar's 30 pt.
- **A resized or recoloured SF Symbol becomes a fixed-colour PNG.** It no longer follows the system's template tint. Leave size and colour unset to keep the native symbol.
- **Preset scripts are third-party code.** Some presets call tools you may not have (e.g. `blueutil`, `/Users/Shared/MTMR/spotify.scpt`). The import warnings list them, and those buttons do nothing until the tool exists.
- **Weather, Yandex weather and currency widgets make network requests from MTMR,** not from TouchFlex.
- **Logos in the icon library come from the public-domain presets.** The brands they depict (Apple, Spotify…) are their owners' trademarks; fine for personal use on your own Touch Bar.

## Manual Touch Bar checklist (things only you can verify on the Mac)

1. Update MTMR to 0.28 (menu-bar icon → *Check for Updates…*), then check that `python3 -m touchflex status` shows `"mtmrSupported": true`.
2. Install, open the UI, press **Apply now**. The Touch Bar should change within ~0.5 s, without restarting MTMR. *(This confirms in-place writes trigger MTMR's reload.)*
3. Switch between Brave, Chrome, Safari, Finder, VS Code and Terminal. Each should show its own layout, with no leftover buttons or gaps from other profiles.
4. Switch to an unlisted app (e.g. Mail). The fallback layout should appear.
5. In Brave: tap back, forward, reload, new tab, close tab, prev/next tab, 1/2/3/last. Then tap **URL** and paste: the current URL should paste (approve the Automation prompt for MTMR the first time).
6. Open `youtube.com/watch?v=…` in Brave. Within ~2 s the YouTube layout should appear. Check −10/+10, play, mute, fullscreen, next. Then go to the YouTube home page: the Brave layout should come back. Approve the Python Automation prompt on first use.
7. Repeat step 6 in Safari and Chrome, and with `netflix.com/watch/…`.
8. VLC: play a file, then check ±10 s, play/pause, fullscreen and mute (approve the Automation prompt for MTMR → VLC).
9. Volume and brightness sliders move the system volume and brightness.
10. Edit a button in the UI and press **Apply now**: the change should appear without restarting MTMR. Press Apply again: the result should say "Already up to date" and the bar shouldn't flicker.
11. *More → Restore original MTMR config*: your old layout should come back, and TouchFlex shows "paused" until the next Apply.
12. With an app that has no profile in front (e.g. Mail), the bar should look exactly like your current MTMR setup.
13. Set *Look → Icon size* to 22 on "My MTMR setup", then Apply. Its icons should grow, and Width 80% should tighten the layout. Reset both to inherit.
14. Presets → import one (e.g. *minimalistic*), bind it to an app, enable it, Apply. It should appear for that app only.
15. Log out and back in: `http://127.0.0.1:8765` should be up again, and the agent log at `~/.touchflex/logs/agent.log` should show no errors.

## Repo layout

```
touchflex/        Python package: schema, compiler, mtmr (validate/write/backup), engine (URL watcher), server,
                  presets (library import), icons + render_sf.js (icon sizing), lenient_json, macos helpers
web/              UI (index.html, app.js, style.css) + icons/ library. No build step, no external requests
presets/          vendored Toxblh/MTMR-presets (public domain)
scripts/          install.sh, uninstall.sh, run_tests.sh
tools/            build-mtmr-validator.sh + mtmr-parse harness (MTMR's real parser), build_icon_library.py
tests/            unit, writer (kqueue), API/security, watcher, presets and icon-size tests (81)
```
