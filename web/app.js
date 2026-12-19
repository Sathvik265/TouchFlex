"use strict";
// TouchFlex UI. No dependencies; never uses innerHTML with data.

const $ = (id) => document.getElementById(id);
const S = { store: null, status: null, sel: null, btn: null, apps: { running: [], installed: [] },
            palette: null, palTab: "Navigation", saveTimer: null, problems: [], overrides: {}, watch: {},
            icons: { preset: [], sf: [] }, sfSet: new Set(), presets: null, iconTab: "SF Symbols", iconCb: null,
            layout: {}, palQuery: "", elements: null, presetTab: "Buttons", presetShown: 120, editPreset: {} };

// Colour themes: applied to every button of the open profile (MTMR can set a
// button's background, border and - via TouchFlex re-rendering - SF icon colour;
// it has no setting for title text colour or font size).
const THEMES = {
  "MTMR default": { color: null, bordered: true, iconColor: null },
  "Borderless": { color: null, bordered: false, iconColor: null },
  "Graphite": { color: "#2c2c2e", bordered: true, iconColor: "#e5e5ea" },
  "Ocean": { color: "#0b3d5c", bordered: true, iconColor: "#9be7ff" },
  "Sunset": { color: "#5c1f10", bordered: true, iconColor: "#ffd29d" },
  "Forest": { color: "#173d24", bordered: true, iconColor: "#b8f5c6" },
  "Rose": { color: "#4a1530", bordered: true, iconColor: "#ffb3d1" },
  "Neon": { color: "#0d0d0d", bordered: true, iconColor: "#39ff14" },
  "Mono light": { color: "#d1d1d6", bordered: true, iconColor: "#1c1c1e" },
  "Rainbow": { cycle: ["#b3261e", "#c25e00", "#a68a00", "#2e7d32", "#00695c", "#1565c0", "#4527a0", "#6a1b9a"], bordered: true, iconColor: "#ffffff" },
};
const FRIENDLY = { staticButton: "button", appleScriptTitledButton: "⌥ script", shellScriptTitledButton: "$ script",
  timeButton: "12:34", exitTouchbar: "✕", close: "✕", group: "▸ group", escape: "esc", delete: "del",
  brightnessDown: "☀−", brightnessUp: "☀+", volumeDown: "🔉", volumeUp: "🔊", mute: "🔇", play: "⏯", next: "⏭", previous: "⏮",
  illuminationUp: "⌨+", illuminationDown: "⌨−", volume: "🔊", brightness: "☀", swipe: "⇆ swipe" };
// raw MTMR item types whose background/border MTMR applies and keeps (mirrors schema.RAW_LOOK_TYPES)
const RAW_LOOK_TYPES = new Set(["staticButton", "escape", "delete", "brightnessDown", "brightnessUp", "volumeDown", "volumeUp",
  "mute", "play", "next", "previous", "illuminationUp", "illuminationDown", "sleep", "displaySleep", "exitTouchbar", "close",
  "timeButton", "battery", "network", "weather", "yandexWeather", "currency", "pomodoro", "music", "dnd", "darkMode", "nightShift",
  "inputsource", "appleScriptTitledButton", "shellScriptTitledButton"]);
const CUSTOM_BUTTON_TYPES = new Set(["staticButton", "appleScriptTitledButton", "shellScriptTitledButton", "escape", "delete",
  "brightnessDown", "brightnessUp", "volumeDown", "volumeUp", "mute", "play", "next", "previous", "illuminationUp",
  "illuminationDown", "sleep", "displaySleep", "exitTouchbar", "close"]);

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
  dnd: "☾", darkMode: "◐", nightShift: "☀︎", inputsource: "EN", network: "↑↓ 1 KB/s", sleep: "☕", displaySleep: "☕",
  delete: "del", dock: "▣ ▣ ▣ ▣ dock", weather: "☁ 12°", yandexWeather: "☁ 12°", currency: "€ 0.92", pomodoro: "🍅 25:00", upnext: "📅 Next" };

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
// One-shot animation state (style.css): just-selected = something was just selected.
function flash(cls, ms) {
  const b = document.body; b.classList.remove(cls); void b.offsetWidth; b.classList.add(cls);
  clearTimeout(flash[cls]); flash[cls] = setTimeout(() => b.classList.remove(cls), ms);
}
// "Profile settings" (which apps / websites, and the look) live in a dialog.
function openProfileSettings() { const d = $("dlg-profile"); if (!d.open) d.showModal(); }
const unbound = (p) => p && !p.fallback && !p.matchBundleIds.length && !p.matchUrlPatterns.length;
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
// A profile can hold several Touch Bar presets: `buttons` is preset 1,
// `morePresets` 2..n, `activePreset` the one on the bar. The editor edits one
// preset at a time; profile() returns a view whose `buttons` is that preset's,
// so the rest of the editor works unchanged. Compare profiles by id, not object.
const realProfile = () => S.store?.profiles.find((p) => p.id === S.sel);
function presetCount(p) { return 1 + (p?.morePresets?.length || 0); }
function editIndex(p) {
  p = p?.__real || p; if (!p) return 0;
  return Math.min(S.editPreset[p.id] ?? (p.activePreset || 0), presetCount(p) - 1);
}
function profile() {
  const p = realProfile(); if (!p) return p;
  const k = editIndex(p);
  if (!k) return p;
  const alt = p.morePresets[k - 1];
  return new Proxy(p, {
    get: (t, key) => (key === "buttons" ? alt.buttons : key === "__real" ? t : t[key]),
    set: (t, key, v) => { if (key === "buttons") alt.buttons = v; else t[key] = v; return true; },
  });
}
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
  // Keep the objects the UI is editing: only adopt the server's normalised copy
  // if it differs from what we sent AND nothing was edited while the request
  // was in flight. (Replacing them unconditionally left open drags/resizes
  // editing orphaned copies, so changes silently disappeared.)
  const sent = JSON.stringify(S.store);
  try {
    const r = await api("/api/profiles", { method: "PUT", body: JSON.parse(sent) });
    const back = JSON.stringify(r.store);
    if (back !== sent && JSON.stringify(S.store) === sent) { S.store = r.store; render(); }
    S.widths = r.widths; if (r.layout) S.layout = r.layout; S.problems = [];
    renderProblems();
  } catch (e) {
    S.problems = e.problems.length ? e.problems : [e.message];
    renderProblems();
  }
}
async function refresh() {
  const st = await api("/api/state");
  S.store = st.store; S.status = st.status; S.overrides = st.overrides; S.watch = st.watch;
  S.state = st.state; S.lastError = st.lastError; S.layout = st.layout || {};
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
  render(); renderPalette(); if (!$("pane-apps").hidden) renderApps();
}
async function pollSystem() {
  try {
    const sys = await api("/api/system");
    const sig = JSON.stringify([sys.battery, Object.values(sys.tabs || {}).map((t) => [t.active, t.at, t.tabs.length])]);
    TB.sys = sys;
    if (sig !== S.sysSig && !document.body.classList.contains("is-dragging") && !document.body.classList.contains("is-resizing")) {
      S.sysSig = sig; const p = profile(); if (p) renderStrip(p);
    }
  } catch { /* server gone */ }
}

// ---- header -----------------------------------------------------------------
function renderHeader() {
  const s = S.status || {}; const p = $("pills"); p.replaceChildren();
  const pill = (text, cls) => p.append(el("span", { class: `pill ${cls || ""}`, text }));
  pill(s.mtmrBuiltIn ? `MTMR ${s.mtmrVersion} built in` : `MTMR ${s.mtmrVersion || "not found"}`, s.mtmrSupported ? "ok" : "bad");
  if (!s.mtmrBuiltIn) pill(s.mtmrRunning ? "MTMR running" : "MTMR not running", s.mtmrRunning ? "ok" : "warn");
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
      `Update it yourself from the MTMR menu-bar icon → "Check for Updates…". "Update Touch Bar" is blocked until then, because older MTMR crashes on this file.`;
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
    const icon = p.matchBundleIds.find((b) => !b.startsWith("re:") && appName(b));
    // one line per profile: icon and name; what it is shown for is in the tooltip
    const glyph = icon ? el("img", { class: "app-ico", alt: "", draggable: "false", src: `/api/appicon?bundle=${encodeURIComponent(icon)}` })
      : el("span", { class: "app-ico glyph", "aria-hidden": "true", text: p.fallback ? "∗" : p.matchUrlPatterns.length ? "◍" : "○" });
    const li = el("li", { class: `${p.id === S.sel ? "active" : ""} ${p.enabled ? "" : "off"}`, title: profileSubtitle(p).replace(/🌐 /g, ""),
      onclick: () => { if (!TB.justDragged) { S.sel = p.id; S.btn = null; flash("just-selected", 600); render(); } } },
      el("div", { class: "pname" }, glyph, el("span", { class: "pn", text: p.name }),
        live ? el("span", { class: "live-dot", title: "On the Touch Bar now" }) : null));
    li.addEventListener("pointerdown", (e) => listDrag(e, ol, idx, (to) => {
      const [m] = S.store.profiles.splice(idx, 1); S.store.profiles.splice(to, 0, m); changed();
    }));
    ol.append(li);
  });
}
// vertical pointer reorder for the profile list
function listDrag(e, ol, from, onDrop) {
  if (e.button !== 0) return;
  const sy = e.clientY; let active = false; let to = from;
  const rows = [...ol.children];
  const move = (ev) => {
    if (!active && Math.abs(ev.clientY - sy) < 5) return;
    active = true; rows[from].classList.add("dragging"); document.body.classList.add("is-dragging");
    to = rows.length - 1;
    for (let i = 0; i < rows.length; i++) { const r = rows[i].getBoundingClientRect(); if (ev.clientY < r.top + r.height / 2) { to = i; break; } }
    rows.forEach((r, i) => r.classList.toggle("drop-target", i === to && to !== from));
  };
  const up = () => {
    window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up);
    document.body.classList.remove("is-dragging");
    rows.forEach((r) => r.classList.remove("drop-target", "dragging"));
    if (active) { TB.justDragged = true; setTimeout(() => (TB.justDragged = false), 50); const dest = to > from ? to - 1 : to; if (dest !== from) onDrop(dest); }
  };
  window.addEventListener("pointermove", move); window.addEventListener("pointerup", up);
}

