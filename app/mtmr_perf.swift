// Shared, leak-free back ends for MTMR's live widgets (clock, brightness and volume
// sliders, toggle icons), compiled into builds that include MTMR (-D BUILTIN_MTMR).
//
// Why this exists: MTMR built a new widget for every item on every app switch, and
// each clock / brightness slider started a repeating Timer that held its widget
// strongly, and each volume slider added CoreAudio listener blocks it could never
// remove. Nothing was ever freed. After three days a running TouchFlex held ~480
// brightness sliders (each asking CoreDisplay for the brightness twice a second),
// ~480 volume sliders (all re-reading the volume on the main thread whenever it
// changed: the slider lag) and ~460 clocks redrawing every second.
//
// Here there is one timer, one brightness poller and one set of CoreAudio listeners
// for the whole app. Widgets subscribe without being retained, slow calls run off
// the main thread, and everything stops while the screen is asleep.
#if BUILTIN_MTMR
import AppKit
import AudioToolbox
import CoreAudio

extension Notification.Name {
    static let touchFlexDisplayAwakeChanged = Notification.Name("TouchFlexDisplayAwakeChanged")
}

/// Whether the Touch Bar can be seen: false while the displays sleep, the Mac
/// sleeps or another user has the session. (A closed lid unloads every item in
/// MTMRHost.suspend instead.) `awake` may be read from any thread.
final class TouchBarPower {
    static let shared = TouchBarPower()

    private let lock = NSLock()
    private var _awake = true
    var awake: Bool { lock.lock(); defer { lock.unlock() }; return _awake }

    private init() {
        let nc = NSWorkspace.shared.notificationCenter
        let off: [Notification.Name] = [NSWorkspace.screensDidSleepNotification, NSWorkspace.willSleepNotification,
                                        NSWorkspace.sessionDidResignActiveNotification]
        let on: [Notification.Name] = [NSWorkspace.screensDidWakeNotification, NSWorkspace.didWakeNotification,
                                       NSWorkspace.sessionDidBecomeActiveNotification]
        off.forEach { nc.addObserver(forName: $0, object: nil, queue: .main) { [weak self] _ in self?.set(false) } }
        on.forEach { nc.addObserver(forName: $0, object: nil, queue: .main) { [weak self] _ in self?.set(true) } }
    }

    private func set(_ value: Bool) {
        lock.lock()
        let changed = _awake != value
        _awake = value
        lock.unlock()
        if changed { NotificationCenter.default.post(name: .touchFlexDisplayAwakeChanged, object: self) }
    }
}

/// One main-thread timer, aligned to the start of each second, for every widget
/// that refreshes on a schedule. Subscribers are held weakly and the timer only
/// exists while someone is subscribed and the screen is awake.
final class TouchBarTicker {
    static let shared = TouchBarTicker()

    private final class Subscriber {
        weak var owner: AnyObject?
        let every: Int
        let fire: () -> Void
        init(owner: AnyObject, every: Int, fire: @escaping () -> Void) {
            self.owner = owner; self.every = every; self.fire = fire
        }
    }

    private var subscribers: [ObjectIdentifier: Subscriber] = [:]
    private var timer: Timer?
    private var tick = 0

    private init() {
        NotificationCenter.default.addObserver(forName: .touchFlexDisplayAwakeChanged, object: nil, queue: .main) { [weak self] _ in
            guard let self = self else { return }
            self.update()
            if TouchBarPower.shared.awake { self.fire(all: true) } // the clock is right the moment the screen wakes
        }
    }

    /// Calls `fire` on the main thread every `seconds` seconds (and never once
    /// `owner` is gone). `fire` must capture its owner weakly. Main thread only.
    func add(_ owner: AnyObject, every seconds: Double = 1, fire: @escaping () -> Void) {
        subscribers[ObjectIdentifier(owner)] = Subscriber(owner: owner, every: max(1, Int(seconds.rounded())), fire: fire)
        update()
    }

    func remove(_ owner: AnyObject) {
        subscribers[ObjectIdentifier(owner)] = nil
        update()
    }

