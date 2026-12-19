"use strict";
// Touch Bar preview renderer + pointer-based drag / reorder / resize.
// Dimensions mirror MTMR 0.28: 1085 x 30 pt bar, 30 pt tall items, 15 pt
// white system font, 8 pt between pinned (left/right) items, 1 pt between
// items in the scrolling centre area (BasicView / ScrollViewItem), 32 pt dock
// icons, AppleScript buttons borderless (AppleScriptTouchBarItem).
/* global S, el, eff, api */

const TB = {
  W: 1085, H: 30, GAP_PINNED: 8, GAP_CENTER: 1, BEZEL: "#48484a",
  scale: 1,
  sys: { battery: null, tabs: {} },
  pngDpiCache: new Map(),
};

// MTMR preset item types that draw a system image (template, tinted white)
const PRESET_SF = { volumeDown: "speaker.wave.1.fill", volumeUp: "speaker.wave.3.fill", mute: "speaker.slash.fill",
  play: "playpause.fill", next: "forward.fill", previous: "backward.fill", brightnessUp: "sun.max.fill",
  brightnessDown: "sun.min.fill", illuminationUp: "light.max", illuminationDown: "light.min",
  dnd: "moon.fill", darkMode: "circle.lefthalf.filled", nightShift: "sun.haze.fill" };
const PRESET_TITLE = { escape: "esc", delete: "del", sleep: "☕️", displaySleep: "☕️", exitTouchbar: "exit" };
const WIDGET_SAMPLE = { cpu: "12%", network: "↓ 12 KB/s ↑ 3 KB/s", weather: "☁️ 12°", yandexWeather: "☁️ 12°", currency: "$1 = €0.92", pomodoro: "🍅" };
const DEMO_TABS = [["github.com", "GitHub"], ["youtube.com", "YouTube"], ["news.ycombinator.com", "Hacker News"],
  ["mail.google.com", "Inbox"], ["developer.apple.com", "Apple Developer"], ["wikipedia.org", "Wikipedia"]];

// ---------------------------------------------------------------- helpers
const pt = (v) => `${(v * TB.scale).toFixed(2)}px`;

function pngPointSize(b64) {
  // MTMR draws images at their *point* size = pixels * 72 / dpi (pHYs chunk).
  if (TB.pngDpiCache.has(b64)) return TB.pngDpiCache.get(b64);
  let res = null;
  try {
    const head = atob(b64.length > 400000 ? b64.slice(0, 400000 - (400000 % 4)) : b64); // pHYs can follow a large iCCP chunk
    if (head.startsWith("\x89PNG")) {
      const u32 = (i) => ((head.charCodeAt(i) << 24) | (head.charCodeAt(i + 1) << 16) | (head.charCodeAt(i + 2) << 8) | head.charCodeAt(i + 3)) >>> 0;
      const w = u32(16), h = u32(20);
      let ppm = 0;
      const i = head.indexOf("pHYs", 12);
      if (i > 0 && head.charCodeAt(i + 12) === 1) ppm = u32(i + 4);
      const dpi = ppm ? ppm * 0.0254 : 72;
      res = { w: (w * 72) / dpi, h: (h * 72) / dpi };
    }
  } catch { /* not base64 PNG */ }
  TB.pngDpiCache.set(b64, res);
  return res;
}

function imgNode(src, wPt, hPt, extraClass = "") {
  const sc = TB.scale; // scale at creation: images load after a re-render may have changed TB.scale
  const px = (v) => `${(v * sc).toFixed(2)}px`;
  const im = el("img", { class: `tb-img ${extraClass}`, alt: "", draggable: "false", src });
  if (wPt && hPt) { im.style.width = px(wPt); im.style.height = px(hPt); }
  else im.addEventListener("load", () => { im.style.width = px(im.naturalWidth / 2); im.style.height = px(im.naturalHeight / 2); });
  return im;
}

function sfNode(name, size, color) {
  const q = new URLSearchParams({ name, size: String(size || 15), color: color || "#ffffff" });
  return imgNode(`/api/render/sf?${q}`, null, null, "sf");
}