// ---- all apps -----------------------------------------------------------------
function renderApps() {
  if (!S.store) return;
  const q = $("apps-search").value.trim().toLowerCase();
  const hide = $("apps-hide-menubar").checked;
  const owner = new Map();
  for (const p of S.store.profiles) for (const b of p.matchBundleIds) if (!owner.has(b)) owner.set(b, p);
  const fb = S.store.profiles.find((p) => p.fallback && p.enabled);
  const running = new Set((S.apps.running || []).map((a) => a.bundleId));
  const list = (S.apps.installed || []).filter((a) => (!hide || !a.menuBarOnly || owner.has(a.bundleId)) &&
    (!q || a.name.toLowerCase().includes(q) || a.bundleId.toLowerCase().includes(q)));
  const ol = $("apps-list"); ol.replaceChildren();
  for (const a of list) {
    const prof = owner.get(a.bundleId);
    const urlProf = S.store.profiles.filter((p) => p.enabled && p.matchUrlPatterns.length && S.palette?.browsers?.[a.bundleId]);
    ol.append(el("li", { class: prof ? "has-profile" : "" },
      el("img", { class: "app-ico big", alt: "", loading: "lazy", draggable: "false", src: `/api/appicon?bundle=${encodeURIComponent(a.bundleId)}` }),
      el("div", { class: "app-meta" },
        el("div", { class: "app-name" }, el("span", { text: a.name }), running.has(a.bundleId) ? el("span", { class: "badge live", text: "running" }) : null),
        el("div", { class: "psub", text: prof ? `profile: ${prof.name}${prof.enabled ? "" : " (disabled)"}` :
          `uses ${fb ? fb.name : "MTMR's own bar"}` + (urlProf.length ? ` · ${urlProf.length} URL profiles` : "") })),
      el("button", { class: `small ${prof ? "ghost" : ""}`, text: prof ? "Edit" : "Customize", onclick: () => customizeApp(a) })));
  }
  $("apps-count").textContent = `${list.length} of ${(S.apps.installed || []).length} apps on this Mac`;
}
async function customizeApp(a) {
  try {
    const r = await api("/api/apps/customize", { method: "POST", body: { bundleId: a.bundleId } });
    S.store = r.store; S.sel = r.profileId; S.btn = null; showSidebar("profiles"); render();
    toast(r.created ? `Created a profile for ${a.name} (starts as a copy of your normal bar). Press Update Touch Bar to use it.` : `Editing ${a.name}'s profile`);
  } catch (e) { toast(e.message, true); }
}
function showSidebar(which) {
  $("tab-profiles").setAttribute("aria-selected", String(which === "profiles"));
  $("tab-apps").setAttribute("aria-selected", String(which === "apps"));
  $("pane-profiles").hidden = which !== "profiles"; $("pane-apps").hidden = which !== "apps";
  if (which === "apps") renderApps();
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
  const ps = $("btn-profile-settings");
  ps.textContent = unbound(p) ? "Choose where it shows" : "Profile settings";
  ps.classList.toggle("needs", unbound(p));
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
  renderLook(p);
  renderPresetBar(p.__real || p);
  if (S.palProfile !== p.id) renderPalette();
  renderStrip(p);
  renderInspector(p);
}

// ---- Touch Bar presets (several bars per profile, switched by the 🍎 toggle) ----
function presetNames(p) { return [p.presetName || "Preset 1", ...(p.morePresets || []).map((m, i) => m.name || `Preset ${i + 2}`)]; }
function renderPresetBar(p) {
  const bar = $("preset-bar"); bar.replaceChildren();
  const names = presetNames(p), k = editIndex(p), live = p.activePreset || 0;
  bar.append(el("span", { class: "muted", text: "Presets:" }));
  names.forEach((n, i) => bar.append(el("button", { class: `ptab ${i === k ? "sel" : ""}`, type: "button", "aria-pressed": String(i === k),
    title: i === live ? "This preset is on the Touch Bar" : "Edit this preset",
    onclick: () => { S.editPreset[p.id] = i; S.btn = null; render(); } }, n, i === live && names.length > 1 ? el("span", { class: "badge live", text: "on bar" }) : null)));
  if (names.length < 8) bar.append(el("button", { class: "small ghost", type: "button", text: "+ Add preset",
    title: "Adds a copy of the preset you are viewing; the 🍎 toggle button switches between presets on the Touch Bar", onclick: () => addPreset(p) }));
  if (names.length > 1) {
    bar.append(el("input", { class: "pname-input", value: names[k], maxlength: "30", "aria-label": "Preset name",
      onchange: (e) => { const v = e.target.value.trim() || `Preset ${k + 1}`; if (k) p.morePresets[k - 1].name = v; else p.presetName = v; changed(); } }));
    if (k !== live) bar.append(el("button", { class: "small", type: "button", text: "Show on Touch Bar", onclick: () => showPreset(p, k) }));
    bar.append(el("button", { class: "small danger", type: "button", text: "Delete preset", onclick: () => deletePreset(p, k) }));
  }
  const tog = [p.buttons, ...(p.morePresets || []).map((m) => m.buttons)].some((bs) => bs.some((b) => b.widget === "presetToggle"));
  $("tbpreset-hint").textContent = names.length > 1
    ? (tog ? "Tap the 🍎 toggle on the Touch Bar to go to the next preset (after the last one it goes back to the first)."
      : "Add the “Preset toggle” widget (Widgets tab) to switch presets from the Touch Bar.")
    : "";
}
function toggleButton() {
  return { type: "widget", widget: "presetToggle", label: "", align: "left", scroll: "fixed", params: { showNumber: false } };
}
function addPreset(p) {
  const k = editIndex(p);
  const src = k ? p.morePresets[k - 1].buttons : p.buttons;
  p.morePresets = p.morePresets || [];
  const all = [p.buttons, ...p.morePresets.map((m) => m.buttons)];
  let added = false;
  if (!all.some((bs) => bs.some((b) => b.widget === "presetToggle"))) {
    // first extra preset: put a toggle in every preset (after Esc), so you can always switch back
    for (const bs of all) {
      const at = bs.findIndex((b) => !(b.widget === "escape" || b.item?.type === "escape"));
      const t = toggleButton(); t.id = uid("b", new Set(bs.map((x) => x.id)));
      bs.splice(at < 0 ? bs.length : at, 0, t);
    }
    added = true;
  }
  p.morePresets.push({ name: `Preset ${p.morePresets.length + 2}`, buttons: clone(src) });
  S.editPreset[p.id] = p.morePresets.length; S.btn = null; changed();
  toast(`Added ${p.morePresets.at(-1).name} (a copy of ${presetNames(p)[k]}).` + (added ? " A 🍎 toggle button was added to switch presets on the Touch Bar." : ""));
}
async function deletePreset(p, k) {
  const names = presetNames(p);
  if (!(await confirmDialog(`Delete ${names[k]}?`, "Its buttons are removed. Other presets are kept.", "Delete"))) return;
  if (k === 0) { const first = p.morePresets.shift(); p.buttons = first.buttons; p.presetName = first.name; }
  else p.morePresets.splice(k - 1, 1);
  const live = p.activePreset || 0;
  p.activePreset = live === k ? 0 : live > k ? live - 1 : live;
  S.editPreset[p.id] = Math.max(0, k - 1); S.btn = null; changed();
}
async function showPreset(p, k) {
  clearTimeout(S.saveTimer); await save();
  try {
    const r = await api("/api/presets/cycle", { method: "POST", body: { profile: p.id, to: k } });
    S.store = r.store; S.layout = r.layout || S.layout; render();
    toast(r.paused ? `${presetNames(p)[k]} will show after you press Update Touch Bar` : `${presetNames(p)[k]} is on the Touch Bar`);
  } catch (e) { toast(e.message, true); }
}

function bindRange(id, value, fmt) {
  const r = $(id), o = $(id + "-out");
  r.value = value ?? r.defaultValue; o.textContent = fmt(value);
  r.oninput = () => { o.textContent = fmt(Number(r.value)); };
}
function renderLook(p) {
  const pct = (v) => (v ? `${Math.round(v * 100)}%` : `${Math.round((S.store.settings.widthScale || 1) * 100)}% (inherited)`);
  const pt = (v) => (v ? `${v} pt` : S.store.settings.iconSize ? `${S.store.settings.iconSize} pt (inherited)` : "MTMR default");
  bindRange("p-iconsize", p.iconSize ?? S.store.settings.iconSize ?? 15, () => pt(Number($("p-iconsize").value)));
  $("p-iconsize-out").textContent = pt(p.iconSize);
  bindRange("p-widthscale", p.widthScale ?? S.store.settings.widthScale ?? 1, () => pct(Number($("p-widthscale").value)));
  $("p-widthscale-out").textContent = pct(p.widthScale);
  $("p-iconcolor").value = (p.iconColor || S.store.settings.iconColor || "#ffffff").slice(0, 7);
  const sel = $("p-theme"); if (!sel.options.length) for (const t of Object.keys(THEMES)) sel.append(el("option", { value: t, text: t }));
  const notes = [];
  if (p.source) notes.push(`Imported from ${p.source}.`);
  $("source-note").textContent = notes.join(" ");
  let fb = $("btn-make-fallback");
  if (!fb) { fb = el("button", { id: "btn-make-fallback", class: "small ghost" }); $("look-card").querySelector(".look-row").append(fb); }
  fb.textContent = p.fallback ? "This is the fallback" : "Make this the fallback";
  fb.disabled = p.fallback;
  fb.onclick = async () => {
    if ((p.matchBundleIds.length || p.matchUrlPatterns.length) &&
        !(await confirmDialog("Use as fallback?", "A fallback shows for every app that has no profile, so this profile's app and URL bindings will be removed.", "Make fallback"))) return;
    for (const q of S.store.profiles) if (q.id !== p.id && q.fallback) q.fallback = false;
    p.fallback = true; p.enabled = true; p.matchBundleIds = []; p.matchUrlPatterns = []; changed();
  };
}
function applyTheme(p, name) {
  const t = THEMES[name]; if (!t) return;
  let i = 0;
  for (const b of p.buttons) {
    const color = t.cycle ? t.cycle[i++ % t.cycle.length] : t.color;
    if (b.type === "button" || b.type === "scriptTitle") { b.color = color; b.bordered = t.bordered; }
    else if (b.type === "mtmr" && CUSTOM_BUTTON_TYPES.has(b.item.type)) {
      b.item = { ...b.item, bordered: t.bordered }; if (color) b.item.background = color; else delete b.item.background;
    }
  }
  p.iconColor = t.iconColor; changed(); toast(`Theme "${name}" applied to ${p.name}`);
}

// ---- icon picker --------------------------------------------------------------
function openIcons(cb) {
  S.iconCb = cb; $("icon-search").value = ""; renderIcons(); $("dlg-icons").showModal(); $("icon-search").focus();
}
function renderIcons() {
  const tabs = $("icon-tabs"); tabs.replaceChildren();
  for (const t of ["SF Symbols", "Preset icons", "Emoji"]) tabs.append(el("button", { role: "tab", "aria-selected": String(S.iconTab === t), text: t,
    onclick: () => { S.iconTab = t; renderIcons(); } }));
  const q = $("icon-search").value.trim().toLowerCase();
  const grid = $("icon-grid"); grid.replaceChildren();
  const pick = async (icon) => { $("dlg-icons").close(); S.iconCb?.(icon); };
  if (S.iconTab === "SF Symbols") {
    for (const n of S.icons.sf.filter((n) => !q || n.includes(q)).slice(0, 400))
      grid.append(el("button", { class: "icon-cell", title: n, onclick: () => pick({ kind: "sf", value: n }) },
        el("img", { alt: "", src: `icons/sf/${n}.png` }), el("span", { text: n })));
    if (q && !S.icons.sf.some((n) => n === q)) grid.append(el("button", { class: "icon-cell", title: "Use this SF Symbol name",
      onclick: () => pick({ kind: "sf", value: q }) }, el("span", { text: "Use" }), el("span", { text: q })));
  } else if (S.iconTab === "Preset icons") {
    for (const e of S.icons.preset.filter((e) => !q || e.name.toLowerCase().includes(q) || e.presets.join(" ").toLowerCase().includes(q)).slice(0, 400))
      grid.append(el("button", { class: "icon-cell", title: `${e.name} — from ${e.presets.join(", ")}`, onclick: async () => {
        const blob = await (await fetch(`icons/${e.file}`)).blob();
        const r = new FileReader(); r.onload = () => pick({ kind: "png", value: String(r.result).split(",")[1] }); r.readAsDataURL(blob);
      } }, el("img", { alt: "", src: `icons/${e.file}` }), el("span", { text: e.name })));
  } else {
    const EMOJI = "▶️ ⏸ ⏯ ⏭ ⏮ 🔇 🔊 🎵 🎧 🎬 📺 🎮 🌐 🔍 ⭐️ ❤️ 🔥 ⚡️ ☀️ 🌙 ☁️ 🌧 ❄️ 🍅 ☕️ 🍺 🚀 🛠 🔧 🔒 🔑 📁 📄 📝 ✂️ 📋 📌 📎 🗑 💾 📷 🖨 💻 🖥 📱 ⌨️ 🖱 🔋 🔌 📡 📶 🕒 📅 ⏰ ✅ ❌ ⚠️ ❓ 💬 ✉️ 📞 👤 👥 🏠 🛒 💰 🎁 🐞 🧪 🧠 🎨 🌈".split(" ");
    for (const e of EMOJI) grid.append(el("button", { class: "icon-cell", onclick: () => pick({ kind: "emoji", value: e }) }, el("span", { style: "font-size:22px", text: e })));
  }
  if (!grid.children.length) grid.append(el("p", { class: "muted", text: "No icons match." }));
}

