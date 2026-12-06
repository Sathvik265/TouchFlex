# TouchFlex

Context-aware Touch Bar layouts on top of [MTMR](https://github.com/Toxblh/MTMR): a different bar for each frontmost app, plus per-site bars inside browsers (YouTube, Netflix…). You design everything in a local web editor, and TouchFlex compiles it into MTMR's `items.json`.

Everything runs locally on `127.0.0.1`. No Python dependencies (stdlib only), no pip, no CDN.

<!-- <p align="center">
  <a href="docs/video/touchflex-demo.mp4"><img src="docs/video/touchflex-demo.jpg" alt="TouchFlex demo video (21 s): click to play" width="100%"></a>
  <br><sub>▶ Watch the 21-second demo</sub>
</p> -->

[![TouchFlex demo](https://img.shields.io/badge/▶-Watch_Demo-blue)](https://github.com/Sathvik265/TouchFlex/raw/refs/heads/main/docs/video/touchflex-demo.mp4)

![TouchFlex editor](docs/screenshots/editor.png)

<p align="center"><b>One bar per app or site:</b> Brave · YouTube player · Claude usage</p>

![Brave bar](docs/screenshots/bar-brave.png)
![YouTube player bar](docs/screenshots/bar-youtube.png)
![Claude usage bar](docs/screenshots/bar-claude.png)

## Features

- **Per-app and per-site profiles.** Each profile matches bundle IDs (exact or regex) and, for browsers, URL patterns. One profile is the fallback for every other app. Your existing MTMR setup is imported as that fallback on first run, so nothing changes until you want it to.
- **WYSIWYG editor.** The preview is drawn to MTMR's real metrics (1085 × 30 pt bar, real SF Symbols, live dock, clock and battery). Drag to reorder, drag between the pinned and scrolling areas, drag an edge to resize.
- **Several presets per app.** Up to 8 bars per profile, cycled by a toggle button on the Touch Bar.
- **Palette** of verified shortcuts for Brave/Chrome, Safari, Finder, VS Code, Terminal, iTerm2, Netflix, YouTube, Spotify, Music, VLC, Claude, Mail, Notion and more, plus every MTMR widget (dock, clock, weather, pomodoro, CPU, sliders…).
- **Live cards.** Now-playing cards for Spotify, Apple Music and YouTube; Claude plan usage (5-hour and weekly limits); live Mail unread count.
- **Browser tab widgets.** Favicons or thumbnails of your open tabs; tap to switch. They make way for QuickType-style suggestions while you type.
- **Preset library.** All of [Toxblh/MTMR-presets](https://github.com/Toxblh/MTMR-presets) (public domain) taken apart into ~1,000 individual buttons and widgets you can add one at a time.
- **AI builder.** Describe a bar ("a Touch Bar for Figma: zoom, frames, present") and a Groq-hosted model designs it. Every result is validated and anything that runs code is flagged before you add it.
- **Themes, icon sizes and colours** at global, profile or button level.

| Item inspector | Palette |
|---|---|
| ![Item inspector](docs/screenshots/inspector.png) | ![Palette](docs/screenshots/palette.png) |

| Preset library | Build with AI |
|---|---|
| ![Preset library](docs/screenshots/presets.png) | ![AI builder](docs/screenshots/ai.png) |

## Requirements

- A MacBook Pro with a Touch Bar (Apple silicon or Intel), macOS 12 or later.

That's all for the release download: TouchFlex.app includes MTMR 0.28 (built from its source) and its own Python. The CLI and building from source need Python 3.9+ and Xcode; the CLI also needs a separate [MTMR](https://github.com/Toxblh/MTMR) 0.28 or newer.

## Install

### Download (recommended)

1. Download `TouchFlex-<version>.dmg` from [Releases](https://github.com/Sathvik265/TouchFlex/releases), open it and drag **TouchFlex** to Applications.
2. Open TouchFlex. It isn't notarized by Apple, so macOS blocks the first launch: open **System Settings → Privacy & Security** and click **Open Anyway**.
3. Allow TouchFlex under **Privacy & Security → Accessibility**. Its keys send key presses, and the text-suggestions widget reads the field you type in.

TouchFlex is one menu-bar app: MTMR runs inside it, so there's no second app to start. If the separate MTMR app is running, TouchFlex offers to quit it, since two copies would fight over the Touch Bar. Your MTMR layout (`~/Library/Application Support/MTMR/items.json`) is kept and becomes TouchFlex's fallback profile.

- The editor opens in its own window the first time (menu: *Open Editor*).
- **Pause** shows your original layout; **Resume** re-applies your profiles.
- **Quit** puts your original `items.json` back and hands the Touch Bar back to macOS.
- The menu also has MTMR's settings (*Touch Bar → Hide Control Strip, Haptic Feedback, Volume/Brightness Gestures*) and *Start at Login*.
- Logs: `~/.touchflex/logs/app.log` (menu: *Show Log*).

### Build from source

```bash
tools/build_app.sh --install   # builds dist/TouchFlex.app (MTMR built in) and copies it to /Applications
```

The build clones MTMR's source at a pinned tag and commit into `build/` and compiles it into the TouchFlex binary, leaving out only MTMR's own menu, updater and customizer. Options:

- `--release`: universal (arm64 + x86_64) and bundles a checksum-verified standalone Python (python-build-standalone).
- `--no-mtmr`: the old layout, driving a separately installed MTMR.app.

### Make a release

```bash
tools/release.sh             # tests, universal build, dist/TouchFlex-<version>.dmg + .sha256
```

```bash
tools/release.sh --publish   # also tags v<version> and creates the GitHub Release (needs gh)
```

Bump `__version__` in `touchflex/__init__.py` first. Releases are signed ad-hoc, not notarized, so users get the *Open Anyway* step above and may need to re-allow Accessibility after an update.

### CLI / LaunchAgent

```bash
scripts/run_tests.sh
```

```bash
scripts/install.sh   # creates a LaunchAgent and ~/.touchflex; does not touch MTMR
```

Then open <http://127.0.0.1:8765> and press **Update Touch Bar**. The first apply backs up your current `items.json` to `~/.touchflex/backup/original-items.json`, which is never overwritten.

Without the agent:

```bash
python3 -m touchflex serve     # editor + URL watcher in the foreground
python3 -m touchflex apply     # compile and install once
python3 -m touchflex validate  # check profiles.json (regexes are checked with ICU)
python3 -m touchflex restore   # put the original items.json back
```

Uninstall with `scripts/uninstall.sh`. It asks before restoring `items.json` and before deleting `~/.touchflex`.

## How it works

TouchFlex writes **one `items.json`** containing every profile, with each item tagged `matchAppId="^(?:bundle\.id)$"`. MTMR 0.28 re-evaluates `matchAppId` on every app switch and rebuilds the bar itself, so per-app switching needs no daemon and no file rewrites.

MTMR can't see browser tabs, so a small watcher polls the frontmost browser's URL (~1 s) and rewrites `items.json` only when the tab enters or leaves a URL profile.

```
profiles.json ──compile──▶ items.json ──MTMR file watcher──▶ shows items whose regex matches the frontmost app

URL watcher (browsers only):
  frontmost = Brave & tab = youtube.com/watch ──▶ recompile with {Brave → "YouTube"} ──▶ items.json
```

Live widgets (now playing, Claude usage, tab icons) read small files under `~/.touchflex/cards/` and `~/.touchflex/tabs/` that TouchFlex refreshes about once a second, so `items.json` is never rewritten for them.

### Nothing broken reaches MTMR

1. `profiles.json` is schema-validated (IDs, colours, widths, keys, URLs, regexes, duplicate bundle IDs).
2. Compiled output is checked against a Python mirror of MTMR 0.28's decoder.
3. Every `matchAppId` regex is compiled with the real `NSRegularExpression` (MTMR crashes on an invalid one).
4. Optional: MTMR's own parser, built by `tools/build-mtmr-validator.sh`, runs on every apply.
5. The file is written **in place** (not an atomic rename, which breaks MTMR's file watcher), read back and verified. On failure the previous bytes are restored.

## macOS permissions

| Prompt | Why | Needed? |
|---|---|---|
| **Accessibility** for TouchFlex | Key-combo buttons (almost every button) and text suggestions | Yes |
| **Automation**: TouchFlex → Brave / Chrome / Safari / VLC / Spotify | Copy-URL, player and tab-slot buttons on first tap; URL profiles and tab widgets reading the active tab | For those features |
| **Screen Recording** for TouchFlex | *Live thumbnails* in the Tab previews widget | Optional |
| **Calendars / Location** for TouchFlex | MTMR's *Up Next* and *Weather* widgets, if you add them | Optional |

With a separate MTMR (CLI or `--no-mtmr`), the Accessibility and button Automation prompts name MTMR instead, and URL profiles may name Python.

YouTube player cards also need the browser's *Allow JavaScript from Apple Events* (Brave/Chrome: View › Developer; Safari: Develop menu). Reset a denied prompt in System Settings → Privacy & Security → Automation.

## Profiles

Stored in `~/.touchflex/profiles.json`:

```jsonc
{
  "version": 1,
  "settings": { "urlPollSeconds": 1.0 },
  "profiles": [{
    "id": "brave", "name": "Brave", "enabled": true, "fallback": false,
    "matchBundleIds": ["com.brave.Browser", "re:com\\.brave\\.Browser\\.beta"],
    "matchUrlPatterns": [],                 // "youtube.com/watch" or re:<regex on full URL>
    "buttons": [{
      "id": "b1", "type": "button",
      "icon": {"kind": "sf", "value": "chevron.left"},
      "width": 44, "action": {"kind": "keyCombo", "combo": "cmd+["}
    }]
  }]
}
```

Exactly one enabled profile may be the fallback, and a bundle ID can't appear in two enabled profiles. Shell and AppleScript actions run exactly as you typed them.

## Limitations

- URL profiles poll (~1–2 s to switch), and each URL switch makes MTMR redraw the bar. Plain app switches are instant.
- Web shortcuts (`j`, `k`, `f`…) do nothing while a text field on the page has focus.
- Firefox and Arc aren't supported for URL profiles or tab widgets (no AppleScript tab access). App profiles work for any app.
- MTMR limits images to 24 × 24 pt and titles to one line of 15 pt white text; text size and colour can't be changed.
- Tab widgets and live cards need TouchFlex running.
- With a separate MTMR (CLI or `--no-mtmr`): MTMR's own Customizer edits the same file, and TouchFlex's next apply overwrites it. Use one or the other.
- With a separate MTMR: if `items.json` didn't exist when MTMR started, quit and reopen MTMR once.
- Preset-library items are third-party code; some call tools you may not have installed.

## Repo layout

```
touchflex/   Python package: schema, compiler, MTMR writer/validator, URL watcher, server, presets, icons, tabs, cards, AI
app/         Swift menu-bar app (main.swift) and the built-in MTMR host (mtmr_host.swift)
web/         editor UI and icon library
presets/     vendored Toxblh/MTMR-presets (public domain)
scripts/     install.sh, uninstall.sh, run_tests.sh
tools/       build_app.sh, release.sh, MTMR validator build, icon library builder
tests/       unit, writer, API/security, watcher, preset, tab and card tests
docs/        screenshots
```
