import Foundation

struct RecoveredHistoryDocument: Decodable, Sendable {
    let format: String
    let version: Int
    let sourceFile: String
    let sourceSHA256: String
    let records: [RecoveredBrushing]

    enum CodingKeys: String, CodingKey {
        case format, version, sourceFile = "source_file", sourceSHA256 = "source_sha256", records
    }

    static func decode(_ data: Data) throws -> Self {
        guard data.count <= RecoveredHistoryStore.maximumBytes else { throw RecoveredHistoryError.tooLarge }
        let report: Self
        do {
            report = try JSONDecoder().decode(Self.self, from: data)
        } catch {
            throw RecoveredHistoryError.invalidReport
        }
        guard report.format == "hum-local-colgate-recovered-history", report.version == 1 else {
            throw RecoveredHistoryError.unsupportedFormat
        }
        guard report.sourceFile.containsVisibleText, report.sourceFile != ".", report.sourceFile != "..",
              !report.sourceFile.contains("/"), !report.sourceFile.contains("\\"),
              !report.sourceFile.unicodeScalars.contains(where: CharacterSet.controlCharacters.contains),
              report.sourceSHA256.isReportDigest,
              (1...25_000).contains(report.records.count) else {
            throw RecoveredHistoryError.invalidReport
        }
        let knownZones = Set(SurfacePrompt.sequence.map(\.zone))
        var rows = Set<Int>()
        var lines = Set<Int>()
        for record in report.records {
            guard record.realmRow > 0, rows.insert(record.realmRow).inserted,
                  record.sourceLine > 0, lines.insert(record.sourceLine).inserted,
                  record.person?.containsVisibleText != false, record.profile?.isValid != false,
                  record.durationMS?.isNonnegativeAndFinite != false,
                  record.surfaces.count <= knownZones.count,
                  (record.coverageStatus == .decoded || record.surfaces.isEmpty) else {
                throw RecoveredHistoryError.invalidRow(record.realmRow)
            }
            var zones = Set<String>()
            for surface in record.surfaces {
                guard knownZones.contains(surface.zone), zones.insert(surface.zone).inserted,
                      surface.effectiveMS?.isNonnegativeAndFinite != false,
                      surface.expectedMS?.isNonnegativeAndFinite != false,
                      surface.passCount.map({ $0 >= 0 }) != false else {
                    throw RecoveredHistoryError.invalidRow(record.realmRow)
                }
            }
        }
        return report
    }
}

struct RecoveredBrushing: Decodable, Sendable, Identifiable {
    let realmRow: Int
    let sourceLine: Int
    let person: String?
    let profile: RecoveredProfile?
    let createdByUserAt: String?
    let assignedDate: String?
    let endDate: String?
    let reportedTimestamp: String?
    let durationMS: Double?
    let reportedDuration: String?
    let reportedCheckupAverage: String?
    let coverageStatus: RecoveredCoverageStatus
    let surfaces: [RecoveredSurface]

    var id: Int { realmRow }

    enum CodingKeys: String, CodingKey {
        case realmRow = "realm_row", sourceLine = "source_line", person, profile
        case createdByUserAt = "created_by_user_at", assignedDate = "assigned_date", endDate = "end_date"
        case reportedTimestamp = "reported_timestamp", durationMS = "duration_ms"
        case reportedDuration = "reported_duration", reportedCheckupAverage = "reported_checkup_average"
        case coverageStatus = "coverage_status", surfaces
    }
}

struct RecoveredProfile: Decodable, Sendable {
    let type: String
    let value: String

    fileprivate var isValid: Bool {
        guard value.containsVisibleText else { return false }
        switch type {
        case "integer":
            let digits = value.hasPrefix("-") ? value.dropFirst() : value[...]
            return !digits.isEmpty && digits.utf8.allSatisfy { (48...57).contains($0) }
        case "string", "objectId", "uuid": return true
        default: return false
        }
    }
}

enum RecoveredCoverageStatus: String, Decodable, Sendable {
    case absent, unsupported, decoded
}

struct RecoveredSurface: Decodable, Sendable, Identifiable {
    let zone: String
    let effectiveMS: Double?
    let expectedMS: Double?
    let passCount: Int?

    var id: String { zone }