// ---- preset library ---------------------------------------------------------
// The community presets broken into single buttons and widgets (added one at a
// time to the profile you are editing), plus TouchFlex's own app presets.
async function openPresets() {
  $("dlg-presets").showModal();
  if (!S.elements) {
    $("preset-grid").replaceChildren(el("p", { class: "muted", text: "Loading the preset library…" }));
    try {
      const e = await api("/api/preset-elements");
      S.builtin = e.builtin || []; S.elements = e.elements; S.elementSource = e.source; S.presetCount = e.presetCount;
    } catch (err) { toast(err.message, true); return; }
  }
  S.presetShown = 120; renderPresets();
}
const EL_TEXT = { escape: "esc", delete: "del", exitTouchbar: "✕", close: "✕", timeButton: "12:34", battery: "🔋", cpu: "CPU",
  dock: "▣▣▣", volume: "🔊━━", brightness: "☀━━", weather: "☁ 12°", yandexWeather: "☁ 12°", currency: "$→€", music: "♪",
  group: "▸ group", network: "↑↓", pomodoro: "🍅", inputsource: "EN", dnd: "☾", darkMode: "◐", nightShift: "☀︎", sleep: "☕",
  displaySleep: "☕", mute: "🔇", play: "⏯", next: "⏭", previous: "⏮", volumeUp: "🔊+", volumeDown: "🔉", brightnessUp: "☀+",
  brightnessDown: "☀−", illuminationUp: "⌨+", illuminationDown: "⌨−", upnext: "📅", appleScriptTitledButton: "⌥ live",
  shellScriptTitledButton: "$ live", swipe: "⇆" };
function renderPresets() {
  const q = $("preset-search").value.trim().toLowerCase();
  const els = S.elements || [];
  const count = (k) => els.filter((e) => e.kind === k).length;
  const tabs = $("preset-tabs");
  tabs.replaceChildren(...[["Buttons", count("button")], ["Widgets", count("widget")], ["TouchFlex presets", (S.builtin || []).length]].map(([t, n]) =>
    el("button", { role: "tab", "aria-selected": String(S.presetTab === t), text: `${t} (${n})`,
      onclick: () => { S.presetTab = t; S.presetShown = 120; renderPresets(); } })));
  const grid = $("preset-grid"); grid.replaceChildren(); grid.classList.toggle("el-grid", S.presetTab !== "TouchFlex presets");
  const p = profile();
  if (S.presetTab === "TouchFlex presets") {
    $("preset-hint").textContent = "Complete Touch Bars made for one app. Adding one creates (or replaces) that app's profile.";
    const bl = (S.builtin || []).filter((b) => !q || (b.name + " " + b.description).toLowerCase().includes(q));
    for (const b of bl) {
      grid.append(el("div", { class: "preset builtin" },
        el("h4", { text: b.name }), el("div", { class: "meta", text: b.description }),
        el("div", { class: "flags" }, ...b.binds.map((x) => el("span", { class: "flag", text: appName(x) || x }))),
        el("div", { class: "row" }, el("button", { class: "small primary", text: "Add / replace for this app", onclick: () => installBuiltin(b) }))));
    }
    if (!bl.length) grid.append(el("p", { class: "muted", text: "No presets match." }));
    return;
  }
  const kind = S.presetTab === "Buttons" ? "button" : "widget";
  const list = els.filter((e) => e.kind === kind && (!q || [e.name, e.type, e.title, FRIENDLY[e.type] || "", ...e.presets].join(" ").toLowerCase().includes(q)));
  $("preset-hint").textContent = `${list.length} ${kind}s taken apart from ${S.presetCount || "the"} community presets (${S.elementSource || "MTMR-presets"}, public domain). ` +
    (p ? `Add puts one on “${p.name}”; then set its position and Fixed/Scrollable in the editor.` : "Select a profile first.") +
    " Items that run shell commands or AppleScript are marked; review them before applying.";
  for (const e of list.slice(0, S.presetShown)) {
    let face;
    if (e.thumb === "img") face = el("img", { alt: "", loading: "lazy", draggable: "false", src: `/api/preset-elements/image?id=${encodeURIComponent(e.id)}` });
    else if (e.thumb?.startsWith("sf:")) face = el("img", { alt: "", loading: "lazy", draggable: "false", src: `/api/render/sf?${new URLSearchParams({ name: e.thumb.slice(3), size: "15", color: "#ffffff" })}` });
    const label = e.title || (face ? "" : EL_TEXT[e.type] || e.name);
    const f = e.flags || {};
    const flags = [];
    if (f.shell) flags.push(el("span", { class: "flag risk", text: "shell" }));
    if (f.appleScript) flags.push(el("span", { class: "flag", text: "AppleScript" }));
    if (f.openUrl) flags.push(el("span", { class: "flag", text: "opens URL" }));
    if (f.network?.length) flags.push(el("span", { class: "flag net", text: "network" }));
    if (e.live) flags.push(el("span", { class: "flag", text: "live" }));
    grid.append(el("div", { class: "el-card" },
      el("span", { class: "el-face" }, face, label ? el("span", { text: label }) : null),
      el("div", { class: "el-meta" }, el("b", { text: e.name, title: e.name }),
        el("small", { text: `${FRIENDLY[e.type] || e.type}${e.count ? ` · ${e.count} items` : ""} · ${e.presets.slice(0, 2).join(", ")}${e.presets.length > 2 ? ` +${e.presets.length - 2}` : ""}`, title: e.presets.join(", ") }),
        flags.length ? el("div", { class: "flags" }, ...flags) : null),
      el("button", { class: "small", text: "Add", disabled: !p, onclick: () => addElement(e) })));
  }
  if (list.length > S.presetShown) grid.append(el("div", { class: "full-row row" },
    el("button", { class: "small ghost", text: `Show ${Math.min(240, list.length - S.presetShown)} more of ${list.length - S.presetShown}`,
      onclick: () => { S.presetShown += 240; renderPresets(); } })));
  if (!list.length) grid.append(el("p", { class: "muted full-row", text: `No ${kind}s match.` }));
}
async function addElement(e) {
  const p = profile(); if (!p) return;
  if (e.flags?.shell && !(await confirmDialog(`Add “${e.name}”?`, "This element runs shell commands written by a third party (when tapped or on a timer). " +
      "Review it (select it → MTMR item JSON) before you press Update Touch Bar.", "Add"))) return;
  try {
    const r = await api(`/api/preset-elements/item?id=${encodeURIComponent(e.id)}`);
    addButton(p, r.button);
    toast(`Added “${e.name}” to ${p.name}`);
  } catch (err) { toast(err.message, true); }
}
// ---- AI builder (Groq) ---------------------------------------------------------
// The server holds the key (never sent back here) and validates everything the
// model returns; buttons that run code show it and ask before they are added.
const AI_IDEAS = ["A live unread count and the 6 most useful actions", "Formatting buttons: headings, lists, code, quote",
  "A button that types my email signature", "Window tiling: left half, right half, full screen", "A pomodoro timer and Do Not Disturb"];
