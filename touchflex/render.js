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
    return save(canvas(s.width, s.height, function (r) {
      img.drawInRectFromRectOperationFraction(r, $.NSZeroRect, $.NSCompositingOperationSourceOver, 1.0);
      rgb(j.color).set; $.NSRectFillUsingOperation(r, $.NSCompositingOperationSourceAtop);
    }), j.out);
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
  return "fail op";
}
function run(argv) {
  var jobs = JSON.parse(argv[0]);
  var res = [];
  for (var i = 0; i < jobs.length; i++) {
    try { res.push(job(jobs[i])); } catch (e) { res.push("fail " + String(e).replace(/\s+/g, " ").slice(0, 80)); }
  }
  return res.join("\n");
}
