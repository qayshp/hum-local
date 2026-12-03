import CryptoKit
import Foundation

struct StoredBrushingReceipt: Codable, Equatable, Identifiable, Sendable {
    let brushID: UUID
    let brushName: String
    let savedAt: Date
    let pendingCount: Int
    let sha256: String
    let frame: Data
    var brushModelCode: UInt8? = nil
    var checkup: StoredCheckup? = nil

    var id: String { "\(brushID.uuidString.lowercased())-\(sha256)" }
    var timing: ClassicFileTiming? { ClassicFileTiming.decode(frame) }
    var exportName: String { "hum-\(sha256.prefix(12)).\(timing == nil ? "bin" : "brush")" }
    var acceptsHE1Checkup: Bool { brushModelCode == nil || brushModelCode == BrushAdvertisement.he1ModelCode }
}

private enum StoredArchiveError: LocalizedError {
    case invalidFrame
    case invalidPendingCount
    case unreadableReceipt
    case conflictingCheckup

    var errorDescription: String? {
        switch self {
        case .invalidFrame: return "The stored file failed its integrity check."
        case .invalidPendingCount: return "The brush did not report a pending recording for this file."
        case .unreadableReceipt: return "A saved recording with this identity could not be verified."
        case .conflictingCheckup: return "This recording already has a different saved check-up."
        }
    }
}

struct StoredBrushingArchive {
    let directory: URL
    private static let writeLock = NSLock()

    func load() throws -> (records: [StoredBrushingReceipt], unreadableCount: Int) {
        let files: [URL]
        do {
            files = try FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil,
                                                                options: .skipsHiddenFiles)
        } catch let error as CocoaError where error.code == .fileReadNoSuchFile || error.code == .fileNoSuchFile {
            return ([], 0)
        }
        var records: [StoredBrushingReceipt] = []
        var unreadableCount = 0
        for file in files where file.pathExtension == "json" {
            do { records.append(try read(file)) }
            catch { unreadableCount += 1 }
        }
        return (records.sorted { $0.savedAt > $1.savedAt }, unreadableCount)
    }

    func save(_ frame: Data, brush: DiscoveredBrush, pendingCount: Int, at date: Date) throws
        -> (record: StoredBrushingReceipt, added: Bool) {
        guard pendingCount > 0 else { throw StoredArchiveError.invalidPendingCount }
        guard isVerifiedStoredFrame(frame) else { throw StoredArchiveError.invalidFrame }
        let record = StoredBrushingReceipt(brushID: brush.id, brushName: brush.name, savedAt: date,
                                           pendingCount: pendingCount, sha256: digest(frame), frame: frame,
                                           brushModelCode: brush.modelCode)
        let destination = directory.appending(path: "\(record.id).json")
        return try Self.writeLock.withLock {
            if FileManager.default.fileExists(atPath: destination.path) {
                let existing = try read(destination)
                guard existing.frame == frame else { throw StoredArchiveError.unreadableReceipt }
                return (existing, false)
            }
            try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
            try JSONEncoder().encode(record).write(to: destination, options: .atomic)
            return (record, true)
        }
    }

    func attach(_ checkup: StoredCheckup, to id: String) throws -> StoredBrushingReceipt {
        let brushText = String(id.prefix(36))
        let tail = id.dropFirst(36)
        guard let brush = UUID(uuidString: brushText), brush.uuidString.lowercased() == brushText,
              tail.utf8.count == 65, tail.first == "-",
              tail.dropFirst().utf8.allSatisfy({ (48...57).contains($0) || (97...102).contains($0) }) else {
            throw StoredArchiveError.unreadableReceipt
        }
        let destination = directory.appending(path: "\(id).json")
        return try Self.writeLock.withLock {
            var record = try read(destination)
            try checkup.validate(for: record)
            if let existing = record.checkup {
                guard existing == checkup else { throw StoredArchiveError.conflictingCheckup }
                return record
            }
            record.checkup = checkup
            try JSONEncoder().encode(record).write(to: destination, options: .atomic)
            return record
        }
    }

    private func read(_ file: URL) throws -> StoredBrushingReceipt {
        let record = try JSONDecoder().decode(StoredBrushingReceipt.self, from: Data(contentsOf: file))
        guard record.id == file.deletingPathExtension().lastPathComponent, record.pendingCount > 0,
              digest(record.frame) == record.sha256, isVerifiedStoredFrame(record.frame) else {
            throw StoredArchiveError.unreadableReceipt
        }
        try record.checkup?.validate(for: record)
        return record
    }

    private func digest(_ frame: Data) -> String {
        SHA256.hash(data: frame).map { String(format: "%02x", $0) }.joined()
    }
}