const tintCache = new Map();
function tintedImg(b64, color, wPt, hPt) {
  const im = imgNode(`data:image/png;base64,${b64}`, wPt, hPt);
  if (!color) return im;
  const key = b64.length + ":" + b64.slice(-40) + color;
  if (tintCache.has(key)) { im.src = tintCache.get(key); return im; }
  const src = new Image();
  src.onload = () => {
    const c = document.createElement("canvas"); c.width = src.naturalWidth; c.height = src.naturalHeight;
    const g = c.getContext("2d"); g.drawImage(src, 0, 0); g.globalCompositeOperation = "source-atop";
    g.fillStyle = color; g.fillRect(0, 0, c.width, c.height);
    const url = c.toDataURL("image/png"); tintCache.set(key, url); im.src = url;
  };
  src.src = `data:image/png;base64,${b64}`;
  return im;
}

function imageFromSource(src, size, color, tintImages) {
  if (!src) return null;
  if (src.systemName) return sfNode(src.systemName, size || 15, color);
  if (src.base64) {
    // MTMR scales every file/base64 image to fit a 24x24 pt box (Data.image -> resize),
    // up or down; TouchFlex pads custom-size icons so they keep `size` inside that box.
    const ps = pngPointSize(src.base64) || { w: 24, h: 24 };
    const box = size || 24;
    const k = box / Math.max(ps.w, ps.h);
    return tintedImg(src.base64, tintImages ? color : null, ps.w * k, ps.h * k);
  }
  if (src.filePath) return el("span", { class: "tb-text dim", text: "🖼" });
  return null;
}

// strftime-ish preview of MTMR timeButton formatTemplate (DateFormatter pattern)
function formatTime(tpl) {
  const d = new Date(); const p2 = (n) => String(n).padStart(2, "0");
  const map = { HH: p2(d.getHours()), H: String(d.getHours()), hh: p2(d.getHours() % 12 || 12), h: String(d.getHours() % 12 || 12),
    mm: p2(d.getMinutes()), ss: p2(d.getSeconds()), a: d.getHours() < 12 ? "AM" : "PM",
    EEEE: d.toLocaleDateString("en", { weekday: "long" }), EEE: d.toLocaleDateString("en", { weekday: "short" }),
    MMMM: d.toLocaleDateString("en", { month: "long" }), MMM: d.toLocaleDateString("en", { month: "short" }),
    MM: p2(d.getMonth() + 1), dd: p2(d.getDate()), d: String(d.getDate()), yyyy: String(d.getFullYear()) };
  return (tpl || "HH:mm").replace(/'([^']*)'|EEEE|EEE|MMMM|MMM|yyyy|HH|hh|mm|ss|MM|dd|H|h|a|d/g, (m, lit) => (lit !== undefined ? lit : map[m] ?? m));
}

