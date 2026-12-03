import Foundation
import XCTest
@testable import HumCoach

final class StoredBrushingArchiveTests: XCTestCase {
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

    private func withArchive(_ operation: (StoredBrushingArchive) throws -> Void) throws {
        let parent = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: parent) }
        try operation(StoredBrushingArchive(directory: parent.appending(path: "stored")))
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
