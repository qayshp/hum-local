import CoreFoundation
import CryptoKit
import Foundation

struct StoredCheckup: Codable, Equatable, Sendable {
    struct Surface: Equatable, Identifiable, Sendable {
        let id: String
        let label: String
        let effectiveMilliseconds: Int
        let expectedMilliseconds: Int
        let passCount: Int
    }

    static let engineName = "Colgate Connect Android 2.27.0 ARM64"
    static let maximumReportBytes = 1_048_576
    private static let defaultGoalMilliseconds = 5_000
    private static let zones = [
        ("UpMolLeExt", "Upper left molars, outside"),
        ("UpIncExt", "Upper front teeth, outside"),
        ("UpMolRiExt", "Upper right molars, outside"),
        ("UpMolRiOcc", "Upper right molars, chewing surfaces"),
        ("UpMolRiInt", "Upper right molars, inside"),
        ("UpIncInt", "Upper front teeth, inside"),
        ("UpMolLeInt", "Upper left molars, inside"),
        ("UpMolLeOcc", "Upper left molars, chewing surfaces"),
        ("LoMolLeExt", "Lower left molars, outside"),
        ("LoIncExt", "Lower front teeth, outside"),
        ("LoMolRiExt", "Lower right molars, outside"),
        ("LoMolRiOcc", "Lower right molars, chewing surfaces"),
        ("LoMolRiInt", "Lower right molars, inside"),
        ("LoIncInt", "Lower front teeth, inside"),
        ("LoMolLeInt", "Lower left molars, inside"),
        ("LoMolLeOcc", "Lower left molars, chewing surfaces"),
    ]

    let rawReport: Data
    let frameSHA256: String
    let timestampSeconds: Int64
    let coveragePercent: Int
    let motorOnMilliseconds: Int
    let modelDurationMilliseconds: Int
    let surfaces: [Surface]

    private init(rawReport: Data, frameSHA256: String, timestampSeconds: Int64, coveragePercent: Int,
                 motorOnMilliseconds: Int, modelDurationMilliseconds: Int, surfaces: [Surface]) {
        self.rawReport = rawReport
        self.frameSHA256 = frameSHA256
        self.timestampSeconds = timestampSeconds
        self.coveragePercent = coveragePercent
        self.motorOnMilliseconds = motorOnMilliseconds
        self.modelDurationMilliseconds = modelDurationMilliseconds
        self.surfaces = surfaces
    }

    static func decode(_ data: Data) throws -> StoredCheckup {
        guard data.count <= maximumReportBytes else { throw CheckupError("The check-up report exceeds 1 MiB.") }
        guard let report = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            throw CheckupError("Choose a valid offline check-up JSON file.")
        }
        guard report["engine"] as? String == engineName, report["brush_model"] as? String == "HE1" else {
            throw CheckupError("Choose an HE1 report from the Colgate Connect 2.27.0 offline scorer.")
        }
        guard let digest = report["frame_sha256"] as? String, digest.utf8.count == 64,
              digest.utf8.allSatisfy({ (48...57).contains($0) || (97...102).contains($0) }),
              let timestamp = integer(report["timestamp_seconds"]), UInt32(exactly: timestamp) != nil,
              let motorOn = integer(report["motor_on_ms"]), motorOn >= 0,
              let duration = integer(report["duration_ms"]), duration >= 0 else {
            throw CheckupError("The check-up has invalid recording metadata or times.")
        }
        let surfaces = try readSurfaces(report["processed_data"])
        let goal = defaultGoalMilliseconds
        let sum = surfaces.reduce(0) { total, surface in
            let credited = min(surface.effectiveMilliseconds, goal)
            return total + (credited * 100 + goal / 2) / goal
        }
        let recomputed = (sum + surfaces.count / 2) / surfaces.count
        guard integer(report["coverage_percent"]) == recomputed else {
            throw CheckupError("The reported percentage differs from the default surface score.")
        }
        let canonical = try JSONSerialization.data(withJSONObject: report, options: [.sortedKeys])
        guard canonical.count <= maximumReportBytes else {
            throw CheckupError("The check-up report exceeds 1 MiB.")
        }
        return StoredCheckup(rawReport: canonical, frameSHA256: digest, timestampSeconds: Int64(timestamp),
                             coveragePercent: recomputed, motorOnMilliseconds: motorOn,
                             modelDurationMilliseconds: duration, surfaces: surfaces)
    }

    func validate(for receipt: StoredBrushingReceipt) throws {
        guard receipt.acceptsHE1Checkup else {
            throw CheckupError("The HE1 check-up is incompatible with the recorded brush model.")
        }
        let digest = SHA256.hash(data: receipt.frame).map { String(format: "%02x", $0) }.joined()
        guard receipt.sha256 == frameSHA256, digest == frameSHA256 else {
            throw CheckupError("This check-up belongs to a different original recording.")
        }
        guard let timing = receipt.timing, let motorSeconds = timing.motorSeconds,
              receipt.frame.count > 19 else {
            throw CheckupError("The original must be a verified HE1 Classic recording with motion samples.")
        }
        guard timing.timestamp.timeIntervalSince1970 == Double(timestampSeconds),
              motorSeconds * 1_000 == Double(motorOnMilliseconds) else {
            throw CheckupError("The check-up's timestamp or motor time differs from the original recording.")
        }
    }

    private enum CodingKeys: String, CodingKey {
        case report
    }

    init(from decoder: any Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        self = try Self.decode(values.decode(Data.self, forKey: .report))
    }

    func encode(to encoder: any Encoder) throws {
        var values = encoder.container(keyedBy: CodingKeys.self)
        try values.encode(rawReport, forKey: .report)
    }

    private static func readSurfaces(_ value: Any?) throws -> [Surface] {
        let ids = Set(zones.map { $0.0 })
        guard let data = value as? [String: Any], integer(data["version"]) == 1,
              !data.keys.contains(where: { ($0.hasPrefix("Lo") || $0.hasPrefix("Up")) && !ids.contains($0) }) else {
            throw CheckupError("The report does not contain the supported 16-surface measurements.")
        }
        return try zones.map { id, label in
            guard let zone = data[id] as? [String: Any], let passes = zone["passes"] as? [[String: Any]],
                  let expected = milliseconds(zone["expected_time"]) else {
                throw CheckupError("The report has missing or invalid measurements for \(label.lowercased()).")
            }
            var effective = 0
            for pass in passes {
                guard integer(pass["pass_datetime"]) != nil,
                      let duration = milliseconds(pass["effective_time"]), duration <= Int.max - effective else {
                    throw CheckupError("The report has an invalid brushing pass for \(label.lowercased()).")
                }
                effective += duration
            }
            return Surface(id: id, label: label, effectiveMilliseconds: effective,
                           expectedMilliseconds: expected, passCount: passes.count)
        }
    }

    private static func milliseconds(_ value: Any?) -> Int? {
        guard let ticks = integer(value), (0...(Int.max / 100)).contains(ticks) else { return nil }
        return ticks * 100
    }

    private static func integer(_ value: Any?) -> Int? {
        guard let number = value as? NSNumber, CFGetTypeID(number) != CFBooleanGetTypeID() else { return nil }
        let type = String(cString: number.objCType)
        guard type != "d", type != "f" else { return nil }
        return Int(number.stringValue)
    }

    private struct CheckupError: LocalizedError {
        let errorDescription: String?

        init(_ message: String) { errorDescription = message }
    }
}