// ---------------------------------------------------------------- item model
// Normalises a TouchFlex button (or raw MTMR item) into what MTMR will draw.
function itemSpec(b, p) {
  const size = eff(b, p, "iconSize");
  const color = eff(b, p, "iconColor");
  const scaleW = (w) => (w ? Math.max(10, Math.round(w * (eff({}, p, "widthScale") || 1))) : null);
  const spec = { width: null, bordered: true, bg: null, kids: [], kind: "button", align: b.align || "center" };
  const raw = b.type === "mtmr" ? b.item : null;
  const t = raw ? raw.type : b.type === "widget" ? b.widget : b.type;
  if (raw) {
    spec.width = typeof raw.width === "number" ? scaleW(raw.width) : null;
    spec.bordered = raw.bordered !== false;
    if (typeof raw.background === "string") spec.bg = raw.background.startsWith("#") ? raw.background : `#${raw.background}`;
    spec.align = raw.align || "center";
  } else {
    spec.width = scaleW(b.width);
    spec.bordered = b.bordered !== false;
    spec.bg = b.color || null;
  }
  const add = (n) => n && spec.kids.push(n);
  const text = (s, cls = "") => add(el("span", { class: `tb-text ${cls}`, text: s }));
  const rawImg = raw && raw.image ? raw.image : null;

  if (b.type === "button") {
    if (b.icon?.kind === "sf") add(sfNode(b.icon.value, size || 15, color || "#ffffff"));
    else if (b.icon?.kind === "png") add(imageFromSource({ base64: b.icon.value }, size, b.iconColor, true));
    const title = b.icon?.kind === "emoji" ? b.icon.value + (b.label ? " " + b.label : "") : b.label;
    if (title) text(title);
    return spec;
  }
  if (b.type === "scriptTitle" || t === "appleScriptTitledButton" || t === "shellScriptTitledButton") {
    spec.bordered = !!spec.bg; // MTMR forces AppleScript/shell buttons borderless
    if (raw) add(imageFromSource(rawImg, b.iconSize || size, b.iconColor, true));
    else if (b.icon) add(b.icon.kind === "sf" ? sfNode(b.icon.value, size || 15, color) : imageFromSource({ base64: b.icon.value }, size, b.iconColor, true));
    text(raw?.title || b.label || (t === "shellScriptTitledButton" || b.lang === "shell" ? "$ output" : "script output"), "live");
    return spec;
  }
  if (t === "volume" || t === "brightness") {
    spec.kind = "slider"; spec.bordered = false;
    spec.width = spec.width || 150;
    const knob = raw ? imageFromSource(rawImg, b.iconSize || size, b.iconColor, true)
      : b.icon ? (b.icon.kind === "sf" ? sfNode(b.icon.value, size || 15, color) : imageFromSource({ base64: b.icon.value }, size, b.iconColor, true)) : null;
    add(el("span", { class: "tb-slider" }, el("span", { class: "fill" }), knob ? el("span", { class: "knob custom" }, knob) : el("span", { class: "knob" })));
    return spec;
  }
  if (t === "dock") {
    spec.kind = "dock"; spec.bordered = false;
    const apps = (S.apps.running || []).slice(0, 14);
    const front = S.watch?.frontmost;
    for (const a of apps) add(el("span", { class: "dock-app", title: a.name },
      imgNode(`/api/appicon?bundle=${encodeURIComponent(a.bundleId)}`, 32, 32), a.bundleId === front ? el("span", { class: "dot wide" }) : el("span", { class: "dot" })));
    if (!apps.length) text("dock", "dim");
    spec.width = spec.width || Math.min(apps.length * 36 + 4, 400) || 120;
    return spec;
  }
  if (t === "timeline") {
    // drawn by the built-in MTMR (app/mtmr_scrubber.swift): elapsed, track + playhead, remaining
    spec.kind = "scrub"; spec.bordered = !!spec.bg;
    spec.width = spec.width || 320;
    const showTime = b.params?.showTime !== false;
    add(el("span", { class: "tb-scrub" },
      showTime ? el("span", { class: "t", text: "1:23" }) : null,
      el("span", { class: "track" }, el("span", { class: "fill" }), el("span", { class: "head" })),
      showTime ? el("span", { class: "t dim", text: "-2:14" }) : null));
    spec.note = "video timeline: drag to seek (sample position)";
    return spec;
  }
  if (t === "photoSlider") {
    spec.kind = "scrub"; spec.bordered = !!spec.bg;
    spec.width = spec.width || 220;
    add(el("span", { class: "tb-jogwrap" }, el("span", { class: "tb-jog" }), el("span", { class: "mark" }),
      el("span", { class: "chev l", text: "‹" }), el("span", { class: "chev r", text: "›" })));
    spec.note = "photo slider: drag to step through photos";
    return spec;
  }
  if (b.type === "widget" && typeof WIDGET_LOOK !== "undefined" && WIDGET_LOOK[t] && !["presetToggle", "player", "nowPlaying", "tabIcons", "tabPreviews", "claudeUsage"].includes(t)) {
    const caps = WIDGET_LOOK[t];
    spec.bg = caps.includes("color") ? b.color || null : null;
    const own = { time: false, dnd: false, darkMode: false, nightShift: false, music: false }[t];
    spec.bordered = b.border === "on" ? true : b.border === "off" ? false : own ?? true;
    if (spec.bg && b.border !== "off") spec.bordered = true;
    if (caps.includes("icon") && b.icon && b.icon.kind !== "emoji")
      add(b.icon.kind === "sf" ? sfNode(b.icon.value, size || 15, color || "#ffffff") : imageFromSource({ base64: b.icon.value }, size, b.iconColor, true));
    if (caps.includes("label") && (b.label || b.icon?.kind === "emoji")) {
      text(b.icon?.kind === "emoji" ? b.icon.value + (b.label ? " " + b.label : "") : b.label);
      return spec;
    }
    if (caps.includes("icon") && b.icon && t !== "time" && t !== "battery" && PRESET_SF[t] === undefined && !["escape", "delete", "sleep", "displaySleep", "exitTouchbar"].includes(t)) {
      text(WIDGET_SAMPLE[t] ?? t); return spec;
    }
  }
  if (t === "textSuggest") {
    const n = b.params?.slots || 3, w = spec.width || 120;
    spec.kind = "segs"; spec.bordered = false; spec.width = n * (w + 1);
    spec.segs = ["the", "they", "there", "then", "these"].slice(0, n).map((word) =>
      ({ w, bg: b.color || "#3a3a3c", kids: [el("span", { class: "tb-text dim-live", text: word })] }));
    spec.note = "sample suggestions (live ones follow what you type)";
    return spec;
  }
  if (t === "presetToggle") {
    const n = presetCount(p), k = editIndex(p);
    const numbered = !!b.params?.showNumber && n > 1;
    if (b.icon) add(b.icon.kind === "sf" ? sfNode(b.icon.value, size || 15, color) : imageFromSource({ base64: b.icon.value }, size, b.iconColor, true));
    else if (S.palette?.toggleIcon) add(imgNode(`data:image/png;base64,${S.palette.toggleIcon}`, 22.8, 24));
    if (numbered) text(`${k + 1}/${n}`);
    spec.width = spec.width || (numbered ? 72 : 44);
    return spec;
  }
  if (t === "tabIcons" || t === "tabPreviews") return tabSpec(b, p, spec, t);
  if (t === "nowPlaying") return nowPlayingSpec(b, p, spec);
  if (t === "claudeUsage") {
    const pr = b.params || {};
    const st = `${pr.style || "bars"}-${pr.show || "used"}`;
    spec.width = spec.width || (pr.style === "big" ? 260 : 320);
    spec.bordered = !!spec.bg;
    const d = cardData({ kind: "claudeUsage", width: spec.width, style: st });
    add(imgNode("/api/claudelogo", 24, 24));
    text(d ? d.text : "…", d && !d.live ? "dim" : "");
    return spec;
  }
  if (t === "player") {
    const pr = b.params || {};
    const icon = { playPause: "play.fill", like: "heart", next: "forward.end.fill", previous: "backward.end.fill",
      back10: "gobackward.10", forward10: "goforward.10" }[pr.control] || "play.fill";
    const tint = pr.source === "spotify" && pr.control === "like" ? "#1ed760" : color || "#ffffff";
    add(sfNode(pr.source === "spotify" && pr.control === "like" ? "heart.fill" : icon, size || 16, tint));
    spec.width = spec.width || (pr.control === "playPause" ? 56 : 44);
    return spec;
  }
  if (t === "timeButton" || t === "time") {
    if (!raw && b.type !== "widget") spec.bordered = b.bordered !== false;
    text(formatTime(raw ? raw.formatTemplate : b.params?.formatTemplate));
    return spec;
  }
  if (t === "battery") {
    const bt = TB.sys.battery;
    if (raw && rawImg) add(imageFromSource(rawImg, b.iconSize || size, b.iconColor, true));
    text(bt ? `${bt.state === "charging" ? "⚡️" : ""}${bt.percent}%` : "100%");
    return spec;
  }
  if (PRESET_SF[t]) { add(rawImg ? imageFromSource(rawImg, b.iconSize || size, b.iconColor, true) : sfNode(PRESET_SF[t], (raw ? b.iconSize : size) || 15, color)); return spec; }
  if (t === "group") { text(raw?.title || "group ▸"); return spec; }
  if (t === "staticButton") {
    add(imageFromSource(rawImg, b.iconSize || size, b.iconColor, true));
    if (raw.title) text(raw.title);
    return spec;
  }
  const sample = { escape: "esc", delete: "del", sleep: "☕️", displaySleep: "☕️", exitTouchbar: "exit", cpu: "12%",
    music: "♪ Now Playing", network: "↓ 12 KB/s ↑ 3 KB/s", weather: "☁️ 12°", yandexWeather: "☁️ 12°", currency: "$1 = €0.92",
    pomodoro: "🍅", inputsource: "ABC", upnext: "📅 Stand-up 10:00", swipe: "⇆ swipe gesture", close: "✕" };
  if (rawImg) add(imageFromSource(rawImg, b.iconSize || size, b.iconColor, true));
  const title = raw && typeof raw.title === "string" && raw.title ? raw.title : (rawImg && PRESET_TITLE[t] !== undefined ? "" : sample[t] ?? t);
  if (title) text(title);
  if (t === "swipe") { spec.kind = "swipe"; spec.bordered = false; }
  return spec;
}

