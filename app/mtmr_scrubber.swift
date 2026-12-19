// TouchFlex's scrubbers for the built-in MTMR: a video timeline you drag to seek, and
// a photo slider you drag to step through photos. Compiled into builds that include
// MTMR (-D BUILTIN_MTMR).
//
// An item opts in with a "touchflexScrubber" object on an ordinary
// appleScriptTitledButton, so a plain MTMR (which ignores unknown keys) still loads
// the file and shows the button's own script instead (a text timer, or nothing):
//
//   {"type": "appleScriptTitledButton", "source": {"inline": "<fallback>"},
//    "touchflexScrubber": {"mode": "timeline",
//                          "read": {"inline": "<AppleScript: position TAB duration TAB playing, or \"\">"},
//                          "seek": {"inline": "<AppleScript with %POSITION% (seconds)>"},
//                          "refreshInterval": 1, "showTime": true, "accent": "#ffffff"}}
//   {"type": "appleScriptTitledButton", "source": {"inline": "return \"\""},
//    "touchflexScrubber": {"mode": "jog", "stepWidth": 22, "keycodes": [123, 124], "accent": "#ffd60a"}}
//
// TouchBarController.createItem asks TouchFlexScrubberItem.make first (see
// app/mtmr-patches/touchflex.patch). Both modes are an NSSlider, like MTMR's volume
// slider, so touches arrive the way they already do for sliders; the cell does its own
// tracking and drawing.
//   * timeline: the read script runs every refreshInterval on MTMR's AppleScript
//     queue (not while the screen sleeps). Dragging seeks continuously; seeks are
//     coalesced (only the newest position is sent while one is in flight), and polls
//     are ignored until the player has caught up, so the playhead does not jump back.
//     The item hides itself while the read script returns "".
//   * jog: a ruler that scrolls under your finger; every stepWidth points sends one
//     key press (keycodes[0] dragging left, keycodes[1] dragging right) to the
//     frontmost app, with a haptic tick. Photos, Preview and Finder's Quick Look step
//     through pictures with the arrow keys.
#if BUILTIN_MTMR
import AppKit

struct TouchFlexScrubberConfig {
    enum Mode: String { case timeline, jog }

    let mode: Mode
    let read: String?
    let seek: String?
    let interval: TimeInterval
    let showTime: Bool
    let accent: NSColor
    let background: NSColor?
    let width: CGFloat?
    let stepWidth: CGFloat
    let keycodes: (CGKeyCode, CGKeyCode)

    /// nil unless the item's JSON has a usable "touchflexScrubber" object.
    init?(json: String) {
        guard json.contains("touchflexScrubber"),
              let data = json.data(using: .utf8),
              let item = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any],
              let s = item["touchflexScrubber"] as? [String: Any],
              let mode = Mode(rawValue: s["mode"] as? String ?? "") else { return nil }
        func script(_ key: String) -> String? {
            guard let src = s[key] as? [String: Any], let text = src["inline"] as? String, !text.isEmpty else { return nil }
            return text
        }
        self.mode = mode
        read = script("read")
        seek = script("seek")
        if mode == .timeline && (read == nil || seek == nil) { return nil }
        interval = max(0.25, min(10, (s["refreshInterval"] as? NSNumber)?.doubleValue ?? 1))
        showTime = (s["showTime"] as? Bool) ?? true
        accent = (s["accent"] as? String)?.hexColor ?? .white
        background = (item["background"] as? String)?.hexColor
        width = (item["width"] as? NSNumber).map { CGFloat($0.doubleValue) }
        stepWidth = CGFloat(max(6, min(120, (s["stepWidth"] as? NSNumber)?.doubleValue ?? 22)))
        let codes = (s["keycodes"] as? [NSNumber])?.map { CGKeyCode(truncatingIfNeeded: $0.intValue) } ?? []
        keycodes = codes.count == 2 ? (codes[0], codes[1]) : (123, 124)  // left / right arrow
    }
}

final class TouchFlexScrubberItem: NSCustomTouchBarItem {
    /// The scrubber for an item definition, or nil to build the item as MTMR would.
    static func make(identifier: NSTouchBarItem.Identifier, json: String?) -> NSTouchBarItem? {
        guard let json = json, let config = TouchFlexScrubberConfig(json: json) else { return nil }
        return TouchFlexScrubberItem(identifier: identifier, config: config)
    }

    private let config: TouchFlexScrubberConfig
    private let slider: TouchFlexScrubberSlider
    private var widthConstraint: NSLayoutConstraint!

