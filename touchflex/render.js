// AppKit renderer for TouchFlex (run with: osascript -l JavaScript render.js '<json jobs>').
// Every output PNG is 2x pixels with 144 dpi metadata, so NSImage (and MTMR)
// treats it as the requested point size and it is sharp on the Touch Bar.
// Jobs (JSON array):
//   {"op":"sf","name":"play.fill","pt":15,"color":"ffffff","out":"..."}
//   {"op":"tint","in":"...png","color":"ff8800","out":"..."}          recolour an image (keeps alpha)
//   {"op":"letter","text":"Y","pt":18,"bg":"c4302b","out":"..."}      rounded tile with a letter
//   {"op":"app","path":"/Applications/X.app","pt":32,"out":"..."}      app icon from Finder
//   {"op":"ring","in":"...png","color":"ffffff","out":"..."}          highlight ring (active tab)
// Prints one line per job: "ok WxH" or "fail <reason>".
ObjC.import('AppKit');

function rgb(hex, a) {
  var c = parseInt(hex, 16);
  return $.NSColor.colorWithSRGBRedGreenBlueAlpha(((c >> 16) & 255) / 255, ((c >> 8) & 255) / 255, (c & 255) / 255, a === undefined ? 1 : a);
}
function canvas(w, h, draw) {
  var rep = $.NSBitmapImageRep.alloc.initWithBitmapDataPlanesPixelsWidePixelsHighBitsPerSampleSamplesPerPixelHasAlphaIsPlanarColorSpaceNameBytesPerRowBitsPerPixel(
    $(), Math.max(1, Math.ceil(w * 2)), Math.max(1, Math.ceil(h * 2)), 8, 4, true, false, $.NSDeviceRGBColorSpace, 0, 0);
  rep.setSize($.NSMakeSize(w, h));
  $.NSGraphicsContext.saveGraphicsState;
  $.NSGraphicsContext.setCurrentContext($.NSGraphicsContext.graphicsContextWithBitmapImageRep(rep));
  draw($.NSMakeRect(0, 0, w, h));
  $.NSGraphicsContext.restoreGraphicsState;
  return rep;
}
function save(rep, out) {
  rep.representationUsingTypeProperties($.NSBitmapImageFileTypePNG, $()).writeToFileAtomically(out, true);
  return "ok " + Math.round(rep.size.width) + "x" + Math.round(rep.size.height);
}
function loadImage(path) {
  var img = $.NSImage.alloc.initWithContentsOfFile(path);
  return img.isNil() ? null : img;
}
function job(j) {
  if (j.op === "sf") {
    var img = $.NSImage.imageWithSystemSymbolNameAccessibilityDescription(j.name, $());
    if (img.isNil()) return "fail missing";
    img = img.imageWithSymbolConfiguration($.NSImageSymbolConfiguration.configurationWithPointSizeWeight(j.pt, 0));
    var s = img.size;
    // MTMR scales every file/base64 image to fit a 24x24 pt box; drawing the symbol centred on a
    // 24 pt canvas makes MTMR show it at exactly its own size.
    var C = j.canvas || 0, cw = C || s.width, ch = C || s.height;
    var f = Math.min(1, cw / s.width, ch / s.height), dw = s.width * f, dh = s.height * f;
    return save(canvas(cw, ch, function (r) {
      var d = $.NSMakeRect((cw - dw) / 2, (ch - dh) / 2, dw, dh);
      img.drawInRectFromRectOperationFraction(d, $.NSZeroRect, $.NSCompositingOperationSourceOver, 1.0);
      rgb(j.color).set; $.NSRectFillUsingOperation(d, $.NSCompositingOperationSourceAtop);
    }), j.out);
  }
  if (j.op === "pad") {
    // fit an image into size x size points, centred on a canvas x canvas point PNG (rounded corners optional)
    var im2 = loadImage(j["in"]);
    if (!im2) return "fail unreadable";
    var C2 = j.canvas || 24, S = j.size || C2, isz = im2.size;
    var k = Math.min(S / isz.width, S / isz.height), w2 = isz.width * k, h2 = isz.height * k;
    return save(canvas(C2, C2, function () {
      var d2 = $.NSMakeRect((C2 - w2) / 2, (C2 - h2) / 2, w2, h2);
      if (j.radius) { $.NSGraphicsContext.saveGraphicsState; $.NSBezierPath.bezierPathWithRoundedRectXRadiusYRadius(d2, j.radius, j.radius).addClip; }
      im2.drawInRectFromRectOperationFraction(d2, $.NSZeroRect, $.NSCompositingOperationSourceOver, 1.0);
      if (j.radius) $.NSGraphicsContext.restoreGraphicsState;
      if (j.ring) { var p2 = $.NSBezierPath.bezierPathWithRoundedRectXRadiusYRadius($.NSInsetRect($.NSMakeRect(0, 0, C2, C2), 0.75, 0.75), 4, 4); p2.setLineWidth(1.5); rgb(j.ring).set; p2.stroke; }
    }), j.out);
  }
  if (j.op === "claudelogo") {
    var C3 = j.canvas || 24;
    return save(canvas(C3, C3, function () { claudeLogo(C3 / 2, C3 / 2, (j.size || 18) / 2, j.color || "d97757"); }), j.out);
  }
  if (j.op === "tint" || j.op === "ring") {
    var im = loadImage(j["in"]);
    if (!im) return "fail unreadable";
    var sz = im.size;
    return save(canvas(sz.width, sz.height, function (r) {
      im.drawInRectFromRectOperationFraction(r, $.NSZeroRect, $.NSCompositingOperationSourceOver, 1.0);
      if (j.op === "tint") { rgb(j.color).set; $.NSRectFillUsingOperation(r, $.NSCompositingOperationSourceAtop); }
      else {
        var p = $.NSBezierPath.bezierPathWithRoundedRectXRadiusYRadius($.NSInsetRect(r, 0.75, 0.75), 3, 3);
        p.setLineWidth(1.5); rgb(j.color).set; p.stroke;
      }
    }), j.out);
  }
  if (j.op === "letter") {
    var pt = j.pt;
    return save(canvas(pt, pt, function (r) {
      rgb(j.bg).set;
      $.NSBezierPath.bezierPathWithRoundedRectXRadiusYRadius(r, pt * 0.22, pt * 0.22).fill;
      var font = $.NSFont.boldSystemFontOfSize(pt * 0.62);
      var attrs = $.NSDictionary.dictionaryWithObjectsForKeys($([font, $.NSColor.whiteColor]),
        $([$.NSFontAttributeName, $.NSForegroundColorAttributeName]));
      var str = $.NSString.alloc.initWithString(j.text);
      var ts = str.sizeWithAttributes(attrs);
      str.drawAtPointWithAttributes($.NSMakePoint((pt - ts.width) / 2, (pt - ts.height) / 2), attrs);
    }), j.out);
  }
  if (j.op === "app") {
    var icon = $.NSWorkspace.sharedWorkspace.iconForFile(j.path);
    if (icon.isNil()) return "fail noicon";
    return save(canvas(j.pt, j.pt, function (r) {
      icon.drawInRectFromRectOperationFraction(r, $.NSZeroRect, $.NSCompositingOperationSourceOver, 1.0);
    }), j.out);
  }
  if (j.op === "nowplaying") return nowPlaying(j);
  if (j.op === "usage") return usageCard(j);
  return "fail op";
}