// live card text from the agent (or a sample), fetched and cached for the preview
TB.cards = new Map();
function cardData(q) {
  const key = JSON.stringify(q);
  const hit = TB.cards.get(key);
  if (!hit || Date.now() - hit.at > 4000) {
    if (!hit?.pending) {
      TB.cards.set(key, { ...(hit || {}), pending: true, at: hit?.at || 0 });
      fetch(`/api/card?${new URLSearchParams(q)}`).then((r) => r.json()).then((d) => {
        const changed = JSON.stringify(hit?.data) !== JSON.stringify(d);
        TB.cards.set(key, { data: d, at: Date.now() });
        if (changed && typeof profile === "function" && profile()) renderStrip(profile());
      }).catch(() => TB.cards.set(key, { data: hit?.data, at: Date.now() }));
    }
  }
  return hit?.data || null;
}
function npLayout(width, showArt, showTime) {   // mirrors cards.np_layout
  const art = showArt ? 30 : 0;
  const time = showTime ? Math.min(220, Math.max(130, Math.floor(width * 0.46))) : 0;
  return [art, Math.max(60, width - art - time - 2), time];
}
function nowPlayingSpec(b, p, spec) {
  const pr = b.params || {};
  const source = pr.source || "spotify";
  const w = spec.width || 330;
  const [artW, titleW, timeW] = npLayout(w, pr.showArtwork !== false, pr.showTime !== false);
  const d = cardData({ kind: "nowPlaying", source, width: w });
  const tint = b.color || (d && d.tint) || { spotify: "#183d27", music: "#46141d", youtube: "#401313" }[source];
  const dim = !d || !d.live ? "dim-live" : "";
  spec.kind = "segs"; spec.bordered = true; spec.width = w;
  spec.segs = [];
  if (artW) spec.segs.push({ w: artW, bg: tint, kids: [d && d.art ? imgNode(d.art, 24, 24) : el("span", { class: "tb-text", text: "♪" })] });
  spec.segs.push({ w: titleW, bg: tint, kids: [el("span", { class: `tb-text ${dim}`, text: d ? d.title : "…" })] });
  if (timeW) spec.segs.push({ w: timeW, bg: tint, kids: [el("span", { class: `tb-text ${dim}`, text: d ? d.time : "" })] });
  spec.note = d && d.live ? "live from TouchFlex" : "sample (shows your track while something plays and TouchFlex is running)";
  return spec;
}