async function openAI() {
  const d = $("dlg-ai"); if (!d.open) d.showModal();
  const p = realProfile();
  $("ai-target").textContent = p ? `Add to “${p.name}” (unchecked: let the AI create a new profile)` : "Create a new profile";
  $("ai-use-profile").checked = !!p; $("ai-use-profile").disabled = !p;
  $("ai-ideas").replaceChildren(...AI_IDEAS.map((t) => el("button", { class: "small ghost", text: t,
    onclick: () => { $("ai-prompt").value = p && !p.fallback ? `${t} for ${p.name}` : t; $("ai-prompt").focus(); } })));
  await renderAIKey();
}
async function renderAIKey() {
  const box = $("ai-key-box");
  let st;
  try { st = await api("/api/ai/status"); } catch (e) { box.replaceChildren(el("span", { class: "pill bad", text: e.message })); return; }
  S.ai = st;
  const keyIn = el("input", { type: "password", placeholder: "gsk_… (Groq API key)", autocomplete: "off", "aria-label": "Groq API key" });
  const saveKey = async (key) => {
    try { await api("/api/ai/key", { method: "POST", body: { key } }); toast(key ? "Key saved" : "Key removed"); await renderAIKey(); }
    catch (e) { toast(e.message, true); }
  };
  if (st.hasKey) {
    const where = { env: "from the GROQ_API_KEY environment variable", dotenv: "from ~/.touchflex/.env", app: "saved in TouchFlex" }[st.source];
    box.replaceChildren(el("span", { class: "pill ok", text: `Groq key ${st.hint}` }), el("span", { class: "muted", text: where }),
      st.source === "app" ? el("button", { class: "small ghost danger", text: "Remove key", onclick: () => saveKey(null) }) : null,
      st.source === "app" ? el("button", { class: "small ghost", text: "Replace", onclick: () => {
        box.replaceChildren(keyIn, el("button", { class: "small", text: "Save", onclick: () => saveKey(keyIn.value) })); keyIn.focus(); } }) : null);
    loadAIModels();
  } else {
    box.replaceChildren(el("span", { class: "pill warn", text: "No Groq API key" }), keyIn,
      el("button", { class: "small primary", text: "Save key", onclick: () => saveKey(keyIn.value) }),
      el("p", { class: "hint", style: "flex-basis:100%;margin:0", text: "Get a free key at console.groq.com → API Keys. It is stored in ~/.touchflex/secrets.json (only you can read it) " +
        "and sent only to api.groq.com. Or set GROQ_API_KEY (launchctl setenv GROQ_API_KEY …, or a GROQ_API_KEY=… line in ~/.touchflex/.env)." }));
    keyIn.addEventListener("keydown", (e) => { if (e.key === "Enter") saveKey(keyIn.value); });
    $("ai-model").replaceChildren(); $("ai-model-note").textContent = "";
  }
  $("ai-go").disabled = !st.hasKey;
}
async function loadAIModels() {
  const sel = $("ai-model");
  if (sel.options.length) return;
  try {
    const r = await api("/api/ai/models");
    sel.replaceChildren(...r.models.map((m) => el("option", { value: m, text: m, selected: m === r.model })));
    $("ai-model-note").textContent = "via Groq";
  } catch (e) { $("ai-model-note").textContent = e.message; }
  sel.onchange = () => api("/api/ai/model", { method: "POST", body: { model: sel.value } }).catch((e) => toast(e.message, true));
}
async function runAI() {
  const prompt = $("ai-prompt").value.trim(); if (!prompt) { $("ai-prompt").focus(); return; }
  const useProfile = $("ai-use-profile").checked && realProfile();
  const out = $("ai-out");
  out.replaceChildren(el("div", { class: "ai-busy", text: "Designing your Touch Bar…" }));
  $("ai-go").disabled = true;
  try {
    const r = await api("/api/ai/generate", { method: "POST", body: { prompt, profile: useProfile ? realProfile().id : null, model: $("ai-model").value || null } });
    renderAIResult(r, !!useProfile);
  } catch (e) {
    out.replaceChildren(el("p", { class: "ai-drop", text: e.message }));
  } finally { $("ai-go").disabled = !S.ai?.hasKey; }
}
function renderAIResult(r, intoProfile) {
  const out = $("ai-out");
  const p = intoProfile ? profile() : null;
  const preview = p || { id: "ai-preview", name: r.profile?.name || "AI", matchBundleIds: r.profile?.matchBundleIds || [], matchUrlPatterns: r.profile?.matchUrlPatterns || [], buttons: [] };
  const added = new Set();
  const addOne = async (it, i, ask = true) => {
    const tgt = profile(); if (!tgt) return false;
    if (ask && it.code.length && !(await confirmDialog("Add a button that runs code?",
      `It runs ${it.code.map((c) => c.lang).join(" and ")} written by the AI. Read it (Show code) before adding.`, "Add"))) return false;
    addButton(tgt, it.button); added.add(i); return true;
  };
  const rows = r.buttons.map((it, i) => {
    const btn = el("button", { class: "small", text: "Add", disabled: !p, title: p ? "" : "Create the profile first",
      onclick: async () => { if (await addOne(it, i)) { btn.textContent = "Added"; btn.disabled = true; toast("Added. Press Update Touch Bar to use it."); } } });
    return el("div", { class: "ai-item" }, miniPreview(it.button, preview),
      el("div", { class: "el-meta" }, el("b", { text: describe(it.button) }),
        it.code.length ? el("div", { class: "flags" }, el("span", { class: "flag code", text: `runs ${it.code.map((c) => c.lang).join(" + ")}` })) : null),
      btn,
      it.code.length ? el("details", {}, el("summary", { text: "Show code" }), ...it.code.map((c) => el("pre", { text: c.source }))) : null);
  });
  const anyCode = r.buttons.some((it) => it.code.length);
  const addAll = el("button", { class: "small primary", text: `Add all ${r.buttons.length}`, disabled: !p || !r.buttons.length, onclick: async () => {
    if (anyCode && !(await confirmDialog("Add all, including code?", "Some of these run shell / AppleScript written by the AI. Check them (Show code) first.", "Add all"))) return;
    r.buttons.forEach((it, i) => { if (!added.has(i)) addOne(it, i, false); }); addAll.disabled = true; toast("Added. Press Update Touch Bar to use them."); } });
  const create = r.profile && !p ? el("button", { class: "small primary", text: `Create profile “${r.profile.name}”`, onclick: async () => {
    if (anyCode && !(await confirmDialog("Create with code?", "Some of these buttons run shell / AppleScript written by the AI. Check them (Show code) first.", "Create"))) return;
    const ids = new Set(S.store.profiles.map((q) => q.id));
    const slug = r.profile.name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 40) || "ai";
    const id = uid(`${slug}-`, ids);
    const hasEsc = r.buttons.some((it) => it.button.widget === "escape");
    const buttons = [...(hasEsc ? [] : [{ type: "widget", widget: "escape", label: "", align: "left", width: 64 }]), ...r.buttons.map((it) => clone(it.button))]
      .map((b, i) => ({ ...b, id: `b${i + 1}` }));
    const fb = S.store.profiles.findIndex((q) => q.fallback);
    S.store.profiles.splice(fb < 0 ? S.store.profiles.length : fb, 0, { id, name: r.profile.name, enabled: true, fallback: false,
      matchBundleIds: r.profile.matchBundleIds, matchUrlPatterns: r.profile.matchUrlPatterns, buttons });
    S.sel = id; S.btn = null; changed(); $("dlg-ai").close(); toast(`Created “${r.profile.name}”. Press Update Touch Bar to use it.`);
  } }) : null;
  out.replaceChildren(...[
    el("div", { class: "ai-sum" }, el("b", { text: r.summary || "Here is what the AI built" }), el("span", { class: "pill", text: r.model }), addAll, create),
    r.profile && !p ? el("p", { class: "hint", text: `For ${[...r.profile.matchBundleIds, ...r.profile.matchUrlPatterns].join(", ")}` }) : null,
    ...r.notes.map((n) => el("p", { class: "hint", text: `ℹ︎ ${n}` })),
    ...rows,
    ...r.dropped.map((d) => el("p", { class: "ai-drop", text: `Left out ${d.label ? `“${d.label}”` : `item ${d.index + 1}`}: ${d.problems.join("; ")}` })),
    r.buttons.length ? null : el("p", { class: "muted", text: "Nothing usable came back. Try rephrasing." })].filter(Boolean));
}
async function installBuiltin(b) {
  try {
    const r = await api("/api/presets/builtin", { method: "POST", body: { id: b.id } });
    S.store = r.store; S.sel = r.profileId; S.btn = null; $("dlg-presets").close(); render(); renderPalette();
    showWarnings(r.notes, `${b.name} added. Press Update Touch Bar to put it on the Touch Bar.`);
  } catch (e) { toast(e.message, true); }
}
function showWarnings(warnings, okText) {
  toast(okText);
  let ul = document.querySelector("#editor .warnlist");
  ul?.remove();
  if (warnings?.length) {
    ul = el("ul", { class: "warnlist" }, ...warnings.slice(0, 15).map((w) => el("li", { text: w })));
    $("profile-editor").prepend(ul);
  }
}

// ---- global settings ----------------------------------------------------------
function openSettings() {
  const st = S.store.settings;
  const save2 = () => { changed(); renderSettings(); };
  const renderSettings = () => {
    bindRange("g-iconsize", st.iconSize ?? 15, () => `${$("g-iconsize").value} pt`);
    $("g-iconsize-out").textContent = st.iconSize ? `${st.iconSize} pt` : "MTMR default";
    bindRange("g-widthscale", st.widthScale ?? 1, () => `${Math.round($("g-widthscale").value * 100)}%`);
    $("g-widthscale-out").textContent = `${Math.round((st.widthScale ?? 1) * 100)}%`;
    $("g-iconcolor").value = (st.iconColor || "#ffffff").slice(0, 7);
  };
  $("g-iconsize").onchange = () => { st.iconSize = Number($("g-iconsize").value); save2(); };
  $("g-widthscale").onchange = () => { st.widthScale = Number($("g-widthscale").value); save2(); };
  $("g-iconcolor").onchange = () => { st.iconColor = $("g-iconcolor").value; save2(); };
  $("g-iconsize-clear").onclick = () => { st.iconSize = null; save2(); };
  $("g-widthscale-clear").onclick = () => { st.widthScale = null; save2(); };
  $("g-iconcolor-clear").onclick = () => { st.iconColor = null; save2(); };
  renderSettings(); $("dlg-settings").showModal();
}

// effective value: button -> profile -> global settings
function eff(b, p, key) {
  for (const src of [b, p, S.store?.settings]) { const v = src?.[key]; if (v !== null && v !== undefined && v !== "") return v; }
  return null;
}
function renderStrip(p) {
  const strip = $("strip");
  renderBar(strip, p, {
    selected: S.btn,
    onSelect: (i) => { S.btn = i; flash("just-selected", 600); render(); },
    onMeasure: (w, scrolls) => {
      const over = S.layout?.[p.id]?.overflow ? " · fixed items don't fit, so the middle ones scroll" : "";
      $("strip-meta").textContent = `${p.buttons.length} items · ${w} / ${TB.W} pt` + (scrolls ? " · middle area scrolls on the Touch Bar" : "") + over;
    },
  });
  strip.querySelectorAll(":scope > .tbz > .tbi").forEach((node) => {
    const i = Number(node.dataset.index); const b = p.buttons[i];
    const cur = () => { const pp = profile(); return [pp, pp.buttons[i]]; }; // never act on stale objects
    node.setAttribute("aria-label", describe(b)); node.title = node.title || describe(b);
    node.addEventListener("pointerdown", (e) => {
      if (e.target.classList.contains("rs")) return;
      Drag.start(e, { source: "strip", strip, onDrop: (target) => {
        const [pp, btn] = cur();
        S.btn = placeButton(pp, btn, i, target); changed();
      } });
    });
    node.querySelector(".rs").addEventListener("pointerdown", (e) => {
      const startWidth = currentWidth(b, p) ?? Math.round(node.getBoundingClientRect().width / TB.scale / (b.type === "widget" && b.widget.startsWith("tab") ? Math.max(1, node.children.length - 1) : 1));
      Drag.resize(e, { startWidth,
        onLive: (w) => { const [pp, bb] = cur(); setWidth(bb, w); renderBar(strip, pp, { selected: S.btn, onSelect: () => {} }); syncWidthControls(w); },
        onDone: (w) => { const [, bb] = cur(); setWidth(bb, w); S.btn = i; changed(); },
        onReset: () => { const [, bb] = cur(); setWidth(bb, null); changed(); } });
    });
    node.addEventListener("keydown", (e) => {
      if (e.target !== node) return;
      if (e.key === "Enter" || e.key === " ") { S.btn = i; render(); e.preventDefault(); }
      else if ((e.key === "Delete" || e.key === "Backspace")) { cur()[0].buttons.splice(i, 1); S.btn = null; changed(); }
      else if (e.altKey && (e.key === "ArrowLeft" || e.key === "ArrowRight")) { S.btn = i; move(cur()[0], e.key === "ArrowLeft" ? -1 : 1); e.preventDefault(); }
    });
  });
  if (S.btn !== null && S.btn !== undefined) strip.querySelector(`.tbi[data-index="${S.btn}"]`)?.focus({ preventScroll: true });
}
function setWidth(b, w) {
  if (b.type === "mtmr") { const n = { ...b.item }; if (w) n.width = w; else delete n.width; b.item = n; }
  else b.width = w || null;
}
function syncWidthControls(w) {
  const r = $("insp-width"); const o = $("insp-width-out");
  if (r) r.value = w; if (o) o.textContent = `${w} pt`;
}
function addButton(p, b, index = p.buttons.length) {
  b = clone(b); b.id = uid("b", new Set(p.buttons.map((x) => x.id)));
  b.label ??= ""; b.align ??= "center"; b.scroll ??= defaultScroll(b);
  p.buttons.splice(index, 0, b); S.btn = index; changed();
}
function describe(b) {
  if (b.type === "mtmr") return `${b.label || b.item.type} — MTMR ${b.item.type}`;
  const a = b.action || {};
  const what = { keyCombo: a.combo, media: `media: ${a.key}`, shell: "shell", appleScript: "AppleScript", openUrl: a.url,
    typeText: `types “${a.text}”`, none: "no action" }[a.kind];
  if (b.type === "widget") return `widget: ${b.widget}`;
  if (b.type === "volume" || b.type === "brightness") return `${b.type} slider`;
  if (b.type === "scriptTitle") return `live title (${b.lang === "shell" ? "shell" : "AppleScript"}, every ${b.refreshInterval} s)${a.kind && a.kind !== "none" ? ` — tap: ${what}` : ""}`;
  return `${b.label || b.icon?.value || "button"} — ${what || b.type}`;
}