    // appleScriptQueue only
    private var readScript: NSAppleScript?
    private var seekInFlight = false
    private var pendingSeek: Double?

    // main thread only
    private var holdUntil = Date.distantPast   // ignore polls until a seek has landed

    init(identifier: NSTouchBarItem.Identifier, config: TouchFlexScrubberConfig) {
        self.config = config
        slider = TouchFlexScrubberSlider(config: config)
        super.init(identifier: identifier)
        view = slider
        // one width constraint, set to 0 to hide (a second, conflicting one would be broken at random)
        widthConstraint = view.widthAnchor.constraint(equalToConstant: config.width ?? slider.intrinsicContentSize.width)
        widthConstraint.isActive = true
        let cell = slider.scrubCell
        cell.onSeek = { [weak self] seconds, final in self?.userSeek(seconds, final: final) }
        cell.onStep = { [weak self] direction in self?.step(direction) }
        if config.mode == .timeline, let source = config.read {
            widthConstraint.constant = 0   // shown once something is playing
            DispatchQueue.appleScriptQueue.async { [weak self] in
                let script = NSAppleScript(source: source)
                var error: NSDictionary?
                guard script?.compileAndReturnError(&error) == true else {
                    NSLog("TouchFlex scrubber: read script does not compile: \(error ?? [:])")
                    return
                }
                self?.readScript = script
                self?.poll()
            }
        }
    }

    required init?(coder _: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    // MARK: timeline

    /// appleScriptQueue: run the read script, show the result, schedule the next run.
    private func poll() {
        if TouchBarPower.shared.awake, let script = readScript {
            var error: NSDictionary?
            let out = script.executeAndReturnError(&error).stringValue ?? ""
            let state = error == nil ? TouchFlexScrubberSlider.parse(out) : nil
            DispatchQueue.main.async { [weak self] in self?.show(state) }
        }
        DispatchQueue.appleScriptQueue.asyncAfter(deadline: .now() + config.interval) { [weak self] in
            self?.poll()
        }
    }

    private func show(_ state: (position: Double, duration: Double, playing: Bool)?) {
        let width = state == nil ? 0 : (config.width ?? slider.intrinsicContentSize.width)
        if widthConstraint.constant != width { widthConstraint.constant = width }
        guard let state = state, !slider.scrubCell.dragging, Date() >= holdUntil else { return }
        slider.scrubCell.update(position: state.position, duration: state.duration, playing: state.playing)
    }

    private func userSeek(_ seconds: Double, final: Bool) {
        holdUntil = Date().addingTimeInterval(final ? 1.5 : 3)
        DispatchQueue.appleScriptQueue.async { [weak self] in
            guard let self = self else { return }
            self.pendingSeek = seconds
            self.flushSeek()
        }
    }

    /// appleScriptQueue: send the newest requested position; drags never queue up seeks.
    private func flushSeek() {
        guard !seekInFlight, let seconds = pendingSeek, let template = config.seek else { return }
        pendingSeek = nil
        seekInFlight = true
        let source = template.replacingOccurrences(of: "%POSITION%", with: String(format: "%.3f", locale: Locale(identifier: "en_US_POSIX"), seconds))
        var error: NSDictionary?
        NSAppleScript(source: source)?.executeAndReturnError(&error)
        if let error = error { NSLog("TouchFlex scrubber: seek failed: \(error)") }
        seekInFlight = false
        if pendingSeek != nil {
            DispatchQueue.appleScriptQueue.async { [weak self] in self?.flushSeek() }
        }
    }

    // MARK: jog

    private func step(_ direction: Int) {
        GenericKeyPress(keyCode: direction < 0 ? config.keycodes.0 : config.keycodes.1).send()
        HapticFeedback.instance.tap(type: .weak)
    }
}

final class TouchFlexScrubberSlider: NSSlider {
    let scrubCell: TouchFlexScrubberCell

