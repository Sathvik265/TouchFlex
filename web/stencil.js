// Stencil display face, drawn as SVG strokes. Each glyph is polylines on a
// 4 × 6 grid ("x,y x,y|…"), y down, baseline at 6; chamfers are 45°. The
// bridges are cut where strokes meet at a sharp corner or land on another
// stroke. Ported from the Stencil Labs template (MIT, Kedhareswer Naidu).
(function () {
  "use strict";
  const GLYPHS = {
    A: "0,6 0,1.5 1.5,0 2.5,0 4,1.5 4,6|0,3.6 4,3.6", B: "0,0 3,0 4,1 4,2 3,3|0,3 3,3 4,4 4,5 3,6 0,6 0,0",
    C: "4,0 1,0 0,1 0,5 1,6 4,6", D: "0,0 0,6 3,6 4,5 4,1 3,0 0,0", E: "4,0 0,0 0,6 4,6|0,3 3,3", F: "4,0 0,0 0,6|0,3 3,3",
    G: "4,0 1,0 0,1 0,5 1,6 4,6 4,3 2,3", H: "0,0 0,6|4,0 4,6|0,3 4,3", I: "0.5,0 3.5,0|2,0 2,6|0.5,6 3.5,6",
    J: "1,0 4,0 4,5 3,6 1,6 0,5", K: "0,0 0,6|0,3 1.5,3 4,0|1.5,3 4,6", L: "0,0 0,6 4,6", M: "0,6 0,1 1,0 3,0 4,1 4,6|2,0 2,3.6",
    N: "0,6 0,0 4,6 4,0", O: "1,0 3,0 4,1 4,5 3,6 1,6 0,5 0,1 1,0", P: "0,6 0,0 3,0 4,1 4,2 3,3 0,3",
    Q: "1,0 3,0 4,1 4,5 3,6 1,6 0,5 0,1 1,0|2.6,4.6 4,6", R: "0,6 0,0 3,0 4,1 4,2 3,3 0,3|2,3 4,6",
    S: "4,0 1,0 0,1 0,2 1,3 3,3 4,4 4,5 3,6 0,6", T: "0,0 4,0|2,0 2,6", U: "0,0 0,5 1,6 3,6 4,5 4,0", V: "0,0 0,3.5 2,6 4,3.5 4,0",
    W: "0,0 0,5 1,6 3,6 4,5 4,0|2,6 2,2.4", X: "0,0 4,6|4,0 0,6", Y: "0,0 2,3 4,0|2,3 2,6", Z: "0,0 4,0 0,6 4,6",
    0: "1,0 3,0 4,1 4,5 3,6 1,6 0,5 0,1 1,0", 1: "0.5,1.5 2,0 2,6|0.5,6 3.5,6", 2: "0,1 1,0 3,0 4,1 4,2 0,6 4,6",
    3: "0,0 4,0 2,2.6 3,2.6 4,3.6 4,5 3,6 0,6", 4: "3,6 3,0 0,4 4,4", 5: "4,0 0,0 0,2.6 3,2.6 4,3.6 4,5 3,6 0,6",
    6: "3.5,0 1,0 0,1 0,5 1,6 3,6 4,5 4,3.6 3,2.6 0,2.6", 7: "0,0 4,0 1.5,6",
    8: "1,0 3,0 4,1 4,2 3,3 1,3 0,2 0,1 1,0|1,3 3,3 4,4 4,5 3,6 1,6 0,5 0,4 1,3", 9: "0.5,6 3,6 4,5 4,1 3,0 1,0 0,1 0,2.4 1,3.4 4,3.4",
    ".": "1.6,5.4 2.4,5.4", ",": "2,5.2 1.4,6.6", "-": "0.6,3.2 3.4,3.2", "/": "0.4,6 3.6,0", ":": "1.6,1.8 2.4,1.8|1.6,5.4 2.4,5.4",
    "!": "2,0 2,3.8|1.6,5.4 2.4,5.4", "?": "0,1 1,0 3,0 4,1 4,2 2,3.6 2,4.2|1.6,5.4 2.4,5.4", "'": "2,0 2,1.8",
    "&": "4,6 0.6,2.4 0.6,1 1.6,0 2.6,0 3.4,1 3.4,1.8 0,4.2 0,5 1,6 2.4,6 4,3.4", "+": "2,1.4 2,4.6|0.4,3 3.6,3",
    "#": "1.3,0.5 1.3,5.5|2.7,0.5 2.7,5.5|0,2 4,2|0,4 4,4",
  };
  const NARROW = { I: 4, ".": 2.4, ",": 2.4, ":": 2.4, "!": 2.4, "'": 2.4, 1: 4 };
  const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  const parse = (s) => s.split("|").map((pl) => pl.trim().split(/\s+/).map((p) => p.split(",").map(Number)));

  function layout(text, tracking = 1.25, space = 2.6) {
    const lines = []; let x = 0; let first = true;
    for (const raw of String(text).toUpperCase()) {
      const g = GLYPHS[raw];
      if (!first) x += tracking;
      first = false;
      if (!g) { x += space; continue; }
      const w = NARROW[raw] ?? 4; const shift = w < 4 ? -(4 - w) / 2 : 0;
      for (const pl of parse(g)) lines.push(pl.map(([px, py]) => [px + x + shift, py]));
      x += w;
    }
    return { lines, width: Math.max(0, x) };
  }
  function distToSeg(p, a, b) {
    const dx = b[0] - a[0], dy = b[1] - a[1], l2 = dx * dx + dy * dy;
    const t = l2 ? clamp(((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2, 0, 1) : 0;
    return Math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy));
  }
  function unit(a, b) { const l = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1; return [(b[0] - a[0]) / l, (b[1] - a[1]) / l]; }
  const same = (a, b) => Math.abs(a[0] - b[0]) < 1e-6 && Math.abs(a[1] - b[1]) < 1e-6;

  function stencilize(lines, sw, gap) {
    const half = sw / 2;
    const sharp = (a, b, c) => { const u = unit(a, b), v = unit(b, c); return u[0] * v[0] + u[1] * v[1] < 0.34; };
    const meet = (p, li) => {
      let res = "";
      lines.forEach((other, oi) => {
        if (oi === li || res === "cut" || other.length < 2) return;
        if (same(p, other[0]) || same(p, other[other.length - 1])) { if (!res) res = oi < li ? "cut" : "own"; return; }
        for (let i = 0; i < other.length - 1; i++) if (distToSeg(p, other[i], other[i + 1]) < 1e-3) res = "cut";
      });
      return res;
    };
    const out = [];
    lines.forEach((pl, li) => {
      if (pl.length < 2) return;
      let pts = pl, head = meet(pl[0], li), tail = meet(pl[pl.length - 1], li);
      if (pl.length > 2 && same(pl[0], pl[pl.length - 1])) {
        const ring = pl.slice(0, -1), n = ring.length;
        const k = ring.findIndex((p, i) => sharp(ring[(i - 1 + n) % n], p, ring[(i + 1) % n]));
        if (k < 0) { out.push({ pts: ring, closed: true }); return; }
        pts = [...ring.slice(k), ...ring.slice(0, k), ring[k]]; head = "own"; tail = "cut";
      }
      const pieces = []; let cur = [pts[0]]; let h = head;
      for (let i = 1; i < pts.length; i++) {
        cur.push(pts[i]);
        if (i < pts.length - 1 && sharp(pts[i - 1], pts[i], pts[i + 1])) { pieces.push({ pts: cur, head: h, tail: "cut" }); cur = [pts[i]]; h = "own"; }
      }
      pieces.push({ pts: cur, head: h, tail });
      for (const pc of pieces) {
        const p = pc.pts.map((q) => [q[0], q[1]]), n = p.length;
        const d0 = unit(p[0], p[1]), d1 = unit(p[n - 2], p[n - 1]);
        const back = pc.head === "own" ? -half : pc.head === "cut" ? half + gap : 0;
        const fwd = pc.tail === "own" ? -half : pc.tail === "cut" ? half + gap : 0;
        p[0] = [p[0][0] + d0[0] * back, p[0][1] + d0[1] * back];
        p[n - 1] = [p[n - 1][0] - d1[0] * fwd, p[n - 1][1] - d1[1] * fwd];
        out.push({ pts: p, closed: false });
      }
    });
    return out;
  }
  const r3 = (v) => Math.round(v * 1000) / 1000;
  const pathOf = (s) => s.pts.map((p, i) => (i ? "L" : "M") + r3(p[0]) + " " + r3(p[1])).join("") + (s.closed ? "Z" : "");
  const NS = "http://www.w3.org/2000/svg";

  function svg(d, width, sw, label) {
    const h = sw / 2;
    const s = document.createElementNS(NS, "svg");
    s.setAttribute("class", "sl-stencil");
    s.setAttribute("viewBox", [-h, -h, width + sw, 6 + sw].map((v) => Math.round(v * 100) / 100).join(" "));
    if (label) { s.setAttribute("role", "img"); s.setAttribute("aria-label", label); } else s.setAttribute("aria-hidden", "true");
    const p = document.createElementNS(NS, "path");
    p.setAttribute("d", d); p.setAttribute("stroke-width", String(sw));
    s.append(p);
    return s;
  }
  // Stencil text: bridges cut.
  function make(text, { sw = 1, gap = 0.34, tracking = 1.3, label } = {}) {
    const l = layout(text, tracking);
    return svg(stencilize(l.lines, sw, gap).map(pathOf).join(""), l.width, sw, label);
  }
  // Heavy text: one solid stroke per polyline (the footer wordmark).
  function heavy(text, sw = 1.55) {
    const l = layout(text, 1.4);
    const s = svg(l.lines.map((pl) => pathOf({ pts: pl, closed: false })).join(""), l.width, sw);
    s.style.setProperty("--thin", String(sw * 0.42));
    return s;
  }
  // Fill every [data-stencil] element.
  function hydrate(root = document) {
    root.querySelectorAll("[data-stencil]").forEach((n) => {
      const t = n.dataset.stencil;
      if (n.dataset.drawn === t) return;
      n.dataset.drawn = t;
      n.replaceChildren(make(t, { sw: Number(n.dataset.sw) || 1, gap: Number(n.dataset.gap) || 0.34 }));
    });
  }
  window.Stencil = { make, heavy, hydrate, layout };
})();
