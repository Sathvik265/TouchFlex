"use strict";
// TouchFlex UI. No dependencies; never uses innerHTML with data.

const $ = (id) => document.getElementById(id);
const S = { store: null, status: null, sel: null, btn: null, apps: { running: [], installed: [] },
            palette: null, palTab: "Navigation", saveTimer: null, problems: [], overrides: {}, watch: {},
            icons: { preset: [], sf: [] }, sfSet: new Set(), presets: null, iconTab: "SF Symbols", iconCb: null };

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
  // Keep the objects the UI is editing: only adopt the server's normalised copy
  // if it differs from what we sent AND nothing was edited while the request
  // was in flight. (Replacing them unconditionally left open drags/resizes
  // editing orphaned copies, so changes silently disappeared.)
  const sent = JSON.stringify(S.store);
  try {
    const r = await api("/api/profiles", { method: "PUT", body: JSON.parse(sent) });
    const back = JSON.stringify(r.store);
    if (back !== sent && JSON.stringify(S.store) === sent) { S.store = r.store; render(); }
    S.widths = r.widths; S.problems = [];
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
    const icon = p.matchBundleIds.find((b) => !b.startsWith("re:") && appName(b));
    const li = el("li", { class: `${p.id === S.sel ? "active" : ""} ${p.enabled ? "" : "off"}`,
      onclick: () => { if (!TB.justDragged) { S.sel = p.id; S.btn = null; render(); } } },
      el("div", { class: "pname" },
        icon ? el("img", { class: "app-ico", alt: "", draggable: "false", loading: "lazy", src: `/api/appicon?bundle=${encodeURIComponent(icon)}` }) : null,
        el("span", { text: p.name }),
        p.fallback ? el("span", { class: "badge", text: "fallback" }) : null,
        p.matchUrlPatterns.length ? el("span", { class: "badge url", text: "URL" }) : null,
        live ? el("span", { class: "badge live", text: "active" }) : null),
      el("div", { class: "psub", text: profileSubtitle(p) }));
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
    toast(r.created ? `Created a profile for ${a.name} (starts as a copy of your normal bar). Press Apply now to use it.` : `Editing ${a.name}'s profile`);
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
  if (S.palProfile !== p.id) renderPalette();
  renderStrip(p);
  renderInspector(p);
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
    for (const q of S.store.profiles) if (q !== p && q.fallback) q.fallback = false;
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
async function openPresets() {
  if (!S.presets) {
    try { const r = await api("/api/presets"); S.presets = r.presets; S.builtin = r.builtin || []; $("preset-source").textContent = r.source; }
    catch (e) { toast(e.message, true); return; }
  }
  renderPresets(); $("dlg-presets").showModal();
}
function renderPresets() {
  const q = $("preset-search").value.trim().toLowerCase();
  const grid = $("preset-grid"); grid.replaceChildren();
  const bl = (S.builtin || []).filter((b) => !q || (b.name + " " + b.description).toLowerCase().includes(q));
  if (bl.length) {
    grid.append(el("h4", { class: "full-row", text: "TouchFlex presets" }));
    for (const b of bl) {
      const prev = el("div", { class: "shot-live" });
      grid.append(el("div", { class: "preset builtin" },
        el("h4", { text: b.name }), el("div", { class: "meta", text: b.description }),
        el("div", { class: "flags" }, ...b.binds.map((x) => el("span", { class: "flag", text: appName(x) || x }))),
        el("div", { class: "row" }, el("button", { class: "small primary", text: "Add / replace for this app", onclick: () => installBuiltin(b) }))));
    }
    grid.append(el("h4", { class: "full-row", text: "Community presets (MTMR-presets)" }));
  }
  const list = S.presets.filter((p) => !q || [p.name, p.author, ...(p.types || [])].join(" ").toLowerCase().includes(q));
  for (const p of list) {
    const flags = [];
    if (p.error) flags.push(el("span", { class: "flag risk", text: "broken JSON" }));
    if (p.shell) flags.push(el("span", { class: "flag risk", text: `${p.shell} shell`, title: "Runs shell commands when tapped or on a timer" }));
    if (p.appleScript) flags.push(el("span", { class: "flag", text: `${p.appleScript} AppleScript` }));
    if (p.network?.length) flags.push(el("span", { class: "flag net", text: `network: ${p.network.join(", ")}` }));
    if (p.apiKey) flags.push(el("span", { class: "flag net", text: "API key" }));
    if (p.externalFiles) flags.push(el("span", { class: "flag", text: `${p.externalFiles} file refs` }));
    for (const t of ["dock", "weather", "currency", "pomodoro", "music", "group", "swipe"]) if (p.types?.includes(t)) flags.push(el("span", { class: "flag", text: t }));
    grid.append(el("div", { class: "preset" },
      p.screenshot ? el("img", { class: "shot", alt: `${p.name} screenshot`, loading: "lazy", src: `presets/${p.screenshot.split("/").map(encodeURIComponent).join("/")}` })
        : el("div", { class: "noshot", text: "no screenshot" }),
      el("h4", { text: p.name }),
      el("div", { class: "meta", text: p.error ? p.error : `${p.items} items · ${p.file}` }),
      el("div", { class: "flags" }, ...flags),
      p.error ? null : el("div", { class: "row" },
        el("button", { class: "small", text: "Import as profile", onclick: () => importPreset(p, "new") }),
        el("button", { class: "small ghost", text: "Use for all other apps", onclick: () => importPreset(p, "fallback") }))));
  }
  if (!list.length) grid.append(el("p", { class: "muted", text: "No presets match." }));
}
async function installBuiltin(b) {
  try {
    const r = await api("/api/presets/builtin", { method: "POST", body: { id: b.id } });
    S.store = r.store; S.sel = r.profileId; S.btn = null; $("dlg-presets").close(); render(); renderPalette();
    showWarnings(r.notes, `${b.name} added. Press Apply now to put it on the Touch Bar.`);
  } catch (e) { toast(e.message, true); }
}
async function importPreset(p, mode) {
  if (p.shell && !(await confirmDialog(`Import ${p.name}?`, `This preset runs ${p.shell} shell command(s) written by a third party. ` +
      (mode === "fallback" ? "It will become active for every app without a profile after you press Apply now. " : "It is imported disabled. ") +
      "Review its items (select a button → MTMR item JSON) before applying.", "Import"))) return;
  try {
    const r = await api("/api/presets/import", { method: "POST", body: { id: p.id, mode } });
    S.store = r.store; S.sel = r.profileId; S.btn = null; $("dlg-presets").close(); render();
    showWarnings(r.warnings, mode === "fallback" ? `Imported ${p.name} as the fallback. Press Apply now to use it.` : `Imported ${p.name} (disabled). Bind it to apps, enable it, then Apply.`);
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
    onSelect: (i) => { S.btn = i; render(); },
    onMeasure: (w, scrolls) => {
      $("strip-meta").textContent = `${p.buttons.length} items · ${w} / ${TB.W} pt` + (scrolls ? " · centre area scrolls on the Touch Bar" : "");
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
  b.label ??= ""; b.align ??= "center";
  p.buttons.splice(index, 0, b); S.btn = index; changed();
}
function describe(b) {
  if (b.type === "mtmr") return `${b.label || b.item.type} — MTMR ${b.item.type}`;
  const a = b.action || {};
  const what = { keyCombo: a.combo, media: `media: ${a.key}`, shell: "shell", appleScript: "AppleScript", openUrl: a.url, none: "no action" }[a.kind];
  if (b.type === "widget") return `widget: ${b.widget}`;
  if (b.type === "volume" || b.type === "brightness") return `${b.type} slider`;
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
  const items = S.palTab === "__app" ? S.palette.apps[S.palApp].items : cats[S.palTab];
  const pal = $("palette"); pal.replaceChildren();
  const saved = TB.scale; TB.scale = 0.8;
  for (const [label, item] of items) {
    const spec = itemSpec({ ...clone(item), label: item.label ?? "" }, p);
    const face = itemNode(spec, false); face.querySelector(".rs")?.remove(); face.removeAttribute("tabindex");
    const detail = item.action?.combo || item.action?.key || (item.widget === "player" ? `${item.params.source} · ${item.params.control}` :
      item.widget ? `${item.widget}${item.params?.source ? " · " + item.params.source : ""}` : item.action?.kind || item.type);
    const node = el("div", { class: "pal", tabindex: "0", role: "button", title: "Drag onto the Touch Bar, or click to add at the end",
      onclick: () => { if (!TB.justDragged && profile()) addButton(profile(), item); },
      onkeydown: (e) => { if (e.key === "Enter") profile() && addButton(profile(), item); } },
      el("span", { class: "pal-face" }, face), el("span", { class: "pal-label" }, label, el("small", { text: detail })));
    node.addEventListener("pointerdown", (e) => {
      if (!profile()) return;
      Drag.start(e, { source: "palette", strip: $("strip"), onDrop: (target) => {
        const pr = profile(); const b = clone(item); b.id = uid("b", new Set(pr.buttons.map((x) => x.id))); b.label ??= "";
        S.btn = placeButton(pr, b, -1, target); changed();
      } });
    });
    pal.append(node);
  }
  TB.scale = saved;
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
  const tabSlots = b.type === "widget" && (b.widget === "tabIcons" || b.widget === "tabPreviews");
  const autoW = tabSlots ? (b.widget === "tabIcons" ? 40 : 110) : measured;
  const out = el("output", { id: "insp-width-out", text: cur ? `${cur} pt` : `auto (~${autoW} pt)` });
  const range = el("input", { id: "insp-width", type: "range", min: "10", max: tabSlots ? "240" : "600", step: "1",
    value: cur ?? autoW, "aria-label": "Width in points",
    oninput: (e) => { const w = Number(e.target.value); setWidth(b, w); out.textContent = `${w} pt`; livePreview(); },
    onchange: () => changed() });
  return field(tabSlots ? "Width per tab" : "Width", el("div", { class: "row width-row" }, range, out,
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
    b.iconSize ? el("button", { class: "small ghost", text: "inherit", onclick: () => upd({ iconSize: null }) }) : null)));
  if (withColor) {
    const ic = eff(b, p, "iconColor");
    out.push(...field("Icon colour", el("div", { class: "row" },
      liveColor(ic, (v) => { b.iconColor = v; }, "Icon colour"),
      b.iconColor ? el("button", { class: "small ghost", text: "inherit", onclick: () => upd({ iconColor: null }) }) : el("span", { class: "muted", text: ic ? "inherited" : "white" }),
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
  capture: "Live thumbnails", formatTemplate: "Format", timeZone: "Time zone", locale: "Locale", disableMarquee: "No scrolling title",
  flip: "Flip up/down", units: "Units", autoResize: "Auto width", filter: "App filter (regex)", api_key: "API key", icon_type: "Icons",
  from: "From", to: "To", full: "Full rate", workTime: "Work (s)", restTime: "Break (s)", maxToShow: "Events shown" };
function claudeBox() {
  const box = el("div", { class: "full claude-box" }, el("span", { class: "muted", text: "Checking Claude Code…" }));
  api("/api/claude").then((st) => {
    const u = st.usage;
    const age = u?.updated ? Math.round((Date.now() / 1000 - u.updated) / 60) : null;
    box.replaceChildren(
      el("p", { class: "hint", text: "Usage comes from Claude Code's status line (5-hour and weekly plan limits, shared with the Claude app). " +
        "It updates whenever Claude Code refreshes its status line." }),
      el("div", { class: "row" },
        el("span", { class: st.connected ? "pill ok" : "pill warn", text: st.connected ? "Claude Code connected" : st.otherStatusLine ? "Claude Code has its own status line" : "Not connected" }),
        u ? el("span", { class: "pill", text: `last update ${age < 1 ? "just now" : age + " min ago"}` }) : null,
        st.otherStatusLine ? null : el("button", { class: "small", text: st.connected ? "Disconnect" : "Connect Claude Code", onclick: async () => {
          if (!st.connected && !(await confirmDialog("Connect Claude Code?", `TouchFlex will add a statusLine entry to ${st.settingsPath} (a backup is saved next to it). ` +
              "It stores only the 5-hour/weekly percentages and reset times for the Touch Bar.", "Connect"))) return;
          try { await api("/api/claude/connect", { method: "POST", body: { confirm: true, disconnect: st.connected } }); toast(st.connected ? "Disconnected" : "Connected: usage appears after Claude Code's next reply"); render(); }
          catch (e) { toast(e.message, true); }
        } })),
      ...(st.otherStatusLine ? [el("p", { class: "warnline", text: "Add this to your existing status line script so TouchFlex receives the data: pipe the same JSON into touchflex/claude_statusline.py." })] : []));
  }).catch(() => box.replaceChildren(el("span", { class: "muted", text: "Could not read Claude Code settings" })));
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
    const st = TB.sys.screenCapture;
    out.push(el("p", { class: "hint full", text: "Thumbnails are screenshots of the browser window, taken when a tab has been in front for ~1.5 s and cached per page. " +
      "Turn on capture to use them; tabs you have not looked at yet show their icon. Needs the macOS Screen Recording permission." }),
      el("div", { class: "full row" }, el("span", { class: st ? "pill ok" : "pill warn", text: st ? "Screen Recording allowed" : st === false ? "Screen Recording not allowed" : "Screen Recording: unknown" }),
        st ? null : el("button", { class: "small", text: "Ask for permission", onclick: async () => {
          try { const r = await api("/api/screen-capture", { method: "POST", body: {} }); TB.sys.screenCapture = r.allowed;
            toast(r.allowed ? "Screen Recording allowed" : "Approve TouchFlex's process in System Settings → Privacy & Security → Screen Recording, then restart TouchFlex"); render(); }
          catch (e) { toast(e.message, true); } } })));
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
  if (b.widget === "tabIcons" || b.widget === "tabPreviews") out.push(el("p", { class: "hint full", text:
    "Favicons come from the browser's own icon cache (Brave/Chrome/Edge/Vivaldi; Safari tabs get a letter tile). Tap a slot on the Touch Bar to switch to that tab. Needs the Automation permission for the browser." }));
  if (b.widget === "claudeUsage") out.push(claudeBox());
  if (b.widget === "nowPlaying" || b.widget === "player") {
    const src = (b.params || {}).source;
    const nojs = Object.entries(S.watch?.cards || {}).some(([k, v]) => k.includes("/youtube/") && v.nojs);
    if (src === "youtube" && nojs) out.push(el("p", { class: "warnline full", text:
      "Your browser's \u201cAllow JavaScript from Apple Events\u201d is off, so only the video title and thumbnail can be shown. Turn it on in Brave/Chrome: View \u203a Developer \u203a Allow JavaScript from Apple Events." }));
    out.push(el("p", { class: "hint full", text: src === "youtube"
      ? "YouTube: turn on the browser's \u201cAllow JavaScript from Apple Events\u201d (Brave/Chrome: View \u203a Developer; Safari: Settings \u203a Advanced \u203a Show features for web developers, then Develop menu). The first tap asks to let MTMR control the browser."
      : src === "spotify" ? "Uses Spotify's AppleScript; artwork comes from Spotify's image server. Spotify's AppleScript can't tell whether a song is liked, so the heart sends Spotify's own \u2325\u21e7B shortcut."
      : "Uses Apple Music's AppleScript; artwork and the heart (favourite) come from Music itself." }));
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
  out.push(...field("Position", select(it.align || "center", [["left", "Left (pinned)"], ["center", "Center (scrolls)"], ["right", "Right (pinned)"]], (v) => { updItem({ align: v }); b.align = v; })));
  if (CUSTOM_BUTTON_TYPES.has(it.type)) {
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
  const ta = el("textarea", { class: "raw-json", spellcheck: "false" }); ta.value = JSON.stringify(it, null, 2);
  out.push(el("label", { class: "full", text: "MTMR item JSON (matchAppId is added by TouchFlex; one you set here is combined with the profile's app match)" }),
    el("div", { class: "full" }, ta, el("div", { class: "row" }, el("button", { class: "small", text: "Save JSON", onclick: () => {
      try { const v = JSON.parse(ta.value); if (!v || typeof v !== "object" || Array.isArray(v)) throw new Error("must be one object"); upd({ item: v }); }
      catch (e) { toast(`Invalid JSON: ${e.message}`, true); } } }))));
  return out;
}
function renderInspector(p) {
  const box = $("inspector"); box.replaceChildren();
  const b = p.buttons[S.btn];
  $("insp-title").textContent = b ? describe(b) : "";
  if (!b) { box.append(el("p", { class: "muted", text: "Select a button in the strip, or add one from the palette." })); return; }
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
    f.append(...field("Position", select(b.align || "center", [["left", "Left (pinned)"], ["center", "Center (scrolls)"], ["right", "Right (pinned)"]], (v) => upd({ align: v }))));
    if (b.type === "widget") f.append(...widgetParamControls(b, upd));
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
  $("btn-presets").onclick = openPresets;
  $("tab-profiles").onclick = () => showSidebar("profiles");
  $("tab-apps").onclick = () => showSidebar("apps");
  $("apps-search").addEventListener("input", renderApps);
  $("apps-hide-menubar").addEventListener("change", renderApps);
  $("preset-search").addEventListener("input", renderPresets);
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
    loadApps(); pollSystem(); setInterval(pollSystem, 3000);
    setInterval(async () => { // live status (frontmost app, overrides) without clobbering edits
      try {
        const st = await api("/api/state");
        const sig = JSON.stringify([st.status, st.overrides, st.watch, st.state, st.lastError]);
        if (sig === S.pollSig) return;          // nothing changed: keep DOM (and focus) intact
        S.pollSig = sig; S.status = st.status; S.overrides = st.overrides; S.watch = st.watch; S.state = st.state; S.lastError = st.lastError;
        renderHeader(); renderList();
      } catch { /* server gone */ }
    }, 3000);
  } catch (e) { toast(`Cannot reach the TouchFlex server: ${e.message}`, true); }
}
main();