    enum CodingKeys: String, CodingKey {
        case zone, effectiveMS = "effective_ms", expectedMS = "expected_ms", passCount = "pass_count"
    }
}

struct StoredRecoveredHistory: Sendable, Identifiable {
    let fileURL: URL
    let document: RecoveredHistoryDocument

    var id: String { document.sourceSHA256 }
}

struct RecoveredHistoryLibrary: Sendable {
    let reports: [StoredRecoveredHistory]
    let warnings: [String]
}

struct RecoveredHistoryStore: Sendable {
    static let maximumBytes = 32 * 1024 * 1024
    static let defaultDirectory = URL.applicationSupportDirectory.appending(path: "recovered-colgate-history",
                                                                            directoryHint: .isDirectory)
    let directory: URL

    init(directory: URL = RecoveredHistoryStore.defaultDirectory) {
        self.directory = directory
    }

    func listReports() throws -> RecoveredHistoryLibrary {
        let files: [URL]
        do {
            files = try FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil,
                                                               options: .skipsHiddenFiles)
        } catch let error as CocoaError where error.code == .fileReadNoSuchFile || error.code == .fileNoSuchFile {
            return RecoveredHistoryLibrary(reports: [], warnings: [])
        }
        var reports: [StoredRecoveredHistory] = []
        var unreadable = 0
        for file in files where file.pathExtension == "json" && file.deletingPathExtension().lastPathComponent.isReportDigest {
            do {
                let report = try RecoveredHistoryDocument.decode(read(file))
                guard report.sourceSHA256 == file.deletingPathExtension().lastPathComponent else {
                    throw RecoveredHistoryError.invalidReport
                }
                reports.append(StoredRecoveredHistory(fileURL: file, document: report))
            } catch {
                unreadable += 1
            }
        }
        reports.sort {
            if $0.document.sourceFile == $1.document.sourceFile { return $0.id < $1.id }
            return $0.document.sourceFile.localizedStandardCompare($1.document.sourceFile) == .orderedAscending
        }
        let warnings: [String]
        switch unreadable {
        case 0: warnings = []
        case 1: warnings = ["One saved report could not be opened. Import its original report again to recover it."]
        default: warnings = ["\(unreadable) saved reports could not be opened. Import their original reports again to recover them."]
        }
        return RecoveredHistoryLibrary(reports: reports, warnings: warnings)
    }

    func importReport(from url: URL) throws -> StoredRecoveredHistory {
        let data = try read(url)
        let report = try RecoveredHistoryDocument.decode(data)
        let file = directory.appending(path: report.sourceSHA256 + ".json")
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        try data.write(to: file, options: .atomic)
        return StoredRecoveredHistory(fileURL: file, document: report)
    }

    private func read(_ url: URL) throws -> Data {
        let values = try url.resourceValues(forKeys: [.isRegularFileKey, .fileSizeKey])
        guard values.isRegularFile == true else { throw RecoveredHistoryError.invalidReport }
        if let size = values.fileSize, size > Self.maximumBytes { throw RecoveredHistoryError.tooLarge }
        let file = try FileHandle(forReadingFrom: url)
        defer { try? file.close() }
        var data = Data()
        while let chunk = try file.read(upToCount: 1024 * 1024), !chunk.isEmpty {
            guard chunk.count <= Self.maximumBytes - data.count else { throw RecoveredHistoryError.tooLarge }
            data.append(chunk)
        }
        return data
    }
}

private enum RecoveredHistoryError: LocalizedError {
    case tooLarge, invalidReport, unsupportedFormat, invalidRow(Int)

    var errorDescription: String? {
        switch self {
        case .tooLarge: return "The recovered history report is larger than 32 MiB."
        case .invalidReport: return "Choose a valid recovered Colgate history report created by Hum Local."
        case .unsupportedFormat: return "This recovered history report format is unsupported."
        case .invalidRow(let row): return "Recovered Colgate history contains invalid data in Realm row \(row)."
        }
    }
}

private extension String {
    var containsVisibleText: Bool { !trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }

    var isReportDigest: Bool {
        utf8.count == 64 && utf8.allSatisfy { (48...57).contains($0) || (97...102).contains($0) }
    }
}

private extension Double {
    var isNonnegativeAndFinite: Bool { isFinite && self >= 0 }
}
