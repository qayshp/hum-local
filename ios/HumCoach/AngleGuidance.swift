import Foundation
import simd

enum AngleFeedback: Equatable {
    case waiting, still, uncertain, fits, check
}

/// One HE1 trial. A single prompted surface can be compatible with many brush positions.
struct GuidedAngleTrial {
    private let accelerometerScale: Double
    private let gyroscopeScale: Double
    private var active = false
    private var lastMS: Int?
    private var lastTick: UInt16?
    private var prompt: String?
    private var samples: [MotionReading] = []
    private var filter = HandleOrientation()
    private(set) var feedback = AngleFeedback.waiting

    init(accelerometerScale: Double, gyroscopeScale: Double) {
        self.accelerometerScale = accelerometerScale
        self.gyroscopeScale = gyroscopeScale
    }

    mutating func updateMotor(active: Bool) {
        if active != self.active { resetWindow() }
        self.active = active
    }

    mutating func resetWindow() {
        filter = HandleOrientation()
        lastMS = nil
        lastTick = nil
        prompt = nil
        samples.removeAll(keepingCapacity: true)
        feedback = .waiting
    }

    mutating func advance(to elapsedMS: Int, prompt: String?) {
        if self.prompt != prompt || lastMS.map({ elapsedMS < $0 || elapsedMS - $0 > 250 }) == true {
            resetWindow()
        }
    }

    mutating func feed(_ packet: Data, at elapsedMS: Int, prompt: String?) {
        guard active, let prompt, SurfacePrompt.sequence.contains(where: { $0.zone == prompt }), elapsedMS >= (lastMS ?? 0),
              accelerometerScale > 0, accelerometerScale <= 1000, gyroscopeScale > 0, gyroscopeScale <= 1000,
              let sample = MotionReading(packet, accelerometerScale: accelerometerScale, gyroscopeScale: gyroscopeScale)
        else {
            resetWindow()
            return
        }
        advance(to: elapsedMS, prompt: prompt)
        if let lastTick, sample.tick != lastTick &+ 1 { resetWindow() }
        self.prompt = prompt
        lastTick = sample.tick
        lastMS = elapsedMS
        samples.append(sample)
        guard samples.count == 25 else { return }
        defer { samples.removeAll(keepingCapacity: true) }
        // Integrate gyro-only intervals but withhold feedback without a gravity reference.
        guard let angles = filter.process(samples), samples.contains(where: { $0.accel != .zero }) else {
            feedback = .uncertain
            return
        }
        // Suppress both praise and corrections for still handles and steady gyro offsets.
        let rates = samples.map { $0.gyro / 1000 }
        let count = Double(samples.count)
        let mean = rates.reduce(.zero, +) / count
        let power = rates.reduce(0.0) { $0 + simd_length_squared($1) }
        let variation = rates.reduce(0.0) { $0 + simd_length_squared($1 - mean) }
        let movingSamples = rates.filter { simd_length_squared($0) >= 9 }.count
        guard power >= 9 * count, variation >= count, movingSamples >= 5 else {
            feedback = .still
            return
        }
        guard let fits = AngleMap.accepts(prompt, roll: angles.x, pitch: angles.y) else {
            feedback = .uncertain
            return
        }
        feedback = fits ? .fits : .check
    }
}

/// Six-axis Mahony filter matching hum_local/live_orientation.py. Heading is relative.
struct HandleOrientation {
    private var pose: simd_quatd?
    private var integral = SIMD3<Double>.zero

    /// Mean roll, pitch and yaw in degrees over one contiguous half-second window.
    mutating func process(_ samples: [MotionReading]) -> SIMD3<Double>? {
        guard samples.count == 25 else { return nil }
        if pose == nil {
            let gravity = samples.prefix(15).reduce(SIMD3<Double>.zero) { $0 + $1.accel }
            guard simd_length(gravity) > 0 else { return nil }
            let r = atan2(gravity.y, gravity.z) / 2
            let p = -atan2(gravity.x, hypot(gravity.y, gravity.z)) / 2
            pose = simd_quatd(real: cos(r) * cos(p), imag: SIMD3(sin(r) * cos(p), cos(r) * sin(p), -sin(r) * sin(p)))
        }
        guard var q = pose else { return nil }
        var total = SIMD3<Double>.zero
        var previous: SIMD3<Double>?
        for sample in samples {
            var rate = sample.gyro * (.pi / 180_000)
            if simd_length(sample.accel) > 0 {
                let (x, y, z, w) = (q.imag.x, q.imag.y, q.imag.z, q.real)
                let gravity = SIMD3(x * z - w * y, w * x + y * z, w * w + z * z - 0.5)
                let error = simd_cross(simd_normalize(sample.accel), gravity)
                integral += error * 0.002
                rate += integral + error
            }
            // q += q * (0, rate) * dt / 2 at 50 Hz, followed by normalization.
            q = simd_normalize(q * simd_quatd(real: 1, imag: rate * 0.01))
            var angles = Self.euler(q)
            if let previous {
                for axis in 0..<3 {
                    angles[axis] = previous[axis] + Self.wrap(angles[axis] - previous[axis])
                }
            }
            total += angles
            previous = angles
        }
        pose = q
        let mean = total / Double(samples.count)
        return SIMD3(Self.wrap(mean.x), mean.y, Self.wrap(mean.z))
    }

    private static func wrap(_ angle: Double) -> Double {
        angle - 360 * floor((angle + 180) / 360)
    }

    private static func euler(_ q: simd_quatd) -> SIMD3<Double> {
        let (x, y, z, w) = (q.imag.x, q.imag.y, q.imag.z, q.real)
        let tilt = 2 * (w * y - x * z)
        if abs(tilt) >= 1 {
            return SIMD3(wrap(360 * atan2(x, w) / .pi), tilt > 0 ? 90 : -90, 0)
        }
        let roll = atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y))
        let yaw = atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
        return SIMD3(roll, asin(tilt), yaw) * (180 / .pi)
    }
}