    init(config: TouchFlexScrubberConfig) {
        scrubCell = TouchFlexScrubberCell(config: config)
        super.init(frame: .zero)
        cell = scrubCell
        minValue = 0
        maxValue = 1
        isContinuous = true
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override var intrinsicContentSize: NSSize {
        NSSize(width: scrubCell.mode == .jog ? 200 : 300, height: 30)
    }

    /// "12.5<TAB>213<TAB>true" -> (12.5, 213, true); decimal commas are accepted.
    static func parse(_ text: String) -> (position: Double, duration: Double, playing: Bool)? {
        let parts = text.split(separator: "\t", omittingEmptySubsequences: false).map {
            $0.trimmingCharacters(in: .whitespaces).replacingOccurrences(of: ",", with: ".")
        }
        guard parts.count >= 2, let pos = Double(parts[0]), let dur = Double(parts[1]),
              dur.isFinite, dur > 0, pos.isFinite else { return nil }
        let playing = parts.count > 2 ? ["true", "yes", "1", "playing"].contains(parts[2].lowercased()) : true
        return (max(0, min(pos, dur)), dur, playing)
    }
}

final class TouchFlexScrubberCell: NSSliderCell {
    let mode: TouchFlexScrubberConfig.Mode
    private let showTime: Bool
    private let accent: NSColor
    private let background: NSColor?
    private let stepWidth: CGFloat

    var onSeek: ((Double, Bool) -> Void)?
    var onStep: ((Int) -> Void)?
    private(set) var dragging = false

    // timeline
    private var position = 0.0
    private var duration = 0.0
    private var playing = false
    // jog
    private var offset: CGFloat = 0        // ruler offset while dragging
    private var lastX: CGFloat = 0
    private var carried: CGFloat = 0       // drag distance not yet turned into a step

    init(config: TouchFlexScrubberConfig) {
        mode = config.mode
        showTime = config.showTime
        accent = config.accent
        background = config.background
        stepWidth = config.stepWidth
        super.init()
    }