// ---------------------------------------------------------------- cards
// macOS alignment constants: left 0, right 1, center 2. Font weights as numbers.
var W_REG = 0, W_MED = 0.23, W_SEMI = 0.3, W_BOLD = 0.4;
function drawText(str, x, y, w, h, size, weight, color, align, alpha) {
  var ps = $.NSMutableParagraphStyle.alloc.init;
  ps.setLineBreakMode(4); // truncate tail
  ps.setAlignment(align || 0);
  var attrs = $.NSDictionary.dictionaryWithObjectsForKeys(
    $([$.NSFont.systemFontOfSizeWeight(size, weight), rgb(color, alpha), ps]),
    $([$.NSFontAttributeName, $.NSForegroundColorAttributeName, $.NSParagraphStyleAttributeName]));
  $.NSString.alloc.initWithString(String(str)).drawInRectWithAttributes($.NSMakeRect(x, y, w, h), attrs);
}
function roundRect(x, y, w, h, r) { return $.NSBezierPath.bezierPathWithRoundedRectXRadiusYRadius($.NSMakeRect(x, y, w, h), r, r); }
function hexOf(c) {
  var h = function (v) { var s = Math.round(Math.max(0, Math.min(1, v)) * 255).toString(16); return s.length < 2 ? "0" + s : s; };
  return h(c.redComponent) + h(c.greenComponent) + h(c.blueComponent);
}
function averageColor(img) {
  var rep = $.NSBitmapImageRep.alloc.initWithBitmapDataPlanesPixelsWidePixelsHighBitsPerSampleSamplesPerPixelHasAlphaIsPlanarColorSpaceNameBytesPerRowBitsPerPixel(
    $(), 1, 1, 8, 4, true, false, $.NSDeviceRGBColorSpace, 0, 0);
  $.NSGraphicsContext.saveGraphicsState;
  $.NSGraphicsContext.setCurrentContext($.NSGraphicsContext.graphicsContextWithBitmapImageRep(rep));
  img.drawInRectFromRectOperationFraction($.NSMakeRect(0, 0, 1, 1), $.NSZeroRect, $.NSCompositingOperationCopy, 1.0);
  $.NSGraphicsContext.restoreGraphicsState;
  return rep.colorAtXY(0, 0);
}
function fmtTime(s) {
  s = Math.max(0, Math.floor(s || 0));
  var h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
  return (h ? h + ":" + (m < 10 ? "0" : "") : "") + m + ":" + (r < 10 ? "0" : "") + r;
}

