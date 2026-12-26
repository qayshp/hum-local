import Foundation

/// The two independent live estimates use the same scaled axes, in mg and millidegrees/s.
struct MotionReading {
    let tick: UInt16
    let accel: SIMD3<Double>
    let gyro: SIMD3<Double>

    init?(_ data: Data, accelerometerScale: Double, gyroscopeScale: Double) {
        guard data.count == 20 else { return nil }
        let bytes = [UInt8](data)
        func word(_ offset: Int) -> UInt16 {
            UInt16(bytes[offset]) | (UInt16(bytes[offset + 1]) << 8)
        }
        func axis(_ offset: Int) -> Double { Double(Int16(bitPattern: word(offset))) }
        tick = word(0)
        accel = SIMD3(axis(2), axis(4), axis(6)) * accelerometerScale
        gyro = SIMD3(axis(8), axis(10), axis(12)) * gyroscopeScale
    }
}

/// The original notification values in the order the phone received them.
struct MotionCapture {
    static let maximumSampleCount = 9_000
    static let maximumEventCount = 10_000

    private let startedAtUnixS: Double
    private let leftHanded: Bool
    private let sensitivity: [Float]
    private let guidedSurfaces: Bool
    private var events: [Event] = []
    private var surfaceEvidence: SurfaceEvidence?
    private(set) var sampleCount = 0

    var isFull: Bool {
        sampleCount >= Self.maximumSampleCount || events.count >= Self.maximumEventCount
    }

    var estimationScales: (accelerometer: Double, gyroscope: Double) {
        // Use the round-trippable decimal seen by the Python capture reader.
        (Double(String(sensitivity[0])) ?? Double(sensitivity[0]),
         Double(String(sensitivity[1])) ?? Double(sensitivity[1]))
    }

    init(startedAt: Date, leftHanded: Bool, sensitivityReply: Data, guidedSurfaces: Bool = false,
         surfaceModel: SurfaceEstimateModel? = nil) throws {
        guard startedAt.timeIntervalSince1970.isFinite else { throw CaptureError.invalidStartTime }
        guard sensitivityReply.count == 13 else { throw CaptureError.invalidSensitivity }
        let factors = try BrushCalibration.decodeSensitivity(sensitivityReply)
        guard factors[0] > 0, factors[0] <= 1_000, factors[1] > 0, factors[1] <= 1_000,
              factors[2] >= 0 else {
            throw CaptureError.invalidSensitivity
        }
        self.startedAtUnixS = startedAt.timeIntervalSince1970
        self.leftHanded = leftHanded
        self.sensitivity = factors
        self.guidedSurfaces = guidedSurfaces
        if guidedSurfaces, let surfaceModel {
            surfaceEvidence = SurfaceEvidence(modelSHA256: surfaceModel.sha256, classes: surfaceModel.classes,
                                              minimumShare: surfaceModel.minimumShare,
                                              minimumMargin: surfaceModel.minimumMargin)
        }
    }

    @discardableResult
    mutating func recordMotion(_ data: Data, elapsedMS: Int, targetZone: String? = nil) -> Int? {
        guard data.count == 20, canRecord(at: elapsedMS) else { return nil }
        let index = events.count
        events.append(Event(elapsedMS: elapsedMS, kind: .motion, data: data,
                            targetZone: guidedSurfaces ? targetZone : nil))
        sampleCount += 1
        return index
    }

    mutating func recordSurfaceEstimate(_ estimate: SurfaceEstimate, endingAt index: Int) {
        guard index >= 0, index == events.count - 1, events[index].targetZone != nil,
              index > (surfaceEvidence?.windows.last?.endEventIndex ?? -1) else { return }
        surfaceEvidence?.windows.append(SurfaceWindow(endEventIndex: index, votes: estimate.votes,
                                                       estimatedZone: estimate.zone))
    }

    mutating func recordMotor(_ data: Data, elapsedMS: Int) {
        // The longest possible ATT attribute value is 512 bytes.
        guard data.count <= 512, MotorStatus.decode(data) != nil, canRecord(at: elapsedMS) else { return }
        events.append(Event(elapsedMS: elapsedMS, kind: .motor, data: data, targetZone: nil))
    }

