"use strict";
// TouchFlex UI. No dependencies; never uses innerHTML with data.

const $ = (id) => document.getElementById(id);
const S = { store: null, status: null, sel: null, btn: null, apps: { running: [], installed: [] },
            palette: null, palTab: "Navigation", saveTimer: null, problems: [], overrides: {}, watch: {} };

// ---- SF Symbol -> glyph for the preview (browsers cannot render SF Symbols)
const GLYPH = {
  "chevron.left": "‹", "chevron.right": "›", "arrow.clockwise": "↻", "arrow.left.square": "⇤", "arrow.right.square": "⇥",
  "plus": "+", "xmark": "✕", "link": "🔗", "backward.fill": "⏮", "forward.fill": "⏭", "playpause.fill": "⏯",
  "backward.end.fill": "⏮", "forward.end.fill": "⏭", "gobackward.10": "↺10", "goforward.10": "10↻",
  "speaker.slash.fill": "🔇", "speaker.wave.2.fill": "🔊", "arrow.up.left.and.arrow.down.right": "⤢", "arrow.up": "↑",
  "macwindow.badge.plus": "⊞", "folder.badge.plus": "📁+", "info.circle": "ⓘ", "eye": "👁", "square.grid.2x2": "▦",
  "list.bullet": "☰", "rectangle.split.3x1": "▥", "trash": "🗑", "doc.text.magnifyingglass": "🔎", "command": "⌘",
  "sidebar.left": "◧", "terminal": "▸_", "magnifyingglass": "🔍", "rectangle.split.2x1": "◫", "square.and.arrow.down": "⤓",
  "ladybug": "🐞", "plus.rectangle": "⊕", "xmark.rectangle": "⊗", "rectangle.split.1x2": "⊟", "eraser": "⌫",
  "play.fill": "▶", "pause.fill": "⏸", "sun.max": "☀", "moon": "☾", "house": "⌂", "star": "★", "heart": "♥",
  "camera": "📷", "lock": "🔒", "bell": "🔔", "gear": "⚙", "music.note": "♪",
};
const WIDGET_TEXT = { escape: "esc", exitTouchbar: "✕", time: "12:34", battery: "🔋 87%", cpu: "CPU 12%", music: "♪ Now Playing",
  dnd: "☾", darkMode: "◐", nightShift: "☀︎", inputsource: "EN", network: "↑↓ 1 KB/s", sleep: "☕", displaySleep: "☕" };

// ---- palette definitions ---------------------------------------------------
const kc = (label, combo, icon, w = 44) => ({ type: "button", label, icon: icon ? { kind: "sf", value: icon } : null,
  width: w, align: "center", bordered: true, color: null, action: { kind: "keyCombo", combo }, longAction: { kind: "none" } });
const md = (label, key, icon, w = 44) => ({ type: "button", label, icon: icon ? { kind: "sf", value: icon } : null,
  width: w, align: "center", bordered: true, color: null, action: { kind: "media", key }, longAction: { kind: "none" } });
