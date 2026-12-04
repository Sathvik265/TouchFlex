# TouchFlex: brag plan (editor focus)

## Answers

- **What is it?** A local web editor that gives your MacBook's Touch Bar a different layout for every app and website, compiled into MTMR's `items.json`.
- **Who is it for?** Touch Bar MacBook owners running MTMR who want the bar to show useful keys for whatever they're in: Brave, YouTube, VS Code, Claude.
- **What sets it apart?** It's context-aware (per app *and* per site), and the editor is WYSIWYG: the preview is drawn to MTMR's real metrics.
- **Most impressive claim:** Drag a key onto the bar, press *Update Touch Bar*, and MTMR reloads in well under a second. Live cards show now-playing and Claude plan usage on the bar.
- **Visual hook:** The same Touch Bar morphing as the frontmost app changes: Brave → YouTube → Claude.
- **Real UI shown:** The editor's own Touch Bar preview markup (lifted from the running editor with images inlined), its palette tiles, its stencil display type (`web/stencil.js`), its orange chamfered button, plus 2× screenshots of the full editor.
- **Tone:** `polished` leaning `app-store`: dark, precise, monospace, orange accent. Matches the editor's own "Stencil Labs" brutalist look.
- **Share caption:** "My MacBook's Touch Bar now changes with every app and website, and I design it in a local editor."

Data note: the profiles shown are the developer's own app list (Brave, YouTube, Claude…). No people, accounts, keys or hostnames appear. The Claude usage percentage is the developer's own plan usage, not personal data about anyone else.

## Visual identity

- Background `#121211` (editor dark paper), cells `#1c1c1b`, ink `#ecebe6`, muted `#8a8984`, hairlines `rgba(236,235,230,.14)`.
- Accent `#ff6a1a`, chamfered buttons, corner brackets.
- Display type: the editor's stencil face (`Stencil.make`). Body: JetBrains Mono → system monospace fallback, as in `style.css`.
- Touch Bar strips are the real `.sl-brk-wrap` markup from the editor, scaled up 2×.

## Music

120 BPM, 4/4, A minor, Am–F–C–G one chord per bar (2 s). Beat = 0.5 s = 15 frames at 30 fps. Kick on every beat, soft offbeat hats, sub bass on roots, plucked arpeggio, warm pad. Effects (cursor ticks, cut swooshes, the final "applied" chime) are tuned to A minor and sit under the music. Every cut lands on a beat.

## Storyboard (21 s, 1920×1080, 30 fps)

| # | Time | Beats | Scene | On screen | Motion / SFX |
|---|---|---|---|---|---|
| 1 | 0.0–3.0 | 0–6 | **Hook** | One big Touch Bar strip centered; above it a "frontmost app" chip. Headline: **A TOUCH BAR FOR EVERY APP** | Strip swaps Brave → YouTube → Claude on beats 0, 2, 4 with a short vertical slide; chip name flips. Headline draws in by 0.5 s and holds 2.5 s. Swoosh on each swap. |
| 2 | 3.0–6.0 | 6–12 | **Reveal** | TouchFlex logo + **TOUCHFLEX** in stencil type. Tagline: "Context-aware Touch Bar layouts for MTMR." | Stencil strokes draw on (3.0–3.8), tagline types in by 4.2, holds 1.8 s. |
| 3 | 6.0–10.0 | 12–20 | **Highlight 1: profiles** | Full editor screenshot in a window frame. Caption: "A profile per app. Or per website." | Window rises in; cursor moves to *YouTube* in the sidebar and clicks at 7.5 s (on a beat); editor swaps to the YouTube URL profile. Slow push-in. Tick on click. |
| 4 | 10.0–14.0 | 20–28 | **Highlight 2: drag a key** | Real palette tiles (Brave/Chrome) above the real Brave strip. Caption: "Drag a key onto the bar." | Tiles pop in one by one; cursor grabs *Reload* at 11.0, drags it to the strip, drops at 12.5: items part and the key lands. Tick on grab, thunk on drop. |
| 5 | 14.0–17.0 | 28–34 | **Highlight 3: live cards** | YouTube and Claude strips stacked, zoomed toward their cards. Caption: "Live cards: now playing, Claude usage." | Strips slide in staggered on beats 28 and 29, slow zoom. |
| 6 | 17.0–21.0 | 34–42 | **Outro** | The orange **UPDATE TOUCH BAR →** button; then logo + TOUCHFLEX + `github.com/Sathvik265/TouchFlex` + "100% local · MTMR 0.28+". | Cursor clicks the button at 17.5 (press + chime), button wipes away at 18.0, wordmark and URL hold 18.5–21.0. |

Durations: 3 + 3 + 4 + 4 + 3 + 4 = 21 s.
