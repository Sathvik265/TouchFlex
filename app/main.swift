// TouchFlex.app - menu bar app around the TouchFlex engine.
//
//  * Launch: starts the engine (python3 -m touchflex serve, bundled in
//    Contents/Resources/app) and applies your profiles to MTMR.
//  * The editor opens in its own window (WKWebView on 127.0.0.1). While it is
//    open TouchFlex has a Dock icon and is in ⌘Tab; closing it frees the web
//    view (and its WebContent process) and goes back to menu-bar only.
//  * `Contents/Helpers/touchflex-osa-helper --osa-helper` (this same binary,
//    started by the engine): a long-lived AppleScript
//    runner, so the engine does not launch osascript/lsappinfo every second.
//  * Built-in MTMR (release builds, compiled with -D BUILTIN_MTMR): MTMR's own
//    sources are part of this binary and mtmr_host.swift starts them, so no
//    separate MTMR app runs. Without it, TouchFlex drives a separately
//    installed MTMR.app, as before.
//  * Quit: restores your plain MTMR configuration (the items.json you had
//    before TouchFlex, or your later edits to it) and stops the engine. With a
//    separate MTMR, only normal MTMR is left running; with the built-in one the
//    Touch Bar goes back to macOS's own.
//  * Lid closed (clamshell mode on an external display): the Touch Bar can't be
//    seen, so TouchFlex suspends: the built-in MTMR bar is unloaded and the
//    engine stops polling. Opening the lid resumes. Event-driven (IOKit's
//    clamshell notification), nothing is polled.
import AppKit
import ApplicationServices
import IOKit
import WebKit

let PORT = Int(ProcessInfo.processInfo.environment["TOUCHFLEX_PORT"] ?? "") ?? 8765  // override only for testing
let BASE = "http://127.0.0.1:\(PORT)"

/// Reports the MacBook lid opening and closing. Purely event-driven: the power
/// manager (IOPMrootDomain) sends kIOPMMessageClamshellStateChange when the lid
/// moves; nothing is polled. Waking from sleep and display changes (the built-in
/// screen going away) re-read the state too, in case a message was missed.
final class LidMonitor {
    /// kIOPMMessageClamshellStateChange = iokit_family_msg(sub_iokit_powermanagement, 0x100)
    private static let clamshellStateChange: UInt32 = 0xE003_4100
    private var port: IONotificationPortRef?
    private var note: io_object_t = 0
    private var pending: DispatchWorkItem?
    private(set) var closed = false
    /// Called on the main thread with the new state (true = lid closed).
    var onChange: ((Bool) -> Void)?