const PALETTE = {
  Navigation: [["Back", kc("", "cmd+[", "chevron.left")], ["Forward", kc("", "cmd+]", "chevron.right")],
    ["Reload", kc("", "cmd+r", "arrow.clockwise")], ["Esc", { type: "widget", widget: "escape", align: "left", width: 64 }],
    ["Up (Finder)", kc("", "cmd+up", "arrow.up")], ["Undo", kc("Undo", "cmd+z", null, 60)], ["Copy", kc("Copy", "cmd+c", null, 60)],
    ["Paste", kc("Paste", "cmd+v", null, 60)], ["Save", kc("", "cmd+s", "square.and.arrow.down")], ["Find", kc("", "cmd+f", "magnifyingglass")]],
  Tabs: [["New tab", kc("", "cmd+t", "plus")], ["Close tab", kc("", "cmd+w", "xmark")],
    ["Prev tab (Chrome/Brave)", kc("", "cmd+option+left", "arrow.left.square")], ["Next tab (Chrome/Brave)", kc("", "cmd+option+right", "arrow.right.square")],
    ["Prev tab (Safari)", kc("", "cmd+shift+[", "arrow.left.square")], ["Next tab (Safari)", kc("", "cmd+shift+]", "arrow.right.square")],
    ["Tab 1", kc("1", "cmd+1", null, 36)], ["Tab 2", kc("2", "cmd+2", null, 36)], ["Tab 3", kc("3", "cmd+3", null, 36)],
    ["Last tab", kc("last", "cmd+9", null, 44)], ["Reopen closed", kc("", "cmd+shift+t", "arrow.uturn.backward")]],
  Media: [["Play/Pause", md("", "play", "playpause.fill", 52)], ["Previous", md("", "previous", "backward.fill")],
    ["Next", md("", "next", "forward.fill")], ["Mute", md("", "mute", "speaker.slash.fill")],
    ["Seek −10 (YouTube j)", kc("", "j", "gobackward.10", 50)], ["Seek +10 (YouTube l)", kc("", "l", "goforward.10", 50)],
    ["Seek −10 (Netflix ←)", kc("", "left", "gobackward.10", 50)], ["Seek +10 (Netflix →)", kc("", "right", "goforward.10", 50)],
    ["Fullscreen (f)", kc("", "f", "arrow.up.left.and.arrow.down.right")], ["Full screen (⌃⌘F)", kc("", "ctrl+cmd+f", "arrow.up.left.and.arrow.down.right")]],
  Volume: [["Volume slider", { type: "volume", align: "right", width: 160 }], ["Brightness slider", { type: "brightness", align: "right", width: 140 }],
    ["Volume −", md("", "volumeDown", "speaker.wave.1.fill")], ["Volume +", md("", "volumeUp", "speaker.wave.3.fill")],
    ["Brightness −", md("", "brightnessDown", "sun.min")], ["Brightness +", md("", "brightnessUp", "sun.max")]],
  Shell: [["Shell command", { type: "button", label: "sh", width: 60, align: "center", bordered: true, color: null,
      action: { kind: "shell", command: "open -a Calculator" }, longAction: { kind: "none" } }],
    ["Shell title (live)", { type: "scriptTitle", lang: "shell", source: "date +%H:%M", refreshInterval: 30, label: "", width: 70, align: "center" }],
    ["Open URL", { type: "button", label: "Docs", width: 60, align: "center", bordered: true, color: null,
      action: { kind: "openUrl", url: "https://example.com" }, longAction: { kind: "none" } }]],
  AppleScript: [["AppleScript", { type: "button", label: "AS", width: 60, align: "center", bordered: true, color: null,
      action: { kind: "appleScript", script: 'display notification "Hello" with title "TouchFlex"' }, longAction: { kind: "none" } }],
    ["AppleScript title (live)", { type: "scriptTitle", lang: "appleScript", source: 'return (time string of (current date))', refreshInterval: 10, label: "", width: 90, align: "center" }]],
  Widgets: [], // filled from /api/palette
};

// ---- utilities --------------------------------------------------------------
function el(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") e.className = v;
    else if (k === "text") e.textContent = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "style") e.style.cssText = v;
    else e.setAttribute(k, v === true ? "" : v);
  }
  for (const k of kids.flat()) if (k != null) e.append(k.nodeType ? k : document.createTextNode(String(k)));
  return e;
}
const clone = (o) => JSON.parse(JSON.stringify(o));
function toast(msg, err = false) {
  const t = $("toast"); t.textContent = msg; t.className = "toast show" + (err ? " err" : "");
  clearTimeout(toast.t); toast.t = setTimeout(() => (t.className = "toast"), err ? 6000 : 2500);
}
async function api(path, opts = {}) {
  const init = { method: opts.method || "GET", headers: {} };
  if (opts.body !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.headers["X-TouchFlex"] = "1";
    init.body = JSON.stringify(opts.body);
  }
  const r = await fetch(path, init);
  const data = r.headers.get("content-type")?.includes("json") ? await r.json() : await r.text();
  if (!r.ok) { const e = new Error(data.error || r.statusText); e.problems = data.problems || []; throw e; }
  return data;
}
const profile = () => S.store?.profiles.find((p) => p.id === S.sel);
function uid(prefix, existing) {
  let i = 1; while (existing.has(`${prefix}${i}`)) i++; return `${prefix}${i}`;
}
function appName(bid) {
  const a = S.apps.installed.find((x) => x.bundleId === bid) || S.apps.running.find((x) => x.bundleId === bid);
  return a ? a.name : null;
}

// ---- persistence ------------------------------------------------------------
function changed() {
  render();
  clearTimeout(S.saveTimer);
  S.saveTimer = setTimeout(save, 400);
}
async function save() {
  try {
    const r = await api("/api/profiles", { method: "PUT", body: S.store });
    S.store = r.store; S.widths = r.widths; S.problems = [];
    renderProblems();
  } catch (e) {
    S.problems = e.problems.length ? e.problems : [e.message];
    renderProblems();
  }
}
async function refresh() {
  const st = await api("/api/state");
  S.store = st.store; S.status = st.status; S.overrides = st.overrides; S.watch = st.watch;
  S.state = st.state; S.lastError = st.lastError;
  if (!S.sel || !profile()) S.sel = S.store.profiles[0]?.id || null;
  render();
}
async function loadApps() {
  try { S.apps = await api("/api/apps"); } catch { /* ignore */ }
  const dl = $("app-options"); dl.replaceChildren();
  const seen = new Set();
  for (const a of [...S.apps.running, ...S.apps.installed]) {
    if (seen.has(a.bundleId)) continue; seen.add(a.bundleId);
    dl.append(el("option", { value: a.bundleId, label: `${a.name}${S.apps.running.includes(a) ? " (running)" : ""}` }));
  }
  render();
}