function nowPlaying(j) {
  var W = j.w, H = 30;
  var art = j.art ? loadImage(j.art) : null;
  var tint = art ? hexOf(averageColor(art)) : (j.accent || "1ed760");
  var hasArt = j.showArtwork !== false;
  return save(canvas(W, H, function (r) {
    var bg = roundRect(0, 0, W, H, 6);
    rgb("1c1c1e").set; bg.fill;
    var g = $.NSGradient.alloc.initWithStartingColorEndingColor(rgb(tint, 0.62), rgb(tint, 0.0));
    g.drawInBezierPathAngle(bg, 0);
    var tx = 6;
    if (hasArt) {
      $.NSGraphicsContext.saveGraphicsState;
      roundRect(3, 3, 24, 24, 4).addClip;
      if (art) art.drawInRectFromRectOperationFraction($.NSMakeRect(3, 3, 24, 24), $.NSZeroRect, $.NSCompositingOperationSourceOver, 1.0);
      else { rgb(j.accent || "1ed760").set; $.NSRectFill($.NSMakeRect(3, 3, 24, 24)); drawText("♪", 3, 7, 24, 16, 13, W_BOLD, "ffffff", 2); }
      if (!j.playing) { // paused: dim the art and show a play triangle
        rgb("000000", 0.45).set; $.NSRectFillUsingOperation($.NSMakeRect(3, 3, 24, 24), $.NSCompositingOperationSourceOver);
        var p = $.NSBezierPath.bezierPath;
        p.moveToPoint($.NSMakePoint(12, 9)); p.lineToPoint($.NSMakePoint(12, 21)); p.lineToPoint($.NSMakePoint(21, 15)); p.closePath;
        rgb("ffffff").set; p.fill;
      }
      $.NSGraphicsContext.restoreGraphicsState;
      tx = 32;
    }
    var timeW = j.showTime === false ? 0 : 58;
    var textW = W - tx - 6 - timeW;
    drawText(j.title || "", tx, 13.5, textW + (timeW ? 0 : 0), 15, 11.5, W_SEMI, "ffffff", 0, j.playing ? 1 : 0.8);
    drawText(j.artist || "", tx, 4.2, textW, 12, 9, W_REG, "c7c7cc", 0, 0.95);
    if (timeW) {
      var t = fmtTime(j.elapsed) + " / " + fmtTime(j.duration);
      drawText(t, W - 6 - timeW, 4.2, timeW, 12, 8.5, W_MED, "e5e5ea", 1, 0.9);
    }
    var bx = tx, bw = W - tx - 6, frac = j.duration > 0 ? Math.max(0, Math.min(1, j.elapsed / j.duration)) : 0;
    rgb("ffffff", 0.18).set; roundRect(bx, 1.4, bw, 2, 1).fill;
    rgb(j.accent || "1ed760").set; roundRect(bx, 1.4, Math.max(2, bw * frac), 2, 1).fill;
  }), j.out);
}