    /// nil on Macs without a lid (no AppleClamshellState).
    static func lidClosed() -> Bool? {
        let root = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("IOPMrootDomain"))
        guard root != 0 else { return nil }
        defer { IOObjectRelease(root) }
        let v = IORegistryEntryCreateCFProperty(root, "AppleClamshellState" as CFString, kCFAllocatorDefault, 0)?.takeRetainedValue()
        return v as? Bool
    }

    static var hasLid: Bool { lidClosed() != nil }

    func start() {
        guard Self.hasLid, port == nil else { return }
        closed = Self.lidClosed() ?? false
        let root = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("IOPMrootDomain"))
        guard root != 0, let p = IONotificationPortCreate(kIOMainPortDefault) else { return }
        defer { IOObjectRelease(root) }
        IONotificationPortSetDispatchQueue(p, .main)
        let me = Unmanaged.passUnretained(self).toOpaque()
        let kr = IOServiceAddInterestNotification(p, root, kIOGeneralInterest, { refcon, _, type, _ in
            guard type == LidMonitor.clamshellStateChange, let refcon = refcon else { return }
            Unmanaged<LidMonitor>.fromOpaque(refcon).takeUnretainedValue().changed()
        }, me, &note)
        guard kr == KERN_SUCCESS else { IONotificationPortDestroy(p); NSLog("TouchFlex: lid notifications unavailable (\(kr))"); return }
        port = p
        NSWorkspace.shared.notificationCenter.addObserver(self, selector: #selector(changed), name: NSWorkspace.didWakeNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(changed), name: NSApplication.didChangeScreenParametersNotification, object: nil)
    }

    /// Something happened: re-read the lid state once things settle (a lid move
    /// also reconfigures the displays), and report it if it changed.
    @objc private func changed() {
        pending?.cancel()
        let work = DispatchWorkItem { [weak self] in
            guard let self = self, let now = Self.lidClosed(), now != self.closed else { return }
            self.closed = now
            self.onChange?(now)
        }
        pending = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5, execute: work)
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate, NSWindowDelegate, WKUIDelegate, WKNavigationDelegate, WKDownloadDelegate {
    private var status: NSStatusItem!
    private var engine: Process?
    private var window: NSWindow?
    private var webView: WKWebView?
    private var active = false
    private var stateLine = NSMenuItem(title: "Starting…", action: nil, keyEquivalent: "")
    private var pauseItem = NSMenuItem(title: "", action: #selector(togglePause), keyEquivalent: "p")
    private var quitting = false
    /// MTMR runs inside this app (built-in) rather than as the separate MTMR.app.
    private var builtIn = false
    private var pauseTitle: String { builtIn ? "Pause (show my original layout)" : "Pause (show plain MTMR)" }
    private var quitTitle: String { builtIn ? "Quit TouchFlex" : "Quit TouchFlex (restore plain MTMR)" }
    // lid closed -> suspended (see LidMonitor)
    private static let lidSuspendKey = "suspendWhenLidClosed"
    private let lid = LidMonitor()
    private var suspended = false
    private var engineReady = false
    private var normalState = "Starting…"
    private let powerQueue = DispatchQueue(label: "touchflex.power")
    private var lidItem = NSMenuItem(title: "Suspend While Lid Is Closed", action: #selector(toggleLidSuspend(_:)), keyEquivalent: "")

    private var info: [String: Any] { Bundle.main.infoDictionary ?? [:] }
    /// Release builds carry their own Python (Contents/Resources/python); dev builds
    /// use the python3 recorded at build time.
    private var python: String {
        let bundled = (Bundle.main.resourcePath ?? "") + "/python/bin/python3"
        if FileManager.default.isExecutableFile(atPath: bundled) { return bundled }
        return info["TFPython"] as? String ?? "/usr/bin/python3"
    }
    private var appDir: String { (Bundle.main.resourcePath ?? "") + "/app" }
    private var logPath: String { NSHomeDirectory() + "/.touchflex/logs/app.log" }

    // MARK: launch
    func applicationDidFinishLaunching(_ note: Notification) {
        NSApp.setActivationPolicy(.accessory)
        #if BUILTIN_MTMR
        // a separate MTMR.app would fight the built-in one over the Touch Bar
        builtIn = MTMRHost.resolveStandalone(asking: true)
        if builtIn { MTMRHost.start() }
        NSWorkspace.shared.notificationCenter.addObserver(self, selector: #selector(appLaunched(_:)),
                                                          name: NSWorkspace.didLaunchApplicationNotification, object: nil)
        #endif
        buildMenu()
        buildKeyMenu()
        UserDefaults.standard.register(defaults: [Self.lidSuspendKey: true])
        lid.onChange = { [weak self] _ in self?.updateSuspension() }
        lid.start()
        updateSuspension()  // started with the lid already closed
        DispatchQueue.global().async {
            let ok = self.ensureEngine()
            DispatchQueue.main.async {
                guard ok else {
                    self.setState("Engine failed to start — see ~/.touchflex/logs/app.log")
                    self.openLog(nil)
                    return
                }
                self.engineReady = true
                if self.suspended { self.sendEnginePower() }
                self.applyProfiles(nil)
                if UserDefaults.standard.bool(forKey: "openedBefore") == false {
                    UserDefaults.standard.set(true, forKey: "openedBefore")
                    self.openEditor(nil)
                }
            }
        }
    }

    /// The editor's brand mark (a chamfered frame with two bars, 26-unit drawing)
    /// as an 18 pt template image, so the menu bar tints it for light and dark.
    static func menuBarMark() -> NSImage {
        let image = NSImage(size: NSSize(width: 18, height: 18), flipped: true) { _ in
            let u: CGFloat = 18 / 26
            let pt = { (x: CGFloat, y: CGFloat) in NSPoint(x: x * u, y: y * u) }
            let frame = NSBezierPath()
            frame.move(to: pt(5, 2))
            for (x, y) in [(21, 2), (24, 5), (24, 21), (21, 24), (5, 24), (2, 21), (2, 5)] as [(CGFloat, CGFloat)] { frame.line(to: pt(x, y)) }
            frame.close()
            frame.lineWidth = 2.2 * u
            frame.lineJoinStyle = .miter
            NSColor.black.set()
            frame.stroke()
            NSBezierPath(rect: NSRect(x: 8 * u, y: 10 * u, width: 3.2 * u, height: 5.5 * u)).fill()
            NSBezierPath(rect: NSRect(x: 14.8 * u, y: 10 * u, width: 3.2 * u, height: 5.5 * u)).fill()
            return true
        }
        image.isTemplate = true
        image.accessibilityDescription = "TouchFlex"
        return image
    }

    private func buildMenu() {
        status = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        if let button = status.button {
            button.image = Self.menuBarMark()
        }
        let menu = NSMenu()
        stateLine.isEnabled = false
        menu.addItem(stateLine)
        menu.addItem(.separator())
        menu.addItem(item("Open Editor", #selector(openEditor), "e"))
        menu.addItem(item("Open Editor in Browser", #selector(openInBrowser), ""))
        menu.addItem(.separator())
        menu.addItem(item("Apply Profiles Now", #selector(applyProfiles), "a"))
        pauseItem.title = pauseTitle
        pauseItem.target = self
        menu.addItem(pauseItem)
        if LidMonitor.hasLid {
            lidItem.target = self
            lidItem.state = UserDefaults.standard.bool(forKey: Self.lidSuspendKey) ? .on : .off
            menu.addItem(lidItem)
        }
        #if BUILTIN_MTMR
        menu.addItem(.separator())
        if builtIn {
            let bar = NSMenuItem(title: "Touch Bar", action: nil, keyEquivalent: "")
            let sub = NSMenu()
            sub.addItem(check("Hide Control Strip", #selector(toggleControlStrip), MTMRHost.controlStripHidden))
            sub.addItem(check("Haptic Feedback", #selector(toggleHaptic), MTMRHost.hapticFeedback))
            sub.addItem(check("Volume/Brightness Gestures", #selector(toggleGestures), MTMRHost.gestures))
            bar.submenu = sub
            menu.addItem(bar)
        }
        startAtLoginItem.target = self
        startAtLoginItem.state = MTMRHost.startsAtLogin
        menu.addItem(startAtLoginItem)
        #endif
        menu.addItem(.separator())
        menu.addItem(item("Show Log", #selector(openLog), ""))
        menu.addItem(item(quitTitle, #selector(quit), "q"))
        status.menu = menu
    }

    #if BUILTIN_MTMR
    private var startAtLoginItem = NSMenuItem(title: "Start at Login", action: #selector(toggleStartAtLogin(_:)), keyEquivalent: "")

    private func check(_ title: String, _ sel: Selector, _ on: Bool) -> NSMenuItem {
        let i = item(title, sel, "")
        i.state = on ? .on : .off
        return i
    }
    @objc func toggleControlStrip(_ sender: NSMenuItem) { MTMRHost.controlStripHidden.toggle(); sender.state = MTMRHost.controlStripHidden ? .on : .off }
    @objc func toggleHaptic(_ sender: NSMenuItem) { MTMRHost.hapticFeedback.toggle(); sender.state = MTMRHost.hapticFeedback ? .on : .off }
    @objc func toggleGestures(_ sender: NSMenuItem) { MTMRHost.gestures.toggle(); sender.state = MTMRHost.gestures ? .on : .off }
    @objc func toggleStartAtLogin(_ sender: NSMenuItem) { MTMRHost.toggleStartAtLogin(); sender.state = MTMRHost.startsAtLogin }

    /// The separate MTMR app started later (e.g. its own login item): offer to quit it.
    @objc func appLaunched(_ note: Notification) {
        guard builtIn, let app = note.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication,
              app.bundleIdentifier == MTMRHost.standaloneBundleId else { return }
        DispatchQueue.main.async { MTMRHost.resolveStandalone(asking: true) }
    }
    #endif

    private func item(_ title: String, _ sel: Selector, _ key: String) -> NSMenuItem {
        let i = NSMenuItem(title: title, action: sel, keyEquivalent: key)
        i.target = self
        return i
    }

    private func setState(_ s: String) {
        normalState = s
        stateLine.title = suspended ? "Suspended — lid closed (resumes when you open it)" : s
    }

    // MARK: lid closed -> suspend
    /// Suspended while the lid is closed (and the setting is on): the built-in
    /// MTMR bar is emptied (its widgets and scripts stop) and the engine stops
    /// polling. Only the engine's idle HTTP server keeps running, so the menu
    /// and editor still work. Called only on lid / setting changes.
    private func updateSuspension() {
        let want = lid.closed && UserDefaults.standard.bool(forKey: Self.lidSuspendKey) && !quitting
        guard want != suspended else { return }
        suspended = want
        NSLog("TouchFlex: \(want ? "lid closed, suspending" : "resuming")")
        #if BUILTIN_MTMR
        if builtIn { want ? MTMRHost.suspend() : MTMRHost.resume() }
        #endif
        sendEnginePower()
        status.button?.appearsDisabled = want
        setState(normalState)
    }

    /// Tell the engine, off the main thread (requests stay in order).
    private func sendEnginePower() {
        guard engineReady else { return }  // sent once the engine is up
        let on = suspended
        powerQueue.async { _ = self.post("/api/power", ["suspended": on], timeout: 5) }
    }

    @objc func toggleLidSuspend(_ sender: NSMenuItem) {
        let on = !UserDefaults.standard.bool(forKey: Self.lidSuspendKey)
        UserDefaults.standard.set(on, forKey: Self.lidSuspendKey)
        sender.state = on ? .on : .off
        updateSuspension()
    }

    // MARK: engine
    private func engineUp() -> Bool {
        var req = URLRequest(url: URL(string: BASE + "/api/palette")!)
        req.timeoutInterval = 1.5
        return sync(req).0 == 200
    }

    /// Start our engine unless one is already serving on the port.
    private func ensureEngine() -> Bool {
        if engineUp() { return true }
        try? FileManager.default.createDirectory(atPath: NSHomeDirectory() + "/.touchflex/logs", withIntermediateDirectories: true)
        FileManager.default.createFile(atPath: logPath, contents: nil)
        let log = FileHandle(forWritingAtPath: logPath)
        log?.seekToEndOfFile()
        let p = Process()
        p.executableURL = URL(fileURLWithPath: python)
        p.arguments = ["-m", "touchflex", "serve", "--port", String(PORT)]
        p.currentDirectoryURL = URL(fileURLWithPath: appDir)
        var env = ProcessInfo.processInfo.environment
        env["PYTHONPATH"] = appDir
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        #if BUILTIN_MTMR
        // tell the engine MTMR is this app: its version, and that it is running
        if builtIn { env["TOUCHFLEX_MTMR_EMBEDDED"] = MTMRHost.version }
        #endif
        // The helper is a copy of this binary in Contents/Helpers: run from there it is not
        // registered as a second "TouchFlex" app (which broke `quit app id …` and ⌘Tab).
        let helper = Bundle.main.bundlePath + "/Contents/Helpers/touchflex-osa-helper"
        if FileManager.default.isExecutableFile(atPath: helper) { env["TOUCHFLEX_HELPER"] = helper }
        p.environment = env
        p.standardOutput = log
        p.standardError = log
        do { try p.run() } catch { return false }
        engine = p
        for _ in 0..<40 {  // up to ~10 s
            if engineUp() { return true }
            if !p.isRunning { return false }
            Thread.sleep(forTimeInterval: 0.25)
        }
        return false
    }

    private func sync(_ req: URLRequest) -> (Int, Data?) {
        let sem = DispatchSemaphore(value: 0)
        var code = 0
        var body: Data?
        URLSession.shared.dataTask(with: req) { data, resp, _ in
            code = (resp as? HTTPURLResponse)?.statusCode ?? 0
            body = data
            sem.signal()
        }.resume()
        _ = sem.wait(timeout: .now() + req.timeoutInterval + 1)
        return (code, body)
    }

    private func post(_ path: String, _ json: [String: Any], timeout: Double = 15) -> (Int, [String: Any]) {
        var req = URLRequest(url: URL(string: BASE + path)!)
        req.httpMethod = "POST"
        req.timeoutInterval = timeout
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.setValue("1", forHTTPHeaderField: "X-TouchFlex")
        req.httpBody = try? JSONSerialization.data(withJSONObject: json)
        let (code, data) = sync(req)
        let obj = (data.flatMap { try? JSONSerialization.jsonObject(with: $0) } as? [String: Any]) ?? [:]
        return (code, obj)
    }

    // MARK: actions
    @objc func applyProfiles(_ sender: Any?) {
        let (code, res) = post("/api/apply", [:])
        if code == 200 {
            active = true
            setState("TouchFlex active — your profiles are on the Touch Bar")
            pauseItem.title = pauseTitle
        } else {
            active = false
            let msg = res["error"] as? String ?? "engine not reachable"
            setState("Not applied: \(msg.prefix(80))")
            if sender != nil { alert("Could not apply profiles", msg) }
        }
    }

    @objc func togglePause() {
        if active {
            let (code, res) = post("/api/restore", ["confirm": true])
            if code == 200 {
                active = false
                setState(builtIn ? "Paused — your original layout is showing" : "Paused — plain MTMR is showing")
                pauseItem.title = "Resume TouchFlex profiles"
            } else {
                alert("Could not restore MTMR", res["error"] as? String ?? "engine not reachable")
            }
        } else {
            applyProfiles(pauseItem)
        }
    }

    @objc func openInBrowser() { NSWorkspace.shared.open(URL(string: BASE + "/")!) }

    @objc func openLog(_ sender: Any?) { NSWorkspace.shared.open(URL(fileURLWithPath: logPath)) }

    @objc func openEditor(_ sender: Any?) {
        if window == nil {
            let cfg = WKWebViewConfiguration()
            let wv = WKWebView(frame: .zero, configuration: cfg)
            wv.uiDelegate = self
            wv.navigationDelegate = self
            let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1440, height: 900),
                             styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
            w.title = "TouchFlex"
            w.contentView = wv
            w.center()
            w.setFrameAutosaveName("TouchFlexEditor")
            w.isReleasedWhenClosed = false
            w.delegate = self
            window = w
            webView = wv
            wv.load(URLRequest(url: URL(string: BASE + "/")!))
        }
        // Dock icon + ⌘Tab only while the editor window exists
        if NSApp.activationPolicy() != .regular { NSApp.setActivationPolicy(.regular) }
        window?.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    /// Closing the editor drops the window and the web view, so the WebContent
    /// process exits and the editor page stops polling; the app goes back to
    /// menu-bar only (no Dock icon, not in ⌘Tab).
    func windowWillClose(_ notification: Notification) {
        guard (notification.object as? NSWindow) === window else { return }
        webView?.stopLoading()
        webView?.uiDelegate = nil
        webView?.navigationDelegate = nil
        window?.contentView = nil
        window?.delegate = nil
        webView = nil
        window = nil
        DispatchQueue.main.async { NSApp.setActivationPolicy(.accessory) }
    }

    @objc func closeEditor(_ sender: Any?) { window?.performClose(sender) }

    /// Main menu (visible while the editor is open): app menu, Edit (so
    /// ⌘C/⌘V/⌘X/⌘A/⌘Z work in the web view) and Window.
    private func buildKeyMenu() {
        let main = NSMenu()
        let appItem = NSMenuItem()
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "About TouchFlex", action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)), keyEquivalent: "")
        appMenu.addItem(.separator())
        appMenu.addItem(item("Close Editor", #selector(closeEditor), "w"))
        appMenu.addItem(withTitle: "Hide TouchFlex", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        appMenu.addItem(.separator())
        appMenu.addItem(item(quitTitle, #selector(quit), "q"))
        appItem.submenu = appMenu
        main.addItem(appItem)
        let editItem = NSMenuItem()
        let edit = NSMenu(title: "Edit")
        edit.addItem(withTitle: "Undo", action: Selector(("undo:")), keyEquivalent: "z")
        let redo = edit.addItem(withTitle: "Redo", action: Selector(("redo:")), keyEquivalent: "z")
        redo.keyEquivalentModifierMask = [.command, .shift]
        edit.addItem(.separator())
        edit.addItem(withTitle: "Cut", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        edit.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        edit.addItem(withTitle: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        edit.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editItem.submenu = edit
        main.addItem(editItem)
        let winItem = NSMenuItem()
        let win = NSMenu(title: "Window")
        win.addItem(withTitle: "Minimize", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m")
        win.addItem(withTitle: "Zoom", action: #selector(NSWindow.performZoom(_:)), keyEquivalent: "")
        winItem.submenu = win
        main.addItem(winItem)
        NSApp.windowsMenu = win
        NSApp.mainMenu = main
    }

    @objc func quit() { NSApp.terminate(nil) }

    // MARK: quit -> plain MTMR
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        if quitting { return .terminateNow }
        quitting = true
        setState(builtIn ? "Restoring your original layout…" : "Restoring plain MTMR…")
        let (code, res) = post("/api/restore", ["confirm": true], timeout: 8)
        if code != 200 {
            // engine not reachable: restore directly
            let p = Process()
            p.executableURL = URL(fileURLWithPath: python)
            p.arguments = ["-m", "touchflex", "restore"]
            p.currentDirectoryURL = URL(fileURLWithPath: appDir)
            var env = ["PYTHONPATH": appDir, "HOME": NSHomeDirectory()]
            #if BUILTIN_MTMR
            if builtIn { env["TOUCHFLEX_MTMR_EMBEDDED"] = MTMRHost.version }
            #endif
            p.environment = env
            try? p.run()
            p.waitUntilExit()
            if p.terminationStatus != 0 {
                NSLog("TouchFlex: restore failed: \(res)")
            }
        }
        if let e = engine, e.isRunning {
            e.terminate()
            e.waitUntilExit()
        }
        return .terminateNow
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        openEditor(nil)
        return true
    }

    // MARK: web view: file chooser (Import), downloads (Export), dialogs
    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.canChooseDirectories = false
        panel.begin { completionHandler($0 == .OK ? panel.urls : nil) }
    }

    func webView(_ webView: WKWebView, decidePolicyFor navigationResponse: WKNavigationResponse,
                 decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        let disp = (navigationResponse.response as? HTTPURLResponse)?.value(forHTTPHeaderField: "Content-Disposition") ?? ""
        decisionHandler(disp.contains("attachment") ? .download : .allow)
    }

    func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        // keep the editor on 127.0.0.1; open anything else in the default browser
        if let url = navigationAction.request.url, url.host != "127.0.0.1", url.scheme?.hasPrefix("http") == true {
            NSWorkspace.shared.open(url)
            decisionHandler(.cancel)
            return
        }
        decisionHandler(.allow)
    }

    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) {
        download.delegate = self
    }

    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse, suggestedFilename: String,
                  completionHandler: @escaping (URL?) -> Void) {
        let panel = NSSavePanel()
        panel.nameFieldStringValue = suggestedFilename
        panel.begin { completionHandler($0 == .OK ? panel.url : nil) }
    }

    private func alert(_ title: String, _ text: String) {
        let a = NSAlert()
        a.messageText = title
        a.informativeText = text
        NSApp.activate(ignoringOtherApps: true)
        a.runModal()
    }
}

// MARK: text tools (suggestions widget, typing emoji / snippets)
// Need TouchFlex to be allowed under Privacy & Security > Accessibility.
// Only the up-to-48 characters before the caret of the focused text field are
// read, never password fields, and nothing is stored.

func axTrusted(prompt: Bool) -> Bool {
    let key = kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String
    return AXIsProcessTrustedWithOptions([key: prompt] as CFDictionary)
}

/// Text just before the caret in the focused field, or nil (no field, a
/// selection instead of a caret, a secure field, or no permission).
func focusedElement() -> AXUIElement? {
    // Ask the frontmost app first: the system-wide lookup fails (-25204) for
    // Catalyst/SwiftUI apps such as WhatsApp, and can wait for a timeout.
    var candidates: [AXUIElement] = []
    if let pid = NSWorkspace.shared.frontmostApplication?.processIdentifier {
        let app = AXUIElementCreateApplication(pid)
        // Chromium/Electron apps build their accessibility tree only when asked to
        AXUIElementSetAttributeValue(app, "AXManualAccessibility" as CFString, kCFBooleanTrue)
        candidates.append(app)
    }
    candidates.append(AXUIElementCreateSystemWide())
    for c in candidates {
        AXUIElementSetMessagingTimeout(c, 0.3)
        var f: CFTypeRef?
        if AXUIElementCopyAttributeValue(c, kAXFocusedUIElementAttribute as CFString, &f) == .success,
           let fe = f, CFGetTypeID(fe) == AXUIElementGetTypeID() {
            let el = fe as! AXUIElement
            AXUIElementSetMessagingTimeout(el, 0.3)
            return el
        }
    }
    return nil
}

struct Caret { let before: String?; let sig: Int; let fid: Int }

let textRoles: Set<String> = ["AXTextField", "AXTextArea", "AXComboBox", "AXSearchField"]

/// Is this element somewhere you can type (a text field / area, or an
/// editable web element), and not a password field?
func isEditable(_ el: AXUIElement) -> Bool {
    var sub: CFTypeRef?
    AXUIElementCopyAttributeValue(el, kAXSubroleAttribute as CFString, &sub)
    if (sub as? String) == (kAXSecureTextFieldSubrole as String) { return false }
    var r: CFTypeRef?
    AXUIElementCopyAttributeValue(el, kAXRoleAttribute as CFString, &r)
    let role = r as? String ?? ""
    if textRoles.contains(role) { return true }
    if role == "AXWebArea" { return false }  // the page itself (caret browsing), not a field
    // Chromium / WebKit: contenteditable elements (Gmail, Notion, chat boxes)
    var e: CFTypeRef?
    if AXUIElementCopyAttributeValue(el, "AXEditableAncestor" as CFString, &e) == .success, e != nil { return true }
    // other text views (Catalyst / custom): a caret you can move
    var settable: DarwinBoolean = false
    return AXUIElementIsAttributeSettable(el, kAXSelectedTextRangeAttribute as CFString, &settable) == .success && settable.boolValue
}

/// The caret in the focused text field, or nil (no field, password field, no
/// permission). `before`: up to 48 characters before the caret (nil when text
/// is selected); `sig` changes whenever the text or caret changes (typing);
/// `fid` identifies the field. Only `before` is used here, for suggestions.
func caret() -> Caret? {
    guard let el = focusedElement(), isEditable(el) else { return nil }
    var h = Hasher()
    var rv: CFTypeRef?
    var range = CFRange(location: -1, length: 0)
    if AXUIElementCopyAttributeValue(el, kAXSelectedTextRangeAttribute as CFString, &rv) == .success,
       let r = rv, CFGetTypeID(r) == AXValueGetTypeID() {
        AXValueGetValue(r as! AXValue, .cfRange, &range)
    }
    var nc: CFTypeRef?
    AXUIElementCopyAttributeValue(el, kAXNumberOfCharactersAttribute as CFString, &nc)
    h.combine(range.location); h.combine(range.length); h.combine((nc as? Int) ?? -1)
    var before: String? = nil
    if range.length == 0, range.location >= 0 {
        let loc = range.location
        let start = max(0, loc - 48)
        var want = CFRange(location: start, length: loc - start)
        if want.length == 0 { before = "" }
        else if let q = AXValueCreate(.cfRange, &want) {
            var out: CFTypeRef?
            if AXUIElementCopyParameterizedAttributeValue(el, kAXStringForRangeParameterizedAttribute as CFString, q, &out) == .success,
               let s = out as? String { before = s }
        }
        if before == nil {
            var v: CFTypeRef?
            if AXUIElementCopyAttributeValue(el, kAXValueAttribute as CFString, &v) == .success, let s = v as? String {
                let ns = s as NSString
                if loc <= ns.length { before = ns.substring(with: NSRange(location: start, length: loc - start)) }
            }
        }
    }
    h.combine(before ?? "")
    return Caret(before: before, sig: h.finalize(), fid: Int(bitPattern: UInt(CFHash(el))))
}

func textBeforeCaret() -> String? { caret()?.before }

/// The word being typed: letters (and apostrophes) right before the caret.
func partialWord(_ before: String) -> String {
    var chars: [Character] = []
    for ch in before.reversed() {
        if ch.isLetter || ch == "'" || ch == "\u{2019}" { chars.append(ch) } else { break }
    }
    return String(chars.reversed())
}

func matchCase(_ s: String, like w: String) -> String {
    if w.count > 1, w == w.uppercased() { return s.uppercased() }
    if let f = w.first, f.isUppercase, let g = s.first { return g.uppercased() + s.dropFirst() }
    return s
}

/// QuickType-like: the spelling correction (if the word is misspelled), then
/// guesses and completions from macOS's spell checker; at most `limit`.
func wordSuggestions(_ word: String, limit: Int) -> [String] {
    guard word.count >= 2 else { return [] }
    let sc = NSSpellChecker.shared
    let range = NSRange(location: 0, length: (word as NSString).length)
    let lang = sc.language()
    let miss = sc.checkSpelling(of: word, startingAt: 0).location != NSNotFound
    let comps = sc.completions(forPartialWordRange: range, in: word, language: lang, inSpellDocumentWithTag: 0) ?? []
    var fixes: [String] = []
    if miss {
        if let c = sc.correction(forWordRange: range, in: word, language: lang, inSpellDocumentWithTag: 0) { fixes.append(c) }
        fixes += sc.guesses(forWordRange: range, in: word, language: lang, inSpellDocumentWithTag: 0) ?? []
    }
    // a half-typed word ("Hel") is better finished ("Hello") than corrected ("Hey"):
    // best completion first, then the correction, then the rest
    // ...unless that completion is a long way off ("teh" -> "the", not "tehsildar")
    var cands: [String]
    if comps.isEmpty || (!fixes.isEmpty && comps[0].count - word.count > 3) { cands = fixes.prefix(1) + comps + fixes.dropFirst() }
    else { cands = [comps[0]] + fixes.prefix(1) + comps.dropFirst() + fixes.dropFirst() }
    var seen = Set<String>(), out: [String] = []
    for c in cands where !c.isEmpty && !c.contains(".") && c.lowercased() != word.lowercased() && !seen.contains(c.lowercased()) {
        seen.insert(c.lowercased())
        out.append(matchCase(c, like: word))
        if out.count == limit { break }
    }
    return out
}

private let keySource = CGEventSource(stateID: .combinedSessionState)

func typeText(_ s: String) {
    let u = Array(s.utf16)
    var i = 0
    while i < u.count {
        let chunk = Array(u[i..<min(i + 16, u.count)])
        for down in [true, false] {
            let e = CGEvent(keyboardEventSource: keySource, virtualKey: 0, keyDown: down)
            e?.flags = []
            chunk.withUnsafeBufferPointer { e?.keyboardSetUnicodeString(stringLength: chunk.count, unicodeString: $0.baseAddress) }
            e?.post(tap: .cghidEventTap)
        }
        i += 16
    }
}

func backspace(_ n: Int) {
    for _ in 0..<n {
        for down in [true, false] {
            let e = CGEvent(keyboardEventSource: keySource, virtualKey: 51, keyDown: down)
            e?.flags = []
            e?.post(tap: .cghidEventTap)
        }
    }
}

// MARK: --osa-helper
// One request per stdin line (JSON), one reply per stdout line:
//   {"op":"osa","src":"<AppleScript>"} -> {"ok":true,"out":"<text>"} | {"ok":false,"err":"…","num":-1743}
//   {"op":"front"}                     -> {"ok":true,"out":"<frontmost bundle id>"}
// Compiled scripts are cached, so a repeated script costs one Apple Event, not
// an osascript launch + compile. Exits when stdin closes (the engine quit).
func runOsaHelper() -> Never {
    var cache: [String: NSAppleScript] = [:]
    var order: [String] = []
    let out = FileHandle.standardOutput
    func reply(_ obj: [String: Any]) {
        var d = (try? JSONSerialization.data(withJSONObject: obj)) ?? Data("{\"ok\":false}".utf8)
        d.append(0x0a)
        out.write(d)
    }
    func text(_ d: NSAppleEventDescriptor) -> String {
        if d.descriptorType == typeAEList {
            let n = d.numberOfItems
            return n < 1 ? "" : (1...n).compactMap { d.atIndex($0).map(text) }.joined(separator: ", ")
        }
        return d.stringValue ?? ""
    }
    func run(_ src: String) -> [String: Any] {
        var script = cache[src]
        if script == nil {
            guard let s = NSAppleScript(source: src) else { return ["ok": false, "err": "cannot create script", "num": -2700] }
            var err: NSDictionary?
            if !s.compileAndReturnError(&err) {
                return ["ok": false, "err": err?[NSAppleScript.errorMessage] as? String ?? "compile error",
                        "num": err?[NSAppleScript.errorNumber] as? Int ?? -2700]
            }
            cache[src] = s
            order.append(src)
            if order.count > 64 { cache.removeValue(forKey: order.removeFirst()) }
            script = s
        }
        var err: NSDictionary?
        let res = script!.executeAndReturnError(&err)
        if let err = err {
            return ["ok": false, "err": err[NSAppleScript.errorMessage] as? String ?? "execution error",
                    "num": err[NSAppleScript.errorNumber] as? Int ?? -2700]
        }
        return ["ok": true, "out": text(res)]
    }
    Thread.detachNewThread {
        while let line = readLine(strippingNewline: true) {
            guard let data = line.data(using: .utf8),
                  let req = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else {
                reply(["ok": false, "err": "bad request", "num": -50]); continue
            }
            // NSAppleScript and NSWorkspace belong on the main thread
            DispatchQueue.main.sync {
                autoreleasepool {
                    switch req["op"] as? String {
                    case "front":
                        reply(["ok": true, "out": NSWorkspace.shared.frontmostApplication?.bundleIdentifier ?? ""])
                    case "osa":
                        reply(run(req["src"] as? String ?? ""))
                    case "axTrusted":
                        reply(["ok": true, "out": axTrusted(prompt: req["prompt"] as? Bool ?? false) ? "yes" : "no"])
                    case "suggest":  // -> out: suggestions joined by "\n" (the typed word is not returned)
                        // edit: the caret is in a text field; fid/sig: which field, and a hash that
                        // changes as you type (how "typing started / stopped" is detected)
                        let limit = max(1, min(5, req["limit"] as? Int ?? 3))
                        let c = caret()
                        let word = c?.before.map(partialWord) ?? ""
                        reply(["ok": true, "out": wordSuggestions(word, limit: limit).joined(separator: "\n"),
                               "edit": c != nil, "fid": c?.fid ?? 0, "sig": c?.sig ?? 0])
                    case "complete":  // spell-checker only (no Accessibility): for tests
                        reply(["ok": true, "out": wordSuggestions(req["word"] as? String ?? "", limit: 5).joined(separator: "\n")])
                    case "accept":   // replace the word being typed with `text` + space
                        guard axTrusted(prompt: false), let text = req["text"] as? String else {
                            reply(["ok": false, "err": "Accessibility not allowed", "num": -1719]); break
                        }
                        let word = textBeforeCaret().map(partialWord) ?? ""
                        backspace(word.count)
                        typeText(text + " ")
                        reply(["ok": true, "out": ""])
                    case "type":
                        guard axTrusted(prompt: false), let text = req["text"] as? String else {
                            reply(["ok": false, "err": "Accessibility not allowed", "num": -1719]); break
                        }
                        typeText(text)
                        reply(["ok": true, "out": ""])
                    default:
                        reply(["ok": false, "err": "unknown op", "num": -50])
                    }
                }
            }
        }
        exit(0)
    }
    RunLoop.main.run()
    exit(0)
}

if CommandLine.arguments.dropFirst().first == "--osa-helper" {
    signal(SIGPIPE, SIG_IGN)
    runOsaHelper()
}

// Quit cleanly (restore plain MTMR) on `kill` too; logout/shutdown go through applicationShouldTerminate.
signal(SIGTERM, SIG_IGN)
let sigterm = DispatchSource.makeSignalSource(signal: SIGTERM, queue: .main)
sigterm.setEventHandler { NSApp.terminate(nil) }
sigterm.resume()

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.run()