// ---- header -----------------------------------------------------------------
function renderHeader() {
  const s = S.status || {}; const p = $("pills"); p.replaceChildren();
  const pill = (text, cls) => p.append(el("span", { class: `pill ${cls || ""}`, text }));
  pill(`MTMR ${s.mtmrVersion || "not found"}`, s.mtmrSupported ? "ok" : "bad");
  pill(s.mtmrRunning ? "MTMR running" : "MTMR not running", s.mtmrRunning ? "ok" : "warn");
  pill(S.watch?.running ? "URL watcher on" : "URL watcher off", S.watch?.running ? "ok" : "");
  if (S.state?.paused) pill("paused (original config restored)", "warn");
  else if (!S.state?.activated) pill("not applied yet", "warn");
  const ov = Object.entries(S.overrides || {});
  if (ov.length) pill(`URL override: ${ov.map(([b, id]) => `${appName(b) || b} → ${id}`).join(", ")}`, "");
  if ((S.watch?.automationDenied || []).length) pill(`Automation denied: ${S.watch.automationDenied.join(", ")}`, "bad");
  const b = $("banner");
  if (s.mtmrVersion && !s.mtmrSupported) {
    b.hidden = false;
    b.textContent = `MTMR ${s.mtmrVersion} is installed. TouchFlex needs MTMR 0.28+ (per-app matchAppId, keyCombo shortcuts, SF Symbols). ` +
      `Update it yourself from the MTMR menu-bar icon → "Check for Updates…". "Apply now" is blocked until then, because older MTMR crashes on this file.`;
  } else if (!s.mtmrVersion) {
    b.hidden = false; b.textContent = "MTMR.app was not found in /Applications.";
  } else if (S.lastError) {
    b.hidden = false; b.textContent = `Last error: ${S.lastError}`;
  } else b.hidden = true;
}

// ---- profile list -----------------------------------------------------------
function profileSubtitle(p) {
  if (p.fallback) return "every app not listed elsewhere";
  const parts = p.matchBundleIds.map((b) => (b.startsWith("re:") ? b : appName(b) || b));
  if (p.matchUrlPatterns.length) parts.push(...p.matchUrlPatterns.map((u) => `🌐 ${u}`));
  return parts.join(", ") || "not bound to any app";
}
function renderList() {
  const ol = $("profile-list"); ol.replaceChildren();
  const front = S.watch?.frontmost;
  S.store.profiles.forEach((p, idx) => {
    const live = front && isLive(p, front);
    const li = el("li", { class: `${p.id === S.sel ? "active" : ""} ${p.enabled ? "" : "off"}`, draggable: "true",
      onclick: () => { S.sel = p.id; S.btn = null; render(); } },
      el("div", { class: "pname" }, el("span", { text: p.name }),
        p.fallback ? el("span", { class: "badge", text: "fallback" }) : null,
        p.matchUrlPatterns.length ? el("span", { class: "badge url", text: "URL" }) : null,
        live ? el("span", { class: "badge live", text: "active" }) : null),
      el("div", { class: "psub", text: profileSubtitle(p) }));
    li.addEventListener("dragstart", (e) => { e.dataTransfer.setData("text/x-profile", String(idx)); });
    li.addEventListener("dragover", (e) => { if (e.dataTransfer.types.includes("text/x-profile")) { e.preventDefault(); li.classList.add("drop-target"); } });
    li.addEventListener("dragleave", () => li.classList.remove("drop-target"));
    li.addEventListener("drop", (e) => {
      li.classList.remove("drop-target");
      const from = Number(e.dataTransfer.getData("text/x-profile"));
      if (Number.isNaN(from) || from === idx) return;
      const [m] = S.store.profiles.splice(from, 1); S.store.profiles.splice(idx, 0, m); changed();
    });
    ol.append(li);
  });
}
function isLive(p, front) {
  if (!p.enabled) return false;
  const ov = S.overrides || {};
  if (ov[front]) return ov[front] === p.id;
  if (p.fallback) return !S.store.profiles.some((q) => q !== p && q.enabled && !q.fallback && matchesApp(q, front));
  return matchesApp(p, front);
}
function matchesApp(p, bid) {
  return p.matchBundleIds.some((m) => {
    if (!m.startsWith("re:")) return m === bid;
    try { return new RegExp(`^(?:${m.slice(3)})$`).test(bid); } catch { return false; }
  });
}

