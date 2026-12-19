// TouchFlex Tab Previews: the browser-side half of the Touch Bar's tab previews.
//
// Safari's own Touch Bar shows tab thumbnails without the Screen Recording
// permission because Safari snapshots its own pages. This extension does the
// same from inside the browser (tabs.captureVisibleTab) and hands a small JPEG
// to the TouchFlex app on this Mac (127.0.0.1 only; nothing leaves the Mac).
//
// Cheap by design: it does nothing until a tab is switched to or finishes
// loading, waits until the tab has been in front for SETTLE_MS, asks TouchFlex
// first whether a thumbnail is wanted (a tab-preview widget exists, the Mac is
// awake, the cached one is stale) and only then captures. No timers run while
// you browse a page, and private windows are never captured.
const api = globalThis.browser ?? globalThis.chrome;
const SERVER = "http://127.0.0.1:8765/api/tab-thumb";
const SETTLE_MS = 1500;      // the tab must stay in front this long
const HEIGHT = 120;          // px sent to TouchFlex; it scales further for the Touch Bar
const OFF_MS = 60000;        // back-off when TouchFlex is not running or wants nothing
let timer = null;
let offUntil = 0;

function schedule() {
  if (Date.now() < offUntil) return;
  clearTimeout(timer);
  timer = setTimeout(() => { timer = null; capture().catch(() => {}); }, SETTLE_MS);
}

async function post(body) {
  const r = await fetch(SERVER, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-TouchFlex": "1" },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(String(r.status));
  return r.json();
}

async function shrink(dataUrl) {
  const blob = await (await fetch(dataUrl)).blob();
  const bmp = await createImageBitmap(blob);
  const h = Math.min(HEIGHT, bmp.height);
  const w = Math.max(1, Math.round(bmp.width * h / bmp.height));
  const canvas = new OffscreenCanvas(w, h);
  const ctx = canvas.getContext("2d");
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(bmp, 0, 0, w, h);
  bmp.close();
  const out = new Uint8Array(await (await canvas.convertToBlob({ type: "image/jpeg", quality: 0.8 })).arrayBuffer());
  let s = "";
  for (let i = 0; i < out.length; i += 0x8000) s += String.fromCharCode.apply(null, out.subarray(i, i + 0x8000));
  return btoa(s);
}

async function capture() {
  const [tab] = await api.tabs.query({ active: true, lastFocusedWindow: true });
  if (!tab || tab.incognito || tab.status !== "complete" || !/^https?:\/\//.test(tab.url || "")) return;
  let ask;
  try {
    ask = await post({ url: tab.url });
  } catch (e) {
    offUntil = Date.now() + OFF_MS;  // TouchFlex is not running
    return;
  }
  if (!ask.want) { offUntil = Date.now() + OFF_MS; return; }
  if (ask.fresh) return;
  // still the same tab in front?
  const [now] = await api.tabs.query({ active: true, lastFocusedWindow: true });
  if (!now || now.id !== tab.id || now.url !== tab.url) return;
  const shot = await api.tabs.captureVisibleTab(tab.windowId, { format: "jpeg", quality: 80 });
  await post({ url: tab.url, image: await shrink(shot) });
}

api.tabs.onActivated.addListener(schedule);
api.tabs.onUpdated.addListener((id, change, tab) => {
  if (change.status === "complete" && tab.active) schedule();
});
api.windows.onFocusChanged.addListener((id) => {
  if (id !== api.windows.WINDOW_ID_NONE) schedule();
});
// the tab in front when the browser starts (or the extension is turned on)
api.runtime.onStartup.addListener(schedule);
api.runtime.onInstalled.addListener(schedule);