    private func update() {
        let wanted = !subscribers.isEmpty && TouchBarPower.shared.awake
        if wanted, timer == nil {
            let start = Date(timeIntervalSinceReferenceDate: Date.timeIntervalSinceReferenceDate.rounded(.up) + 0.02)
            let t = Timer(fire: start, interval: 1, repeats: true) { [weak self] _ in self?.fire(all: false) }
            t.tolerance = 0.1 // lets macOS coalesce this wake-up with others
            RunLoop.main.add(t, forMode: .common)
            timer = t
        } else if !wanted, let t = timer {
            t.invalidate()
            timer = nil
        }
    }

    private func fire(all: Bool) {
        tick &+= 1
        var gone: [ObjectIdentifier] = []
        for (key, s) in subscribers {
            guard s.owner != nil else { gone.append(key); continue }
            if all || tick % s.every == 0 { s.fire() }
        }
        if !gone.isEmpty {
            gone.forEach { subscribers[$0] = nil }
            update()
        }
    }
}

/// Fans a value out to weakly held subscribers on the main thread.
private final class Subscribers<Value> {
    private final class Entry {
        weak var owner: AnyObject?
        let fn: (Value) -> Void
        init(_ owner: AnyObject, _ fn: @escaping (Value) -> Void) { self.owner = owner; self.fn = fn }
    }
    private var entries: [ObjectIdentifier: Entry] = [:]
    var isEmpty: Bool { entries.values.allSatisfy { $0.owner == nil } }
    func add(_ owner: AnyObject, _ fn: @escaping (Value) -> Void) { entries[ObjectIdentifier(owner)] = Entry(owner, fn) }
    func remove(_ owner: AnyObject) { entries[ObjectIdentifier(owner)] = nil }
    func send(_ v: Value) {
        entries = entries.filter { $0.value.owner != nil }
        entries.values.forEach { $0.fn(v) }
    }
}

/// Runs the latest of a burst of values on a serial queue: while one call is in
/// flight, newer values replace older ones instead of queueing up. A slider drag
/// sends dozens of values a second; only the newest needs to reach the hardware.
/// Writes are also spaced 1/120 s apart, because DisplayServices returns before the
/// panel has changed: measured on a MacBookPro15,1, the panel keeps up with 250 writes
/// a second but not 500. Keep the cap well above the touch rate (~60 Hz): a 60 Hz cap
/// beat against it, delaying writes by up to 18 ms and skipping one in eight.
/// The last value is always written.
private final class LatestValueWriter<Value> {
    private static var interval: Double { 1.0 / 120 }
    private let queue: DispatchQueue
    private let write: (Value) -> Void
    private let lock = NSLock()
    private var pending: Value?
    private var draining = false

    init(queue: DispatchQueue, write: @escaping (Value) -> Void) { self.queue = queue; self.write = write }

    func submit(_ value: Value) {
        lock.lock()
        pending = value
        let start = !draining
        draining = true
        lock.unlock()
        if start { queue.async { self.drain() } }
    }

    private func drain() {
        while true {
            lock.lock()
            guard let v = pending else { draining = false; lock.unlock(); return }
            pending = nil
            lock.unlock()
            let start = CACurrentMediaTime()
            write(v)
            let spare = Self.interval - (CACurrentMediaTime() - start)
            if spare > 0 { Thread.sleep(forTimeInterval: spare) }
        }
    }
}

// MARK: - Brightness

/// The built-in display's brightness, read by one poller for every slider, off
/// the main thread, only while a slider exists and the screen is awake.
final class BrightnessMonitor {
    static let shared = BrightnessMonitor()

    /// 0...1, last value read or set. Main thread.
    private(set) var level: Float = 0.5
    private var subscribers = Subscribers<Float>()
    private var pollEvery: Double = 1
    private var readInFlight = false
    private var lastUserChange: CFTimeInterval = 0
    private let queue = DispatchQueue(label: "touchflex.brightness", qos: .userInteractive)
    private lazy var writer = LatestValueWriter<Float>(queue: queue) { [unowned self] v in self.backendSet(v) }