function claudeLogo(cx, cy, r, color) {
  // 12-ray starburst in the style of Claude's mark
  var rays = [1.0, 0.78, 0.92, 0.7, 1.0, 0.82, 0.9, 0.72, 1.0, 0.8, 0.93, 0.74];
  rgb(color).set;
  for (var i = 0; i < rays.length; i++) {
    var a = (i / rays.length) * 2 * Math.PI + 0.13;
    var p = $.NSBezierPath.bezierPath;
    p.setLineWidth(r * 0.24); p.setLineCapStyle(1);
    p.moveToPoint($.NSMakePoint(cx + Math.cos(a) * r * 0.18, cy + Math.sin(a) * r * 0.18));
    p.lineToPoint($.NSMakePoint(cx + Math.cos(a) * r * rays[i], cy + Math.sin(a) * r * rays[i]));
    p.stroke;
  }
}
function levelColor(pct, showLeft) {
  var used = showLeft ? 100 - pct : pct;
  return used >= 90 ? "ff453a" : used >= 70 ? "ffb340" : "30d158";
}
function bar(x, y, w, h, frac, color) {
  rgb("ffffff", 0.16).set; roundRect(x, y, w, h, h / 2).fill;
  rgb(color).set; roundRect(x, y, Math.max(h, w * Math.max(0, Math.min(1, frac))), h, h / 2).fill;
}
function usageCard(j) {
  var W = j.w, H = 30, rows = j.rows || [], left = !!j.showLeft, a = j.stale ? 0.45 : 1;
  return save(canvas(W, H, function () {
    rgb("1c1c1e").set; roundRect(0, 0, W, H, 6).fill;
    claudeLogo(14, 15, 10, j.stale ? "8e6a5e" : "d97757");
    if (!rows.length) { drawText(j.message || "no data", 28, 9, W - 32, 13, 9.5, W_MED, "a1a1a6", 0); return; }
    if (j.style === "big") {
      var main = rows[0];
      drawText(Math.round(main.pct) + "%", 27, 4.5, 50, 22, 17, W_BOLD, levelColor(main.pct, left), 0, a);
      drawText(main.label, 27, 0.5, 40, 9, 7, W_MED, "a1a1a6", 0, a);
      var x0 = 80, cw = W - x0 - 5;
      if (main.reset) drawText("↻ " + main.reset, x0, 19.5, cw, 10, 7.5, W_MED, "a1a1a6", 1, a);
      for (var i = 1; i < Math.min(rows.length, 3); i++) {
        var rw = rows[i], yy = i === 1 ? 10.5 : 1.5;
        drawText(rw.label, x0, yy + 2.5, 30, 9, 7.5, W_REG, "c7c7cc", 0, a);
        drawText(Math.round(rw.pct) + "%", x0, yy + 2.5, cw, 9, 7.5, W_SEMI, levelColor(rw.pct, left), 1, a);
        bar(x0, yy, cw, 2.5, rw.pct / 100, levelColor(rw.pct, left));
      }
      return;
    }
    // "bars": one row per window
    var n = Math.min(rows.length, 2), rowH = 13, top = n === 1 ? 8.5 : 15.5;
    for (var k = 0; k < n; k++) {
      var row = rows[k], y = top - k * rowH;
      drawText(row.label, 27, y + 0.5, 16, 11, 8.5, W_MED, "a1a1a6", 0, a);
      bar(44, y + 4, W - 44 - 34, 4, row.pct / 100, levelColor(row.pct, left));
      drawText(Math.round(row.pct) + "%", W - 33, y, 30, 12, 10, W_BOLD, levelColor(row.pct, left), 1, a);
    }
  }), j.out);
}
function run(argv) {
  var jobs = JSON.parse(argv[0]);
  var res = [];
  for (var i = 0; i < jobs.length; i++) {
    try { res.push(job(jobs[i])); } catch (e) { res.push("fail " + String(e).replace(/\s+/g, " ").slice(0, 80)); }
  }
  return res.join("\n");
}
