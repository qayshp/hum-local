import Foundation
import XCTest
@testable import HumCoach

final class StoredBrushingArchiveTests: XCTestCase {
    func testAdvertisedModelIsSavedAndOnlyCompatibleOriginalsAcceptAnHE1Checkup() throws {
        try withArchive { archive in
            let checkup = try ArchiveCheckupFixture.checkup()
            let date = Date(timeIntervalSince1970: 1_800_000_000)
            let models: [UInt8?] = [6, 7, nil]
            for model in models {
                let brush = DiscoveredBrush(id: UUID(), name: "Archive fixture", rssi: 127, modelCode: model)
                let saved = try archive.save(ArchiveCheckupFixture.frame, brush: brush, pendingCount: 1, at: date).record
                XCTAssertEqual(saved.brushModelCode, model)
                XCTAssertEqual(saved.acceptsHE1Checkup, model != 7)
                if model == 7 {
                    XCTAssertThrowsError(try archive.attach(checkup, to: saved.id))
                    XCTAssertEqual(try archive.load().records.first { $0.id == saved.id }, saved)
                } else {
                    XCTAssertEqual(try archive.attach(checkup, to: saved.id).checkup, checkup)
                }
                XCTAssertEqual(try archive.load().records.first { $0.id == saved.id }?.brushModelCode, model)
            }
        }
    }

    private let classic = bytes("01021200000000f15365000100f40101a65a00ff0203040538dcfc00")
    private let unknown = bytes("fe01000000007af03aa3")

    func testKeepsExactBytesAndDeduplicatesOnlyWithinSameBrush() throws {
        try withArchive { archive in
            let first = DiscoveredBrush(id: UUID(), name: "Same name", rssi: -45)
            let second = DiscoveredBrush(id: UUID(), name: "Same name", rssi: -71)
            let before = Date(timeIntervalSince1970: 100)
            let newer = Date(timeIntervalSince1970: 200)
            let saved = try archive.save(classic, brush: first, pendingCount: 3, at: before)
            XCTAssertTrue(saved.added)
            XCTAssertEqual(saved.record.timing?.motorSeconds, 0.5)
            XCTAssertEqual(saved.record.timing?.timestamp, Date(timeIntervalSince1970: 1_700_000_000))
            XCTAssertTrue(saved.record.exportName.hasSuffix(".brush"))
            let repeated = try archive.save(classic, brush: first, pendingCount: 1, at: newer)
            XCTAssertFalse(repeated.added)
            XCTAssertEqual(repeated.record, saved.record)
            let other = try archive.save(classic, brush: second, pendingCount: 1, at: newer)
            XCTAssertTrue(other.added)

            let loaded = try archive.load()
            XCTAssertEqual(loaded.unreadableCount, 0)
            XCTAssertEqual(loaded.records.map(\.brushID), [second.id, first.id])
            XCTAssertEqual(loaded.records.map(\.frame), [classic, classic])
            XCTAssertEqual(loaded.records.map(\.pendingCount), [1, 3])
            XCTAssertEqual(Set(loaded.records.map(\.sha256)).count, 1)
        }
    }

    func testPreservesUnknownCrcVerifiedFrameAndRejectsBadInput() throws {
        try withArchive { archive in
            let brush = DiscoveredBrush(id: UUID(), name: "Brush", rssi: -42)
            XCTAssertTrue(try archive.load().records.isEmpty)
            let saved = try archive.save(unknown, brush: brush, pendingCount: 1, at: Date())
            XCTAssertNil(saved.record.timing)
            XCTAssertTrue(saved.record.exportName.hasSuffix(".bin"))
            XCTAssertEqual(try archive.load().records.map(\.frame), [unknown])
            var corrupt = classic
            corrupt[corrupt.startIndex] ^= 0xff
            XCTAssertThrowsError(try archive.save(corrupt, brush: brush, pendingCount: 1, at: Date()))
            XCTAssertThrowsError(try archive.save(classic, brush: brush, pendingCount: 0, at: Date()))
            XCTAssertEqual(try archive.load().records.map(\.id), [saved.record.id])
        }
    }

    func testReportsCorruptedReceiptAndKeepsOtherBrushingsAvailable() throws {
        try withArchive { archive in
            let brush = DiscoveredBrush(id: UUID(), name: "Brush", rssi: -42)
            let stale = try archive.save(unknown, brush: brush, pendingCount: 1, at: Date())
            let valid = try archive.save(classic, brush: brush, pendingCount: 1, at: Date())
            let file = archive.directory.appending(path: "\(stale.record.id).json")
            let corrupted = Data("unreadable archived bytes".utf8)
            try corrupted.write(to: file, options: .atomic)
            XCTAssertThrowsError(try archive.save(unknown, brush: brush, pendingCount: 1, at: Date()))
            XCTAssertEqual(try Data(contentsOf: file), corrupted)
            let loaded = try archive.load()
            XCTAssertEqual(loaded.unreadableCount, 1)
            XCTAssertEqual(loaded.records, [valid.record])
        }
    }