    func encoded(stopConfirmed: Bool) throws -> Data {
        guard sampleCount > 0 else { throw CaptureError.noSamples }
        let transcript = Transcript(version: guidedSurfaces ? 2 : 1, startedAtUnixS: startedAtUnixS,
                                    leftHanded: leftHanded,
                                    accelerometerScale: sensitivity[0], gyroscopeScale: sensitivity[1],
                                    magnetometerScale: sensitivity[2], stopConfirmed: stopConfirmed, events: events,
                                    surfaceEvidence: surfaceEvidence)
        let encoder = JSONEncoder()
        encoder.outputFormatting = .sortedKeys
        return try encoder.encode(transcript)
    }

    private func canRecord(at elapsedMS: Int) -> Bool {
        !isFull && elapsedMS >= (events.last?.elapsedMS ?? 0)
    }

    private enum CaptureError: LocalizedError {
        case invalidStartTime, invalidSensitivity, noSamples

        var errorDescription: String? {
            switch self {
            case .invalidStartTime: return "The capture start time is invalid."
            case .invalidSensitivity: return "The brush returned unusable motion scale factors."
            case .noSamples: return "No motion samples were captured."
            }
        }
    }

    private struct Transcript: Encodable {
        let format = "hum-local-motion-capture"
        let version: Int
        let brushModelCode = BrushAdvertisement.he1ModelCode
        let startedAtUnixS: Double
        let leftHanded: Bool
        let accelerometerScale: Float
        let gyroscopeScale: Float
        let magnetometerScale: Float
        let stopConfirmed: Bool
        let events: [Event]
        let surfaceEvidence: SurfaceEvidence?

        enum CodingKeys: String, CodingKey {
            case format, version, events
            case brushModelCode = "brush_model_code"
            case startedAtUnixS = "started_at_unix_s"
            case leftHanded = "left_handed"
            case accelerometerScale = "accelerometer_scale"
            case gyroscopeScale = "gyroscope_scale"
            case magnetometerScale = "magnetometer_scale"
            case stopConfirmed = "stop_confirmed"
            case surfaceEvidence = "surface_estimates"
        }
    }

    private struct SurfaceEvidence: Encodable {
        let version = 1
        let modelSHA256: String
        let classes: [String]
        let minimumShare: Double
        let minimumMargin: Double
        var windows: [SurfaceWindow] = []

        enum CodingKeys: String, CodingKey {
            case version, classes, windows, modelSHA256 = "model_sha256"
            case minimumShare = "min_vote_share", minimumMargin = "min_vote_margin"
        }
    }

    private struct SurfaceWindow: Encodable {
        let endEventIndex: Int
        let votes: [Double]
        let estimatedZone: String?

        enum CodingKeys: String, CodingKey {
            case endEventIndex = "end_event_index", votes, estimatedZone = "estimated_zone"
        }

        func encode(to encoder: any Encoder) throws {
            var container = encoder.container(keyedBy: CodingKeys.self)
            try container.encode(endEventIndex, forKey: .endEventIndex)
            try container.encode(votes, forKey: .votes)
            try container.encode(estimatedZone, forKey: .estimatedZone)
        }
    }

    private struct Event: Encodable {
        enum Kind: String, Encodable { case motion, motor }

        private static let hexDigits = Array("0123456789abcdef".utf8)
        let elapsedMS: Int
        let kind: Kind
        let data: Data
        let targetZone: String?

        enum CodingKeys: String, CodingKey {
            case kind
            case elapsedMS = "elapsed_ms"
            case rawHex = "raw_hex"
            case targetZone = "target_zone"
        }

        func encode(to encoder: Encoder) throws {
            var container = encoder.container(keyedBy: CodingKeys.self)
            try container.encode(elapsedMS, forKey: .elapsedMS)
            try container.encode(kind, forKey: .kind)
            try container.encodeIfPresent(targetZone, forKey: .targetZone)

            var hex: [UInt8] = []
            hex.reserveCapacity(data.count * 2)
            for byte in data {
                hex.append(Self.hexDigits[Int(byte >> 4)])
                hex.append(Self.hexDigits[Int(byte & 0x0f)])
            }
            try container.encode(String(decoding: hex, as: UTF8.self), forKey: .rawHex)
        }
    }
}
