@testable import HumCoach
import Foundation
import XCTest

final class RecoveredHistoryTests: XCTestCase {
    func testReportRetainsRecoveryProvenanceAndDistinguishesZeroFromMissing() throws {
        let document = try RecoveredHistoryDocument.decode(report())
        XCTAssertEqual(document.sourceFile, "iphone-brushings.jsonl")
        XCTAssertEqual(document.records.map(\.id), [21, 34, 36])
        let first = try XCTUnwrap(document.records.first)
        XCTAssertEqual(first.sourceLine, 1)
        XCTAssertEqual(first.person, "Invented person")
        XCTAssertEqual(first.profile?.type, "integer")
        XCTAssertEqual(first.profile?.value, "9007199254740993")
        XCTAssertEqual(first.createdByUserAt, "2026-12-01T11:06:03-08:00")
        XCTAssertEqual(first.assignedDate, "2026-12-01")
        XCTAssertEqual(first.durationMS, 95_400)
        XCTAssertEqual(first.reportedDuration, "95")
        XCTAssertEqual(first.reportedCheckupAverage, "0.75")
        XCTAssertEqual(first.coverageStatus, .decoded)
        XCTAssertEqual(first.surfaces.first?.effectiveMS, 0)
        XCTAssertEqual(first.surfaces.first?.expectedMS, 5_000)
        XCTAssertEqual(first.surfaces.first?.passCount, 0)
        XCTAssertNil(first.surfaces.first { $0.zone == "UpIncExt" })

        let unsupported = document.records[1]
        XCTAssertEqual(unsupported.coverageStatus, .unsupported)
        XCTAssertNil(unsupported.person)
        XCTAssertNil(unsupported.durationMS)
        XCTAssertEqual(unsupported.reportedTimestamp, "123.8")
        XCTAssertEqual(unsupported.reportedDuration, "38")
        XCTAssertTrue(unsupported.surfaces.isEmpty)
        XCTAssertEqual(document.records[2].coverageStatus, .absent)
    }

    func testImportKeepsExactBytesRefreshesSameSourceAndPreservesOtherReports() throws {
        let folder = try temporaryDirectory()
        defer { try? FileManager.default.removeItem(at: folder) }
        let source = folder.appending(path: "from-files.json")
        let library = folder.appending(path: "saved", directoryHint: .isDirectory)
        let store = RecoveredHistoryStore(directory: library)
        XCTAssertTrue(try store.listReports().reports.isEmpty)

        let original = report()
        try original.write(to: source)
        let first = try store.importReport(from: source)
        XCTAssertEqual(try Data(contentsOf: first.fileURL), original)
        XCTAssertEqual(try Data(contentsOf: source), original)

        let replacement = report(person: "Reviewed person")
        try replacement.write(to: source)
        let refreshed = try store.importReport(from: source)
        XCTAssertEqual(refreshed.id, first.id)
        XCTAssertEqual(try Data(contentsOf: refreshed.fileURL), replacement)

        let otherFingerprint = String(repeating: "b", count: 64)
        try report(fingerprint: otherFingerprint).write(to: source)
        _ = try store.importReport(from: source)

        try report(person: "Attempted replacement", extra: ",\(invalidRow)").write(to: source)
        XCTAssertThrowsError(try store.importReport(from: source))
        let opened = try RecoveredHistoryStore(directory: library).listReports()
        XCTAssertEqual(opened.reports.count, 2)
        XCTAssertTrue(opened.warnings.isEmpty)
        XCTAssertEqual(opened.reports.first { $0.id == first.id }?.document.records[0].person, "Reviewed person")
        XCTAssertEqual(try Data(contentsOf: refreshed.fileURL), replacement)
    }

    func testDamagedReportWarnsAndDoesNotPreventOpeningAnotherReport() throws {
        let folder = try temporaryDirectory()
        defer { try? FileManager.default.removeItem(at: folder) }
        let source = folder.appending(path: "input.json")
        let library = folder.appending(path: "saved", directoryHint: .isDirectory)
        let store = RecoveredHistoryStore(directory: library)
        try report().write(to: source)
        let valid = try store.importReport(from: source)
        try Data("{}".utf8).write(to: library.appending(path: String(repeating: "c", count: 64) + ".json"))

        let result = try store.listReports()
        XCTAssertEqual(result.reports.map(\.id), [valid.id])
        XCTAssertEqual(result.warnings.count, 1)
    }

    func testInvalidRowsCannotBeImported() throws {
        let text = try XCTUnwrap(String(data: report(), encoding: .utf8))
        for (original, replacement) in [
            ("\"realm_row\":34", "\"realm_row\":21"),
            ("\"source_line\":3", "\"source_line\":1"),
            ("\"duration_ms\":95400", "\"duration_ms\":-1"),
            ("\"effective_ms\":0", "\"effective_ms\":-1"),
            ("\"pass_count\":0", "\"pass_count\":-1"),
            ("\"zone\":\"UpMolLeExt\"", "\"zone\":\"invented\""),
            ("\"coverage_status\":\"decoded\"", "\"coverage_status\":\"absent\""),
            ("\"type\":\"integer\"", "\"type\":\"invented\""),
            ("iphone-brushings.jsonl", "../iphone-brushings.jsonl"),
            ("\"version\":1", "\"version\":2")
        ] {
            let invalid = Data(text.replacingOccurrences(of: original, with: replacement).utf8)
            XCTAssertThrowsError(try RecoveredHistoryDocument.decode(invalid), original)
        }
    }

    private func temporaryDirectory() throws -> URL {
        let directory = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString)
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        return directory
    }

    private var invalidRow: String {
        #"{"realm_row":21,"source_line":4,"coverage_status":"absent","surfaces":[]}"#
    }

    private func report(person: String = "Invented person", fingerprint: String = String(repeating: "a", count: 64),
                        extra: String = "") -> Data {
        Data(#"""
        {
          "format":"hum-local-colgate-recovered-history", "version":1,
          "source_file":"iphone-brushings.jsonl", "source_sha256":"\#(fingerprint)", "records":[
            {"realm_row":21,"source_line":1,"person":"\#(person)",
             "profile":{"type":"integer","value":"9007199254740993"},
             "created_by_user_at":"2026-12-01T11:06:03-08:00","assigned_date":"2026-12-01",
             "duration_ms":95400,"reported_duration":"95","reported_checkup_average":"0.75",
             "coverage_status":"decoded","surfaces":[
               {"zone":"UpMolLeExt","effective_ms":0,"expected_ms":5000,"pass_count":0}]},
            {"realm_row":34,"source_line":2,"reported_timestamp":"123.8","reported_duration":"38",
             "coverage_status":"unsupported","surfaces":[]},
            {"realm_row":36,"source_line":3,"coverage_status":"absent","surfaces":[]}\#(extra)
          ]
        }
        """#.utf8)
    }
}
