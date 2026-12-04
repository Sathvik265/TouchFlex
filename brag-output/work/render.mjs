// Drive comp.html in headless Chrome over CDP. Every frame is render(t), then a screenshot.
// usage: node render.mjs <wsUrl> stills <outDir> t1 t2 ...   |   node render.mjs <wsUrl> frames <outDir> [fps]
import fs from 'node:fs';
import path from 'node:path';
const [wsUrl, mode, outDir, ...rest] = process.argv.slice(2);
fs.mkdirSync(outDir, { recursive: true });
const ws = new WebSocket(wsUrl);
let id = 0; const pending = new Map();
ws.onmessage = (m) => { const d = JSON.parse(m.data); if (d.id && pending.has(d.id)) { pending.get(d.id)(d); pending.delete(d.id); } };
await new Promise(r => ws.onopen = r);
const send = (method, params = {}, sessionId) => new Promise((res, rej) => {
  const i = ++id; pending.set(i, d => d.error ? rej(new Error(method + ': ' + JSON.stringify(d.error))) : res(d.result));
  ws.send(JSON.stringify({ id: i, method, params, sessionId }));
});
const { targetId } = await send('Target.createTarget', { url: 'about:blank' });
const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true });
const s = (m, p) => send(m, p, sessionId);
await s('Emulation.setDeviceMetricsOverride', { width: 1920, height: 1080, deviceScaleFactor: 1, mobile: false });
await s('Page.enable');
const loaded = new Promise(r => { const prev = ws.onmessage; ws.onmessage = (m) => { prev(m); const d = JSON.parse(m.data); if (d.method === 'Page.loadEventFired') r(); }; });
await s('Page.navigate', { url: 'file://' + path.resolve(path.dirname(new URL(import.meta.url).pathname), 'comp.html') });
await loaded;
const js = async (expr) => { const r = await s('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails).slice(0, 600)); return r.result.value; };
await js('window.ready');
const errs = await js('(window.__errs||[]).length');
async function frame(t, file, fmt = 'png') {
  await js(`render(${t}); new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))`);
  const { data } = await s('Page.captureScreenshot', fmt === 'jpeg' ? { format: 'jpeg', quality: 95 } : { format: 'png' });
  fs.writeFileSync(file, Buffer.from(data, 'base64'));
}
if (mode === 'stills') {
  for (const t of rest.map(Number)) await frame(t, `${outDir}/t${t.toFixed(2)}.png`);
} else {
  const fps = Number(rest[0] || 30); const dur = await js('window.DUR'); const n = Math.round(dur * fps);
  for (let f = 0; f < n; f++) { await frame(f / fps, `${outDir}/${String(f).padStart(4, '0')}.jpg`, 'jpeg'); if (f % 60 === 0) console.log('frame', f, '/', n); }
}
console.log('done', errs);
ws.close();