    func testAttachingCheckupIsBoundToTheExactOriginalAndIdempotent() throws {
        try withArchive { archive in
            let brush = DiscoveredBrush(id: UUID(), name: "Brush", rssi: -42)
            let original = try archive.save(ArchiveCheckupFixture.frame, brush: brush, pendingCount: 1,
                                            at: Date(timeIntervalSince1970: 1_800_000_000)).record
            let wrong = try archive.save(classic, brush: brush, pendingCount: 2, at: Date()).record
            let checkup = try ArchiveCheckupFixture.checkup()
            XCTAssertNil(original.checkup)
            XCTAssertThrowsError(try archive.attach(checkup, to: wrong.id))
            XCTAssertThrowsError(try archive.attach(checkup, to: "../unrelated"))
            let attached = try archive.attach(checkup, to: original.id)
            XCTAssertEqual(attached.frame, original.frame)
            XCTAssertEqual(attached.checkup?.coveragePercent, 15)
            XCTAssertEqual(attached.id, original.id)
            XCTAssertEqual(try archive.attach(checkup, to: original.id), attached)
            XCTAssertEqual(try archive.save(original.frame, brush: brush, pendingCount: 2, at: Date()).record, attached)

            let file = archive.directory.appending(path: "\(original.id).json")
            let savedBytes = try Data(contentsOf: file)
            let conflict = try ArchiveCheckupFixture.checkup(duration: 15_000)
            XCTAssertThrowsError(try archive.attach(conflict, to: original.id))
            XCTAssertEqual(try Data(contentsOf: file), savedBytes)
            XCTAssertEqual(try archive.load().records.first(where: { $0.id == original.id }), attached)

            var mismatched = wrong
            mismatched.checkup = checkup
            let wrongFile = archive.directory.appending(path: "\(wrong.id).json")
            try JSONEncoder().encode(mismatched).write(to: wrongFile)
            let loaded = try archive.load()
            XCTAssertEqual(loaded.unreadableCount, 1)
            XCTAssertEqual(loaded.records, [attached])
        }
    }

    private func withArchive(_ operation: (StoredBrushingArchive) throws -> Void) throws {
        let parent = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: parent) }
        try operation(StoredBrushingArchive(directory: parent.appending(path: "stored")))
    }
}

enum ArchiveCheckupFixture {
    static let frame = Data(base64Encoded: "AQI2AQAAvlgQawAlAPQB/+D7EwQMCBgR4foSBQ8JGhTi+RMGEgocF+H4FAcVCx4a4PcVCA0MIB3f+BYJEA0iE975FQoTDiQW3/oUCxYIJhn54PsTDA4JGRz+BgIEEQobEv8FAwUUCx0VIA/uBgwMHxgfDu8HDw0hGx4P8AgSDiMRHRDvCRUIJRQeEe4KDQkYF/8fEu0LEAoaGiAR7AwTCxwdIRDtBBYMHhMgD+4FDg0gFh8O7wYRDiIZHg/wBxQIJBwdEO8IDAkmEh4R7gkPChkV+AcdCAoSCxsYCBwHCxUMHRsJGwgMDQ0fEfMjIAQQDiEU8iIhBRMIIxfxIyIGFgklGvAkIQcOChgd8SUgCBELGhMf8iYfCRQMHBbzJR4KDA0eGfQkHwsPDiAc8yMgDBIIIhLyIiEEFQkkFbHiCag=")!
    static let sha = "03c6b9d51dd8cd90dfadfbe3229fe6cf61b50fd5d4af361a3f8bf2861c7f4b9b"

    static func checkup(duration: Int = 15_500) throws -> StoredCheckup {
        let zones = ["UpIncInt", "UpIncExt", "UpMolRiInt", "UpMolRiExt", "UpMolRiOcc", "UpMolLeInt",
                     "UpMolLeExt", "UpMolLeOcc", "LoIncInt", "LoIncExt", "LoMolRiInt", "LoMolRiExt",
                     "LoMolRiOcc", "LoMolLeInt", "LoMolLeExt", "LoMolLeOcc"]
        let effective = ["UpIncInt": [25, 45], "UpMolRiInt": [40], "UpMolLeInt": [30]]
        var processed: [String: Any] = ["version": 1, "capabilities": []]
        for zone in zones {
            let passes = (effective[zone] ?? []).enumerated().map {
                ["pass_datetime": 80 + 30 * $0.offset, "effective_time": $0.element]
            }
            processed[zone] = ["expected_time": 50, "passes": passes]
        }
        let report: [String: Any] = [
            "engine": "Colgate Connect Android 2.27.0 ARM64",
            "brush_model": "HE1", "frame_sha256": sha, "timestamp_seconds": 1_796_233_406,
            "motor_on_ms": 16_000, "duration_ms": duration, "coverage_percent": 15,
            "processed_data": processed
        ]
        return try StoredCheckup.decode(JSONSerialization.data(withJSONObject: report))
    }
}

private func bytes(_ hex: String) -> Data {
    var data = Data()
    var cursor = hex.startIndex
    while cursor < hex.endIndex {
        let end = hex.index(cursor, offsetBy: 2)
        data.append(UInt8(hex[cursor..<end], radix: 16)!)
        cursor = end
    }
    return data
}