// ---- profile editor ---------------------------------------------------------
function renderEditor() {
  const p = profile();
  $("empty").hidden = !!p; $("profile-editor").hidden = !p;
  if (!p) return;
  const name = $("p-name"); if (document.activeElement !== name) name.value = p.name;
  $("p-enabled").checked = p.enabled;
  $("fallback-note").textContent = p.fallback ? "Fallback: shown whenever no other enabled profile matches the frontmost app." : "";
  $("app-add-row").hidden = p.fallback; $("url-block").hidden = p.fallback;
  const chips = $("app-chips"); chips.replaceChildren();
  if (p.fallback) chips.append(el("span", { class: "muted", text: "All other apps" }));
  p.matchBundleIds.forEach((b, i) => chips.append(el("span", { class: "chip" },
    el("span", { text: b.startsWith("re:") ? "regex" : appName(b) || "app" }), el("code", { text: b }),
    el("button", { "aria-label": `Remove ${b}`, text: "✕", onclick: () => { p.matchBundleIds.splice(i, 1); changed(); } }))));
  const uchips = $("url-chips"); uchips.replaceChildren();
  p.matchUrlPatterns.forEach((u, i) => uchips.append(el("span", { class: "chip" }, el("code", { text: u }),
    el("button", { "aria-label": `Remove ${u}`, text: "✕", onclick: () => { p.matchUrlPatterns.splice(i, 1); changed(); } }))));
  renderStrip(p);
  renderInspector(p);
}

function estimateWidth(b) {
  if (b.width) return b.width;
  if (b.type === "volume" || b.type === "brightness") return 180;
  if (b.type === "widget") return ({ escape: 64, time: 70, music: 160, network: 80 })[b.widget] || 50;
  const t = b.type === "button" ? titleOf(b) : "…";
  return Math.max(44, 16 + 8 * t.length + (b.icon && b.icon.kind !== "emoji" ? 22 : 0));
}
function titleOf(b) { return b.icon?.kind === "emoji" ? b.icon.value + (b.label ? " " + b.label : "") : (b.label || ""); }

function buttonFace(b) {
  const kids = [];
  if (b.type === "widget") kids.push(el("span", { text: WIDGET_TEXT[b.widget] || b.widget }));
  else if (b.type === "volume") kids.push(el("span", { class: "ico", text: "🔊" }));
  else if (b.type === "brightness") kids.push(el("span", { class: "ico", text: "☀" }));
  else if (b.type === "scriptTitle") kids.push(el("span", { text: b.lang === "shell" ? "$ live…" : "⌥ live…" }));
  else {
    if (b.icon?.kind === "sf") kids.push(el("span", { class: "ico", title: b.icon.value, text: GLYPH[b.icon.value] || "◻︎" }));
    if (b.icon?.kind === "png") kids.push(el("img", { alt: "", src: `data:image/png;base64,${b.icon.value}` }));
    const t = titleOf(b); if (t) kids.push(el("span", { text: t }));
  }
  return kids;
}

function renderStrip(p) {
  const strip = $("strip"); strip.replaceChildren();
  const wrapW = strip.parentElement.clientWidth || 900;
  const scale = Math.min(1.2, Math.max(0.55, (wrapW - 4) / 1085));
  strip.style.setProperty("--scale", scale);
  const zones = { left: el("div", { class: "zone left" }), center: el("div", { class: "zone center" }), right: el("div", { class: "zone right" }) };
  let total = 0;
  p.buttons.forEach((b, i) => {
    const w = estimateWidth(b); total += w + 6;
    const node = el("div", { class: `tb ${b.type === "volume" || b.type === "brightness" ? "slider" : ""} ${b.type === "widget" ? "widget" : ""} ` +
        `${b.bordered === false ? "borderless" : ""} ${S.btn === i ? "selected" : ""}`, draggable: "true", tabindex: "0",
      role: "button", "aria-label": describe(b), title: describe(b),
      style: `width:${w * scale}px;${b.color ? `background:${b.color}` : ""}`,
      onclick: () => { S.btn = i; render(); },
      onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { S.btn = i; render(); e.preventDefault(); }
        if ((e.key === "Delete" || e.key === "Backspace") && e.target === node) { p.buttons.splice(i, 1); S.btn = null; changed(); } } },
      buttonFace(b));
    node.addEventListener("dragstart", (e) => { e.dataTransfer.setData("text/x-button", String(i)); node.classList.add("dragging"); });
    node.addEventListener("dragend", () => node.classList.remove("dragging"));
    node.addEventListener("dragover", (e) => { e.preventDefault(); node.classList.add("drop-before"); });
    node.addEventListener("dragleave", () => node.classList.remove("drop-before"));
    node.addEventListener("drop", (e) => { e.preventDefault(); e.stopPropagation(); node.classList.remove("drop-before"); dropAt(p, e, i, b.align); });
    zones[b.align || "center"].append(node);
  });
  strip.append(zones.left, zones.center, zones.right);
  strip.ondragover = (e) => e.preventDefault();
  strip.ondrop = (e) => { e.preventDefault(); dropAt(p, e, p.buttons.length, null); };
  const over = total > 1085;
  if (over) strip.append(el("span", { class: "overflow", text: "scrolls ›" }));
  $("strip-meta").textContent = `${p.buttons.length} items · ~${Math.round(total)} / 1085 pt${over ? " (center area will scroll)" : ""}`;
}
function dropAt(p, e, index, align) {
  const fromStrip = e.dataTransfer.getData("text/x-button");
  const fromPal = e.dataTransfer.getData("text/x-palette");
  if (fromStrip !== "") {
    const from = Number(fromStrip); const [m] = p.buttons.splice(from, 1);
    const to = from < index ? index - 1 : index;
    if (align && m.align !== align) m.align = align;
    p.buttons.splice(to, 0, m); S.btn = to; changed();
  } else if (fromPal) {
    const b = JSON.parse(fromPal); addButton(p, b, index);
  }
}
function addButton(p, b, index = p.buttons.length) {
  b = clone(b); b.id = uid("b", new Set(p.buttons.map((x) => x.id)));
  b.label ??= ""; b.align ??= "center";
  p.buttons.splice(index, 0, b); S.btn = index; changed();
}
function describe(b) {
  const a = b.action || {};
  const what = { keyCombo: a.combo, media: `media: ${a.key}`, shell: "shell", appleScript: "AppleScript", openUrl: a.url, none: "no action" }[a.kind];
  if (b.type === "widget") return `widget: ${b.widget}`;
  if (b.type === "volume" || b.type === "brightness") return `${b.type} slider`;
  return `${b.label || b.icon?.value || "button"} — ${what || b.type}`;
}

