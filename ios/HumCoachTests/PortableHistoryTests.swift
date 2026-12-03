import Foundation
import XCTest
@testable import HumCoach

private enum PortableHistoryFixture {
    static let brush = UUID(uuidString: "32100000-0000-4000-a000-000000000001")!
    static let first = FamilyPerson(id: UUID(uuidString: "abc00000-0000-4000-a000-000000000001")!, name: "Robin")
    static let second = FamilyPerson(id: UUID(uuidString: "abc00000-0000-4000-a000-000000000002")!, name: "Skye")
    static let observationID = UUID(uuidString: "def00000-0000-4000-a000-000000000001")!
    static let classic = Data(base64Encoded: "AQIaAAAAAPFTZQACAPQBgaZaAAAAAAAAAAAAAAAAAAD14ZbP")!
    static let sha = "37c3a4a9910ef02f0457ef65f26b67bf026f92a1f143a85bd7f8aa4b3fd7d985"

    static func observation(id: UUID = observationID, owner: UUID? = first.id, seconds: Double = 35.25,
                            start: Double = 1_700_000_000.125) -> BrushingRecord {
        BrushingRecord(id: id, brushID: brush, brushName: "Test brush", observedStart: Date(timeIntervalSince1970: start),
                       motorSeconds: seconds, personID: owner)
    }

    static func recording(frame: Data = classic, hash: String = sha, count: Int = 1,
                          savedAt: Double = 1_700_000_050.375) -> StoredBrushingReceipt {
        StoredBrushingReceipt(brushID: brush, brushName: "Test brush", savedAt: Date(timeIntervalSince1970: savedAt),
                              pendingCount: count, sha256: hash, frame: frame)
    }

    static func export() throws -> Data {
        let saved = recording()
        let unknownFormat = recording(frame: Data(base64Encoded: "CAMHAAAAZXhhbXBsZX0WUvg=")!,
                                      hash: "bfe6c6dfe1af4277fa380d217448542ed9ff2e3c14c9e7756ba075424590c7f7",
                                      count: 2, savedAt: 1_700_000_100.625)
        let unassigned = observation(id: UUID(uuidString: "def00000-0000-4000-a000-000000000002")!,
                                     owner: nil, seconds: 24.75, start: 1_700_000_060.5)
        return try PortableHistory.encode(people: [first, second], brushAssignments: [brush: second.id],
                                          observations: [observation(), unassigned], recordings: [saved, unknownFormat],
                                          storedAssignments: [saved.id: first.id], warnings: ["Synthetic fixture."])
    }
}

final class PortableHistoryTests: XCTestCase {
    private typealias Fixture = PortableHistoryFixture

    func testEncoderProducesPortableFixture() throws {
        let encoded = try Fixture.export()
        let value = try XCTUnwrap(JSONSerialization.jsonObject(with: encoded) as? [String: Any])
        XCTAssertEqual(Set(value.keys), ["format", "version", "people", "brush_assignments", "observations", "recordings", "warnings"])
        XCTAssertEqual(value["format"] as? String, "hum-local-iphone-history")
        XCTAssertEqual(value["version"] as? Int, 1)
        XCTAssertEqual(value["warnings"] as? [String], ["Synthetic fixture."])
        let people = try XCTUnwrap(value["people"] as? [[String: String]])
        XCTAssertEqual(people.map { $0["name"] }, ["Robin", "Skye"])
        let assignments = try XCTUnwrap(value["brush_assignments"] as? [[String: String]])
        XCTAssertEqual(assignments, [["brush_id": Fixture.brush.uuidString.lowercased(), "person_id": people[1]["id"]!]])
        let observations = try XCTUnwrap(value["observations"] as? [[String: Any]])
        XCTAssertEqual(observations.count, 2)
        XCTAssertEqual(observations[0]["observed_start_unix_s"] as? Double, 1_700_000_000.125)
        XCTAssertEqual(observations[0]["motor_seconds"] as? Double, 35.25)
        XCTAssertEqual(observations[0]["person_id"] as? String, people[0]["id"])
        XCTAssertNil(observations[1]["person_id"])
        let recordings = try XCTUnwrap(value["recordings"] as? [[String: Any]])
        XCTAssertEqual(recordings.count, 2)
        XCTAssertEqual(recordings[0]["saved_at_unix_s"] as? Double, 1_700_000_050.375)
        XCTAssertEqual(recordings[0]["sha256"] as? String, Fixture.sha)
        XCTAssertEqual(recordings[0]["person_id"] as? String, people[0]["id"])
        let base64 = try XCTUnwrap(recordings[0]["frame_base64"] as? String)
        XCTAssertEqual(Data(base64Encoded: base64), Fixture.classic)
        XCTAssertNil(recordings[1]["person_id"])
        XCTAssertEqual(recordings[1]["frame_base64"] as? String, "CAMHAAAAZXhhbXBsZX0WUvg=")
        let attachment = XCTAttachment(data: encoded, uniformTypeIdentifier: "public.json")
        attachment.name = "synthetic-portable-history.json"
        attachment.lifetime = .keepAlways
        add(attachment)
    }

