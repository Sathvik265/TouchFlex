import Foundation
import AppKit
let path = CommandLine.arguments[1]
guard let data = FileManager.default.contents(atPath: path) else { print("NOFILE"); exit(2) }
guard let defs = data.barItemDefinitions() else { print("PARSE_FAIL"); exit(1) }
var unknown = 0
for d in defs { if case let .staticButton(title) = d.type, title == "unknown" { unknown += 1 } }
print("OK \(defs.count) unknown=\(unknown)")
exit(unknown == 0 ? 0 : 3)