// ---- palette ----------------------------------------------------------------
function renderPalette() {
  const tabs = $("palette-tabs"); tabs.replaceChildren();
  for (const name of Object.keys(PALETTE)) {
    tabs.append(el("button", { role: "tab", "aria-selected": String(S.palTab === name), text: name,
      onclick: () => { S.palTab = name; renderPalette(); } }));
  }
  const pal = $("palette"); pal.replaceChildren();
  for (const [label, item] of PALETTE[S.palTab]) {
    const ico = item.type === "widget" ? (WIDGET_TEXT[item.widget] || "▣") : item.type === "volume" ? "🔊" : item.type === "brightness" ? "☀"
      : item.icon?.kind === "sf" ? GLYPH[item.icon.value] || "◻︎" : item.type === "scriptTitle" ? "⟳" : "⌨";
    const detail = item.action?.combo || item.action?.key || item.widget || item.type;
    const node = el("div", { class: "pal", draggable: "true", tabindex: "0", role: "button", title: "Drag to the strip or click to append",
      onclick: () => profile() && addButton(profile(), item),
      onkeydown: (e) => { if (e.key === "Enter") profile() && addButton(profile(), item); } },
      el("span", { class: "ico", text: ico }), el("span", {}, label, el("small", { text: detail })));
    node.addEventListener("dragstart", (e) => e.dataTransfer.setData("text/x-palette", JSON.stringify(item)));
    pal.append(node);
  }
}

// ---- inspector --------------------------------------------------------------
function field(label, input, full) { return [el("label", { text: label }), full ? el("div", { class: "full" }, input) : input]; }
function input(value, onchange, attrs = {}) {
  return el("input", { value: value ?? "", ...attrs, onchange: (e) => onchange(e.target.value) });
}
function select(value, options, onchange) {
  const s = el("select", { onchange: (e) => onchange(e.target.value) });
  for (const [v, t] of options) s.append(el("option", { value: v, text: t, selected: v === value }));
  return s;
}
function actionEditor(a, set) {
  const kinds = [["none", "No action"], ["keyCombo", "Key combo"], ["media", "Media / HID key"], ["shell", "Shell command"],
    ["appleScript", "AppleScript"], ["openUrl", "Open URL"]];
  const out = [...field("Action", select(a.kind, kinds, (k) => set(k === "none" ? { kind: "none" } :
    k === "keyCombo" ? { kind: k, combo: "cmd+c" } : k === "media" ? { kind: k, key: "play" } :
    k === "shell" ? { kind: k, command: "" } : k === "appleScript" ? { kind: k, script: "" } : { kind: k, url: "https://" })))];
  if (a.kind === "keyCombo") {
    const rec = input(a.combo, (v) => set({ kind: "keyCombo", combo: v.trim().toLowerCase() }),
      { class: "combo-rec", placeholder: "cmd+shift+]", "aria-label": "Key combo; focus and press keys to record" });
    rec.addEventListener("keydown", (e) => {
      if (e.key === "Tab") return;
      e.preventDefault();
      const k = keyName(e); if (!k) return;
      const mods = []; if (e.ctrlKey) mods.push("ctrl"); if (e.altKey) mods.push("option"); if (e.shiftKey) mods.push("shift"); if (e.metaKey) mods.push("cmd");
      rec.value = [...mods, k].join("+"); set({ kind: "keyCombo", combo: rec.value });
    });
    out.push(...field("Keys", el("div", {}, rec, el("div", { class: "hint", text: "Click the box and press the shortcut, or type e.g. cmd+option+right" }))));
  } else if (a.kind === "media") {
    out.push(...field("Key", select(a.key, (S.palette?.media || []).map((m) => [m, m]), (v) => set({ kind: "media", key: v }))));
  } else if (a.kind === "shell") {
    const ta = el("textarea", { spellcheck: "false", onchange: (e) => set({ kind: "shell", command: e.target.value }) }); ta.value = a.command || "";
    out.push(el("label", { class: "full", text: "Runs exactly this text with /bin/sh -c when tapped. Only paste commands you understand." }), el("div", { class: "full" }, ta));
  } else if (a.kind === "appleScript") {
    const ta = el("textarea", { spellcheck: "false", onchange: (e) => set({ kind: "appleScript", script: e.target.value }) }); ta.value = a.script || "";
    out.push(el("label", { class: "full", text: "AppleScript run by MTMR (controlling another app triggers an Automation prompt for MTMR)." }), el("div", { class: "full" }, ta));
  } else if (a.kind === "openUrl") {
    out.push(...field("URL", input(a.url, (v) => set({ kind: "openUrl", url: v.trim() }), { placeholder: "https://…" })));
  }
  return out;
}
const CODE_KEYS = { BracketLeft: "[", BracketRight: "]", Minus: "-", Equal: "=", Semicolon: ";", Quote: "'", Backslash: "\\",
  Comma: ",", Period: ".", Slash: "/", Backquote: "`", Space: "space", Enter: "return", Tab: "tab", Backspace: "delete",
  Escape: "escape", Delete: "forwarddelete", ArrowLeft: "left", ArrowRight: "right", ArrowUp: "up", ArrowDown: "down",
  Home: "home", End: "end", PageUp: "pageup", PageDown: "pagedown" };