function tabSpec(b, p, spec, t) {
  const params = b.params || {};
  const browsers = p.fallback ? Object.keys(S.palette?.browsers || {}) : p.matchBundleIds.filter((x) => S.palette?.browsers?.[x]);
  const bid = browsers.find((x) => TB.sys.tabs[x]) || browsers[0];
  const snap = bid ? TB.sys.tabs[bid] : null;
  const max = params.maxTabs || 8;
  const tabs = snap ? snap.tabs.map((x) => [x.host, x.title]) : DEMO_TABS;
  const active = snap ? snap.active : 2;
  const preview = t === "tabPreviews";
  const showTitles = params.showTitles ?? preview;
  const chars = params.titleChars || 14;
  const slotW = spec.width || (preview ? 110 : 40);
  spec.kind = "tabs"; spec.slotWidth = slotW; spec.bordered = !!spec.bg;
  spec.slots = tabs.slice(0, max).map(([host, title], i) => {
    const n = i + 1;
    const kids = [];
    const fileKind = preview ? "preview" : "icon";
    if (snap && bid) kids.push(imgNode(`/api/tabslot?bundle=${encodeURIComponent(bid)}&kind=${fileKind}&n=${n}&t=${Math.floor(snap.at)}`, null, null, preview ? "thumb" : ""));
    else if (preview) kids.push(el("span", { class: "thumb-demo", style: `width:${pt(38)};height:${pt(24)}`, text: host[0].toUpperCase() }));
    else kids.push(el("span", { class: "letter-demo", style: `width:${pt(18)};height:${pt(18)}`, text: host[0].toUpperCase() }));
    if (showTitles) kids.push(el("span", { class: "tb-text", text: title.length > chars ? title.slice(0, chars) + "…" : title }));
    return { kids, active: n === active };
  });
  spec.width = spec.slots.length * (slotW + 1);
  spec.note = snap ? `live tabs from ${bid}` : "sample tabs (open the browser with TouchFlex running to see yours)";
  if (params.swapWhileTyping) spec.note += ` · swaps for ${params.suggestSlots || 3} suggestions while you type`;
  return spec;
}