    required init(coder _: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    func update(position: Double, duration: Double, playing: Bool) {
        guard position != self.position || duration != self.duration || playing != self.playing else { return }
        (self.position, self.duration, self.playing) = (position, duration, playing)
        controlView?.needsDisplay = true
    }

    // MARK: geometry

    private static let font = NSFont.monospacedDigitSystemFont(ofSize: 13, weight: .medium)

    private func labelWidth() -> CGFloat {
        guard showTime, mode == .timeline else { return 0 }
        return duration >= 3600 ? 60 : 44
    }

    private func track(in bounds: NSRect) -> NSRect {
        let lw = labelWidth()
        let inset: CGFloat = lw > 0 ? lw + 6 : 10
        return NSRect(x: bounds.minX + inset, y: bounds.midY - 2, width: max(10, bounds.width - 2 * inset), height: 4)
    }

    private func seconds(at x: CGFloat, in bounds: NSRect) -> Double {
        let t = track(in: bounds)
        return Double(max(0, min(1, (x - t.minX) / t.width))) * duration
    }

    // MARK: tracking (our own: no jump-to-touch for the jog ruler, no value round trips)

    override func startTracking(at startPoint: NSPoint, in controlView: NSView) -> Bool {
        dragging = true
        lastX = startPoint.x
        carried = 0
        if mode == .timeline && duration > 0 {
            position = seconds(at: startPoint.x, in: controlView.bounds)
            onSeek?(position, false)
        }
        controlView.needsDisplay = true
        return true
    }

    override func continueTracking(last _: NSPoint, current currentPoint: NSPoint, in controlView: NSView) -> Bool {
        if mode == .timeline {
            guard duration > 0 else { return true }
            let s = seconds(at: currentPoint.x, in: controlView.bounds)
            if abs(s - position) >= 0.05 {
                position = s
                onSeek?(s, false)
            }
        } else {
            let dx = currentPoint.x - lastX
            lastX = currentPoint.x
            offset += dx
            carried += dx
            while abs(carried) >= stepWidth {
                let dir = carried > 0 ? 1 : -1
                carried -= CGFloat(dir) * stepWidth
                onStep?(dir)
            }
        }
        controlView.needsDisplay = true
        return true
    }

    override func stopTracking(last _: NSPoint, current stopPoint: NSPoint, in controlView: NSView, mouseIsUp _: Bool) {
        dragging = false
        if mode == .timeline, duration > 0 {
            position = seconds(at: stopPoint.x, in: controlView.bounds)
            onSeek?(position, true)
        } else {
            offset = 0
            carried = 0
        }
        controlView.needsDisplay = true
    }

    // MARK: drawing

    override func draw(withFrame cellFrame: NSRect, in _: NSView) {
        if let bg = background {
            bg.setFill()
            NSBezierPath(roundedRect: cellFrame.insetBy(dx: 0, dy: 0), xRadius: 6, yRadius: 6).fill()
        }
        if mode == .timeline { drawTimeline(cellFrame) } else { drawJog(cellFrame) }
    }

    private func drawTimeline(_ bounds: NSRect) {
        let t = track(in: bounds)
        let thick: CGFloat = dragging ? 6 : 4
        let bar = NSRect(x: t.minX, y: bounds.midY - thick / 2, width: t.width, height: thick)
        NSColor(white: 1, alpha: 0.25).setFill()
        NSBezierPath(roundedRect: bar, xRadius: thick / 2, yRadius: thick / 2).fill()
        let frac = duration > 0 ? CGFloat(max(0, min(1, position / duration))) : 0
        var played = bar
        played.size.width = bar.width * frac
        accent.withAlphaComponent(playing || dragging ? 1 : 0.6).setFill()
        NSBezierPath(roundedRect: played, xRadius: thick / 2, yRadius: thick / 2).fill()
        // playhead
        let headW: CGFloat = dragging ? 6 : 4
        let headH: CGFloat = dragging ? 24 : 20
        let x = min(max(bar.minX + bar.width * frac, bar.minX + headW / 2), bar.maxX - headW / 2)
        NSColor.white.setFill()
        NSBezierPath(roundedRect: NSRect(x: x - headW / 2, y: bounds.midY - headH / 2, width: headW, height: headH),
                     xRadius: headW / 2, yRadius: headW / 2).fill()

        guard labelWidth() > 0 else { return }
        let attrs: [NSAttributedString.Key: Any] = [.font: Self.font, .foregroundColor: NSColor.white]
        let dim: [NSAttributedString.Key: Any] = [.font: Self.font, .foregroundColor: NSColor(white: 1, alpha: 0.6)]
        let left = NSAttributedString(string: Self.clock(position), attributes: attrs)
        let right = NSAttributedString(string: "-" + Self.clock(max(0, duration - position)), attributes: dim)
        let ls = left.size(), rs = right.size()
        left.draw(at: NSPoint(x: t.minX - 6 - ls.width, y: bounds.midY - ls.height / 2))
        right.draw(at: NSPoint(x: t.maxX + 6, y: bounds.midY - rs.height / 2))
    }

    private func drawJog(_ bounds: NSRect) {
        let inner = bounds.insetBy(dx: 2, dy: 3)
        NSColor(white: 1, alpha: dragging ? 0.16 : 0.1).setFill()
        NSBezierPath(roundedRect: inner, xRadius: 5, yRadius: 5).fill()
        NSGraphicsContext.saveGraphicsState()
        NSBezierPath(roundedRect: inner, xRadius: 5, yRadius: 5).addClip()
        // ruler: a long tick per step, a short one between
        let half = stepWidth / 2
        var x = inner.minX + (offset.truncatingRemainder(dividingBy: stepWidth) + stepWidth).truncatingRemainder(dividingBy: stepWidth)
        x -= stepWidth
        var long = true
        while x < inner.maxX + stepWidth {
            let h: CGFloat = long ? 12 : 6
            let fade = 1 - min(1, abs(x - inner.midX) / (inner.width / 2)) * 0.75
            NSColor(white: 1, alpha: (long ? 0.7 : 0.35) * fade).setFill()
            NSRect(x: x - 0.75, y: inner.midY - h / 2, width: 1.5, height: h).fill()
            x += half
            long.toggle()
        }
        NSGraphicsContext.restoreGraphicsState()
        // centre marker
        accent.setFill()
        NSBezierPath(roundedRect: NSRect(x: inner.midX - 1.5, y: inner.minY + 2, width: 3, height: inner.height - 4),
                     xRadius: 1.5, yRadius: 1.5).fill()
        // chevrons at the ends
        let attrs: [NSAttributedString.Key: Any] = [.font: NSFont.systemFont(ofSize: 12, weight: .semibold),
                                                    .foregroundColor: NSColor(white: 1, alpha: 0.55)]
        let l = NSAttributedString(string: "‹", attributes: attrs), r = NSAttributedString(string: "›", attributes: attrs)
        l.draw(at: NSPoint(x: inner.minX + 6, y: inner.midY - l.size().height / 2))
        r.draw(at: NSPoint(x: inner.maxX - 6 - r.size().width, y: inner.midY - r.size().height / 2))
    }

    static func clock(_ seconds: Double) -> String {
        let s = max(0, Int(seconds.rounded(.down)))
        let h = s / 3600, m = (s % 3600) / 60, sec = s % 60
        return h > 0 ? String(format: "%d:%02d:%02d", h, m, sec) : String(format: "%d:%02d", m, sec)
    }
}
#endif