function keyName(e) {
  if (/^Key[A-Z]$/.test(e.code)) return e.code.slice(3).toLowerCase();
  if (/^Digit\d$/.test(e.code)) return e.code.slice(5);
  if (/^F\d{1,2}$/.test(e.code)) return e.code.toLowerCase();
  return CODE_KEYS[e.code] || null;
}

function renderInspector(p) {
  const box = $("inspector"); box.replaceChildren();
  const b = p.buttons[S.btn];
  $("insp-title").textContent = b ? describe(b) : "";
  if (!b) { box.append(el("p", { class: "muted", text: "Select a button in the strip, or add one from the palette." })); return; }
  const upd = (patch) => { Object.assign(b, patch); changed(); };
  const f = el("div", { class: "form" });
  f.append(...field("Type", el("span", { text: b.type === "widget" ? `widget · ${b.widget}` : b.type })));
  if (b.type === "widget") {
    f.append(...field("Widget", select(b.widget, Object.entries(S.palette?.widgets || {}).map(([k, v]) => [k, `${k} — ${v}`]), (v) => upd({ widget: v }))));
  }
  if (b.type === "button" || b.type === "scriptTitle") {
    f.append(...field("Label", input(b.label, (v) => upd({ label: v }), { maxlength: "40" })));
    const kind = b.icon?.kind || "none";
    f.append(...field("Icon", el("div", { class: "row" },
      select(kind, [["none", "None"], ["sf", "SF Symbol"], ["emoji", "Emoji"], ["png", "PNG image"]],
        (k) => upd({ icon: k === "none" ? null : { kind: k, value: k === "sf" ? "star" : k === "emoji" ? "⭐️" : "" } })),
      kind === "sf" ? input(b.icon.value, (v) => upd({ icon: { kind: "sf", value: v.trim() } }), { placeholder: "play.fill", "aria-label": "SF Symbol name" }) : null,
      kind === "emoji" ? input(b.icon.value, (v) => upd({ icon: { kind: "emoji", value: v.trim() } }), { maxlength: "8", "aria-label": "Emoji" }) : null,
      kind === "png" ? el("input", { type: "file", accept: "image/png", "aria-label": "PNG file", onchange: (e) => readPng(e.target.files[0], (v) => upd({ icon: { kind: "png", value: v } })) }) : null)));
    f.append(...field("Colour", el("div", { class: "row" },
      el("input", { type: "color", value: (b.color || "#3a3a3c").slice(0, 7), "aria-label": "Background colour", onchange: (e) => upd({ color: e.target.value }) }),
      b.color ? el("button", { class: "small ghost", text: "Default", onclick: () => upd({ color: null }) }) : null,
      el("label", { class: "switch" }, el("input", { type: "checkbox", checked: b.bordered !== false, onchange: (e) => upd({ bordered: e.target.checked }) }), el("span", { text: "Bordered" })))));
  }
  if (b.type === "scriptTitle") {
    f.append(...field("Script", select(b.lang, [["appleScript", "AppleScript"], ["shell", "Shell (bash -c)"]], (v) => upd({ lang: v }))));
    const ta = el("textarea", { spellcheck: "false", onchange: (e) => upd({ source: e.target.value }) }); ta.value = b.source || "";
    f.append(el("label", { class: "full", text: "Its output becomes the button title, refreshed every N seconds." }), el("div", { class: "full" }, ta));
    f.append(...field("Refresh (s)", input(b.refreshInterval, (v) => upd({ refreshInterval: Number(v) }), { type: "number", min: "0.5", step: "0.5" })));
  }
  f.append(...field("Width (pt)", input(b.width ?? "", (v) => upd({ width: v === "" ? null : Number(v) }), { type: "number", min: "10", max: "1000", placeholder: "auto" })));
  f.append(...field("Position", select(b.align || "center", [["left", "Left (pinned)"], ["center", "Center (scrolls)"], ["right", "Right (pinned)"]], (v) => upd({ align: v }))));
  if (b.type === "button" || b.type === "scriptTitle") {
    f.append(el("h4", { class: "full", text: "On tap" }), ...actionEditor(b.action || { kind: "none" }, (a) => upd({ action: a })));
    f.append(el("h4", { class: "full", text: "On long press" }), ...actionEditor(b.longAction || { kind: "none" }, (a) => upd({ longAction: a })));
  }
  f.append(el("div", { class: "full row" },
    el("button", { class: "small", text: "Duplicate", onclick: () => addButton(p, b, S.btn + 1) }),
    el("button", { class: "small", text: "◀ Move", onclick: () => move(p, -1) }),
    el("button", { class: "small", text: "Move ▶", onclick: () => move(p, 1) }),
    el("button", { class: "small danger", text: "Delete", onclick: () => { p.buttons.splice(S.btn, 1); S.btn = null; changed(); } })));
  box.append(f);
}
function move(p, d) {
  const i = S.btn, j = i + d; if (j < 0 || j >= p.buttons.length) return;
  [p.buttons[i], p.buttons[j]] = [p.buttons[j], p.buttons[i]]; S.btn = j; changed();
}
function readPng(file, cb) {
  if (!file) return;
  if (file.type !== "image/png" || file.size > 200_000) { toast("Choose a PNG under 200 KB", true); return; }
  const r = new FileReader();
  r.onload = () => cb(String(r.result).split(",")[1]);
  r.readAsDataURL(file);
}