// ---------------------------------------------------------------- placement
// Mirrors compiler.button_zones / schema.default_scroll: every element is
// "fixed" (MTMR's pinned left/right groups) or "scrollable" (the scrolling
// middle area). Fixed middle elements pin next to the scroll area.
const RAW_BUTTON_TYPES = new Set(["staticButton", "escape", "delete", "brightnessDown", "brightnessUp", "volumeDown", "volumeUp",
  "mute", "play", "next", "previous", "illuminationUp", "illuminationDown", "sleep", "displaySleep", "exitTouchbar", "close",
  "dnd", "darkMode", "nightShift", "swipe"]);
const BUTTON_LIKE_WIDGETS = new Set(["escape", "exitTouchbar", "sleep", "displaySleep", "delete", "dnd", "darkMode", "nightShift", "player"]);
function elementKind(b) {
  if (b.type === "button") return "button";
  if (b.type === "widget") return BUTTON_LIKE_WIDGETS.has(b.widget) ? "button" : "widget";
  if (b.type === "mtmr") return RAW_BUTTON_TYPES.has(b.item?.type) ? "button" : "widget";
  return "widget";
}
function elementAlign(b) {
  const a = b.type === "mtmr" ? b.item?.align : b.align;
  return a === "left" || a === "right" ? a : "center";
}
function defaultScroll(b) {
  if (elementAlign(b) !== "center") return "fixed";
  return elementKind(b) === "button" ? "fixed" : "scrollable";
}
const scrollOf = (b) => b.scroll || defaultScroll(b);
function barZones(p) {
  const lay = S.layout?.[p.id];
  const pinMiddle = !(lay?.presets?.[editIndex(p)] ?? lay?.overflow);
  const scrolls = p.buttons.map((b) => scrollOf(b) === "scrollable" || (elementAlign(b) === "center" && !pinMiddle));
  const last = scrolls.lastIndexOf(true);
  return p.buttons.map((b, i) => {
    const a = elementAlign(b);
    if (scrolls[i]) return "center";
    if (a !== "center") return a;
    return last >= 0 && last < i ? "right" : "left";
  });
}

// ---------------------------------------------------------------- render
function renderBar(container, p, opts) {
  const { selected, onSelect } = opts;
  container.replaceChildren();
  const box = container.parentElement, cs = getComputedStyle(box);
  const pad = (parseFloat(cs.paddingLeft) || 0) + (parseFloat(cs.paddingRight) || 0);
  const avail = ((box.clientWidth || 900) - pad) - 16; // room for the selection ring
  TB.scale = Math.max(0.5, Math.min(1.6, avail / TB.W));
  container.style.width = pt(TB.W);
  container.style.height = pt(TB.H + 8);
  const zones = { left: el("div", { class: "tbz left" }), center: el("div", { class: "tbz center" }), right: el("div", { class: "tbz right" }) };
  zones.left.style.gap = zones.right.style.gap = pt(TB.GAP_PINNED);
  zones.center.style.gap = pt(TB.GAP_CENTER);
  let total = 0;
  const where = barZones(p);
  p.buttons.forEach((b, i) => {
    const spec = itemSpec(b, p);
    const node = itemNode(spec, i === selected);
    node.dataset.index = i;
    const z = where[i];
    node.classList.add(z === "center" ? "is-scroll" : "is-fixed");
    node.addEventListener("click", (e) => { if (!TB.justDragged) onSelect(i, e); });
    zones[z].append(node);
    total += (spec.width || 50) + (z === "center" ? TB.GAP_CENTER : TB.GAP_PINNED);
  });
  container.append(zones.left, zones.center, zones.right);
  // measure real widths after layout
  requestAnimationFrame(() => {
    let w = 0; container.querySelectorAll(".tbi").forEach((n) => { w += n.getBoundingClientRect().width / TB.scale; });
    opts.onMeasure?.(Math.round(w + 8 * 2), container.querySelector(".tbz.center").scrollWidth > container.querySelector(".tbz.center").clientWidth + 2);
  });
  return total;
}

