import Foundation

enum BrushAdvertisement {
    static let he1ModelCode: UInt8 = 6

    static func modelCode(in manufacturerData: Data) -> UInt8? {
        let bytes = Array(manufacturerData.prefix(8))
        // Apple includes the little-endian company ID before the manufacturer's packet.
        guard bytes.count == 8, bytes[0] == 0x60, bytes[1] == 0x04 else { return nil }
        return bytes[7]
    }

    static func modelName(for code: UInt8?) -> String? {
        switch code {
        case 3: return "Connect E2 / hum electric"
        case 4: return "Connect B1 / hum battery"
        case 6: return "hum electric"
        case 7: return "hum battery / Low Entry"
        case 10: return "Low Entry"
        default: return nil
        }
    }

    static func supportsCalibration(_ code: UInt8?) -> Bool { code == 6 || code == 7 }

    // The HE1 is the exact model confirmed on the nearby handles.
    static func supportsClockSync(_ code: UInt8?) -> Bool { code == he1ModelCode }
}

struct DeviceVersions: Equatable {
    enum Mode: Equatable { case normal, bootloader }

    let mode: Mode
    let firmware: String?
    let bootloader: String?
    let hardware: String

    init(bytes: Data) throws {
        let value = Array(bytes)
        guard value.count == 16 || value.count == 17,
              value[11] == 0 || value[11] == 0x55,
              value.count == 16 || value[16] <= 1 else {
            throw BrushDetailsError.invalidVersions
        }
        let version = "\(value[0]).\(value[1]).\(Self.word(value, at: 2))"
        mode = value[11] == 0x55 ? .bootloader : .normal
        firmware = mode == .normal ? version : nil
        bootloader = mode == .bootloader ? version : nil
        hardware = "\(Self.word(value, at: 4)).\(Self.word(value, at: 6))"
    }

    private static func word(_ bytes: [UInt8], at offset: Int) -> UInt16 {
        UInt16(bytes[offset]) | UInt16(bytes[offset + 1]) << 8
    }
}

enum BrushBattery: Equatable {
    case rechargeable(percent: UInt8, charging: Bool)
    case replaceable(level: UInt8)

    static func supportsModel(_ code: UInt8?) -> Bool {
        switch code {
        case 3, 4, 6, 7, 10: return true
        default: return false
        }
    }

    init(reply: Data, modelCode: UInt8) throws {
        let value = Array(reply)
        guard value.first == 0x22 else { throw BrushDetailsError.invalidBattery }
        switch modelCode {
        case 3, 6:
            guard value.count >= 5, value[1] <= 100 else { throw BrushDetailsError.invalidBattery }
            self = .rechargeable(percent: value[1], charging: value[4] != 0)
        case 4, 7, 10:
            guard value.count >= 10 else { throw BrushDetailsError.invalidBattery }
            self = .replaceable(level: value[9])
        default:
            throw BrushDetailsError.invalidBattery
        }
    }

    var displayText: String {
        switch self {
        case let .rechargeable(percent, charging):
            return charging ? "\(percent)% · Charging" : "\(percent)%"
        case let .replaceable(level):
            let levels = ["Six months", "Three months", "A few weeks", "A few days", "Replace battery", "Depleted"]
            return Int(level) < levels.count ? levels[Int(level)] : "Unknown battery level"
        }
    }
}

struct BrushCalibration: Equatable {
    let sensitivity: [Float]
    let matrixColumns: [[Float]]
    let magnetometerOffsets: [Float]

    init(sensitivityReply: Data, vectorReplies: [Data]) throws {
        guard vectorReplies.count == 4 else { throw BrushDetailsError.invalidCalibration }
        sensitivity = try Self.decodeSensitivity(sensitivityReply)
        let vectors = try vectorReplies.enumerated().map { index, value in
            try Self.decode(value, matching: [0x42, UInt8(index)])
        }
        matrixColumns = Array(vectors.prefix(3))
        magnetometerOffsets = vectors[3]
    }

    static func decodeSensitivity(_ reply: Data) throws -> [Float] {
        try decode(reply, matching: [0x43])
    }

    private static func decode(_ data: Data, matching prefix: [UInt8]) throws -> [Float] {
        let bytes = Array(data)
        guard bytes.starts(with: prefix), bytes.count >= prefix.count + 12 else {
            throw BrushDetailsError.invalidCalibration
        }
        let values = stride(from: prefix.count, to: prefix.count + 12, by: 4).map { index in
            let word = UInt32(bytes[index]) | UInt32(bytes[index + 1]) << 8
                | UInt32(bytes[index + 2]) << 16 | UInt32(bytes[index + 3]) << 24
            return Float(bitPattern: word)
        }
        guard values.allSatisfy(\.isFinite) else { throw BrushDetailsError.invalidCalibration }
        return values
    }

    var report: String {
        func values(_ triplet: [Float]) -> String {
            triplet.map { $0.formatted(.number.precision(.significantDigits(1...7))) }.joined(separator: "  ")
        }
        var lines = ["Sensitivity (accelerometer, gyro, magnetometer)",
                     values(sensitivity), "", "Magnetometer matrix (one column per row)"]
        lines.append(contentsOf: matrixColumns.map(values))
        lines.append(contentsOf: ["", "Magnetometer offsets (X, Y, Z)", values(magnetometerOffsets)])
        return lines.joined(separator: "\n")
    }
}

enum BrushClock {
    static func packet(for date: Date) throws -> Data {
        guard date.timeIntervalSinceReferenceDate.isFinite else { throw BrushDetailsError.invalidClock }
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(secondsFromGMT: 0)!
        let fields = calendar.dateComponents([.era, .year, .month, .day, .hour, .minute, .second], from: date)
        guard fields.era == 1, let year = fields.year, (2000...2255).contains(year),
              let month = fields.month, let day = fields.day, let hour = fields.hour,
              let minute = fields.minute, let second = fields.second else {
            throw BrushDetailsError.invalidClock
        }
        return Data([0x33, UInt8(year - 2000), UInt8(month), UInt8(day), UInt8(hour), UInt8(minute), UInt8(second)])
    }
}

struct BrushDetails: Equatable {
    let brushID: UUID
    let modelName: String?
    var versions: DeviceVersions?
    var battery: BrushBattery?
    var calibration: BrushCalibration?
}

enum BrushDetailsError: LocalizedError {
    case invalidVersions, invalidBattery, invalidCalibration, invalidClock

    var errorDescription: String? {
        switch self {
        case .invalidVersions: return "The brush sent an unrecognized firmware version."
        case .invalidBattery: return "The brush sent an unrecognized battery value."
        case .invalidCalibration: return "The brush sent incomplete or unrecognized calibration values."
        case .invalidClock: return "The current date cannot be represented by the brush clock."
        }
    }
}
