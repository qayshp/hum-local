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

    private mutating func updateArea() {
        area = reachedGoal ? nil : MouthArea(rawValue: Int(elapsed / Self.areaSeconds))
    }

    mutating func receive(_ status: MotorStatus, at now: TimeInterval) {
        guard advance(to: now) else { return }
        if status.motorOn {
            if phase != .running && phase != .paused {
                elapsed = 0
            }
            phase = .running
            updateArea()
        } else if phase == .running || phase == .paused {
            phase = status.sessionActive ? .paused : .ended
            if phase == .ended || reachedGoal {
                area = nil
            }
        }
    }

    mutating func tick(at now: TimeInterval) {
        guard advance(to: now), phase == .running else { return }
        updateArea()
    }

    mutating func disconnect(at now: TimeInterval) {
        guard advance(to: now), phase == .running || phase == .paused else { return }
        phase = .interrupted
        area = nil
    }
}