// ---- palette ----------------------------------------------------------------
function appPaletteFor(p) {
  if (!S.palette?.apps || !p) return null;
  for (const [name, a] of Object.entries(S.palette.apps)) if (a.bundleIds.some((b) => p.matchBundleIds.includes(b))) return name;
  if (p.matchUrlPatterns.some((u) => u.includes("netflix"))) return "Netflix (web)";
  if (p.matchUrlPatterns.some((u) => u.includes("youtube"))) return "YouTube (web)";
  return null;
}
function renderPalette() {
  const p = profile() || { buttons: [], matchBundleIds: [], matchUrlPatterns: [], fallback: false };
  const sel = $("palette-app");
  if (S.palette?.apps && sel.options.length !== Object.keys(S.palette.apps).length + 1) {
    sel.replaceChildren(el("option", { value: "", text: "All apps (general)" }),
      ...Object.keys(S.palette.apps).map((n) => el("option", { value: n, text: n })));
    sel.onchange = () => { S.palApp = sel.value; S.palAppManual = true; S.palTab = sel.value ? "__app" : "Navigation"; renderPalette(); };
  }
  // follow the profile being edited unless the user picked an app by hand
  if (!S.palAppManual || S.palProfile !== p.id) {
    S.palProfile = p.id; S.palAppManual = false;
    const auto = appPaletteFor(p);
    if (auto !== (S.palApp || null)) { S.palApp = auto || ""; S.palTab = auto ? "__app" : (S.palTab === "__app" ? "Navigation" : S.palTab); }
  }
  sel.value = S.palApp || "";
  $("palette-app-hint").textContent = S.palApp ? "verified shortcuts for this app" : "";
  const cats = { ...(S.palette?.categories || PALETTE) };
  cats.Widgets = PALETTE.Widgets || [];
  const tabs = $("palette-tabs"); tabs.replaceChildren();
  const names = (S.palApp ? ["__app"] : []).concat(Object.keys(cats));
  if (!names.includes(S.palTab)) S.palTab = names[0];
  for (const name of names) {
    tabs.append(el("button", { role: "tab", "aria-selected": String(S.palTab === name), text: name === "__app" ? S.palApp : name,
      class: name === "__app" ? "app-tab" : "", onclick: () => { S.palTab = name; renderPalette(); } }));
  }
  const q = S.palQuery.trim().toLowerCase();
  tabs.hidden = !!q;
  let items;
  if (q) {
    // search every category and every app palette
    const all = [], seen = new Set();
    const pool = [...Object.entries(cats).map(([c, list]) => [c, list]),
      ...Object.entries(S.palette?.apps || {}).map(([n, a]) => [n, a.items])];
    for (const [cat, list] of pool) for (const [label, item] of list) {
      const detail = palDetail(item);
      const key = label + "|" + JSON.stringify(item);
      if (seen.has(key) || !`${label} ${detail}`.toLowerCase().includes(q)) continue;
      seen.add(key); all.push([label, item, cat]);
    }
    items = all;
  } else items = S.palTab === "__app" ? S.palette.apps[S.palApp].items : cats[S.palTab];
  const pal = $("palette"); pal.replaceChildren();
  const saved = TB.scale; TB.scale = 1;
  for (const [label, item, cat] of items) {
    const spec = itemSpec({ ...clone(item), label: item.label ?? "" }, p);
    const face = itemNode(spec, false); face.querySelector(".rs")?.remove(); face.removeAttribute("tabindex");
    const detail = palDetail(item);
    const node = el("div", { class: "pal tile", tabindex: "0", role: "button",
      title: `${label}${detail ? ` (${detail})` : ""}${cat ? ` · ${cat}` : ""}\nDrag onto the Touch Bar, or click to add it at the end`,
      onclick: () => { if (!TB.justDragged && profile()) addButton(profile(), item); },
      onkeydown: (e) => { if (e.key === "Enter") profile() && addButton(profile(), item); } },
      el("span", { class: "pal-face" }, face), el("span", { class: "pal-name", text: label }));
    node.addEventListener("pointerdown", (e) => {
      if (!profile()) return;
      Drag.start(e, { source: "palette", strip: $("strip"), onDrop: (target) => {
        const pr = profile(); const b = clone(item); b.id = uid("b", new Set(pr.buttons.map((x) => x.id))); b.label ??= "";
        S.btn = placeButton(pr, b, -1, target); changed();
      } });
    });
    pal.append(node);
  }
  if (!items.length) pal.append(el("p", { class: "muted", text: q ? "Nothing matches. The Preset library has ~1000 more buttons and widgets." : "Nothing here." }));
  TB.scale = saved;
}
function palDetail(item) {
  if (item.action?.kind === "typeText") return `types ${item.action.text}`;
  return item.action?.combo || item.action?.key || (item.widget === "player" ? `${item.params.source} · ${item.params.control}` :
    item.widget ? `${item.widget}${item.params?.source ? " · " + item.params.source : ""}` : item.action?.kind || item.type);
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
// One-click actions (system shortcuts / stock commands; nothing needs extra permissions)
const QUICK_ACTIONS = [
  ["Lock screen", { kind: "keyCombo", combo: "ctrl+cmd+q" }],
  ["Screen saver", { kind: "shell", command: "open -b com.apple.ScreenSaver.Engine" }],
  ["Sleep", { kind: "shell", command: "pmset sleepnow" }],
  ["Sleep display", { kind: "shell", command: "pmset displaysleepnow" }],
];
// MTMR runs actions only on items built on its button class (mirrors schema.supports_long_press)
const NO_ACTION_RAW = new Set(["volume", "brightness", "dock", "upnext", "group", "swipe", "codexToday", "codexQuota"]);
const NO_ACTION_WIDGETS = new Set(["dock", "upnext", "textSuggest", "timeline", "photoSlider"]);
const OWN_LONG_PRESS = { music: "next track", pomodoro: "start/stop the break" };
function longPressControls(b, upd) {
  const t = b.type === "widget" ? b.widget : b.item?.type;
  if (b.type === "widget" ? NO_ACTION_WIDGETS.has(t) : NO_ACTION_RAW.has(t))
    return t === "textSuggest" ? [] : [el("h4", { class: "full", text: "On long press" }),
      el("p", { class: "hint full", text: `MTMR can't run actions on a ${t} (it isn't a button), so it has no long press.` })];
  const own = OWN_LONG_PRESS[t];
  return [el("h4", { class: "full", text: "On long press" }),
    ...(own ? [el("p", { class: "hint full", text: `This widget already uses long press for ${own}; an action here runs as well.` })] : []),
    ...actionEditor(b.longAction || { kind: "none" }, (a) => upd({ longAction: a }))];
}
function actionEditor(a, set) {
  const kinds = [["none", "No action"], ["keyCombo", "Key combo"], ["media", "Media / HID key"], ["shell", "Shell command"],
    ["appleScript", "AppleScript"], ["openUrl", "Open URL"], ["typeText", "Type text (emoji, snippet)"]];
  const quick = el("div", { class: "row quick-acts" }, el("span", { class: "hint", text: "Quick:" }),
    ...QUICK_ACTIONS.map(([label, act]) => el("button", { class: "small ghost", type: "button", text: label,
      "aria-pressed": String(JSON.stringify(a) === JSON.stringify(act)), onclick: () => set(clone(act)) })));
  const out = [...field("Action", select(a.kind, kinds, (k) => set(k === "none" ? { kind: "none" } :
    k === "keyCombo" ? { kind: k, combo: "cmd+c" } : k === "media" ? { kind: k, key: "play" } :
    k === "shell" ? { kind: k, command: "" } : k === "appleScript" ? { kind: k, script: "" } :
    k === "typeText" ? { kind: k, text: "🙂" } : { kind: k, url: "https://" }))),
    ...field("", quick)];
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
  } else if (a.kind === "typeText") {
    out.push(...field("Text", input(a.text, (v) => set({ kind: "typeText", text: v }), { maxlength: "200", placeholder: "🙂 or any text" })),
      el("div", { class: "full" }, accessBox("Typed into the app in front by TouchFlex (emoji and any characters work).")));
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

function miniPreview(b, p) {
  const saved = TB.scale; TB.scale = 1;
  const n = itemNode(itemSpec(b, p), false); n.querySelector(".rs")?.remove(); n.removeAttribute("tabindex");
  TB.scale = saved;
  return el("span", { class: "mini-bar" }, n);
}
// Live controls: preview updates while dragging a slider / picking a colour,
// the profile is saved when the control is released.
function livePreview() { const p = profile(); if (p) renderBar($("strip"), p, { selected: S.btn, onSelect: () => {} }); }
function liveColor(value, apply, label) {
  return el("input", { type: "color", value: (value || "#ffffff").slice(0, 7), "aria-label": label,
    oninput: (e) => { apply(e.target.value); livePreview(); }, onchange: (e) => { apply(e.target.value); changed(); } });
}
function widthControl(b, p) {
  const cur = currentWidth(b, p);
  const node = $("strip").querySelector(`.tbi[data-index="${S.btn}"]`);
  const measured = node ? Math.round(node.getBoundingClientRect().width / TB.scale) : 60;
  const tabSlots = b.type === "widget" && (b.widget === "tabIcons" || b.widget === "tabPreviews" || b.widget === "textSuggest");
  const autoW = tabSlots ? ({ tabIcons: 40, tabPreviews: 110, textSuggest: 120 })[b.widget] : measured;
  const out = el("output", { id: "insp-width-out", text: cur ? `${cur} pt` : `auto (~${autoW} pt)` });
  const range = el("input", { id: "insp-width", type: "range", min: "10", max: tabSlots ? "240" : "600", step: "1",
    value: cur ?? autoW, "aria-label": "Width in points",
    oninput: (e) => { const w = Number(e.target.value); setWidth(b, w); out.textContent = `${w} pt`; livePreview(); },
    onchange: () => changed() });
  return field(tabSlots ? (b.widget === "textSuggest" ? "Width per suggestion" : "Width per tab") : "Width", el("div", { class: "row width-row" }, range, out,
    cur ? el("button", { class: "small ghost", text: "auto", onclick: () => { setWidth(b, null); changed(); } }) : null));
}
function sizeControls(b, p, upd, withColor) {
  const out = [];
  const inherited = eff({}, p, "iconSize");
  const range = el("input", { type: "range", min: "8", max: "24", step: "1", value: b.iconSize ?? inherited ?? 15, "aria-label": "Icon size",
    oninput: (e) => { outp.textContent = `${e.target.value} pt`; b.iconSize = Number(e.target.value); livePreview(); },
    onchange: (e) => upd({ iconSize: Number(e.target.value) }) });
  const outp = el("output", { text: b.iconSize ? `${b.iconSize} pt` : inherited ? `${inherited} pt (inherited)` : "MTMR default" });
  out.push(...field("Icon size", el("div", { class: "row" }, range, outp,
    b.iconSize ? el("button", { class: "small ghost", text: "Use default", onclick: () => upd({ iconSize: null }) }) : null)));
  if (withColor) {
    const ic = eff(b, p, "iconColor");
    out.push(...field("Icon colour", el("div", { class: "row" },
      liveColor(ic, (v) => { b.iconColor = v; }, "Icon colour"),
      b.iconColor ? el("button", { class: "small ghost", text: "Use default", onclick: () => upd({ iconColor: null }) }) : el("span", { class: "muted", text: ic ? "inherited" : "white" }),
      el("span", { class: "hint", text: "recolours the icon's shape" }))));
  }
  return out;
}
function iconControls(b, p, upd) {
  const kind = b.icon?.kind || "none";
  return [...field("Icon", el("div", { class: "row" },
    miniPreview({ ...b, label: "" }, p),
    el("button", { class: "small", text: "Choose…", onclick: () => openIcons((icon) => upd({ icon })) }),
    select(kind, [["none", "None"], ["sf", "SF Symbol"], ["emoji", "Emoji"], ["png", "PNG file"]],
      (k) => upd({ icon: k === "none" ? null : { kind: k, value: k === "sf" ? "star" : k === "emoji" ? "⭐️" : "" } })),
    kind === "sf" ? input(b.icon.value, (v) => upd({ icon: { kind: "sf", value: v.trim() } }), { placeholder: "play.fill", "aria-label": "SF Symbol name", list: "sf-names" }) : null,
    kind === "emoji" ? input(b.icon.value, (v) => upd({ icon: { kind: "emoji", value: v.trim() } }), { maxlength: "8", "aria-label": "Emoji" }) : null,
    kind === "png" ? el("input", { type: "file", accept: "image/png", "aria-label": "PNG file", onchange: (e) => readPng(e.target.files[0], (v) => upd({ icon: { kind: "png", value: v } })) }) : null)),
    ...(kind !== "none" && kind !== "emoji" ? sizeControls(b, p, upd, true) : [])];
}
const PARAM_LABELS = { source: "Player", control: "Button", showArtwork: "Artwork", showTime: "Time", tap: "On tap", style: "Style", show: "Show",
  maxTabs: "Max tabs", showTitles: "Show titles", titleChars: "Title length", refreshInterval: "Refresh (s)",
  capture: "Screen Recording fallback", showNumber: "Show number (2/3)", slots: "Suggestions", formatTemplate: "Format", timeZone: "Time zone", locale: "Locale", disableMarquee: "No scrolling title",
  flip: "Flip up/down", units: "Units", autoResize: "Auto width", filter: "App filter (regex)", api_key: "API key", icon_type: "Icons",
  from: "From", to: "To", full: "Full rate", workTime: "Work (s)", restTime: "Break (s)", maxToShow: "Events shown",
  swapWhileTyping: "Suggestions while typing", suggestSlots: "Suggestion slots", typingIdle: "Stop after idle (s)",
  keys: "Arrow keys", stepWidth: "Points per photo" };
function claudeBox() {
  const box = el("div", { class: "full claude-box" }, el("span", { class: "muted", text: "Checking Claude Code…" }));
  api("/api/claude").then((st) => {
    const u = st.usage;
    const age = u?.updated ? Math.round((Date.now() / 1000 - u.updated) / 60) : null;
    box.replaceChildren(
      el("p", { class: "hint", text: "Usage comes from Claude Code's status line (5-hour and weekly plan limits, shared with the Claude app). " +
        "Only the Claude Code CLI (claude in a terminal) runs status lines, so it updates while you use the CLI. The Claude desktop app doesn't report usage." }),
      el("div", { class: "row" },
        el("span", { class: st.connected ? "pill ok" : "pill warn", text: st.connected ? "Claude Code connected" : st.otherStatusLine ? "Claude Code has its own status line" : "Not connected" }),
        u ? el("span", { class: "pill", text: `last update ${age < 1 ? "just now" : age + " min ago"}` }) : null,
        st.otherStatusLine ? null : el("button", { class: "small", text: st.connected ? "Disconnect" : "Connect Claude Code", onclick: async () => {
          if (!st.connected && !(await confirmDialog("Connect Claude Code?", `TouchFlex will add a statusLine entry to ${st.settingsPath} (a backup is saved next to it). ` +
              "It stores only the 5-hour/weekly percentages and reset times for the Touch Bar.", "Connect"))) return;
          try { await api("/api/claude/connect", { method: "POST", body: { confirm: true, disconnect: st.connected } }); toast(st.connected ? "Disconnected" : "Connected: usage appears after the next reply in the Claude Code CLI"); render(); }
          catch (e) { toast(e.message, true); }
        } })),
      ...(st.otherStatusLine ? [el("p", { class: "warnline", text: "Add this to your existing status line script so TouchFlex receives the data: pipe the same JSON into touchflex/claude_statusline.py." })] : []),
      ...(st.connected && !u ? [el("p", { class: "warnline", text: st.statusLineSeen
        ? "Claude Code ran the status line but sent no plan usage. It only sends usage on Pro, Max and Ultra plans, after the first reply in a session."
        : "No usage yet: Claude Code hasn't run the status line. Run claude in Terminal and send a message; the Claude desktop app doesn't run status lines." })] : []));
  }).catch(() => box.replaceChildren(el("span", { class: "muted", text: "Could not read Claude Code settings" })));
  return box;
}
// Accessibility (text suggestions, typing): status + a button that shows macOS's prompt
function accessBox(intro) {
  const box = el("div", { class: "claude-box" }, el("span", { class: "muted", text: "Checking Accessibility…" }));
  api("/api/text/status").then((st) => {
    box.replaceChildren(el("p", { class: "hint", text: intro }), el("div", { class: "row" },
      el("span", { class: st.trusted ? "pill ok" : "pill warn", text: !st.helper ? "Needs TouchFlex.app (not the dev server)"
        : st.trusted ? "Accessibility allowed" : "Accessibility not allowed yet" }),
      st.helper && !st.trusted ? el("button", { class: "small", text: "Allow Accessibility…", onclick: async () => {
        try { const r = await api("/api/text/permission", { method: "POST", body: {} });
          toast(r.trusted ? "Accessibility allowed" : "Turn on TouchFlex in System Settings › Privacy & Security › Accessibility");
          setTimeout(render, 1500); } catch (e) { toast(e.message, true); } } }) : null));
  }).catch(() => box.replaceChildren(el("span", { class: "muted", text: "Could not check Accessibility" })));
  return box;
}
function widgetParamControls(b, upd) {
  const spec = S.palette?.widgetParams?.[b.widget]; if (!spec) return [];
  const params = { ...(b.params || {}) };
  const set = (k, v) => { if (v === "" || v === null || Number.isNaN(v)) delete params[k]; else params[k] = v; upd({ params: { ...params } }); };
  const out = [el("h4", { class: "full", text: "Widget settings" })];
  for (const [k, def] of Object.entries(spec)) {
    const [kind, a, bb] = def; const v = params[k];
    let ctl;
    if (kind === "bool") ctl = el("input", { type: "checkbox", checked: !!v, onchange: (e) => set(k, e.target.checked) });
    else if (kind === "enum") ctl = select(v ?? "", [["", "default"], ...a.map((x) => [x, x])], (x) => set(k, x));
    else if (kind === "num") ctl = input(v ?? "", (x) => set(k, x === "" ? "" : Number(x)), { type: "number", min: String(a), max: String(bb), placeholder: "default" });
    else ctl = input(v ?? "", (x) => set(k, x.trim()), { placeholder: k === "formatTemplate" ? "HH:mm" : k === "filter" ? "regex on app names" : "default" });
    out.push(...field(PARAM_LABELS[k] || k, ctl));
  }
  if (b.widget === "tabPreviews") {
    const ext = (S.watch || {}).extension || {};
    const seen = (t) => (t ? `sent a thumbnail ${Math.max(0, Math.round(Date.now() / 1000 - t))} s ago` : "not heard from yet");
    const setup = async (browser) => {
      try {
        const r = await api("/api/browser-extension", { method: "POST", body: { browser, reveal: true } });
        toast(browser === "safari"
          ? (r.installed ? "In Safari: Settings → Extensions → tick TouchFlex Tab Previews, then allow it on all websites"
                         : "Safari can't see the extension yet: open TouchFlex from /Applications once, then try again")
          : "Folder shown in Finder. In Brave or Chrome: open the Extensions page (brave://extensions), turn on Developer mode, Load unpacked → pick that folder");
      } catch (e) { toast(e.message, true); }
    };
    out.push(el("p", { class: "hint full", text: "Thumbnails come from the TouchFlex Tab Previews browser extension: the browser snapshots the tab you're on, " +
      "like Safari's own Touch Bar does, so no Screen Recording permission is needed. It sends one small picture after a tab has been in front for 1.5 s, " +
      "only to TouchFlex on this Mac, never from private windows. Tabs you haven't looked at yet show their icon." }),
      el("div", { class: "full row" },
        el("span", { class: ext.safari ? "pill ok" : "pill", text: `Safari extension: ${seen(ext.safari)}` }),
        el("button", { class: "small", text: "Set up in Safari", onclick: () => setup("safari") }),
        el("span", { class: ext.chromium ? "pill ok" : "pill", text: `Brave/Chrome extension: ${seen(ext.chromium)}` }),
        el("button", { class: "small", text: "Set up in Brave/Chrome", onclick: () => setup("chromium") })));
    if ((b.params || {}).capture) {
      const st = TB.sys.screenCapture;
      out.push(el("p", { class: "hint full", text: "Screen Recording fallback is on: for browsers without the extension, TouchFlex also screenshots the browser window. Not needed with the extension." }),
        el("div", { class: "full row" }, el("span", { class: st ? "pill ok" : "pill warn", text: st ? "Screen Recording allowed" : st === false ? "Screen Recording not allowed" : "Screen Recording: unknown" }),
          st ? null : el("button", { class: "small", text: "Ask for permission", onclick: async () => {
            try { const r = await api("/api/screen-capture", { method: "POST", body: {} }); TB.sys.screenCapture = r.allowed;
              toast(r.allowed ? "Screen Recording allowed" : "Approve TouchFlex's process in System Settings → Privacy & Security → Screen Recording, then restart TouchFlex"); render(); }
            catch (e) { toast(e.message, true); } } })));
    }
  }
  if (b.widget === "tabIcons" || b.widget === "tabPreviews") {
    const w = S.watch || {};
    const ago = (t) => (t ? `${Math.max(0, Math.round(Date.now() / 1000 - t))} s ago` : "never");
    const seen = Object.entries(w.tabs || {});
    const err = w.tabsError;
    out.push(el("div", { class: "full row" },
      el("span", { class: w.running ? "pill ok" : "pill bad", text: w.running ? "TouchFlex agent running" : "Agent not running: icons cannot update" }),
      ...seen.map(([bid, t]) => el("span", { class: "pill", text: `${appName(bid) || bid}: ${t.count ?? t.tabs.length} tabs read ${ago(t.at)}` })),
      ...Object.entries(w.slotsWritten || {}).map(([bid, t]) => el("span", { class: "pill", text: `icons last changed ${ago(t)}` })),
      err ? el("span", { class: "pill bad", text: `couldn't read ${appName(err.browser) || err.browser}: ${err.error}` }) : null));
  }
  if ((b.widget === "tabIcons" || b.widget === "tabPreviews") && (b.params || {}).swapWhileTyping) out.push(el("div", { class: "full" }, accessBox(
    "While you type in a text field (the address bar, a search box, a comment box…) the tabs make way for QuickType-style suggestions, " +
    "and come back when the cursor leaves the field or you stop typing for the idle time (0 = only when the cursor leaves). " +
    "Detected from the cursor position, not your keystrokes. Built and tested for Brave.")));
  if (b.widget === "tabIcons" || b.widget === "tabPreviews") out.push(el("p", { class: "hint full", text:
    "Favicons come from the browser's own icon cache (Brave/Chrome/Edge/Vivaldi; Safari tabs get a letter tile). Tap a slot on the Touch Bar to switch to that tab. Needs the Automation permission for the browser." }));
  if (b.widget === "claudeUsage") out.push(claudeBox());
  if (b.widget === "textSuggest") out.push(el("div", { class: "full" }, accessBox(
    "Like the QuickType bar: corrections and completions for the word you're typing, from macOS's spell checker. Tap one to replace the word. " +
    "TouchFlex reads only the few characters before the cursor (never password fields) and stores nothing but the suggestions.")));
  if (b.widget === "nowPlaying" || b.widget === "player") {
    const src = (b.params || {}).source;
    const nojs = Object.entries(S.watch?.cards || {}).find(([k, v]) => k.includes("/youtube/") && v.nojs);
    if (src === "youtube" && nojs) {
      const br = appName(nojs[1].browser) || "Your browser";
      out.push(el("div", { class: "warnline full" },
        el("p", { text: `${br} is blocking TouchFlex from reading the video, so progress, play state and the like button can't be shown (only the title and thumbnail).` }),
        el("p", {}, "Fix: in ", el("b", { text: br }), "'s menu bar choose ", el("b", { text: "View › Developer › Allow JavaScript from Apple Events" }),
          ". This is a separate switch from the normal JavaScript setting in Settings › Site settings, and it is not in the Settings page. In Safari: Settings › Advanced › Show features for web developers, then Develop › Allow JavaScript from Apple Events."),
        el("p", { class: "hint", text: "The card updates within a second after you turn it on; no restart needed." })));
    }
    out.push(el("p", { class: "hint full", text: src === "youtube"
      ? "YouTube: turn on the browser's \u201cAllow JavaScript from Apple Events\u201d (Brave/Chrome: View \u203a Developer; Safari: Settings \u203a Advanced \u203a Show features for web developers, then Develop menu). The first tap asks to let MTMR control the browser."
      : src === "spotify" ? "Uses Spotify's AppleScript; artwork comes from Spotify's image server. Spotify's AppleScript can't tell whether a song is liked, so the heart sends Spotify's own \u2325\u21e7B shortcut."
      : "Uses Apple Music's AppleScript; artwork and the heart (favourite) come from Music itself." }));
  }
  if (b.widget === "timeline" || b.widget === "photoSlider") {
    if (S.status && !S.status.mtmrBuiltIn) out.push(el("p", { class: "warnline full", text: b.widget === "timeline"
      ? "This slider is drawn by TouchFlex.app's built-in MTMR. With a separate MTMR app it shows a \u201c1:23 / 4:56\u201d timer instead."
      : "This slider is drawn by TouchFlex.app's built-in MTMR; a separate MTMR app doesn't show it." }));
    out.push(el("p", { class: "hint full", text: b.widget === "timeline"
      ? "Drag along the bar to seek; it follows the playing video and hides while nothing is open. Auto picks the player from the apps this profile is for: QuickTime Player, TV, VLC, Music, Spotify, or the video in a browser's front tab (YouTube, Vimeo\u2026; needs the browser's \u201cAllow JavaScript from Apple Events\u201d, in Brave/Chrome under View \u203a Developer). Netflix is left out: it breaks when seeked this way."
      : "Drag along the slider to step through photos: each notch sends one arrow key to the app in front, with a haptic tick. Left/right steps through Photos (grid or full view) and Quick Look; use up/down for Preview's sidebar." }));
  }
  if (b.widget === "weather") out.push(el("p", { class: "hint full", text: "MTMR ships a shared OpenWeatherMap key; add your own api_key if it is rate-limited." }));
  if (["weather", "yandexWeather", "currency"].includes(b.widget)) out.push(el("p", { class: "warnline full", text: "This widget makes network requests from MTMR." }));
  return out;
}
function rawControls(b, p, upd) {
  const it = b.item;
  const updItem = (patch) => { const n = { ...b.item, ...patch }; for (const k of Object.keys(n)) if (n[k] === null) delete n[k]; upd({ item: n }); };
  const out = [el("p", { class: "hint full", text: "An MTMR item kept exactly as written (from a preset or your own items.json). Common settings below; edit the JSON for everything else." })];
  out.push(...field("Name", input(b.label, (v) => upd({ label: v }), { maxlength: "40" })));
  if ("title" in it || it.type === "staticButton") out.push(...field("Title", input(it.title ?? "", (v) => updItem({ title: v }))));
  out.push(...widthControl(b, p));
  out.push(...placementControls(b, p, (v) => upd({ align: v, item: { ...b.item, align: v } }), upd));
  if (RAW_LOOK_TYPES.has(it.type)) {
    out.push(...field("Button colour", el("div", { class: "row" },
      liveColor(typeof it.background === "string" ? "#" + it.background.replace("#", "") : "#48484a", (v) => { b.item = { ...b.item, background: v }; }, "Button colour"),
      it.background ? el("button", { class: "small ghost", text: "Default", onclick: () => updItem({ background: null }) }) : null,
      el("label", { class: "switch" }, el("input", { type: "checkbox", checked: it.bordered !== false, onchange: (e) => updItem({ bordered: e.target.checked }) }), el("span", { text: "Bordered" })))));
  }
  out.push(...field("Image", el("div", { class: "row" },
    el("button", { class: "small", text: it.image ? "Replace…" : "Add…", onclick: () => openIcons(async (icon) => {
      if (icon.kind === "sf") updItem({ image: { systemName: icon.value } }); else updItem({ image: { base64: icon.value } }); }) }),
    it.image ? el("button", { class: "small ghost", text: "Remove", onclick: () => updItem({ image: null }) }) : null)));
  if (it.image) out.push(...sizeControls(b, p, upd, true));
  out.push(...longPressControls(b, upd));
  const ta = el("textarea", { class: "raw-json", spellcheck: "false" }); ta.value = JSON.stringify(it, null, 2);
  out.push(el("label", { class: "full", text: "MTMR item JSON (matchAppId is added by TouchFlex; one you set here is combined with the profile's app match)" }),
    el("div", { class: "full" }, ta, el("div", { class: "row" }, el("button", { class: "small", text: "Save JSON", onclick: () => {
      try { const v = JSON.parse(ta.value); if (!v || typeof v !== "object" || Array.isArray(v)) throw new Error("must be one object"); upd({ item: v }); }
      catch (e) { toast(`Invalid JSON: ${e.message}`, true); } } }))));
  return out;
}
function seg(options, current, on, label) {
  return el("div", { class: "seg", role: "group", "aria-label": label }, ...options.map(([v, t]) =>
    el("button", { type: "button", "aria-pressed": String(v === current), text: t, onclick: () => on(v) })));
}
function placementControls(b, p, setAlign, upd) {
  const sc = scrollOf(b), a = elementAlign(b);
  const zone = barZones(p)[p.buttons.indexOf(b)];
  const where = sc === "scrollable" ? "In the middle area: swipe there to scroll its content."
    : zone === "center" ? "Pinned items don't all fit on the bar, so this one scrolls for now."
    : a === "center" ? `Stays in place, pinned ${zone === "left" ? "left of" : "right of"} the scrolling area.`
    : `Stays in place on the ${a}.`;
  return [
    ...field("Scrolling", el("div", { class: "row" },
      seg([["fixed", "Fixed"], ["scrollable", "Scrollable"]], sc, (v) => upd({ scroll: v }), "Fixed or scrollable"))),
    ...field("Position", el("div", { class: "row" }, seg([["left", "Left"], ["center", "Middle"], ["right", "Right"]], a, setAlign, "Position"),
      el("span", { class: "hint", text: where }))),
  ];
}
// What each widget's look can be changed with (mirrors schema.WIDGET_LOOK; MTMR
// widgets that redraw their own title/image/background every second keep those).
const _KEY = ["label", "icon", "color", "border"], _TEXT = ["icon", "color", "border"];
const WIDGET_LOOK = {
  escape: _KEY, delete: _KEY, sleep: _KEY, displaySleep: _KEY, exitTouchbar: _KEY,
  time: _TEXT, battery: _TEXT, network: _TEXT, weather: _TEXT, yandexWeather: _TEXT, currency: _TEXT, pomodoro: _TEXT,
  cpu: ["icon", "border"], music: ["color", "border"], dnd: ["color", "border"], darkMode: ["color", "border"],
  nightShift: ["color", "border"], inputsource: ["color", "border"],
  nowPlaying: ["color"], tabIcons: ["color"], tabPreviews: ["color"], claudeUsage: ["color"], textSuggest: ["color"],
  timeline: ["color"], photoSlider: ["color"],
  player: ["color", "iconStyle", "bordered"], presetToggle: ["icon", "color", "bordered"],
};
const LOOK_WHY = { time: "its text is the time", battery: "its text is the charge", network: "its text is the speed",
  weather: "its text is the forecast", yandexWeather: "its text is the forecast", currency: "its text is the rate",
  pomodoro: "its text is the timer", cpu: "MTMR colours its background by load", music: "it shows the playing app's icon and title",
  dnd: "it switches its own on/off icon", darkMode: "it switches its own on/off icon", nightShift: "it switches its own on/off icon",
  inputsource: "it shows the input source's own icon", nowPlaying: "artwork and text are live", tabIcons: "icons are the tabs' favicons",
  tabPreviews: "images are the tab thumbnails", claudeUsage: "its text is your usage" };
const LOOK_NAMES = { label: "label", icon: "icon", color: "background colour", border: "border", bordered: "border", iconStyle: "icon size/colour" };
function widgetLookControls(b, p, upd) {
  const caps = WIDGET_LOOK[b.widget];
  if (!caps) return [el("h4", { class: "full", text: "Look" }),
    el("p", { class: "hint full", text: `A ${b.widget} isn't a button in MTMR, so its background, border and icons can't be changed.` })];
  const out = [el("h4", { class: "full", text: "Look" })];
  if (caps.includes("label")) out.push(...field("Label", input(b.label, (v) => upd({ label: v }), { maxlength: "40", placeholder: "default" })));
  if (caps.includes("icon")) out.push(...iconControls(b, p, upd));
  if (caps.includes("iconStyle")) out.push(...sizeControls(b, p, upd, true));
  if (caps.includes("color")) out.push(...field(b.widget === "nowPlaying" ? "Card colour" : "Background", el("div", { class: "row" },
    liveColor(b.color || "#48484a", (v) => { b.color = v; }, "Background colour"),
    b.color ? el("button", { class: "small ghost", text: "Default", onclick: () => upd({ color: null }) }) : el("span", { class: "muted", text: "default" }))));
  if (caps.includes("border")) out.push(...field("Border", seg([["default", "Default"], ["on", "On"], ["off", "Off"]], b.border || "default", (v) => upd({ border: v }), "Border")));
  if (caps.includes("bordered")) out.push(...field("Border", el("label", { class: "switch" },
    el("input", { type: "checkbox", checked: b.bordered !== false, onchange: (e) => upd({ bordered: e.target.checked }) }), el("span", { text: "Bordered" }))));
  const missing = ["label", "icon", "color", "border"].filter((k) => !caps.includes(k) && !(k === "border" && caps.includes("bordered")) && !(k === "icon" && caps.includes("iconStyle")));
  if (missing.length && LOOK_WHY[b.widget]) out.push(el("p", { class: "hint full",
    text: `Its ${missing.map((k) => LOOK_NAMES[k]).join(", ")} can't be changed: ${LOOK_WHY[b.widget]}.` }));
  return out;
}
function renderInspector(p) {
  const box = $("inspector"); box.replaceChildren();
  const b = p.buttons[S.btn];
  $("insp-title").textContent = b ? describe(b) : "";
  $("item-editor").hidden = !b;
  if (!b) return;
  const upd = (patch) => { Object.assign(b, patch); changed(); };
  const f = el("div", { class: "form" });
  f.append(...field("Type", el("span", { text: b.type === "widget" ? `widget · ${b.widget}` : b.type === "mtmr" ? `MTMR item · ${b.item.type}` : b.type })));
  if (b.type === "mtmr") {
    f.append(...rawControls(b, p, upd));
  } else {
    if (b.type === "widget") {
      f.append(...field("Widget", select(b.widget, Object.entries(S.palette?.widgets || {}).map(([k, v]) => [k, `${k} — ${v}`]),
        (v) => upd({ widget: v, params: { ...(S.palette?.widgetDefaults?.[v] || {}) } }))));
    }
    if (b.type === "button" || b.type === "scriptTitle") {
      f.append(...field("Label", input(b.label, (v) => upd({ label: v }), { maxlength: "40" })));
      f.append(...iconControls(b, p, upd));
      f.append(...field("Button colour", el("div", { class: "row" },
        liveColor(b.color || "#48484a", (v) => { b.color = v; }, "Button colour"),
        b.color ? el("button", { class: "small ghost", text: "Default", onclick: () => upd({ color: null }) }) : null,
        el("label", { class: "switch" }, el("input", { type: "checkbox", checked: b.bordered !== false, onchange: (e) => upd({ bordered: e.target.checked }) }), el("span", { text: "Bordered" })))));
    }
    if (b.type === "volume" || b.type === "brightness") {
      f.append(el("p", { class: "hint full", text: "The icon becomes the slider knob." }), ...iconControls(b, p, upd));
    }
    if (b.type === "scriptTitle") {
      f.append(...field("Script", select(b.lang, [["appleScript", "AppleScript"], ["shell", "Shell (bash -c)"]], (v) => upd({ lang: v }))));
      const ta = el("textarea", { spellcheck: "false", onchange: (e) => upd({ source: e.target.value }) }); ta.value = b.source || "";
      f.append(el("label", { class: "full", text: "Its output becomes the button title, refreshed every N seconds." }), el("div", { class: "full" }, ta));
      f.append(...field("Refresh (s)", input(b.refreshInterval, (v) => upd({ refreshInterval: Number(v) }), { type: "number", min: "0.5", step: "0.5" })));
    }
    f.append(...widthControl(b, p));
    f.append(...placementControls(b, p, (v) => upd({ align: v }), upd));
    if (b.type === "widget") f.append(...widgetLookControls(b, p, upd), ...widgetParamControls(b, upd), ...longPressControls(b, upd));
    if (b.type === "button" || b.type === "scriptTitle") {
      f.append(el("h4", { class: "full", text: "On tap" }), ...actionEditor(b.action || { kind: "none" }, (a) => upd({ action: a })));
      f.append(el("h4", { class: "full", text: "On long press" }), ...actionEditor(b.longAction || { kind: "none" }, (a) => upd({ longAction: a })));
    }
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

function render() { if (!S.store) return; renderHeader(); renderList(); renderEditor(); if (!$("pane-apps").hidden) renderApps(); }

// ---- wiring -----------------------------------------------------------------
function confirmDialog(title, text, okLabel = "Confirm") {
  return new Promise((resolve) => {
    $("confirm-title").textContent = title; $("confirm-text").textContent = text; $("confirm-ok").textContent = okLabel;
    $("confirm-ok").classList.toggle("danger-solid", /^(Delete|Reset|Restore|Remove)/.test(okLabel));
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
    const owner = S.store.profiles.find((q) => q.id !== p.id && q.enabled && q.matchBundleIds.includes(v));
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
    S.sel = id; S.btn = null; changed(); openProfileSettings();
  };
  $("btn-dup-profile").onclick = () => {
    const p = realProfile(); const c = clone(p); const ids = new Set(S.store.profiles.map((q) => q.id));
    c.id = uid(`${p.id.slice(0, 50)}-copy`, ids); c.name = `${p.name} copy`.slice(0, 60); c.fallback = false;
    c.matchBundleIds = []; c.matchUrlPatterns = [];
    S.store.profiles.splice(S.store.profiles.indexOf(p) + 1, 0, c); S.sel = c.id; changed();
  };
  $("btn-del-profile").onclick = async () => {
    const p = profile();
    if (!(await confirmDialog(`Delete "${p.name}"?`, "Its buttons are removed from profiles.json. Nothing changes on the Touch Bar until you press Update Touch Bar.", "Delete"))) return;
    S.store.profiles = S.store.profiles.filter((q) => q.id !== p.id); S.sel = S.store.profiles[0]?.id; S.btn = null; changed();
  };
  $("btn-apply").onclick = async () => {
    clearTimeout(S.saveTimer); await save();
    if (S.problems.length) { toast("Fix the validation errors first", true); return; }
    try { const r = await api("/api/apply", { method: "POST", body: {} });
      toast(r.result.changed ? "Touch Bar updated" : "The Touch Bar is already up to date"); }
    catch (e) { toast(e.message, true); }
    refresh();
  };
  $("btn-export").onclick = () => { window.location.href = "/api/export"; };
  $("import-file").onchange = async (e) => {
    const f = e.target.files[0]; e.target.value = ""; if (!f) return;
    if (f.size > 4_000_000) { toast("File too large", true); return; }
    let data; try { data = JSON.parse(await f.text()); } catch { toast("Not valid JSON", true); return; }
    const merge = await confirmDialog("Load this backup?", "Merge keeps your other profiles and replaces ones with the same id. Cancel replaces everything.", "Merge");
    try { const r = await api("/api/import", { method: "POST", body: { data, mode: merge ? "merge" : "replace" } });
      S.store = r.store; S.sel = S.store.profiles[0]?.id; S.btn = null; render(); toast("Backup loaded. Press Update Touch Bar to use it."); }
    catch (e2) { S.problems = e2.problems.length ? e2.problems : [e2.message]; renderProblems(); toast("Import rejected", true); }
  };
  const menu = $("menu-more");
  $("btn-more").onclick = (e) => { e.stopPropagation(); menu.hidden = !menu.hidden; $("btn-more").setAttribute("aria-expanded", String(!menu.hidden)); };
  document.addEventListener("click", () => { menu.hidden = true; });
  $("btn-view-json").onclick = async () => { $("json-out").textContent = await api("/api/compiled"); $("dlg-json").showModal(); };
  $("btn-reset").onclick = async () => {
    if (!(await confirmDialog("Reset to default profiles?", "Replaces all your profiles in ~/.touchflex/profiles.json with the built-in defaults. Back up your profiles first if you want to keep them.", "Reset"))) return;
    try { const r = await api("/api/reset-defaults", { method: "POST", body: { confirm: true } }); S.store = r.store; S.sel = S.store.profiles[0]?.id; render(); toast("Defaults restored"); }
    catch (e) { toast(e.message, true); }
  };
  $("btn-restore").onclick = async () => {
    if (!(await confirmDialog("Restore original MTMR config?", "Writes the items.json backed up before TouchFlex's first apply back into MTMR and pauses TouchFlex until you press Update Touch Bar again. Your profiles are kept.", "Restore"))) return;
    try { await api("/api/restore", { method: "POST", body: { confirm: true } }); toast("Original MTMR config restored"); refresh(); }
    catch (e) { toast(e.message, true); }
  };
  window.addEventListener("resize", () => { const p = profile(); if (p) renderStrip(p); });
  $("btn-presets").onclick = openPresets;
  $("btn-profile-settings").onclick = openProfileSettings;
  $("btn-close-item").onclick = () => { S.btn = null; render(); };
  document.addEventListener("keydown", (e) => {   // Esc closes the item editor (dialogs handle their own Esc)
    if (e.key === "Escape" && S.btn != null && !document.querySelector("dialog[open]")) { S.btn = null; render(); }
  });
  $("btn-ai").onclick = openAI;
  $("ai-go").onclick = runAI;
  $("ai-prompt").addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) runAI(); });
  $("tab-profiles").onclick = () => showSidebar("profiles");
  $("tab-apps").onclick = () => showSidebar("apps");
  $("apps-search").addEventListener("input", renderApps);
  $("apps-hide-menubar").addEventListener("change", renderApps);
  $("preset-search").addEventListener("input", () => { S.presetShown = 120; renderPresets(); });
  $("palette-search").addEventListener("input", (e) => { S.palQuery = e.target.value; renderPalette(); });
  $("icon-search").addEventListener("input", renderIcons);
  $("btn-settings").onclick = openSettings;
  $("p-iconsize").onchange = () => { profile().iconSize = Number($("p-iconsize").value); changed(); };
  $("p-widthscale").onchange = () => { profile().widthScale = Number($("p-widthscale").value); changed(); };
  $("p-iconcolor").onchange = () => { profile().iconColor = $("p-iconcolor").value; changed(); };
  $("p-iconsize-clear").onclick = () => { profile().iconSize = null; changed(); };
  $("p-widthscale-clear").onclick = () => { profile().widthScale = null; changed(); };
  $("p-iconcolor-clear").onclick = () => { profile().iconColor = null; changed(); };
  $("btn-apply-theme").onclick = () => applyTheme(profile(), $("p-theme").value);
  $("btn-reimport-mine").onclick = async () => {
    if (!(await confirmDialog("Re-import your MTMR setup?", "Rebuilds the \"My MTMR setup\" profile from the items.json you had before TouchFlex (the backup), replacing that profile's buttons.", "Re-import"))) return;
    try { const r = await api("/api/import-current-mtmr", { method: "POST", body: { confirm: true } });
      S.store = r.store; S.sel = r.profileId; S.btn = null; render(); showWarnings(r.warnings, "Your MTMR setup was re-imported"); }
    catch (e) { toast(e.message, true); }
  };
}

async function main() {
  wire();
  try {
    S.palette = await api("/api/palette");
    PALETTE.Widgets = Object.entries(S.palette.widgets).map(([k, v]) => [v, { type: "widget", widget: k, align: k === "escape" ? "left" : "center",
      params: { ...(S.palette.widgetDefaults[k] || {}) }, ...(k === "dock" ? { width: 220 } : {}) }]);
    try {
      S.icons = await (await fetch("icons/index.json")).json(); S.sfSet = new Set(S.icons.sf);
      const dl = el("datalist", { id: "sf-names" }, ...S.icons.sf.map((n) => el("option", { value: n })));
      document.body.append(dl);
    } catch { /* icon library not built */ }
    renderPalette();
    await refresh();
    // polling pauses while the editor is hidden/minimised (no work for nobody)
    loadApps(); pollSystem(); setInterval(() => { if (!document.hidden) pollSystem(); }, 3000);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) { pollSystem(); S.pollSig = null; } });
    setInterval(async () => { // live status (frontmost app, overrides) without clobbering edits
      if (document.hidden) return;
      try {
        const st = await api("/api/state");
        const sig = JSON.stringify([st.status, st.overrides, st.watch, st.state, st.lastError,
          (st.store?.profiles || []).map((q) => q.activePreset)]);
        if (sig === S.pollSig) return;          // nothing changed: keep DOM (and focus) intact
        S.pollSig = sig; S.status = st.status; S.overrides = st.overrides; S.watch = st.watch; S.state = st.state; S.lastError = st.lastError;
        if (st.layout) S.layout = st.layout;
        for (const q of st.store?.profiles || []) {           // the 🍎 toggle may have switched a preset
          const mine = S.store.profiles.find((x) => x.id === q.id);
          if (mine && (mine.activePreset || 0) !== q.activePreset && presetCount(mine) === presetCount(q)) {
            mine.activePreset = q.activePreset; if (mine.id === S.sel) renderPresetBar(mine);
          }
        }
        renderHeader(); renderList();
      } catch { /* server gone */ }
    }, 3000);
  } catch (e) { toast(`Cannot reach the TouchFlex server: ${e.message}`, true); }
}
main();