    // backend state: touched on `queue` only
    private enum Backend { case unknown, displayServices, coreDisplay, ioKit }
    private var backend = Backend.unknown
    private var cachedDisplay: CGDirectDisplayID?

    private typealias DSGet = @convention(c) (CGDirectDisplayID, UnsafeMutablePointer<Float>) -> Int32
    private typealias DSSet = @convention(c) (CGDirectDisplayID, Float) -> Int32
    private static let displayServices: (get: DSGet, set: DSSet)? = {
        guard let h = dlopen("/System/Library/PrivateFrameworks/DisplayServices.framework/DisplayServices", RTLD_LAZY),
              let g = dlsym(h, "DisplayServicesGetBrightness"), let s = dlsym(h, "DisplayServicesSetBrightness") else { return nil }
        return (unsafeBitCast(g, to: DSGet.self), unsafeBitCast(s, to: DSSet.self))
    }()

    private init() {
        NotificationCenter.default.addObserver(forName: NSApplication.didChangeScreenParametersNotification, object: nil, queue: nil) { [weak self] _ in
            self?.queue.async { self?.cachedDisplay = nil }
        }
        // one synchronous read so the first slider starts at the right place
        level = queue.sync { backendGet() ?? 0.5 }
    }

    /// Main thread. `every` is the widget's refreshInterval, raised to at least 2 s:
    /// the slider only has to catch up with the brightness keys, and each read is a
    /// round trip to corebrightnessd. (MTMR's default was 0.5 s per slider.)
    func subscribe(_ owner: AnyObject, every: Double, _ fn: @escaping (Float) -> Void) {
        let first = subscribers.isEmpty
        subscribers.add(owner, fn)
        let e = max(2, every)
        pollEvery = first ? e : min(pollEvery, e)
        TouchBarTicker.shared.add(self, every: pollEvery) { [weak self] in self?.poll() }
    }

    func unsubscribe(_ owner: AnyObject) {
        subscribers.remove(owner)
        if subscribers.isEmpty { TouchBarTicker.shared.remove(self) }
    }

    /// The user moved a slider. Main thread.
    func set(_ value: Float) {
        level = value
        lastUserChange = CACurrentMediaTime()
        writer.submit(value)
        subscribers.send(value) // any other slider on the bar follows; the dragged one ignores it
    }

    private var userIsChanging: Bool { CustomSlider.isTracking || CACurrentMediaTime() - lastUserChange <= 1 }

    private func poll() {
        if subscribers.isEmpty { TouchBarTicker.shared.remove(self); return }
        // skip while (or just after) the user drags: the hardware lags behind the finger
        guard !readInFlight, !userIsChanging else { return }
        readInFlight = true
        queue.async { [weak self] in
            guard let self = self else { return }
            let v = self.backendGet()
            DispatchQueue.main.async {
                self.readInFlight = false
                guard let v = v, !self.userIsChanging, abs(v - self.level) > 0.004 else { return }
                self.level = v
                self.subscribers.send(v)
            }
        }
    }

    // MARK: backend (queue only)

    /// The built-in panel (the Touch Bar's), else the main display. Cached until
    /// the display configuration changes: asking WindowServer on every poll is waste.
    private var display: CGDirectDisplayID {
        if let d = cachedDisplay { return d }
        var count: UInt32 = 0
        var ids = [CGDirectDisplayID](repeating: 0, count: 16)
        var d = CGMainDisplayID()
        if CGGetActiveDisplayList(16, &ids, &count) == .success,
           let builtin = ids.prefix(Int(count)).first(where: { CGDisplayIsBuiltin($0) != 0 }) { d = builtin }
        cachedDisplay = d
        return d
    }