function itemNode(spec, selected) {
  const cls = ["tbi", `k-${spec.kind}`, spec.bordered ? "bordered" : "plain", selected ? "selected" : ""].join(" ");
  const node = el("div", { class: cls, tabindex: "0", role: "button" });
  node.style.height = pt(TB.H);
  node.style.fontSize = pt(15);
  if (spec.bg) { node.style.background = spec.bg; node.classList.add("bordered"); }
  if (spec.bgImage) { node.style.backgroundImage = `url("${spec.bgImage}")`; node.style.backgroundSize = "100% 100%"; node.style.backgroundRepeat = "no-repeat"; }
  if (spec.kind === "segs") {
    node.classList.remove("bordered");
    node.style.gap = pt(1);
    for (const sg of spec.segs) {
      const seg = el("span", { class: "tab-slot bordered" }, ...sg.kids);
      seg.style.width = pt(sg.w); seg.style.height = pt(TB.H); seg.style.background = sg.bg;
      node.append(seg);
    }
    node.title = spec.note;
  } else if (spec.kind === "tabs") {
    node.classList.remove("bordered");
    node.style.gap = pt(1);
    for (const s of spec.slots) {
      const slot = el("span", { class: `tab-slot ${spec.bg || spec.bordered ? "bordered" : ""} ${s.active ? "active" : ""}` }, ...s.kids);
      slot.style.width = pt(spec.slotWidth); slot.style.height = pt(TB.H);
      if (spec.bg) slot.style.background = spec.bg;
      node.append(slot);
    }
    node.title = spec.note;
  } else {
    if (spec.width) node.style.width = pt(spec.width);
    else node.style.padding = `0 ${pt(10)}`;
    const inner = el("span", { class: "tbi-inner" }, ...spec.kids);
    inner.style.gap = pt(4);
    node.append(inner);
  }
  node.append(el("span", { class: "rs", title: "Drag to resize · double-click for auto width" }));
  return node;
}

