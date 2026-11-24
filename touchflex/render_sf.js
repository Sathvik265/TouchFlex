// Renders SF Symbols to PNG for MTMR (which draws systemName symbols at a
// fixed 15 pt). Output is 2x pixels with 144 dpi metadata, so NSImage(data:)
// reports the requested point size. Arguments: groups of
//   <symbol name> <point size> <RRGGBB colour> <output path>
// Prints one line per job: "ok WxH" or "missing".
ObjC.import('AppKit');
function render(name, pt, hex, out) {
  var img = $.NSImage.imageWithSystemSymbolNameAccessibilityDescription(name, $());
  if (img.isNil()) return "missing";
  img = img.imageWithSymbolConfiguration($.NSImageSymbolConfiguration.configurationWithPointSizeWeight(pt, 0));
  var w = img.size.width, h = img.size.height, scale = 2;
  var rep = $.NSBitmapImageRep.alloc.initWithBitmapDataPlanesPixelsWidePixelsHighBitsPerSampleSamplesPerPixelHasAlphaIsPlanarColorSpaceNameBytesPerRowBitsPerPixel(
    $(), Math.ceil(w * scale), Math.ceil(h * scale), 8, 4, true, false, $.NSDeviceRGBColorSpace, 0, 0);
  rep.setSize($.NSMakeSize(w, h));
  $.NSGraphicsContext.saveGraphicsState;
  $.NSGraphicsContext.setCurrentContext($.NSGraphicsContext.graphicsContextWithBitmapImageRep(rep));
  var r = $.NSMakeRect(0, 0, w, h);
  img.drawInRectFromRectOperationFraction(r, $.NSZeroRect, $.NSCompositingOperationSourceOver, 1.0);
  var c = parseInt(hex, 16);
  $.NSColor.colorWithSRGBRedGreenBlueAlpha(((c >> 16) & 255) / 255, ((c >> 8) & 255) / 255, (c & 255) / 255, 1).set;
  $.NSRectFillUsingOperation(r, $.NSCompositingOperationSourceAtop);
  $.NSGraphicsContext.restoreGraphicsState;
  rep.representationUsingTypeProperties($.NSBitmapImageFileTypePNG, $()).writeToFileAtomically(out, true);
  return "ok " + Math.round(w) + "x" + Math.round(h);
}
function run(argv) {
  var res = [];
  for (var i = 0; i + 3 < argv.length; i += 4) res.push(render(argv[i], parseFloat(argv[i + 1]), argv[i + 2], argv[i + 3]));
  return res.join("\n");
}