    func testUnknownOwnersOmittedAndUnavailableFilesReported() throws {
        let record = Fixture.recording()
        let encoded = try PortableHistory.encode(people: [], brushAssignments: [Fixture.brush: Fixture.first.id],
                                                 observations: [Fixture.observation()], recordings: [record],
                                                 storedAssignments: [record.id: Fixture.second.id, "absent": Fixture.first.id],
                                                 warnings: ["Family list unavailable."])
        let value = try XCTUnwrap(JSONSerialization.jsonObject(with: encoded) as? [String: Any])
        let assignments = try XCTUnwrap(value["brush_assignments"] as? [[String: Any]])
        XCTAssertTrue(assignments.isEmpty)
        for key in ["observations", "recordings"] {
            let items = try XCTUnwrap(value[key] as? [[String: Any]])
            XCTAssertEqual(items.count, 1)
            XCTAssertNil(items[0]["person_id"])
        }
        let warnings = try XCTUnwrap(value["warnings"] as? [String])
        XCTAssertEqual(warnings.first, "Family list unavailable.")
        XCTAssertEqual(warnings.count, 3)
    }

    func testRejectsInvalidDatesDurationsIDsFramesAndCounts() {
        func encode(_ people: [FamilyPerson] = [], observations: [BrushingRecord] = [],
                    recordings: [StoredBrushingReceipt] = [], warnings: [String] = []) throws -> Data {
            try PortableHistory.encode(people: people, brushAssignments: [:], observations: observations,
                                       recordings: recordings, storedAssignments: [:], warnings: warnings)
        }
        XCTAssertNoThrow(try encode())
        XCTAssertThrowsError(try encode([Fixture.first, Fixture.first]))
        XCTAssertThrowsError(try encode([FamilyPerson(id: UUID(), name: " ")]))
        XCTAssertThrowsError(try encode(observations: [Fixture.observation(), Fixture.observation()]))
        for duration in [-1, .infinity, .nan] {
            XCTAssertThrowsError(try encode(observations: [Fixture.observation(seconds: duration)]))
        }
        for date in [-62_135_596_801, 253_402_300_800, Double.infinity] {
            XCTAssertThrowsError(try encode(observations: [Fixture.observation(start: date)]))
            XCTAssertThrowsError(try encode(recordings: [Fixture.recording(savedAt: date)]))
        }
        XCTAssertThrowsError(try encode(recordings: [Fixture.recording(), Fixture.recording()]))
        var corrupted = Fixture.classic
        corrupted[0] ^= 1
        for invalid in [Fixture.recording(count: 0), Fixture.recording(count: 32_768),
                        Fixture.recording(hash: String(repeating: "0", count: 64)), Fixture.recording(frame: corrupted),
                        Fixture.recording(frame: Data(repeating: 0, count: 10_251))] {
            XCTAssertThrowsError(try encode(recordings: [invalid]))
        }
        XCTAssertThrowsError(try encode(warnings: [" "]))
    }
}