    /// Tries DisplayServices (Apple silicon), then CoreDisplay (Intel), then IOKit,
    /// once; afterwards only the one that worked is called. Before, every read
    /// made a failing DisplayServices XPC call and then a CoreDisplay one.
    private func backendGet() -> Float? {
        let d = display
        if backend == .unknown || backend == .displayServices, let ds = Self.displayServices {
            var v: Float = 0
            if ds.get(d, &v) == 0 { backend = .displayServices; return v }
            if backend == .displayServices { backend = .unknown }
        }
        if backend == .unknown || backend == .coreDisplay {
            let v = Float(CoreDisplay_Display_GetUserBrightness(Int32(bitPattern: d)))
            if v > 0 { backend = .coreDisplay; return v }
        }
        let service = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("IODisplayConnect"))
        guard service != 0 else { return nil }
        defer { IOObjectRelease(service) }
        var v: Float = 0
        guard IODisplayGetFloatParameter(service, 0, kIODisplayBrightnessKey as CFString, &v) == kIOReturnSuccess else { return nil }
        backend = .ioKit
        return v
    }

    private func backendSet(_ v: Float) {
        if backend == .unknown { _ = backendGet() }
        let d = display
        switch backend {
        case .displayServices:
            if let ds = Self.displayServices, ds.set(d, v) == 0 { return }
            CoreDisplay_Display_SetUserBrightness(Int32(bitPattern: d), Double(v))
        case .coreDisplay, .unknown:
            CoreDisplay_Display_SetUserBrightness(Int32(bitPattern: d), Double(v))
        case .ioKit:
            let service = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("IODisplayConnect"))
            if service != 0 {
                IODisplaySetFloatParameter(service, 0, kIODisplayBrightnessKey as CFString, v)
                IOObjectRelease(service)
            }
        }
    }
}

// MARK: - Volume

/// The default output device's volume. CoreAudio pushes changes (no polling); one
/// set of listeners serves every slider and follows the default device.
final class VolumeMonitor {
    static let shared = VolumeMonitor()

    /// 0...1. Main thread.
    private(set) var level: Float = 0.5
    private var subscribers = Subscribers<Float>()
    private var lastUserChange: CFTimeInterval = 0
    private var recheckPending = false

    private let queue = DispatchQueue(label: "touchflex.volume", qos: .userInteractive)
    private lazy var writer = LatestValueWriter<Float>(queue: queue) { [unowned self] v in self.write(v) }
    // queue only
    private var device = AudioObjectID(kAudioObjectUnknown)
    private var muted: Bool?
    private lazy var volumeListener: AudioObjectPropertyListenerBlock = { [weak self] _, _ in self?.publish() }
    private lazy var muteListener: AudioObjectPropertyListenerBlock = { [weak self] _, _ in self?.muted = nil }
    private lazy var deviceListener: AudioObjectPropertyListenerBlock = { [weak self] _, _ in self?.attachToDefaultDevice(); self?.publish() }

    private static var defaultDeviceAddress = AudioObjectPropertyAddress(
        mSelector: kAudioHardwarePropertyDefaultOutputDevice, mScope: kAudioObjectPropertyScopeGlobal, mElement: kAudioObjectPropertyElementMain)
    private static var volumeAddress = AudioObjectPropertyAddress(
        mSelector: kAudioHardwareServiceDeviceProperty_VirtualMainVolume, mScope: kAudioDevicePropertyScopeOutput, mElement: kAudioObjectPropertyElementMain)
    private static var muteAddress = AudioObjectPropertyAddress(
        mSelector: kAudioDevicePropertyMute, mScope: kAudioDevicePropertyScopeOutput, mElement: kAudioObjectPropertyElementMain)

    private init() {
        level = queue.sync { () -> Float in
            AudioObjectAddPropertyListenerBlock(AudioObjectID(kAudioObjectSystemObject), &Self.defaultDeviceAddress, queue, deviceListener)
            attachToDefaultDevice()
            return read() ?? 0.5
        }
    }

    func subscribe(_ owner: AnyObject, _ fn: @escaping (Float) -> Void) { subscribers.add(owner, fn) }
    func unsubscribe(_ owner: AnyObject) { subscribers.remove(owner) }

    /// The user moved a slider. Main thread; returns at once.
    func set(_ value: Float) {
        level = value
        lastUserChange = CACurrentMediaTime()
        writer.submit(value)
        subscribers.send(value) // any other slider on the bar follows; the dragged one ignores it
    }

    // MARK: queue only