function renderProblems() {
  let ul = document.querySelector("#editor .problems");
  if (!S.problems.length) { ul?.remove(); return; }
  if (!ul) { ul = el("ul", { class: "problems" }); $("profile-editor").prepend(ul); }
  ul.replaceChildren(...S.problems.slice(0, 12).map((t) => el("li", { text: t })));
}

function render() { if (!S.store) return; renderHeader(); renderList(); renderEditor(); }

// ---- wiring -----------------------------------------------------------------
function confirmDialog(title, text, okLabel = "Confirm") {
  return new Promise((resolve) => {
    $("confirm-title").textContent = title; $("confirm-text").textContent = text; $("confirm-ok").textContent = okLabel;
    const d = $("dlg-confirm"); d.returnValue = "";
    d.addEventListener("close", () => resolve(d.returnValue === "ok"), { once: true });
    d.showModal();
  });
}
function wire() {
  $("p-name").addEventListener("input", (e) => { const p = profile(); if (p) { p.name = e.target.value; clearTimeout(S.saveTimer); S.saveTimer = setTimeout(save, 600); renderList(); } });
  $("p-enabled").addEventListener("change", (e) => { const p = profile(); p.enabled = e.target.checked; changed(); });
  const addApp = () => {
    const p = profile(); const v = $("app-search").value.trim(); if (!v) return;
    if (!v.startsWith("re:") && !/^[A-Za-z0-9][A-Za-z0-9.\-_]{0,199}$/.test(v)) {
      toast("That is not a bundle id (e.g. com.apple.Safari). Prefix regular expressions with re:", true); return;
    }
    const owner = S.store.profiles.find((q) => q !== p && q.enabled && q.matchBundleIds.includes(v));
    if (owner) { toast(`${v} is already used by "${owner.name}". Remove it there first.`, true); return; }
    if (!p.matchBundleIds.includes(v)) p.matchBundleIds.push(v);
    $("app-search").value = ""; changed();
  };
  $("btn-add-app").onclick = addApp;
  $("app-search").addEventListener("keydown", (e) => { if (e.key === "Enter") addApp(); });
  $("btn-refresh-apps").onclick = loadApps;
  const addUrl = () => { const p = profile(); const v = $("url-input").value.trim(); if (!v) return;
    if (!p.matchUrlPatterns.includes(v)) p.matchUrlPatterns.push(v); $("url-input").value = ""; changed(); };
  $("btn-add-url").onclick = addUrl;
  $("url-input").addEventListener("keydown", (e) => { if (e.key === "Enter") addUrl(); });
  $("btn-add-profile").onclick = () => {
    const ids = new Set(S.store.profiles.map((p) => p.id));
    const id = uid("profile-", ids);
    const fbIndex = S.store.profiles.findIndex((p) => p.fallback);
    const p = { id, name: "New profile", enabled: true, fallback: false, matchBundleIds: [], matchUrlPatterns: [],
      buttons: [{ id: "b1", type: "widget", widget: "escape", label: "", align: "left", width: 64 }] };
    S.store.profiles.splice(fbIndex < 0 ? S.store.profiles.length : fbIndex, 0, p);
    S.sel = id; S.btn = null; changed(); $("p-name").focus(); $("p-name").select();
  };
  $("btn-dup-profile").onclick = () => {
    const p = profile(); const c = clone(p); const ids = new Set(S.store.profiles.map((q) => q.id));
    c.id = uid(`${p.id.slice(0, 50)}-copy`, ids); c.name = `${p.name} copy`.slice(0, 60); c.fallback = false;
    c.matchBundleIds = []; c.matchUrlPatterns = [];
    S.store.profiles.splice(S.store.profiles.indexOf(p) + 1, 0, c); S.sel = c.id; changed();
  };
  $("btn-del-profile").onclick = async () => {
    const p = profile();
    if (!(await confirmDialog(`Delete "${p.name}"?`, "Its buttons are removed from profiles.json. Nothing changes on the Touch Bar until you press Apply now.", "Delete"))) return;
    S.store.profiles = S.store.profiles.filter((q) => q !== p); S.sel = S.store.profiles[0]?.id; S.btn = null; changed();
  };
  $("btn-apply").onclick = async () => {
    clearTimeout(S.saveTimer); await save();
    if (S.problems.length) { toast("Fix the validation errors first", true); return; }
    try { const r = await api("/api/apply", { method: "POST", body: {} });
      toast(r.result.changed ? "Applied: MTMR is reloading items.json" : "Already up to date"); }
    catch (e) { toast(e.message, true); }
    refresh();
  };
  $("btn-export").onclick = () => { window.location.href = "/api/export"; };
  $("import-file").onchange = async (e) => {
    const f = e.target.files[0]; e.target.value = ""; if (!f) return;
    if (f.size > 4_000_000) { toast("File too large", true); return; }
    let data; try { data = JSON.parse(await f.text()); } catch { toast("Not valid JSON", true); return; }
    const merge = await confirmDialog("Import profiles", "Merge keeps your other profiles and replaces ones with the same id. Cancel = replace everything.", "Merge");
    try { const r = await api("/api/import", { method: "POST", body: { data, mode: merge ? "merge" : "replace" } });
      S.store = r.store; S.sel = S.store.profiles[0]?.id; S.btn = null; render(); toast("Imported. Press Apply now to use it."); }
    catch (e2) { S.problems = e2.problems.length ? e2.problems : [e2.message]; renderProblems(); toast("Import rejected", true); }
  };
  const menu = $("menu-more");
  $("btn-more").onclick = (e) => { e.stopPropagation(); menu.hidden = !menu.hidden; $("btn-more").setAttribute("aria-expanded", String(!menu.hidden)); };
  document.addEventListener("click", () => { menu.hidden = true; });
  $("btn-view-json").onclick = async () => { $("json-out").textContent = await api("/api/compiled"); $("dlg-json").showModal(); };
  $("btn-reset").onclick = async () => {
    if (!(await confirmDialog("Reset to default profiles?", "Replaces all your profiles in ~/.touchflex/profiles.json with the built-in defaults. Export first if you want to keep them.", "Reset"))) return;
    try { const r = await api("/api/reset-defaults", { method: "POST", body: { confirm: true } }); S.store = r.store; S.sel = S.store.profiles[0]?.id; render(); toast("Defaults restored"); }
    catch (e) { toast(e.message, true); }
  };
  $("btn-restore").onclick = async () => {
    if (!(await confirmDialog("Restore original MTMR config?", "Writes the items.json backed up before TouchFlex's first apply back into MTMR and pauses TouchFlex until you press Apply now again. Your profiles are kept.", "Restore"))) return;
    try { await api("/api/restore", { method: "POST", body: { confirm: true } }); toast("Original MTMR config restored"); refresh(); }
    catch (e) { toast(e.message, true); }
  };
  window.addEventListener("resize", () => { const p = profile(); if (p) renderStrip(p); });
}

async function main() {
  wire();
  try {
    S.palette = await api("/api/palette");
    PALETTE.Widgets = Object.entries(S.palette.widgets).map(([k, v]) => [v, { type: "widget", widget: k, align: k === "escape" ? "left" : "center" }]);
    renderPalette();
    await refresh();
    loadApps();
    setInterval(async () => { // live status (frontmost app, overrides) without clobbering edits
      try { const st = await api("/api/state"); S.status = st.status; S.overrides = st.overrides; S.watch = st.watch; S.state = st.state; S.lastError = st.lastError; renderHeader(); renderList(); } catch { /* server gone */ }
    }, 3000);
  } catch (e) { toast(`Cannot reach the TouchFlex server: ${e.message}`, true); }
}
main();
