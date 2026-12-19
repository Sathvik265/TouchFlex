// The native half of the Safari build of TouchFlex Tab Previews. Safari loads web
// extensions only from an app extension; this one has nothing to do natively:
// the JavaScript talks to the TouchFlex app over 127.0.0.1.
import Foundation

@objc(SafariWebExtensionHandler)
final class SafariWebExtensionHandler: NSObject, NSExtensionRequestHandling {
    func beginRequest(with context: NSExtensionContext) {
        context.completeRequest(returningItems: [], completionHandler: nil)
    }
}