    private func attachToDefaultDevice() {
        if device != kAudioObjectUnknown {
            AudioObjectRemovePropertyListenerBlock(device, &Self.volumeAddress, queue, volumeListener)
            AudioObjectRemovePropertyListenerBlock(device, &Self.muteAddress, queue, muteListener)
        }
        var id = AudioObjectID(kAudioObjectUnknown)
        var size = UInt32(MemoryLayout<AudioObjectID>.size)
        AudioObjectGetPropertyData(AudioObjectID(kAudioObjectSystemObject), &Self.defaultDeviceAddress, 0, nil, &size, &id)
        device = id
        muted = nil
        guard id != kAudioObjectUnknown else { return }
        AudioObjectAddPropertyListenerBlock(id, &Self.volumeAddress, queue, volumeListener)
        AudioObjectAddPropertyListenerBlock(id, &Self.muteAddress, queue, muteListener)
    }

    private func read() -> Float? {
        guard device != kAudioObjectUnknown else { return nil }
        var v: Float32 = 0
        var size = UInt32(MemoryLayout<Float32>.size)
        guard AudioObjectGetPropertyData(device, &Self.volumeAddress, 0, nil, &size, &v) == noErr else { return nil }
        return v
    }

    private func publish() {
        guard let v = read() else { return }
        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            // a drag's own changes echo back late; showing them would make the knob jump
            // back. Look again once things are quiet, so a real change is not missed.
            if CustomSlider.isTracking || CACurrentMediaTime() - self.lastUserChange <= 0.4 {
                guard !self.recheckPending else { return }
                self.recheckPending = true
                self.queue.asyncAfter(deadline: .now() + 0.5) { [weak self] in
                    DispatchQueue.main.async { self?.recheckPending = false }
                    self?.publish()
                }
                return
            }
            guard abs(v - self.level) > 0.001 else { return }
            self.level = v
            self.subscribers.send(v)
        }
    }

    private func write(_ value: Float) {
        guard device != kAudioObjectUnknown else { return }
        // mute exactly when the slider reaches zero; the old code wrote the mute
        // property on every step of every drag
        let shouldMute = value <= 0
        if muted == nil {
            var m: UInt32 = 0
            var size = UInt32(MemoryLayout<UInt32>.size)
            if AudioObjectGetPropertyData(device, &Self.muteAddress, 0, nil, &size, &m) == noErr { muted = m != 0 }
        }
        if muted != shouldMute {
            var m: UInt32 = shouldMute ? 1 : 0
            if AudioObjectSetPropertyData(device, &Self.muteAddress, 0, nil, UInt32(MemoryLayout<UInt32>.size), &m) == noErr { muted = shouldMute }
        }
        var v = Float32(value)
        AudioObjectSetPropertyData(device, &Self.volumeAddress, 0, nil, UInt32(MemoryLayout<Float32>.size), &v)
    }
}
#endif

// MARK: - File-driven scripts

/// Re-runs TouchFlex's file-driven Touch Bar scripts (tab slots, text
/// suggestions, now-playing and usage cards) when the files they read change,
/// instead of every 0.5-1 s. A script opts in with lines like
///     -- touchflex-watch /Users/me/.touchflex/tabs/com.brave.Browser/slots.txt
/// The agent replaces those files atomically (write + rename), which changes
/// their directory, so one kqueue source per directory is enough. A 15 s
/// heartbeat catches time-based conditions (has the agent stopped?) and
/// directories that did not exist yet. Nothing runs while the screen sleeps;
/// everything runs once when it wakes.
final class TouchFlexFileWatch {
    static let shared = TouchFlexFileWatch()
    static let marker = "-- touchflex-watch "
    static let heartbeat: TimeInterval = 15

    private final class Subscriber {
        weak var owner: AnyObject?
        let dirs: Set<String>
        let fire: () -> Void
        init(owner: AnyObject, dirs: Set<String>, fire: @escaping () -> Void) {
            self.owner = owner; self.dirs = dirs; self.fire = fire
        }
    }

