// Built-in MTMR. tools/build_app.sh compiles MTMR's own sources (pinned tag, MIT,
// github.com/Toxblh/MTMR) into the TouchFlex binary, all except MTMR's
// AppDelegate.swift. This file does the launch work that AppDelegate did, minus
// MTMR's status-bar menu, its Sparkle updater and its Customizer window:
// TouchFlex's menu and editor take their place.
//
// Only compiled into builds that include MTMR (the build passes -D BUILTIN_MTMR).
import AppKit
import ApplicationServices
import ServiceManagement

enum MTMRHost {
    static let standaloneBundleId = "Toxblh.MTMR"
    /// The MTMR release these sources come from (set by the build in Info.plist).
    static var version: String { Bundle.main.infoDictionary?["TFMTMRVersion"] as? String ?? "0.28" }

    private static var watcher: DispatchSourceFileSystemObject?
    private(set) static var started = false

    /// Same order as MTMR's applicationDidFinishLaunching: ask for Accessibility (key
    /// presses), show the Touch Bar, then watch items.json for changes.
    static func start() {
        guard !started else { return }
        started = true
        let key = kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String
        _ = AXIsProcessTrustedWithOptions([key: true] as CFDictionary)
        // First use of TouchBarController.shared loads items.json, creating it from
        // MTMR's default preset if it is missing, so the watcher below has a file to open.
        TouchBarController.shared.setupControlStripPresence()
        watchConfig()
    }

    /// MTMR's reloadOnDefaultConfigChanged: the engine overwrites items.json in place,
    /// and every write reloads the bar (coalesced over 150 ms by scheduleReload).
    private static func watchConfig() {
        let path = standardConfigPath
        let fd = open(path, O_EVTONLY)
        guard fd >= 0 else { NSLog("TouchFlex: cannot watch \(path)"); return }
        let src = DispatchSource.makeFileSystemObjectSource(fileDescriptor: fd, eventMask: .write,
                                                            queue: DispatchQueue(label: "touchflex.items-watch"))
        src.setEventHandler { DispatchQueue.main.async { TouchBarController.shared.scheduleReload(path: path) } }
        src.setCancelHandler { close(fd) }
        src.resume()
        watcher = src
    }

    // MARK: standalone MTMR.app

    static func standaloneRunning() -> [NSRunningApplication] {
        NSRunningApplication.runningApplications(withBundleIdentifier: standaloneBundleId)
    }

    /// Two MTMRs would both present a Touch Bar and fight over it. Returns true
    /// when no standalone MTMR is left running.
    @discardableResult
    static func resolveStandalone(asking: Bool) -> Bool {
        let running = standaloneRunning()
        if running.isEmpty { return true }
        if asking {
            let a = NSAlert()
            a.messageText = "Quit the separate MTMR app?"
            a.informativeText = "TouchFlex now includes MTMR, so the separate MTMR app isn't needed. " +
                "Two copies would fight over the Touch Bar.\n\nYour MTMR layout is kept. " +
                "To stop MTMR starting at login, remove it in System Settings → General → Login Items."
            a.addButton(withTitle: "Quit MTMR")
            a.addButton(withTitle: "Keep MTMR (TouchFlex uses it)")
            NSApp.activate(ignoringOtherApps: true)
            guard a.runModal() == .alertFirstButtonReturn else { return false }
        }
        running.forEach { $0.terminate() }
        for _ in 0..<40 where !standaloneRunning().isEmpty { Thread.sleep(forTimeInterval: 0.1) }
        standaloneRunning().forEach { $0.forceTerminate() }
        return standaloneRunning().isEmpty
    }

    // MARK: MTMR's settings, shown in TouchFlex's menu

    static var controlStripHidden: Bool {
        get { !AppSettings.showControlStripState }
        set { AppSettings.showControlStripState = !newValue; TouchBarController.shared.resetControlStrip() }
    }
    static var hapticFeedback: Bool {
        get { AppSettings.hapticFeedbackState }
        set { AppSettings.hapticFeedbackState = newValue }
    }
    static var gestures: Bool {
        get { AppSettings.multitouchGestures }
        set { AppSettings.multitouchGestures = newValue; TouchBarController.shared.basicView?.legacyGesturesEnabled = newValue }
    }

    // MARK: start at login (MTMR's toggle, now for TouchFlex)

    static var startsAtLogin: NSControl.StateValue {
        if #available(macOS 13.0, *) {
            switch SMAppService.mainApp.status {
            case .enabled: return .on
            case .requiresApproval: return .mixed
            default: return .off
            }
        }
        return LaunchAtLoginController().launchAtLogin ? .on : .off
    }

    static func toggleStartAtLogin() {
        if #available(macOS 13.0, *) {
            let service = SMAppService.mainApp
            do {
                switch service.status {
                case .enabled: try service.unregister()
                case .requiresApproval: SMAppService.openSystemSettingsLoginItems()
                default: try service.register()
                }
            } catch { NSLog("TouchFlex: changing start at login failed: \(error)") }
        } else {
            let c = LaunchAtLoginController()
            c.setLaunchAtLogin(!c.launchAtLogin, for: URL(fileURLWithPath: Bundle.main.bundlePath))
        }
    }
}
