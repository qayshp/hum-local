import Foundation

enum MouthArea: Int, CaseIterable, Identifiable {
    case upperRight, upperLeft, lowerLeft, lowerRight

    var id: Self { self }

    var label: String {
        switch self {
        case .upperRight: return "Upper right"
        case .upperLeft: return "Upper left"
        case .lowerLeft: return "Lower left"
        case .lowerRight: return "Lower right"
        }
    }
}

struct SurfacePrompt: Equatable, Identifiable {
    let zone: String
    let label: String

    var id: String { zone }

    static let seconds: TimeInterval = 7.5
    static let sequence = [
        SurfacePrompt(zone: "UpMolLeExt", label: "Upper left molars, outside"),
        SurfacePrompt(zone: "UpIncExt", label: "Upper front teeth, outside"),
        SurfacePrompt(zone: "UpMolRiExt", label: "Upper right molars, outside"),
        SurfacePrompt(zone: "UpMolRiOcc", label: "Upper right molars, chewing surfaces"),
        SurfacePrompt(zone: "UpMolRiInt", label: "Upper right molars, inside"),
        SurfacePrompt(zone: "UpIncInt", label: "Upper front teeth, inside"),
        SurfacePrompt(zone: "UpMolLeInt", label: "Upper left molars, inside"),
        SurfacePrompt(zone: "UpMolLeOcc", label: "Upper left molars, chewing surfaces"),
        SurfacePrompt(zone: "LoMolLeExt", label: "Lower left molars, outside"),
        SurfacePrompt(zone: "LoIncExt", label: "Lower front teeth, outside"),
        SurfacePrompt(zone: "LoMolRiExt", label: "Lower right molars, outside"),
        SurfacePrompt(zone: "LoMolRiOcc", label: "Lower right molars, chewing surfaces"),
        SurfacePrompt(zone: "LoMolRiInt", label: "Lower right molars, inside"),
        SurfacePrompt(zone: "LoIncInt", label: "Lower front teeth, inside"),
        SurfacePrompt(zone: "LoMolLeInt", label: "Lower left molars, inside"),
        SurfacePrompt(zone: "LoMolLeOcc", label: "Lower left molars, chewing surfaces"),
    ]
}

struct MotorStatus: Equatable {
    let sessionActive: Bool
    let motorOn: Bool

    static func decode(_ bytes: Data) -> MotorStatus? {
        guard bytes.count >= 3, bytes.first == 0x21 else { return nil }
        let session = bytes.index(after: bytes.startIndex)
        let motor = bytes.index(after: session)
        return MotorStatus(sessionActive: bytes[session] != 0, motorOn: bytes[motor] != 0)
    }
}

struct CoachTimer {
    enum Phase: Equatable { case idle, running, paused, ended, interrupted }

    static let areaSeconds: TimeInterval = 30
    static let goalSeconds = areaSeconds * Double(MouthArea.allCases.count)
    private(set) var phase: Phase = .idle
    private(set) var area: MouthArea?
    private(set) var surfacePrompt: SurfacePrompt?
    private(set) var elapsed: TimeInterval = 0
    var reachedGoal: Bool { elapsed >= Self.goalSeconds }

    func progress(for area: MouthArea) -> Double {
        let areaStart = Double(area.rawValue) * Self.areaSeconds
        return min(1, max(0, (elapsed - areaStart) / Self.areaSeconds))
    }

    private var lastTime: TimeInterval?

    // The receiver and UI ticks use one monotonic clock. Ignore a stale or
    // nonfinite timestamp completely, including any state change it requests.
    private mutating func advance(to now: TimeInterval) -> Bool {
        guard now.isFinite else { return false }
        if let previous = lastTime {
            guard now >= previous else { return false }
            if phase == .running {
                let updated = elapsed + (now - previous)
                guard updated.isFinite else { return false }
                elapsed = updated
            }
        }
        lastTime = now
        return true
    }

    private mutating func updatePrompts() {
        guard !reachedGoal else {
            clearPrompts()
            return
        }
        area = MouthArea(rawValue: Int(elapsed / Self.areaSeconds))
        let index = Int(elapsed / SurfacePrompt.seconds)
        surfacePrompt = SurfacePrompt.sequence[min(index, SurfacePrompt.sequence.count - 1)]
    }

    private mutating func clearPrompts() {
        area = nil
        surfacePrompt = nil
    }

    mutating func receive(_ status: MotorStatus, at now: TimeInterval) {
        guard advance(to: now) else { return }
        if status.motorOn {
            if phase != .running && phase != .paused {
                elapsed = 0
            }
            phase = .running
            updatePrompts()
        } else if phase == .running || phase == .paused {
            phase = status.sessionActive ? .paused : .ended
            if phase == .ended || reachedGoal {
                clearPrompts()
            }
        }
    }

    mutating func tick(at now: TimeInterval) {
        guard advance(to: now), phase == .running else { return }
        updatePrompts()
    }

    mutating func disconnect(at now: TimeInterval) {
        guard advance(to: now), phase == .running || phase == .paused else { return }
        phase = .interrupted
        clearPrompts()
    }
}