    private let queue = DispatchQueue(label: "touchflex.filewatch")
    private var subscribers: [ObjectIdentifier: Subscriber] = [:]
    private var sources: [String: DispatchSourceFileSystemObject] = [:]
    private var pending = Set<String>()
    private var flushScheduled = false
    private var timer: DispatchSourceTimer?

    private init() {
        NotificationCenter.default.addObserver(forName: .touchFlexDisplayAwakeChanged, object: nil, queue: nil) { [weak self] _ in
            self?.queue.async {
                guard let self = self else { return }
                self.updateTimer()
                if TouchBarPower.shared.awake { self.fireAll() }
            }
        }
    }

    /// The files a script asked to be watched (its "-- touchflex-watch" lines).
    static func paths(in script: String) -> [String] {
        return script.split(separator: "\n").compactMap { line in
            line.hasPrefix(marker) ? String(line.dropFirst(marker.count)).trimmingCharacters(in: .whitespaces) : nil
        }.filter { $0.hasPrefix("/") }
    }

    /// Calls `fire` (on a background queue) whenever a file in the directories of
    /// `paths` changes, and every 15 s. `fire` must capture its owner weakly.
    func add(_ owner: AnyObject, paths: [String], fire: @escaping () -> Void) {
        let dirs = Set(paths.map { ($0 as NSString).deletingLastPathComponent })
        let key = ObjectIdentifier(owner)
        let sub = Subscriber(owner: owner, dirs: dirs, fire: fire)
        queue.async {
            self.subscribers[key] = sub
            dirs.forEach(self.watch)
            self.updateTimer()
        }
    }

    func remove(_ owner: AnyObject) {
        let key = ObjectIdentifier(owner)
        queue.async {
            self.subscribers[key] = nil
            self.prune()
        }
    }

    private func watch(_ dir: String) {
        guard sources[dir] == nil else { return }
        let fd = open(dir, O_EVTONLY)
        guard fd >= 0 else { return } // not there yet: retried on the heartbeat
        let src = DispatchSource.makeFileSystemObjectSource(fileDescriptor: fd, eventMask: [.write, .delete, .rename], queue: queue)
        src.setEventHandler { [weak self, weak src] in
            guard let self = self, let src = src else { return }
            if !src.data.isDisjoint(with: [.delete, .rename]) { // the directory itself went away
                src.cancel()
                self.sources[dir] = nil
            }
            self.changed(dir)
        }
        src.setCancelHandler { close(fd) }
        sources[dir] = src
        src.resume()
    }

    private func changed(_ dir: String) {
        pending.insert(dir)
        guard !flushScheduled else { return }
        flushScheduled = true
        // the agent writes several files in a row: run each script once for the batch
        queue.asyncAfter(deadline: .now() + 0.03) { [weak self] in self?.flush() }
    }

    private func flush() {
        flushScheduled = false
        let dirs = pending
        pending.removeAll()
        guard TouchBarPower.shared.awake else { return }
        for s in subscribers.values where s.owner != nil && !s.dirs.isDisjoint(with: dirs) { s.fire() }
    }

    private func fireAll() {
        prune()
        subscribers.values.forEach { $0.fire() }
    }

    private func prune() {
        subscribers = subscribers.filter { $0.value.owner != nil }
        let wanted = subscribers.values.reduce(into: Set<String>()) { $0.formUnion($1.dirs) }
        for (dir, src) in sources where !wanted.contains(dir) {
            src.cancel()
            sources[dir] = nil
        }
        updateTimer()
    }

    private func updateTimer() {
        let wanted = !subscribers.isEmpty && TouchBarPower.shared.awake
        if wanted, timer == nil {
            let t = DispatchSource.makeTimerSource(queue: queue)
            t.schedule(deadline: .now() + Self.heartbeat, repeating: Self.heartbeat, leeway: .seconds(2))
            t.setEventHandler { [weak self] in
                guard let self = self else { return }
                self.subscribers.values.flatMap { $0.dirs }.forEach(self.watch)
                self.fireAll()
            }
            t.resume()
            timer = t
        } else if !wanted, let t = timer {
            t.cancel()
            timer = nil
        }
    }
}
