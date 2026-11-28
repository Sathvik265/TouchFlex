// TouchFlex.app - menu bar app around the TouchFlex engine.
//
//  * Launch: starts the engine (python3 -m touchflex serve, bundled in
//    Contents/Resources/app) and applies your profiles to MTMR.
//  * The editor opens in its own window (WKWebView on 127.0.0.1).
//  * Quit: restores your plain MTMR configuration (the items.json you had
//    before TouchFlex, or your later edits to it) and stops the engine, so
//    only normal MTMR is left running.
import AppKit
import WebKit

let PORT = Int(ProcessInfo.processInfo.environment["TOUCHFLEX_PORT"] ?? "") ?? 8765  // override only for testing
let BASE = "http://127.0.0.1:\(PORT)"

final class AppDelegate: NSObject, NSApplicationDelegate, NSWindowDelegate, WKUIDelegate, WKNavigationDelegate, WKDownloadDelegate {
    private var status: NSStatusItem!
    private var engine: Process?
    private var window: NSWindow?
    private var webView: WKWebView?
    private var active = false
    private var stateLine = NSMenuItem(title: "Starting…", action: nil, keyEquivalent: "")
    private var pauseItem = NSMenuItem(title: "Pause (show plain MTMR)", action: #selector(togglePause), keyEquivalent: "p")
    private var quitting = false

    private var info: [String: Any] { Bundle.main.infoDictionary ?? [:] }
    private var python: String { info["TFPython"] as? String ?? "/usr/bin/python3" }
    private var appDir: String { (Bundle.main.resourcePath ?? "") + "/app" }
    private var logPath: String { NSHomeDirectory() + "/.touchflex/logs/app.log" }

    // MARK: launch
    func applicationDidFinishLaunching(_ note: Notification) {
        NSApp.setActivationPolicy(.accessory)
        buildMenu()
        buildKeyMenu()
        DispatchQueue.global().async {
            let ok = self.ensureEngine()
            DispatchQueue.main.async {
                guard ok else {
                    self.setState("Engine failed to start — see ~/.touchflex/logs/app.log")
                    self.openLog(nil)
                    return
                }
                self.applyProfiles(nil)
                if UserDefaults.standard.bool(forKey: "openedBefore") == false {
                    UserDefaults.standard.set(true, forKey: "openedBefore")
                    self.openEditor(nil)
                }
            }
        }
    }

    private func buildMenu() {
        status = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        if let button = status.button {
            button.image = NSImage(systemSymbolName: "rectangle.split.3x1.fill", accessibilityDescription: "TouchFlex")
            button.image?.isTemplate = true
        }
        let menu = NSMenu()
        stateLine.isEnabled = false
        menu.addItem(stateLine)
        menu.addItem(.separator())
        menu.addItem(item("Open Editor", #selector(openEditor), "e"))
        menu.addItem(item("Open Editor in Browser", #selector(openInBrowser), ""))
        menu.addItem(.separator())
        menu.addItem(item("Apply Profiles Now", #selector(applyProfiles), "a"))
        pauseItem.target = self
        menu.addItem(pauseItem)
        menu.addItem(.separator())
        menu.addItem(item("Show Log", #selector(openLog), ""))
        menu.addItem(item("Quit TouchFlex (restore plain MTMR)", #selector(quit), "q"))
        status.menu = menu
    }

    private func item(_ title: String, _ sel: Selector, _ key: String) -> NSMenuItem {
        let i = NSMenuItem(title: title, action: sel, keyEquivalent: key)
        i.target = self
        return i
    }

    private func setState(_ s: String) { stateLine.title = s }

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
            pauseItem.title = "Pause (show plain MTMR)"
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
                setState("Paused — plain MTMR is showing")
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
        // menu-bar only: no Dock icon, even while the editor is open
        window?.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    /// Hidden main menu so ⌘C/⌘V/⌘X/⌘A/⌘Z and ⌘W work in the editor without a Dock icon.
    private func buildKeyMenu() {
        let main = NSMenu()
        let appItem = NSMenuItem()
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "Close Window", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        appItem.submenu = appMenu
        main.addItem(appItem)
        let editItem = NSMenuItem()
        let edit = NSMenu(title: "Edit")
        edit.addItem(withTitle: "Undo", action: Selector(("undo:")), keyEquivalent: "z")
        let redo = edit.addItem(withTitle: "Redo", action: Selector(("redo:")), keyEquivalent: "z")
        redo.keyEquivalentModifierMask = [.command, .shift]
        edit.addItem(withTitle: "Cut", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        edit.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        edit.addItem(withTitle: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        edit.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editItem.submenu = edit
        main.addItem(editItem)
        NSApp.mainMenu = main
    }

    @objc func quit() { NSApp.terminate(nil) }

    // MARK: quit -> plain MTMR
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        if quitting { return .terminateNow }
        quitting = true
        setState("Restoring plain MTMR…")
        let (code, res) = post("/api/restore", ["confirm": true], timeout: 8)
        if code != 200 {
            // engine not reachable: restore directly
            let p = Process()
            p.executableURL = URL(fileURLWithPath: python)
            p.arguments = ["-m", "touchflex", "restore"]
            p.currentDirectoryURL = URL(fileURLWithPath: appDir)
            p.environment = ["PYTHONPATH": appDir, "HOME": NSHomeDirectory()]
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

// Quit cleanly (restore plain MTMR) on `kill` too; logout/shutdown go through applicationShouldTerminate.
signal(SIGTERM, SIG_IGN)
let sigterm = DispatchSource.makeSignalSource(signal: SIGTERM, queue: .main)
sigterm.setEventHandler { NSApp.terminate(nil) }
sigterm.resume()

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.run()