// ---------------------------------------------------------------- drag engine
// One pointer-based engine for: reordering strip items, moving them between
// left / centre / right, dragging palette items in, and resizing widths.
const Drag = {
  start(e, { source, label, onDrop, strip }) {
    if (e.button !== 0) return;
    const sx = e.clientX, sy = e.clientY;
    let active = false, ghost = null, marker = null, target = null;
    const srcNode = e.currentTarget;
    const move = (ev) => {
      if (!active) {
        if (Math.hypot(ev.clientX - sx, ev.clientY - sy) < 4) return;
        active = true;
        ghost = srcNode.cloneNode(true); ghost.classList.add("drag-ghost");
        ghost.querySelector(".rs")?.remove();
        const r = srcNode.getBoundingClientRect();
        ghost.style.width = `${r.width}px`; ghost.style.height = `${r.height}px`;
        document.body.append(ghost);
        marker = el("div", { class: "drop-marker" }); strip.append(marker);
        if (source === "strip") srcNode.classList.add("dragging");
        document.body.classList.add("is-dragging");
      }
      ghost.style.transform = `translate(${ev.clientX - 20}px, ${ev.clientY - 14}px)`;
      target = Drag.hitTest(strip, ev.clientX, ev.clientY, source === "strip" ? Number(srcNode.dataset.index) : -1);
      if (target) {
        marker.style.display = "block";
        marker.style.left = `${target.x - strip.getBoundingClientRect().left - 2}px`;
        marker.dataset.zone = target.zone;
      } else marker.style.display = "none";
    };
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      window.removeEventListener("keydown", esc);
      document.body.classList.remove("is-dragging");
      ghost?.remove(); marker?.remove(); srcNode.classList.remove("dragging");
      if (active) {
        TB.justDragged = true; setTimeout(() => (TB.justDragged = false), 50);
        if (target) onDrop(target);
      }
    };
    const esc = (ev) => { if (ev.key === "Escape") { target = null; up(); } };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    window.addEventListener("keydown", esc);
  },

  // Where would a drop at (x, y) go? Returns {zone, beforeIndex|null, x}
  hitTest(strip, x, y, dragging) {
    const sr = strip.getBoundingClientRect();
    if (y < sr.top - 40 || y > sr.bottom + 40 || x < sr.left - 20 || x > sr.right + 20) return null;
    const [L, C, R] = ["left", "center", "right"].map((n) => strip.querySelector(`.tbz.${n}`));
    const itemsOf = (z) => [...z.querySelectorAll(":scope > .tbi")].filter((n) => Number(n.dataset.index) !== dragging);
    const rightEdge = (z) => { const it = itemsOf(z); return it.length ? it[it.length - 1].getBoundingClientRect().right : z.getBoundingClientRect().left; };
    // The empty space in the centre is split halfway between the last centre
    // item and the right (pinned) group, so the right zone is easy to hit.
    const lEnd = rightEdge(L);
    const cEnd = Math.max(rightEdge(C), lEnd);
    const rStart = R.getBoundingClientRect().left;
    let zone;
    if (x <= lEnd + 6 && itemsOf(L).length) zone = "left";
    else if (x >= (cEnd + rStart) / 2) zone = "right";
    else zone = x < lEnd + 14 && !itemsOf(C).length && !itemsOf(L).length ? "left" : "center";
    const zoneEl = { left: L, center: C, right: R }[zone];
    const items = itemsOf(zoneEl);
    for (const n of items) {
      const r = n.getBoundingClientRect();
      if (x < r.left + r.width / 2) return { zone, beforeIndex: Number(n.dataset.index), x: r.left - 3 };
    }
    const last = items[items.length - 1];
    const zr = zoneEl.getBoundingClientRect();
    const mx = last ? last.getBoundingClientRect().right + 1 : zone === "right" ? zr.right - 6 : zr.left + 1;
    return { zone, beforeIndex: null, x: mx };
  },

  resize(e, { startWidth, onLive, onDone, onReset }) {
    e.stopPropagation(); e.preventDefault();
    const sx = e.clientX;
    let w = startWidth;
    const move = (ev) => { w = Math.max(10, Math.min(1000, Math.round(startWidth + (ev.clientX - sx) / TB.scale))); onLive(w); };
    const up = () => {
      window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up);
      document.body.classList.remove("is-resizing");
      TB.justDragged = true; setTimeout(() => (TB.justDragged = false), 50);
      if (w !== startWidth) onDone(w);
    };
    document.body.classList.add("is-resizing");
    window.addEventListener("pointermove", move); window.addEventListener("pointerup", up);
    e.target.addEventListener("dblclick", (ev) => { ev.stopPropagation(); onReset(); }, { once: true });
  },
};

// Move/insert a button so it lands in `zone` before `beforeIndex` (array index) or at the zone's end.
// Dropping into the middle makes an element scrollable; onto the left/right group makes it fixed there.
function placeButton(p, button, fromIndex, target) {
  if (fromIndex >= 0) p.buttons.splice(fromIndex, 1);
  let before = target.beforeIndex;
  if (before !== null && fromIndex >= 0 && fromIndex < before) before -= 1;
  const where = barZones(p);
  let at;
  if (before !== null) at = before;
  else {
    const lastInZone = where.lastIndexOf(target.zone);
    if (lastInZone >= 0) at = lastInZone + 1;
    else {
      // empty zone: keep array order left < center < right
      const order = { left: 0, center: 1, right: 2 };
      at = where.findIndex((z) => order[z] > order[target.zone]);
      if (at < 0) at = p.buttons.length;
    }
  }
  button.align = target.zone;
  button.scroll = target.zone === "center" ? "scrollable" : "fixed";
  if (button.type === "mtmr") button.item = { ...button.item, align: target.zone };
  p.buttons.splice(at, 0, button);
  return at;
}

function currentWidth(b, p) {
  if (b.type === "mtmr") return typeof b.item.width === "number" ? b.item.width : null;
  return b.width ?? null;
}
