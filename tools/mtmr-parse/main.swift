// mtmr-parse: runs MTMR's own preset decoder (ItemsParsing.swift +
// JSONValue.swift, compiled in by tools/build-mtmr-validator.sh) on a file.
// Exit 0 = MTMR decodes every item to a known type; 1 = parse failure;
// 3 = some item decoded as MTMR's "unknown" placeholder.
import AppKit
import Foundation

// The real app gets these images from its asset catalog; a CLI has none, and
// #imageLiteral force-unwraps NSImage(named:). Register stand-ins by name.
for name in ["brightnessUp", "brightnessDown", "ill_up", "ill_down", "StatusImage"] {
    let img = NSImage(size: NSSize(width: 16, height: 16))
    img.setName(NSImage.Name(name))
}
// Registered at runtime by MTMR's TouchBarController, not in ItemsParsing.
SupportedTypesHolder.sharedInstance.register(typename: "exitTouchbar", item: .staticButton(title: "exit"),
                                             actions: [], legacyAction: .none, legacyLongAction: .none)
SupportedTypesHolder.sharedInstance.register(typename: "close") { _ in
    (item: .staticButton(title: ""), actions: [], legacyAction: .none, legacyLongAction: .none, parameters: [:])
}

let path = CommandLine.arguments[1]
guard let data = FileManager.default.contents(atPath: path) else { print("NOFILE"); exit(2) }
guard let defs = data.barItemDefinitions() else { print("PARSE_FAIL"); exit(1) }

func countUnknown(_ defs: [BarItemDefinition]) -> Int {
    var n = 0
    for d in defs {
        if case let .staticButton(title) = d.type, title == "unknown" { n += 1 }
        if case let .group(items) = d.type { n += countUnknown(items) }
    }
    return n
}
let unknown = countUnknown(defs)
print("OK \(defs.count) unknown=\(unknown)")
exit(unknown == 0 ? 0 : 3)
